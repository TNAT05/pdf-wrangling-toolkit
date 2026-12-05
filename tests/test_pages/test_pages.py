"""Page editing: extract/remove/insert/blank/split/rotate/merge/combine/crop. Checks counts AND content."""
import pytest
from conftest import OWNER_PW, USER_PW
from pdf_toolkit.exceptions import (OutputExistsError, PageRangeError, PDFEncryptedError,
                                    PDFFileError)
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


# ---------------------------------------------------------------- Stage 5 additions
def markers(path) -> list[str]:
    """Return the MARKERn word of each page, in order (uses fixtures from multipage_pdf)."""
    import re
    return [re.search(r"MARKER\d", t).group(0) if re.search(r"MARKER\d", t) else ""
            for t in extract_text_per_page(path).values()]


def test_extract_pages_content_and_order(tmp_path, multipage_pdf):
    out = extract_pages(multipage_pdf, tmp_path / "e.pdf", "5,2-3")
    assert markers(out) == ["MARKER5", "MARKER2", "MARKER3"]
    assert markers(extract_pages(multipage_pdf, tmp_path / "e2.pdf", "4-")) == ["MARKER4", "MARKER5"]
    assert markers(extract_pages(multipage_pdf, tmp_path / "e3.pdf", [1, 1])) == ["MARKER1", "MARKER1"]
    assert markers(multipage_pdf) == [f"MARKER{i}" for i in range(1, 6)]      # source untouched


@pytest.mark.parametrize("spec", ["0", "6", "1,9", "x", "3-1", "", "1,,2"])
def test_extract_pages_invalid_ranges_write_nothing(tmp_path, multipage_pdf, spec):
    out = tmp_path / "bad.pdf"
    with pytest.raises(PageRangeError):
        extract_pages(multipage_pdf, out, spec)
    assert not out.exists()


def test_remove_pages_content(tmp_path, multipage_pdf):
    assert markers(remove_pages(multipage_pdf, tmp_path / "a.pdf", "1")) == [f"MARKER{i}" for i in (2, 3, 4, 5)]
    assert markers(remove_pages(multipage_pdf, tmp_path / "b.pdf", "5")) == [f"MARKER{i}" for i in (1, 2, 3, 4)]
    assert markers(remove_pages(multipage_pdf, tmp_path / "c.pdf", "2,4")) == ["MARKER1", "MARKER3", "MARKER5"]
    assert markers(remove_pages(multipage_pdf, tmp_path / "d.pdf", "1-4")) == ["MARKER5"]   # leave exactly one
    with pytest.raises(PageRangeError, match="every page"):
        remove_pages(multipage_pdf, tmp_path / "e.pdf", "1-5")
    assert not (tmp_path / "e.pdf").exists()


def test_add_blank_page_positions(tmp_path, multipage_pdf):
    for pos, expected_blank_index in ((1, 0), (3, 2), (6, 5), (None, 5)):
        out = add_blank_page(multipage_pdf, tmp_path / f"b{pos}.pdf", pos)
        texts = list(extract_text_per_page(out).values())
        assert len(texts) == 6 and texts[expected_blank_index].strip() == ""
        assert sum("MARKER" in t for t in texts) == 5
    # a blank page copies the size of its neighbour
    assert pymupdf.open(add_blank_page(multipage_pdf, tmp_path / "sz.pdf", 1))[0].rect.width == 300
    for bad in (0, 7, -1):
        with pytest.raises(PageRangeError, match="position"):
            add_blank_page(multipage_pdf, tmp_path / "x.pdf", bad)


