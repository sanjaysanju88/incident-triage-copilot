import asyncio

from src.agents.graph import _fix_steps, build_graph, check_answer
from tests.fakes import CAUSE_LOGS, LOG_LINES, RUNBOOKS, ScriptedLLM, answer, decline_answer, make_tools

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
    assert a["valid"] is False and a["confidence"] == "low" and a["chosen_runbook"] == "NONE"


def test_past_incidents_can_be_hidden():
    state, calls = run_graph(ScriptedLLM(answer()), use_past=False, past_enabled=False)
    assert state["past_incidents"] == [] and "search_past_incidents" not in calls


def test_model_can_decline_when_nothing_fits():
    data, problems = check_answer(decline_answer(), NAMES, LOG_LINES, RUNBOOKS)
    assert problems == []
    assert data["chosen_runbook"] == "NONE"
    assert data["declined"] is True
    assert "escalate" in " ".join(data["proposed_fix"]).lower()


def test_decline_still_requires_grounded_evidence():
    text = decline_answer(evidence=["Specific log lines that support the hypothesis"])
    _, problems = check_answer(text, NAMES, LOG_LINES, RUNBOOKS)
    assert any("EVIDENCE" in p for p in problems)


def test_decline_still_requires_naming_two_candidates():
    text = decline_answer(comparison="Nothing fits, I decline.")
    _, problems = check_answer(text, NAMES, LOG_LINES, RUNBOOKS)
    assert any("COMPARISON" in p for p in problems)


def test_a_fix_line_after_none_is_still_ignored():
    text = decline_answer() + "\nFIX: use memory_leak anyway"
    data, _ = check_answer(text, NAMES, LOG_LINES, RUNBOOKS)
    assert "use memory_leak anyway" not in " ".join(data["proposed_fix"])


def test_graph_end_to_end_with_a_declining_model():
    state, _ = run_graph(ScriptedLLM(decline_answer()))
    a = state["analysis"]
    assert a["declined"] is True and a["chosen_runbook"] == "NONE"


def test_low_confidence_decline_retries_without_fetching_none_runbook():
    llm = ScriptedLLM(decline_answer(evidence=CAUSE_LOGS, confidence="low"),
                      decline_answer(evidence=CAUSE_LOGS, confidence="medium"))
    state, _ = run_graph(llm)
    a = state["analysis"]
    assert state["attempts"] == 2
    assert "NONE" not in state["candidates"]
    assert a["declined"] is True and a["chosen_runbook"] == "NONE" and a["valid"] is True


def test_model_reply_as_a_list_of_content_blocks_is_accepted():
    """Gemini returns content blocks instead of a string; the analysis must come out the same."""
    state, _ = run_graph(ScriptedLLM([{"type": "text", "text": answer()}]))
    a = state["analysis"]
    assert a["chosen_runbook"] == "memory_leak" and a["valid"] is True


def test_partial_and_fabricated_quotes_cannot_pass():
    for quotes in [["heap"], [CAUSE_LOGS[0], "made up"]]:
        state, _ = run_graph(ScriptedLLM(answer(evidence=quotes)))
        assert state["analysis"]["declined"] and not state["analysis"]["valid"]


def test_empty_retrieval():
    tools, _, _ = make_tools()
    next(t for t in tools if t.name=="search_runbooks")._fn = lambda **kw: []
    model = ScriptedLLM(answer())
    state = asyncio.run(build_graph(tools, model).ainvoke({"incident_id":"INC-001"}))
    assert state["analysis"]["declined"] and model.calls == 0


def test_timeout_budget_and_malformed_data():
    from src.controls import measured
    from src.agents.graph import _one
    import pytest
    calls = []
    async def slow():
        calls.append(1)
        await asyncio.sleep(1)
    with pytest.raises(TimeoutError):
        asyncio.run(measured("read", slow, .001, 1))
    assert len(calls) == 2
    with pytest.raises(RuntimeError):
        _one("not JSON")
