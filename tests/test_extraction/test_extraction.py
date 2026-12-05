"""Extraction: text, links/URLs, metadata, outline, tables, boxes, drawings, annotations, images."""
import pytest
from conftest import OWNER_PW, USER_PW
from pdf_toolkit.exceptions import PageRangeError, PDFEncryptedError, PDFFileError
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


# ---------------------------------------------------------------- Stage 5 additions
def test_text_page_selection_forms(multipage_pdf):
    assert list(extract_text_per_page(multipage_pdf, pages="all")) == [1, 2, 3, 4, 5]
    assert list(extract_text_per_page(multipage_pdf, pages=None)) == [1, 2, 3, 4, 5]
    assert list(extract_text_per_page(multipage_pdf, pages="1,3-4")) == [1, 3, 4]
    assert list(extract_text_per_page(multipage_pdf, pages=[5, 1])) == [5, 1]      # order is kept
    assert list(extract_text_per_page(multipage_pdf, pages=2)) == [2]
    text = extract_text(multipage_pdf, pages="2-3")
    assert "MARKER2" in text and "MARKER3" in text and "MARKER1" not in text


def test_text_boundary_pages(multipage_pdf):
    assert "MARKER1" in extract_text(multipage_pdf, pages="1")          # first page
    assert "MARKER5" in extract_text(multipage_pdf, pages="5")          # last page
    assert list(extract_text_per_page(multipage_pdf, pages="5-")) == [5]  # open-ended range
    for bad in ("0", "6", "1,6", "x", "1,,2", "2-1", ""):
        with pytest.raises(PageRangeError):
            extract_text(multipage_pdf, pages=bad)


def test_blank_page_has_no_text(blank_pdf):
    assert extract_text(blank_pdf).strip() == ""
    assert extract_links(blank_pdf) == [] and extract_annotations(blank_pdf) == []
    assert extract_images(blank_pdf, blank_pdf.parent / "none") == []


@pytest.mark.parametrize("fixture_name", ["corrupt_pdf", "not_a_pdf", "empty_file"])
def test_unreadable_inputs_give_pdffileerror(request, fixture_name):
    bad = request.getfixturevalue(fixture_name)
    for fn in (extract_text, extract_links, extract_metadata, extract_toc, extract_annotations,
               extract_word_boxes, extract_tables):
        with pytest.raises(PDFFileError):
            fn(bad)


def test_directory_is_not_a_pdf(tmp_path):
    with pytest.raises(PDFFileError, match="not found"):
        extract_text(tmp_path)


def test_encrypted_pdf_password_handling(encrypted_pdf):
    with pytest.raises(PDFEncryptedError, match="encrypted"):
        extract_text(encrypted_pdf)
    with pytest.raises(PDFEncryptedError, match="wrong"):
        extract_text(encrypted_pdf, password="nope")
    assert "Page 1" in extract_text(encrypted_pdf, password=USER_PW)
    assert "Page 1" in extract_text(encrypted_pdf, password=OWNER_PW)       # owner password also opens
    assert extract_metadata(encrypted_pdf, password=USER_PW)["is_encrypted"] is True
    assert extract_metadata(encrypted_pdf, password=USER_PW)["title"] == "Sample Title"
    with pytest.raises(PDFEncryptedError):
        extract_tables(encrypted_pdf)
    with pytest.raises(PDFEncryptedError):
        extract_tables(encrypted_pdf, password="nope")


def test_metadata_missing_values_are_none(no_metadata_pdf, text_pdf):
    md = extract_metadata(no_metadata_pdf)
    assert md["title"] is None and md["author"] is None and md["subject"] is None
    assert md["page_count"] == 1 and md["is_encrypted"] is False
    assert extract_metadata(text_pdf)["page_count"] == 3


def test_toc_empty_without_bookmarks(multipage_pdf):
    assert extract_toc(multipage_pdf) == []


def test_toc_levels_and_pages(text_pdf):
    toc = extract_toc(text_pdf)
    assert [(t["level"], t["page"]) for t in toc] == [(1, 1), (2, 2), (1, 3)]


def test_links_internal_and_external(links_pdf):
    links = extract_links(links_pdf)
    kinds = {l["kind"] for l in links}
    assert kinds == {"uri", "goto"}
    goto = next(l for l in links if l["kind"] == "goto")
    assert goto["page"] == 1 and goto["target_page"] == 2 and goto["uri"] is None
    assert extract_urls(links_pdf) == ["https://example.org/ext"]            # goto links are not URLs
    assert extract_links(links_pdf, pages="2") == []


