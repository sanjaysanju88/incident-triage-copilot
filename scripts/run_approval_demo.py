r"""Investigate an incident, pause for a human decision, then file the ticket.

Run from the project root (venv active, Ollama running):
    python scripts\run_approval_demo.py INC-016         # run; resumes if it was paused earlier
    python scripts\run_approval_demo.py INC-016 new     # start a fresh run for this incident

You can quit (Ctrl+C) at the approval question and run the same command later:
the checkpoint in data\checkpoints.sqlite keeps the paused incident.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # make `src` importable

import asyncio
import os
import time

from dotenv import load_dotenv
from langchain_ollama import ChatOllama
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from src.agents.graph import build_graph
from src.agents.mcp_tools import load_tools
from src.rag.query_rewrite import rewrite_query

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
DB = ROOT / "data" / "checkpoints.sqlite"


def pending(snapshot):
    """The question a paused run is waiting on, or None."""
    for task in snapshot.tasks:
        if task.interrupts:
            return task.interrupts[0].value
    return None


async def run(graph, graph_input, config) -> None:
    async for update in graph.astream(graph_input, config, stream_mode="updates"):
        for node, data in update.items():
            if node != "__interrupt__" and data:
                print(f"[{node}] {data['trace'][-1]}", flush=True)


def ask(payload: dict) -> dict:
    t = payload["ticket"]
    print("\n=== APPROVAL NEEDED ===")
    print(f"Model confidence: {payload['confidence']} | answer passed validation: {payload['answer_valid']}")
    print(f"\nTitle:    {t['title']}\nSeverity: {t['severity']}\n\n{t['description']}\n")
    while True:
        answer = input("Create this ticket? [y]es / [n]o / [e]dit title: ").strip().lower()
        if answer in ("y", "yes"):
            return {"approved": True}
        if answer in ("n", "no"):
            return {"approved": False}
        if answer in ("e", "edit"):
            title = input("New title: ").strip()
            if title:
                return {"approved": True, "title": title}


async def main(incident_id: str, new: bool) -> None:
    tools = await load_tools(include_write=True)      # create_ticket exists only behind the gate
    kwargs = {"reasoning": False} if "qwen3" in MODEL else {}
    llm = ChatOllama(model=MODEL, temperature=0, num_ctx=8192, num_predict=800, **kwargs)
    thread = incident_id + (time.strftime("-%H%M%S") if new else "")
    config = {"configurable": {"thread_id": thread}, "recursion_limit": 40}
    print(f"Model: {MODEL} | thread: {thread}\n")

    async with AsyncSqliteSaver.from_conn_string(str(DB)) as saver:
        graph = build_graph(tools, llm, rewrite=rewrite_query, approval=True, checkpointer=saver)
        snapshot = await graph.aget_state(config)

        if snapshot.next:
            print("Found a paused run for this incident, resuming it.")
        elif snapshot.values.get("outcome"):
            print(f"This incident already finished: {snapshot.values['outcome']}. "
                  "Add the word 'new' to start again.")
            return
        else:
            await run(graph, {"incident_id": incident_id, "attempts": 0}, config)
            snapshot = await graph.aget_state(config)

        payload = pending(snapshot)
        if payload is None:
            print("Nothing is waiting for approval.")
            return
        await run(graph, Command(resume=ask(payload)), config)

        final = (await graph.aget_state(config)).values
        print(f"\nOUTCOME: {final['outcome']}")
        if final.get("ticket"):
            print("TICKET:", final["ticket"])


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "INC-001", "new" in sys.argv[2:]))