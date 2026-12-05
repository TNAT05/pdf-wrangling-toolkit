"""PDF pages -> images (PyMuPDF)."""
from __future__ import annotations

from pathlib import Path

from .._common import PageSpec, PathLike, parse_pages, pdf_doc, prepare_output


def pdf_to_images(src: PathLike, output_dir: PathLike, pages: PageSpec = None, dpi: int = 150,
                  fmt: str = "png", password: str | None = None,
                  overwrite: bool = False) -> list[Path]:
    """Render pages to ``<stem>_page{N}.{fmt}`` (png, jpg or jpeg) at ``dpi``."""
    fmt = fmt.lower().lstrip(".")
    if fmt not in ("png", "jpg", "jpeg"):
        raise ValueError("fmt must be png, jpg or jpeg")
    if dpi < 10 or dpi > 1200:
        raise ValueError("dpi must be between 10 and 1200")
    out_dir = Path(output_dir)
    paths: list[Path] = []
    with pdf_doc(src, password) as doc:
        idx = parse_pages(pages, len(doc))
        targets = [prepare_output(out_dir / f"{Path(src).stem}_page{i + 1}.{fmt}", overwrite) for i in idx]
        for i, t in zip(idx, targets):
            doc[i].get_pixmap(dpi=dpi, alpha=False).save(str(t))
            paths.append(t)
    return paths
