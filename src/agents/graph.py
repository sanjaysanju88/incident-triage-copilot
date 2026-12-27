"""LangGraph workflow: gather evidence -> retrieve runbooks -> analyze -> (retry if unsure).

The graph fixes the PROCESS (what is fetched and read, in what order).
The model only makes one judgment call, in `analyze`.
"""
import asyncio
import os
from src.controls import measured
import json
import re

from langgraph.graph import END, START, StateGraph

from pydantic import ValidationError

from src.agents.approval import add_approval
from src.agents.investigator import strip_thinking
from src.agents.state import Analysis, IncidentState
from src.llm_text import reply_text

MAX_ATTEMPTS = 2
LABELS = ["COMPARISON", "RUNBOOK", "ROOT CAUSE", "EVIDENCE", "CONFIDENCE"]
N_CANDIDATES = 5  # retrieval recall caps accuracy, so show the model 5 runbooks


# ---------------------------------------------------------------- MCP helpers
def _texts(result) -> list[str]:
    """MCP tool results arrive as a list of text blocks (or a plain string)."""
    if isinstance(result, str):
        return [result]
    return [b.get("text", "") if isinstance(b, dict) else str(b) for b in result]


def _parse_json(text: str):
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Invalid MCP JSON") from exc


def _one(result) -> dict:
    return _parse_json(_texts(result)[0])


def _items(result) -> list[dict]:
    out = []
    for text in _texts(result):
        data = _parse_json(text)
        out.extend(data if isinstance(data, list) else [data])
    return out


def _symptom(alert_text: str) -> str:
    """Drop the templated metrics prefix: '<svc> p95 latency ... error rate N%. '"""
    return re.sub(r"^.*?error rate \d+%\.\s*", "", alert_text)


