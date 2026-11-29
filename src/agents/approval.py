"""Human approval gate and ticket filing (added to the graph when approval=True).

Flow: plan_ticket -> approval_gate (pauses for a human) -> file_ticket | declined

Note: LangGraph re-runs a paused node from its first line when it resumes, so the
gate contains nothing but the interrupt. The write action lives in its own node.
"""
from langgraph.graph import END
from langgraph.types import interrupt


def add_approval(g, call, items):
    def _trace(state, text: str) -> list[str]:
        return state.get("trace", []) + [text]

    async def plan_ticket(state) -> dict:
        a, iid = state["analysis"], state["incident_id"]
        description = (
            f"Runbook: {a['chosen_runbook']}\n"
            f"Root cause hypothesis: {a['root_cause_hypothesis']}\n"
            "Evidence:\n" + "\n".join(f"- {e}" for e in a["evidence"]) + "\n"
            "Proposed fix:\n" + "\n".join(f"- {s}" for s in a["proposed_fix"]) + "\n"
            f"Model confidence: {a['confidence']} (answer valid: {a['valid']})")
        draft = {"incident_id": iid, "title": f"{iid}: {state['alert']['title']} (suspected: {a['chosen_runbook']})"[:120],
                 "description": description[:2000], "severity": state["alert"]["severity"]}
        return {"ticket_draft": draft, "trace": _trace(state, "plan_ticket: draft ready")}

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
        draft = dict(state["ticket_draft"])
        for key in ("title", "severity"):               # the human may edit these two
            if state["approval"].get(key):
                draft[key] = state["approval"][key]
        existing = [t for t in items(await call("list_tickets"))
                    if t.get("incident_id") == draft["incident_id"]]
        if existing:                                    # never file the same incident twice
            return {"ticket": existing[0], "outcome": "already_filed",
                    "trace": _trace(state, f"file_ticket: {existing[0]['ticket_id']} already exists")}
        raw = await call("create_ticket", **draft)
        try:
            ticket = items(raw)[0]
        except Exception:                               # the tool refused (for example bad severity)
            return {"outcome": "ticket_failed",
                    "trace": _trace(state, f"file_ticket: tool refused the ticket: {str(raw)[:160]}")}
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