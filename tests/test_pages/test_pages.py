import pytest
from pdf_toolkit.exceptions import OutputExistsError, PageRangeError
from pdf_toolkit.extraction import extract_text_per_page
from pdf_toolkit.pages import *
import pymupdf


def n_pages(p):
    return len(pymupdf.open(p))


def test_extract_remove_add(tmp_path, text_pdf):
    e = extract_pages(text_pdf, tmp_path / "e.pdf", "3,1")
    assert "Page 3" in extract_text_per_page(e)[1] and "Page 1" in extract_text_per_page(e)[2]
    r = remove_pages(text_pdf, tmp_path / "r.pdf", "2")
    assert n_pages(r) == 2
    assert n_pages(add_blank_page(text_pdf, tmp_path / "b.pdf", 1)) == 4
    assert n_pages(insert_pages(text_pdf, r, tmp_path / "i.pdf", 2)) == 5


def test_split_rotate(tmp_path, text_pdf):
    parts = split_pdf(text_pdf, tmp_path / "s", ranges=["1-2", "3"])
    assert [n_pages(p) for p in parts] == [2, 1]
    assert len(split_pdf(text_pdf, tmp_path / "s2")) == 3
    rot = rotate_pages(text_pdf, tmp_path / "rot.pdf", 90, pages="2")
    d = pymupdf.open(rot)
    assert [d[i].rotation for i in range(3)] == [0, 90, 0]


def test_merge_combine(tmp_path, text_pdf, table_pdf):
    m = merge_pdfs([text_pdf, table_pdf], tmp_path / "m.pdf")
    assert n_pages(m) == 4
    c = combine_pages([(text_pdf, "2-3"), (table_pdf, "1"), (text_pdf, "1")], tmp_path / "c.pdf")
    assert n_pages(c) == 4 and "Item" in extract_text_per_page(c)[3]


def test_crop(tmp_path, text_pdf):
    out = crop_pages(text_pdf, tmp_path / "c.pdf", margins=(50, 50, 50, 50))
    d = pymupdf.open(out)
    assert round(d[0].rect.width) == round(595 - 100) or d[0].rect.width < 595
    out2 = crop_pages(text_pdf, tmp_path / "c2.pdf", box=(0, 400, 300, 800), pages="1")
    assert pymupdf.open(out2)[0].rect.width == 300
    with pytest.raises(PageRangeError):
        crop_pages(text_pdf, tmp_path / "c3.pdf", margins=(400, 0, 400, 0))


def test_safety(tmp_path, text_pdf):
    with pytest.raises(OutputExistsError):
        extract_pages(text_pdf, text_pdf, "1", overwrite=True)  # never overwrites the source
    out = extract_pages(text_pdf, tmp_path / "o.pdf", "1")
    with pytest.raises(OutputExistsError):
        extract_pages(text_pdf, out, "1")
    extract_pages(text_pdf, out, "1", overwrite=True)
    with pytest.raises(PageRangeError):
        remove_pages(text_pdf, tmp_path / "x.pdf", "1-3")
    with pytest.raises(PageRangeError):
        rotate_pages(text_pdf, tmp_path / "y.pdf", 45)
