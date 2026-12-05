"""Table extraction (pdfplumber)."""
from __future__ import annotations

import pandas as pd
import pdfplumber

from .._common import PageSpec, PathLike, parse_pages, require_file
from ..exceptions import PDFEncryptedError, PDFFileError


def extract_tables(path: PathLike, pages: PageSpec = None, password: str | None = None,
                   table_settings: dict | None = None,
                   header: bool = True) -> list[tuple[int, pd.DataFrame]]:
    """Find tables and return ``[(page_number, DataFrame), ...]``.

    The default pdfplumber strategy detects ruled (line-drawn) tables. For
    borderless tables pass ``table_settings={"vertical_strategy": "text",
    "horizontal_strategy": "text"}``; results then depend heavily on the layout
    and usually need manual checking. With ``header=True`` the first row becomes
    column names.
    """
    p = require_file(path)
    try:
        pdf = pdfplumber.open(p, password=password or "")
    except Exception as exc:
        name = type(exc).__name__
        if "Password" in name or "password" in str(exc).lower():
            raise PDFEncryptedError(f"{p} is encrypted; supply the correct password.") from exc
        raise PDFFileError(f"Could not open {p}: {exc}") from exc
    results: list[tuple[int, pd.DataFrame]] = []
    with pdf:
        for i in parse_pages(pages, len(pdf.pages)):
            for rows in pdf.pages[i].extract_tables(table_settings or {}):
                if not rows:
                    continue
                if header and len(rows) > 1:
                    cols = [str(c) if c else f"col{j}" for j, c in enumerate(rows[0])]
                    df = pd.DataFrame(rows[1:], columns=_dedupe(cols))
                else:
                    df = pd.DataFrame(rows)
                results.append((i + 1, df))
    return results


def _dedupe(cols: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for c in cols:
        n = seen.get(c, 0)
        seen[c] = n + 1
        out.append(c if n == 0 else f"{c}_{n}")
    return out
