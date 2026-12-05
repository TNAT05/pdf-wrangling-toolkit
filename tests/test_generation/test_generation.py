"""Generation: reports, invoices (Decimal maths), text/image watermarks."""
from decimal import Decimal
import pymupdf
import pytest
from conftest import USER_PW
from pdf_toolkit.exceptions import OutputExistsError, PageRangeError, PDFEncryptedError, PDFFileError, PDFToolkitError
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


# ---------------------------------------------------------------- Stage 5 additions
def test_report_options_and_metadata(tmp_path):
    out = generate_report(tmp_path / "r.pdf", "My Title", [{"heading": "One", "paragraphs": ["p1", "p2"]}],
                          author="Grace", subtitle="Sub line", page_size="letter")
    with pymupdf.open(out) as d:
        assert d.metadata["title"] == "My Title" and d.metadata["author"] == "Grace"
        assert (round(d[0].rect.width), round(d[0].rect.height)) == (612, 792)       # US Letter
    t = extract_text(out)
    assert "Sub line" in t and "One" in t and "p1" in t and "p2" in t
    a4 = generate_report(tmp_path / "a4.pdf", "T", [])
    with pymupdf.open(a4) as d:
        assert round(d[0].rect.width) == 595                                         # default A4; empty sections ok


def test_report_flows_onto_extra_pages(tmp_path):
    out = generate_report(tmp_path / "long.pdf", "Long", [{"heading": "H", "paragraphs": [f"Paragraph number {i}" for i in range(120)]}])
    with pymupdf.open(out) as d:
        assert len(d) >= 2
    assert "Paragraph number 119" in extract_text(out)


def test_report_errors(tmp_path):
    with pytest.raises(PDFToolkitError, match="page_size"):
        generate_report(tmp_path / "x.pdf", "T", [], page_size="A0")
    with pytest.raises(PDFFileError, match="not found"):
        generate_report(tmp_path / "x.pdf", "T", [{"image": tmp_path / "missing.png"}])
    out = generate_report(tmp_path / "once.pdf", "T", [])
    with pytest.raises(OutputExistsError):
        generate_report(out, "T", [])
    assert generate_report(out, "T2", [], overwrite=True).exists()


def test_report_writes_into_new_subfolder(tmp_path):
    out = generate_report(tmp_path / "deep" / "er" / "r.pdf", "T", [])
    assert out.is_file()


def test_invoice_rounding_and_precision(tmp_path):
    inv = Invoice("R-1", "2024-01-01", "S", "B", [LineItem("a", "0.1", "0.1"), LineItem("b", 3, 0.1)], tax_rate="7.5")
    assert LineItem("a", "0.1", "0.1").total == Decimal("0.01")
    assert LineItem("c", 3, 0.1).total == Decimal("0.30")            # float 0.1 does not leak binary error
    assert LineItem("d", 1, "2.675").total == Decimal("2.68")        # half-up, not banker's rounding
    assert inv.subtotal == Decimal("0.31") and inv.tax == Decimal("0.02") and inv.total == Decimal("0.33")


def test_invoice_zero_tax_and_pdf_content(tmp_path):
    inv = Invoice("Z-9", "2024-02-02", "Seller & Co", "Buyer <X>", [LineItem("Thing", 2, "5")], currency="EUR", notes="Thanks!")
    assert inv.tax == Decimal("0.00") and inv.total == Decimal("10.00")
    t = extract_text(generate_invoice(tmp_path / "z.pdf", inv))
    for expect in ("Z-9", "Seller & Co", "Buyer <X>", "Thing", "10.00", "EUR", "Thanks!"):
        assert expect in t


def test_invoice_output_safety(tmp_path):
    inv = Invoice("1", "d", "s", "b", [LineItem("x", 1, 1)])
    out = generate_invoice(tmp_path / "i.pdf", inv)
    with pytest.raises(OutputExistsError):
        generate_invoice(out, inv)
    assert generate_invoice(out, inv, overwrite=True).exists()


def test_text_watermark_all_pages_and_source_unchanged(tmp_path, multipage_pdf):
    before = multipage_pdf.read_bytes()
    out = add_text_watermark(multipage_pdf, tmp_path / "w.pdf", "DRAFT", font_size=40, opacity=0.5, angle=0)
    with pymupdf.open(out) as d:
        assert len(d) == 5 and all("DRAFT" in pg.get_text() and f"MARKER{i + 1}" in pg.get_text() for i, pg in enumerate(d))
    assert multipage_pdf.read_bytes() == before


def test_text_watermark_respects_page_size(tmp_path, mixed_size_pdf):
    out = add_text_watermark(mixed_size_pdf, tmp_path / "w.pdf", "SAMPLE")
    with pymupdf.open(out) as d:
        assert (round(d[1].rect.width), round(d[1].rect.height)) == (400, 200)
        assert "SAMPLE" in d[0].get_text() and "SAMPLE" in d[1].get_text()


@pytest.mark.parametrize("position", ["center", "top-left", "top-right", "bottom-left", "bottom-right"])
def test_image_watermark_positions(tmp_path, multipage_pdf, position):
    from PIL import Image
    logo = tmp_path / "logo.png"
    Image.new("RGB", (40, 20), "blue").save(logo)
    out = add_image_watermark(multipage_pdf, tmp_path / "w.pdf", logo, pages="2", position=position)
    with pymupdf.open(out) as d:
        assert [len(pg.get_images()) for pg in d] == [0, 1, 0, 0, 0]


def test_watermark_errors(tmp_path, multipage_pdf, encrypted_pdf):
    from PIL import Image
    logo = tmp_path / "logo.png"
    Image.new("RGB", (4, 4), "red").save(logo)
    with pytest.raises(PDFToolkitError, match="position"):
        add_image_watermark(multipage_pdf, tmp_path / "x.pdf", logo, position="middle")
    with pytest.raises(PDFFileError):
        add_image_watermark(multipage_pdf, tmp_path / "x.pdf", tmp_path / "nologo.png")
    with pytest.raises(PageRangeError):
        add_text_watermark(multipage_pdf, tmp_path / "x.pdf", "X", pages="9")
    with pytest.raises(OutputExistsError):
        add_text_watermark(multipage_pdf, multipage_pdf, "X", overwrite=True)
    with pytest.raises(PDFEncryptedError):
        add_text_watermark(encrypted_pdf, tmp_path / "x.pdf", "X")
    out = add_text_watermark(encrypted_pdf, tmp_path / "ok.pdf", "WM", password=USER_PW)
    assert "WM" in extract_text(out)
