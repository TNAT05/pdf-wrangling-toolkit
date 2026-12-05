"""PDF -> DOCX (pdf2docx)."""
from __future__ import annotations

import warnings
from pathlib import Path

from .._common import PageSpec, PathLike, open_pdf, parse_pages, prepare_output, require_file
from ..exceptions import PDFToolkitError, UnsupportedFeatureError


def pdf_to_docx(src: PathLike, output: PathLike, pages: PageSpec = None,
                password: str | None = None, overwrite: bool = False) -> Path:
    """Convert to a Word document with pdf2docx.

    Limitations: pdf2docx rebuilds paragraphs, tables and images from positions on
    the page, so fidelity depends on the source PDF. Simple single-column text
    converts well; multi-column layouts, complex tables, unusual fonts, vector art
    and scanned pages (no text layer) may convert poorly or become images. Always
    review the result. Encrypted PDFs must be decrypted first.
    """
    p = require_file(src)
    out = prepare_output(output, overwrite, src)
    doc = open_pdf(p, password)
    try:
        if (doc.is_encrypted or doc.needs_pass) and password:  # is_encrypted flips to False after authenticate()
            raise UnsupportedFeatureError(
                "Decrypt the PDF first (security.decrypt_pdf); pdf2docx cannot open it with a password.")
        idx = parse_pages(pages, len(doc))
    finally:
        doc.close()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from pdf2docx import Converter
    cv = Converter(str(p))
    try:
        cv.convert(str(out), pages=idx)
    except Exception as exc:
        raise PDFToolkitError(f"pdf2docx could not convert {p}: {exc}") from exc
    finally:
        cv.close()
    return out

