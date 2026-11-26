"""Chunk runbooks by section, embed with Ollama, store in Chroma.

Run from the project root (venv active):
    python -m src.rag.ingest                      # (re)build the index
    python -m src.rag.ingest "your test query"    # build, then test a search
"""
import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_ollama import OllamaEmbeddings

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

RUNBOOK_DIR = ROOT / "data" / "runbooks"
CHROMA_DIR = ROOT / "data" / "chroma_db"
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
COLLECTION = "runbooks"


def load_chunks() -> list[Document]:
    """One chunk per '## ' section, prefixed with the runbook title for context."""
    docs = []
    for path in sorted(RUNBOOK_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        title = text.splitlines()[0].lstrip("# ").strip()
        for part in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
            section, _, body = part.partition("\n")
            body = body.strip()
            if not body:
                continue
            docs.append(Document(
                page_content=f"{title} - {section.strip()}\n{body}",
                metadata={"runbook": path.stem, "title": title,
                          "section": section.strip()},
            ))
    return docs


def get_vectorstore() -> Chroma:
    return Chroma(
        collection_name=COLLECTION,
        embedding_function=OllamaEmbeddings(model=EMBED_MODEL),
        persist_directory=str(CHROMA_DIR),
    )


def ingest() -> int:
    docs = load_chunks()
    vs = get_vectorstore()
    old_ids = vs.get()["ids"]
    if old_ids:                      # rebuild from scratch, no duplicates
        vs.delete(ids=old_ids)
    vs.add_documents(docs)
    return len(docs)


if __name__ == "__main__":
    n = ingest()
    print(f"Indexed {n} chunks from {len(list(RUNBOOK_DIR.glob('*.md')))} runbooks")

    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        print(f"\nQuery: {query}\n")
        for doc, score in get_vectorstore().similarity_search_with_score(query, k=4):
            print(f"{score:.3f}  {doc.metadata['runbook']}  [{doc.metadata['section']}]")