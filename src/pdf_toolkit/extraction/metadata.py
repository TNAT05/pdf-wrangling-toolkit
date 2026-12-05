"""Document metadata (PyMuPDF)."""
from __future__ import annotations

from .._common import PathLike, pdf_doc


def extract_metadata(path: PathLike, password: str | None = None) -> dict:
    """Return title, author, subject (plus keywords, creator, producer, dates).

    Missing values come back as ``None`` rather than empty strings. Also includes
    ``page_count`` and ``is_encrypted``.
    """
    with pdf_doc(path, password) as doc:
        md = doc.metadata or {}
        keys = ["title", "author", "subject", "keywords", "creator", "producer",
                "creationDate", "modDate"]
        out = {k: (md.get(k) or None) for k in keys}
        out["page_count"] = len(doc)
        out["is_encrypted"] = bool(doc.is_encrypted or doc.needs_pass)  # is_encrypted flips to False after authenticate()
        return out
