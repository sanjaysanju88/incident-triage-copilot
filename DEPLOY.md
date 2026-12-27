# Deployment Guide (Free Local Docker, Kubernetes & Azure Container Apps)

## 1. Local Docker Compose (with local Ollama + SQLite)
Make sure Ollama is running on your host (`ollama pull llama3.2` and `ollama pull nomic-embed-text`):

```powershell
docker compose up --build
```
- UI: `http://localhost:8501`
- API: `http://localhost:8000/docs`
- First investigation automatically builds the Chroma runbook index inside the `chroma_data` volume if empty.

---

## 2. Local Kubernetes (Docker Desktop K8s or `kind`)
Build the images locally and apply the manifests:

```powershell
docker build -t agentic-ops-api:latest -f Dockerfile.api .
docker build -t agentic-ops-ui:latest -f Dockerfile.ui .
kubectl apply -f k8s/
kubectl get pods -w
```
- On Docker Desktop Kubernetes, open `http://localhost:8501`.
- On `kind` / `minikube`, run `kubectl port-forward svc/ui 8501:8501`.

---

## 3. Free Cloud Deployment: Azure Container Apps + Gemini + Neon Postgres ($0/month)
Azure free VMs (1 GB RAM) cannot run Ollama, and AKS worker nodes are not free after trial credits expire. **Azure Container Apps** gives a monthly always-free grant and scales to zero when idle.

1. **Create a free Neon Postgres database** (at neon.tech) and copy its connection string into `DATABASE_URL`.
2. **Create a free Gemini API key** (at aistudio.google.com) for `GOOGLE_API_KEY`.
3. **Build & push cloud images to GitHub Container Registry (`ghcr.io`, free for public repos):**
   ```powershell
   docker build --build-arg INSTALL_CLOUD=true -t ghcr.io/<your-github-user>/agentic-ops-api:latest -f Dockerfile.api .
   docker build -t ghcr.io/<your-github-user>/agentic-ops-ui:latest -f Dockerfile.ui .
   docker push ghcr.io/<your-github-user>/agentic-ops-api:latest
   docker push ghcr.io/<your-github-user>/agentic-ops-ui:latest
   ```
4. **Deploy to Azure Container Apps (`az` CLI):**
   ```powershell
   az group create -n agentic-ops-rg -l centralindia
   az containerapp env create -n agentic-ops-env -g agentic-ops-rg -l centralindia

   az containerapp create -n api -g agentic-ops-rg --environment agentic-ops-env `
     --image ghcr.io/<your-github-user>/agentic-ops-api:latest `
     --target-port 8000 --ingress internal --min-replicas 0 --max-replicas 1 `
     --secrets google-key="<GOOGLE_API_KEY>" db-url="<DATABASE_URL>" `
     --env-vars LLM_PROVIDER=gemini GEMINI_MODEL=gemini-3.5-flash-lite `
                GOOGLE_API_KEY=secretref:google-key DATABASE_URL=secretref:db-url

   az containerapp create -n ui -g agentic-ops-rg --environment agentic-ops-env `
     --image ghcr.io/<your-github-user>/agentic-ops-ui:latest `
     --target-port 8501 --ingress external --min-replicas 0 --max-replicas 1 `
     --secrets ui-password="<a long random password>" `
     --env-vars API_URL=http://api UI_PASSWORD=secretref:ui-password
   ```
   *(In Azure Container Apps, internal ingress apps on the same environment are reachable by app name, e.g. `http://api`.)*

**Cold starts:** the apps scale to zero, and the Chroma index lives inside the container, so the first
investigation after an idle period re-embeds the runbooks (a few extra seconds and a few embedding calls).
That is an accepted trade-off for $0/month; mounting an Azure Files volume would avoid it.

---

## 4. Securing the cloud deployment
Provide TRIAGE_USERS to the API as a secret. See [the operator guide](docs/OPERATIONS.md) for roles and JSON format.
Kubernetes expects secret triage-access with key users. In Azure add the JSON as a Container Apps secret named triage-users and set TRIAGE_USERS=secretref:triage-users on the API.
- **Set `UI_PASSWORD`.** The Streamlit UI then shows a login form before anything else. If you created the `ui`
  app before this was added, add the password to it:
  ```powershell
  az containerapp secret set -n ui -g agentic-ops-rg --secrets ui-password="<a long random password>"
  az containerapp update -n ui -g agentic-ops-rg --set-env-vars UI_PASSWORD=secretref:ui-password
  ```
  Locally, leave `UI_PASSWORD` unset to skip the extra shared password. Personal API tokens are still required. A shared password is basic protection for a demo, not SSO.
- **Keep the Gemini key's Google project on the free tier** (no billing account attached), so abuse hits a quota
  instead of a bill.
- **Keep `api` on internal ingress** (as in section 3) so only the UI can reach it.

---

## 5. Passwordless Azure login for GitHub Actions (OIDC)
The workflow logs in to Azure with the `AZURE_CREDENTIALS` secret by default: a long-lived service principal
password stored in GitHub. It switches to short-lived OIDC tokens automatically once the repository variable
`AZURE_CLIENT_ID` exists. One-time setup (PowerShell):

```powershell
$sub    = az account show --query id -o tsv
$tenant = az account show --query tenantId -o tsv
$app    = az ad app create --display-name agentic-ops-github | ConvertFrom-Json
az ad sp create --id $app.appId

# Contributor on the one resource group only, never the whole subscription
az role assignment create --assignee $app.appId --role Contributor `
  --scope /subscriptions/$sub/resourceGroups/agentic-ops-rg

# Trust workflow runs on the main branch of this repo
@'
{"name":"github-main","issuer":"https://token.actions.githubusercontent.com","subject":"repo:<your-github-user>/incident-triage-copilot:ref:refs/heads/main","audiences":["api://AzureADTokenExchange"]}
'@ | Set-Content credential.json
az ad app federated-credential create --id $app.id --parameters credential.json
Remove-Item credential.json

gh variable set AZURE_CLIENT_ID --body $app.appId
gh variable set AZURE_TENANT_ID --body $tenant
gh variable set AZURE_SUBSCRIPTION_ID --body $sub
```

Push to `main` once and confirm the "Azure login (OIDC)" step runs, then remove the old secret
(`gh secret delete AZURE_CREDENTIALS`) and delete the old service principal in Azure.

To audit what any service principal can do: `az role assignment list --assignee <appId> --all -o table`.

