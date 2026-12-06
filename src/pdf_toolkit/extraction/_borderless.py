"""Borderless (no vertical ruling) table detection built on word positions.

pdfplumber's ``text`` strategy guesses columns from every character on the page. On
real documents that turns body text into one-column "tables", glues words together and
cuts them mid-word. This module works on whole words instead:

1. Words are read with a tight ``x_tolerance`` so word gaps are kept as spaces.
2. If the page has horizontal rules, the table is the area between the first and last
   rule, and each rule band is one row. Otherwise the page minus its header/footer
   margins is searched.
3. Column gutters are vertical white strips that (almost) no line crosses. Fewer than
   two columns means "not a table" (body text, running headers, ...).
4. Lines that straddle a gutter at the top/bottom of the region (titles, intro
   sentences) are dropped, then lines are grouped into rows and wrapped lines are merged
   into one cell per row.

It is a heuristic: it assumes one table per page and gutters at least ``min_gap`` points
wide, and it cannot tell two-column prose from a two-column table when there are no
rules.
"""
from __future__ import annotations

import re
from statistics import median

# A line "starts a labelled item" when it begins with e.g. "MAP 1.1:", "MEASURE 2:",
# "Step 3." or "1.2." -- used to split one rule band into several rows.
_LABEL = re.compile(r"^(?:[A-Za-z]{2,12}\s?\d+(?:\.\d+)*|\d+(?:\.\d+)+)[:.]")

DEFAULTS = dict(min_gap=8.0, x_tolerance=1.5, y_tolerance=3.0, gutter_tolerance=0.1,
                margin_top=0.07, margin_bottom=0.05, merge_wrapped=True)


def _group_lines(words: list[dict], y_tol: float) -> list[list[dict]]:
    lines: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (round(w["top"], 1), w["x0"])):
        if lines and abs(w["top"] - lines[-1][0]["top"]) <= y_tol:
            lines[-1].append(w)
        else:
            lines.append([w])
    for ln in lines:
        ln.sort(key=lambda w: w["x0"])
    return lines


def _horizontal_rules(page) -> list[tuple[float, float, float]]:
    """Merged horizontal rules as ``(y, x0, x1)``; thin rectangles count, page-size ones don't."""
    segs: list[tuple[float, float, float]] = []
    for e in page.lines:
        if abs(e["top"] - e["bottom"]) <= 1.5:
            segs.append((round((e["top"] + e["bottom"]) / 2, 1), e["x0"], e["x1"]))
    for r in page.rects:
        if r["height"] <= 1.5 and r["width"] < page.width * 0.95:
            segs.append((round((r["top"] + r["bottom"]) / 2, 1), r["x0"], r["x1"]))
    merged: list[list[float]] = []
    for y, x0, x1 in sorted(segs):
        for m in merged:
            if abs(m[0] - y) <= 1.5 and x0 <= m[2] + 2 and x1 >= m[1] - 2:
                m[1], m[2] = min(m[1], x0), max(m[2], x1)
                break
        else:
            merged.append([y, x0, x1])
    return [(m[0], m[1], m[2]) for m in merged if m[2] - m[1] >= page.width * 0.4]


def _rule_region(page, margin_top: float, margin_bottom: float):
    """``(rule_ys, x0, x1)`` for the biggest group of rules with the same span, or None.

    Rules inside the top/bottom page margins are running-header/footer rules, not table rules.
    """
    rules = [r for r in _horizontal_rules(page)
             if page.height * margin_top <= r[0] <= page.height * (1 - margin_bottom)]
    best: list[tuple[float, float, float]] = []
    for _, a0, a1 in rules:
        grp = [r for r in rules if abs(r[1] - a0) <= 3 and abs(r[2] - a1) <= 3]
        if len(grp) > len(best):
            best = grp
    if len(best) < 2:
        return None
    ys = sorted(r[0] for r in best)
    return ys, min(r[1] for r in best), max(r[2] for r in best)


