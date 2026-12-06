"""Step 6a — Embed every chunk in data/processed/chunks/*.jsonl and store it in Qdrant.

Run:  uv run python scripts/index_chunks.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ingestion.chunker import Chunk  # noqa: E402
from app.retrieval.embedder import embed  # noqa: E402
from app.retrieval.vector_store import COLLECTION, ensure_collection, get_client, upsert_chunks  # noqa: E402

CHUNKS_DIR = Path("data/processed/chunks")


def main() -> None:
    client = get_client()
    ensure_collection(client)

    for jsonl in sorted(CHUNKS_DIR.glob("*.jsonl")):
        chunks = [Chunk.model_validate_json(line) for line in jsonl.read_text(encoding="utf-8").splitlines()]
        start = time.perf_counter()
        vectors = embed([c.text_for_embedding for c in chunks])
        upsert_chunks(client, chunks, vectors)
        print(f"{jsonl.name}: {len(chunks)} chunks indexed in {time.perf_counter() - start:.1f} s")

    total = client.count(COLLECTION).count
    print(f"\nCollection '{COLLECTION}' now holds {total} chunks.")
    print("Look at it in the browser: http://localhost:6333/dashboard")


if __name__ == "__main__":
    main()
