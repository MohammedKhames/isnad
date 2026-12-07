"""Document upload and status endpoints."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app import worker
from app.db import get_session
from app.ingestion.service import UploadRejected, register_upload
from app.models import Document

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)   # build it straight from the SQLAlchemy object

    id: int
    filename: str
    sha256: str
    size_bytes: int
    status: str
    pages: int | None
    chunks: int | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class UploadOut(BaseModel):
    document: DocumentOut
    duplicate: bool
    message: str


@router.post("", response_model=UploadOut, status_code=202)
async def upload_document(file: UploadFile = File(...)) -> UploadOut:
    """Accept a PDF, check it, and queue it for processing. Returns immediately (202 Accepted)."""
    content = await file.read()
    try:
        document, is_new = register_upload(file.filename or "", content)
    except UploadRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if is_new:
        worker.enqueue_ingestion(document.id)
        message = "Queued for processing. Check GET /documents/{id} for progress."
    else:
        message = "This exact file was already uploaded; returning the existing document."
    return UploadOut(document=DocumentOut.model_validate(document), duplicate=not is_new, message=message)


@router.get("", response_model=list[DocumentOut])
def list_documents() -> list[DocumentOut]:
    with get_session() as session:
        docs = session.scalars(select(Document).order_by(Document.id.desc())).all()
        return [DocumentOut.model_validate(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: int) -> DocumentOut:
    with get_session() as session:
        doc = session.get(Document, document_id)
        if doc is None:
            raise HTTPException(status_code=404, detail="Document not found")
        return DocumentOut.model_validate(doc)
