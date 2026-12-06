"""PDF tables -> Excel / CSV (pdfplumber + pandas + openpyxl)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .._common import PageSpec, PathLike, prepare_output
from ..exceptions import UnsupportedFeatureError
from ..extraction.tables import extract_tables


def _tables_or_raise(src, pages, password, table_settings, header, **opts):
    tables = extract_tables(src, pages, password, table_settings, header, **opts)
    if not tables:
        raise UnsupportedFeatureError(
            "No tables detected. Table detection works best on ruled tables; for "
            "borderless tables pass borderless=True. Scanned PDFs need OCR first.")
    return tables


def pdf_tables_to_excel(src: PathLike, output: PathLike, pages: PageSpec = None,
                        password: str | None = None, table_settings: dict | None = None,
                        header: bool = True, overwrite: bool = False, *,
                        borderless: bool = False, merge_continued: bool = False) -> Path:
    """Write every detected table to its own sheet (``p{page}_t{n}``) of an .xlsx file.

    Raises UnsupportedFeatureError if no tables are found. Cell values stay text
    (as read from the PDF); convert numeric columns yourself if needed.
    """
    out = prepare_output(output, overwrite, src)
    tables = _tables_or_raise(src, pages, password, table_settings, header,
                            borderless=borderless, merge_continued=merge_continued)
    counters: dict[int, int] = {}
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        for page, df in tables:
            counters[page] = counters.get(page, 0) + 1
            df.to_excel(xw, sheet_name=f"p{page}_t{counters[page]}", index=False)
    return out


def pdf_tables_to_csv(src: PathLike, output_dir: PathLike, pages: PageSpec = None,
                      password: str | None = None, table_settings: dict | None = None,
                      header: bool = True, overwrite: bool = False, *,
                      borderless: bool = False, merge_continued: bool = False) -> list[Path]:
    """Write each table to ``<stem>_p{page}_t{n}.csv`` in ``output_dir`` (UTF-8)."""
    tables = _tables_or_raise(src, pages, password, table_settings, header,
                            borderless=borderless, merge_continued=merge_continued)
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    counters: dict[int, int] = {}
    paths: list[Path] = []
    for page, df in tables:
        counters[page] = counters.get(page, 0) + 1
        paths.append(prepare_output(out_dir / f"{Path(src).stem}_p{page}_t{counters[page]}.csv", overwrite))
    for path, (_, df) in zip(paths, tables):
        df.to_csv(path, index=False, encoding="utf-8")
    return paths