def _cause_logs(logs: list[str]) -> list[str]:
    lines = [l for l in logs if " ALERT " not in l]
    return [re.sub(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z\s*", "", l) for l in lines]


def parse_labelled(text: str) -> dict[str, str]:
    """Parse 'LABEL: value' blocks. Values may span several lines."""
    names = "|".join(LABELS)
    pattern = rf"^\s*({names})\s*:\s*(.*?)(?=^\s*(?:{names})\s*:|\Z)"
    found = re.finditer(pattern, strip_thinking(text), flags=re.MULTILINE | re.DOTALL)
    return {m.group(1): m.group(2).strip() for m in found}


def _split_list(value: str) -> list[str]:
    parts = []
    for chunk in value.split("|"):
        for line in chunk.splitlines():
            line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip().strip('"')
            if line:
                parts.append(line)
    return parts


def _fix_steps(runbook_text: str) -> list[str]:
    """Copy the bullets of the runbook's '## Fix' section. Code copies them, the model never writes them."""
    match = re.search(r"^##\s*Fix\s*\n(.*?)(?=^##\s|\Z)", runbook_text, flags=re.MULTILINE | re.DOTALL)
    if not match:
        return []
    steps = []
    for line in match.group(1).splitlines():
        line = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip()
        if line:
            steps.append(line)
    return steps


def check_answer(text: str, names: list[str], logs: list[str],
                 runbooks: dict[str, str]) -> tuple[dict | None, list[str]]:
    """Turn the model's text into a validated dict. Returns (data, problems)."""
    got = parse_labelled(text)
    missing = [l for l in LABELS if not got.get(l)]
    if missing:
        return None, [f"missing lines: {', '.join(missing)}"]

    problems = []
    runbook_raw = got["RUNBOOK"].strip().strip("`'\" ")
    first_token = runbook_raw.split()[0].strip(".,:;`'\"") if runbook_raw else ""
    is_none = (first_token.upper() == "NONE"
               or runbook_raw.strip(".").upper() in ("NONE", "NONE OF THE ABOVE", "NONE OF THESE", "NONE MATCH"))
    runbook = "NONE" if is_none else first_token
    if not is_none and runbook not in names:
        problems.append(f"RUNBOOK must be exactly one of {names}, or NONE if nothing fits")
    if sum(n in got["COMPARISON"] for n in names) < 2:
        problems.append("COMPARISON must name at least two candidate runbooks")

    evidence = _split_list(got["EVIDENCE"])
    sources = {" ".join(_cause_logs([line])[0].split()): i
               for i, line in enumerate(logs, 1) if " ALERT " not in line and line.strip()}
    grounded = [" ".join(e.split()) for e in evidence if " ".join(e.split()) in sources]
    if not grounded or len(grounded) != len(evidence):
        problems.append("EVIDENCE must be log lines copied exactly from the LOG LINES section")

    if is_none:
        fix = ["No candidate runbook matched the evidence well enough. Escalate to manual triage."]
    else:
        fix = _fix_steps(runbooks.get(runbook, "")) or ["See the runbook's Fix section"]

    confidence = got["CONFIDENCE"].strip().lower().rstrip(".").split()[0]
    try:
        analysis = Analysis(
            comparison=got["COMPARISON"], chosen_runbook=runbook,
            root_cause_hypothesis=got["ROOT CAUSE"], evidence=evidence or ["none"],
            proposed_fix=fix,
            confidence=confidence if confidence in ("low", "medium", "high") else "low")
    except ValidationError as e:
        return None, problems + [f"invalid fields: {e.error_count()} errors"]

    data = analysis.model_dump()
    data["grounded_evidence"] = f"{len(grounded)}/{len(evidence)}"
    data["citations"] = [sources[e] for e in grounded]
    data["declined"] = is_none
    if not is_none and runbook in names:
        def terms(value):
            return set(re.findall(r"[a-z]{4,}", value.lower())) - {
                "from", "with", "that", "this", "when", "have", "after", "service", "error", "usage"}
        diagnostic = runbooks[runbook].split("## Fix")[0]
        data["support_terms"] = sorted(terms(" ".join(grounded)) & terms(diagnostic))
        if not data["support_terms"] or not _fix_steps(runbooks[runbook]):
            problems.append("Insufficient diagnostic overlap or missing Fix section")
    return data, problems


def _step(state: IncidentState, text: str) -> list[str]:
    return state.get("trace", []) + [text]


# ---------------------------------------------------------------------- graph
def manual(problems):
    return dict(comparison="", chosen_runbook="NONE", root_cause_hypothesis="Insufficient evidence",
                evidence=[], citations=[], proposed_fix=["Escalate for manual investigation."],
                confidence="low", grounded_evidence="0/0", declined=True, valid=False, problems=problems)


def build_graph(tools: list, llm, rewrite=None, use_past=True, approval=False, checkpointer=None):
    """rewrite: optional function(text) -> str that adds likely failure types to a query.
    use_past: set False to hide past incidents (they can contain near-duplicates of the test case)."""
    by_name = {t.name: t for t in tools}

    async def call(name: str, **args):
        return await measured(name, lambda: by_name[name].ainvoke(args),
                              float(os.getenv("TOOL_TIMEOUT", "45")), int(name != "create_ticket"))

    async def gather(state: IncidentState) -> dict:
        iid = state["incident_id"]
        alert = _one(await call("get_alert", incident_id=iid))
        metrics = _one(await call("get_metrics", incident_id=iid))
        logs = _texts(await call("search_logs", incident_id=iid, query="", limit=50))
        return {"alert": alert, "metrics": metrics, "logs": logs,
                "trace": _step(state, f"gather: alert, metrics, {len(logs)} log lines")}

    async def retrieve(state: IncidentState) -> dict:
        iid = state["incident_id"]
        symptom = _symptom(state["alert"]["alert_text"])
        base = symptom + "\n" + "\n".join(_cause_logs(state["logs"]))
        previous = state.get("analysis")

        queries = [base]
        if rewrite and base.strip():        # an LLM names likely failure types; this widens recall
            try:
                expansion = await measured("rewrite", lambda: asyncio.to_thread(rewrite, base), 60)
                if expansion:
                    queries.append(base + "\n" + expansion)
            except Exception:
                pass  # optional expansion; measured() records the failure
        if previous:       # retry: also search with what the model suspected
            queries.append(base + "\n" + previous["root_cause_hypothesis"])

        rankings, matches = [], {}
        for q in queries:
            if not q.strip():
                rankings.append([])
                continue
            hits = _items(await call("search_runbooks", query=q, limit=N_CANDIDATES))
            for hit in hits:
                matches.setdefault(hit["runbook"], hit)
            rankings.append([h["runbook"] for h in hits])

        names: list[str] = []                       # round-robin merge, no duplicates
        for rank in range(max(len(r) for r in rankings)):
            for r in rankings:
                if rank < len(r) and r[rank] not in names:
                    names.append(r[rank])
        names = names[:N_CANDIDATES]
        if previous and previous["chosen_runbook"] in state.get("runbooks", {}) and previous["chosen_runbook"] not in names:
            names.append(previous["chosen_runbook"])  # never drop the earlier favourite
        runbooks = {n: _texts(await call("get_runbook", runbook_name=n))[0] for n in names}

        past = _items(await call("search_past_incidents", query=symptom,
                                 current_incident_id=iid, limit=3)) if use_past and symptom.strip() else []
        return {"matches": {k: matches.get(k, {}) for k in names}, "candidates": names, "runbooks": runbooks, "past_incidents": past,
                "trace": _step(state, f"retrieve ({len(queries)} queries): read runbooks {names}")}

    async def analyze(state: IncidentState) -> dict:
        names = state["candidates"]
        if not names or not _cause_logs(state["logs"]):
            return {"attempts": MAX_ATTEMPTS, "analysis": manual(["Missing logs or candidates"]),
                    "trace": _step(state, "analyze: missing evidence")}
        runbook_block = "\n\n".join(f"=== RUNBOOK: {n} ===\n{t}" for n, t in state["runbooks"].items())
        past_block = "\n".join(f"- {p['incident_id']}: root cause: {p['root_cause']}"
                               for p in state["past_incidents"]) or "none"
        prompt = f"""You are an on-call incident investigator. Decide which runbook applies.

SYMPTOM REPORTED: {_symptom(state['alert']['alert_text'])}
LOG LINES:
{chr(10).join(_cause_logs(state['logs']))}

CANDIDATE RUNBOOKS (choose exactly one name from this list: {names}):
{runbook_block}

SIMILAR PAST INCIDENTS (hints only, may be unrelated):
{past_block}

Answer with exactly these five lines and nothing else:
COMPARISON: two sentences naming at least two candidate runbooks and saying which fits the log lines better
RUNBOOK: the one chosen runbook name, or exactly the word NONE if none of the candidates fit
ROOT CAUSE: one or two sentences based on the log lines
EVIDENCE: log lines copied exactly from above, separated by " | "
CONFIDENCE: low, medium or high

Rules:
- The symptom is only what users noticed. Many different causes produce the same symptom,
  so decide from the log lines.
- Write real content on every line. Never write instructions or placeholders.
- confidence is "high" only if specific log lines match the chosen runbook's symptoms or causes
  and no other candidate fits as well. If two candidates both fit, use "low" or "medium".
- If none of the 5 candidates genuinely matches the evidence, do not force a guess: answer
  RUNBOOK: NONE instead. You must still quote the EVIDENCE that rules out the candidates."""

        data, problems, feedback = None, ["no attempt"], ""
        for _ in range(2):                           # one re-ask with specific feedback
            reply = await measured("analysis." + type(llm).__name__,
                                   lambda: llm.ainvoke(prompt + feedback), 90, 1)
            text = reply_text(reply.content)
            data, problems = check_answer(text, names, state["logs"], state["runbooks"])
            if data and not problems:
                break
            feedback = ("\n\nYour previous answer was rejected: " + "; ".join(problems) +
                        ". Answer again with five lines of real content.")
        if data is None:                             # model never produced a usable answer
            data = {"comparison": "", "chosen_runbook": names[0], "root_cause_hypothesis": "",
                    "evidence": [], "proposed_fix": [], "confidence": "low",
                    "grounded_evidence": "0/0", "declined": False}
        data["valid"] = not problems
        data["problems"] = problems
        attempts = state.get("attempts", 0) + 1
        if problems or (data["confidence"] == "low" and attempts >= MAX_ATTEMPTS):
            data = manual(problems or ["Low confidence after retry"])
        return {"analysis": data, "attempts": attempts,
                "trace": _step(state, f"analyze #{attempts}: {data['chosen_runbook']} ({data['confidence']})")}

    def route(state: IncidentState) -> str:
        if state["analysis"]["confidence"] == "low" and state["attempts"] < MAX_ATTEMPTS:
            return "retrieve"
        return "done"

    g = StateGraph(IncidentState)
    g.add_node("gather", gather)
    g.add_node("retrieve", retrieve)
    g.add_node("analyze", analyze)
    g.add_edge(START, "gather")
    g.add_edge("gather", "retrieve")
    g.add_edge("retrieve", "analyze")
    g.add_conditional_edges("analyze", route,
                            {"retrieve": "retrieve", "done": "plan_ticket" if approval else END})
    if approval:
        add_approval(g, call, _items)
    return g.compile(checkpointer=checkpointer)