r"""FastAPI service: investigate incidents, pause for human approval, file tickets.

Run from the project root (venv active, Ollama running):
    uvicorn src.api.main:app --port 8000

Every incident has one LangGraph thread (thread id = incident id). The thread is stored in
data\checkpoints.sqlite, so a paused incident survives a server restart.
"""
import logging
import asyncio
import hmac
import json
import sqlite3
import time
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import StrictBool, Field, ConfigDict
from src.controls import incident_lock, measured, audit
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from pydantic import BaseModel

from src.agents.graph import _one, _fix_steps, _items, build_graph
from src.agents.mcp_tools import load_tools
from src.rag.providers import get_chat_model

ROOT = Path(__file__).resolve().parents[2]
DB = Path(os.getenv("CHECKPOINTS_DB", ROOT / "data" / "checkpoints.sqlite"))
ID_PATTERN = re.compile(r"^INC-\d{3}$")
log = logging.getLogger("uvicorn.error")   # shows up in `az containerapp logs`


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    approved: StrictBool
    review_id: str | None = None
    reason: str = Field(default="", max_length=500)
    title: str | None = Field(None, min_length=5, max_length=120)       # optional edit
    runbook: str | None = None     # optional: pick another candidate runbook


def default_llm():
    return get_chat_model(num_ctx=8192, num_predict=800)


