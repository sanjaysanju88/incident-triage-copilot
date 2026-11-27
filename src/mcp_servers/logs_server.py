"""MCP server: read-only logs and metrics for incidents.

Exposes what an on-call engineer could see (alert text, metrics, log lines).
It never exposes expected_runbook, root_cause or resolution.

Run directly (stdio transport):
    python -m src.mcp_servers.logs_server
"""
import json
import re
from pathlib import Path

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError
except ModuleNotFoundError:  # mcp 2.x renamed FastMCP to MCPServer
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError

ROOT = Path(__file__).resolve().parents[2]
INCIDENT_DIR = ROOT / "data" / "incidents"
ID_PATTERN = re.compile(r"^INC-\d{3}$")

mcp = _Server("logs")


def _load(incident_id: str) -> dict:
    if not ID_PATTERN.match(incident_id):
        raise ToolError(f"Invalid incident_id '{incident_id}'. Expected format INC-001.")
    path = INCIDENT_DIR / f"incident_{incident_id[4:]}.json"
    if not path.exists():
        raise ToolError(f"No incident found with id {incident_id}.")
    return json.loads(path.read_text(encoding="utf-8"))


@mcp.tool()
def list_open_alerts() -> list[dict]:
    """List all open alerts with id, service, severity and the alert text.
    Use this first to see which incidents exist."""
    alerts = []
    for path in sorted(INCIDENT_DIR.glob("incident_*.json")):
        inc = json.loads(path.read_text(encoding="utf-8"))
        alerts.append({"incident_id": inc["id"], "service": inc["service"],
                       "severity": inc["severity"], "alert_text": inc["alert_text"]})
    return alerts


@mcp.tool()
def get_alert(incident_id: str) -> dict:
    """Get one alert: service, severity, title and alert text.
    incident_id looks like INC-001."""
    inc = _load(incident_id)
    return {"incident_id": inc["id"], "title": inc["title"], "service": inc["service"],
            "severity": inc["severity"], "alert_text": inc["alert_text"]}


@mcp.tool()
def get_metrics(incident_id: str) -> dict:
    """Get p95 latency, baseline latency and error rate for the incident's service.
    incident_id looks like INC-001."""
    inc = _load(incident_id)
    alert_line = next((l for l in inc["log_lines"] if " ALERT " in l), "")
    values = dict(re.findall(r"(\w+)=(\d+)", alert_line))
    return {
        "service": inc["service"],
        "p95_latency_ms": int(values.get("p95_latency_ms", 0)),
        "baseline_latency_ms": int(values.get("baseline_ms", 0)),
        "error_rate_pct": int(values.get("error_rate_pct", 0)),
    }


@mcp.tool()
def search_logs(incident_id: str, query: str = "", limit: int = 20) -> list[str]:
    """Search the incident's log lines. Case-insensitive substring match;
    an empty query returns all lines. limit must be between 1 and 50."""
    if not 1 <= limit <= 50:
        raise ToolError("limit must be between 1 and 50.")
    inc = _load(incident_id)
    q = query.lower().strip()
    lines = [l for l in inc["log_lines"] if q in l.lower()]
    return lines[:limit]


if __name__ == "__main__":
    mcp.run()  # stdio transport; never print() to stdout here