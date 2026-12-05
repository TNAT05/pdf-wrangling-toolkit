import pytest
import shutil
import numpy as np
from PIL import Image
from pdf_toolkit.exceptions import OCRUnavailableError
from pdf_toolkit.extraction import extract_text
from pdf_toolkit.ocr import *
from pdf_toolkit.ocr.preprocessing import estimate_skew_angle, pil_to_bgr, to_gray

needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract not installed")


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