def default_rewrite():
    from src.rag.query_rewrite import rewrite_query
    return rewrite_query if os.getenv("REWRITE_ENABLED", "1") == "1" else None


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

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse({"detail": "Check decision fields and title length"}, 422)

    @app.middleware("http")
    async def protect(request: Request, call_next):
        path = request.url.path
        if path == "/health":
            return await call_next(request)
        try:
            users = json.loads(os.getenv("TRIAGE_USERS", "{}"))
            header = request.headers.get("authorization", "")
            identities = [(user, entry["role"]) for user, entry in users.items()
                          if len(entry["token"]) >= 24 and hmac.compare_digest(
                              header.encode(), ("Bearer " + entry["token"]).encode())]
            if len(identities) != 1:
                return JSONResponse({"detail": "Personal API token required"}, 401)
            request.state.actor, role = identities[0]
            request.state.role = role
            allowed = {"admin", "reviewer", "viewer"}
            if request.method != "GET":
                allowed = {"admin"} if request.method == "DELETE" else {"admin", "reviewer"}
            if role not in allowed:
                return JSONResponse({"detail": "Insufficient permissions"}, 403)
            match = re.fullmatch(r"/incidents/(INC-[0-9]{3})(?:/.*)?", path)
            if match and request.method in ("POST", "DELETE"):
                url = os.getenv("DATABASE_URL") if db_path == DB else None
                async with incident_lock(db_path, match[1], url):
                    return await call_next(request)
            return await call_next(request)
        except sqlite3.OperationalError:
            return JSONResponse({"detail": "Storage busy. Refresh before retrying."}, 503)
        except Exception as exc:
            log.error("request failed type=%s", type(exc).__name__)
            return JSONResponse({"detail": "Operation failed. Refresh and check service readiness."}, 502)

    @app.get("/ready")
    async def ready():
        await view("INC-000")
        catalog = _items(await measured("catalog", lambda: app.state.tools["list_runbooks"].ainvoke({}), 15))
        await measured("alerts", lambda: app.state.tools["list_open_alerts"].ainvoke({}), 15)
        await measured("tickets", lambda: app.state.tools["list_tickets"].ainvoke({}), 15)
        index = _one(await measured("index", lambda: app.state.tools["index_status"].ainvoke({}), 15))
        return JSONResponse({"runbooks": len(catalog), "index": index, "checkpoint": "ok"},
                            200 if catalog and index["chunks"] else 503)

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
            out["metrics"] = values.get("metrics", {})
            out["matches"] = values.get("matches", {})
            out["review_id"] = values.get("review_id")
            out["issued"] = values.get("issued", 0)
            out["review"] = values.get("approval")
            out["alert"] = values["alert"]
            out["logs"] = values.get("logs", [])
        if values.get("analysis"):
            a = values["analysis"]
            out["analysis"] = {
                "runbook": a["chosen_runbook"], "confidence": a["confidence"], "valid": a["valid"],
                "problems": a["problems"], "root_cause": a["root_cause_hypothesis"],
                "citations": a.get("citations", []), "comparison": a["comparison"], "evidence": a["evidence"],
                "grounded_evidence": a["grounded_evidence"], "declined": a.get("declined", False)}
            # candidates in retrieval order, each with its fix steps (copied from the runbook file)
            out["candidates"] = {n: _fix_steps(t) for n, t in values.get("runbooks", {}).items()}
        if values.get("ticket_draft"):
            out["ticket_draft"] = values["ticket_draft"]
        out["outcome"] = values.get("outcome")
        out["ticket"] = values.get("ticket")
        out["trace"] = values.get("trace", [])
        return out

    @app.post("/maintenance/prune")
    async def prune(request: Request):
        if request.state.role != "admin":
            raise HTTPException(403, "Admin required")
        cutoff = time.time() - max(1, int(os.getenv("RETENTION_DAYS", "30"))) * 86400
        removed = []
        url = os.getenv("DATABASE_URL") if db_path == DB else None
        async for snap in app.state.saver.alist(None):
            iid = snap.config["configurable"]["thread_id"]
            if ID_PATTERN.fullmatch(iid) and iid not in removed:
                removed.append(iid)
        deleted = []
        for iid in removed:
            async with incident_lock(db_path, iid, url):
                current = await view(iid)
                if current["status"] == "done" and (current["review"] or {}).get("at", time.time()) < cutoff:
                    await app.state.saver.adelete_thread(iid)
                    deleted.append(iid)
        return {"deleted": deleted}

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/incidents")
    async def incidents():
        raw = await measured("alerts", lambda: app.state.tools["list_open_alerts"].ainvoke({}), 20, 1)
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
            log.error("investigation %s failed type=%s", incident_id, type(e).__name__)
            await app.state.saver.adelete_thread(incident_id)
            raise HTTPException(502, "Investigation failed. Check tools and model availability.")
        return await view(incident_id)

    @app.post("/incidents/{incident_id}/decision")
    async def decide(incident_id: str, decision: Decision, request: Request):
        _check_id(incident_id)
        current = await view(incident_id)
        if current["status"] != "awaiting_approval":
            raise HTTPException(409, f"incident is '{current['status']}', not awaiting approval")
        if decision.approved and (not current.get("ticket_draft") or not current.get("analysis")):
            raise HTTPException(409, "Incomplete draft")
        if decision.runbook and decision.runbook not in current["candidates"]:
            raise HTTPException(422, f"runbook must be one of {list(current['candidates'])}")
        if not decision.review_id or decision.review_id != current["review_id"]:
            raise HTTPException(409, "Stale review. Refresh this incident.")
        if decision.approved and time.time() - current["issued"] > int(os.getenv("REVIEW_SECONDS", "86400")):
            raise HTTPException(409, "Review expired. Ask an admin to reset this incident.")
        if decision.runbook and decision.runbook != current["analysis"]["runbook"] and not decision.reason:
            raise HTTPException(422, "Explain the runbook correction")
        resume = {**decision.model_dump(exclude_none=True), "actor": request.state.actor, "at": time.time()}
        url = os.getenv("DATABASE_URL") if db_path == DB else None
        from hashlib import sha256
        snapshot = {k:current[k] for k in ("ticket_draft","analysis","logs","metrics","candidates")}
        resume["snapshot_sha256"] = sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
        await audit(db_path, url, incident_id, resume, "requested")
        log.info("decision incident=%s review=%s actor=%s approved=%s", incident_id,
                 decision.review_id, request.state.actor, decision.approved)
        if decision.title:
            resume["title"] = decision.title
        if decision.runbook:
            resume["runbook"] = decision.runbook
        await app.state.graph.ainvoke(
            Command(resume=resume),
            {"configurable": {"thread_id": incident_id}, "recursion_limit": 40})
        final = await view(incident_id)
        await audit(db_path, url, incident_id, resume, final["outcome"])
        return final

    @app.delete("/incidents/{incident_id}")
    async def reset(incident_id: str):
        """Forget this incident's run so it can be investigated again (tickets are kept)."""
        _check_id(incident_id)
        await app.state.saver.adelete_thread(incident_id)
        return await view(incident_id)

    return app


app = create_app()