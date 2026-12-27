"""Load the project's MCP tools into LangChain.

Each MCP server runs as a child process (stdio) using the same Python
that runs this code, so the venv's packages are always available.
"""
import os
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

ROOT = Path(__file__).resolve().parents[2]

WRITE_TOOLS = {"create_ticket"}  # need human approval; excluded until the approval gate exists


def _server(module: str) -> dict:
    return {
        "transport": "stdio",
        "command": sys.executable,
        "args": ["-m", f"src.mcp_servers.{module}"],
        "cwd": str(ROOT),
        "env": {**{k: v for k, v in os.environ.items() if k not in ("TRIAGE_USERS", "UI_PASSWORD")},
                "PYTHON_DOTENV_DISABLED": "1"},
    }


SERVERS = {
    "logs": _server("logs_server"),
    "tickets": _server("tickets_server"),
    "kb": _server("kb_server"),
}


async def load_tools(include_write: bool = False):
    client = MultiServerMCPClient(SERVERS)
    tools = await client.get_tools()
    if not include_write:
        tools = [t for t in tools if t.name not in WRITE_TOOLS]
    return tools
