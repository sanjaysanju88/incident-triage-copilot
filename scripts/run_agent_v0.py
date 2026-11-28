"""Investigate one incident with a local model and the three MCP servers.

Run from the project root (venv active, Ollama running):
    python scripts\run_agent_v0.py INC-001
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # make `src` importable  

import asyncio
import os

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from src.agents.investigator import build_agent, format_message
from src.agents.mcp_tools import load_tools

from dotenv import load_dotenv
from langchain_ollama import ChatOllama

from src.agents.investigator import build_agent, format_message
from src.agents.mcp_tools import load_tools

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b")


async def main(incident_id: str) -> None:
    tools = await load_tools()
    print(f"Model: {MODEL} | tools: {[t.name for t in tools]}\n")

    kwargs = {"reasoning": False} if "qwen3" in MODEL else {}
    llm = ChatOllama(model=MODEL, temperature=0, num_ctx=8192, **kwargs)
    agent = build_agent(llm, tools)

    async for step in agent.astream(
        {"messages": [("user", f"Investigate incident {incident_id}. /no_think")]},
        config={"recursion_limit": 20},  # hard cap on steps
        stream_mode="updates",
    ):
        for update in step.values():
            for msg in (update or {}).get("messages", []):
                line = format_message(msg)
                if line:
                    print(line, flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "INC-001"))