"""Offline development benchmark and historical error inventory."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import mean
from time import perf_counter
from src.agents.graph import _symptom, _cause_logs, _fix_steps
from src.rag import retriever as r

base = Path("evals")
read = lambda p: json.loads(p.read_text(encoding="utf8"))


def historical():
    output = {}
    for folder in sorted((base/"results").glob("graph_*")):
        if not folder.is_dir():
            continue
        rows = [read(p) for p in sorted(folder.glob("INC*.json"))]
        groups = {}
        for row in rows:
            reason = ("correct" if row.get("correct") else "missing_candidate"
                      if row.get("expected") not in row.get("candidates", []) else
                      "invalid" if not row.get("valid") else "declined" if row.get("declined") else "selection")
            groups.setdefault(reason, []).append(row["id"])
        output[folder.name] = groups
    return output


def score(cases, mode, depth, fusion):
    results = []
    for iid, query, labels in cases:
        start = perf_counter()
        docs = [] if not query.strip() else (r.filter_sections(r.hybrid_search(query, depth, fusion))
                if mode == "hybrid" else r.search(query, mode, depth))
        if mode != "bm25" and r._vector_search_disabled_reason:
            return {"unavailable": "vector search disabled"}
        names = list(dict.fromkeys(d.metadata["runbook"] for d in docs))[:5]
        ranks = [i for i, n in enumerate(names, 1) if n in labels]
        results.append(dict(id=iid, expected=labels, top5=names, ranks=ranks,
                            ms=round((perf_counter()-start)*1000,2)))
    positives = [x["ranks"] for x in results if x["expected"]]
    means = {f"hit@{k}":mean(int(bool(a and a[0]<=k)) for a in positives) for k in (1,3,5)}
    def dcg(a):
        return sum(1/math.log2(i+1) for i in a)
    means["mrr@5"] = mean(1/a[0] if a else 0 for a in positives)
    means["recall@5"] = mean(len(x["ranks"])/len(x["expected"]) for x in results if x["expected"])
    means["ndcg@5"] = mean(dcg(x["ranks"])/dcg(range(1,len(x["expected"])+1)) for x in results if x["expected"])
    return {"metrics":{k:round(v,4) for k,v in means.items()}, "cases":results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--blind", action="store_true")
    parser.add_argument("--vectors", action="store_true")
    args = parser.parse_args()
    corpus = sorted(Path("data/runbooks").glob("*.md"))
    files = sorted(Path("data/incidents").glob("incident*.json"))
    cases, flags = [], {}
    for p in files:
        row = read(p)
        name = row["expected_runbook"]
        book = Path("data/runbooks",name+".md").read_text(encoding="utf8")
        logs = " ".join(_cause_logs(row["log_lines"]))
        query = _symptom(row["alert_text"])+" "+logs
        cases.append((row["id"],query,[name]))
        terms = set(r.tokenize(logs)) & set(r.tokenize(name))
        if not terms:
            flags[row["id"]] = "Review evidence manually. No exact label token in cause logs."
    if args.blind:
        cases = read(base/"blind.json")
    inputs = corpus + ([base/"blind.json"] if args.blind else files)
    digest = lambda paths: hashlib.sha256(b"".join(p.read_bytes() for p in paths)).hexdigest()
    report = dict(data=digest(inputs),code=digest(sorted(Path("src").rglob("*.py"))+[Path(__file__)]),
                  config={k:os.getenv(k) for k in ("SEARCH_SECTIONS","EMBED_PROVIDER","EMBED_MODEL","GEMINI_EMBED_MODEL","LLM_PROVIDER","OLLAMA_MODEL","GEMINI_MODEL")},
                  missing_fix=[p.stem for p in corpus if not _fix_steps(p.read_text(encoding="utf8"))],
                  review=flags, historical=historical(), runs={})
    settings = [("bm25",20,60)]
    if not args.blind:
        settings += [("bm25",10,60),("bm25",40,60)]
    if args.vectors:
        settings += [("vector",20,60),("hybrid",20,60)]
        if not args.blind:
            settings += [("hybrid",20,10),("hybrid",40,30)]
    for mode,depth,fusion in settings:
        key = f"{mode}-{depth}-{fusion}"
        result = score(cases,mode,depth,fusion)
        report["runs"][key] = result
        print(key,result.get("metrics",result.get("unavailable")))
    path = base/("blind_report.json" if args.blind else "dev_report.json")
    path.write_text(json.dumps(report,indent=2),encoding="utf8")


if __name__ == "__main__":
    main()
