"""Annotations, comments and highlights (PyMuPDF)."""
from __future__ import annotations

from .._common import PageSpec, PathLike, parse_pages, pdf_doc


def extract_annotations(path: PathLike, pages: PageSpec = None,
                        password: str | None = None) -> list[dict]:
    """Return annotations ``{page, type, content, author, rect, highlighted_text}``.

    ``content`` is the comment/popup text. For highlight, underline, squiggly and
    strike-out markup, ``highlighted_text`` is the page text under the markup
    (approximate: it uses the annotation rectangle). Link annotations are excluded;
    see :func:`pdf_toolkit.extraction.links.extract_links`.
    """
    out = []
    with pdf_doc(path, password) as doc:
        for pi in parse_pages(pages, len(doc)):
            page = doc[pi]
            for a in page.annots() or []:
                kind = a.type[1]
                hl = None
                if kind in ("Highlight", "Underline", "Squiggly", "StrikeOut"):
                    hl = page.get_textbox(a.rect).strip() or None
                info = a.info
                out.append({"page": pi + 1, "type": kind,
                            "content": info.get("content") or None,
                            "author": info.get("title") or None,
                            "rect": tuple(a.rect), "highlighted_text": hl})
    return out
