"""Celery worker: runs slow jobs outside the API process.

Start it (in its own terminal):
  uv run celery -A app.worker worker --pool=solo --loglevel=info

--pool=solo = one job at a time in the main process. We need this because the
worker uses the GPU (Docling + BGE-M3), and CUDA does not like forked processes.
"""
from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("isnad", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,           # if the worker crashes mid-job, the job goes back to the queue
    worker_prefetch_multiplier=1,  # take one job at a time
)


@celery_app.task(name="ingest_document")
def ingest_document(document_id: int) -> None:
    from app.db import init_db
    from app.ingestion.service import process_document
    init_db()
    process_document(document_id)


def enqueue_ingestion(document_id: int) -> None:
    """Put a job on the Redis queue (returns immediately)."""
    ingest_document.delay(document_id)
