"""Human approval gate and ticket filing (added to the graph when approval=True).

Flow: plan_ticket -> approval_gate (pauses for a human) -> file_ticket | declined

The reviewer may approve, reject, edit the title, or pick a different candidate runbook.
Fix steps are always copied from a runbook file by code, never written by the model.

Note: LangGraph re-runs a paused node from its first line when it resumes, so the
gate contains nothing but the interrupt. The write action lives in its own node.
"""
import time
import uuid
from langgraph.graph import END
from langgraph.types import interrupt


def _describe(a: dict, runbook: str, steps: list[str], note: str = "") -> str:
    text = (f"Runbook: {runbook}\n"
            f"Root cause hypothesis: {a['root_cause_hypothesis']}\n"
            "Evidence:\n" + "\n".join(f"- Log {i}: {e}" for i, e in zip(a.get("citations", []), a["evidence"])) + "\n"
            "Proposed fix:\n" + "\n".join(f"- {s}" for s in steps) + "\n"
            f"Model confidence: {a['confidence']} (answer valid: {a['valid']})")
    return (text + ("\n" + note if note else ""))[:2000]


def add_approval(g, call, items):
    def _trace(state, text: str) -> list[str]:
        return state.get("trace", []) + [text]

    async def plan_ticket(state) -> dict:
        a, iid = state["analysis"], state["incident_id"]
        if a.get("declined") or a["chosen_runbook"] == "NONE":
            title = f"{iid}: {state['alert']['title']} (NEEDS MANUAL TRIAGE - no runbook matched)"
            description = _describe(
                a, "NONE", a["proposed_fix"],
                note="The model considered the candidate runbooks below and judged that none of them "
                     "matched the evidence well enough, rather than forcing a guess. "
                     f"Candidates considered: {', '.join(state['candidates'])}.")
        else:
            title = f"{iid}: {state['alert']['title']} (suspected: {a['chosen_runbook']})"
            description = _describe(a, a["chosen_runbook"], a["proposed_fix"])
        draft = {"incident_id": iid, "title": title[:120], "description": description,
                 "severity": state["alert"]["severity"]}
        return {"review_id": uuid.uuid4().hex, "issued": time.time(), "ticket_draft": draft, "trace": _trace(state, "plan_ticket: draft ready")}

    def approval_gate(state) -> dict:
        a = state["analysis"]
        decision = interrupt({
            "question": "Create this ticket?",
            "ticket": state["ticket_draft"],
            "confidence": a["confidence"], "answer_valid": a["valid"],
        })
        # anything other than an explicit approved=True counts as a rejection
        if not isinstance(decision, dict):
            decision = {}
        decision["approved"] = decision.get("approved") is True
        return {"approval": decision,
                "trace": _trace(state, f"approval_gate: {'approved' if decision['approved'] else 'rejected'}")}

    async def file_ticket(state) -> dict:
        a, iid = state["analysis"], state["incident_id"]
        decision = state["approval"]
        draft = dict(state["ticket_draft"])

        override = decision.get("runbook")
        if override and override != a["chosen_runbook"] and override in state["runbooks"]:
            from src.agents.graph import _fix_steps   # imported here because graph.py imports this module
            steps = _fix_steps(state["runbooks"][override]) or ["See the runbook's Fix section"]
            draft["title"] = f"{iid}: {state['alert']['title']} (reviewer chose: {override})"[:120]
            draft["description"] = _describe(
                a, override, steps,
                note=f"Reviewer chose {override}; the model had suggested {a['chosen_runbook']}. "
                     "The hypothesis above was written for the model's choice.")
        for key in ("title", "severity"):               # the human may edit these two
            if decision.get(key):
                draft[key] = decision[key]

        existing = [t for t in items(await call("list_tickets")) if t.get("incident_id") == iid]
        if existing:                                    # never file the same incident twice
            return {"ticket": existing[0], "outcome": "already_filed",
                    "trace": _trace(state, f"file_ticket: {existing[0]['ticket_id']} already exists")}
        try:
            raw = await call("create_ticket", **draft)
            ticket = items(raw)[0]
            if not ticket.get("ticket_id") or ticket.get("incident_id") != iid:
                raise ValueError("Invalid ticket")
        except Exception:                               # the tool refused (for example bad severity)
            return {"outcome": "ticket_failed",
                    "trace": _trace(state, "file_ticket: write unconfirmed, check ticket storage before retry")}
        return {"ticket": ticket, "outcome": "ticket_created",
                "trace": _trace(state, f"file_ticket: created {ticket['ticket_id']}")}

    def declined(state) -> dict:
        return {"outcome": "rejected", "trace": _trace(state, "declined: no ticket created")}

    def route(state) -> str:
        return "file_ticket" if state["approval"]["approved"] else "declined"

    g.add_node("plan_ticket", plan_ticket)
    g.add_node("approval_gate", approval_gate)
    g.add_node("file_ticket", file_ticket)
    g.add_node("declined", declined)
    g.add_edge("plan_ticket", "approval_gate")
    g.add_conditional_edges("approval_gate", route, {"file_ticket": "file_ticket", "declined": "declined"})
    g.add_edge("file_ticket", END)
    g.add_edge("declined", END)