"""Starts the real MCP servers as child processes and calls them like an agent would.
Uses the committed runbooks and incidents; needs no Ollama (the knowledge-base search tool is not called)."""
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def call(module: str, tool: str, args: dict | None = None, env: dict | None = None) -> str:
    params = StdioServerParameters(command=sys.executable, args=["-m", f"src.mcp_servers.{module}"],
                                   cwd=str(ROOT), env={**os.environ, **(env or {})})

    async def run():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool, args or {})
                return "\n".join(getattr(b, "text", "") for b in result.content)
    return asyncio.run(run())


def test_logs_server_returns_metrics_for_an_incident():
    metrics = json.loads(call("logs_server", "get_metrics", {"incident_id": "INC-001"}))
    assert metrics["p95_latency_ms"] > metrics["baseline_latency_ms"] > 0


def test_logs_server_rejects_bad_ids_with_a_readable_error():
    assert "Invalid incident_id" in call("logs_server", "get_metrics", {"incident_id": "banana"})
    assert "No incident found" in call("logs_server", "get_alert", {"incident_id": "INC-999"})


def test_logs_server_never_exposes_the_evaluation_labels():
    incident = json.loads((ROOT / "data" / "incidents" / "incident_001.json").read_text(encoding="utf-8"))
    output = "\n".join([call("logs_server", "get_alert", {"incident_id": "INC-001"}),
                        call("logs_server", "search_logs", {"incident_id": "INC-001"}),
                        call("logs_server", "list_open_alerts")])
    assert "expected_runbook" not in output and "root_cause" not in output
    assert incident["expected_runbook"] not in output


def test_tickets_server_validates_input_and_writes_only_to_the_given_file(tmp_path):
    env = {"TICKETS_FILE": str(tmp_path / "tickets.json")}
    bad = call("tickets_server", "create_ticket", {"incident_id": "INC-001", "title": "Valid title",
               "description": "A long enough description.", "severity": "critical"}, env)
    assert "P1, P2 or P3" in bad and not (tmp_path / "tickets.json").exists()
    ok = json.loads(call("tickets_server", "create_ticket", {"incident_id": "INC-001", "title": "Valid title",
                    "description": "A long enough description.", "severity": "P2"}, env))
    assert ok["ticket_id"] == "TCK-001" and ok["status"] == "open"
    assert json.loads((tmp_path / "tickets.json").read_text())[0]["incident_id"] == "INC-001"


def test_past_incident_search_excludes_the_current_incident(tmp_path):
    out = call("tickets_server", "search_past_incidents",
               {"query": "latency memory connections", "current_incident_id": "INC-001", "limit": 5},
               {"TICKETS_FILE": str(tmp_path / "t.json")})
    assert '"incident_id": "INC-001"' not in out and "expected_runbook" not in out


def test_knowledge_base_rejects_path_traversal_and_reads_real_runbooks():
    assert "Unknown runbook" in call("kb_server", "get_runbook", {"runbook_name": "../../.env"})
    names = call("kb_server", "list_runbooks")
    assert "memory_leak" in names
    assert call("kb_server", "get_runbook", {"runbook_name": "memory_leak"}).startswith("#")