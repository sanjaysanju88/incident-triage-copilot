"""Cross-process exclusion, audit and timing. Never log request bodies."""
import asyncio
import logging
import json
import sqlite3
import time
from contextlib import asynccontextmanager, closing, contextmanager
from pathlib import Path

log = logging.getLogger("uvicorn.error")


@contextmanager
def exclusive(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db:
        db.execute("BEGIN IMMEDIATE")
        yield


@asynccontextmanager
async def incident_lock(path, iid, url):
    if url:
        import psycopg
        async with await psycopg.AsyncConnection.connect(url) as conn:
            await conn.execute("SELECT pg_advisory_xact_lock(7093, %s)", (int(iid[4:]),))
            yield
        return
    import aiosqlite
    async with aiosqlite.connect(str(path) + "." + iid + ".lock", timeout=5) as db:
        await db.execute("BEGIN IMMEDIATE")
        yield


async def measured(name, invoke, timeout, retries=0):
    for attempt in range(retries + 1):
        start = time.monotonic()
        status, tokens = "failed", None
        try:
            result = await asyncio.wait_for(invoke(), timeout)
            tokens = (getattr(result, "usage_metadata", None) or {}).get("total_tokens")
            status = "ok"
            return result
        except (TimeoutError, ConnectionError):
            if attempt == retries:
                raise
            status = "retry"
        finally:
            log.info("operation=%s status=%s attempt=%d ms=%d tokens=%s", name, status,
                     attempt + 1, (time.monotonic() - start)*1000, tokens)


async def audit(path, url, iid, decision, outcome):
    """Persist review metadata separately from removable workflow state."""
    entry = json.dumps({"incident": iid, "review": decision, "outcome": outcome})
    schema = "CREATE TABLE IF NOT EXISTS triage_reviews (event TEXT NOT NULL)"
    if url:
        import psycopg
        async with await psycopg.AsyncConnection.connect(url) as conn:
            await conn.execute(schema)
            await conn.execute("INSERT INTO triage_reviews VALUES (%s)", (entry,))
    else:
        import aiosqlite
        async with aiosqlite.connect(str(path)) as db:
            await db.execute(schema)
            await db.execute("INSERT INTO triage_reviews VALUES (?)", (entry,))
            await db.commit()
