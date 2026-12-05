"""OCR (printed text only; handwriting is NOT supported).

Unit tests below run without Tesseract (they fake the engine or test OpenCV preprocessing).
Integration tests are marked ``needs_tesseract`` and are SKIPPED when the Tesseract executable or the
English language data is missing. To run them: install Tesseract (see docs/environment-setup.md,
e.g. ``sudo apt install tesseract-ocr`` or ``brew install tesseract``) and re-run ``python -m pytest -rs``.
"""
import io
import shutil

import pymupdf
import pytest
import numpy as np
from PIL import Image
from conftest import USER_PW
from pdf_toolkit.exceptions import OCRUnavailableError, PageRangeError, PDFEncryptedError, PDFFileError
from pdf_toolkit.extraction import extract_text
from pdf_toolkit.ocr import *
from pdf_toolkit.ocr.preprocessing import estimate_skew_angle, pil_to_bgr, to_gray

def _tesseract_ready() -> bool:
    try:
        check_tesseract("eng")
        return True
    except OCRUnavailableError:
        return False


needs_tesseract = pytest.mark.skipif(
    not _tesseract_ready(), reason="Tesseract executable and/or 'eng' language data not installed")


def test_preprocess_binarizes_and_deskews(scanned_pdf):
    import pymupdf, io
    pix = pymupdf.open(scanned_pdf)[0].get_pixmap(dpi=150)
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    before = abs(estimate_skew_angle(to_gray(pil_to_bgr(img))))
    out = preprocess_for_ocr(img)
    arr = np.array(out)
    assert arr.ndim == 2 and set(np.unique(arr)) <= {0, 255}
    assert abs(estimate_skew_angle(arr)) < before


def test_missing_tesseract(monkeypatch, scanned_pdf):
    import pytesseract
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "definitely-not-installed")
    with pytest.raises(OCRUnavailableError, match="Install Tesseract"):
        ocr_pdf(scanned_pdf)


@needs_tesseract
def test_ocr_text_and_searchable_pdf(tmp_path, scanned_pdf):
    assert extract_text(scanned_pdf).strip() == ""          # no text layer
    text = ocr_pdf(scanned_pdf)[1]
    assert "123.45" in text and "quick brown fox" in text.lower()
    out = ocr_to_searchable_pdf(scanned_pdf, tmp_path / "s.pdf")
    assert "123.45" in extract_text(out)
    with pytest.raises(OCRUnavailableError):
        ocr_pdf(scanned_pdf, lang="zzz")


# ---------------------------------------------------------------- Stage 5 additions
# ---- preprocessing (OpenCV only; no Tesseract needed)
def _text_image(angle=0.0, size=(900, 300)):
    from PIL import ImageDraw
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    for row in range(5):
        d.rectangle([40, 40 + row * 45, size[0] - 40, 60 + row * 45], fill="black")   # synthetic "text lines"
    return img.rotate(angle, expand=False, fillcolor="white") if angle else img


@pytest.mark.parametrize("method", ["otsu", "adaptive"])
def test_binarize_methods_return_black_and_white(method):
    gray = np.array(_text_image().convert("L"))
    out = binarize(gray, method)
    assert out.shape == gray.shape and set(np.unique(out)) <= {0, 255} and (out == 0).any()


def test_binarize_rejects_unknown_method():
    with pytest.raises(ValueError, match="otsu"):
        binarize(np.zeros((10, 10), dtype=np.uint8), "magic")


def test_deskew_reduces_angle_and_respects_max_angle():
    skewed = np.array(_text_image(angle=5).convert("L"))
    fixed = deskew(skewed)
    assert abs(estimate_skew_angle(fixed)) < abs(estimate_skew_angle(skewed))
    too_much = np.array(_text_image(angle=30).convert("L"))
    assert deskew(too_much, max_angle=15) is too_much          # beyond max_angle: left unchanged
    straight = np.array(_text_image().convert("L"))
    assert deskew(straight) is straight                         # already straight: unchanged


def test_skew_of_blank_image_is_zero():
    assert estimate_skew_angle(np.full((200, 200), 255, dtype=np.uint8)) == 0.0


