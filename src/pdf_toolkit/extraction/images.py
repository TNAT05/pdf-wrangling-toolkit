"""Extract embedded raster images (PyMuPDF)."""
from __future__ import annotations

from pathlib import Path

from .._common import PageSpec, PathLike, parse_pages, pdf_doc


def extract_images(path: PathLike, output_dir: PathLike, pages: PageSpec = None,
                   password: str | None = None, min_size: int = 1) -> list[Path]:
    """Save embedded images to ``output_dir`` in their native format.

    Files are named ``page{N}_img{K}.{ext}``; existing files are not overwritten
    (a counter suffix is added). ``min_size`` skips images smaller than that many
    pixels on either side (e.g. to ignore tiny decorations).
    Returns the list of written paths.
    """
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with pdf_doc(path, password) as doc:
        for pi in parse_pages(pages, len(doc)):
            for k, info in enumerate(doc[pi].get_images(full=True), start=1):
                img = doc.extract_image(info[0])
                if not img or min(img["width"], img["height"]) < min_size:
                    continue
                target = out_dir / f"page{pi + 1}_img{k}.{img['ext']}"
                n = 1
                while target.exists():
                    target = out_dir / f"page{pi + 1}_img{k}_{n}.{img['ext']}"
                    n += 1
                target.write_bytes(img["image"])
                written.append(target)
    return written
