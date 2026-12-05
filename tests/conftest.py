"""Shared fixtures: small synthetic PDFs generated on the fly (no binary samples committed).

Every fixture writes into pytest's ``tmp_path``, so tests never touch repository
files and need no machine-specific paths. Content is invented for the tests
(license-safe). Fixtures built with ReportLab are noted; the older ones use PyMuPDF.
"""
import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import pymupdf


@pytest.fixture
def text_pdf(tmp_path) -> Path:
    """3-page PDF with text, a URL link, a highlight+comment, a bookmark outline, metadata and a shape."""
    doc = pymupdf.open()
    for n in range(1, 4):
        pg = doc.new_page()
        pg.insert_text((72, 100), f"Page {n} hello world", fontsize=14)
    p0 = doc[0]
    doc[0].insert_text((72, 140), "Visit our site", fontsize=12)
    doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 128, 180, 144),
                        "uri": "https://example.org/docs"})
    doc[0].insert_text((72, 180), "see https://plain.example.com/x for more", fontsize=11)
    hl = p0.add_highlight_annot(p0.search_for("hello world")[0])
    hl.set_info(content="check this", title="Reviewer")
    hl.update()
    doc[1].draw_rect(pymupdf.Rect(100, 300, 200, 360), color=(1, 0, 0), fill=(0, 0, 1))
    doc.set_toc([[1, "Intro", 1], [2, "Details", 2], [1, "End", 3]])
    doc.set_metadata({"title": "Sample Title", "author": "Ada", "subject": "Testing"})
    p = tmp_path / "text.pdf"
    doc.save(p)
    return p


@pytest.fixture
def table_pdf(tmp_path) -> Path:
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
    from reportlab.lib import colors
    t = Table([["Item", "Qty", "Price"], ["Apple", "3", "1.50"], ["Pear", "5", "2.25"]])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 1, colors.black)]))
    p = tmp_path / "table.pdf"
    SimpleDocTemplate(str(p)).build([t])
    return p


@pytest.fixture
def scanned_pdf(tmp_path) -> Path:
    """Image-only PDF (no text layer) of printed text, slightly skewed."""
    src = pymupdf.open()
    pg = src.new_page()
    pg.insert_textbox(pymupdf.Rect(60, 80, 540, 300), "INVOICE TOTAL 123.45\nThe quick brown fox jumps",
                      fontsize=26)
    pix = pg.get_pixmap(dpi=200)
    from PIL import Image
    import io
    img = Image.open(io.BytesIO(pix.tobytes("png"))).rotate(2, expand=False, fillcolor="white")
    buf = io.BytesIO(); img.save(buf, "PNG")
    doc = pymupdf.open()
    new = doc.new_page(width=pg.rect.width, height=pg.rect.height)
    new.insert_image(new.rect, stream=buf.getvalue())
    p = tmp_path / "scan.pdf"
    doc.save(p)
    return p


@pytest.fixture
def form_pdf(tmp_path) -> Path:
    doc = pymupdf.open()
    pg = doc.new_page()
    for name, y, kind in (("full_name", 100, pymupdf.PDF_WIDGET_TYPE_TEXT),
                          ("agree", 150, pymupdf.PDF_WIDGET_TYPE_CHECKBOX)):
        w = pymupdf.Widget()
        w.field_name, w.field_type = name, kind
        w.rect = pymupdf.Rect(100, y, 300, y + 20)
        pg.add_widget(w)
    p = tmp_path / "form.pdf"
    doc.save(p)
    return p


# ---------------------------------------------------------------- Stage 5 fixtures
USER_PW = "open-sesame"      # user (open) password used by encrypted fixtures
OWNER_PW = "owner-secret"    # owner password used by encrypted fixtures


