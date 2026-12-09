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
    assert plain.png[:8] == b"\x89PNG\r\n\x1a\n" and plain.box is None
    assert marked.png != plain.png              # the highlight changed the picture
    x0, y0, x1, y1 = marked.box
    assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1


def test_marks_every_line_even_when_line_breaks_differ(tmp_path):
    """The chunk text is wrapped differently from the PDF: all 3 PDF lines must still be marked."""
    pdf = tmp_path / "b.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(["Employee appointed for the first time shall be subject",
                              "to a six-month probationary period, which may be extended",
                              "for a similar period if performance was low."]):
        page.insert_text((72, 100 + 16 * i), line)
    page.insert_text((72, 200), "Unrelated text about salaries and grades.")
    doc.save(pdf)
    chunk = ("1. Employee appointed for the first time shall be subject to a six-month\n"
             "probationary period, which may be extended for a similar period if\nperformance was low.")
    box = render_page(pdf, 1, chunk).box
    assert box is not None
    height_pt = (box[3] - box[1]) * 842          # A4 height in points
    assert height_pt > 35                        # covers 3 lines (~16 pt each), not just the first
    assert box[3] * 842 < 195                    # and stops before the unrelated line


def test_no_mark_for_unrelated_text(tmp_path):
    pdf = tmp_path / "c.pdf"
    make_pdf(pdf)
    assert render_page(pdf, 1, "annual leave is thirty days for long service").box is None


def test_page_endpoint_respects_access(app_env, tmp_path):
    client, login, _ = app_env
    doc_id = add_doc(tmp_path)
    ok = client.get(f"/documents/{doc_id}/pages/1", headers=login("gulf_employee"))
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/png"
    assert "private" in ok.headers["cache-control"]
    marked = client.get(f"/documents/{doc_id}/pages/1", params={"highlight": "the probation period is six months"},
                        headers=login("gulf_employee"))
    assert len(marked.headers["x-highlight-box"].split(",")) == 4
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


def test_letter_fallback_when_pdf_words_are_split(tmp_path):
    """The Egyptian law's text layer splits and glues words ('العما' + 'ل'); letters still match."""
    pdf = tmp_path / "split.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Emp loyee app ointed fo r th efi rst ti me sh all be sub ject")
    page.insert_text((72, 200), "Unrelated text about salaries and grades.")
    doc.save(pdf)
    box = render_page(pdf, 1, "Employee appointed for the first time shall be subject").box
    assert box is not None and box[3] * 842 < 150      # marks the split line, not the unrelated one
