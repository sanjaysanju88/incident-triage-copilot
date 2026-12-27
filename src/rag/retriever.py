"""Vector, BM25 and hybrid (reciprocal rank fusion) search over runbook chunks.

Test from the project root:
    python -m src.rag.retriever "your query"
"""
import logging
import os
import re
import sys
from functools import lru_cache

from rank_bm25 import BM25Okapi

from src.rag.ingest import ensure_indexed, get_vectorstore, load_chunks
from src.rag.providers import embed_provider

log = logging.getLogger(__name__)
_vector_search_disabled_reason: str | None = None


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


@lru_cache(maxsize=1)
def _chunks():
    return load_chunks()


@lru_cache(maxsize=1)
def _bm25():
    return BM25Okapi([tokenize(d.page_content) for d in _chunks()])


@lru_cache(maxsize=1)
def _vectorstore():
    # A cloud replica starts with an empty, ephemeral filesystem. Do not let its
    # first user request synchronously embed the whole runbook corpus with Gemini;
    # that can burst through the project's RPM quota. Cloud vector indexes should
    # be prebuilt and persisted. Until then, hybrid_search falls back to BM25.
    if embed_provider() == "gemini":
        vs = get_vectorstore()
        if not vs.get(limit=1)["ids"]:
            return None
        return vs
    return ensure_indexed()


def _key(doc) -> tuple[str, str]:
    return (doc.metadata["runbook"], doc.metadata["section"])


@lru_cache(maxsize=512)
def vector_search(query: str, k: int = 20):
    """Use vector retrieval when available; fall back cleanly if embeddings are rate-limited.

    A fresh cloud replica may have to build its local Chroma index on its first query.
    If Gemini rejects that work due to quota, keep this process usable with BM25 instead
    of turning the whole investigation into a 502. Remember the failure for this process
    so each follow-up search does not hammer the same exhausted embedding quota.
    """
    global _vector_search_disabled_reason
    if _vector_search_disabled_reason:
        return []
    try:
        vs = _vectorstore()
        if vs is None:
            _vector_search_disabled_reason = "Gemini vector index is empty"
            log.warning(
                "Gemini vector index is empty; using BM25 for this process. "
                "Prebuild the index and persist CHROMA_DIR to enable vector retrieval."
            )
            return []
        return vs.similarity_search(query, k=k)
    except Exception as exc:
        _vector_search_disabled_reason = f"{type(exc).__name__}: {exc}"
        log.warning(
            "Vector runbook search failed; disabling vector search for this process. "
            "Hybrid retrieval will use BM25 until restart."
        )
        return []

@lru_cache(maxsize=512)
def bm25_search(query: str, k: int = 20):
    scores = _bm25().get_scores(list(dict.fromkeys(tokenize(query))))
    top = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return [_chunks()[i] for i in top if scores[i] > 0]


def hybrid_search(query: str, k: int = 20, rrf_k: int | None = None):
    """Reciprocal rank fusion: a chunk ranked high by either method rises."""
    rrf_k = rrf_k or max(1, int(os.getenv('RRF_K', '60')))
    fused: dict = {}
    docs: dict = {}
    for ranking in (vector_search(query, k), bm25_search(query, k)):
        for rank, doc in enumerate(ranking, start=1):
            key = _key(doc)
            docs[key] = doc
            fused[key] = fused.get(key, 0.0) + 1.0 / (rrf_k + rank)
    return [docs[key] for key in sorted(fused, key=fused.get, reverse=True)]


def search(query: str, mode: str = "hybrid", k: int = 20):
    docs = {"vector": vector_search, "bm25": bm25_search, "hybrid": hybrid_search}[mode](query, k)
    return filter_sections(docs)


def filter_sections(docs):
    allowed = {x.strip().lower() for x in os.getenv("SEARCH_SECTIONS", "").split(",") if x.strip()}
    return [d for d in docs if not allowed or d.metadata["section"].lower() in allowed]


def rank_runbooks(query: str, mode: str = "hybrid") -> list[str]:
    """Runbook names in best-first order, one entry per runbook."""
    ranked: list[str] = []
    for doc in search(query, mode):
        name = doc.metadata["runbook"]
        if name not in ranked:
            ranked.append(name)
    return ranked


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "pages get slower through the day and pods restart"
    for mode in ("vector", "bm25", "hybrid"):
        print(f"{mode:7} -> {rank_runbooks(q, mode)[:5]}")
