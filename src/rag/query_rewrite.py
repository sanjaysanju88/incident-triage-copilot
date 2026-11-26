"""LLM query rewriting: turn alert + logs into runbook-style search text."""
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")
CACHE = ROOT / "evals" / "results" / "rewrite_cache.json"
RUNBOOK_DIR = ROOT / "data" / "runbooks"


def _titles() -> list[str]:
    return [p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
            for p in sorted(RUNBOOK_DIR.glob("*.md"))]


def _load_cache() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def rewrite_query(text: str) -> str:
    cache = _load_cache()
    if text in cache:
        return cache[text]

    kwargs = {"reasoning": False} if "qwen3" in MODEL else {}
    llm = ChatOllama(model=MODEL, temperature=0, num_ctx=4096, **kwargs)
    titles = "\n".join(f"- {t}" for t in _titles())
    prompt = f"""You are an on-call engineer triaging an incident.

Known failure types:
{titles}

Incident (alert and log lines):
{text}

Task:
1. Pick the 3 most likely failure types from the list, most likely first.
2. Write 2 sentences describing the typical symptoms and causes of the most likely one.

Answer exactly in this format:
TYPES: <type 1>; <type 2>; <type 3>
DETAILS: <2 sentences>"""

    out = llm.invoke(prompt).content
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.DOTALL).strip()

    cache[text] = out
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    print(".", end="", flush=True)
    return out