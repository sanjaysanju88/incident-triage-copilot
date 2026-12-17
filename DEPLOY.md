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
     --env-vars API_URL=http://api
   ```
   *(In Azure Container Apps, internal ingress apps on the same environment are reachable by app name, e.g. `http://api`.)*
