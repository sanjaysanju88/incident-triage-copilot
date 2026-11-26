from langchain_ollama import ChatOllama
from langchain_core.tools import tool

@tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b

llm = ChatOllama(
    model="qwen3:4b",
    temperature=0,
    reasoning=False,
).bind_tools([add])

response = llm.invoke("What is 17 + 25?")
print(response.tool_calls)