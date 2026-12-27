"""End-to-end eval: run the LangGraph workflow on every incident and score it.

Run from the project root (venv active, Ollama running):
    python -m evals.run_graph_eval              # all 30 dev incidents, past incidents visible
    python -m evals.run_graph_eval heldout      # unseen held-out split (data/incidents_heldout)
    python -m evals.run_graph_eval nopast       # hide past incidents (no sibling leak)
    python -m evals.run_graph_eval 5            # only the first 5 incidents (quick check)

Resumable: each finished incident is saved, so a stopped run continues where it left off.
Results are stored per model, so you can compare qwen3:4b with qwen3:8b.
"""
import asyncio
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


class CountingLLM:
    """Wraps the model and counts calls and tokens (used for cost and latency tracking)."""
    def __init__(self, llm):
        self.llm, self.calls, self.input_tokens, self.output_tokens = llm, 0, 0, 0

    async def ainvoke(self, prompt):
        reply = await self.llm.ainvoke(prompt)
        usage = getattr(reply, "usage_metadata", None) or {}
        self.calls += 1
        self.input_tokens += usage.get("input_tokens", 0)
        self.output_tokens += usage.get("output_tokens", 0)
        return reply


async def run_one(tools, llm, rewrite, use_past, inc: dict) -> dict:
    from src.agents.graph import build_graph
    counting = CountingLLM(llm)
    graph = build_graph(tools, counting, rewrite=rewrite, use_past=use_past)
    started = time.perf_counter()
    final = await graph.ainvoke({"incident_id": inc["id"], "attempts": 0},
                                config={"recursion_limit": 25})
    seconds = time.perf_counter() - started
    a = final["analysis"]
    return {
        "id": inc["id"], "expected": inc["expected_runbook"], "chosen": a["chosen_runbook"],
        "candidates": final["candidates"],
        "in_candidates": inc["expected_runbook"] in final["candidates"],
        "correct": a["chosen_runbook"] == inc["expected_runbook"],
        "declined": a.get("declined", False),
        "confidence": a["confidence"], "valid": a["valid"], "problems": a["problems"],
        "grounded_evidence": a["grounded_evidence"], "attempts": final["attempts"],
        "citations": a.get("citations", []),
        "review_required": bool(a.get("declined") or not a["valid"]),
        "wrong_high_confidence": a["confidence"] == "high" and a["chosen_runbook"] != inc["expected_runbook"],
        "analysis_estimate_usd": ((counting.input_tokens*float(os.environ["INPUT_PER_M"]) +
                                   counting.output_tokens*float(os.environ["OUTPUT_PER_M"]))/1e6
                                   if os.getenv("INPUT_PER_M") and os.getenv("OUTPUT_PER_M") else None),
        "seconds": round(seconds, 1), "llm_calls": counting.calls,
        "input_tokens": counting.input_tokens, "output_tokens": counting.output_tokens,
    }


def pct(part: int, whole: int) -> str:
    return f"{part / whole:.0%}" if whole else "n/a"


def summarize(rows: list[dict], title: str) -> None:
    n = len(rows)
    print(f"\n=== {title}: {n} incidents ===")
    print(f"valid answers          {pct(sum(r['valid'] for r in rows), n)}")
    print(f"candidate recall       {pct(sum(r['in_candidates'] for r in rows), n)}   (right runbook was shown to the model)")
    print(f"accuracy (top-1)       {pct(sum(r['correct'] for r in rows), n)}")
    shown = [r for r in rows if r["in_candidates"]]
    print(f"accuracy when shown    {pct(sum(r['correct'] for r in shown), len(shown))}   (reasoning quality alone)")
    declined = [r for r in rows if r.get("declined")]
    if declined:
        good_declines = sum(not r["in_candidates"] for r in declined)
        bad_declines = sum(r["in_candidates"] for r in declined)
        print(f"declined (said NONE)   {len(declined)}/{n}   "
              f"({good_declines} honest - right answer wasn't shown, {bad_declines} gave up despite it being shown)")
    first = sum(r["candidates"][:1] == [r["expected"]] for r in rows)
    top3 = sum(r["expected"] in r["candidates"][:3] for r in rows)
    print(f"baseline: first retrieved runbook  {pct(first, n)}   (no model at all)")
    print(f"baseline: right one in top 3       {pct(top3, n)}")
    print("\nconfidence   count   correct")
    for level in ("high", "medium", "low"):
        group = [r for r in rows if r["confidence"] == level]
        print(f"{level:<12} {len(group):<7} {pct(sum(r['correct'] for r in group), len(group))}")
    print(f"\nretries                {sum(r['attempts'] > 1 for r in rows)} incidents used a second attempt")
    print(f"avg time               {sum(r['seconds'] for r in rows) / n:.0f} s per incident")
    print(f"avg tokens             {sum(r['input_tokens'] for r in rows) // n} in / "
          f"{sum(r['output_tokens'] for r in rows) // n} out per incident (analysis calls only)")

    audit_file = ROOT / "evals" / "audit.json"
    if audit_file.exists():
        audit = json.loads(audit_file.read_text(encoding="utf-8"))
        clean = [r for r in rows if audit.get(r["id"], "ok") == "ok"]
        print(f"\naudited-clean subset   {len(clean)} incidents, accuracy "
              f"{pct(sum(r['correct'] for r in clean), len(clean))}")
    print("\nWrong answers:")
    for r in rows:
        if not r["correct"] and not r.get("declined"):
            where = "reasoning" if r["in_candidates"] else "retrieval"
            print(f"  {r['id']} expected {r['expected']}, chose {r['chosen']} "
                  f"({r['confidence']}, {where} failure)")
    if any(r.get("declined") for r in rows):
        print("\nDeclined (said NONE):")
        for r in rows:
            if r.get("declined"):
                tag = "right answer WAS shown - gave up" if r["in_candidates"] else "right answer wasn't shown - honest decline"
                print(f"  {r['id']} expected {r['expected']} ({tag})")


