"""MCP server: runbook knowledge base (read-only).

Wraps the hybrid retriever (BM25 + vector) so agents can search runbooks
through a standard MCP tool.

Requires the index to exist:  python -m src.rag.ingest

Run directly (stdio transport):
    python -m src.mcp_servers.kb_server
"""
from pathlib import Path

try:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
    from mcp.server.fastmcp.exceptions import ToolError
except ModuleNotFoundError:  # mcp 2.x renamed FastMCP to MCPServer
    from mcp.server.mcpserver import MCPServer as _Server
    from mcp.server.mcpserver.exceptions import ToolError

import os
from src.rag.retriever import search, tokenize
from src.rag.ingest import load_chunks, CHROMA_DIR, get_vectorstore


def index_info():
    count = 0
    if (CHROMA_DIR / "chroma.sqlite3").exists():
        count = len(get_vectorstore().get(include=[])["ids"])
    return {"chunks": len(load_chunks()), "indexed": count, "mode": os.getenv("SEARCH_MODE", "hybrid")}

ROOT = Path(__file__).resolve().parents[2]
RUNBOOK_DIR = ROOT / "data" / "runbooks"

mcp = _Server("knowledge-base")


def _runbook_names() -> list[str]:
    return sorted(p.stem for p in RUNBOOK_DIR.glob("*.md"))


@mcp.tool()
def index_status() -> dict:
    """Inspect lexical corpus and persisted vectors."""
    return index_info()


@mcp.tool()
def list_runbooks() -> list[dict]:
    """List every runbook with its name and title.
    Use the name with get_runbook."""
    result = []
    for name in _runbook_names():
        first_line = (RUNBOOK_DIR / f"{name}.md").read_text(encoding="utf-8").splitlines()[0]
        result.append({"name": name, "title": first_line.lstrip("# ").strip()})
    return result


@mcp.tool()
def search_runbooks(query: str, limit: int = 4) -> list[dict]:
    """Find the runbooks that best match a description of symptoms and evidence,
    for example 'heap usage rising, pods restarting with OOMKilled'.
    Returns distinct runbooks (at least 3), best first, each with a short snippet.
    The snippet is only a hint: ALWAYS call get_runbook on the best match to read
    its Fix section before answering. limit must be 1 to 10."""
    if not query.strip():
        raise ToolError("query must not be empty.")
    if not 1 <= limit <= 10:
        raise ToolError("limit must be between 1 and 10.")

    best: dict = {}                      # one entry per runbook, best chunk first
    for d in search(query, os.getenv("SEARCH_MODE", "hybrid"), k=int(os.getenv("SEARCH_DEPTH", "20"))):
        best.setdefault(d.metadata["runbook"], d)
    top = list(best.values())[:max(limit, 3)]
    return [{"runbook": d.metadata["runbook"],
             "best_matching_section": d.metadata["section"],
             "matched_terms": sorted(set(tokenize(query)) & set(tokenize(d.page_content))),
             "snippet": d.page_content[:300],
             "next_step": "call get_runbook to read the full runbook"} for d in top]

@mcp.tool()
def get_runbook(runbook_name: str) -> str:
    """Get the full text of one runbook by name, for example 'memory_leak'.
    Call list_runbooks or search_runbooks first to find valid names."""
    if runbook_name not in _runbook_names():
        raise ToolError(f"Unknown runbook '{runbook_name}'. Call list_runbooks for valid names.")
    return (RUNBOOK_DIR / f"{runbook_name}.md").read_text(encoding="utf-8")


if __name__ == "__main__":
    mcp.run()  # stdio transport; never print() to stdout here