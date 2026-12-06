"""Borderless table detection (word-position engine) and continued-table joining."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle

from pdf_toolkit.extraction import extract_tables

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "test_cli"))

STY = getSampleStyleSheet()["BodyText"]
LOREM = ("Risk is measured regularly and documented, including negative residual risk that "
         "can mitigate uncertainty and enhance the integrity of the decision process. ")


def _build(path, flow):
    SimpleDocTemplate(str(path)).build(flow)
    return path


def _para(t):
    return Paragraph(t, STY)


def _two_col(rows, rules=False, repeat=0):
    t = Table([[_para(c) for c in r] for r in rows], colWidths=[130, 300], repeatRows=repeat)
    if rules:
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.7, colors.black),
                               ("LINEABOVE", (0, 0), (-1, 0), 0.7, colors.black),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    else:
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


# ----------------------------------------------------------------- ruled results untouched
def test_ruled_default_result_unchanged_by_new_options(table_pdf):
    base = extract_tables(table_pdf)
    assert extract_tables(table_pdf, borderless=False, merge_continued=False)[0][1].equals(base[0][1])
    (_, df), = base
    assert list(df.columns) == ["Item", "Qty", "Price"] and df.values.tolist() == [["Apple", "3", "1.50"], ["Pear", "5", "2.25"]]


def test_borderless_mode_keeps_ruled_tables_as_they_are(table_pdf):
    (_, ruled), = extract_tables(table_pdf)
    (_, bl), = extract_tables(table_pdf, borderless=True)
    assert bl.equals(ruled)


def test_explicit_table_settings_still_plain_pdfplumber(tmp_path):
    p = _build(tmp_path / "b.pdf", [Table([["Item", "Qty"], ["Apple", "3"], ["Pear", "5"]], colWidths=[150, 80])])
    assert extract_tables(p) == []
    assert extract_tables(p, table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"})


# ----------------------------------------------------------------- borderless basics
def test_simple_borderless_table_keeps_spaces(tmp_path):
    p = _build(tmp_path / "b.pdf", [Table([["Item name", "Qty"], ["Green apple", "3"], ["Red pear", "5"]],
                                          colWidths=[150, 80])])
    (page, df), = extract_tables(p, borderless=True)
    assert page == 1
    assert list(df.columns) == ["Item name", "Qty"]
    assert df.values.tolist() == [["Green apple", "3"], ["Red pear", "5"]]


def test_body_text_is_not_a_table(tmp_path):
    p = _build(tmp_path / "t.pdf", [_para(LOREM * 12), _para(LOREM * 12)])
    assert extract_tables(p, borderless=True) == []


def test_body_text_page_next_to_table_page(tmp_path):
    flow = [_para(LOREM * 12), PageBreak(),
            Table([["Item", "Qty"], ["Apple", "3"], ["Pear", "5"]], colWidths=[150, 80])]
    p = _build(tmp_path / "m.pdf", flow)
    found = extract_tables(p, borderless=True)
    assert [pg for pg, _ in found] == [2]


def test_empty_columns_are_not_returned(tmp_path):
    rows = [["Item", "", "Qty"], ["Apple", "", "3"], ["Pear", "", "5"]]
    p = _build(tmp_path / "e.pdf", [Table(rows, colWidths=[150, 90, 80])])
    (_, df), = extract_tables(p, borderless=True)
    assert df.shape == (2, 2)


# ----------------------------------------------------------------- wrapped cells
def test_wrapped_cells_merge_with_rules(tmp_path):
    rows = [["Category", "Description"],
            ["Alpha", LOREM * 2],
            ["Beta", LOREM],
            ["Gamma", "Short one."]]
    p = _build(tmp_path / "w.pdf", [_two_col(rows, rules=True)])
    (_, df), = extract_tables(p, borderless=True)
    assert df["Category"].tolist() == ["Alpha", "Beta", "Gamma"]
    assert df["Description"][0].startswith("Risk is measured") and df["Description"][0].count("Risk is measured") == 2
    assert df["Description"][2] == "Short one."


def test_wrapped_cells_merge_without_rules(tmp_path):
    rows = [["Category", "Description"],
            ["Alpha item with a long name that wraps", LOREM],
            ["Beta", LOREM],
            ["Gamma", "Short one."]]
    p = _build(tmp_path / "w2.pdf", [_two_col(rows)])
    (_, df), = extract_tables(p, borderless=True)
    assert len(df) == 3
    assert df.iloc[0, 0] == "Alpha item with a long name that wraps"
    assert df.iloc[2].tolist() == ["Gamma", "Short one."]
    # without merging every wrapped line is its own row
    (_, raw), = extract_tables(p, borderless=True, borderless_options={"merge_wrapped": False})
    assert len(raw) > len(df)


def test_labelled_subrows_split_and_category_cell_kept_whole(tmp_path):
    rows = [["Categories", "Subcategories"],
            ["MAP 1: Context is established and understood.",
             "MAP 1.1: " + LOREM + "<br/>MAP 1.2: Second item text."],
            ["MAP 2: Categorization is performed.", "MAP 2.1: Third item text."]]
    t = _two_col([rows[0], ["MAP 1: Context is established and understood.", "MAP 1.1: " + LOREM],
                  ["", "MAP 1.2: Second item text."],
                  ["MAP 2: Categorization is performed.", "MAP 2.1: Third item text."]], rules=False)
    p = _build(tmp_path / "l.pdf", [t])
    (_, df), = extract_tables(p, borderless=True)
    assert len(df) == 3
    assert df.iloc[0, 0] == "MAP 1: Context is established and understood."
    assert df.iloc[1, 0] == "" and df.iloc[1, 1].startswith("MAP 1.2:")


# ----------------------------------------------------------------- continued tables
def _long_table(title_rows, caption_text, repeat=1):
    return [_para(caption_text), _two_col(title_rows, repeat=repeat)]


def test_merge_continued_joins_pages_with_repeated_header(tmp_path):
    rows = [["Name", "Notes"]] + [[f"Row {i}", f"Note number {i}"] for i in range(1, 90)]
    p = _build(tmp_path / "c.pdf", [_two_col(rows, repeat=1)])
    split = extract_tables(p, borderless=True)
    assert len(split) >= 2 and all(list(df.columns) == ["Name", "Notes"] for _, df in split)
    (page, df), = extract_tables(p, borderless=True, merge_continued=True)
    assert page == 1 and df.attrs["pages"] == [pg for pg, _ in split]
    assert df["Name"].tolist() == [f"Row {i}" for i in range(1, 90)]


def test_merge_continued_does_not_join_different_tables_with_same_header(tmp_path):
    def flow(second_caption):
        return [_para("Table 1: First."),
                Table([["Name", "Qty"], ["Apple", "1"], ["Pear", "2"]], colWidths=[150, 80]),
                PageBreak(), _para(second_caption),
                Table([["Name", "Qty"], ["Plum", "3"], ["Fig", "4"]], colWidths=[150, 80])]
    p = _build(tmp_path / "d.pdf", flow("Table 2: Second."))
    found = extract_tables(p, borderless=True, merge_continued=True)
    assert [pg for pg, _ in found] == [1, 2]
    p2 = _build(tmp_path / "d2.pdf", flow("Table 1 (Continued)"))
    (_, df), = extract_tables(p2, borderless=True, merge_continued=True)
    assert df["Name"].tolist() == ["Apple", "Pear", "Plum", "Fig"]


def test_merge_continued_is_off_by_default(tmp_path):
    rows = [["Name", "Notes"]] + [[f"Row {i}", f"Note number {i}"] for i in range(1, 90)]
    p = _build(tmp_path / "o.pdf", [_two_col(rows, repeat=1)])
    assert len(extract_tables(p, borderless=True)) >= 2


def test_merge_continued_on_ruled_tables(tmp_path):
    rows = [["Name", "Notes"]] + [[f"Row {i}", f"Note {i}"] for i in range(1, 90)]
    t = Table(rows, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
    p = _build(tmp_path / "r.pdf", [t])
    assert len(extract_tables(p)) >= 2
    (_, df), = extract_tables(p, merge_continued=True)
    assert len(df) == 89


# ----------------------------------------------------------------- CLI
def test_cli_borderless_and_merge_flags(tmp_path, capsys):
    from pdf_toolkit import cli
    rows = [["Name", "Notes"]] + [[f"Row {i}", f"Note number {i}"] for i in range(1, 90)]
    p = _build(tmp_path / "cli.pdf", [_two_col(rows, repeat=1)])
    assert cli.main(["extract", "tables", str(p), "--borderless", "--merge-continued", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data) == 1 and len(data[0]["rows"]) == 89 and data[0]["pages"][0] == 1
    out = tmp_path / "csv"
    assert cli.main(["convert", "csv", str(p), "-o", str(out), "--borderless", "--merge-continued"]) == 0
    assert len(list(out.glob("*.csv"))) == 1
