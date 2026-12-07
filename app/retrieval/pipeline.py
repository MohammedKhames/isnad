"""The retrieval pipeline used by BOTH the API and the evaluation scripts.

    question vector ──► Qdrant top N candidates ──► (optional) reranker ──► top k

Keeping one shared function guarantees that what we evaluate is exactly what
users get.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.config import get_settings
from app.retrieval.access import AccessScope
from app.retrieval.reranker import rerank_scores
from app.retrieval.vector_store import get_client, search


@dataclass
class Hit:
    payload: dict
    score: float          # final score used for ranking
    dense_score: float    # original embedding similarity (kept for analysis)


def retrieve(question: str, query_vector: list[float], top_k: int = 5,
             use_reranker: bool | None = None, candidates: int | None = None,
             scope: AccessScope | None = None) -> list[Hit]:
    settings = get_settings()
    use_reranker = settings.use_reranker if use_reranker is None else use_reranker
    candidates = settings.rerank_candidates if candidates is None else candidates

    # the access filter is applied by Qdrant INSIDE the search: forbidden chunks never leave the database
    points = search(get_client(), query_vector, top_k=candidates if use_reranker else top_k, scope=scope)
    hits = [Hit(payload=p.payload, score=p.score, dense_score=p.score) for p in points]

    if use_reranker and hits:
        # the reranker reads the same text the embedding saw: headings + chunk text
        texts = [" > ".join(h.payload["headings"]) + "\n" + h.payload["text"] for h in hits]
        for hit, score in zip(hits, rerank_scores(question, texts), strict=True):
            hit.score = score
        hits.sort(key=lambda h: h.score, reverse=True)

    return hits[:top_k]
