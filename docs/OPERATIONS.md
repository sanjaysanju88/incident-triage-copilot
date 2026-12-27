# Incident Triage Copilot | operator guide

Based on bb2f12e. Use a new state directory or back up existing checkpoints first. Old paused drafts have no revision ID and must be reset and investigated again.

## Local setup

Use Python 3.12 and uv from the project root. In PowerShell, create a personal token for a local demo in terminal one. Keep this terminal open. Copy the printed token into the Streamlit sidebar. For shared use assign each person a unique random token and put the JSON in a secret store. Use TLS outside localhost.

~~~powershell
uv sync --frozen
$token = uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:TRIAGE_USERS = @{local=@{role="admin"; token=$token}} | ConvertTo-Json -Compress
$token
ollama pull llama3.2
ollama pull nomic-embed-text
uv run python -m src.rag.ingest
uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000
~~~

In a second terminal run `uv run streamlit run src/ui/app.py`. For lexical search alone set SEARCH_MODE=bm25 before starting the API and skip embedding download and ingestion. Set REWRITE_ENABLED=0 to skip optional expansion. The analysis still needs a chat model. The default rewrite cache is off because its keys include raw inputs. Enable it only for synthetic data with REWRITE_CACHE_ENABLED=1.

## Access and recovery

TRIAGE_USERS maps names to objects with role and token. Tokens require at least 24 characters. Only /health is public. Use Authorization with Bearer followed by the token. Viewers (viewer) read, reviewers (reviewer) can investigate and decide, administrators (admin) can also reset and prune. Refresh after a conflict. A decision requires a strict boolean approved and the review_id from the current incident. Supply reason for overrides. REVIEW_SECONDS defaults to 86400. Reject or reset expired reviews. Check actual ticket storage before retrying a failed write. No automated remediation runs.

GET /ready probes MCP tools, the checkpoint store and index counts. Compare indexed with chunks and rebuild after corpus or embedding changes. A nonempty lexical corpus can be ready with zero vectors. This probe does not call the chat provider. TOOL_TIMEOUT defaults to 45 seconds per tool call. Reads can retry once on connection errors or timeouts.

POST /maintenance/prune removes completed threads older than RETENTION_DAYS (default 30, minimum 1). Schedule explicitly if needed. It scans checkpoint history. The triage_reviews table persists request and completion events independently with actor, revision, decision, notes and a snapshot digest. Restrict database access and set separate retention for audit events and tickets. A requested event without completion requires reconciliation. Local writers share a SQLite lock file beside each resource. Use a shared PostgreSQL database for replicas. Keep local files on a filesystem with working locks.

Operation logs contain timing, status, attempt and token counts when available. No raw tool payloads are needed for these logs. Keep external tracing disabled for sensitive data unless separately redacted. Checkpoints, ticket content and review notes can contain incident data.

## Verification and interpretation

~~~powershell
uv run pytest tests -q
uv run python -m evals.diagnostics
uv run python -m evals.diagnostics --blind
uv run python -m evals.diagnostics --vectors
uv run python -m evals.run_graph_eval nopast fresh
~~~

The first three commands work offline with dependencies installed. Vector and model evaluation require configured providers and may consume quota. Set INPUT_PER_M and OUTPUT_PER_M for analysis token cost estimates in USD. These exclude embeddings and rewrites. New graph runs use a source, corpus and configuration digest so older cached results stay separate. Review citations and wrong high confidence choices manually. A text match cannot prove causality.

| BM25 on 30 original synthetic incidents | Hit@1 | Hit@3 | Hit@5 | MRR@5 | nDCG@5 |
|---|---:|---:|---:|---:|---:|
| Before diagnostic sections | 9 | 16 | 17 | .4122 | .4514 |
| With 25 diagnostic sections | 10 | 15 | 17 | .4278 | .4628 |

See evals/baseline_bm25.json and evals/dev_report.json for per-case rankings, timings and historical error groups. All 25 guides have Fix sections. Seventeen incidents lacked an exact label token in their cause logs. This is a review queue, not a label verdict. INC-001 for example gives connection and memory counts without autoscaler events. Collect those observations before asserting a scaling failure. Original labels stay unchanged for comparability.

SEARCH_DEPTH controls chunk depth, RRF_K controls fusion and SEARCH_SECTIONS optionally limits returned sections by comma-separated heading after ranking. Depth 10, 20 and 40 tied for BM25. Default 20 retained. Review the new 12-case synthetic set separately. Nine positive queries include two with multiple accepted labels. Three have no expected match. Two of those still returned lexical candidates. Retrieval alone cannot decide applicability. These examples were authored alongside the guide updates and are unsuitable as independent evidence of generalization. Reserve fresh, externally reviewed incidents for that purpose.

## Local verification follow-up

The saved development report includes the 150-chunk nomic-embed-text index. The same 30 original cases were searched without rewriting. Results are counts out of 30.

| Search | First | Top three | Top five | MRR@5 |
|---|---:|---:|---:|---:|
| BM25 | 10 | 15 | 17 | .4278 |
| Vector | 8 | 12 | 14 | .3389 |
| Hybrid depth 20, RRF 60 | 12 | 13 | 15 | .4261 |
| Hybrid depth 20, RRF 10 | 11 | 13 | 16 | .4161 |
| Hybrid depth 40, RRF 30 | 11 | 13 | 16 | .4161 |

Hybrid won first position. BM25 covered more expected labels among five candidates. Do not infer a diagnosis improvement from either metric. A disposable PostgreSQL 16 instance passed checkpoint setup and read, six contenders for one incident lock, and eight concurrent creates returning one ticket. On Windows this database check used a selector event loop because async psycopg rejected the default Proactor loop. Use Linux containers for combined PostgreSQL and subprocess MCP operation.

Set OLLAMA_CPU_ONLY=1 for chat inference if CUDA cannot initialize. This leaves embeddings on the provider default. Azure rollout now requires an API secret named triage-users. Prepare it before merging. Confirm the API readiness response and a signed-in UI session after deployment.

## Model comparison

Run `uv run python -m evals.compare_models` once per provider with LLM_PROVIDER set to ollama or gemini. Gemini needs the cloud extras and a Google key and can consume billable quota. The command uses the 30 synthetic cases and calls the read tools in process, with BM25 only, no rewriting and no past incidents. Interrupted runs resume from per-case files. This isolates model selection from changes to embeddings and excludes MCP transport latency. The production workflow can use different retrieval and context settings.
