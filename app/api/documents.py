"""Document upload and status endpoints."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from app import worker
from app.api.auth import current_user, require_admin
from app.db import get_session
from app.ingestion.service import UploadRejected, register_upload
from app.models import Document, User

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)   # build it straight from the SQLAlchemy object

    id: int
    filename: str
    tenant: str
    access_level: int
    uploaded_by: str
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
async def upload_document(
    file: UploadFile = File(...),
    access_level: int = Form(1, description="1 = all employees, 2 = managers and admins, 3 = admins only"),
    admin: User = Depends(require_admin),
) -> UploadOut:
    """Admins only. The document belongs to the admin's tenant. Returns immediately (202 Accepted)."""
    content = await file.read()
    try:
        document, is_new = register_upload(file.filename or "", content, tenant=admin.tenant,
                                           access_level=access_level, uploaded_by=admin.username)
    except UploadRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if is_new:
        worker.enqueue_ingestion(document.id)
        message = "Queued for processing. Check GET /documents/{id} for progress."
    else:
        message = "This exact file was already uploaded; returning the existing document."
    return UploadOut(document=DocumentOut.model_validate(document), duplicate=not is_new, message=message)


def _visible(user: User):
    """Same rule as retrieval: own tenant, and access level within the user's clearance."""
    return (Document.tenant == user.tenant) & (Document.access_level <= user.clearance)


@router.get("", response_model=list[DocumentOut])
def list_documents(user: User = Depends(current_user)) -> list[DocumentOut]:
    with get_session() as session:
        docs = session.scalars(select(Document).where(_visible(user)).order_by(Document.id.desc())).all()
        return [DocumentOut.model_validate(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, user: User = Depends(current_user)) -> DocumentOut:
    with get_session() as session:
        doc = session.scalars(select(Document).where(Document.id == document_id, _visible(user))).first()
        if doc is None:
            # 404 (not 403) for other tenants' documents: don't even reveal that they exist
            raise HTTPException(status_code=404, detail="Document not found")
        return DocumentOut.model_validate(doc)
