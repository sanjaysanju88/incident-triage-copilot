"""Investigate one incident with the LangGraph workflow.

Run from the project root (venv active, Ollama running):
    python scripts\run_graph_v1.py INC-016
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # make `src` importable

import asyncio
import json
import os

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from src.agents.graph import build_graph
from src.agents.mcp_tools import load_tools
from src.rag.query_rewrite import rewrite_query

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")


async def main(incident_id: str) -> None:
    tools = await load_tools()
    kwargs = {"reasoning": False} if "qwen3" in MODEL else {}
    llm = ChatOllama(model=MODEL, temperature=0, num_ctx=8192, **kwargs)
    graph = build_graph(tools, llm, rewrite=rewrite_query)
    print(f"Model: {MODEL}\n")

    final = {}
    async for update in graph.astream({"incident_id": incident_id, "attempts": 0},
                                      config={"recursion_limit": 25}, stream_mode="updates"):
        for node, data in update.items():
            print(f"[{node}] {data['trace'][-1]}", flush=True)
            final.update(data)

    a = final["analysis"]
    print("\nCOMPARISON:", a["comparison"])
    print("RUNBOOK:", a["chosen_runbook"])
    print("ROOT CAUSE HYPOTHESIS:", a["root_cause_hypothesis"])
    print("EVIDENCE:", json.dumps(a["evidence"], indent=2))
    print("PROPOSED FIX:", json.dumps(a["proposed_fix"], indent=2))
    if not a["valid"]:
            print("WARNING: answer failed validation:", a["problems"])
    print("CONFIDENCE:", a["confidence"])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "INC-001"))