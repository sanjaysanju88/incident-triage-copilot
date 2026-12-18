# CI/CD pipeline

How a `git push` becomes a running, password-protected app on Azure, and why each piece is built the way it is.
Written for reviewers; about a five-minute read.

## 30-second summary

- **Every push and pull request** runs the test suite in GitHub Actions: 47 tests, about 25 seconds. The tests use a
  scripted fake model, so they need no Ollama, no API keys and no network.
- **A push to `main` that passes the tests** builds two Docker images (API and UI), pushes them to GitHub Container
  Registry tagged with the commit SHA, updates two Azure Container Apps to that exact image, and then checks that the
  deployment is healthy.
- **It is designed to cost nothing**: the apps scale to zero when idle, and the stack uses free tiers (Container Apps
  free grant, Gemini free tier, Neon free Postgres, ghcr for a public repo).
- **The same code also runs locally** with Ollama through Docker Compose or local Kubernetes. Only the environment
  variables differ between local and cloud.

## Architecture

```mermaid
flowchart LR
    DEV[Developer] -->|git push| GH[GitHub]
    GH --> T["test job: pytest, 47 tests"]
    T -->|"main only"| B["build and push images"]
    B --> R[("ghcr.io: api and ui, tagged with commit SHA")]
    B --> L[Azure login]
    L --> D["az containerapp update"]
    D --> H["health check"]
    R -.->|image pulled by| ACA

    subgraph ACA ["Azure Container Apps (scale to zero)"]
        UI["ui: Streamlit, public, password"] -->|internal ingress| API["api: FastAPI + LangGraph"]
    end

    API --> G[Gemini API]
    API --> N[("Neon Postgres: checkpoints and tickets")]
    USER["Reviewer browser"] --> UI
```

| Component | Role |
|---|---|
| GitHub Actions | Runs tests, builds images, deploys |
| ghcr.io | Image registry (free for public repos), authenticated with the built-in `GITHUB_TOKEN` |
| Azure Container Apps `ui` | Streamlit review screen, public HTTPS, shared-password login |
| Azure Container Apps `api` | FastAPI and the LangGraph workflow, reachable only from inside the environment |
| Gemini | The LLM and embeddings in the cloud (Ollama locally) |
| Neon Postgres | LangGraph checkpoints (paused approvals survive restarts) and the tickets table |

## Pipeline walkthrough

The workflow is `.github/workflows/ci.yml`. It has two jobs.

### Job 1: `test` (every push and pull request)

| Step | What it does |
|---|---|
| `actions/checkout`, `actions/setup-python` | Python 3.12, the version the project pins |
| `pip install uv`, `uv sync` | Installs the exact dependency versions in `uv.lock` |
| `uv run pytest tests -q` | Runs all 47 tests |

The job has read-only repository permissions.

### Job 2: `deploy` (only a push to `main`, only if `test` passed)

| Step | What it does | Why |
|---|---|---|
| Log in to ghcr | Uses the automatic `GITHUB_TOKEN` | No registry password to store |
| Set up Buildx | Enables layer caching | Faster rebuilds |
| Build and push API image | `Dockerfile.api` with `INSTALL_CLOUD=true`, tagged `:latest` and `:<commit sha>` | Cloud build adds the Gemini and Postgres packages |
| Build and push UI image | `Dockerfile.ui`, same tagging | |
| Azure login | OIDC when the `AZURE_CLIENT_ID` repo variable exists, otherwise the `AZURE_CREDENTIALS` secret | See "Secrets and security" |
| `az containerapp update` (api, then ui) | Points each app at the image tagged with this commit's SHA | Immutable tag: what runs is exactly what was built |
| Health check | Confirms both apps report `provisioningState: Succeeded`, then calls the UI's `/_stcore/health`, retrying for about two minutes | A successful `update` command does not prove the new revision started |

## Safety rails in the workflow

- **Deploy gate:** `if: github.event_name == 'push' && github.ref == 'refs/heads/main'` plus `needs: test`. Pull requests
  and feature branches run tests only. Pull requests from forks never receive secrets.