def _gutters(lines: list[list[dict]], min_gap: float, tol_frac: float) -> list[tuple[float, float]]:
    """Vertical strips (x0, x1) crossed by at most ``tol_frac`` of the lines and flanked by text."""
    if len(lines) < 2:
        return []
    lo = int(min(w["x0"] for ln in lines for w in ln))
    hi = int(max(w["x1"] for ln in lines for w in ln)) + 1
    cover = [0] * (hi - lo + 1)
    for ln in lines:
        seen: set[int] = set()
        for w in ln:
            seen.update(range(int(w["x0"]) - lo, int(w["x1"]) - lo + 1))
        for b in seen:
            cover[b] += 1
    # smallest tolerance that yields a gutter: a higher one lets sparse (mostly empty)
    # columns look like white space
    for tol in range(int(len(lines) * tol_frac) + 1):
        found = _runs([c <= tol for c in cover], lo, min_gap)
        if found:
            return found
    return []


def _runs(sparse: list[bool], lo: int, min_gap: float) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    i = 0
    while i < len(sparse):
        if not sparse[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(sparse) and sparse[j + 1]:
            j += 1
        # interior: dense (text) bins on both sides
        if i > 0 and j < len(sparse) - 1 and (j - i + 1) >= min_gap:
            out.append((lo + i, lo + j + 1))
        i = j + 1
    return out


_PAGE_NO = re.compile(r"^\W*(?:page\s+)?(?:\d+|[ivxlc]+)(?:\s*(?:of|/)\s*\d+)?\W*$", re.I)


def _find_gutters(lines, min_gap, tol_frac):
    """Gutters of ``lines``; for short tables retry without the first few lines.

    A title/intro line can cross the only gutter of a short table, so retry without it
    (``text_table_rows`` strips such lines if they do straddle the gutter).
    """
    gutters = _gutters(lines, min_gap, tol_frac)
    for skip in (1, 2, 3):
        if gutters or len(lines) - skip < 3:
            break
        gutters = _gutters(lines[skip:], min_gap, tol_frac)
    return gutters


def _col_of(w: dict, gutters: list[tuple[float, float]]) -> int:
    mid = (w["x0"] + w["x1"]) / 2
    return sum(1 for g in gutters if mid > (g[0] + g[1]) / 2)


def _spans(line: list[dict], gutters: list[tuple[float, float]]) -> bool:
    return any(w["x0"] < g[1] - 1 and w["x1"] > g[0] + 1 for w in line for g in gutters)


def _join(parts: list[str]) -> str:
    out = ""
    for p in parts:
        if not out:
            out = p
        elif out.endswith("-") and out[-2:-1].isalpha() and p[:1].islower():
            out += p  # soft line-break hyphen: "docu-" + "mented"
        else:
            out += " " + p
    return out


def text_table_rows(page, *, min_gap: float = DEFAULTS["min_gap"],
                    x_tolerance: float = DEFAULTS["x_tolerance"],
                    y_tolerance: float = DEFAULTS["y_tolerance"],
                    gutter_tolerance: float = DEFAULTS["gutter_tolerance"],
                    margin_top: float = DEFAULTS["margin_top"],
                    margin_bottom: float = DEFAULTS["margin_bottom"],
                    merge_wrapped: bool = DEFAULTS["merge_wrapped"]) -> tuple[list[list[str]], str] | None:
    """``(rows, caption)`` of the borderless table on ``page`` or ``None``.

    ``rows`` is a list of cell-text lists; ``caption`` is the text line just above the
    table (e.g. "Table 2: ... (Continued)"), empty if there is none.
    """
    words = page.extract_words(x_tolerance=x_tolerance, y_tolerance=y_tolerance)
    all_words = words
    caption_above = ""
    region = _rule_region(page, margin_top, margin_bottom)
    if region:
        ys, rx0, rx1 = region
        words = [w for w in words if ys[0] - 1 <= w["top"] and w["bottom"] <= ys[-1] + 1
                 and w["x1"] >= rx0 - 2 and w["x0"] <= rx1 + 2]
        rules = ys
        above = _group_lines([w for w in all_words if w["bottom"] <= ys[0] + 1
                              and w["top"] >= max(ys[0] - 45, page.height * margin_top)], y_tolerance)
        caption_above = " ".join(w["text"] for w in above[-1]) if above else ""
    else:
        top, bot = page.height * margin_top, page.height * (1 - margin_bottom)
        words = [w for w in words if w["top"] >= top and w["bottom"] <= bot]
        rules = []
    lines = _group_lines(words, y_tolerance)
    if not rules:  # a lone page number at the very end/start is a footer/header, not a row
        while len(lines) > 2 and len(lines[-1]) == 1 and _PAGE_NO.match(lines[-1][0]["text"]):
            lines.pop()
    caption = ""
    while True:
        gutters = _find_gutters(lines, min_gap, gutter_tolerance)
        if not gutters:
            return None
        # drop straddling lines (titles, intro text) from both ends of the region
        while lines and _spans(lines[0], gutters):
            caption = " ".join(w["text"] for w in lines.pop(0))  # the last one popped is nearest the table
        while lines and _spans(lines[-1], gutters):
            lines.pop()
        if len(lines) < 2:
            return None
        # a stray first/last line that is the only text in its column (e.g. a caption
        # sitting left of the table) is not a row: drop it and look for gutters again
        use = [[0] * (len(gutters) + 1) for _ in lines]
        for k, ln in enumerate(lines):
            for w in ln:
                use[k][_col_of(w, gutters)] += 1
        stray = None
        for k in (0, len(lines) - 1):
            cols = [c for c, n in enumerate(use[k]) if n]
            if len(cols) == 1 and sum(1 for u in use if u[cols[0]]) == 1 and len(lines) >= 4 and not rules:
                stray = k
                break
        if stray is None:
            break
        gone = lines.pop(stray)
        if stray == 0:
            caption = " ".join(w["text"] for w in gone)
    ncols = len(gutters) + 1

    cells: list[list[list[str]]] = []  # per line: per column: words
    for ln in lines:
        row: list[list[str]] = [[] for _ in range(ncols)]
        for w in ln:
            row[_col_of(w, gutters)].append(w["text"])
        cells.append(row)

    steps = [b[0]["top"] - a[0]["top"] for a, b in zip(lines, lines[1:])
             if b[0]["top"] - a[0]["top"] > 3]
    pitch = median(steps) if steps else 12.0

    def band(y: float) -> int:
        return sum(1 for r in rules if y > r)

    groups: list[list[int]] = []
    for k, ln in enumerate(lines):
        texts = [" ".join(c) for c in cells[k]]
        start = k == 0
        if not start:
            prev = lines[k - 1]
            if rules and band(ln[0]["top"]) != band(prev[0]["top"]):
                start = True
            elif not merge_wrapped:
                start = True
            elif any(_LABEL.match(t) for t in texts):
                start = True
            elif ln[0]["top"] - prev[0]["top"] > 1.5 * pitch:
                start = True
            elif not rules and texts[0] and not texts[0][0].islower():
                start = True  # no rules: a capitalised first-column cell begins a row
        if start:
            groups.append([k])
        else:
            groups[-1].append(k)

    # A column whose lines carry labels ("MAP 3:") owns a cell that may span several
    # rows of the other columns: its text goes to the row where the label starts.
    n = len(lines)
    unit_start: list[list[int] | None] = []
    for c in range(ncols):
        marks = [k for k in range(n) if _LABEL.match(" ".join(cells[k][c]))]
        # a rule ends a spanning cell, so the first line of every band starts a new unit
        firsts = [k for k in range(n) if k == 0 or band(lines[k][0]["top"]) != band(lines[k - 1][0]["top"])]
        unit_start.append(sorted(set(firsts + marks)) if marks and merge_wrapped else None)

    rows: list[list[str]] = []
    for g in groups:
        a, b = g[0], g[-1]
        row: list[str] = []
        for c in range(ncols):
            us = unit_start[c]
            if us is None:
                idx = g
            else:
                idx = []
                for u, st in enumerate(us):
                    if a <= st <= b:
                        end = us[u + 1] if u + 1 < len(us) else n
                        idx.extend(range(st, end))
            row.append(_join([" ".join(cells[k][c]) for k in idx if cells[k][c]]))
        rows.append(row)
    # junk columns: drop columns with no text at all
    keep = [c for c in range(ncols) if any(r[c] for r in rows)]
    rows = [[r[c] for c in keep] for r in rows if any(r)]
    if len(keep) < 2 or len(rows) < 2:
        return None
    return rows, (caption_above or caption)
