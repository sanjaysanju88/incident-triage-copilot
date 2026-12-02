import asyncio

from src.agents.graph import _fix_steps, build_graph, check_answer
from tests.fakes import CAUSE_LOGS, LOG_LINES, RUNBOOKS, ScriptedLLM, answer, make_tools

NAMES = ["memory_leak", "oom_killed_container", "high_api_latency"]


def run_graph(llm, **kwargs):
    tools, _, calls = make_tools(past_enabled=kwargs.pop("past_enabled", True))
    graph = build_graph(tools, llm, **kwargs)
    state = asyncio.run(graph.ainvoke({"incident_id": "INC-001", "attempts": 0}))
    return state, calls


def test_fix_steps_come_from_the_fix_section_only():
    steps = _fix_steps(RUNBOOKS["memory_leak"])
    assert steps == ["Restart pods one at a time.", "Capture a heap dump first."]


def test_valid_answer_is_accepted_and_fix_is_copied_by_code():
    data, problems = check_answer(answer(), NAMES, LOG_LINES, RUNBOOKS)
    assert problems == [] and data["chosen_runbook"] == "memory_leak"
    assert data["proposed_fix"] == _fix_steps(RUNBOOKS["memory_leak"])


def test_a_fix_line_written_by_the_model_is_ignored():
    text = answer() + "\nFIX: Reformat the disk"
    data, _ = check_answer(text, NAMES, LOG_LINES, RUNBOOKS)
    assert "Reformat the disk" not in " ".join(data["proposed_fix"])


def test_placeholder_evidence_is_rejected():
    data, problems = check_answer(answer(evidence=["Specific log lines that support the hypothesis"]),
                                  NAMES, LOG_LINES, RUNBOOKS)
    assert any("EVIDENCE" in p for p in problems)


def test_invented_runbook_is_rejected():
    _, problems = check_answer(answer(runbook="made_up"), NAMES, LOG_LINES, RUNBOOKS)
    assert any("RUNBOOK" in p for p in problems)


def test_comparison_must_name_two_candidates():
    _, problems = check_answer(answer(comparison="Compare all candidates"), NAMES, LOG_LINES, RUNBOOKS)
    assert any("COMPARISON" in p for p in problems)


def test_leaked_thinking_text_is_stripped():
    data, problems = check_answer("Let me think...\n</think>\n" + answer(), NAMES, LOG_LINES, RUNBOOKS)
    assert problems == [] and data["chosen_runbook"] == "memory_leak"


def test_graph_runs_gather_then_retrieve_then_analyze():
    state, calls = run_graph(ScriptedLLM(answer()))
    assert [t.split(":")[0].split(" ")[0] for t in state["trace"]] == ["gather", "retrieve", "analyze"]
    assert state["analysis"]["chosen_runbook"] == "memory_leak"
    assert state["candidates"] == NAMES
    assert calls.index("get_alert") < calls.index("search_runbooks") < calls.index("get_runbook")


def test_prompt_shows_cause_logs_but_not_the_shared_metrics_line():
    llm = ScriptedLLM(answer())
    run_graph(llm)
    prompt = llm.prompts[0]
    assert CAUSE_LOGS[0] in prompt
    assert "p95_latency_ms=800" not in prompt


def test_low_confidence_triggers_exactly_one_retry():
    llm = ScriptedLLM(answer(confidence="low"), answer(confidence="low"))
    state, _ = run_graph(llm)
    assert state["attempts"] == 2 and llm.calls == 2


def test_unusable_answers_end_as_invalid_and_low():
    llm = ScriptedLLM("no format at all")
    state, _ = run_graph(llm)
    a = state["analysis"]
    assert a["valid"] is False and a["confidence"] == "low" and a["chosen_runbook"] in NAMES


def test_past_incidents_can_be_hidden():
    state, calls = run_graph(ScriptedLLM(answer()), use_past=False, past_enabled=False)
    assert state["past_incidents"] == [] and "search_past_incidents" not in calls