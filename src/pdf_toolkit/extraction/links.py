"""Hyperlinks and URLs (PyMuPDF)."""
from __future__ import annotations

import re

from .._common import PageSpec, PathLike, parse_pages, pdf_doc

_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+|www\.[^\s<>\"')\]]+", re.I)


def extract_links(path: PathLike, pages: PageSpec = None,
                  password: str | None = None) -> list[dict]:
    """Return link annotations: ``{page, kind, uri, target_page, rect}``.

    ``kind`` is ``uri`` (external), ``goto`` (internal), ``launch``, ``named`` etc.
    """
    kinds = {1: "goto", 2: "uri", 3: "launch", 4: "named", 5: "gotor"}
    out = []
    with pdf_doc(path, password) as doc:
        for pi in parse_pages(pages, len(doc)):
            for ln in doc[pi].get_links():
                out.append({
                    "page": pi + 1, "kind": kinds.get(ln["kind"], "none"),
                    "uri": ln.get("uri"),
                    "target_page": ln["page"] + 1 if ln.get("page", -1) >= 0 else None,
                    "rect": tuple(ln["from"]),
                })
    return out


def extract_urls(path: PathLike, pages: PageSpec = None,
                 password: str | None = None) -> list[str]:
    """Unique URLs from link annotations plus URL-looking text, in first-seen order.

    Plain-text URLs are found with a regex, so URLs broken across lines may be
    truncated.
    """
    seen: dict[str, None] = {}
    for ln in extract_links(path, pages, password):
        if ln["uri"]:
            seen.setdefault(ln["uri"])
    with pdf_doc(path, password) as doc:
        for pi in parse_pages(pages, len(doc)):
            for m in _URL_RE.findall(doc[pi].get_text()):
                seen.setdefault(m.rstrip(".,;"))
    return list(seen)
