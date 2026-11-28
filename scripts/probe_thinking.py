"""Which setting stops qwen3 from 'thinking'? Compares output tokens and time.

Run from the project root (venv active, Ollama running):
    python scripts\probe_thinking.py
"""
import time

from langchain_ollama import ChatOllama

PROMPT = "List three common causes of high API latency, one short line each."

CASES = [
    ("reasoning=False only", {"reasoning": False}, ""),
    ("reasoning=False + /no_think", {"reasoning": False}, " /no_think"),
    ("/no_think only", {}, " /no_think"),
]

for label, kwargs, suffix in CASES:
    llm = ChatOllama(model="qwen3:4b", temperature=0, num_ctx=4096, num_predict=600, **kwargs)
    started = time.perf_counter()
    reply = llm.invoke(PROMPT + suffix)
    seconds = time.perf_counter() - started
    tokens = (reply.usage_metadata or {}).get("output_tokens", "?")
    text = str(reply.content)
    thinking = "<think>" in text or "</think>" in text or bool(reply.additional_kwargs.get("reasoning_content"))
    print(f"{label:<30} {tokens:>5} output tokens  {seconds:5.0f} s  thinking visible: {thinking}")