"""Conversion: txt, html, images, docx, xlsx, csv. Checks files exist and carry expected content/structure,
never pixel-perfect layout."""
import pytest
import pandas as pd
import pymupdf
from conftest import USER_PW
from pdf_toolkit.conversion import *
from pdf_toolkit.exceptions import (OutputExistsError, PageRangeError, PDFEncryptedError, PDFFileError,
                                    UnsupportedFeatureError)


def test_txt_html_images(tmp_path, text_pdf):
    t = pdf_to_txt(text_pdf, tmp_path / "a.txt")
    assert "Page 2 hello world" in t.read_text(encoding="utf-8")
    h = pdf_to_html(text_pdf, tmp_path / "a.html").read_text(encoding="utf-8")
    assert "Page 1" in h and h.startswith("<!DOCTYPE html>")
    assert "Page 1" in pdf_to_html(text_pdf, tmp_path / "b.html", layout="absolute", pages=1).read_text()
    imgs = pdf_to_images(text_pdf, tmp_path / "img", pages="1-2", dpi=72, fmt="jpg")
    assert [p.suffix for p in imgs] == [".jpg", ".jpg"] and all(p.stat().st_size > 0 for p in imgs)


def test_docx(tmp_path, text_pdf):
    from docx import Document  # installed with pdf2docx (python-docx)
    out = pdf_to_docx(text_pdf, tmp_path / "a.docx", pages="1")
    assert "Page 1" in "\n".join(p.text for p in Document(out).paragraphs)


def test_tables_excel_csv(tmp_path, table_pdf, text_pdf):
    x = pdf_tables_to_excel(table_pdf, tmp_path / "t.xlsx")
    df = pd.read_excel(x, sheet_name="p1_t1")
    assert list(df["Item"]) == ["Apple", "Pear"]
    csvs = pdf_tables_to_csv(table_pdf, tmp_path / "csv")
    assert pd.read_csv(csvs[0]).shape == (2, 3)
    with pytest.raises(UnsupportedFeatureError):
        pdf_tables_to_excel(text_pdf, tmp_path / "none.xlsx")


# ---------------------------------------------------------------- Stage 5 additions
def test_txt_pages_and_form_feed_separators(tmp_path, multipage_pdf):
    full = pdf_to_txt(multipage_pdf, tmp_path / "all.txt").read_text(encoding="utf-8")
    assert all(f"MARKER{i}" in full for i in range(1, 6)) and full.count("\f") == 4
    part = pdf_to_txt(multipage_pdf, tmp_path / "part.txt", pages="2-3").read_text(encoding="utf-8")
    assert "MARKER2" in part and "MARKER3" in part and "MARKER1" not in part and part.count("\f") == 1


def test_txt_of_blank_pdf_is_empty_file(tmp_path, blank_pdf):
    out = pdf_to_txt(blank_pdf, tmp_path / "e.txt")
    assert out.exists() and out.read_text(encoding="utf-8").strip() == ""


def test_txt_unicode_roundtrip_is_utf8(tmp_path):
    d = pymupdf.open()
    d.new_page().insert_text((72, 100), "Caf\u00e9 na\u00efve")
    src = tmp_path / "u.pdf"
    d.save(src)
    assert "Caf\u00e9" in pdf_to_txt(src, tmp_path / "u.txt").read_text(encoding="utf-8")


def test_html_structure_and_layouts(tmp_path, multipage_pdf):
    flow = pdf_to_html(multipage_pdf, tmp_path / "f.html").read_text(encoding="utf-8")
    assert flow.count("<section data-page=") == 5 and flow.rstrip().endswith("</html>")
    assert "MARKER4" in flow and "<title>multi</title>" in flow
    sel = pdf_to_html(multipage_pdf, tmp_path / "s.html", pages="2", layout="absolute").read_text(encoding="utf-8")
    assert sel.count("<section data-page=") == 1 and 'data-page="2"' in sel     # data-page keeps the original number
    with pytest.raises(ValueError, match="layout"):
        pdf_to_html(multipage_pdf, tmp_path / "x.html", layout="fancy")


def test_images_png_names_dpi_and_validity(tmp_path, multipage_pdf):
    from PIL import Image
    low = pdf_to_images(multipage_pdf, tmp_path / "lo", pages="1", dpi=72)
    high = pdf_to_images(multipage_pdf, tmp_path / "hi", pages="1", dpi=144)
    assert [p.name for p in low] == ["multi_page1.png"]
    with Image.open(low[0]) as a, Image.open(high[0]) as b:
        assert a.format == "PNG" and (a.width, a.height) == (300, 400) and b.width == 2 * a.width
    every = pdf_to_images(multipage_pdf, tmp_path / "all", dpi=40, fmt=".PNG")  # case/dot tolerant
    assert [p.name for p in every] == [f"multi_page{i}.png" for i in range(1, 6)]


@pytest.mark.parametrize("kwargs", [{"fmt": "gif"}, {"dpi": 5}, {"dpi": 5000}])
def test_images_invalid_options(tmp_path, multipage_pdf, kwargs):
    with pytest.raises(ValueError):
        pdf_to_images(multipage_pdf, tmp_path / "x", **kwargs)
    assert not (tmp_path / "x").exists()


