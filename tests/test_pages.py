"""Source viewer: a cited page comes back as a PNG, only for users allowed to see the document."""
import pymupdf

from app.db import get_session
from app.ingestion.pages import render_page
from app.models import Document


def make_pdf(path, pages=3):
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_text((72, 72), f"Article {i + 1}: the probation period is six months.")
    doc.save(path)


def add_doc(tmp_path, tenant="gulf_co", level=1):
    pdf = tmp_path / f"policy_{tenant}_{level}.pdf"
    make_pdf(pdf)
    with get_session() as s:
        d = Document(filename=pdf.name, tenant=tenant, access_level=level, uploaded_by="x", sha256="0" * 64,
                     size_bytes=pdf.stat().st_size, stored_path=str(pdf), status="indexed", pages=3)
        s.add(d)
        s.commit()
        return d.id


def test_render_page_returns_png_and_marks_text(tmp_path):
    pdf = tmp_path / "a.pdf"
    make_pdf(pdf)
    plain = render_page(pdf, 2)
    marked = render_page(pdf, 2, "the probation period is six months")
    assert plain[:8] == b"\x89PNG\r\n\x1a\n"
    assert marked != plain                      # the highlight changed the picture


def test_page_endpoint_respects_access(app_env, tmp_path):
    client, login, _ = app_env
    doc_id = add_doc(tmp_path)
    ok = client.get(f"/documents/{doc_id}/pages/1", headers=login("gulf_employee"))
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/png"
    assert "private" in ok.headers["cache-control"]
    assert client.get(f"/documents/{doc_id}/pages/1", headers=login("nile_employee")).status_code == 404
    assert client.get(f"/documents/{doc_id}/pages/9", headers=login("gulf_employee")).status_code == 404
    assert client.get(f"/documents/{doc_id}/pages/1").status_code == 401


def test_confidential_page_hidden_from_employee(app_env, tmp_path):
    client, login, _ = app_env
    doc_id = add_doc(tmp_path, level=3)
    assert client.get(f"/documents/{doc_id}/pages/1", headers=login("gulf_employee")).status_code == 404
    assert client.get(f"/documents/{doc_id}/pages/1", headers=login("gulf_admin")).status_code == 200


def test_file_download(app_env, tmp_path):
    client, login, _ = app_env
    doc_id = add_doc(tmp_path)
    r = client.get(f"/documents/{doc_id}/file", headers=login("gulf_employee"))
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
    assert client.get(f"/documents/{doc_id}/file", headers=login("nile_employee")).status_code == 404
