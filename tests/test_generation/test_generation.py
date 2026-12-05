from decimal import Decimal
import pytest
from pdf_toolkit.exceptions import PDFToolkitError
from pdf_toolkit.extraction import extract_text
from pdf_toolkit.generation import *
from PIL import Image


def test_report(tmp_path, table_pdf):
    img = tmp_path / "i.png"; Image.new("RGB", (60, 30), "red").save(img)
    out = generate_report(tmp_path / "r.pdf", "Quarterly <Report>", [
        {"heading": "Summary", "paragraphs": ["All good & stable."], "table": [["a", "b"], [1, 2]], "image": img}],
        author="Me")
    t = extract_text(out)
    assert "Quarterly <Report>" in t and "All good & stable." in t


def test_invoice_math(tmp_path):
    inv = Invoice("INV-7", "2024-03-01", "Acme", "Bob", [LineItem("Widget", 3, "9.99"), LineItem("Gadget", 1, "0.10")], tax_rate=10)
    assert inv.subtotal == Decimal("30.07") and inv.tax == Decimal("3.01") and inv.total == Decimal("33.08")
    t = extract_text(generate_invoice(tmp_path / "i.pdf", inv))
    assert "INV-7" in t and "33.08" in t
    with pytest.raises(PDFToolkitError):
        generate_invoice(tmp_path / "e.pdf", Invoice("1", "d", "s", "b"))


def test_watermarks(tmp_path, text_pdf):
    w = add_text_watermark(text_pdf, tmp_path / "w.pdf", "CONFIDENTIAL", pages="1-2")
    assert "CONFIDENTIAL" in extract_text(w, pages="1")
    assert "CONFIDENTIAL" not in extract_text(w, pages="3")
    assert "Page 1" in extract_text(w, pages="1")
    img = tmp_path / "logo.png"; Image.new("RGBA", (80, 40), (255, 0, 0, 128)).save(img)
    out = add_image_watermark(text_pdf, tmp_path / "wi.pdf", img, position="bottom-right")
    import pymupdf
    assert all(len(pymupdf.open(out)[i].get_images()) >= 1 for i in range(3))
