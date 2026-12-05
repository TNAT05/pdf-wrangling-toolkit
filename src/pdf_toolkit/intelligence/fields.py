"""Shared rule-based helpers for receipt/invoice field extraction.

Everything here is keyword + regular-expression matching. Each result records
the rule that fired and the source line, so you can see *why* a value was chosen.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

_AMOUNT = re.compile(r"(?<![\w.])[-(]?(?:[$€£₹]\s?)?\d[\d.,\s]*\d(?:[.,]\d{1,2})?\)?|(?<![\w.])\d(?![\w.])")
_CURRENCY = {"$": "USD", "€": "EUR", "£": "GBP", "₹": "INR"}
_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})\b"), "dmy_or_mdy"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?[\s-]+({_MONTHS})[a-z]*\.?,?[\s-]+(\d{{4}})\b", re.I), "d_mon_y"),
    (re.compile(rf"\b({_MONTHS})[a-z]*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I), "mon_d_y"),
]


@dataclass
class Field:
    """One extracted value with its provenance."""
    value: str | None
    rule: str
    evidence: str | None = None
    confidence: str = "medium"   # high / medium / low: a heuristic label, not a probability

    def to_dict(self) -> dict:
        return asdict(self)


def parse_amount(token: str) -> Decimal | None:
    """Parse '1,234.56', '1.234,56', '$12.50', '(5.00)' -> Decimal; None if not a number."""
    t = token.strip()
    neg = t.startswith("-") or (t.startswith("(") and t.endswith(")"))
    t = re.sub(r"[^\d.,]", "", t)
    if not t or not re.search(r"\d", t):
        return None
    if "," in t and "." in t:
        dec = "," if t.rfind(",") > t.rfind(".") else "."
    elif "," in t:
        dec = "," if re.search(r",\d{1,2}$", t) else None
    elif "." in t:
        dec = "." if re.search(r"\.\d{1,2}$", t) or t.count(".") == 1 and not re.search(r"\.\d{3}$", t) else None
    else:
        dec = None
    if dec:
        i, _, f = t.rpartition(dec)
        t = re.sub(r"[.,]", "", i) + "." + f
    else:
        t = re.sub(r"[.,]", "", t)
    try:
        v = Decimal(t)
    except InvalidOperation:
        return None
    return -v if neg else v


def amounts_in(line: str) -> list[Decimal]:
    out = []
    line = re.sub(r"\d+(?:[.,]\d+)?\s*%", " ", line)   # drop percentages such as "(10%)"
    for m in _AMOUNT.finditer(line):
        v = parse_amount(m.group())
        if v is not None:
            out.append(v)
    return out


def detect_currency(text: str) -> Field | None:
    for sym, code in _CURRENCY.items():
        if sym in text:
            return Field(code, f"symbol '{sym}' found", sym, "medium")
    m = re.search(r"\b(USD|EUR|GBP|INR|CAD|AUD|JPY|CHF)\b", text)
    return Field(m.group(1), "ISO currency code found", m.group(0), "high") if m else None


def find_amount_by_keywords(lines: list[str], patterns: list[str], exclude: str | None = None,
                            rule_name: str = "") -> Field | None:
    """First keyword (in priority order) whose line, or the next line, has an amount.
    On a matching line the last amount is used (labels come before values)."""
    for pat in patterns:
        rx = re.compile(pat, re.I)
        ex = re.compile(exclude, re.I) if exclude else None
        for n, line in enumerate(lines):
            if rx.search(line) and not (ex and ex.search(line)):
                vals = amounts_in(rx.split(line, maxsplit=1)[-1]) or amounts_in(line)
                src = line
                if not vals and n + 1 < len(lines):
                    vals, src = amounts_in(lines[n + 1]), line + " / " + lines[n + 1]
                if vals:
                    return Field(f"{vals[-1]:.2f}", f"{rule_name or 'keyword'} /{pat}/", src.strip(), "high")
    return None


def find_date(lines: list[str], keywords: list[str] | None = None, prefer_day_first: bool = True,
              fallback_any: bool = True) -> Field | None:
    """Find a date, preferring lines containing one of ``keywords`` (e.g. 'due date').

    Value is ISO ``YYYY-MM-DD`` when unambiguous; for ``01/02/2024`` style dates the
    reading follows ``prefer_day_first`` and confidence is lowered. Dates that cannot
    be parsed are returned raw with low confidence.
    """
    cand: list[str] = []
    if keywords:
        rx = re.compile("|".join(keywords), re.I)
        cand = [l for l in lines if rx.search(l)]
    pools = [(cand, "date near keyword")] + ([(lines, "first date in document")] if fallback_any else [])
    for pool, prefix in pools:
        for line in pool:
            f = _date_in_line(line, prefer_day_first)
            if f:
                f.rule = f"{prefix}; {f.rule}"
                if prefix.startswith("first"):
                    f.confidence = "low" if f.confidence == "low" else "medium"
                return f
    return None


def _date_in_line(line: str, day_first: bool) -> Field | None:
    for rx, kind in DATE_PATTERNS:
        m = rx.search(line)
        if not m:
            continue
        a, b, c = m.groups()
        try:
            if kind == "ymd":
                d = datetime(int(a), int(b), int(c)); conf = "high"
            elif kind == "d_mon_y":
                d = datetime.strptime(f"{a} {b[:3]} {c}", "%d %b %Y"); conf = "high"
            elif kind == "mon_d_y":
                d = datetime.strptime(f"{b} {a[:3]} {c}", "%d %b %Y"); conf = "high"
            else:
                year = int(c) + (2000 if len(c) == 2 else 0)
                x, y = int(a), int(b)
                if x > 12:
                    d, conf = datetime(year, y, x), "high"
                elif y > 12:
                    d, conf = datetime(year, x, y), "high"
                else:
                    d = datetime(year, y, x) if day_first else datetime(year, x, y)
                    conf = "low"   # ambiguous
            return Field(d.strftime("%Y-%m-%d"), f"pattern {kind}", line.strip(), conf)
        except ValueError:
            return Field(m.group(), f"pattern {kind} (unparseable)", line.strip(), "low")
    return None


def text_lines(text: str) -> list[str]:
    return [l.strip() for l in text.splitlines() if l.strip()]
