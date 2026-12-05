"""PDF -> HTML (PyMuPDF)."""
from __future__ import annotations

from pathlib import Path

from .._common import PageSpec, PathLike, parse_pages, pdf_doc, prepare_output


def pdf_to_html(src: PathLike, output: PathLike, pages: PageSpec = None,
                layout: str = "flow", password: str | None = None,
                overwrite: bool = False) -> Path:
    """Write an HTML file. ``layout="flow"`` (XHTML, reflowable text) or ``"absolute"``
    (PyMuPDF's 'html' mode: absolutely positioned text, closer to the page).

    Neither mode is a pixel-perfect copy; images are embedded inline (base64) and
    complex layouts may differ from the PDF.
    """
    if layout not in ("flow", "absolute"):
        raise ValueError("layout must be 'flow' or 'absolute'")
    mode = "xhtml" if layout == "flow" else "html"
    out = prepare_output(output, overwrite, src)
    with pdf_doc(src, password) as doc:
        body = "\n".join(f'<section data-page="{i + 1}">\n{doc[i].get_text(mode)}\n</section>'
                         for i in parse_pages(pages, len(doc)))
    out.write_text(f'<!DOCTYPE html>\n<html><head><meta charset="utf-8">'
                   f"<title>{Path(src).stem}</title></head>\n<body>\n{body}\n</body></html>\n",
                   encoding="utf-8")
    return out
