"""Command-line interface for the PDF Toolkit (Stage 4, plus the optional ``rag`` group).

Run it with::

    python -m pdf_toolkit --help

(from the repository root, with ``PYTHONPATH=src``; see the README). The CLI is a thin
layer: it validates arguments, then calls the Stage 3 functions in ``extraction``,
``pages``, ``generation``, ``conversion``, ``security``, ``ocr`` and ``intelligence``.

Exit codes: 0 success, 1 the operation failed (bad PDF, wrong password, missing
Tesseract, ...), 2 invalid command line (bad option, page range, output path, ...).
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Sequence

from . import __version__
from .exceptions import PDFEncryptedError, PDFToolkitError

PROG = "pdf-toolkit"
EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2

NOTES = """\
Good to know (partial or limited features):
  * Pages are numbered from 1: '1-3,5', '7-' (to the end), 'all'. Order is kept.
  * Every command that writes a PDF needs an explicit output path. Existing files
    are never replaced unless you add --overwrite, and the input is never overwritten.
  * Passwords: prefer --password-env VAR or --ask-password over --password (which is
    visible in your shell history). Passwords are never printed.
  * Encryption copy/print/modify restrictions may not be enforced by all PDF readers;
    only the open (user) password reliably stops people reading the file.
  * OCR needs the Tesseract program and language data installed separately, handles
    printed text only, and does NOT reliably read handwriting (no handwriting mode).
  * Table detection works best on ruled tables; --borderless is a heuristic (one table per page).
  * PDF -> DOCX is best-effort (multi-column pages, complex tables and scans convert
    poorly). Form filling supports AcroForm fields only (no XFA / flat forms).
  * Crop only hides content outside the box; it does not remove or redact it.
  * Invoice/receipt extraction is rule-based: always check the values it reports.