def test_insert_pages_positions_and_selection(tmp_path, multipage_pdf, text_pdf):
    front = insert_pages(multipage_pdf, text_pdf, tmp_path / "f.pdf", position=1, other_pages="2")
    assert len(pymupdf.open(front)) == 6 and "Page 2" in extract_text_per_page(front)[1]
    end = insert_pages(multipage_pdf, text_pdf, tmp_path / "e.pdf")          # default: append, all pages
    assert len(pymupdf.open(end)) == 8 and "Page 3" in extract_text_per_page(end)[8]
    mid = insert_pages(multipage_pdf, text_pdf, tmp_path / "m.pdf", position=3, other_pages="1")
    texts = list(extract_text_per_page(mid).values())
    assert "MARKER2" in texts[1] and "Page 1" in texts[2] and "MARKER3" in texts[3]
    with pytest.raises(PageRangeError, match="position"):
        insert_pages(multipage_pdf, text_pdf, tmp_path / "x.pdf", position=7)
    with pytest.raises(PageRangeError):
        insert_pages(multipage_pdf, text_pdf, tmp_path / "x.pdf", other_pages="9")


def test_split_pdf_variants(tmp_path, multipage_pdf):
    by2 = split_pdf(multipage_pdf, tmp_path / "s2", every=2)
    assert [len(pymupdf.open(p)) for p in by2] == [2, 2, 1]
    assert markers(by2[2]) == ["MARKER5"]
    assert [p.name for p in by2] == ["multi_part01.pdf", "multi_part02.pdf", "multi_part03.pdf"]
    assert len(split_pdf(multipage_pdf, tmp_path / "s9", every=99)) == 1       # larger than the document
    with pytest.raises(PageRangeError, match="every"):
        split_pdf(multipage_pdf, tmp_path / "s0", every=-1)


def test_split_invalid_range_writes_no_files(tmp_path, multipage_pdf):
    out = tmp_path / "sbad"
    with pytest.raises(PageRangeError):
        split_pdf(multipage_pdf, out, ranges=["1-2", "9"])
    assert not out.exists() or list(out.iterdir()) == []


def test_split_refuses_existing_output(tmp_path, multipage_pdf):
    out = tmp_path / "again"
    split_pdf(multipage_pdf, out, every=5)
    with pytest.raises(OutputExistsError):
        split_pdf(multipage_pdf, out, every=5)
    assert len(split_pdf(multipage_pdf, out, every=5, overwrite=True)) == 1


def test_rotate_variants(tmp_path, multipage_pdf):
    def rots(p):
        with pymupdf.open(p) as d:
            return [pg.rotation for pg in d]
    assert rots(rotate_pages(multipage_pdf, tmp_path / "all.pdf", 90)) == [90] * 5
    assert rots(rotate_pages(multipage_pdf, tmp_path / "ccw.pdf", -90, pages="1")) == [270, 0, 0, 0, 0]
    assert rots(rotate_pages(multipage_pdf, tmp_path / "full.pdf", 360)) == [0] * 5
    assert rots(rotate_pages(multipage_pdf, tmp_path / "zero.pdf", 0)) == [0] * 5
    once = rotate_pages(multipage_pdf, tmp_path / "once.pdf", 90, pages="2")
    twice = rotate_pages(once, tmp_path / "twice.pdf", 180, pages="2")
    assert rots(twice) == [0, 270, 0, 0, 0]                                   # rotations accumulate
    assert markers(twice) == [f"MARKER{i}" for i in range(1, 6)]               # text survives rotation
    for bad in (45, 100, 1):
        with pytest.raises(PageRangeError, match="multiple of 90"):
            rotate_pages(multipage_pdf, tmp_path / "bad.pdf", bad)


def test_merge_pdfs_content_and_errors(tmp_path, multipage_pdf, mixed_size_pdf, text_pdf):
    out = merge_pdfs([multipage_pdf, mixed_size_pdf, text_pdf], tmp_path / "m.pdf")
    texts = list(extract_text_per_page(out).values())
    assert len(texts) == 5 + 2 + 3 and "SMALLPAGE" in texts[5] and "WIDEPAGE" in texts[6]
    with pymupdf.open(out) as d:                       # per-page sizes preserved
        assert (round(d[5].rect.width), round(d[5].rect.height)) == (200, 300)
        assert (round(d[6].rect.width), round(d[6].rect.height)) == (400, 200)
    with pytest.raises(PageRangeError, match="No input"):
        merge_pdfs([], tmp_path / "none.pdf")
    with pytest.raises(PDFFileError, match="not found"):
        merge_pdfs([text_pdf, tmp_path / "ghost.pdf"], tmp_path / "g.pdf")
    assert not (tmp_path / "g.pdf").exists()
    with pytest.raises(OutputExistsError):
        merge_pdfs([text_pdf, multipage_pdf], text_pdf, overwrite=True)        # output may not be an input


