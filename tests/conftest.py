"""Shared fixtures: small PDFs generated on the fly (no binary samples committed)."""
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