async def main(args: list[str]) -> None:
    from src.agents.mcp_tools import load_tools
    from src.rag.providers import get_chat_model, llm_provider
    from src.rag.query_rewrite import rewrite_query

    use_past = "nopast" not in args
    heldout = "heldout" in args
    limit = next((int(a) for a in args if a.isdigit()), None)
    fresh = "fresh" in args
    HELDOUT_IDS = {"INC-003", "INC-005", "INC-007", "INC-009", "INC-011",
                   "INC-013", "INC-015", "INC-018", "INC-022", "INC-027"}
    inc_dir = ROOT / "data" / "incidents"
    all_files = sorted(inc_dir.glob("incident_*.json"))
    incident_files = [f for f in all_files
                      if json.loads(f.read_text(encoding="utf-8"))["id"] in HELDOUT_IDS] \
        if heldout else all_files
    provider = llm_provider()
    model = (os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite") if provider == "gemini"
             else os.getenv("OLLAMA_MODEL", "llama3.2"))
    run_name = model.replace(":", "-") + ("" if use_past else "_nopast") + ("_heldout" if heldout else "")
    config = {k:os.getenv(k) for k in ("EMBED_PROVIDER","EMBED_MODEL","GEMINI_EMBED_MODEL",
              "SEARCH_MODE","SEARCH_DEPTH","RRF_K","SEARCH_SECTIONS","INPUT_PER_M","OUTPUT_PER_M")}
    config.update(provider=provider, model=model, past=use_past)
    source = sorted((ROOT/"src").rglob("*.py")) + sorted((ROOT/"data/runbooks").glob("*.md")) + all_files + [Path(__file__)]
    digest = hashlib.sha256(json.dumps(config,sort_keys=True).encode())
    for path in source:
        digest.update(path.read_bytes())
    run_name += "_" + digest.hexdigest()[:12]
    run_dir = ROOT / "evals" / "results" / f"graph_{run_name}"
    run_dir.mkdir(parents=True, exist_ok=True)

    (run_dir/"manifest.json").write_text(json.dumps(dict(config, sha256=digest.hexdigest()),indent=2))
    llm = get_chat_model(num_ctx=8192)
    tools = await load_tools()
    split = "held-out" if heldout else "dev"
    print(f"Model: {model} | split: {split} | past incidents visible: {use_past} | results: {run_dir.relative_to(ROOT)}")

    rows = []
    for path in incident_files[:limit]:
        inc = json.loads(path.read_text(encoding="utf-8"))
        out = run_dir / f"{inc['id']}.json"
        if out.exists() and not fresh:
            row = json.loads(out.read_text(encoding="utf-8"))
            print(f"skip  {inc['id']} (already done)")
        else:
            row = await run_one(tools, llm, rewrite_query, use_past, inc)
            out.write_text(json.dumps(row, indent=2), encoding="utf-8")
            mark = "ok  " if row["correct"] else "MISS"
            print(f"{mark}  {inc['id']} expected {row['expected']}, chose {row['chosen']} "
                  f"({row['confidence']}, {row['seconds']}s)", flush=True)
        rows.append(row)

    summarize(rows, run_name)
    summary_file = ROOT / "evals" / "results" / f"graph_{run_name}_summary.json"
    summary_file.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"\nSaved {summary_file.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))