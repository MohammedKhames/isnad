"""Cross-encoder reranking with bge-reranker-v2-m3 (multilingual).

Embedding search compares two vectors made SEPARATELY (fast, approximate).
A cross-encoder reads the question and the passage TOGETHER and scores how well
the passage answers the question (slow, precise). So we use it only on the
few dozen candidates that embedding search already found.
"""
from __future__ import annotations

from functools import lru_cache

import torch
from FlagEmbedding import FlagReranker

MODEL_NAME = "BAAI/bge-reranker-v2-m3"


@lru_cache
def _model() -> FlagReranker:
    on_gpu = torch.cuda.is_available()
    return FlagReranker(MODEL_NAME, use_fp16=on_gpu, devices="cuda:0" if on_gpu else "cpu",
                        max_length=1024)


def rerank_scores(question: str, passages: list[str]) -> list[float]:
    """Relevance score in [0, 1] for each passage (higher = better answer)."""
    if not passages:
        return []
    scores = _model().compute_score([[question, p] for p in passages], normalize=True)
    return [float(s) for s in (scores if isinstance(scores, list) else [scores])]
