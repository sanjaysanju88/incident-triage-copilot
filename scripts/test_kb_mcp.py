"""Call the knowledge-base MCP server like an agent would.

Run from the project root (Ollama running, index built):
    python scripts\\test_kb_mcp.py
"""
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


def show(result, max_chars=400) -> None:
    for block in result.content:
        text = str(getattr(block, "text", block))
        print("   ", text[:max_chars] + (" ..." if len(text) > max_chars else ""))


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "src.mcp_servers.kb_server"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("Tools:", [t.name for t in (await session.list_tools()).tools])

            print("\nsearch_runbooks")
            show(await session.call_tool("search_runbooks", {
                "query": "heap usage rising, pods restarting OOMKilled", "limit": 3}))

            print("\nget_runbook memory_leak")
            show(await session.call_tool("get_runbook", {"runbook_name": "memory_leak"}))

            print("\nunknown runbook -> clear error")
            show(await session.call_tool("get_runbook", {"runbook_name": "../../.env"}))


if __name__ == "__main__":
    asyncio.run(main())