"""

PDF_SUFFIX = (".pdf",)
PERMISSION_WARNING = ("Copy/print restrictions may not be enforced by all PDF readers; "
                      "only the user (open) password reliably stops people reading the file.")


class CLIError(Exception):
    """A problem with the command line itself (exit code 2 by default)."""

    def __init__(self, message: str, code: int = EXIT_USAGE):
        super().__init__(message)
        self.code = code


# --------------------------------------------------------------------------- secrets
_SECRETS: list[str] = []


def _scrub(text: str) -> str:
    """Mask any password given on this run so it can never appear in an error."""
    for secret in sorted(_SECRETS, key=len, reverse=True):
        text = text.replace(secret, "***")
    return text


def add_secret(parser, dest: str, label: str, flag: str | None = None) -> None:
    """Add ``--FLAG`` / ``--FLAG-env`` / ``--ask-FLAG`` (mutually exclusive)."""
    flag = flag or dest.replace("_", "-")
    g = parser.add_mutually_exclusive_group()
    g.add_argument(f"--{flag}", dest=dest, metavar="TEXT",
                   help=f"{label} (visible in shell history; prefer --{flag}-env or --ask-{flag})")
    g.add_argument(f"--{flag}-env", dest=f"{dest}_env", metavar="VAR",
                   help=f"read the {label} from this environment variable")
    g.add_argument(f"--ask-{flag}", dest=f"ask_{dest}", action="store_true",
                   help=f"prompt for the {label} (input is not shown)")


def resolve_secret(args, dest: str, label: str, confirm: bool = False) -> str | None:
    value = getattr(args, dest, None)
    env = getattr(args, f"{dest}_env", None)
    if env:
        value = os.environ.get(env)
        if value is None:
            raise CLIError(f"environment variable {env} is not set (needed for the {label}).")
    elif getattr(args, f"ask_{dest}", False):
        value = getpass.getpass(f"{label}: ")
        if confirm and getpass.getpass(f"Repeat {label}: ") != value:
            raise CLIError(f"The two {label} entries did not match.")
    if value:
        _SECRETS.append(value)
    return value or None


def _pw(args) -> str | None:
    return resolve_secret(args, "password", "PDF password")


# --------------------------------------------------------------------------- argparse types
def existing_file(value: str) -> Path:
    p = Path(value)
    if not p.exists():
        raise argparse.ArgumentTypeError(f"file not found: {p}")
    if not p.is_file():
        raise argparse.ArgumentTypeError(f"not a file: {p}")
    return p


_PAGE_RX = re.compile(r"^\d+(-\d*)?(,\d+(-\d*)?)*$")


def page_spec(value: str) -> str:
    s = value.replace(" ", "")
    if s.lower() == "all":
        return "all"
    ok = bool(_PAGE_RX.match(s))
    if ok:
        for part in s.split(","):
            a, _, b = part.partition("-")
            if int(a) < 1 or (b and int(b) < int(a)):
                ok = False
    if not ok:
        raise argparse.ArgumentTypeError(
            f"invalid page selection {value!r}: use page numbers from 1, e.g. '1-3,5', '7-' or 'all'")
    return s


def bounded_int(lo: int, hi: int | None = None):
    def conv(value: str) -> int:
        try:
            n = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{value!r} is not a whole number") from None
        if n < lo or (hi is not None and n > hi):
            rng = f"at least {lo}" if hi is None else f"between {lo} and {hi}"
            raise argparse.ArgumentTypeError(f"{n} is out of range (must be {rng})")
        return n
    return conv


def unit_float(allow_zero: bool = True):
    def conv(value: str) -> float:
        try:
            x = float(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{value!r} is not a number") from None
        if not (0 <= x <= 1) or (x == 0 and not allow_zero):
            raise argparse.ArgumentTypeError(f"{value} must be between 0 and 1")
        return x
    return conv


def nonneg_float(value: str) -> float:
    try:
        x = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a number") from None
    if x < 0:
        raise argparse.ArgumentTypeError(f"{value} must not be negative")
    return x


def file_with_pages(value: str) -> tuple[Path, str | None]:
    """Parse ``FILE`` or ``FILE:PAGES`` (the last ':' counts only if PAGES is valid)."""
    head, sep, tail = value.rpartition(":")
    if sep and head and re.fullmatch(r"[\d,\-\s]+|all", tail.strip(), re.I):
        return existing_file(head), page_spec(tail)
    return existing_file(value), None


# --------------------------------------------------------------------------- output checks
def _nearest_dir(path: Path) -> Path:
    """Closest existing ancestor of ``path`` (the folder we would have to write into)."""
    cur = path.resolve().parent
    while not cur.exists():
        cur = cur.parent
    return cur


def _check_location(path: Path) -> None:
    anc = _nearest_dir(path)
    if not anc.is_dir():
        raise CLIError(f"Cannot write to {path}: {anc} is a file, not a folder.")
    if not os.access(anc, os.W_OK):
        raise CLIError(f"Cannot write to {path}: no permission to write in {anc}.")


def check_output_file(path: Path, *, suffixes: Sequence[str] | None = None,
                      overwrite: bool = False, inputs: Sequence[Path] = ()) -> Path:
    out = Path(path)
    if suffixes and out.suffix.lower() not in suffixes:
        raise CLIError(f"Output file name must end with {' or '.join(suffixes)} (got {out}).")
    if out.is_dir():
        raise CLIError(f"Output {out} is a folder; give a file name.")
    for src in inputs:
        if out.exists() and Path(src).exists() and os.path.samefile(out, src):
            raise CLIError(f"Output {out} is the same file as an input; choose a different "
                           "output name (inputs are never overwritten).")
    if out.exists() and not overwrite:
        raise CLIError(f"Output {out} already exists. Choose another name or add --overwrite.")
    _check_location(out)
    return out


def check_output_dir(path: Path) -> Path:
    out = Path(path)
    if out.exists() and not out.is_dir():
        raise CLIError(f"Output folder {out} exists but is a file.")
    _check_location(out)
    return out


def _json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


# --------------------------------------------------------------------------- parser helpers
def _cmd(sub, name: str, func, summary: str, examples: str = "", description: str | None = None):
    p = sub.add_parser(name, help=summary, description=description or summary,
                       epilog=("Examples:\n" + examples) if examples else None,
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    p.set_defaults(func=func)
    return p


def _in(p, name: str = "pdf", help: str = "input PDF file", metavar: str = "INPUT.pdf") -> None:
    p.add_argument(name, type=existing_file, metavar=metavar, help=help)


def _out(p, help: str = "output PDF file (must not exist unless --overwrite)") -> None:
    p.add_argument("output", type=Path, metavar="OUTPUT.pdf", help=help)
    _overwrite(p)


def _overwrite(p) -> None:
    p.add_argument("--overwrite", action="store_true",
                   help="replace existing output (the input file is never overwritten)")


def _pages(p, help: str = "pages to use, e.g. '1-3,5', '7-' or 'all' (default: all)",
           required: bool = False) -> None:
    p.add_argument("--pages", type=page_spec, metavar="PAGES", required=required, help=help)


def _json_flag(p) -> None:
    p.add_argument("--json", action="store_true", help="print machine-readable JSON")


def _outdir(p, flag: str = "--output-dir", help: str = "folder for the output files (created if needed)"):
    p.add_argument(flag, "-o", dest="output_dir", type=Path, required=True, metavar="DIR", help=help)
    _overwrite(p)


def _table_opts(p) -> None:
    p.add_argument("--borderless", action="store_true",
                   help="detect tables without ruling lines from word positions (heuristic; "
                        "check the result)")
    p.add_argument("--merge-continued", action="store_true",
                   help="join a table to the one on the previous page when its header row repeats "
                        "(and its caption, if any, says 'Continued')")
    p.add_argument("--no-header", action="store_true", help="do not treat the first row as column names")


def _table_kwargs(a) -> dict:
    return {"borderless": a.borderless, "merge_continued": a.merge_continued}


def _save_pdf(a, inputs: Sequence[Path] | None = None) -> Path:
    return check_output_file(a.output, suffixes=PDF_SUFFIX, overwrite=a.overwrite,
                             inputs=inputs if inputs is not None else [a.pdf])


# --------------------------------------------------------------------------- extract
def cmd_extract_text(a) -> int:
    from .extraction import extract_text_per_page
    pages = extract_text_per_page(a.pdf, a.pages, _pw(a))
    if not any(t.strip() for t in pages.values()):
        print("No text found. A scanned PDF has no text layer: try 'pdf-toolkit ocr text'.",
              file=sys.stderr)
    for n, text in pages.items():
        if a.page_headers:
            print(f"=== Page {n} ===")
        print(text.rstrip())
        print()
    return EXIT_OK


def cmd_extract_images(a) -> int:
    from .extraction import extract_images
    out = check_output_dir(a.output_dir)
    paths = extract_images(a.pdf, out, a.pages, _pw(a), a.min_size)
    print(f"Extracted {len(paths)} image(s) to {out}")
    for p in paths:
        print(f"  {p}")
    return EXIT_OK


def cmd_extract_links(a) -> int:
    from .extraction import extract_links, extract_urls
    if a.urls:
        urls = extract_urls(a.pdf, a.pages, _pw(a))
        _json(urls) if a.json else print("\n".join(urls) or "No URLs found.")
        return EXIT_OK
    links = extract_links(a.pdf, a.pages, _pw(a))
    if a.json:
        _json(links)
    else:
        for ln in links:
            target = ln["uri"] or (f"page {ln['target_page']}" if ln["target_page"] else "-")
            print(f"page {ln['page']}: [{ln['kind']}] {target}")
        if not links:
            print("No links found.")
    return EXIT_OK


def cmd_extract_tables(a) -> int:
    from .extraction import extract_tables
    tables = extract_tables(a.pdf, a.pages, _pw(a), None, header=not a.no_header, **_table_kwargs(a))
    if a.json:
        _json([{"page": pg, "columns": [str(c) for c in df.columns], "rows": df.values.tolist(),
                **({"pages": df.attrs["pages"]} if "pages" in df.attrs else {})}
               for pg, df in tables])
        return EXIT_OK
    if not tables:
        print("No tables detected. Detection works best on ruled tables; try --borderless. "
              "Scanned PDFs need OCR first.")
        return EXIT_OK
    for k, (pg, df) in enumerate(tables, 1):
        print(f"--- table {k} (page {pg}, {len(df)} row(s) x {len(df.columns)} column(s)) ---")
        print(df.head(a.max_rows).to_string(index=False))
        if len(df) > a.max_rows:
            print(f"... {len(df) - a.max_rows} more row(s)")
    print("Save tables with 'pdf-toolkit convert excel' or 'pdf-toolkit convert csv'.")
    return EXIT_OK


def cmd_extract_metadata(a) -> int:
    from .extraction import extract_metadata
    md = extract_metadata(a.pdf, _pw(a))
    if a.json:
        _json(md)
    else:
        for k, v in md.items():
            print(f"{k}: {v if v is not None else '-'}")
    return EXIT_OK


def cmd_extract_toc(a) -> int:
    from .extraction import extract_toc
    toc = extract_toc(a.pdf, _pw(a))
    if a.json:
        _json(toc)
    else:
        for e in toc:
            print(f"{'  ' * (e['level'] - 1)}{e['title']} (page {e['page'] or '?'})")
        if not toc:
            print("No bookmarks (outline) in this PDF.")
    return EXIT_OK


def cmd_extract_annotations(a) -> int:
    from .extraction import extract_annotations
    items = extract_annotations(a.pdf, a.pages, _pw(a))
    if a.json:
        _json(items)
    else:
        for it in items:
            line = f"page {it['page']}: {it['type']}"
            if it["author"]:
                line += f" by {it['author']}"
            if it["content"]:
                line += f" - comment: {it['content']}"
            if it["highlighted_text"]:
                line += f" - marked text: {it['highlighted_text']!r}"
            print(line)
        if not items:
            print("No annotations found.")
    return EXIT_OK


def cmd_extract_words(a) -> int:
    from .extraction import extract_word_boxes
    words = extract_word_boxes(a.pdf, a.pages, _pw(a))
    if a.json:
        _json(words)
    else:
        for w in words:
            print(f"page {w['page']} ({w['x0']:.1f}, {w['y0']:.1f}, {w['x1']:.1f}, {w['y1']:.1f}) {w['text']}")
        print(f"{len(words)} word(s); coordinates are PDF points from the top-left corner.",
              file=sys.stderr)
    return EXIT_OK


def cmd_extract_blocks(a) -> int:
    from .extraction import extract_text_blocks
    blocks = extract_text_blocks(a.pdf, a.pages, _pw(a))
    if a.json:
        _json(blocks)
    else:
        for b in blocks:
            x0, y0, x1, y1 = b["bbox"]
            print(f"page {b['page']} ({x0:.1f}, {y0:.1f}, {x1:.1f}, {y1:.1f}):")
            print("  " + b["text"].replace("\n", "\n  "))
    return EXIT_OK


def cmd_extract_drawings(a) -> int:
    from .extraction import extract_drawings
    drawings = extract_drawings(a.pdf, a.pages, _pw(a))
    if a.json:
        _json(drawings)
    else:
        counts: dict[int, int] = {}
        for d in drawings:
            counts[d["page"]] = counts.get(d["page"], 0) + 1
        for pg, n in sorted(counts.items()):
            print(f"page {pg}: {n} vector shape(s)")
        if not drawings:
            print("No vector drawings found.")
        else:
            print("Use --json for the full shape details.")
    return EXIT_OK


# --------------------------------------------------------------------------- pages
def cmd_pages_extract(a) -> int:
    from .pages import extract_pages
    out = _save_pdf(a)
    print(f"Wrote {extract_pages(a.pdf, out, a.pages, _pw(a), a.overwrite)}")
    return EXIT_OK


def cmd_pages_remove(a) -> int:
    from .pages import remove_pages
    out = _save_pdf(a)
    print(f"Wrote {remove_pages(a.pdf, out, a.pages, _pw(a), a.overwrite)}")
    return EXIT_OK


def cmd_pages_blank(a) -> int:
    from .pages import add_blank_page
    out = _save_pdf(a)
    print(f"Wrote {add_blank_page(a.pdf, out, a.position, _pw(a), a.overwrite)}")
    return EXIT_OK


def cmd_pages_insert(a) -> int:
    from .pages import insert_pages
    out = _save_pdf(a, [a.pdf, a.other])
    other_pw = resolve_secret(a, "other_password", "password of the PDF being inserted")
    res = insert_pages(a.pdf, a.other, out, a.position, a.other_pages, _pw(a), other_pw, a.overwrite)
    print(f"Wrote {res}")
    return EXIT_OK


def cmd_pages_split(a) -> int:
    from .pages import split_pdf
    out = check_output_dir(a.output_dir)
    paths = split_pdf(a.pdf, out, a.every, a.ranges, _pw(a), a.overwrite)
    print(f"Wrote {len(paths)} file(s) to {out}")
    for p in paths:
        print(f"  {p}")
    return EXIT_OK


def cmd_pages_rotate(a) -> int:
    from .pages import rotate_pages
    out = _save_pdf(a)
    print(f"Wrote {rotate_pages(a.pdf, out, a.angle, a.pages, _pw(a), a.overwrite)}")
    return EXIT_OK


def cmd_pages_merge(a) -> int:
    from .pages import merge_pdfs
    if len(a.inputs) < 2:
        raise CLIError("merge needs at least two input PDFs (use 'pages extract' to copy one).")
    out = check_output_file(a.output, suffixes=PDF_SUFFIX, overwrite=a.overwrite, inputs=a.inputs)
    pw = _pw(a)
    passwords = {str(p): pw for p in a.inputs} if pw else None
    print(f"Wrote {merge_pdfs(a.inputs, out, passwords, a.overwrite)} ({len(a.inputs)} files merged)")
    return EXIT_OK


def cmd_pages_combine(a) -> int:
    from .pages import combine_pages
    files = [f for f, _ in a.selections]
    out = check_output_file(a.output, suffixes=PDF_SUFFIX, overwrite=a.overwrite, inputs=files)
    pw = _pw(a)
    passwords = {str(f): pw for f in files} if pw else None
    print(f"Wrote {combine_pages(a.selections, out, passwords, a.overwrite)}")
    return EXIT_OK


def cmd_pages_crop(a) -> int:
    from .pages import crop_pages
    out = _save_pdf(a)
    if a.box and not (a.box[2] > a.box[0] and a.box[3] > a.box[1]):
        raise CLIError("--box must be X0 Y0 X1 Y1 with X1 > X0 and Y1 > Y0.")
    res = crop_pages(a.pdf, out, margins=tuple(a.margins) if a.margins else None,
                     box=tuple(a.box) if a.box else None, pages=a.pages,
                     password=_pw(a), overwrite=a.overwrite)
    print(f"Wrote {res}")
    print("Note: cropping hides the outside area; the content is still in the file.")
    return EXIT_OK


# --------------------------------------------------------------------------- generate
def _load_json_object(path: Path, what: str) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise CLIError(f"Could not read {what} file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CLIError(f"{what} file {path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise CLIError(f"{what} file {path} must contain a JSON object.")
    return data


def cmd_generate_report(a) -> int:
    from .generation import generate_report
    out = check_output_file(a.output, suffixes=PDF_SUFFIX, overwrite=a.overwrite, inputs=[a.spec])
    spec = _load_json_object(a.spec, "report")
    if not isinstance(spec.get("title"), str) or not spec["title"].strip():
        raise CLIError("Report spec needs a non-empty text field \"title\".")
    sections = spec.get("sections")
    if not isinstance(sections, list) or not all(isinstance(s, dict) for s in sections):
        raise CLIError("Report spec needs \"sections\": a list of objects with heading/paragraphs/table/image.")
    for s in sections:  # image paths are relative to the spec file
        if s.get("image"):
            s["image"] = str(a.spec.parent / s["image"]) if not Path(s["image"]).is_absolute() else s["image"]
    res = generate_report(out, spec["title"], sections, author=spec.get("author"),
                          subtitle=spec.get("subtitle"), page_size=a.page_size, overwrite=a.overwrite)
    print(f"Wrote {res}")
    return EXIT_OK


def cmd_generate_invoice(a) -> int:
    from .generation import Invoice, LineItem, generate_invoice
    out = check_output_file(a.output, suffixes=PDF_SUFFIX, overwrite=a.overwrite, inputs=[a.spec])
    spec = _load_json_object(a.spec, "invoice")
    for key in ("number", "date", "seller", "buyer"):
        if not isinstance(spec.get(key), str) or not spec[key].strip():
            raise CLIError(f"Invoice spec needs a non-empty text field \"{key}\".")
    items = spec.get("items")
    if not isinstance(items, list) or not items:
        raise CLIError("Invoice spec needs \"items\": a non-empty list.")
    line_items = []
    for n, it in enumerate(items, 1):
        if not isinstance(it, dict) or not all(k in it for k in ("description", "quantity", "unit_price")):
            raise CLIError(f"Invoice item {n} needs description, quantity and unit_price.")
        try:
            Decimal(str(it["quantity"])), Decimal(str(it["unit_price"]))
        except InvalidOperation:
            raise CLIError(f"Invoice item {n}: quantity and unit_price must be numbers.") from None
        line_items.append(LineItem(str(it["description"]), it["quantity"], it["unit_price"]))
    try:
        Decimal(str(spec.get("tax_rate", 0)))
    except InvalidOperation:
        raise CLIError("Invoice \"tax_rate\" must be a number (percent, e.g. 10).") from None
    inv = Invoice(spec["number"], spec["date"], spec["seller"], spec["buyer"], line_items,
                  tax_rate=spec.get("tax_rate", 0), currency=str(spec.get("currency", "USD")),
                  notes=str(spec.get("notes", "")))
    print(f"Wrote {generate_invoice(out, inv, a.overwrite)} (total {inv.total} {inv.currency})")
    return EXIT_OK


def cmd_generate_watermark_text(a) -> int:
    from .generation import add_text_watermark
    out = _save_pdf(a)
    try:
        a.text.encode("latin-1")
    except UnicodeEncodeError:
        raise CLIError("Watermark text supports Latin-1 characters only (no emoji or non-Latin scripts).") from None
    res = add_text_watermark(a.pdf, out, a.text, a.pages, a.font_size, a.opacity, a.angle,
                             tuple(a.color), _pw(a), a.overwrite)
    print(f"Wrote {res}")
    return EXIT_OK


def cmd_generate_watermark_image(a) -> int:
    from .generation import add_image_watermark
    out = _save_pdf(a)
    res = add_image_watermark(a.pdf, out, a.image, a.pages, a.scale, a.opacity, a.position,
                              _pw(a), a.overwrite)
    print(f"Wrote {res}")
    return EXIT_OK


# --------------------------------------------------------------------------- convert
def cmd_convert_txt(a) -> int:
    from .conversion import pdf_to_txt
    out = check_output_file(a.output, suffixes=(".txt",), overwrite=a.overwrite, inputs=[a.pdf])
    print(f"Wrote {pdf_to_txt(a.pdf, out, a.pages, _pw(a), a.overwrite)}")
    return EXIT_OK


def cmd_convert_html(a) -> int:
    from .conversion import pdf_to_html
    out = check_output_file(a.output, suffixes=(".html", ".htm"), overwrite=a.overwrite, inputs=[a.pdf])
    print(f"Wrote {pdf_to_html(a.pdf, out, a.pages, a.layout, _pw(a), a.overwrite)}")
    return EXIT_OK


def cmd_convert_images(a) -> int:
    from .conversion import pdf_to_images
    out = check_output_dir(a.output_dir)
    paths = pdf_to_images(a.pdf, out, a.pages, a.dpi, a.format, _pw(a), a.overwrite)
    print(f"Wrote {len(paths)} image(s) to {out}")
    return EXIT_OK


def cmd_convert_docx(a) -> int:
    from .conversion import pdf_to_docx
    out = check_output_file(a.output, suffixes=(".docx",), overwrite=a.overwrite, inputs=[a.pdf])
    try:
        res = pdf_to_docx(a.pdf, out, a.pages, None, a.overwrite)
    except PDFEncryptedError:
        raise CLIError("This PDF is encrypted. Remove the password first with "
                       "'pdf-toolkit secure decrypt', then convert the decrypted copy.",
                       EXIT_FAILED) from None
    print(f"Wrote {res}")
    print("Note: DOCX conversion is best-effort; review the result (layout may differ).")
    return EXIT_OK


def cmd_convert_excel(a) -> int:
    from .conversion import pdf_tables_to_excel
    out = check_output_file(a.output, suffixes=(".xlsx",), overwrite=a.overwrite, inputs=[a.pdf])
    res = pdf_tables_to_excel(a.pdf, out, a.pages, _pw(a), None,
                              not a.no_header, a.overwrite, **_table_kwargs(a))
    print(f"Wrote {res} (one sheet per table, values kept as text)")
    return EXIT_OK


def cmd_convert_csv(a) -> int:
    from .conversion import pdf_tables_to_csv
    out = check_output_dir(a.output_dir)
    paths = pdf_tables_to_csv(a.pdf, out, a.pages, _pw(a), None,
                              not a.no_header, a.overwrite, **_table_kwargs(a))
    print(f"Wrote {len(paths)} CSV file(s) to {out}")
    return EXIT_OK


# --------------------------------------------------------------------------- secure
def cmd_secure_protect(a) -> int:
    from .security import protect_pdf
    out = _save_pdf(a)
    user_pw = resolve_secret(a, "user_password", "user (open) password", confirm=True)
    owner_pw = resolve_secret(a, "owner_password", "owner password", confirm=True)
    if not user_pw and not owner_pw:
        raise CLIError("Give a user password (needed to open the file), an owner password, or both: "
                       "--user-password-env/--ask-user-password and/or "
                       "--owner-password-env/--ask-owner-password.")
    if (a.no_print or a.no_copy or a.no_annotate) and (not owner_pw or owner_pw == user_pw):
        print("warning: without a different owner password, anyone who opens the file with the user "
              "password also gets full rights, so --no-print/--no-copy/--no-annotate have no effect "
              "for them. Add --owner-password-env or --ask-owner-password.", file=sys.stderr)
    res = protect_pdf(a.pdf, out, user_password=user_pw or "", owner_password=owner_pw,
                      allow_print=not a.no_print, allow_copy=not a.no_copy,
                      allow_modify=a.allow_modify, allow_annotate=not a.no_annotate,
                      password=_pw(a), overwrite=a.overwrite)
    print(f"Wrote {res} (AES-256)" + ("" if user_pw else "; anyone can open it, only permissions are set"))
    print(f"Note: {PERMISSION_WARNING}")
    return EXIT_OK


def cmd_secure_decrypt(a) -> int:
    from .security import decrypt_pdf
    out = _save_pdf(a)
    pw = _pw(a)
    if not pw:
        raise CLIError("A password is required: use --password-env VAR or --ask-password.")
    print(f"Wrote {decrypt_pdf(a.pdf, out, pw, a.overwrite)} (no password)")
    return EXIT_OK


def cmd_secure_permissions(a) -> int:
    from .security import get_permissions
    perms = get_permissions(a.pdf, _pw(a))
    if a.json:
        _json(perms)
    else:
        for k, v in perms.items():
            print(f"{k}: {'yes' if v else 'no'}")
        print(f"Note: {PERMISSION_WARNING}")
    return EXIT_OK


def cmd_secure_fields(a) -> int:
    from .security import list_form_fields
    fields = list_form_fields(a.pdf, _pw(a))
    if a.json:
        _json(fields)
    else:
        for f in fields:
            line = f"page {f['page']}: {f['name']} [{f['type']}] value={f['value']!r}"
            if f["choices"]:
                line += f" choices={f['choices']}"
            print(line)
        if not fields:
            print("No fillable (AcroForm) fields found. Flat and XFA forms are not supported.")
    return EXIT_OK


_TRUE, _FALSE = {"true", "yes", "on", "1", "checked"}, {"false", "no", "off", "0", "unchecked"}


def _parse_assignments(items: Sequence[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for item in items:
        name, eq, value = item.partition("=")
        if not eq or not name.strip():
            raise CLIError(f"--set expects NAME=VALUE, got {item!r}.")
        values[name.strip()] = value
    return values


def cmd_secure_fill(a) -> int:
    from .security import fill_form, list_form_fields
    out = _save_pdf(a)
    values: dict[str, Any] = {}
    if a.values_json:
        data = _load_json_object(a.values_json, "form values")
        values.update(data)
    values.update(_parse_assignments(a.set or []))
    if not values:
        raise CLIError("Nothing to fill: give --set NAME=VALUE (repeatable) and/or --values-json FILE. "
                       "List field names with 'pdf-toolkit secure fields'.")
    pw = _pw(a)
    types = {f["name"]: f["type"] for f in list_form_fields(a.pdf, pw)}
    for name, val in list(values.items()):  # check boxes / radio buttons need booleans
        if types.get(name) in ("CheckBox", "RadioButton") and not isinstance(val, bool):
            low = str(val).strip().lower()
            if low in _TRUE:
                values[name] = True
            elif low in _FALSE:
                values[name] = False
            else:
                raise CLIError(f"Field {name!r} is a {types[name]}: use true/false (got {val!r}).")
    print(f"Wrote {fill_form(a.pdf, out, values, a.flatten, pw, a.overwrite)}"
          f"{' (flattened: no longer editable)' if a.flatten else ''}")
    return EXIT_OK


def _size(n: int) -> str:
    return f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.2f} MB"


def cmd_secure_compress(a) -> int:
    from .security import compress_pdf
    out = _save_pdf(a)
    res = compress_pdf(a.pdf, out, None if a.lossless else a.image_dpi, a.image_quality,
                       _pw(a), a.overwrite)
    print(f"Wrote {res['output']}: {_size(res['original_bytes'])} -> {_size(res['new_bytes'])}"
          f" ({res['ratio']:.0%} of original)" if res["ratio"] is not None else f"Wrote {res['output']}")
    if res["new_bytes"] >= res["original_bytes"]:
        print("Note: this PDF did not get smaller (already optimised or mostly text).")
    return EXIT_OK


# --------------------------------------------------------------------------- ocr
def cmd_ocr_check(a) -> int:
    from .ocr import check_tesseract
    print(f"Tesseract {check_tesseract(a.lang)} is available with language data for {a.lang!r}.")
    return EXIT_OK


def cmd_ocr_text(a) -> int:
    from .ocr import ocr_pdf
    out = check_output_file(a.output, overwrite=a.overwrite, inputs=[a.pdf]) if a.output else None
    result = ocr_pdf(a.pdf, a.pages, a.lang, a.dpi, not a.no_preprocess, a.psm, _pw(a))
    text = "\n\n".join(f"=== Page {n} ===\n{t}" if a.page_headers else t for n, t in result.items())
    if out:
        out.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {out}")
    else:
        print(text)
    print("Note: OCR output can contain mistakes; check important values.", file=sys.stderr)
    return EXIT_OK


def cmd_ocr_searchable(a) -> int:
    from .ocr import ocr_to_searchable_pdf
    out = _save_pdf(a)
    res = ocr_to_searchable_pdf(a.pdf, out, a.pages, a.lang, a.dpi, not a.no_preprocess,
                                _pw(a), a.overwrite)
    print(f"Wrote {res} (page images with a hidden text layer)")
    return EXIT_OK


# --------------------------------------------------------------------------- intelligence
def _cmd_intel(a, func_name: str, label: str) -> int:
    from . import intelligence
    result = getattr(intelligence, func_name)(a.pdf, _pw(a), not a.no_ocr, not a.month_first)
    if a.output:
        out = check_output_file(a.output, suffixes=(".json",), overwrite=a.overwrite, inputs=[a.pdf])
        out.write_text(json.dumps(result, indent=2, ensure_ascii=False, default=str) + "\n",
                       encoding="utf-8")
        print(f"Wrote {out}")
    else:
        _json(result)
    print(f"Note: {label} fields come from simple rules (source: {result['source']}); "
          "missing fields are null. Check every value.", file=sys.stderr)
    return EXIT_OK


def cmd_intel_invoice(a) -> int:
    return _cmd_intel(a, "extract_invoice_from_pdf", "invoice")


def cmd_intel_receipt(a) -> int:
    return _cmd_intel(a, "extract_receipt_from_pdf", "receipt")



# --------------------------------------------------------------------------- rag (optional)
def _unit_range(value: str) -> float:
    try:
        v = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from None
    if not -1.0 <= v <= 1.0:
        raise argparse.ArgumentTypeError("must be between -1 and 1")
    return v


def _ollama_embedder(model, url, timeout):
    from .rag import OllamaEmbedder
    return OllamaEmbedder(model, url, timeout)


def cmd_rag_index(a) -> int:
    from .rag import build_index
    d = Path(a.index_dir)
    if d.exists() and not d.is_dir():
        raise CLIError(f"Index location {d} exists but is a file.")
    _check_location(d)
    exists = d.is_dir() and any(d.iterdir())
    if exists and not (a.append or a.overwrite):
        raise CLIError(f"Index folder {d} already exists. Add --append to add PDFs to it, "
                       "--overwrite to replace it, or choose a new folder.")
    embedder = _ollama_embedder(a.embed_model, a.ollama_url, a.timeout)
    if not a.json:
        print(f"Embedding with local Ollama model {embedder.model!r} at {embedder.client.base_url} "
              "(nothing leaves this computer).", file=sys.stderr)
    report = build_index(a.pdfs, d, embedder=embedder, chunk_size=a.chunk_size, overlap=a.overlap,
                         overwrite=a.overwrite, append=a.append, password=_pw(a), backend=a.store)
    if a.json:
        _json(report.to_dict())
        return EXIT_OK
    print(f"Indexed {len(report.added_sources)} PDF(s), {report.chunks_added} chunk(s) "
          f"({report.total_chunks} in the index, {report.backend} store): {report.index_dir}")
    if report.replaced_existing:
        print("Replaced the previous index in that folder (--overwrite).")
    for s in report.skipped_sources:
        print(f"Skipped (already indexed, same content): {s}")
    for s, pages in report.empty_pages.items():
        print(f"warning: {s}: no text on page(s) {', '.join(map(str, pages))}; scanned pages "
              "need OCR first (pdf-toolkit ocr searchable).", file=sys.stderr)
    print("Note: the index holds the text of your documents. Keep it out of source control "
          "and share it only as you would the PDFs.", file=sys.stderr)
    return EXIT_OK


def cmd_rag_ask(a) -> int:
    from .rag import OllamaLLM, RAGIndex
    embedder = _ollama_embedder(a.embed_model, a.ollama_url, a.timeout) if a.embed_model else None
    index = RAGIndex.load(a.index_dir, embedder, base_url=a.ollama_url, timeout=a.timeout)
    try:
        if a.retrieve_only:
            hits = index.retrieve(a.question, a.top_k)
            if a.json:
                _json({"question": a.question, "retrieved": [
                    {"source": r.chunk.source, "page": r.chunk.page, "score": r.score, "text": r.chunk.text}
                    for r in hits]})
                return EXIT_OK
            for n, r in enumerate(hits, 1):
                snippet = r.chunk.text if len(r.chunk.text) <= 200 else r.chunk.text[:197] + "..."
                print(f"[{n}] {r.chunk.source}, page {r.chunk.page} (score {r.score:.2f}): {snippet}")
            print("Retrieval only: no answer was generated.", file=sys.stderr)
            return EXIT_OK
        llm = OllamaLLM(a.chat_model, a.ollama_url, a.timeout)
        if not a.json:
            print(f"Using local Ollama model {llm.model!r} at {llm.client.base_url} "
                  "(nothing leaves this computer).", file=sys.stderr)
        result = index.ask(a.question, llm, top_k=a.top_k, min_score=a.min_score)
    finally:
        index.close()
    if a.json:
        _json(result.to_dict())
        return EXIT_OK
    print(result.answer)
    if result.supported:
        print("\nSources:")
        for c in result.citations:
            snippet = c.excerpt if len(c.excerpt) <= 160 else c.excerpt[:157] + "..."
            print(f"  [{c.number}] {c.source}, page {c.page} (score {c.score:.2f}): {snippet}")
    else:
        print(f"({result.reason})")
        for r in result.retrieved[:3]:
            print(f"  closest, NOT used as support: {r.chunk.source}, page {r.chunk.page} "
                  f"(score {r.score:.2f})")
    for w in result.warnings:
        print(f"warning: {w}", file=sys.stderr)
    print("Note: a local model wrote this from the retrieved passages and can still misstate them. "
          "Check the cited pages.", file=sys.stderr)
    return EXIT_OK


def cmd_rag_info(a) -> int:
    from .rag import open_store
    store = open_store(a.index_dir)
    try:
        info = {"index_dir": str(a.index_dir), "backend": store.backend, "chunks": len(store),
                "embedder": store.embedder_spec, "settings": store.settings, "sources": store.sources}
    finally:
        store.close()
    if a.json:
        _json(info)
    else:
        print(f"Index {a.index_dir}: {info['chunks']} chunk(s), {info['backend']} store, "
              f"embedder {info['embedder']}, settings {info['settings']}")
        for name in info["sources"]:
            print(f"  {name}")
    return EXIT_OK


# --------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="PDF Toolkit: extract, edit, generate, convert, secure and OCR PDF files.\n"
                    "Usage pattern: pdf-toolkit <group> <command> [arguments]. "
                    "Add --help after any group or command for details.",
        epilog=NOTES)
    parser.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    parser.add_argument("--debug", action="store_true", help="show a full traceback on unexpected errors")
    groups = parser.add_subparsers(dest="group", title="groups", metavar="<group>", required=True)

    def group(name: str, summary: str, note: str = ""):
        gp = groups.add_parser(name, help=summary, description=summary + ("\n\n" + note if note else ""),
                               formatter_class=argparse.RawDescriptionHelpFormatter)
        return gp.add_subparsers(dest="command", title="commands", metavar="<command>", required=True)

    # ---- extract
    ex = group("extract", "Read content out of a PDF (prints to the screen; nothing is modified)")
    p = _cmd(ex, "text", cmd_extract_text, "print the text of the document or selected pages",
             "  pdf-toolkit extract text report.pdf --pages 1-3 --page-headers")
    _in(p); _pages(p); add_secret(p, "password", "PDF password")
    p.add_argument("--page-headers", action="store_true", help="print '=== Page N ===' before each page")
    p = _cmd(ex, "images", cmd_extract_images, "save embedded images to a folder",
             "  pdf-toolkit extract images report.pdf -o out/images --min-size 50")
    _in(p); _pages(p); add_secret(p, "password", "PDF password")
    p.add_argument("--output-dir", "-o", dest="output_dir", type=Path, required=True, metavar="DIR",
                   help="folder for the images (created if needed; existing files are not replaced)")
    p.add_argument("--min-size", type=bounded_int(1), default=1, metavar="PX",
                   help="skip images smaller than PX pixels on either side (default 1)")
    p = _cmd(ex, "links", cmd_extract_links, "list hyperlinks (or just unique URLs with --urls)",
             "  pdf-toolkit extract links report.pdf --urls")
    _in(p); _pages(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p.add_argument("--urls", action="store_true", help="list unique URLs (links plus URL-like text) only")
    p = _cmd(ex, "tables", cmd_extract_tables, "preview detected tables (save them with 'convert excel/csv')",
             "  pdf-toolkit extract tables invoice.pdf --pages 1\n"
             "  pdf-toolkit extract tables notes.pdf --borderless --json")
    _in(p); _pages(p); add_secret(p, "password", "PDF password"); _table_opts(p); _json_flag(p)
    p.add_argument("--max-rows", type=bounded_int(1), default=10, metavar="N",
                   help="rows to show per table in the preview (default 10)")
    p = _cmd(ex, "metadata", cmd_extract_metadata, "show title, author, subject, page count and more",
             "  pdf-toolkit extract metadata report.pdf --json")
    _in(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p = _cmd(ex, "toc", cmd_extract_toc, "show bookmarks (the PDF outline)", "  pdf-toolkit extract toc book.pdf")
    _in(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p = _cmd(ex, "annotations", cmd_extract_annotations, "list comments and highlights with the marked text",
             "  pdf-toolkit extract annotations reviewed.pdf")
    _in(p); _pages(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p = _cmd(ex, "words", cmd_extract_words, "list words with their coordinates (PDF points, top-left origin)",
             "  pdf-toolkit extract words form.pdf --pages 1 --json")
    _in(p); _pages(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p = _cmd(ex, "blocks", cmd_extract_blocks, "list text blocks with bounding boxes",
             "  pdf-toolkit extract blocks report.pdf --pages 1")
    _in(p); _pages(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p = _cmd(ex, "drawings", cmd_extract_drawings, "summarise vector shapes (lines, rectangles, curves)",
             "  pdf-toolkit extract drawings chart.pdf --json")
    _in(p); _pages(p); add_secret(p, "password", "PDF password"); _json_flag(p)

    # ---- pages
    pg = group("pages", "Edit pages: extract, remove, add, insert, split, rotate, merge, combine, crop",
               "Each command writes a new file; the input is never changed.")
    p = _cmd(pg, "extract", cmd_pages_extract, "copy chosen pages (in the order given) into a new PDF",
             "  pdf-toolkit pages extract in.pdf out.pdf --pages 1,3-4\n"
             "  pdf-toolkit pages extract in.pdf reversed.pdf --pages 3,2,1")
    _in(p); _out(p); _pages(p, "pages to keep, e.g. '1,3-4'", required=True); add_secret(p, "password", "PDF password")
    p = _cmd(pg, "remove", cmd_pages_remove, "write a copy without the chosen pages",
             "  pdf-toolkit pages remove in.pdf out.pdf --pages 2")
    _in(p); _out(p); _pages(p, "pages to delete, e.g. '2' or '5-'", required=True); add_secret(p, "password", "PDF password")
    p = _cmd(pg, "blank", cmd_pages_blank, "insert a blank page (default: at the end)",
             "  pdf-toolkit pages blank in.pdf out.pdf --position 1")
    _in(p); _out(p); add_secret(p, "password", "PDF password")
    p.add_argument("--position", type=bounded_int(1), metavar="N",
                   help="1-based position of the new page (1 = before the first page)")
    p = _cmd(pg, "insert", cmd_pages_insert, "insert pages of a second PDF into the first",
             "  pdf-toolkit pages insert main.pdf extra.pdf out.pdf --position 2 --other-pages 1-2")
    _in(p); _in(p, "other", "PDF whose pages are inserted", "OTHER.pdf"); _out(p)
    p.add_argument("--position", type=bounded_int(1), metavar="N",
                   help="insert before this page of INPUT (default: at the end)")
    p.add_argument("--other-pages", type=page_spec, metavar="PAGES", help="pages of OTHER to insert (default: all)")
    add_secret(p, "password", "password of INPUT.pdf"); add_secret(p, "other_password", "password of OTHER.pdf", "other-password")
    p = _cmd(pg, "split", cmd_pages_split, "split into several PDFs (one per page, every N pages, or by ranges)",
             "  pdf-toolkit pages split book.pdf -o out/parts --every 10\n"
             "  pdf-toolkit pages split book.pdf -o out/parts --ranges 1-3 4-9 10-")
    _in(p); _outdir(p, help="folder for <name>_part01.pdf, ... (created if needed)"); add_secret(p, "password", "PDF password")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--every", type=bounded_int(1), metavar="N", help="start a new file every N pages")
    g.add_argument("--ranges", nargs="+", type=page_spec, metavar="RANGE", help="one output file per range, e.g. 1-3 4-9")
    p = _cmd(pg, "rotate", cmd_pages_rotate, "rotate pages clockwise",
             "  pdf-toolkit pages rotate scan.pdf fixed.pdf --angle 90 --pages 2,4")
    _in(p); _out(p); _pages(p); add_secret(p, "password", "PDF password")
    p.add_argument("--angle", type=int, choices=[90, 180, 270, -90], required=True,
                   help="clockwise degrees: 90, 180, 270 (or -90 for counter-clockwise)")
    p = _cmd(pg, "merge", cmd_pages_merge, "join whole PDFs in the order given (at least two)",
             "  pdf-toolkit pages merge a.pdf b.pdf c.pdf -o merged.pdf")
    p.add_argument("inputs", nargs="+", type=existing_file, metavar="INPUT.pdf", help="PDFs to join, in order")
    p.add_argument("--output", "-o", type=Path, required=True, metavar="OUTPUT.pdf", help="merged PDF to create")
    _overwrite(p); add_secret(p, "password", "password used for every encrypted input")
    p = _cmd(pg, "combine", cmd_pages_combine, "build one PDF from chosen pages of several PDFs (FILE[:PAGES])",
             "  pdf-toolkit pages combine a.pdf:1-2 b.pdf:5 c.pdf -o mix.pdf\n"
             "  (a file without :PAGES contributes all its pages)")
    p.add_argument("selections", nargs="+", type=file_with_pages, metavar="FILE[:PAGES]",
                   help="a PDF, optionally followed by :PAGES such as :1-3,7")
    p.add_argument("--output", "-o", type=Path, required=True, metavar="OUTPUT.pdf", help="combined PDF to create")
    _overwrite(p); add_secret(p, "password", "password used for every encrypted input")
    p = _cmd(pg, "crop", cmd_pages_crop, "crop pages by margins or to a box (points; 72 pt = 1 inch)",
             "  pdf-toolkit pages crop in.pdf out.pdf --margins 36 36 36 36\n"
             "  pdf-toolkit pages crop in.pdf out.pdf --box 50 50 500 700 --pages 1-2",
             "Crop pages by margins or to a box. Units are PDF points (72 pt = 1 inch).\n"
             "The outside area is hidden, NOT removed: it can be recovered from the file.")
    _in(p); _out(p); _pages(p); add_secret(p, "password", "PDF password")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--margins", nargs=4, type=nonneg_float, metavar=("LEFT", "BOTTOM", "RIGHT", "TOP"),
                   help="trim this much from each edge")
    g.add_argument("--box", nargs=4, type=float, metavar=("X0", "Y0", "X1", "Y1"),
                   help="keep this rectangle (origin at the bottom-left of the page)")

    # ---- generate
    gen = group("generate", "Create PDFs (reports, invoices) and add watermarks",
                "Reports and invoices are described in a small JSON file; see the README for the format.")
    p = _cmd(gen, "report", cmd_generate_report, "build a multi-section report from a JSON spec",
             "  pdf-toolkit generate report examples/report.json report.pdf --page-size letter")
    p.add_argument("spec", type=existing_file, metavar="SPEC.json",
                   help='JSON with "title", optional "subtitle"/"author", and "sections" (heading, paragraphs, table, image)')
    _out(p); p.add_argument("--page-size", choices=["A4", "letter"], default="A4", help="page size (default A4)")
    p = _cmd(gen, "invoice", cmd_generate_invoice, "build an invoice from a JSON spec",
             "  pdf-toolkit generate invoice examples/invoice.json invoice.pdf")
    p.add_argument("spec", type=existing_file, metavar="SPEC.json",
                   help='JSON with number, date, seller, buyer, items[{description, quantity, unit_price}], optional tax_rate/currency/notes')
    _out(p)
    p = _cmd(gen, "watermark-text", cmd_generate_watermark_text, "stamp diagonal text on pages (Latin-1 characters only)",
             "  pdf-toolkit generate watermark-text in.pdf out.pdf --text DRAFT --opacity 0.2")
    _in(p); _out(p); _pages(p); add_secret(p, "password", "PDF password")
    p.add_argument("--text", required=True, help="watermark text")
    p.add_argument("--font-size", type=bounded_int(6, 400), default=60, metavar="PT", help="font size (default 60)")
    p.add_argument("--opacity", type=unit_float(False), default=0.25, help="0-1 (default 0.25)")
    p.add_argument("--angle", type=float, default=45, help="rotation in degrees (default 45)")
    p.add_argument("--color", nargs=3, type=unit_float(), default=[0.5, 0.5, 0.5], metavar=("R", "G", "B"),
                   help="colour as three 0-1 values (default 0.5 0.5 0.5 = grey)")
    p = _cmd(gen, "watermark-image", cmd_generate_watermark_image, "stamp a PNG/JPEG image on pages",
             "  pdf-toolkit generate watermark-image in.pdf out.pdf --image logo.png --position bottom-right")
    _in(p); _out(p); _pages(p); add_secret(p, "password", "PDF password")
    p.add_argument("--image", type=existing_file, required=True, metavar="FILE", help="PNG or JPEG image")
    p.add_argument("--scale", type=unit_float(False), default=0.4, help="image width as a fraction of the page width (default 0.4)")
    p.add_argument("--opacity", type=unit_float(False), default=0.3, help="0-1 (default 0.3)")
    p.add_argument("--position", choices=["center", "top-left", "top-right", "bottom-left", "bottom-right"],
                   default="center", help="where to place it (default center)")

    # ---- convert
    cv = group("convert", "Convert a PDF to text, HTML, images, Word, Excel or CSV")
    p = _cmd(cv, "txt", cmd_convert_txt, "write the text to a .txt file",
             "  pdf-toolkit convert txt in.pdf out.txt --pages 1-5")
    _in(p); p.add_argument("output", type=Path, metavar="OUTPUT.txt", help="text file to create"); _overwrite(p)
    _pages(p); add_secret(p, "password", "PDF password")
    p = _cmd(cv, "html", cmd_convert_html, "write an HTML file (not a pixel-perfect copy)",
             "  pdf-toolkit convert html in.pdf out.html --layout absolute")
    _in(p); p.add_argument("output", type=Path, metavar="OUTPUT.html", help="HTML file to create"); _overwrite(p)
    _pages(p); add_secret(p, "password", "PDF password")
    p.add_argument("--layout", choices=["flow", "absolute"], default="flow",
                   help="flow = reflowable text (default); absolute = positioned text, closer to the page")
    p = _cmd(cv, "images", cmd_convert_images, "render pages to PNG/JPEG images",
             "  pdf-toolkit convert images in.pdf -o out/pages --dpi 200 --format jpg")
    _in(p); _outdir(p, help="folder for <name>_pageN.<format> (created if needed)"); _pages(p)
    add_secret(p, "password", "PDF password")
    p.add_argument("--dpi", type=bounded_int(10, 1200), default=150, help="resolution (default 150)")
    p.add_argument("--format", choices=["png", "jpg", "jpeg"], default="png", help="image format (default png)")
    p = _cmd(cv, "docx", cmd_convert_docx, "convert to Word (best-effort; review the result)",
             "  pdf-toolkit convert docx in.pdf out.docx --pages 1-3",
             "Convert to Word with pdf2docx. Best-effort: multi-column pages, complex tables,\n"
             "unusual fonts and scanned pages may convert poorly. Encrypted PDFs must be\n"
             "decrypted first ('pdf-toolkit secure decrypt').")
    _in(p); p.add_argument("output", type=Path, metavar="OUTPUT.docx", help="Word file to create"); _overwrite(p); _pages(p)
    p = _cmd(cv, "excel", cmd_convert_excel, "save detected tables to an .xlsx file (one sheet per table)",
             "  pdf-toolkit convert excel invoice.pdf tables.xlsx")
    _in(p); p.add_argument("output", type=Path, metavar="OUTPUT.xlsx", help="Excel file to create"); _overwrite(p)
    _pages(p); add_secret(p, "password", "PDF password"); _table_opts(p)
    p = _cmd(cv, "csv", cmd_convert_csv, "save detected tables as CSV files (one per table)",
             "  pdf-toolkit convert csv invoice.pdf -o out/tables")
    _in(p); _outdir(p, help="folder for <name>_pN_tM.csv files (created if needed)"); _pages(p)
    add_secret(p, "password", "PDF password"); _table_opts(p)

    # ---- secure
    sec = group("secure", "Passwords, permissions, forms and compression",
                "Encryption copy/print/modify restrictions may not be enforced by all PDF readers;\n"
                "only the user (open) password reliably prevents reading the file.")
    p = _cmd(sec, "protect", cmd_secure_protect, "encrypt with AES-256 (passwords and permission flags)",
             "  pdf-toolkit secure protect in.pdf locked.pdf --ask-user-password\n"
             "  pdf-toolkit secure protect in.pdf locked.pdf --user-password-env PDF_PW --no-copy --no-print",
             "Encrypt with AES-256. A user password is needed to open the file; the owner\n"
             "password unlocks full rights. Copy/print/modify restrictions may not be enforced\n"
             "by all PDF readers.")
    _in(p); _out(p)
    add_secret(p, "user_password", "user (open) password", "user-password")
    add_secret(p, "owner_password", "owner password", "owner-password")
    add_secret(p, "password", "password of INPUT.pdf if it is already encrypted")
    p.add_argument("--no-print", action="store_true", help="do not allow printing")
    p.add_argument("--no-copy", action="store_true", help="do not allow copying text/images")
    p.add_argument("--allow-modify", action="store_true", help="allow editing (default: not allowed)")
    p.add_argument("--no-annotate", action="store_true", help="do not allow comments/annotations")
    p = _cmd(sec, "decrypt", cmd_secure_decrypt, "write an unencrypted copy (you must know the password)",
             "  pdf-toolkit secure decrypt locked.pdf open.pdf --password-env PDF_PW")
    _in(p); _out(p); add_secret(p, "password", "PDF password")
    p = _cmd(sec, "permissions", cmd_secure_permissions, "show whether printing, copying, editing are allowed",
             "  pdf-toolkit secure permissions locked.pdf --ask-password")
    _in(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p = _cmd(sec, "fields", cmd_secure_fields, "list fillable form fields (AcroForm only)",
             "  pdf-toolkit secure fields form.pdf")
    _in(p); add_secret(p, "password", "PDF password"); _json_flag(p)
    p = _cmd(sec, "fill", cmd_secure_fill, "fill form fields by name (AcroForm only; no XFA or flat forms)",
             "  pdf-toolkit secure fill form.pdf filled.pdf --set full_name=\"Ada Lovelace\" --set agree=true\n"
             "  pdf-toolkit secure fill form.pdf filled.pdf --values-json values.json --flatten")
    _in(p); _out(p); add_secret(p, "password", "PDF password")
    p.add_argument("--set", action="append", metavar="NAME=VALUE",
                   help="field value (repeatable); check boxes take true/false")
    p.add_argument("--values-json", type=existing_file, metavar="FILE", help='JSON object {"field": "value", ...}')
    p.add_argument("--flatten", action="store_true", help="make the filled values permanent (no longer editable)")
    p = _cmd(sec, "compress", cmd_secure_compress, "write a smaller copy (downsamples large images unless --lossless)",
             "  pdf-toolkit secure compress big.pdf small.pdf --image-dpi 100\n"
             "  pdf-toolkit secure compress big.pdf small.pdf --lossless")
    _in(p); _out(p); add_secret(p, "password", "PDF password")
    p.add_argument("--image-dpi", type=bounded_int(30, 600), default=120, metavar="DPI",
                   help="downsample images above this resolution (lossy; default 120)")
    p.add_argument("--image-quality", type=bounded_int(1, 100), default=70, metavar="Q", help="JPEG quality 1-100 (default 70)")
    p.add_argument("--lossless", action="store_true", help="only remove unused data; keep images unchanged")

    # ---- ocr
    oc = group("ocr", "OCR for scanned PDFs (printed text only)",
               "Requires the Tesseract program and language data, installed separately from\n"
               "Python (see docs/environment-setup.md). Printed text only: handwriting is NOT\n"
               "supported and will not be read reliably. Always check the results.")

    def ocr_opts(p):
        p.add_argument("--lang", default="eng", help="Tesseract language code(s), e.g. eng or eng+deu (default eng)")
        p.add_argument("--dpi", type=bounded_int(72, 600), default=300, help="render resolution (default 300)")
        p.add_argument("--no-preprocess", action="store_true", help="skip clean-up (deskew, denoise, threshold)")
        _pages(p); add_secret(p, "password", "PDF password")
    p = _cmd(oc, "check", cmd_ocr_check, "check that Tesseract and the language data are installed",
             "  pdf-toolkit ocr check --lang eng")
    p.add_argument("--lang", default="eng", help="language code(s) to look for (default eng)")
    p = _cmd(oc, "text", cmd_ocr_text, "recognise text and print it (or save with -o)",
             "  pdf-toolkit ocr text scan.pdf --pages 1-2\n"
             "  pdf-toolkit ocr text scan.pdf -o scan.txt --lang eng")
    _in(p); ocr_opts(p)
    p.add_argument("--output", "-o", type=Path, metavar="OUTPUT.txt", help="save the text to this file instead of printing")
    _overwrite(p)
    p.add_argument("--psm", type=bounded_int(0, 13), default=3, help="Tesseract page segmentation mode (default 3)")
    p.add_argument("--page-headers", action="store_true", help="add '=== Page N ===' headings")
    p = _cmd(oc, "searchable", cmd_ocr_searchable, "make a searchable PDF (page images + hidden text layer)",
             "  pdf-toolkit ocr searchable scan.pdf searchable.pdf")
    _in(p); _out(p); ocr_opts(p)

    # ---- intelligence
    it = group("intelligence", "Pull fields out of invoices and receipts (simple rules, no AI model)",
               "Results come from keyword and pattern rules. Missing fields are reported as null,\n"
               "and every value should be checked. Scanned files fall back to OCR (needs Tesseract).")

    def intel_opts(p):
        _in(p); add_secret(p, "password", "PDF password")
        p.add_argument("--no-ocr", action="store_true", help="fail instead of using OCR when there is no text layer")
        p.add_argument("--month-first", action="store_true", help="read ambiguous dates as MM/DD (default DD/MM)")
        p.add_argument("--output", "-o", type=Path, metavar="OUTPUT.json", help="save the JSON here instead of printing it")
        _overwrite(p)
    p = _cmd(it, "invoice", cmd_intel_invoice, "extract invoice number, dates, vendor and amounts as JSON",
             "  pdf-toolkit intelligence invoice inv.pdf\n  pdf-toolkit intelligence invoice inv.pdf -o inv.json")
    intel_opts(p)
    p = _cmd(it, "receipt", cmd_intel_receipt, "extract merchant, date, totals and payment method as JSON",
             "  pdf-toolkit intelligence receipt receipt.pdf --month-first")
    intel_opts(p)

    # ---- rag (optional)
    rg = group("rag", "Optional: ask questions about PDFs, with page citations",
               "Needs the optional packages in requirements-rag.txt (ChromaDB) and a local Ollama\n"
               "install with an embedding model and a chat model pulled (see docs/rag-guide.md).\n"
               "Pipeline: PDF text per page -> chunks -> semantic embeddings (Ollama) -> persistent\n"
               "Chroma vector index -> retrieve the passages closest in meaning to the question ->\n"
               "a local Ollama model writes an answer from those passages only, and the command\n"
               "cites the PDF and page. When the passages do not support an answer it says so.\n"
               "Everything runs on this computer; Ollama must be at a localhost address.\n"
               "Settings can also come from PDF_TOOLKIT_OLLAMA_URL, PDF_TOOLKIT_EMBED_MODEL and\n"
               "PDF_TOOLKIT_CHAT_MODEL.")

    def ollama_opts(p, chat: bool = False) -> None:
        from .rag.ollama import DEFAULT_CHAT_MODEL, DEFAULT_EMBED_MODEL, DEFAULT_OLLAMA_URL
        if chat:
            p.add_argument("--embed-model", default=None, metavar="NAME",
                           help="Ollama embedding model for the question (default: the model the index was built with)")
            p.add_argument("--chat-model", default=None, metavar="NAME",
                           help=f"Ollama model that writes the answer (default: $PDF_TOOLKIT_CHAT_MODEL or {DEFAULT_CHAT_MODEL})")
        else:
            p.add_argument("--embed-model", default=None, metavar="NAME",
                           help=f"Ollama embedding model (default: $PDF_TOOLKIT_EMBED_MODEL or {DEFAULT_EMBED_MODEL})")
        p.add_argument("--ollama-url", default=None, metavar="URL",
                       help=f"Ollama server; only localhost/127.0.0.1/[::1] are accepted (default: $PDF_TOOLKIT_OLLAMA_URL or {DEFAULT_OLLAMA_URL})")
        p.add_argument("--timeout", type=nonneg_float, default=120.0, help="seconds to wait for Ollama (default 120)")

    p = _cmd(rg, "index", cmd_rag_index, "embed PDFs with a local model into a persistent vector index",
             "  pdf-toolkit rag index my-index report.pdf notes.pdf\n"
             "  pdf-toolkit rag index my-index more.pdf --append\n"
             "  pdf-toolkit rag index my-index report.pdf --chunk-size 600 --overlap 100 --overwrite\n"
             "  pdf-toolkit rag index my-index report.pdf --embed-model mxbai-embed-large")
    p.add_argument("index_dir", type=Path, metavar="INDEX_DIR", help="folder for the index (must be new unless --append/--overwrite)")
    p.add_argument("pdfs", type=existing_file, nargs="+", metavar="INPUT.pdf", help="PDF files to index")
    p.add_argument("--chunk-size", type=bounded_int(50, 20000), default=800, help="characters per chunk (default 800)")
    p.add_argument("--overlap", type=bounded_int(0, 19999), default=150, help="characters shared by neighbouring chunks (default 150)")
    p.add_argument("--append", action="store_true", help="add PDFs to an existing index (same embedding model; identical files are skipped)")
    p.add_argument("--overwrite", action="store_true", help="replace an existing index folder (only a folder that holds an index)")
    p.add_argument("--store", choices=("chroma", "numpy"), default="chroma",
                   help="vector store: chroma = local Chroma database (default); numpy = small built-in store, exact search, no ChromaDB needed")
    ollama_opts(p)
    add_secret(p, "password", "PDF password")
    _json_flag(p)
    p = _cmd(rg, "ask", cmd_rag_ask, "answer a question from an index using a local LLM, with page citations",
             "  pdf-toolkit rag ask my-index \"What is the notice period?\"\n"
             "  pdf-toolkit rag ask my-index \"Who signed?\" --top-k 6 --chat-model qwen2.5:3b --json\n"
             "  pdf-toolkit rag ask my-index \"refund timing\" --retrieve-only")
    p.add_argument("index_dir", type=Path, metavar="INDEX_DIR", help="index folder made by 'rag index'")
    p.add_argument("question", metavar="QUESTION", help="your question (in quotes)")
    p.add_argument("--top-k", type=bounded_int(1, 50), default=4, help="passages to retrieve (default 4)")
    p.add_argument("--min-score", type=_unit_range, default=0.30,
                   help="minimum cosine similarity for a passage to be sent to the model (default 0.30; scores depend on the embedding model, so tune it)")
    p.add_argument("--retrieve-only", action="store_true", help="only show the retrieved passages and scores; do not call the chat model")
    ollama_opts(p, chat=True)
    _json_flag(p)
    p = _cmd(rg, "info", cmd_rag_info, "show an index's store, embedding model, settings and files",
             "  pdf-toolkit rag info my-index")
    p.add_argument("index_dir", type=Path, metavar="INDEX_DIR", help="index folder")
    _json_flag(p)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return the exit code (does not call ``sys.exit``)."""
    _SECRETS.clear()
    for stream in (sys.stdout, sys.stderr):  # never crash on characters the console cannot show
        try:
            stream.reconfigure(errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else (EXIT_OK if exc.code is None else EXIT_USAGE)
    try:
        return args.func(args)
    except CLIError as exc:
        print(f"error: {_scrub(str(exc))}", file=sys.stderr)
        return exc.code
    except PDFToolkitError as exc:
        print(f"error: {_scrub(str(exc))}", file=sys.stderr)
        return EXIT_FAILED
    except ImportError as exc:
        hint = "requirements-rag.txt" if args.group == "rag" else "requirements.txt"
        print(f"error: a required package is missing ({exc.name or exc}). "
              f"Install the dependencies: pip install -r {hint}", file=sys.stderr)
        return EXIT_FAILED
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:  # last resort: stay readable, never leak a password
        if args.debug:
            raise
        print(f"error: {type(exc).__name__}: {_scrub(str(exc))} (re-run with --debug for details)",
              file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
