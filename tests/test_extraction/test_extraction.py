import pytest
from pdf_toolkit.exceptions import PageRangeError, PDFFileError
from pdf_toolkit.extraction import *


def test_text_per_page_and_whole(text_pdf):
    pp = extract_text_per_page(text_pdf)
    assert set(pp) == {1, 2, 3} and "Page 2" in pp[2]
    assert "Page 3" in extract_text(text_pdf, pages="3")
    assert list(extract_text_per_page(text_pdf, pages="2-")) == [2, 3]


def test_links_and_urls(text_pdf):
    assert any(l["uri"] == "https://example.org/docs" and l["page"] == 1 for l in extract_links(text_pdf))
    urls = extract_urls(text_pdf)
    assert "https://example.org/docs" in urls and "https://plain.example.com/x" in urls


def test_tables(table_pdf):
    (page, df), = extract_tables(table_pdf)
    assert page == 1 and list(df.columns) == ["Item", "Qty", "Price"] and df.iloc[1]["Item"] == "Pear"


def test_metadata_toc(text_pdf):
    md = extract_metadata(text_pdf)
    assert (md["title"], md["author"], md["subject"]) == ("Sample Title", "Ada", "Testing")
    assert [t["title"] for t in extract_toc(text_pdf)] == ["Intro", "Details", "End"]


def test_boxes_drawings_annotations(text_pdf):
    words = extract_word_boxes(text_pdf, pages=1)
    hello = next(w for w in words if w["text"] == "hello")
    assert hello["x1"] > hello["x0"] and hello["y1"] > hello["y0"]
    assert extract_text_blocks(text_pdf, pages=1)
    assert any(d["fill"] == (0.0, 0.0, 1.0) for d in extract_drawings(text_pdf, pages=2))
    a = extract_annotations(text_pdf)
    assert a[0]["type"] == "Highlight" and a[0]["content"] == "check this" and "hello world" in a[0]["highlighted_text"]


def test_images_extract(tmp_path, scanned_pdf):
    files = extract_images(scanned_pdf, tmp_path / "imgs")
    assert len(files) == 1 and files[0].stat().st_size > 0


def test_errors(tmp_path, text_pdf):
    with pytest.raises(PDFFileError):
        extract_text(tmp_path / "nope.pdf")
    with pytest.raises(PageRangeError):
        extract_text(text_pdf, pages="9")
    with pytest.raises(PageRangeError):
        extract_text(text_pdf, pages="3-1")
