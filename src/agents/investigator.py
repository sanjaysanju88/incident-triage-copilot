"""First agent: investigates one incident using MCP tools (read-only)."""
import re

SYSTEM_PROMPT = """You are an on-call incident investigator.

You are given an incident id such as INC-001. Investigate it with the tools:
1. get_alert and get_metrics to understand what is happening.
2. search_logs (empty query returns all lines) to find evidence of the cause.
3. search_runbooks with a query describing the symptoms AND the log evidence.
   Then call get_runbook on the best match and read it.
4. search_past_incidents for similar cases. Always pass the incident id you are
   investigating as current_incident_id.

Rules:
- Base every claim on tool output. Do not guess.
- Use only runbook names that tools returned.
- You MUST call get_runbook and read the Fix section BEFORE writing the final answer.
- Never write the final answer from memory. PROPOSED FIX must quote steps from get_runbook output.
- Never write reasoning or notes in the final answer, only the format below.

Finish with exactly this format:
ROOT CAUSE HYPOTHESIS: <one or two sentences>
RUNBOOK: <runbook name>
EVIDENCE: <the log lines or metrics that support it>
PROPOSED FIX: <steps from the runbook's Fix section>
CONFIDENCE: <low, medium or high>"""


def build_agent(model, tools):
    """Works with langchain 1.x (create_agent) and older langgraph (create_react_agent)."""
    try:
        from langchain.agents import create_agent
        return create_agent(model, tools, system_prompt=SYSTEM_PROMPT)
    except ImportError:
        from langgraph.prebuilt import create_react_agent
        return create_react_agent(model, tools, prompt=SYSTEM_PROMPT)


def strip_thinking(text: str) -> str:
    """Remove <think>...</think> text that some local models leak into the answer."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    if "</think>" in text:               # opening tag missing: keep what follows
        text = text.split("</think>")[-1]
    return text.strip()


def _text(content) -> str:
    """Message content is a string or a list of content blocks; return plain text."""
    if isinstance(content, str):
        return content
    parts = [b.get("text", "") if isinstance(b, dict) else str(b) for b in content]
    return " ".join(" ".join(p.split()) for p in parts)


def format_message(msg) -> str | None:
    kind = type(msg).__name__
    if kind == "AIMessage":
        if getattr(msg, "tool_calls", None):
            return "\n".join(f"  -> {c['name']}({c['args']})" for c in msg.tool_calls)
        text = strip_thinking(_text(msg.content))
        return f"\nFINAL ANSWER\n{text}" if text.strip() else None
    if kind == "ToolMessage":
        text = _text(msg.content)
        return f"     <- {msg.name}: {text[:200]}{' ...' if len(text) > 200 else ''}"
    return None