- **Least privilege:** the test job can only read the repo. The deploy job gets `packages: write` (to publish images)
  and `id-token: write` (for OIDC) and nothing else.
- **One deploy at a time:** a `concurrency` group stops two quick pushes from finishing out of order and leaving an
  older version running. A run in progress is never cancelled; a newer push waits for it to finish.
- **Build cache:** Docker layers are cached between runs through the GitHub Actions cache.
- **Skipping CI for docs-only commits:** add `[skip ci]` to the commit message.

## Design decisions

1. **Tests need nothing external.** The LLM, the MCP tools and the ticket store are replaced by scripted fakes
   (`tests/fakes.py`). That makes CI fast, deterministic and free. The model-quality evals need Ollama and take about
   20 minutes, so they are run by hand and are not part of CI.
2. **Images are tagged with the commit SHA and deployed by that tag.** `:latest` exists for convenience, but Azure is
   always told to run a specific SHA. That gives reproducibility and a one-command rollback.
3. **Production runs the versions CI tested.** Both Dockerfiles export pins from `uv.lock` and install against them,
   while still installing only what each service needs. Without this, the image could silently run newer library
   versions than the tests ran against.
4. **Two images, not one.** The UI is small (Streamlit and httpx). The API carries the heavy ML and agent libraries. Each
   deploys and scales on its own.
5. **One codebase, three targets.** Docker Compose (local Ollama), Kubernetes manifests (`k8s/`) and Azure Container
   Apps use the same images, configured through environment variables (`LLM_PROVIDER`, `DATABASE_URL`, and so on).
6. **State lives outside the container.** Containers are disposable and scale to zero, so approval checkpoints and
   tickets go to Postgres. Locally the same code uses SQLite files.
7. **The API is not public.** It uses internal ingress, so only the UI can reach it. Only the UI is exposed, behind a
   password.
8. **Scale to zero.** `min-replicas 0, max-replicas 1` on both apps keeps cost near zero and caps the compute that
   abuse could consume. The trade-off is a cold start of several seconds on the first request.

## Problems found and how they were fixed

| Problem | Why it mattered | Fix |
|---|---|---|
| First deploy run failed before the Azure credentials secret existed | The pipeline was ahead of its configuration | Added the secret and re-ran only the failed jobs (`gh run rerun --failed`) |
| Production image installed loosely-versioned dependencies while CI tested a lockfile | "Tests pass, production differs" | Dockerfiles now install against constraints exported from `uv.lock` |
| A green deploy did not prove the app was running | `az containerapp update` can succeed even if the new revision fails to start | Added the post-deploy health check |
| The public UI could start LLM calls and approve tickets without any login | Anyone with the URL could spend the Gemini quota | Added a shared-password login (`UI_PASSWORD`, stored as an Azure secret); API stays internal |
| Long-lived Azure credentials stored as a GitHub secret | A leaked secret would stay valid until rotated | Workflow supports OIDC federated login with short-lived tokens; the secret remains only as a fallback |
| Two rapid pushes could deploy out of order | The older version could end up live | Added the deploy concurrency group |

These came out of a review pass over the first working version of the pipeline, which is the point of the list:
getting to "it deploys" was the easy part.

## Secrets and security

| Secret or setting | Where it lives | Notes |
|---|---|---|
| `GITHUB_TOKEN` | Created by GitHub for each run | Used to push images; no manual setup |
| `AZURE_CREDENTIALS` | GitHub Actions secret | Service principal JSON; fallback only, replaced by OIDC |
| `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` | GitHub Actions variables | Not secret; identify the OIDC app. Setting `AZURE_CLIENT_ID` switches the pipeline to OIDC |
| `GOOGLE_API_KEY`, `DATABASE_URL`, `UI_PASSWORD` | Azure Container Apps secrets | Exposed to the app as `secretref:` environment variables, never in the image or repo |

