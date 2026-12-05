"""Text extraction per page and for the whole document (PyMuPDF)."""
from __future__ import annotations

from .._common import PageSpec, PathLike, parse_pages, pdf_doc


def extract_text_per_page(path: PathLike, pages: PageSpec = None,
                          password: str | None = None) -> dict[int, str]:
    """Return ``{page_number (1-based): text}``.

    Scanned PDFs without a text layer give empty strings; use the ``ocr`` package.
    """
    with pdf_doc(path, password) as doc:
        return {i + 1: doc[i].get_text("text") for i in parse_pages(pages, len(doc))}


def extract_text(path: PathLike, pages: PageSpec = None, password: str | None = None,
                 page_separator: str = "\n\f\n") -> str:
    """Return the text of the whole document (or selected pages) as one string."""
    return page_separator.join(extract_text_per_page(path, pages, password).values())
