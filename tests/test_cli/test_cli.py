"""CLI: help, argument validation (exit 2), representative dispatch (exit 0) and failures (exit 1).

Per-feature edge cases live in the other tests/test_* folders; this file only exercises the interface.
"""
import argparse
import json
import shutil
import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    import pymupdf

from pdf_toolkit import cli  # noqa: E402
import pdf_toolkit.ocr as cli_ocr  # noqa: E402
from pdf_toolkit.exceptions import OCRUnavailableError  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def run(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    cap = capsys.readouterr()
    return code, cap.out, cap.err


def page_count(path) -> int:
    with pymupdf.open(path) as d:
        return len(d)


def all_leaf_commands(parser, prefix=()):
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield from all_leaf_commands(sub, prefix + (name,))
            return
    yield prefix


# ------------------------------------------------------------------ help
def test_top_level_help_lists_groups_and_limits(capsys):
    code, out, _ = run(capsys, "--help")
    assert code == 0
    for group in ("extract", "pages", "generate", "convert", "secure", "ocr", "intelligence"):
        assert group in out
    assert "Tesseract" in out and "handwriting" in out
    assert "may not be enforced" in out


def test_every_command_has_working_help(capsys):
    leaves = list(all_leaf_commands(cli.build_parser()))
    assert len(leaves) >= 40
    for leaf in leaves:
        code, out, _ = run(capsys, *leaf, "--help")
        assert code == 0 and "usage:" in out, leaf


def test_ocr_and_secure_help_carry_caveats(capsys):
    _, out, _ = run(capsys, "ocr", "--help")
    assert "separately" in out and "handwriting" in out
    _, out, _ = run(capsys, "secure", "protect", "--help")
    assert "may not be enforced" in out


def test_version(capsys):
    code, out, _ = run(capsys, "--version")
    assert code == 0 and "pdf-toolkit" in out


# ------------------------------------------------------------------ validation (exit code 2)
@pytest.mark.parametrize("spec", ["0", "3-1", "a-b", "1,,2", "-2"])
def test_bad_page_ranges_rejected_before_work(capsys, text_pdf, tmp_path, spec):
    code, _, err = run(capsys, "pages", "extract", text_pdf, tmp_path / "o.pdf", f"--pages={spec}")
    assert code == 2 and "page" in err.lower()
    assert not (tmp_path / "o.pdf").exists()


def test_missing_input_file(capsys, tmp_path):
    code, _, err = run(capsys, "extract", "text", tmp_path / "nope.pdf")
    assert code == 2 and "file not found" in err


def test_missing_required_option_and_unknown_command(capsys, text_pdf, tmp_path):
    assert run(capsys, "pages", "rotate", text_pdf, tmp_path / "o.pdf")[0] == 2        # --angle missing
    assert run(capsys, "pages", "rotate", text_pdf, tmp_path / "o.pdf", "--angle", "45")[0] == 2
    assert run(capsys, "pages", "bogus")[0] == 2
    assert run(capsys)[0] == 2


def test_crop_needs_exactly_one_mode_and_valid_numbers(capsys, text_pdf, tmp_path):
    out = tmp_path / "c.pdf"
    assert run(capsys, "pages", "crop", text_pdf, out)[0] == 2
    assert run(capsys, "pages", "crop", text_pdf, out, "--margins", "1", "1", "1", "1",
               "--box", "0", "0", "10", "10")[0] == 2
    assert run(capsys, "pages", "crop", text_pdf, out, "--margins", "-5", "1", "1", "1")[0] == 2
    code, _, err = run(capsys, "pages", "crop", text_pdf, out, "--box", "100", "100", "50", "200")
    assert code == 2 and "X1 > X0" in err
    assert not out.exists()


def test_output_never_overwrites_input_or_existing_file(capsys, text_pdf, tmp_path):
    before = text_pdf.read_bytes()
    code, _, err = run(capsys, "pages", "rotate", text_pdf, text_pdf, "--angle", "90", "--overwrite")
    assert code == 2 and "same file" in err
    assert text_pdf.read_bytes() == before

    existing = tmp_path / "exists.pdf"
    existing.write_bytes(b"keep me")
    code, _, err = run(capsys, "pages", "rotate", text_pdf, existing, "--angle", "90")
    assert code == 2 and "--overwrite" in err
    assert existing.read_bytes() == b"keep me"

    code, _, _ = run(capsys, "pages", "rotate", text_pdf, existing, "--angle", "90", "--overwrite")
    assert code == 0 and page_count(existing) == 3


def test_output_extension_and_location_checks(capsys, text_pdf, tmp_path):
    code, _, err = run(capsys, "pages", "rotate", text_pdf, tmp_path / "out.txt", "--angle", "90")
    assert code == 2 and ".pdf" in err
    blocker = tmp_path / "afile"
    blocker.write_text("x")
    code, _, err = run(capsys, "pages", "rotate", text_pdf, blocker / "o.pdf", "--angle", "90")
    assert code == 2 and "not a folder" in err
    code, _, err = run(capsys, "extract", "images", text_pdf, "-o", blocker)
    assert code == 2 and "is a file" in err


def test_merge_and_combine_argument_parsing(capsys, text_pdf, tmp_path):
    code, _, err = run(capsys, "pages", "merge", text_pdf, "-o", tmp_path / "m.pdf")
    assert code == 2 and "at least two" in err
    code, _, err = run(capsys, "pages", "combine", f"{text_pdf}:9-2", "-o", tmp_path / "x.pdf")
    assert code == 2
    assert cli.file_with_pages(f"{text_pdf}:1-2") == (text_pdf, "1-2")
    assert cli.file_with_pages(str(text_pdf)) == (text_pdf, None)


def test_secure_option_validation(capsys, text_pdf, tmp_path):
    code, _, err = run(capsys, "secure", "protect", text_pdf, tmp_path / "p.pdf")
    assert code == 2 and "password" in err
    code, _, err = run(capsys, "secure", "decrypt", text_pdf, tmp_path / "d.pdf")
    assert code == 2 and "password is required" in err
    assert run(capsys, "secure", "protect", text_pdf, tmp_path / "p.pdf", "--user-password-env",
               "PDFTK_UNSET_VAR")[0] == 2
    code, _, err = run(capsys, "secure", "fill", text_pdf, tmp_path / "f.pdf")
    assert code == 2 and "Nothing to fill" in err
    assert run(capsys, "secure", "fill", text_pdf, tmp_path / "f.pdf", "--set", "novalue")[0] == 2


def test_generate_spec_validation(capsys, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert "not valid JSON" in run(capsys, "generate", "invoice", bad, tmp_path / "i.pdf")[2]
    bad.write_text(json.dumps({"number": "1", "date": "d", "seller": "s", "buyer": "b", "items": []}))
    code, _, err = run(capsys, "generate", "invoice", bad, tmp_path / "i.pdf")
    assert code == 2 and "items" in err
    bad.write_text(json.dumps({"sections": []}))
    assert run(capsys, "generate", "report", bad, tmp_path / "r.pdf")[0] == 2


def test_watermark_text_must_be_latin1(capsys, text_pdf, tmp_path):
    code, _, err = run(capsys, "generate", "watermark-text", text_pdf, tmp_path / "w.pdf", "--text", "草稿")
    assert code == 2 and "Latin-1" in err


# ------------------------------------------------------------------ dispatch (success paths)
def test_extract_commands(capsys, text_pdf, table_pdf):
    code, out, _ = run(capsys, "extract", "text", text_pdf, "--pages", "1", "--page-headers")
    assert code == 0 and "=== Page 1 ===" in out and "Page 1 hello world" in out and "Page 2" not in out
    code, out, _ = run(capsys, "extract", "metadata", text_pdf, "--json")
    assert code == 0 and json.loads(out)["title"] == "Sample Title"
    code, out, _ = run(capsys, "extract", "toc", text_pdf)
    assert code == 0 and "Intro (page 1)" in out and "  Details (page 2)" in out
    code, out, _ = run(capsys, "extract", "links", text_pdf, "--urls")
    assert "https://example.org/docs" in out
    code, out, _ = run(capsys, "extract", "annotations", text_pdf)
    assert "Highlight" in out and "check this" in out
    code, out, _ = run(capsys, "extract", "tables", table_pdf, "--json")
    assert json.loads(out)[0]["rows"][0] == ["Apple", "3", "1.50"]


def test_extract_images_and_convert_images(capsys, text_pdf, tmp_path):
    code, out, _ = run(capsys, "convert", "images", text_pdf, "-o", tmp_path / "imgs", "--dpi", "50", "--pages", "1-2")
    assert code == 0 and len(list((tmp_path / "imgs").glob("*.png"))) == 2
    code, out, _ = run(capsys, "extract", "images", text_pdf, "-o", tmp_path / "emb")
    assert code == 0 and "Extracted 0 image" in out


def test_page_commands_dispatch(capsys, text_pdf, tmp_path):
    out = tmp_path / "e.pdf"
    assert run(capsys, "pages", "extract", text_pdf, out, "--pages", "3,1")[0] == 0 and page_count(out) == 2
    out = tmp_path / "r.pdf"
    assert run(capsys, "pages", "remove", text_pdf, out, "--pages", "2")[0] == 0 and page_count(out) == 2
    out = tmp_path / "b.pdf"
    assert run(capsys, "pages", "blank", text_pdf, out, "--position", "1")[0] == 0 and page_count(out) == 4
    out = tmp_path / "i.pdf"
    assert run(capsys, "pages", "insert", text_pdf, text_pdf, out, "--position", "2", "--other-pages", "1")[0] == 0
    assert page_count(out) == 4
    out = tmp_path / "m.pdf"
    assert run(capsys, "pages", "merge", text_pdf, text_pdf, "-o", out)[0] == 0 and page_count(out) == 6
    out = tmp_path / "c.pdf"
    assert run(capsys, "pages", "combine", f"{text_pdf}:1-2", f"{text_pdf}:3", "-o", out)[0] == 0
    assert page_count(out) == 3
    code, o, _ = run(capsys, "pages", "split", text_pdf, "-o", tmp_path / "parts", "--every", "2")
    assert code == 0 and sorted(p.name for p in (tmp_path / "parts").iterdir()) == ["text_part01.pdf", "text_part02.pdf"]
    out = tmp_path / "rot.pdf"
    assert run(capsys, "pages", "rotate", text_pdf, out, "--angle", "90", "--pages", "2")[0] == 0
    with pymupdf.open(out) as d:
        assert [pg.rotation for pg in d] == [0, 90, 0]


def test_crop_passes_margins_and_hides_content_note(capsys, text_pdf, tmp_path):
    out = tmp_path / "crop.pdf"
    code, o, _ = run(capsys, "pages", "crop", text_pdf, out, "--margins", "36", "36", "36", "36", "--pages", "1")
    assert code == 0 and "still in the file" in o
    with pymupdf.open(out) as d:
        assert d[0].rect.width == pytest.approx(595.0 - 72, abs=1) and d[1].rect.width == pytest.approx(595.0, abs=1)


def test_dispatch_calls_stage3_function_with_parsed_arguments(capsys, text_pdf, tmp_path, monkeypatch):
    seen = {}
    import pdf_toolkit.pages as pages_pkg

    def fake_crop(src, output, margins=None, box=None, pages=None, password=None, overwrite=False):
        seen.update(margins=margins, box=box, pages=pages, password=password, overwrite=overwrite)
        return Path(output)

    monkeypatch.setattr(pages_pkg, "crop_pages", fake_crop)
    monkeypatch.setenv("PDFTK_TEST_PW", "s3cret")
    code, _, _ = run(capsys, "pages", "crop", text_pdf, tmp_path / "x.pdf", "--box", "10", "20", "300", "400",
                     "--pages", "2-3", "--password-env", "PDFTK_TEST_PW", "--overwrite")
    assert code == 0
    assert seen == {"margins": None, "box": (10.0, 20.0, 300.0, 400.0), "pages": "2-3",
                    "password": "s3cret", "overwrite": True}


def test_generate_commands(capsys, text_pdf, tmp_path):
    assert run(capsys, "generate", "report", EXAMPLES / "report.json", tmp_path / "r.pdf")[0] == 0
    assert page_count(tmp_path / "r.pdf") >= 1
    code, o, _ = run(capsys, "generate", "invoice", EXAMPLES / "invoice.json", tmp_path / "i.pdf")
    assert code == 0 and "total 48.93 USD" in o     # (2 x 9.99 + 24.50) = 44.48, plus 10 % tax
    out = tmp_path / "w.pdf"
    assert run(capsys, "generate", "watermark-text", text_pdf, out, "--text", "DRAFT", "--pages", "1")[0] == 0
    assert page_count(out) == 3
    from PIL import Image
    img = tmp_path / "logo.png"
    Image.new("RGB", (40, 20), "red").save(img)
    out = tmp_path / "wi.pdf"
    assert run(capsys, "generate", "watermark-image", text_pdf, out, "--image", img,
               "--position", "bottom-right")[0] == 0


def test_convert_commands(capsys, text_pdf, table_pdf, tmp_path):
    code, _, _ = run(capsys, "convert", "txt", text_pdf, tmp_path / "t.txt")
    assert code == 0 and "Page 2 hello world" in (tmp_path / "t.txt").read_text(encoding="utf-8")
    assert run(capsys, "convert", "html", text_pdf, tmp_path / "t.html", "--layout", "absolute")[0] == 0
    assert (tmp_path / "t.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    assert run(capsys, "convert", "excel", table_pdf, tmp_path / "t.xlsx")[0] == 0
    code, o, _ = run(capsys, "convert", "csv", table_pdf, "-o", tmp_path / "csv")
    assert code == 0 and (tmp_path / "csv" / "table_p1_t1.csv").read_text().startswith("Item,Qty,Price")
    # no tables on a text-only PDF is an operation failure (exit 1), not a usage error
    code, _, err = run(capsys, "convert", "excel", text_pdf, tmp_path / "none.xlsx")
    assert code == 1 and "No tables detected" in err


def test_convert_docx(capsys, text_pdf, tmp_path):
    pytest.importorskip("pdf2docx")
    code, o, _ = run(capsys, "convert", "docx", text_pdf, tmp_path / "t.docx", "--pages", "1")
    assert code == 0 and (tmp_path / "t.docx").stat().st_size > 0 and "best-effort" in o


def test_secure_roundtrip_hides_passwords(capsys, text_pdf, tmp_path, monkeypatch):
    monkeypatch.setenv("PDFTK_USER_PW", "open-sesame-123")
    monkeypatch.setenv("PDFTK_OWNER_PW", "owner-key-456")
    locked = tmp_path / "locked.pdf"
    code, o, err = run(capsys, "secure", "protect", text_pdf, locked, "--user-password-env", "PDFTK_USER_PW",
                       "--owner-password-env", "PDFTK_OWNER_PW", "--no-copy")
    assert code == 0 and "may not be enforced" in o
    assert not {"open-sesame-123", "owner-key-456"} & set((o + err).split())
    # no password / wrong password -> exit 1, and the password never appears in output
    code, o, err = run(capsys, "extract", "text", locked)
    assert code == 1 and "encrypted" in err
    code, o, err = run(capsys, "extract", "text", locked, "--password", "wrong-guess-999")
    assert code == 1 and "wrong-guess-999" not in (o + err) and "wrong" in err
    code, o, err = run(capsys, "extract", "text", locked, "--password-env", "PDFTK_USER_PW")
    assert code == 0 and "Page 1 hello world" in o and "open-sesame-123" not in (o + err)
    code, o, _ = run(capsys, "secure", "permissions", locked, "--password-env", "PDFTK_USER_PW", "--json")
    perms = json.loads(o)
    assert code == 0 and perms["is_encrypted"] is True and perms["copy"] is False
    plain = tmp_path / "plain.pdf"
    assert run(capsys, "secure", "decrypt", locked, plain, "--password-env", "PDFTK_USER_PW")[0] == 0
    assert json.loads(run(capsys, "extract", "metadata", plain, "--json")[1])["is_encrypted"] is False


def test_protect_warns_when_restrictions_have_no_owner_password(capsys, text_pdf, tmp_path, monkeypatch):
    monkeypatch.setenv("PDFTK_USER_PW", "only-user-pw-1")
    code, _, err = run(capsys, "secure", "protect", text_pdf, tmp_path / "p.pdf",
                       "--user-password-env", "PDFTK_USER_PW", "--no-copy")
    assert code == 0 and "different owner password" in err and "only-user-pw-1" not in err


def test_password_scrubbed_from_unexpected_errors(capsys, text_pdf, tmp_path, monkeypatch):
    import pdf_toolkit.extraction as ex

    def boom(*a, **k):
        raise RuntimeError("failed while using hunter2-secret internally")

    monkeypatch.setattr(ex, "extract_metadata", boom)
    code, o, err = run(capsys, "extract", "metadata", text_pdf, "--password", "hunter2-secret")
    assert code == 1 and "hunter2-secret" not in err and "***" in err


def test_convert_docx_encrypted_points_to_decrypt(capsys, text_pdf, tmp_path, monkeypatch):
    monkeypatch.setenv("PDFTK_USER_PW", "pw-for-docx")
    locked = tmp_path / "l.pdf"
    run(capsys, "secure", "protect", text_pdf, locked, "--user-password-env", "PDFTK_USER_PW")
    code, _, err = run(capsys, "convert", "docx", locked, tmp_path / "x.docx")
    assert code == 1 and "secure decrypt" in err


def test_forms_fill_and_compress(capsys, form_pdf, text_pdf, tmp_path):
    code, o, _ = run(capsys, "secure", "fields", form_pdf, "--json")
    assert code == 0 and {f["name"] for f in json.loads(o)} == {"full_name", "agree"}
    out = tmp_path / "filled.pdf"
    code, _, _ = run(capsys, "secure", "fill", form_pdf, out, "--set", "full_name=Ada Lovelace", "--set", "agree=yes")
    assert code == 0
    with pymupdf.open(out) as d:
        vals = {w.field_name: w.field_value for w in d[0].widgets()}
    assert vals["full_name"] == "Ada Lovelace" and vals["agree"] in (True, "Yes", "On")
    code, _, err = run(capsys, "secure", "fill", form_pdf, tmp_path / "bad.pdf", "--set", "agree=maybe")
    assert code == 2 and "true/false" in err
    code, _, err = run(capsys, "secure", "fill", form_pdf, tmp_path / "bad2.pdf", "--set", "nope=1")
    assert code == 1 and "Unknown field" in err
    code, _, err = run(capsys, "secure", "fill", text_pdf, tmp_path / "bad3.pdf", "--set", "a=1")
    assert code == 1 and "no interactive AcroForm" in err
    code, o, _ = run(capsys, "secure", "compress", text_pdf, tmp_path / "small.pdf", "--lossless")
    assert code == 0 and "Wrote" in o and (tmp_path / "small.pdf").exists()


def test_intelligence_receipt_json(capsys, tmp_path):
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text((72, 80), "Corner Cafe\nDate: 05/12/2026\nSubtotal 10.00\nTax 1.00\nTotal 11.00\nVisa", fontsize=12)
    src = tmp_path / "receipt.pdf"
    doc.save(src)
    code, o, err = run(capsys, "intelligence", "receipt", src)
    data = json.loads(o)
    assert code == 0 and data["source"] == "text-layer" and data["fields"]["total"]["value"] == "11.00"
    assert "Check every value" in err
    out = tmp_path / "r.json"
    assert run(capsys, "intelligence", "receipt", src, "-o", out)[0] == 0 and json.loads(out.read_text())["fields"]


def test_ocr_dispatch_and_missing_tesseract(capsys, text_pdf, tmp_path, monkeypatch):
    import pdf_toolkit.ocr as ocr_pkg

    def unavailable(lang="eng"):
        raise OCRUnavailableError("Tesseract executable not found. Install it.")

    monkeypatch.setattr(ocr_pkg, "check_tesseract", unavailable)
    code, _, err = run(capsys, "ocr", "check")
    assert code == 1 and "Tesseract" in err
    monkeypatch.setattr(ocr_pkg, "check_tesseract", lambda lang="eng": "5.3.0")
    code, o, _ = run(capsys, "ocr", "check", "--lang", "eng")
    assert code == 0 and "5.3.0" in o
    monkeypatch.setattr(ocr_pkg, "ocr_pdf", lambda *a, **k: {1: "hello scan"})
    code, o, _ = run(capsys, "ocr", "text", text_pdf, "--pages", "1")
    assert code == 0 and "hello scan" in o
    assert run(capsys, "ocr", "text", text_pdf, "--psm", "99")[0] == 2


def _tesseract_ready() -> bool:
    try:
        cli_ocr.check_tesseract("eng")
        return True
    except OCRUnavailableError:
        return False


@pytest.mark.skipif(not _tesseract_ready(), reason="Tesseract executable and/or 'eng' language data not installed")
def test_ocr_real_run(capsys, scanned_pdf):
    code, o, _ = run(capsys, "ocr", "text", scanned_pdf)
    assert code == 0 and "INVOICE" in o.upper()


def test_python_dash_m_entry_point(text_pdf):
    import subprocess
    env_src = str(Path(__file__).resolve().parents[2] / "src")
    r = subprocess.run([sys.executable, "-W", "ignore", "-m", "pdf_toolkit", "extract", "metadata", str(text_pdf)],
                       capture_output=True, text=True, env={"PYTHONPATH": env_src, "PATH": ""})
    assert r.returncode == 0 and "Sample Title" in r.stdout
    r = subprocess.run([sys.executable, "-m", "pdf_toolkit", "extract", "text", "missing.pdf"],
                       capture_output=True, text=True, env={"PYTHONPATH": env_src, "PATH": ""})
    assert r.returncode == 2 and "file not found" in r.stderr


# ---------------------------------------------------------------- Stage 5 additions
INPUT_COMMANDS = [("extract", c) for c in ("text", "images", "links", "tables", "metadata", "toc",
                                           "annotations", "words", "blocks", "drawings")]


@pytest.mark.parametrize("group,command", INPUT_COMMANDS)
def test_extract_commands_reject_missing_input_with_exit_2(capsys, tmp_path, group, command):
    extra = ["-o", tmp_path / "out"] if command == "images" else []
    code, _, err = run(capsys, group, command, tmp_path / "ghost.pdf", *extra)
    assert code == 2 and "file not found" in err


@pytest.mark.parametrize("command", ["text", "metadata", "toc", "links", "annotations", "words"])
def test_corrupt_and_non_pdf_inputs_exit_1_with_message(capsys, corrupt_pdf, not_a_pdf, empty_file, command):
    for bad in (corrupt_pdf, not_a_pdf, empty_file):
        code, out, err = run(capsys, "extract", command, bad)
        assert code == 1 and out == "" and "Could not open" in err
        assert "Traceback" not in err


def test_wrong_password_exit_1_and_missing_password_message(capsys, encrypted_pdf):
    code, _, err = run(capsys, "extract", "text", encrypted_pdf)
    assert code == 1 and "Supply the correct password" in err
    code, _, err = run(capsys, "extract", "text", encrypted_pdf, "--password", "nope-nope")
    assert code == 1 and "nope-nope" not in err
    code, out, _ = run(capsys, "extract", "text", encrypted_pdf, "--password", "open-sesame")
    assert code == 0 and "Page 1 hello world" in out


def test_password_options_are_mutually_exclusive(capsys, encrypted_pdf):
    code, _, err = run(capsys, "extract", "text", encrypted_pdf, "--password", "a", "--password-env", "B")
    assert code == 2 and "not allowed with" in err


def test_extract_layout_commands_json(capsys, text_pdf):
    code, out, _ = run(capsys, "extract", "words", text_pdf, "--pages", "1", "--json")
    words = json.loads(out)
    assert code == 0 and any(w["text"] == "hello" for w in words)
    code, out, _ = run(capsys, "extract", "blocks", text_pdf, "--pages", "1", "--json")
    assert code == 0 and json.loads(out)
    code, out, _ = run(capsys, "extract", "drawings", text_pdf, "--pages", "2")
    assert code == 0 and out.strip()


def test_extract_images_command_with_real_image(capsys, image_pdf, tmp_path):
    code, out, _ = run(capsys, "extract", "images", image_pdf, "-o", tmp_path / "emb")
    assert code == 0 and "Extracted 2 image" in out and len(list((tmp_path / "emb").iterdir())) == 2


def test_extract_empty_results_still_exit_0(capsys, blank_pdf):
    for command in ("links", "annotations", "toc"):
        assert run(capsys, "extract", command, blank_pdf)[0] == 0


def test_split_modes_via_cli(capsys, multipage_pdf, tmp_path):
    code, _, _ = run(capsys, "pages", "split", multipage_pdf, "--output-dir", tmp_path / "r", "--ranges", "1-2", "3-5")
    assert code == 0 and [page_count(p) for p in sorted((tmp_path / "r").iterdir())] == [2, 3]
    code, _, _ = run(capsys, "pages", "split", multipage_pdf, "--output-dir", tmp_path / "each")
    assert code == 0 and len(list((tmp_path / "each").iterdir())) == 5
    assert run(capsys, "pages", "split", multipage_pdf, "--output-dir", tmp_path / "x", "--every", "2", "--ranges", "1-2")[0] == 2
    # a range past the end is only detectable once the PDF is open, so it is an operation failure (exit 1)
    assert run(capsys, "pages", "split", multipage_pdf, "--output-dir", tmp_path / "y", "--ranges", "1-9")[0] == 1
    assert not (tmp_path / "y").exists() or not list((tmp_path / "y").iterdir())


def test_page_range_failure_leaves_no_output(capsys, multipage_pdf, tmp_path):
    out = tmp_path / "o.pdf"
    assert run(capsys, "pages", "remove", multipage_pdf, out, "--pages", "1-5")[0] == 1      # would remove every page
    assert not out.exists()
    assert run(capsys, "pages", "extract", multipage_pdf, out, "--pages", "9")[0] == 1       # past the end
    assert not out.exists()


def test_intelligence_invoice_cli(capsys, tmp_path):
    from pdf_toolkit.generation import Invoice, LineItem, generate_invoice
    src = generate_invoice(tmp_path / "inv.pdf", Invoice("INV-5", "2024-03-01", "Acme", "Bob", [LineItem("W", 2, "10")], tax_rate=10))
    code, out, _ = run(capsys, "intelligence", "invoice", src)
    data = json.loads(out)
    assert code == 0 and data["fields"]["invoice_number"]["value"] == "INV-5" and data["fields"]["total"]["value"] == "22.00"
    code, _, err = run(capsys, "intelligence", "invoice", tmp_path / "ghost.pdf")
    assert code == 2


def test_intelligence_scanned_without_ocr_fails_cleanly(capsys, blank_pdf):
    code, _, err = run(capsys, "intelligence", "receipt", blank_pdf, "--no-ocr")
    assert code == 1 and "No text layer" in err


def test_ocr_searchable_dispatch_without_tesseract(capsys, scanned_pdf, tmp_path, monkeypatch):
    import pdf_toolkit.ocr as ocr_pkg
    seen = {}

    def fake(src, output, pages=None, lang="eng", dpi=300, preprocess=True, password=None, overwrite=False):
        seen.update(lang=lang, dpi=dpi, preprocess=preprocess)
        Path(output).write_bytes(b"%PDF-fake")
        return Path(output)

    monkeypatch.setattr(ocr_pkg, "ocr_to_searchable_pdf", fake)
    code, _, _ = run(capsys, "ocr", "searchable", scanned_pdf, tmp_path / "s.pdf", "--lang", "eng", "--dpi", "200", "--no-preprocess")
    assert code == 0 and seen == {"lang": "eng", "dpi": 200, "preprocess": False}


def test_compress_command_reports_sizes(capsys, image_pdf, tmp_path):
    code, out, _ = run(capsys, "secure", "compress", image_pdf, tmp_path / "c.pdf", "--image-dpi", "50")
    assert code == 0 and (tmp_path / "c.pdf").exists()