- The Azure identity should have the **Contributor role on the one resource group only**, not the subscription.
- `.env` is git-ignored and excluded from Docker builds. The full git history was scanned for common key patterns and found clean.
- **Limits of this setup, stated plainly:** the login is one shared password, not per-user accounts or SSO, and there is
  no rate limiting. The API has no authentication of its own and relies on internal ingress. That is reasonable for a
  portfolio demo and is not a production security model.

## Cost model

Container Apps compute only runs while there is traffic (plus a short cool-down), and both apps scale to zero. The remaining services use free
tiers. Keep the Google project that issues the Gemini key on the free tier (no billing attached), so abuse hits a
quota rather than a bill. Check actual spend in Azure Cost Management; the free tiers are limits, not guarantees.

## Operating it

**Watch a deploy**
```
gh run list --branch main --limit 3
gh run watch <run-id>
```

**Check the running version**
```
az containerapp show -n api -g agentic-ops-rg --query "properties.template.containers[0].image" -o tsv
az containerapp show -n ui  -g agentic-ops-rg --query "properties.template.containers[0].image" -o tsv
```
The tag is the commit SHA that is live.

**Roll back** (re-point to the previous good SHA)
```
az containerapp update -n api -g agentic-ops-rg --image ghcr.io/<owner>/agentic-ops-api:<previous-sha>
az containerapp update -n ui  -g agentic-ops-rg --image ghcr.io/<owner>/agentic-ops-ui:<previous-sha>
```

**Read logs**
```
az containerapp logs show -n api -g agentic-ops-rg --follow
```

## Setting it up from scratch

1. Create the Azure resources, the Neon database and the Gemini key (`DEPLOY.md`, section 3).
2. Set the UI password and keep the API on internal ingress (`DEPLOY.md`, section 4).
3. Create a service principal scoped to the resource group and either store it as `AZURE_CREDENTIALS` or, better, set
   up OIDC (`DEPLOY.md`, section 5).
4. Push to `main`. The first run builds and publishes both images; the pipeline then deploys them.

## Known limitations and next steps

- **No staging environment.** A merge to `main` goes straight to the live app, protected by tests and the health check
  rather than a separate pre-production stage.
- **The health check is shallow.** The API is internal, so the pipeline confirms it provisioned but cannot call it; the
  UI health endpoint does not prove the UI can reach the API. A smoke test through the UI would close that gap.
- **No automatic rollback.** A failed health check fails the run and leaves the broken revision in place. Rolling back
  is a manual command (above).
- **The vector index is rebuilt on cold start**, because it lives in the container. The first investigation after an
  idle period re-embeds the runbooks. Azure Files storage would avoid it.
- **Model evals are manual.** They need a local model and take about 20 minutes, so they are not in CI.
- **Action versions are pinned to tags, not commit SHAs**, and there is no automated dependency update bot yet.

## Questions a reviewer might ask

**Why deploy by commit SHA instead of `:latest`?** `:latest` moves, so you cannot tell what is running or go back. A
SHA tag identifies one build, and a rollback is the same update command with an older tag.

**How do you know production runs what you tested?** The Dockerfiles install against pins exported from the same
`uv.lock` that CI syncs, and the image is built from the commit that passed the tests.

**What if the deploy breaks the app?** The health check fails the run, and the previous image tag is one `az containerapp
update` away. Because the API and UI deploy separately, you can also roll back just one.

**Where are the secrets, and could a pull request leak them?** In Azure and GitHub secret stores, never in the repo or
image. The deploy job runs only for pushes to `main`, and pull requests from forks get no secrets.

**Why not Kubernetes in the cloud?** It is supported (`k8s/` runs locally), but Container Apps gives scale-to-zero and a
free grant, while a managed Kubernetes cluster has a standing cost. The images are the same either way.

**What would you change for real production?** A staging environment with a smoke test, per-user authentication in front
of both services, OIDC only (no stored credentials), automatic rollback, persistent index storage, and the evals run on
a schedule.