@pytest.fixture
def multipage_pdf(tmp_path) -> Path:
    """ReportLab: 5 pages, each with a unique marker word (MARKER1..MARKER5) so edits are checkable."""
    from reportlab.pdfgen import canvas
    p = tmp_path / "multi.pdf"
    c = canvas.Canvas(str(p), pagesize=(300, 400))
    for n in range(1, 6):
        c.drawString(40, 350, f"MARKER{n} body text of page {n}")
        c.showPage()
    c.save()
    return p


@pytest.fixture
def mixed_size_pdf(tmp_path) -> Path:
    """ReportLab: page 1 is 200x300 pt, page 2 is 400x200 pt (checks sizes survive edits)."""
    from reportlab.pdfgen import canvas
    p = tmp_path / "mixed.pdf"
    c = canvas.Canvas(str(p), pagesize=(200, 300))
    c.drawString(20, 250, "SMALLPAGE")
    c.showPage()
    c.setPageSize((400, 200))
    c.drawString(20, 150, "WIDEPAGE")
    c.showPage()
    c.save()
    return p


@pytest.fixture
def image_pdf(tmp_path) -> Path:
    """ReportLab: one page with a text line and two embedded PNGs (80x60 and 8x8 px)."""
    from PIL import Image
    from reportlab.pdfgen import canvas
    big, tiny = tmp_path / "big.png", tmp_path / "tiny.png"
    Image.new("RGB", (80, 60), (200, 30, 30)).save(big)
    Image.new("RGB", (8, 8), (30, 30, 200)).save(tiny)
    p = tmp_path / "images.pdf"
    c = canvas.Canvas(str(p))
    c.drawString(72, 780, "Page with pictures")
    c.drawImage(str(big), 72, 600, 160, 120)
    c.drawImage(str(tiny), 300, 600, 40, 40)
    c.showPage()
    c.save()
    return p


@pytest.fixture
def links_pdf(tmp_path) -> Path:
    """ReportLab: page 1 has an external link and an internal (go-to) link to page 2."""
    from reportlab.pdfgen import canvas
    p = tmp_path / "links.pdf"
    c = canvas.Canvas(str(p), pagesize=(300, 300))
    c.drawString(20, 250, "External link")
    c.linkURL("https://example.org/ext", (20, 245, 120, 262))
    c.drawString(20, 200, "Go to page two")
    c.bookmarkPage("p2")
    c.linkAbsolute("", "p2", (20, 195, 120, 212))
    c.showPage()
    c.bookmarkPage("p2")
    c.drawString(20, 250, "Second page")
    c.showPage()
    c.save()
    return p


@pytest.fixture
def blank_pdf(tmp_path) -> Path:
    """A one-page PDF with no text at all (no text layer, no images)."""
    doc = pymupdf.open()
    doc.new_page()
    p = tmp_path / "blank.pdf"
    doc.save(p)
    return p


@pytest.fixture
def no_metadata_pdf(tmp_path) -> Path:
    """A PDF whose title/author/subject are empty."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "no metadata here")
    doc.set_metadata({})
    p = tmp_path / "nometa.pdf"
    doc.save(p)
    return p


@pytest.fixture
def encrypted_pdf(tmp_path, text_pdf) -> Path:
    """AES-256 copy of ``text_pdf``: user password USER_PW, owner password OWNER_PW."""
    p = tmp_path / "encrypted.pdf"
    with pymupdf.open(text_pdf) as d:
        d.save(p, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=USER_PW, owner_pw=OWNER_PW)
    return p


@pytest.fixture
def corrupt_pdf(tmp_path) -> Path:
    """Starts like a PDF but is truncated garbage."""
    p = tmp_path / "corrupt.pdf"
    p.write_bytes(b"%PDF-1.7\n1 0 obj\n<< /Broken true\n")
    return p


@pytest.fixture
def not_a_pdf(tmp_path) -> Path:
    p = tmp_path / "notes.pdf"            # right extension, wrong content
    p.write_text("this is plain text, not a PDF\n")
    return p


@pytest.fixture
def empty_file(tmp_path) -> Path:
    p = tmp_path / "empty.pdf"
    p.write_bytes(b"")
    return p