def test_urls_are_unique_and_found_in_plain_text(tmp_path):
    import pymupdf
    d = pymupdf.open()
    pg = d.new_page()
    pg.insert_text((72, 100), "Docs: https://a.example/x, and again https://a.example/x.")
    pg.insert_text((72, 130), "Also see www.b.example/page for more")
    p = tmp_path / "urls.pdf"
    d.save(p)
    urls = extract_urls(p)
    assert urls.count("https://a.example/x") == 1          # trailing punctuation stripped, de-duplicated
    assert "www.b.example/page" in urls


def test_tables_none_found_and_header_options(blank_pdf, table_pdf):
    assert extract_tables(blank_pdf) == []
    (_, with_header), = extract_tables(table_pdf)
    (_, no_header), = extract_tables(table_pdf, header=False)
    assert list(with_header.columns) == ["Item", "Qty", "Price"] and len(with_header) == 2
    assert len(no_header) == 3 and no_header.iloc[0, 0] == "Item"
    assert extract_tables(table_pdf, pages="1")[0][0] == 1


def test_tables_page_out_of_range(table_pdf):
    with pytest.raises(PageRangeError):
        extract_tables(table_pdf, pages="2")


def test_tables_in_generated_report(tmp_path):
    from pdf_toolkit.generation import generate_report
    out = generate_report(tmp_path / "r.pdf", "T", [{"heading": "H", "table": [["a", "b"], [1, 2], [3, 4]]}])
    (page, df), = extract_tables(out)
    assert page == 1 and list(df.columns) == ["a", "b"] and df.values.tolist() == [["1", "2"], ["3", "4"]]


def test_word_boxes_inside_page(text_pdf):
    import pymupdf
    with pymupdf.open(text_pdf) as d:
        w, h = d[0].rect.width, d[0].rect.height
    words = extract_word_boxes(text_pdf, pages=1)
    assert words and all(0 <= b["x0"] < b["x1"] <= w and 0 <= b["y0"] < b["y1"] <= h for b in words)
    assert {b["page"] for b in extract_word_boxes(text_pdf)} == {1, 2, 3}


def test_drawings_none_on_text_only_page(text_pdf):
    assert extract_drawings(text_pdf, pages=3) == []
    (d,) = extract_drawings(text_pdf, pages=2)
    assert d["page"] == 2 and d["fill"] == (0.0, 0.0, 1.0) and d["stroke"] == (1.0, 0.0, 0.0)


def test_annotations_filtering_and_empty(text_pdf, multipage_pdf):
    assert extract_annotations(multipage_pdf) == []
    assert extract_annotations(text_pdf, pages="2-3") == []
    (a,) = extract_annotations(text_pdf, pages="1")
    assert a["page"] == 1 and a["author"] == "Reviewer"


def test_images_min_size_and_no_overwrite(tmp_path, image_pdf):
    out = tmp_path / "imgs"
    all_files = extract_images(image_pdf, out)
    assert len(all_files) == 2 and all(f.stat().st_size > 0 for f in all_files)
    again = extract_images(image_pdf, out)                 # second run must not overwrite
    assert len(again) == 2 and not set(again) & set(all_files)
    big_only = extract_images(image_pdf, tmp_path / "big", min_size=50)
    assert len(big_only) == 1
    from PIL import Image
    with Image.open(big_only[0]) as im:
        assert im.size == (80, 60)


def test_images_page_selection_error(tmp_path, image_pdf):
    with pytest.raises(PageRangeError):
        extract_images(image_pdf, tmp_path / "x", pages="2")


def test_borderless_table_needs_text_strategy(tmp_path):
    """Documented partial support: ruled tables work by default, borderless ones only with the text strategy."""
    from reportlab.platypus import SimpleDocTemplate, Table
    p = tmp_path / "borderless.pdf"
    SimpleDocTemplate(str(p)).build([Table([["Item", "Qty"], ["Apple", "3"], ["Pear", "5"]], colWidths=[150, 80])])
    assert extract_tables(p) == []
    found = extract_tables(p, table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"})
    assert found and "Apple" in found[0][1].astype(str).to_string()      # content check only; layout guess may vary