def test_images_page_error_and_overwrite(tmp_path, multipage_pdf):
    with pytest.raises(PageRangeError):
        pdf_to_images(multipage_pdf, tmp_path / "i", pages="7")
    pdf_to_images(multipage_pdf, tmp_path / "i", pages="1", dpi=40)
    with pytest.raises(OutputExistsError):
        pdf_to_images(multipage_pdf, tmp_path / "i", pages="1", dpi=40)
    assert pdf_to_images(multipage_pdf, tmp_path / "i", pages="1", dpi=40, overwrite=True)


def test_conversion_safety_checks(tmp_path, text_pdf, encrypted_pdf, corrupt_pdf):
    out = pdf_to_txt(text_pdf, tmp_path / "o.txt")
    with pytest.raises(OutputExistsError):
        pdf_to_txt(text_pdf, out)
    with pytest.raises(OutputExistsError):
        pdf_to_txt(text_pdf, text_pdf, overwrite=True)                       # never clobber the source PDF
    with pytest.raises(PDFEncryptedError):
        pdf_to_txt(encrypted_pdf, tmp_path / "e.txt")
    assert not (tmp_path / "e.txt").exists() or (tmp_path / "e.txt").read_text() == ""
    assert "Page 1" in pdf_to_txt(encrypted_pdf, tmp_path / "e2.txt", password=USER_PW).read_text(encoding="utf-8")
    for fn, name in ((pdf_to_txt, "c.txt"), (pdf_to_html, "c.html"), (pdf_to_docx, "c.docx")):
        with pytest.raises(PDFFileError):
            fn(corrupt_pdf, tmp_path / name)
    with pytest.raises(PDFFileError, match="not found"):
        pdf_to_html(tmp_path / "nope.pdf", tmp_path / "n.html")


def test_docx_structure_and_errors(tmp_path, multipage_pdf, encrypted_pdf):
    from docx import Document
    import zipfile
    out = pdf_to_docx(multipage_pdf, tmp_path / "m.docx", pages="2-3")
    assert zipfile.is_zipfile(out)                                             # valid .docx container
    text = "\n".join(p.text for p in Document(out).paragraphs)
    assert "MARKER2" in text and "MARKER3" in text and "MARKER1" not in text
    with pytest.raises(PageRangeError):
        pdf_to_docx(multipage_pdf, tmp_path / "x.docx", pages="9")
    with pytest.raises(PDFEncryptedError):
        pdf_to_docx(encrypted_pdf, tmp_path / "x.docx")
    with pytest.raises(UnsupportedFeatureError, match="Decrypt"):
        pdf_to_docx(encrypted_pdf, tmp_path / "x.docx", password=USER_PW)      # documented limitation


def test_excel_and_csv_content_and_structure(tmp_path):
    from pdf_toolkit.generation import generate_report
    src = generate_report(tmp_path / "two.pdf", "T", [
        {"heading": "A", "table": [["k", "v"], ["x", "1"], ["y", "2"]]},
        {"heading": "B", "table": [["name", "n"], ["z", "9"]]}])
    xlsx = pdf_tables_to_excel(src, tmp_path / "t.xlsx")
    sheets = pd.read_excel(xlsx, sheet_name=None, dtype=str)
    assert set(sheets) == {"p1_t1", "p1_t2"}
    assert sheets["p1_t1"].values.tolist() == [["x", "1"], ["y", "2"]] and list(sheets["p1_t2"].columns) == ["name", "n"]
    csvs = pdf_tables_to_csv(src, tmp_path / "csv")
    assert [c.name for c in csvs] == ["two_p1_t1.csv", "two_p1_t2.csv"]
    assert pd.read_csv(csvs[1], dtype=str).values.tolist() == [["z", "9"]]
    noheader = pdf_tables_to_csv(src, tmp_path / "csv2", header=False)
    rows = pd.read_csv(noheader[0], header=None, dtype=str).values.tolist()
    assert ["k", "v"] in rows and ["x", "1"] in rows            # header row kept as data (file also has a 0,1 header line)


def test_table_conversion_errors(tmp_path, table_pdf, blank_pdf):
    with pytest.raises(UnsupportedFeatureError, match="No tables"):
        pdf_tables_to_csv(blank_pdf, tmp_path / "c")
    assert not (tmp_path / "none.xlsx").exists()
    with pytest.raises(UnsupportedFeatureError):
        pdf_tables_to_excel(blank_pdf, tmp_path / "none.xlsx")
    assert not (tmp_path / "none.xlsx").exists()                                # no empty workbook left behind
    x = pdf_tables_to_excel(table_pdf, tmp_path / "t.xlsx")
    with pytest.raises(OutputExistsError):
        pdf_tables_to_excel(table_pdf, x)
    with pytest.raises(PageRangeError):
        pdf_tables_to_excel(table_pdf, tmp_path / "y.xlsx", pages="3")
