"""Table extraction (pdfplumber)."""
from __future__ import annotations

import pandas as pd
import pdfplumber

from .._common import PageSpec, PathLike, parse_pages, require_file
from ..exceptions import PDFEncryptedError, PDFFileError


def _is_password_error(exc: BaseException) -> bool:
    """True if ``exc`` (or anything it wraps) signals a missing/wrong PDF password.

    Newer pdfplumber versions wrap pdfminer's ``PDFPasswordIncorrect`` in a generic
    ``PdfminerException`` with an empty message, so check the exception chain and
    ``args`` as well as the name and message.
    """
    seen: set[int] = set()
    stack: list[BaseException] = [exc]
    while stack:
        e = stack.pop()
        if id(e) in seen:
            continue
        seen.add(id(e))
        if "password" in type(e).__name__.lower() or "password" in str(e).lower():
            return True
        stack.extend(a for a in e.args if isinstance(a, BaseException))
        stack.extend(x for x in (e.__cause__, e.__context__) if x is not None)
    return False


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
        if _is_password_error(exc):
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