def test_merge_single_file_is_a_copy(tmp_path, multipage_pdf):
    out = merge_pdfs([multipage_pdf], tmp_path / "one.pdf")
    assert markers(out) == markers(multipage_pdf)


def test_combine_pages_order_and_repeats(tmp_path, multipage_pdf, mixed_size_pdf):
    out = combine_pages([(multipage_pdf, "5"), (mixed_size_pdf, "2"), (multipage_pdf, "1,1")], tmp_path / "c.pdf")
    texts = list(extract_text_per_page(out).values())
    assert [("MARKER5" in texts[0]), ("WIDEPAGE" in texts[1]), ("MARKER1" in texts[2]), ("MARKER1" in texts[3])] == [True] * 4
    with pytest.raises(PageRangeError):
        combine_pages([(multipage_pdf, "6")], tmp_path / "x.pdf")
    with pytest.raises(PageRangeError, match="No input"):
        combine_pages([], tmp_path / "x.pdf")


def test_encrypted_inputs_need_password(tmp_path, encrypted_pdf, text_pdf):
    with pytest.raises(PDFEncryptedError):
        extract_pages(encrypted_pdf, tmp_path / "a.pdf", "1")
    with pytest.raises(PDFEncryptedError, match="wrong"):
        remove_pages(encrypted_pdf, tmp_path / "b.pdf", "1", password="nope")
    out = extract_pages(encrypted_pdf, tmp_path / "c.pdf", "2", password=USER_PW)
    assert "Page 2" in extract_text_per_page(out)[1]
    assert not pymupdf.open(out).needs_pass                       # output is not re-encrypted
    merged = merge_pdfs([text_pdf, encrypted_pdf], tmp_path / "m.pdf", passwords={str(encrypted_pdf): USER_PW})
    assert len(pymupdf.open(merged)) == 6
    with pytest.raises(PDFEncryptedError):
        merge_pdfs([text_pdf, encrypted_pdf], tmp_path / "m2.pdf")
    assert not (tmp_path / "m2.pdf").exists()


def test_crop_boundaries_and_content(tmp_path, mixed_size_pdf, multipage_pdf):
    out = crop_pages(mixed_size_pdf, tmp_path / "c.pdf", margins=(10, 20, 30, 40), pages="1")
    with pymupdf.open(out) as d:
        assert (round(d[0].rect.width), round(d[0].rect.height)) == (160, 240)   # 200-10-30, 300-20-40
        assert (round(d[1].rect.width), round(d[1].rect.height)) == (400, 200)   # page 2 untouched
    # cropping hides content rather than deleting it (documented): the text is still in the file
    hidden = crop_pages(mixed_size_pdf, tmp_path / "hidden.pdf", box=(150, 0, 200, 50), pages="1")
    from pypdf import PdfReader
    assert "SMALLPAGE" in PdfReader(str(hidden)).pages[0].extract_text()
    for kwargs in ({}, {"margins": (1, 1, 1, 1), "box": (0, 0, 10, 10)}):
        with pytest.raises(PageRangeError, match="exactly one"):
            crop_pages(multipage_pdf, tmp_path / "x.pdf", **kwargs)
    with pytest.raises(PageRangeError, match="no visible area"):
        crop_pages(multipage_pdf, tmp_path / "x.pdf", box=(100, 100, 100, 200))
    assert not (tmp_path / "x.pdf").exists()
