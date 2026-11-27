"""Call the tickets MCP server like an agent would.

Run from the project root:
    python scripts\\test_tickets_mcp.py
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
        command=sys.executable, args=["-m", "src.mcp_servers.tickets_server"], cwd=str(ROOT))
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("Tools:", [t.name for t in (await session.list_tools()).tools])

            print("\nsearch_past_incidents (INC-001 must not appear)")
            show(await session.call_tool("search_past_incidents", {
                "query": "scaling policy threshold replicas",
                "current_incident_id": "INC-001", "limit": 2}))

            print("\ncreate_ticket with a bad severity -> clear error")
            show(await session.call_tool("create_ticket", {
                "incident_id": "INC-001", "title": "Fix scaling policy",
                "description": "Adjust the autoscaling threshold.", "severity": "critical"}))

            print("\ncreate_ticket (valid)")
            show(await session.call_tool("create_ticket", {
                "incident_id": "INC-001", "title": "Fix scaling policy",
                "description": "Adjust the autoscaling threshold and add an alert.",
                "severity": "P2"}))

            print("\nlist_tickets")
            show(await session.call_tool("list_tickets", {}))


if __name__ == "__main__":
    asyncio.run(main())