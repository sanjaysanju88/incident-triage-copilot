"""Evaluate the graph using in-process read tools, no rewriting or past incidents.

Run with python -m evals.compare_models from the root. Uses the selected
chat provider and BM25. No tickets, remote traces or production DB access.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
os.environ.update(SEARCH_MODE="bm25", LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
from evals.run_graph_eval import run_one
from src.mcp_servers import kb_server, logs_server
from src.rag.providers import get_chat_model, llm_provider


class ReadTool:
    """Adapt local server functions to the text blocks used by the graph."""

    def __init__(self, function):
        self.function = function
        self.name = function.__name__

    async def ainvoke(self, args):
        result = self.function(**args)
        items = result if isinstance(result, list) else [result]
        return [item if isinstance(item, str) else json.dumps(item) for item in items]


async def main():
    provider = llm_provider()
    llm = get_chat_model(num_ctx=8192, num_predict=300)
    tools = [ReadTool(fn) for fn in (
        logs_server.get_alert, logs_server.get_metrics, logs_server.search_logs,
        kb_server.search_runbooks, kb_server.get_runbook)]
    files = sorted(Path("data/incidents").glob("incident_*.json"))
    inputs = files + sorted(Path("data/runbooks").glob("*.md")) + sorted(Path("src").rglob("*.py"))
    settings = dict(provider=provider, model=str(llm.model), search="bm25", rewrite=False, past=False,
                    depth=os.getenv("SEARCH_DEPTH", "20"), sections=os.getenv("SEARCH_SECTIONS", ""),
                    cpu=os.getenv("OLLAMA_CPU_ONLY") == "1", cases=len(files))
    version = hashlib.sha256(json.dumps(settings,sort_keys=True).encode())
    for path in inputs + [Path(__file__), Path("evals/run_graph_eval.py")]:
        version.update(path.read_bytes())
    folder = Path("evals/results") / f"comparison_{provider}_{version.hexdigest()[:12]}"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text(json.dumps(settings, indent=2), encoding="utf8")
    rows = []
    for path in files:
        incident = json.loads(path.read_text(encoding="utf8"))
        target = folder / (incident["id"] + ".json")
        if not target.exists():
            row = await run_one(tools, llm, None, False, incident)
            temp = target.with_suffix(".tmp")
            temp.write_text(json.dumps(row, indent=2), encoding="utf8")
            temp.replace(target)
            if provider == "gemini":
                await asyncio.sleep(5)
        rows.append(json.loads(target.read_text(encoding="utf8")))
        print(rows[-1]["id"], rows[-1]["chosen"], flush=True)
    print("Correct",sum(r["correct"] for r in rows),"of",len(rows))


if __name__ == "__main__":
    asyncio.run(main())
