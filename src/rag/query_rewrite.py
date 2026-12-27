"""LLM query rewriting: turn alert + logs into runbook-style search text."""
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

from src.llm_text import reply_text
from src.rag.providers import get_chat_model

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

CACHE = Path(os.getenv("REWRITE_CACHE_FILE", ROOT / "evals" / "results" / "rewrite_cache.json"))
RUNBOOK_DIR = ROOT / "data" / "runbooks"


def _titles() -> list[str]:
    return [p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
            for p in sorted(RUNBOOK_DIR.glob("*.md"))]


def _load_cache() -> dict:
    return json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}


def rewrite_query(text: str) -> str:
    if os.getenv("REWRITE_CACHE_ENABLED") != "1":
        cache = {}
    else:
        cache = _load_cache()
    if text in cache:
        return cache[text]

    llm = get_chat_model(num_ctx=4096)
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

    out = reply_text(llm.invoke(prompt).content)   # Gemini returns a list of blocks, Ollama a string
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.DOTALL).strip()

    if os.getenv("REWRITE_CACHE_ENABLED") != "1":
        return out
    cache[text] = out
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    except OSError:
        pass
    print(".", end="", flush=True)
    return out