def test_preprocess_options_and_upscaling():
    img = _text_image()
    gray_only = preprocess_for_ocr(img, threshold=None, denoise=False, straighten=False, min_height=600)
    assert gray_only.height == 600 and gray_only.mode == "L"
    arr = np.array(gray_only)
    assert len(np.unique(arr)) >= 2                              # still grayscale, not forced binary
    bw = np.array(preprocess_for_ocr(img, threshold="adaptive", min_height=300))
    assert set(np.unique(bw)) <= {0, 255}
    assert preprocess_for_ocr(img.convert("L"), min_height=300).size[1] == 300    # grayscale input accepted


# ---- OCR functions with a fake engine (no Tesseract needed)
@pytest.fixture
def fake_engine(monkeypatch):
    """Pretend Tesseract is installed and return canned text; records the calls."""
    import pytesseract
    import pdf_toolkit.ocr.recognize as rec
    calls = {"image_to_string": [], "to_pdf": []}
    monkeypatch.setattr(rec, "check_tesseract", lambda lang="eng": "fake-5.0")

    def fake_string(img, lang="eng", config=""):
        calls["image_to_string"].append({"lang": lang, "config": config, "size": img.size})
        return f"  text of call {len(calls['image_to_string'])}  \n"

    def fake_pdf(img, lang="eng", extension="pdf"):
        calls["to_pdf"].append(lang)
        d = pymupdf.open()
        d.new_page().insert_text((72, 100), "invisible layer text")
        return d.tobytes()

    monkeypatch.setattr(pytesseract, "image_to_string", fake_string)
    monkeypatch.setattr(pytesseract, "image_to_pdf_or_hocr", fake_pdf)
    return calls


def test_ocr_pdf_page_mapping_and_options(fake_engine, multipage_pdf):
    res = ocr_pdf(multipage_pdf, pages="2,4", dpi=72, preprocess=False, psm=6, lang="eng")
    assert res == {2: "text of call 1", 4: "text of call 2"}                   # whitespace stripped
    assert [c["config"] for c in fake_engine["image_to_string"]] == ["--psm 6"] * 2
    assert fake_engine["image_to_string"][0]["size"] == (300, 400)           # rendered at 72 dpi, no upscaling


def test_ocr_pdf_runs_preprocessing_by_default(fake_engine, multipage_pdf):
    ocr_pdf(multipage_pdf, pages="1", dpi=72)
    assert fake_engine["image_to_string"][0]["size"][1] >= 1500              # upscaled by the pipeline


def test_ocr_pdf_input_errors(fake_engine, multipage_pdf, encrypted_pdf, corrupt_pdf, tmp_path):
    with pytest.raises(PageRangeError):
        ocr_pdf(multipage_pdf, pages="9")
    with pytest.raises(PDFFileError):
        ocr_pdf(corrupt_pdf)
    with pytest.raises(PDFFileError, match="not found"):
        ocr_pdf(tmp_path / "ghost.pdf")
    with pytest.raises(PDFEncryptedError):
        ocr_pdf(encrypted_pdf)
    assert 1 in ocr_pdf(encrypted_pdf, pages="1", password=USER_PW, preprocess=False, dpi=50)


def test_searchable_pdf_with_fake_engine(fake_engine, multipage_pdf, tmp_path):
    out = ocr_to_searchable_pdf(multipage_pdf, tmp_path / "s.pdf", pages="1-3", dpi=50, preprocess=False)
    assert len(pymupdf.open(out)) == 3 and extract_text(out).count("invisible layer text") == 3
    with pytest.raises(Exception) as exc:
        ocr_to_searchable_pdf(multipage_pdf, out, pages="1")                  # exists, no overwrite
    assert "already exists" in str(exc.value)
    with pytest.raises(Exception) as exc:
        ocr_to_searchable_pdf(multipage_pdf, multipage_pdf, overwrite=True)   # never the source
    assert "same file" in str(exc.value)
    with pytest.raises(PageRangeError):
        ocr_to_searchable_pdf(multipage_pdf, tmp_path / "t.pdf", pages="0")
    assert not (tmp_path / "t.pdf").exists()


