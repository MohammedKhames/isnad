"""Upload + background processing (SQLite + fakes; see conftest.py)."""
from __future__ import annotations

import pytest

FAKE_PDF = b"%PDF-1.7\n" + b"x" * 100


def upload(client, headers, name="policy.pdf", content=FAKE_PDF, level="1"):
    return client.post("/documents", files={"file": (name, content, "application/pdf")},
                       data={"access_level": level}, headers=headers)


def test_upload_is_queued(app_env):
    client, login, queued = app_env
    r = upload(client, login("nile_admin"))
    assert r.status_code == 202
    body = r.json()
    assert body["document"]["status"] == "queued"
    assert body["document"]["uploaded_by"] == "nile_admin"
    assert body["duplicate"] is False
    assert queued == [body["document"]["id"]]


def test_same_file_twice_is_not_processed_again(app_env):
    client, login, queued = app_env
    first = upload(client, login("nile_admin")).json()["document"]["id"]
    second = upload(client, login("nile_admin"), name="renamed.pdf").json()
    assert second["duplicate"] is True
    assert second["document"]["id"] == first
    assert queued == [first]


def test_same_file_in_another_tenant_gets_its_own_copy(app_env):
    client, login, queued = app_env
    a = upload(client, login("nile_admin")).json()
    b = upload(client, login("gulf_admin")).json()
    assert b["duplicate"] is False and a["document"]["id"] != b["document"]["id"]
    assert len(queued) == 2


@pytest.mark.parametrize("name,content,level,reason", [
    ("empty.pdf", b"", "1", "empty"),
    ("notes.txt", FAKE_PDF, "1", "Only PDF"),
    ("fake.pdf", b"PK\x03\x04 this is a zip/docx", "1", "not a valid PDF"),
    ("ok.pdf", FAKE_PDF, "7", "access_level"),
])
def test_bad_files_are_rejected(app_env, name, content, level, reason):
    client, login, queued = app_env
    r = upload(client, login("nile_admin"), name=name, content=content, level=level)
    assert r.status_code == 422
    assert reason in r.json()["detail"]
    assert queued == []


def test_path_tricks_are_neutralised():
    from app.ingestion.service import safe_filename
    assert safe_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert safe_filename("لائحة الإجازات.pdf") == "لائحة_الإجازات.pdf"


def _fake_pipeline(monkeypatch, captured):
    import app.ingestion.chunker as chunker
    import app.retrieval.embedder as embedder
    import app.retrieval.vector_store as vs
    from app.ingestion.chunker import Chunk

    monkeypatch.setattr(chunker, "chunk_pdf", lambda path, source_name=None: [
        Chunk(chunk_id="c1", source_file=source_name, chunk_index=0, page_start=1, page_end=3,
              headings=[], language="en", text="t", text_for_embedding="t", token_count=1)])
    monkeypatch.setattr(embedder, "embed", lambda texts: [[0.0] for _ in texts])
    monkeypatch.setattr(vs, "get_client", lambda: None)
    monkeypatch.setattr(vs, "ensure_collection", lambda c: None)
    monkeypatch.setattr(vs, "delete_by_source", lambda c, name, tenant=None: captured["deleted"].append((name, tenant)))
    monkeypatch.setattr(vs, "upsert_chunks", lambda c, chunks, vectors: captured["chunks"].extend(chunks))


def test_processing_success_and_versioning(app_env, monkeypatch):
    client, login, _ = app_env
    from app.ingestion.service import process_document
    captured = {"deleted": [], "chunks": []}
    _fake_pipeline(monkeypatch, captured)
    admin = login("nile_admin")

    v1 = upload(client, admin, content=FAKE_PDF + b"v1", level="2").json()["document"]["id"]
    process_document(v1)
    doc = client.get(f"/documents/{v1}", headers=admin).json()
    assert (doc["status"], doc["chunks"], doc["pages"]) == ("indexed", 1, 3)
    # chunks inherit the document's access rules
    assert (captured["chunks"][0].tenant, captured["chunks"][0].access_level) == ("nile_co", 2)

    v2 = upload(client, admin, content=FAKE_PDF + b"v2").json()["document"]["id"]
    process_document(v2)
    assert client.get(f"/documents/{v2}", headers=admin).json()["status"] == "indexed"
    assert client.get(f"/documents/{v1}", headers=admin).json()["status"] == "superseded"
    assert captured["deleted"] == [("policy.pdf", "nile_co"), ("policy.pdf", "nile_co")]


def test_processing_failure_is_recorded(app_env, monkeypatch):
    client, login, _ = app_env
    import app.ingestion.chunker as chunker
    from app.ingestion.service import process_document

    def broken(path, source_name=None):
        raise RuntimeError("Docling crashed")
    monkeypatch.setattr(chunker, "chunk_pdf", broken)

    admin = login("nile_admin")
    doc_id = upload(client, admin).json()["document"]["id"]
    process_document(doc_id)
    doc = client.get(f"/documents/{doc_id}", headers=admin).json()
    assert doc["status"] == "failed"
    assert "Docling crashed" in doc["error"]


def test_unknown_document_is_404(app_env):
    client, login, _ = app_env
    assert client.get("/documents/999", headers=login("nile_admin")).status_code == 404
