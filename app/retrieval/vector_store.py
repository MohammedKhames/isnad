"""Store and search chunks in Qdrant.

Qdrant keeps, for every chunk:
  * a VECTOR  (the embedding, used to find similar meaning)
  * a PAYLOAD (normal JSON: text, file, pages, headings...) returned with results
"""
from __future__ import annotations

import uuid

from qdrant_client import QdrantClient, models

from app.core.config import get_settings
from app.ingestion.chunker import Chunk
from app.retrieval.embedder import DIMENSION

COLLECTION = "isnad_chunks"


def get_client() -> QdrantClient:
    return QdrantClient(url=get_settings().qdrant_url)


def ensure_collection(client: QdrantClient) -> None:
    """Create the collection once. Cosine distance = compare vector directions."""
    if not client.collection_exists(COLLECTION):
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=models.VectorParams(size=DIMENSION, distance=models.Distance.COSINE),
        )
        # Index the fields we will filter on later (faster filtered search)
        for field in ("source_file", "language"):
            client.create_payload_index(COLLECTION, field, models.PayloadSchemaType.KEYWORD)


def point_id(chunk_id: str) -> str:
    """Qdrant ids must be integers or UUIDs; derive a stable UUID from our chunk_id."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))


def upsert_chunks(client: QdrantClient, chunks: list[Chunk], vectors: list[list[float]]) -> None:
    """Insert or update (upsert) chunks. Re-running on the same file overwrites, no duplicates."""
    points = [
        models.PointStruct(
            id=point_id(chunk.chunk_id),
            vector=vector,
            payload=chunk.model_dump(exclude={"text_for_embedding"}),
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    client.upsert(collection_name=COLLECTION, points=points, wait=True)


def delete_by_source(client: QdrantClient, source_file: str) -> None:
    """Remove every chunk of one document (used when a new version replaces it)."""
    if not client.collection_exists(COLLECTION):
        return
    client.delete(
        collection_name=COLLECTION,
        points_selector=models.FilterSelector(filter=models.Filter(must=[
            models.FieldCondition(key="source_file", match=models.MatchValue(value=source_file)),
        ])),
        wait=True,
    )


def search(client: QdrantClient, query_vector: list[float], top_k: int = 5) -> list[models.ScoredPoint]:
    return client.query_points(
        collection_name=COLLECTION,
        query=query_vector,
        limit=top_k,
        with_payload=True,
    ).points
