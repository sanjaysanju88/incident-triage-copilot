"""Retrieval eval: does the right runbook appear in the top results?

Run from the project root:
    python -m evals.run_retrieval_eval
"""
import json
import re
from pathlib import Path

from src.rag.retriever import rank_runbooks

ROOT = Path(__file__).resolve().parents[1]
INCIDENTS = sorted((ROOT / "data" / "incidents").glob("*.json"))
RESULTS_DIR = ROOT / "evals" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

MODES = ["vector", "bm25", "hybrid"]
KS = [1, 3, 5]


def symptom_only(inc: dict) -> str:
    """Drop the templated metrics prefix: '<svc> p95 latency ... error rate N%. '"""
    return re.sub(r"^.*?error rate \d+%\.\s*", "", inc["alert_text"])


def cause_logs(inc: dict) -> str:
    """Skip the ALERT metrics line, remove timestamps."""
    lines = [l for l in inc["log_lines"] if " ALERT " not in l]
    return "\n".join(re.sub(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z\s*", "", l) for l in lines)


QUERY_STYLES = {
    "full": lambda inc: inc["alert_text"],
    "symptom": symptom_only,
    "symptom+logs": lambda inc: symptom_only(inc) + "\n" + cause_logs(inc),
}

from src.rag.query_rewrite import rewrite_query


def with_rewrite(inc: dict) -> str:
    base = QUERY_STYLES["symptom+logs"](inc)
    return base + "\n" + rewrite_query(base)


QUERY_STYLES["symptom+logs+rewrite"] = with_rewrite


def evaluate(incidents, style):
    build = QUERY_STYLES[style]
    hits = {m: {k: 0 for k in KS} for m in MODES}
    misses = {m: [] for m in MODES}
    for inc in incidents:
        query, truth = build(inc), inc["expected_runbook"]
        for mode in MODES:
            ranked = rank_runbooks(query, mode)
            for k in KS:
                if truth in ranked[:k]:
                    hits[mode][k] += 1
            if truth not in ranked[:3]:
                misses[mode].append(f"{inc['id']} expected {truth}, got {ranked[:3]}")
    return hits, misses


def main():
    incidents = [json.loads(p.read_text(encoding="utf-8")) for p in INCIDENTS]
    n = len(incidents)
    report = {"n": n, "styles": {}}

    for style in QUERY_STYLES:
        hits, misses = evaluate(incidents, style)
        print(f"\n=== {n} incidents, query = {style} ===")
        print(f"{'mode':8}" + "".join(f"hit@{k:<6}" for k in KS))
        for mode in MODES:
            print(f"{mode:8}" + "".join(f"{hits[mode][k] / n:<10.0%}" for k in KS))
        report["styles"][style] = {
            "hit_rate": {m: {f"hit@{k}": hits[m][k] / n for k in KS} for m in MODES},
            "hybrid_misses": misses["hybrid"],
        }
        if style == "symptom+logs+rewrite":
            print("\nHybrid misses (not in top 3):")
            for line in misses["hybrid"]:
                print("  " + line)

    out = RESULTS_DIR / "retrieval_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nSaved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()