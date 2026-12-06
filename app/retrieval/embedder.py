"""Text -> vectors with BGE-M3 (multilingual: Arabic + English in ONE vector space).

An embedding is a list of 1024 numbers that captures the MEANING of a text.
Texts with similar meaning get vectors pointing in a similar direction, even
across languages:  "الإجازة السنوية"  ≈  "annual leave".
"""
from __future__ import annotations

from functools import lru_cache

import torch
from FlagEmbedding import BGEM3FlagModel

MODEL_NAME = "BAAI/bge-m3"
DIMENSION = 1024
BATCH_SIZE = 16


@lru_cache  # load the 2 GB model only once per process
def _model() -> BGEM3FlagModel:
    on_gpu = torch.cuda.is_available()
    return BGEM3FlagModel(
        MODEL_NAME,
        use_fp16=on_gpu,                      # half precision: 2x faster, half the VRAM
        devices="cuda:0" if on_gpu else "cpu",
    )


def embed(texts: list[str]) -> list[list[float]]:
    """Return one 1024-dim dense vector per text (already L2-normalized)."""
    output = _model().encode(
        texts,
        batch_size=BATCH_SIZE,
        max_length=1024,
        return_dense=True,
        return_sparse=False,   # sparse (keyword) vectors come in the hybrid-search step
    )
    return output["dense_vecs"].tolist()
