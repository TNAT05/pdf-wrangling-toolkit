import pytest
import pandas as pd
from pdf_toolkit.conversion import *
from pdf_toolkit.exceptions import UnsupportedFeatureError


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
