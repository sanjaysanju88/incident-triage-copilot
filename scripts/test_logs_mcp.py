"""Call the logs MCP server like an agent would.

Run from the project root:
    python scripts\\test_logs_mcp.py
"""
import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent.parent


def show(result) -> None:
    for block in result.content:
        print("   ", getattr(block, "text", block))


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "src.mcp_servers.logs_server"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Tools:", [t.name for t in tools.tools])

            print("\nget_metrics INC-001")
            show(await session.call_tool("get_metrics", {"incident_id": "INC-001"}))

            print("\nsearch_logs INC-001 (all lines)")
            show(await session.call_tool("search_logs", {"incident_id": "INC-001"}))

            print("\nbad id should give a clear error")
            show(await session.call_tool("get_metrics", {"incident_id": "banana"}))


if __name__ == "__main__":
    asyncio.run(main())