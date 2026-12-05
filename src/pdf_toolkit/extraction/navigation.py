"""Bookmarks / table of contents (PyMuPDF)."""
from __future__ import annotations

from .._common import PathLike, pdf_doc


def extract_toc(path: PathLike, password: str | None = None) -> list[dict]:
    """Return the outline as ``[{level, title, page}, ...]`` (level 1 = top).

    Returns an empty list when the PDF has no bookmarks (the table of contents
    printed on a page is ordinary text, not an outline).
    """
    with pdf_doc(path, password) as doc:
        return [{"level": lvl, "title": title, "page": page if page > 0 else None}
                for lvl, title, page in doc.get_toc(simple=True)]
