"""Table extraction (pdfplumber)."""
from __future__ import annotations

import re

import pandas as pd
import pdfplumber

from .._common import PageSpec, PathLike, parse_pages, require_file
from ..exceptions import PDFEncryptedError, PDFFileError
from ._borderless import text_table_rows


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
                   header: bool = True, *, borderless: bool = False,
                   merge_continued: bool = False,
                   borderless_options: dict | None = None) -> list[tuple[int, pd.DataFrame]]:
    """Find tables and return ``[(page_number, DataFrame), ...]``.

    The default pdfplumber strategy detects ruled (line-drawn) tables. With
    ``header=True`` the first row becomes column names.

    ``borderless=True`` additionally finds tables without vertical ruling, using word
    positions instead of pdfplumber's character-based ``text`` strategy (see
    :mod:`pdf_toolkit.extraction._borderless`): pages with ordinary ruled tables still use
    the ruled result; on other pages one-column "tables" (body text) are dropped, words
    keep their spaces, wrapped lines are merged into one cell per row and empty columns
    are removed. It is a heuristic and results still need checking.
    ``borderless_options`` overrides its tuning knobs (``min_gap``, ``x_tolerance``,
    ``merge_wrapped``, ...).

    ``merge_continued=True`` joins a table to the table on the previous page when it is
    that page's last table, this one is the first table on its page, both have the same
    number of columns and the header row repeats; the repeated header is dropped and the
    result is reported at the first page (``df.attrs["pages"]`` lists all pages).

    Passing explicit ``table_settings`` (e.g. a ``text`` strategy) keeps the plain
    pdfplumber behaviour and is not combined with ``borderless``.
    """
    p = require_file(path)
    try:
        pdf = pdfplumber.open(p, password=password or "")
    except Exception as exc:
        if _is_password_error(exc):
            raise PDFEncryptedError(f"{p} is encrypted; supply the correct password.") from exc
        raise PDFFileError(f"Could not open {p}: {exc}") from exc
    found: list[tuple[int, list[list]]] = []
    captions: list[str | None] = []
    with pdf:
        for i in parse_pages(pages, len(pdf.pages)):
            page = pdf.pages[i]
            if borderless and not table_settings:
                ruled = [t for t in page.extract_tables() if t]
                if ruled:
                    found.extend((i + 1, t) for t in ruled)
                    captions.extend([None] * len(ruled))
                    continue
                res = text_table_rows(page, **(borderless_options or {}))
                if res:
                    found.append((i + 1, res[0]))
                    captions.append(res[1])
                continue
            for rows in page.extract_tables(table_settings or {}):
                if rows:
                    found.append((i + 1, rows))
                    captions.append(None)
    pages_of: list[list[int]] = [[pg] for pg, _ in found]
    if merge_continued:
        found, pages_of = _merge_continued(found, pages_of, captions)
    results: list[tuple[int, pd.DataFrame]] = []
    for (pg, rows), pgs in zip(found, pages_of):
        if header and len(rows) > 1:
            cols = [str(c) if c else f"col{j}" for j, c in enumerate(rows[0])]
            df = pd.DataFrame(rows[1:], columns=_dedupe(cols))
        else:
            df = pd.DataFrame(rows)
        if len(pgs) > 1:
            df.attrs["pages"] = pgs
        results.append((pg, df))
    return results


def _norm_row(row: list) -> tuple[str, ...]:
    return tuple(" ".join(str(c or "").split()).lower() for c in row)


_CONTINUED = re.compile(r"continued\)?\W*$", re.I)


def _merge_continued(found, pages_of, captions):
    """Join tables that continue on the next page (same width, repeated header row).

    Borderless tables carry the caption found above them; if there is one it must end in
    "(Continued)", otherwise the table is a new one that merely reuses the same header
    (e.g. Table 2, 3 and 4 of the NIST AI RMF all have "Categories | Subcategories").
    """
    out: list[tuple[int, list[list]]] = []
    out_pages: list[list[int]] = []
    for k, (pg, rows) in enumerate(found):
        first_on_page = k == 0 or found[k - 1][0] != pg
        if out and first_on_page and out_pages[-1][-1] == pg - 1:
            prev = out[-1][1]
            cap = captions[k]
            if ((not cap or _CONTINUED.search(cap)) and len(prev[0]) == len(rows[0]) and any(_norm_row(rows[0]))
                    and _norm_row(rows[0]) == _norm_row(prev[0])):
                prev.extend(rows[1:])
                out_pages[-1].append(pg)
                continue
        out.append((pg, list(rows)))
        out_pages.append([pg])
    return out, out_pages


def _dedupe(cols: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for c in cols:
        n = seen.get(c, 0)
        seen[c] = n + 1
        out.append(c if n == 0 else f"{c}_{n}")
    return out
