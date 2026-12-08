"""Access control: authentication, roles, and — most important — tenant isolation."""
from __future__ import annotations

from qdrant_client import QdrantClient, models

import app.api.ask as ask_module
from app.generation.answerer import Answer
from app.ingestion.chunker import Chunk
from app.retrieval import vector_store as vs
from app.retrieval.access import AccessScope

FAKE_PDF = b"%PDF-1.7\n" + b"x" * 100


# ---------- 1. Isolation inside Qdrant (real Qdrant engine, in memory) ----------

def _store_with_two_tenants() -> QdrantClient:
    client = QdrantClient(":memory:")
    client.create_collection(vs.COLLECTION, vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE))
    chunks = []
    for tenant in ("nile_co", "gulf_co"):
        for level in (1, 2, 3):
            chunks.append(Chunk(chunk_id=f"{tenant}-{level}", source_file=f"{tenant}.pdf", chunk_index=level,
                                page_start=1, page_end=1, headings=[], language="en", text="leave policy",
                                text_for_embedding="leave policy", token_count=2,
                                tenant=tenant, access_level=level))
    vs.upsert_chunks(client, chunks, [[1.0, 0.0]] * len(chunks))   # identical vectors: all equally "relevant"
    return client


def _visible(client, scope):
    return {p.payload["chunk_id"] for p in vs.search(client, [1.0, 0.0], top_k=100, scope=scope)}


def test_employee_sees_only_own_tenant_level_1():
    assert _visible(_store_with_two_tenants(), AccessScope("nile_co", 1)) == {"nile_co-1"}


def test_manager_sees_levels_1_and_2():
    assert _visible(_store_with_two_tenants(), AccessScope("nile_co", 2)) == {"nile_co-1", "nile_co-2"}


def test_zero_cross_tenant_leakage_even_for_admins():
    """The proposal's isolation test: tenant A must get ZERO chunks from tenant B."""
    store = _store_with_two_tenants()
    for clearance in (1, 2, 3):
        seen = _visible(store, AccessScope("nile_co", clearance))
        assert not any(cid.startswith("gulf_co") for cid in seen)


def test_same_filename_in_two_tenants_does_not_collide():
    store = _store_with_two_tenants()
    vs.delete_by_source(store, "nile_co.pdf", tenant="gulf_co")   # wrong tenant: must delete nothing
    assert store.count(vs.COLLECTION).count == 6


# ---------- 2. Authentication and roles through the API ----------

def test_wrong_password_is_rejected(app_env):
    client, _, _ = app_env
    r = client.post("/auth/token", data={"username": "nile_admin", "password": "nope"})
    assert r.status_code == 401


def test_endpoints_require_a_token(app_env):
    client, _, _ = app_env
    assert client.post("/ask", json={"question": "سؤال"}).status_code == 401
    assert client.get("/documents").status_code == 401


def test_forged_token_is_rejected(app_env):
    client, _, _ = app_env
    headers = {"Authorization": "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJuaWxlX2FkbWluIn0.fake"}
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_employee_cannot_upload(app_env):
    client, login, _ = app_env
    r = client.post("/documents", files={"file": ("a.pdf", FAKE_PDF, "application/pdf")},
                    headers=login("nile_employee"))
    assert r.status_code == 403


def test_documents_are_invisible_across_tenants(app_env):
    client, login, _ = app_env
    doc = client.post("/documents", files={"file": ("nile.pdf", FAKE_PDF, "application/pdf")},
                      headers=login("nile_admin")).json()["document"]
    assert doc["tenant"] == "nile_co"
    assert client.get(f"/documents/{doc['id']}", headers=login("gulf_admin")).status_code == 404
    assert client.get("/documents", headers=login("gulf_admin")).json() == []
    assert len(client.get("/documents", headers=login("nile_employee")).json()) == 1


def test_confidential_document_hidden_from_employee(app_env):
    client, login, _ = app_env
    client.post("/documents", files={"file": ("salaries.pdf", FAKE_PDF, "application/pdf")},
                data={"access_level": "3"}, headers=login("nile_admin"))
    assert client.get("/documents", headers=login("nile_employee")).json() == []
    assert len(client.get("/documents", headers=login("nile_admin")).json()) == 1


def test_ask_uses_scope_from_token_not_from_body(app_env, monkeypatch):
    client, login, _ = app_env
    seen = {}

    def fake_answer(question, scope=None, on_delta=None):
        seen["scope"] = scope
        return Answer(question=question, text="ok", model="fake")
    monkeypatch.setattr(ask_module, "answer_question", fake_answer)

    # an attacker adds "tenant" to the body: it must be ignored
    r = client.post("/ask", json={"question": "سؤال", "tenant": "gulf_co"}, headers=login("nile_employee"))
    assert r.status_code == 200
    assert seen["scope"] == AccessScope("nile_co", 1)
