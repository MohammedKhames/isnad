"""Upload + background processing, with SQLite instead of Postgres and fakes for
Celery, Docling, the embedder and Qdrant (fast, no services needed)."""
from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient

FAKE_PDF = b"%PDF-1.7\n" + b"x" * 100


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL_OVERRIDE", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))

    from app.core import config
    import app.db as db
    config.get_settings.cache_clear()
    db._engine.cache_clear()
    db._session_factory.cache_clear()
    db.init_db()

    import app.api.documents as documents
    import app.main as main
    importlib.reload(main)

    queued: list[int] = []
    monkeypatch.setattr(documents.worker, "enqueue_ingestion", queued.append)
    yield TestClient(main.app), queued

    config.get_settings.cache_clear()
    db._engine.cache_clear()
    db._session_factory.cache_clear()


def upload(client, name="policy.pdf", content=FAKE_PDF):
    return client.post("/documents", files={"file": (name, content, "application/pdf")})


def test_upload_is_queued(env):
    client, queued = env
    r = upload(client)
    assert r.status_code == 202
    body = r.json()
    assert body["document"]["status"] == "queued"
    assert body["duplicate"] is False
    assert queued == [body["document"]["id"]]


def test_same_file_twice_is_not_processed_again(env):
    client, queued = env
    first = upload(client).json()["document"]["id"]
    second = upload(client, name="renamed.pdf").json()
    assert second["duplicate"] is True
    assert second["document"]["id"] == first
    assert queued == [first]                      # processed only once


@pytest.mark.parametrize("name,content,reason", [
    ("empty.pdf", b"", "empty"),
    ("notes.txt", FAKE_PDF, "Only PDF"),
    ("fake.pdf", b"PK\x03\x04 this is a zip/docx", "not a valid PDF"),
])
def test_bad_files_are_rejected(env, name, content, reason):
    client, queued = env
    r = upload(client, name=name, content=content)
    assert r.status_code == 422
    assert reason in r.json()["detail"]
    assert queued == []


def test_path_tricks_are_neutralised():
    from app.ingestion.service import safe_filename
    assert safe_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert safe_filename("لائحة الإجازات.pdf") == "لائحة_الإجازات.pdf"


def test_processing_success_and_versioning(env, monkeypatch):
    client, queued = env
    import app.ingestion.chunker as chunker
    import app.retrieval.embedder as embedder
    import app.retrieval.vector_store as vs
    from app.ingestion.chunker import Chunk
    from app.ingestion.service import process_document

    deleted = []
    monkeypatch.setattr(chunker, "chunk_pdf", lambda path, source_name=None: [
        Chunk(chunk_id="c1", source_file=source_name, chunk_index=0, page_start=1, page_end=3,
              headings=[], language="en", text="t", text_for_embedding="t", token_count=1)])
    monkeypatch.setattr(embedder, "embed", lambda texts: [[0.0] for _ in texts])
    monkeypatch.setattr(vs, "get_client", lambda: None)
    monkeypatch.setattr(vs, "ensure_collection", lambda c: None)
    monkeypatch.setattr(vs, "delete_by_source", lambda c, name: deleted.append(name))
    monkeypatch.setattr(vs, "upsert_chunks", lambda c, chunks, vectors: None)

    v1 = upload(client, content=FAKE_PDF + b"v1").json()["document"]["id"]
    process_document(v1)
    doc = client.get(f"/documents/{v1}").json()
    assert (doc["status"], doc["chunks"], doc["pages"]) == ("indexed", 1, 3)

    v2 = upload(client, content=FAKE_PDF + b"v2").json()["document"]["id"]   # same name, new content
    process_document(v2)
    assert client.get(f"/documents/{v2}").json()["status"] == "indexed"
    assert client.get(f"/documents/{v1}").json()["status"] == "superseded"
    assert deleted == ["policy.pdf", "policy.pdf"]   # old chunks removed before re-indexing


def test_processing_failure_is_recorded(env, monkeypatch):
    client, _ = env
    import app.ingestion.chunker as chunker
    from app.ingestion.service import process_document

    def broken(path, source_name=None):
        raise RuntimeError("Docling crashed")
    monkeypatch.setattr(chunker, "chunk_pdf", broken)

    doc_id = upload(client).json()["document"]["id"]
    process_document(doc_id)
    doc = client.get(f"/documents/{doc_id}").json()
    assert doc["status"] == "failed"
    assert "Docling crashed" in doc["error"]


def test_unknown_document_is_404(env):
    client, _ = env
    assert client.get("/documents/999").status_code == 404