# ---- availability checks (no Tesseract needed)
def test_check_tesseract_reports_missing_executable(monkeypatch):
    import pytesseract
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "no-such-tesseract-binary")
    with pytest.raises(OCRUnavailableError) as exc:
        check_tesseract()
    msg = str(exc.value)
    assert "not found" in msg and "apt install tesseract-ocr" in msg and "brew install tesseract" in msg


def test_check_tesseract_reports_missing_language(monkeypatch):
    import pytesseract
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", shutil.which("python3") or "python3")  # any real file
    monkeypatch.setattr(pytesseract, "get_tesseract_version", lambda: "5.0")
    monkeypatch.setattr(pytesseract, "get_languages", lambda config="": ["eng", "osd"])
    assert check_tesseract("eng") == "5.0"
    with pytest.raises(OCRUnavailableError, match="deu"):
        check_tesseract("eng+deu")


def test_check_tesseract_wraps_engine_crash(monkeypatch):
    import pytesseract
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", shutil.which("python3") or "python3")

    def crash():
        raise RuntimeError("segfault")

    monkeypatch.setattr(pytesseract, "get_tesseract_version", crash)
    with pytest.raises(OCRUnavailableError, match="could not be run"):
        check_tesseract()


def test_ocr_functions_fail_fast_without_tesseract(monkeypatch, scanned_pdf, tmp_path):
    import pytesseract
    monkeypatch.setattr(pytesseract.pytesseract, "tesseract_cmd", "no-such-tesseract-binary")
    with pytest.raises(OCRUnavailableError):
        ocr_to_searchable_pdf(scanned_pdf, tmp_path / "s.pdf")
    assert not (tmp_path / "s.pdf").exists()


def test_handwriting_is_documented_as_unsupported():
    import pdf_toolkit.ocr.recognize as rec
    doc = rec.__doc__.lower()
    assert "handwriting" in doc and "not supported" in doc
    assert not [n for n in dir(rec) if "handwrit" in n.lower()]             # no pretend handwriting API


# ---- integration (real Tesseract; skipped when unavailable)
@needs_tesseract
def test_check_tesseract_real_returns_version():
    assert check_tesseract("eng")[0].isdigit()


@needs_tesseract
def test_ocr_multi_page_selection_real(scanned_pdf, tmp_path):
    two = pymupdf.open()
    two.insert_pdf(pymupdf.open(scanned_pdf))
    two.insert_pdf(pymupdf.open(scanned_pdf))
    src = tmp_path / "two.pdf"
    two.save(src)
    res = ocr_pdf(src, pages="2")
    assert list(res) == [2] and "123.45" in res[2]


@needs_tesseract
def test_searchable_pdf_keeps_page_count_and_is_searchable_real(scanned_pdf, tmp_path):
    out = ocr_to_searchable_pdf(scanned_pdf, tmp_path / "s.pdf", preprocess=False)
    with pymupdf.open(out) as d:
        assert len(d) == 1 and d[0].search_for("INVOICE")


@needs_tesseract
def test_blank_page_ocr_returns_empty_text_real(blank_pdf):
    assert ocr_pdf(blank_pdf, dpi=100)[1].strip() == ""


@needs_tesseract
def test_handwriting_like_input_does_not_crash_real(tmp_path):
    """Interface check only: accuracy on handwriting is NOT asserted (Tesseract is unreliable on it)."""
    from PIL import ImageDraw
    img = Image.new("RGB", (800, 300), "white")
    d = ImageDraw.Draw(img)
    d.line([(40, 150), (120, 90), (200, 190), (300, 100), (420, 180), (560, 110)], fill="black", width=5)  # scribble
    buf = io.BytesIO()
    img.save(buf, "PNG")
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_image(pg.rect, stream=buf.getvalue())
    src = tmp_path / "scribble.pdf"
    doc.save(src)
    assert isinstance(ocr_pdf(src, dpi=150)[1], str)


@needs_tesseract
def test_unknown_language_real(scanned_pdf):
    with pytest.raises(OCRUnavailableError, match="zzz"):
        ocr_pdf(scanned_pdf, lang="zzz")
