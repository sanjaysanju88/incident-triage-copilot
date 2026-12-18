r"""FastAPI service: investigate incidents, pause for human approval, file tickets.

Run from the project root (venv active, Ollama running):
    uvicorn src.api.main:app --port 8000

Every incident has one LangGraph thread (thread id = incident id). The thread is stored in
data\checkpoints.sqlite, so a paused incident survives a server restart.
"""
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from pydantic import BaseModel

from src.agents.graph import _fix_steps, _items, build_graph
from src.agents.mcp_tools import load_tools
from src.rag.providers import get_chat_model

ROOT = Path(__file__).resolve().parents[2]
DB = Path(os.getenv("CHECKPOINTS_DB", ROOT / "data" / "checkpoints.sqlite"))
ID_PATTERN = re.compile(r"^INC-\d{3}$")
log = logging.getLogger("uvicorn.error")   # shows up in `az containerapp logs`


class Decision(BaseModel):
    approved: bool
    title: str | None = None       # optional edit
    runbook: str | None = None     # optional: pick another candidate runbook


def default_llm():
    return get_chat_model(num_ctx=8192, num_predict=800)


def default_rewrite():
    from src.rag.query_rewrite import rewrite_query
    return rewrite_query


def _check_id(incident_id: str) -> None:
    if not ID_PATTERN.match(incident_id):
        raise HTTPException(422, "incident id must look like INC-001")


@asynccontextmanager
async def _open_saver(db_path: Path):
    database_url = os.getenv("DATABASE_URL") if db_path == DB else None
    if database_url:
        try:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
        except ImportError as exc:
            raise RuntimeError("Install cloud extras to use Postgres: uv sync --extra cloud") from exc
        async with AsyncPostgresSaver.from_conn_string(database_url) as saver:
            await saver.setup()
            yield saver
        return

    db_path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as saver:
        yield saver


def create_app(llm=None, rewrite=None, db_path: Path = DB, tools=None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        loaded = tools if tools is not None else await load_tools(include_write=True)
        async with _open_saver(db_path) as saver:
            app.state.saver = saver
            app.state.tools = {t.name: t for t in loaded}
            app.state.graph = build_graph(
                loaded, llm or default_llm(), approval=True, checkpointer=saver,
                rewrite=rewrite if rewrite is not None else default_rewrite())
            yield

    app = FastAPI(title="Incident triage copilot", lifespan=lifespan)

    async def view(incident_id: str) -> dict:
        snap = await app.state.graph.aget_state({"configurable": {"thread_id": incident_id}})
        values = snap.values or {}
        if not values:
            status = "new"
        elif snap.next and "approval_gate" in snap.next and values.get("analysis") and values.get("ticket_draft"):
            status = "awaiting_approval"
        elif values.get("outcome"):
            status = "done"
        else:
            status = "unknown"
        out = {"incident_id": incident_id, "status": status}
        if values.get("alert"):
            out["alert"] = values["alert"]
            out["logs"] = values.get("logs", [])
        if values.get("analysis"):
            a = values["analysis"]
            out["analysis"] = {
                "runbook": a["chosen_runbook"], "confidence": a["confidence"], "valid": a["valid"],
                "problems": a["problems"], "root_cause": a["root_cause_hypothesis"],
                "comparison": a["comparison"], "evidence": a["evidence"],
                "grounded_evidence": a["grounded_evidence"], "declined": a.get("declined", False)}
            # candidates in retrieval order, each with its fix steps (copied from the runbook file)
            out["candidates"] = {n: _fix_steps(t) for n, t in values.get("runbooks", {}).items()}
        if values.get("ticket_draft"):
            out["ticket_draft"] = values["ticket_draft"]
        out["outcome"] = values.get("outcome")
        out["ticket"] = values.get("ticket")
        out["trace"] = values.get("trace", [])
        return out

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/incidents")
    async def incidents():
        raw = await app.state.tools["list_open_alerts"].ainvoke({})
        rows = []
        for item in _items(raw):
            rows.append({**item, "status": (await view(item["incident_id"]))["status"]})
        return rows

    @app.get("/incidents/{incident_id}")
    async def get_incident(incident_id: str):
        _check_id(incident_id)
        return await view(incident_id)

    @app.post("/incidents/{incident_id}/investigate")
    async def investigate(incident_id: str):
        _check_id(incident_id)
        current = await view(incident_id)
        if current["status"] != "new":                  # already investigated: return what we have
            return current
        try:
            await app.state.graph.ainvoke(
                {"incident_id": incident_id, "attempts": 0},
                {"configurable": {"thread_id": incident_id}, "recursion_limit": 40})
        except Exception as e:
            log.exception("investigation of %s failed", incident_id)   # full traceback for the logs
            await app.state.saver.adelete_thread(incident_id)
            raise HTTPException(502, f"investigation failed: {type(e).__name__}: {str(e)[:200]}")
        return await view(incident_id)

    @app.post("/incidents/{incident_id}/decision")
    async def decide(incident_id: str, decision: Decision):
        _check_id(incident_id)
        current = await view(incident_id)
        if current["status"] != "awaiting_approval":
            raise HTTPException(409, f"incident is '{current['status']}', not awaiting approval")
        if decision.runbook and decision.runbook not in current["candidates"]:
            raise HTTPException(422, f"runbook must be one of {list(current['candidates'])}")
        resume = {"approved": decision.approved}
        if decision.title:
            resume["title"] = decision.title
        if decision.runbook:
            resume["runbook"] = decision.runbook
        await app.state.graph.ainvoke(
            Command(resume=resume),
            {"configurable": {"thread_id": incident_id}, "recursion_limit": 40})
        return await view(incident_id)

    @app.delete("/incidents/{incident_id}")
    async def reset(incident_id: str):
        """Forget this incident's run so it can be investigated again (tickets are kept)."""
        _check_id(incident_id)
        await app.state.saver.adelete_thread(incident_id)
        return await view(incident_id)

    return app


app = create_app()