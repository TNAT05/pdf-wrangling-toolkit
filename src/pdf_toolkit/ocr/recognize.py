"""OCR of scanned PDFs with Tesseract (pytesseract).

Handwriting: **not supported.** Tesseract's standard models target printed text
and are unreliable on handwriting even with preprocessing. This module has no
handwriting mode; for handwriting use a dedicated HTR model/service. Advanced
users can pass a custom trained language via ``lang`` and ``config``.
"""
from __future__ import annotations

import io
import shutil
from pathlib import Path

import pytesseract
from PIL import Image
from pypdf import PdfReader, PdfWriter

from .._common import PageSpec, PathLike, parse_pages, pdf_doc, prepare_output
from ..exceptions import OCRUnavailableError
from .preprocessing import preprocess_for_ocr

INSTALL_HELP = ("Install Tesseract (Windows: UB Mannheim installer; macOS: `brew install tesseract`; "
                "Debian/Ubuntu: `sudo apt install tesseract-ocr`) and make sure it is on PATH, "
                "or set pytesseract.pytesseract.tesseract_cmd. See docs/environment-setup.md.")


def check_tesseract(lang: str = "eng") -> str:
    """Return the Tesseract version string, or raise OCRUnavailableError with fix steps."""
    cmd = pytesseract.pytesseract.tesseract_cmd
    if not (shutil.which(cmd) or Path(cmd).is_file()):
        raise OCRUnavailableError(f"Tesseract executable not found ({cmd!r}). {INSTALL_HELP}")
    try:
        version = str(pytesseract.get_tesseract_version())
        langs = set(pytesseract.get_languages(config=""))
    except Exception as exc:
        raise OCRUnavailableError(f"Tesseract could not be run: {exc}. {INSTALL_HELP}") from exc
    missing = [l for l in lang.split("+") if l not in langs]
    if missing:
        raise OCRUnavailableError(f"Tesseract language data missing for {missing}; installed: {sorted(langs)}.")
    return version


def _render(doc, index: int, dpi: int) -> Image.Image:
    pix = doc[index].get_pixmap(dpi=dpi, alpha=False)
    return Image.open(io.BytesIO(pix.tobytes("png")))


def ocr_pdf(src: PathLike, pages: PageSpec = None, lang: str = "eng", dpi: int = 300,
            preprocess: bool = True, psm: int = 3, password: str | None = None) -> dict[int, str]:
    """OCR printed text; returns ``{page_number: text}``.

    Pages are rendered at ``dpi`` (300 is a good default) and, if ``preprocess``,
    cleaned with :func:`preprocess_for_ocr`. Accuracy depends on scan quality, font
    and language; always spot-check. ``psm`` is Tesseract's page segmentation mode.
    """
    check_tesseract(lang)
    result: dict[int, str] = {}
    with pdf_doc(src, password) as doc:
        for i in parse_pages(pages, len(doc)):
            img = _render(doc, i, dpi)
            if preprocess:
                img = preprocess_for_ocr(img)
            result[i + 1] = pytesseract.image_to_string(img, lang=lang, config=f"--psm {psm}").strip()
    return result


def ocr_to_searchable_pdf(src: PathLike, output: PathLike, pages: PageSpec = None,
                          lang: str = "eng", dpi: int = 300, preprocess: bool = True,
                          password: str | None = None, overwrite: bool = False) -> Path:
    """Create a PDF whose pages are images with an invisible, selectable text layer.

    The visible image is the (optionally preprocessed) render, so binarisation
    changes the look of the pages.
    """
    check_tesseract(lang)
    out = prepare_output(output, overwrite, src)
    writer = PdfWriter()
    with pdf_doc(src, password) as doc:
        for i in parse_pages(pages, len(doc)):
            img = _render(doc, i, dpi)
            if preprocess:
                img = preprocess_for_ocr(img)
            pdf_bytes = pytesseract.image_to_pdf_or_hocr(img, lang=lang, extension="pdf")
            writer.add_page(PdfReader(io.BytesIO(pdf_bytes)).pages[0])
    with open(out, "wb") as fh:
        writer.write(fh)
    return out
