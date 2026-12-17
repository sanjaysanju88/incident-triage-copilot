
import asyncio

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from src.agents.graph import build_graph
from tests.fakes import ScriptedLLM, answer, decline_answer, make_tools


def scenario(tmp_path, steps, llm_factory=None):
    """steps: async function(graph, tickets, db) run inside one event loop."""
    tools, tickets, _ = make_tools()
    db = str(tmp_path / "checkpoints.sqlite")

    async def main():
        async with AsyncSqliteSaver.from_conn_string(db) as saver:
            llm = llm_factory() if llm_factory else ScriptedLLM(answer())
            graph = build_graph(tools, llm, approval=True, checkpointer=saver)
            return await steps(graph, tickets, db)
    return asyncio.run(main())


def cfg(thread):
    return {"configurable": {"thread_id": thread}, "recursion_limit": 40}


async def start(graph, thread="A"):
    await graph.ainvoke({"incident_id": "INC-001", "attempts": 0}, cfg(thread))


def test_run_pauses_at_the_gate_and_creates_nothing(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        snap = await graph.aget_state(cfg("A"))
        assert snap.next == ("approval_gate",) and tickets == []
    scenario(tmp_path, steps)


def test_approval_creates_one_ticket(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        await graph.ainvoke(Command(resume={"approved": True}), cfg("A"))
        values = (await graph.aget_state(cfg("A"))).values
        assert values["outcome"] == "ticket_created" and len(tickets) == 1
        assert "suspected: memory_leak" in tickets[0]["title"]
        assert "Restart pods one at a time." in tickets[0]["description"]
    scenario(tmp_path, steps)


def test_rejection_and_garbage_replies_create_nothing(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph, "A")
        await graph.ainvoke(Command(resume={"approved": False}), cfg("A"))
        await start(graph, "B")
        await graph.ainvoke(Command(resume="yes please"), cfg("B"))
        await start(graph, "C")
        await graph.ainvoke(Command(resume={"approved": "true"}), cfg("C"))   # a string is not True
        outcomes = [(await graph.aget_state(cfg(t))).values["outcome"] for t in "ABC"]
        assert outcomes == ["rejected"] * 3 and tickets == []
    scenario(tmp_path, steps)


def test_same_incident_is_never_filed_twice(tmp_path):
    async def steps(graph, tickets, db):
        for thread in ("A", "B"):
            await start(graph, thread)
            await graph.ainvoke(Command(resume={"approved": True}), cfg(thread))
        assert len(tickets) == 1
        assert (await graph.aget_state(cfg("B"))).values["outcome"] == "already_filed"
    scenario(tmp_path, steps)


def test_reviewer_can_pick_another_candidate_runbook(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        await graph.ainvoke(Command(resume={"approved": True, "runbook": "oom_killed_container"}), cfg("A"))
        ticket = tickets[0]
        assert "reviewer chose: oom_killed_container" in ticket["title"]
        assert "Raise the memory limit." in ticket["description"]          # steps from the chosen file
        assert "Restart pods one at a time." not in ticket["description"]  # not the model's runbook
        assert "Reviewer chose oom_killed_container" in ticket["description"]
    scenario(tmp_path, steps)


def test_unknown_runbook_override_is_ignored(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        await graph.ainvoke(Command(resume={"approved": True, "runbook": "not_a_runbook"}), cfg("A"))
        assert "suspected: memory_leak" in tickets[0]["title"]
    scenario(tmp_path, steps)


def test_title_edit_is_applied(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        await graph.ainvoke(Command(resume={"approved": True, "title": "My own title"}), cfg("A"))
        assert tickets[0]["title"] == "My own title"
    scenario(tmp_path, steps)


def test_a_refused_ticket_is_reported_not_crashed(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        await graph.ainvoke(Command(resume={"approved": True, "severity": "critical"}), cfg("A"))
        assert (await graph.aget_state(cfg("A"))).values["outcome"] == "ticket_failed" and tickets == []
    scenario(tmp_path, steps)


def test_paused_incident_survives_a_restart(tmp_path):
    tools, tickets, _ = make_tools()
    db = str(tmp_path / "checkpoints.sqlite")

    async def first_process():
        async with AsyncSqliteSaver.from_conn_string(db) as saver:
            graph = build_graph(tools, ScriptedLLM(answer()), approval=True, checkpointer=saver)
            await start(graph)

    async def second_process():
        async with AsyncSqliteSaver.from_conn_string(db) as saver:
            llm = ScriptedLLM(answer())
            graph = build_graph(tools, llm, approval=True, checkpointer=saver)
            assert (await graph.aget_state(cfg("A"))).next == ("approval_gate",)
            await graph.ainvoke(Command(resume={"approved": True}), cfg("A"))
            assert llm.calls == 0          # the analysis was not repeated

    asyncio.run(first_process())
    asyncio.run(second_process())
    assert len(tickets) == 1


def test_declined_analysis_files_an_escalation_ticket_on_approval(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        await graph.ainvoke(Command(resume={"approved": True}), cfg("A"))
        ticket = tickets[0]
        assert "NEEDS MANUAL TRIAGE" in ticket["title"]
        assert "escalate" in ticket["description"].lower()
        assert "memory_leak" in ticket["description"]
    scenario(tmp_path, steps, llm_factory=lambda: ScriptedLLM(decline_answer()))


def test_reviewer_can_override_a_decline_with_a_specific_runbook(tmp_path):
    async def steps(graph, tickets, db):
        await start(graph)
        await graph.ainvoke(Command(resume={"approved": True, "runbook": "memory_leak"}), cfg("A"))
        ticket = tickets[0]
        assert "reviewer chose: memory_leak" in ticket["title"]
        assert "Restart pods one at a time." in ticket["description"]
    scenario(tmp_path, steps, llm_factory=lambda: ScriptedLLM(decline_answer()))
