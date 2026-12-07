"""Ingestion business logic: checks on upload + the full processing of one document.

Kept separate from Celery and FastAPI so it can be tested directly.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from sqlalchemy import select

from app.core.config import get_settings
from app.db import get_session
from app.models import Document, DocumentStatus

PDF_MAGIC = b"%PDF-"   # every real PDF starts with these 5 bytes


class UploadRejected(ValueError):
    """The uploaded file failed an integrity check."""


def safe_filename(name: str) -> str:
    """Keep letters (any language), digits, dot, dash, underscore — nothing that can escape a folder."""
    name = Path(name).name                      # drop any "../../" path parts
    name = re.sub(r"[^\w.\-]", "_", name)
    return name or "document.pdf"


def check_upload(filename: str, content: bytes) -> None:
    """Integrity checks BEFORE we store anything."""
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    if not content:
        raise UploadRejected("The file is empty.")
    if len(content) > max_bytes:
        raise UploadRejected(f"The file is larger than {get_settings().max_upload_mb} MB.")
    if not filename.lower().endswith(".pdf"):
        raise UploadRejected("Only PDF files are accepted.")
    if not content.startswith(PDF_MAGIC):
        # catches renamed files (e.g. a .docx or an image saved as .pdf)
        raise UploadRejected("The file is not a valid PDF (wrong file signature).")


def register_upload(filename: str, content: bytes, tenant: str, access_level: int,
                    uploaded_by: str) -> tuple[Document, bool]:
    """Store the file and create its database row.

    Returns (document, is_new). If the exact same content was already uploaded
    BY THIS TENANT and is not failed, we return that document instead of
    processing it again. (Another tenant uploading the same file gets its own copy.)
    """
    check_upload(filename, content)
    if access_level not in (1, 2, 3):
        raise UploadRejected("access_level must be 1 (all employees), 2 (managers) or 3 (admins).")
    digest = hashlib.sha256(content).hexdigest()
    name = safe_filename(filename)

    with get_session() as session:
        duplicate = session.scalars(
            select(Document).where(Document.sha256 == digest, Document.tenant == tenant,
                                   Document.status != DocumentStatus.FAILED)
        ).first()
        if duplicate:
            return duplicate, False

        folder = Path(get_settings().upload_dir)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / tenant / f"{digest[:12]}_{name}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

        document = Document(filename=name, sha256=digest, size_bytes=len(content), stored_path=str(path),
                            tenant=tenant, access_level=access_level, uploaded_by=uploaded_by)
        session.add(document)
        session.commit()
        return document, True


def process_document(document_id: int) -> None:
    """parse -> chunk -> embed -> index. Runs inside the Celery worker."""
    # heavy imports here, so the API process does not load Docling just to accept uploads
    from app.ingestion.chunker import chunk_pdf
    from app.retrieval.embedder import embed
    from app.retrieval.vector_store import delete_by_source, ensure_collection, get_client, upsert_chunks

    with get_session() as session:
        doc = session.get(Document, document_id)
        if doc is None:
            return
        doc.status, doc.error = DocumentStatus.PROCESSING, None
        session.commit()

        try:
            chunks = chunk_pdf(Path(doc.stored_path), source_name=doc.filename)
            if not chunks:
                raise ValueError("No text could be extracted from this PDF.")
            for chunk in chunks:   # every chunk carries the access rules of its document
                chunk.tenant, chunk.access_level, chunk.document_id = doc.tenant, doc.access_level, doc.id
            vectors = embed([c.text_for_embedding for c in chunks])

            client = get_client()
            ensure_collection(client)
            delete_by_source(client, doc.filename, tenant=doc.tenant)   # remove this tenant's older version
            upsert_chunks(client, chunks, vectors)

            # older rows with the same filename are now replaced
            for old in session.scalars(select(Document).where(
                    Document.filename == doc.filename, Document.tenant == doc.tenant, Document.id != doc.id,
                    Document.status == DocumentStatus.INDEXED)):
                old.status = DocumentStatus.SUPERSEDED

            doc.status = DocumentStatus.INDEXED
            doc.chunks = len(chunks)
            doc.pages = max(c.page_end for c in chunks)
        except Exception as exc:  # noqa: BLE001 — any failure must be visible in the DB, not lost
            doc.status = DocumentStatus.FAILED
            doc.error = f"{type(exc).__name__}: {exc}"[:2000]
        session.commit()
