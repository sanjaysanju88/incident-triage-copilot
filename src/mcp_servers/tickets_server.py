"""MCP server: past incidents (read) and tickets (write).

Read tools:  search_past_incidents, list_tickets
Write tool:  create_ticket   <- the agent must get human approval before calling this

The server does NOT enforce approval. The LangGraph workflow does (Week 3).
Past incidents never include the expected_runbook label.

Run directly (stdio transport):
    python -m src.mcp_servers.tickets_server
"""
import json
from src.controls import exclusive
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from rank_bm25 import BM25Plus

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError
except ModuleNotFoundError:  # mcp 2.x renamed FastMCP to MCPServer
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError

ROOT = Path(__file__).resolve().parents[2]
INCIDENT_DIR = ROOT / "data" / "incidents"
TICKET_FILE = Path(os.getenv("TICKETS_FILE", ROOT / "data" / "tickets" / "tickets.json"))
ID_PATTERN = re.compile(r"^INC-\d{3}$")

mcp = _Server("tickets")


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _past_incidents() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8"))
            for p in sorted(INCIDENT_DIR.glob("incident_*.json"))]


def _pg_conn():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        return None
    try:
        import psycopg
    except ImportError as exc:
        raise RuntimeError("Install cloud extras to use Postgres tickets: uv sync --extra cloud") from exc
    conn = psycopg.connect(database_url)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS tickets (
            id SERIAL PRIMARY KEY,
            ticket_id TEXT NOT NULL UNIQUE,
            incident_id TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            severity TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )"""
    )
    conn.commit()
    return conn


def _read_tickets() -> list[dict]:
    conn = _pg_conn()
    if conn is not None:
        try:
            with conn:
                rows = conn.execute(
                    "SELECT ticket_id, incident_id, title, description, severity, status, created_at "
                    "FROM tickets ORDER BY id"
                ).fetchall()
        finally:
            conn.close()
        return [
            {
                "ticket_id": r[0], "incident_id": r[1], "title": r[2],
                "description": r[3], "severity": r[4], "status": r[5], "created_at": r[6],
            }
            for r in rows
        ]
    if not TICKET_FILE.exists():
        return []
    return json.loads(TICKET_FILE.read_text(encoding="utf-8"))


@mcp.tool()
def search_past_incidents(query: str, current_incident_id: str, limit: int = 3) -> list[dict]:
    """Search resolved past incidents by keywords and return their root cause
    and resolution. Pass the id of the incident you are investigating as
    current_incident_id (for example INC-001) so it is excluded from the results.
    limit must be between 1 and 10."""
    if not ID_PATTERN.match(current_incident_id):
        raise ToolError(f"Invalid current_incident_id '{current_incident_id}'. Expected format INC-001.")
    if not 1 <= limit <= 10:
        raise ToolError("limit must be between 1 and 10.")
    if not query.strip():
        raise ToolError("query must not be empty.")

    pool = [i for i in _past_incidents() if i["id"] != current_incident_id]
    corpus = [_tokens(f"{i['title']} {i['root_cause']} {i['resolution']}") for i in pool]
    scores = BM25Plus(corpus).get_scores(_tokens(query))
    ranked = sorted(zip(scores, pool), key=lambda pair: pair[0], reverse=True)

    return [{"incident_id": i["id"], "title": i["title"], "service": i["service"],
             "severity": i["severity"], "root_cause": i["root_cause"],
             "resolution": i["resolution"], "match_score": round(float(s), 2)}
            for s, i in ranked[:limit] if s > 0]


@mcp.tool()
def list_tickets() -> list[dict]:
    """List all tickets created so far."""
    return _read_tickets()


@mcp.tool()
def create_ticket(incident_id: str, title: str, description: str, severity: str) -> dict:
    """Create a follow-up ticket for an incident. THIS IS A WRITE ACTION and
    requires human approval before it is called. severity must be P1, P2 or P3."""
    if not ID_PATTERN.match(incident_id):
        raise ToolError(f"Invalid incident_id '{incident_id}'. Expected format INC-001.")
    if severity not in ("P1", "P2", "P3"):
        raise ToolError("severity must be exactly P1, P2 or P3.")
    if not 5 <= len(title) <= 120:
        raise ToolError("title must be between 5 and 120 characters.")
    if not 10 <= len(description) <= 2000:
        raise ToolError("description must be between 10 and 2000 characters.")

    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    conn = _pg_conn()
    if conn is not None:
        try:
            with conn:
                conn.execute("SELECT pg_advisory_xact_lock(7094, %s)", (int(incident_id[4:]),))
                row = conn.execute("SELECT ticket_id, incident_id, title, description, severity, status, created_at FROM tickets WHERE incident_id=%s LIMIT 1", (incident_id,)).fetchone()
                if row:
                    return dict(zip("ticket_id incident_id title description severity status created_at".split(), row))
                next_id = conn.execute(
                    "SELECT nextval(pg_get_serial_sequence('tickets', 'id'))"
                ).fetchone()[0]
                ticket = {
                    "ticket_id": f"TCK-{next_id:03}",
                    "incident_id": incident_id,
                    "title": title.strip(),
                    "description": description.strip(),
                    "severity": severity,
                    "status": "open",
                    "created_at": created_at,
                }
                conn.execute(
                    "INSERT INTO tickets (id, ticket_id, incident_id, title, description, severity, status, created_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                    (next_id, ticket["ticket_id"], ticket["incident_id"], ticket["title"],
                     ticket["description"], ticket["severity"], ticket["status"], ticket["created_at"]),
                )
        finally:
            conn.close()
        return ticket

    with exclusive(str(TICKET_FILE) + ".lock"):
        return _append(incident_id, title, description, severity, created_at)


def _append(incident_id, title, description, severity, created_at):
    tickets = _read_tickets()
    for existing in tickets:
        if existing["incident_id"] == incident_id:
            return existing
    ticket = {
        "ticket_id": f"TCK-{len(tickets) + 1:03}",
        "incident_id": incident_id,
        "title": title.strip(),
        "description": description.strip(),
        "severity": severity,
        "status": "open",
        "created_at": created_at,
    }
    tickets.append(ticket)
    TICKET_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = TICKET_FILE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(tickets, indent=2), encoding="utf-8")
    temp.replace(TICKET_FILE)
    return ticket


if __name__ == "__main__":
    mcp.run()  # stdio transport; never print() to stdout here