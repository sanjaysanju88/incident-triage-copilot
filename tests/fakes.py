"""In-memory stand-ins for the MCP tools and the model, so tests need no Ollama and no real data."""
import json
from types import SimpleNamespace

RUNBOOKS = {
    "memory_leak": "# Memory Leak\n\n## Symptoms\n- heap grows\n\n## Fix\n- Restart pods one at a time.\n"
                   "- Capture a heap dump first.\n\n## Rollback / risk\n- Requires human approval before any restart.\n",
    "oom_killed_container": "# OOMKilled\n\n## Symptoms\n- exit 137\n\n## Fix\n- Raise the memory limit.\n"
                            "- Find the leaking process.\n\n## Rollback / risk\n- Requires human approval.\n",
    "high_api_latency": "# High API Latency\n\n## Symptoms\n- slow\n\n## Fix\n- Roll back the last deploy.\n",
}
RETRIEVAL_ORDER = ["memory_leak", "oom_killed_container", "high_api_latency"]
CAUSE_LOGS = ["checkout-pod-3: heap usage 91% (1.8 GB of 2 GB), full GC running every 4s",
              "checkout-pod-3: container restarted, last state OOMKilled"]
LOG_LINES = ["2026-11-24T01:10Z ALERT checkout-api p95_latency_ms=800 baseline_ms=200 error_rate_pct=19"] + [
    f"2026-11-24T01:1{i + 1}Z {line}" for i, line in enumerate(CAUSE_LOGS)]
ALERT = {"incident_id": "INC-001", "title": "Slow pages and restarts", "service": "checkout-api",
         "severity": "P1",
         "alert_text": "checkout-api p95 latency 800 ms (baseline 200 ms) since 2026-11-24T01:10Z, "
                       "error rate 19%. Pages get slower through the day."}
PAST = {"incident_id": "INC-009", "title": "Old case", "service": "x", "severity": "P3",
        "root_cause": "A cache never evicted entries.", "resolution": "Added a size limit.", "match_score": 3.2}


def blocks(items):
    """MCP results arrive as text blocks. Lists give one block per item."""
    return [{"type": "text", "text": i if isinstance(i, str) else json.dumps(i)} for i in items]


class FakeTool:
    def __init__(self, name, fn):
        self.name, self._fn = name, fn

    async def ainvoke(self, args):
        return self._fn(**args)


def make_tools(retrieval_order=None, past_enabled=True):
    order = retrieval_order or RETRIEVAL_ORDER
    tickets: list[dict] = []
    calls: list[str] = []

    def tool(name):
        def deco(fn):
            def wrapped(**kw):
                calls.append(name)
                return fn(**kw)
            return FakeTool(name, wrapped)
        return deco

    @tool("get_alert")
    def get_alert(incident_id): return blocks([{**ALERT, "incident_id": incident_id}])

    @tool("get_metrics")
    def get_metrics(incident_id): return blocks([{"service": "checkout-api", "p95_latency_ms": 800,
                                                  "baseline_latency_ms": 200, "error_rate_pct": 19}])

    @tool("search_logs")
    def search_logs(incident_id, query="", limit=20): return blocks(LOG_LINES)

    @tool("search_runbooks")
    def search_runbooks(query, limit=4):
        return blocks([{"runbook": n, "best_matching_section": "Symptoms", "snippet": "..."} for n in order])

    @tool("get_runbook")
    def get_runbook(runbook_name): return blocks([RUNBOOKS[runbook_name]])

    @tool("search_past_incidents")
    def search_past(query, current_incident_id, limit=3):
        assert past_enabled, "past incidents must not be queried when disabled"
        return blocks([PAST])

    @tool("list_open_alerts")
    def list_open_alerts():
        return blocks([{"incident_id": i, "service": "checkout-api", "severity": "P1",
                        "alert_text": ALERT["alert_text"]} for i in ("INC-001", "INC-002", "INC-003")])

    @tool("list_tickets")
    def list_tickets(): return blocks(tickets)

    @tool("create_ticket")
    def create_ticket(incident_id, title, description, severity):
        if severity not in ("P1", "P2", "P3"):
            return blocks(["Error executing tool create_ticket: severity must be exactly P1, P2 or P3."])
        ticket = {"ticket_id": f"TCK-{len(tickets) + 1:03}", "incident_id": incident_id, "title": title,
                  "description": description, "severity": severity, "status": "open"}
        tickets.append(ticket)
        return blocks([ticket])

    names = [get_alert, get_metrics, search_logs, search_runbooks, get_runbook, search_past,
             list_open_alerts, list_tickets, create_ticket]
    return names, tickets, calls


def answer(runbook="memory_leak", confidence="medium", evidence=None, comparison=None):
    evidence = evidence or [CAUSE_LOGS[0]]
    comparison = comparison or f"{runbook} fits the rising heap better than oom_killed_container."
    return (f"COMPARISON: {comparison}\nRUNBOOK: {runbook}\nROOT CAUSE: Heap grows until pods restart.\n"
            f"EVIDENCE: {' | '.join(evidence)}\nCONFIDENCE: {confidence}")


class ScriptedLLM:
    """Returns the given replies in order, then repeats the last one. Counts calls and keeps prompts."""
    def __init__(self, *replies):
        self.replies, self.calls, self.prompts = list(replies), 0, []

    async def ainvoke(self, prompt):
        self.prompts.append(prompt)
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        return SimpleNamespace(content=reply)

def decline_answer(evidence=None, comparison=None, confidence="medium"):
    """A model answer that declines to pick any candidate."""
    evidence = evidence or [CAUSE_LOGS[0]]
    comparison = comparison or "memory_leak and oom_killed_container both look close but neither fits."
    return (f"COMPARISON: {comparison}\nRUNBOOK: NONE\nROOT CAUSE: The evidence does not clearly match "
            f"any of the five candidates.\nEVIDENCE: {' | '.join(evidence)}\nCONFIDENCE: {confidence}")
