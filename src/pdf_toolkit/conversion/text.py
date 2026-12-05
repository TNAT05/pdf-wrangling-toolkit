"""PDF -> TXT."""
from __future__ import annotations

from pathlib import Path

from .._common import PageSpec, PathLike, prepare_output
from ..extraction.text import extract_text


def pdf_to_txt(src: PathLike, output: PathLike, pages: PageSpec = None,
               password: str | None = None, overwrite: bool = False) -> Path:
    """Write the document text to a UTF-8 .txt file; pages are separated by form feeds.

    Scanned PDFs yield empty output: run OCR first (``pdf_toolkit.ocr``).
    """
    out = prepare_output(output, overwrite, src)
    out.write_text(extract_text(src, pages, password), encoding="utf-8")
    return out
