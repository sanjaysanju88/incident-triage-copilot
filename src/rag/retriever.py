"""Vector, BM25 and hybrid (reciprocal rank fusion) search over runbook chunks.

Test from the project root:
    python -m src.rag.retriever "your query"
"""
import re
import sys
from functools import lru_cache

from rank_bm25 import BM25Okapi

from src.rag.ingest import get_vectorstore, load_chunks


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
    return get_vectorstore()


def _key(doc) -> tuple[str, str]:
    return (doc.metadata["runbook"], doc.metadata["section"])


@lru_cache(maxsize=512)
def vector_search(query: str, k: int = 20):
    return _vectorstore().similarity_search(query, k=k)

@lru_cache(maxsize=512)
def bm25_search(query: str, k: int = 20):
    scores = _bm25().get_scores(list(dict.fromkeys(tokenize(query))))
    top = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
    return [_chunks()[i] for i in top]


def hybrid_search(query: str, k: int = 20, rrf_k: int = 60):
    """Reciprocal rank fusion: a chunk ranked high by either method rises."""
    fused: dict = {}
    docs: dict = {}
    for ranking in (vector_search(query, k), bm25_search(query, k)):
        for rank, doc in enumerate(ranking, start=1):
            key = _key(doc)
            docs[key] = doc
            fused[key] = fused.get(key, 0.0) + 1.0 / (rrf_k + rank)
    return [docs[key] for key in sorted(fused, key=fused.get, reverse=True)]


def search(query: str, mode: str = "hybrid", k: int = 20):
    return {"vector": vector_search, "bm25": bm25_search, "hybrid": hybrid_search}[mode](query, k)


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