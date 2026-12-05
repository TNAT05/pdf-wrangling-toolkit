"""Security: protect/decrypt/permissions, AcroForm fields, compression.

Permission flags are advisory: these tests check the flags *stored in the file* and that the
toolkit's own password handling works. They do not claim every PDF reader enforces copy/print limits.
"""
import pytest
import pymupdf
from conftest import OWNER_PW, USER_PW
from pdf_toolkit.exceptions import (OutputExistsError, PDFEncryptedError, PDFFileError, PDFToolkitError,
                                    UnsupportedFeatureError)
from pdf_toolkit.extraction import extract_text
from pdf_toolkit.security import *


def test_protect_and_permissions(tmp_path, text_pdf):
    out = protect_pdf(text_pdf, tmp_path / "p.pdf", user_password="open", owner_password="own",
                      allow_print=False, allow_copy=False)
    with pytest.raises(PDFEncryptedError):
        extract_text(out)
    with pytest.raises(PDFEncryptedError):
        extract_text(out, password="wrong")
    assert "Page 1" in extract_text(out, password="open")
    perms = get_permissions(out, "open")
    assert perms["is_encrypted"] and not perms["print"] and not perms["copy"]
    dec = decrypt_pdf(out, tmp_path / "d.pdf", "open")
    assert "Page 1" in extract_text(dec)
    # permissions only (no open password)
    lim = protect_pdf(text_pdf, tmp_path / "l.pdf", owner_password="own", allow_copy=False)
    assert "Page 1" in extract_text(lim) and get_permissions(lim)["copy"] is False


def test_forms(tmp_path, form_pdf, text_pdf):
    assert {f["name"] for f in list_form_fields(form_pdf)} == {"full_name", "agree"}
    out = fill_form(form_pdf, tmp_path / "f.pdf", {"full_name": "Ada Lovelace", "agree": True})
    vals = {f["name"]: f["value"] for f in list_form_fields(out)}
    assert vals["full_name"] == "Ada Lovelace" and vals["agree"] in (True, "Yes", "On")
    with pytest.raises(UnsupportedFeatureError):
        fill_form(form_pdf, tmp_path / "g.pdf", {"nope": "x"})
    with pytest.raises(UnsupportedFeatureError):
        fill_form(text_pdf, tmp_path / "h.pdf", {"a": "b"})
    flat = fill_form(form_pdf, tmp_path / "flat.pdf", {"full_name": "Zed"}, flatten=True)
    assert "Zed" in extract_text(flat) or list_form_fields(flat) == []


def test_compress(tmp_path):
    import io
    from PIL import Image
    import os
    img = Image.frombytes("RGB", (1200, 1200), os.urandom(1200 * 1200 * 3))
    buf = io.BytesIO(); img.save(buf, "PNG")
    d = pymupdf.open(); d.new_page().insert_image(pymupdf.Rect(0, 0, 400, 400), stream=buf.getvalue())
    src = tmp_path / "big.pdf"; d.save(src)
    r = compress_pdf(src, tmp_path / "small.pdf", image_dpi=100)
    assert r["new_bytes"] < r["original_bytes"] * 0.5 and len(pymupdf.open(r["output"])) == 1
    r2 = compress_pdf(src, tmp_path / "lossless.pdf", image_dpi=None)
    assert r2["output"].exists()


# ---------------------------------------------------------------- Stage 5 additions
def test_protect_uses_aes256_and_requires_password(tmp_path, text_pdf):
    out = protect_pdf(text_pdf, tmp_path / "p.pdf", user_password=USER_PW, owner_password=OWNER_PW)
    with pymupdf.open(out) as d:
        assert d.needs_pass and d.authenticate(USER_PW)
        assert "AES" in d.metadata["encryption"] and "256" in d.metadata["encryption"]
    assert out.read_bytes()[:5] == b"%PDF-"


def test_wrong_and_empty_passwords_rejected(tmp_path, text_pdf):
    out = protect_pdf(text_pdf, tmp_path / "p.pdf", user_password=USER_PW, owner_password=OWNER_PW)
    for pw in (None, "", "wrong", USER_PW.upper(), USER_PW + " "):
        with pytest.raises(PDFEncryptedError):
            get_permissions(out, pw)
    assert get_permissions(out, USER_PW)["is_encrypted"] is True


def test_owner_password_unlocks_full_rights(tmp_path, text_pdf):
    out = protect_pdf(text_pdf, tmp_path / "p.pdf", user_password=USER_PW, owner_password=OWNER_PW,
                      allow_print=False, allow_copy=False, allow_modify=False, allow_annotate=False)
    as_user, as_owner = get_permissions(out, USER_PW), get_permissions(out, OWNER_PW)
    assert not any(as_user[k] for k in ("print", "copy", "modify", "annotate"))
    assert all(as_owner[k] for k in ("print", "copy", "modify", "annotate"))     # owner is not restricted


@pytest.mark.parametrize("flag", ["print", "copy", "modify", "annotate"])
def test_each_permission_flag_is_stored(tmp_path, text_pdf, flag):
    base = {"allow_print": False, "allow_copy": False, "allow_modify": False, "allow_annotate": False}
    out = protect_pdf(text_pdf, tmp_path / "p.pdf", user_password=USER_PW, owner_password=OWNER_PW,
                      **{**base, f"allow_{flag}": True})
    perms = get_permissions(out, USER_PW)
    assert perms[flag] is True and [k for k in ("print", "copy", "modify", "annotate") if perms[k]] == [flag]


def test_default_permissions(tmp_path, text_pdf):
    perms = get_permissions(protect_pdf(text_pdf, tmp_path / "p.pdf", user_password=USER_PW,
                                        owner_password=OWNER_PW), USER_PW)
    assert perms["print"] and perms["copy"] and perms["annotate"] and not perms["modify"]


def test_protect_requires_some_password(tmp_path, text_pdf):
    with pytest.raises(PDFToolkitError, match="owner_password"):
        protect_pdf(text_pdf, tmp_path / "p.pdf")
    assert not (tmp_path / "p.pdf").exists()


def test_protect_content_preserved_and_source_untouched(tmp_path, multipage_pdf):
    before = multipage_pdf.read_bytes()
    out = protect_pdf(multipage_pdf, tmp_path / "p.pdf", user_password=USER_PW)
    assert multipage_pdf.read_bytes() == before
    text = extract_text(out, password=USER_PW)
    assert all(f"MARKER{i}" in text for i in range(1, 6))


def test_reprotect_needs_existing_password(tmp_path, encrypted_pdf):
    with pytest.raises(PDFEncryptedError):
        protect_pdf(encrypted_pdf, tmp_path / "p.pdf", user_password="new")
    out = protect_pdf(encrypted_pdf, tmp_path / "p.pdf", user_password="new", password=USER_PW)
    with pytest.raises(PDFEncryptedError):
        extract_text(out, password=USER_PW)                    # old password no longer works
    assert "Page 1" in extract_text(out, password="new")


def test_decrypt_roundtrip_and_errors(tmp_path, encrypted_pdf):
    with pytest.raises(PDFEncryptedError):
        decrypt_pdf(encrypted_pdf, tmp_path / "d.pdf", "wrong")
    assert not (tmp_path / "d.pdf").exists()
    dec = decrypt_pdf(encrypted_pdf, tmp_path / "d.pdf", USER_PW)
    with pymupdf.open(dec) as d:
        assert not d.needs_pass and not d.is_encrypted and len(d) == 3
    assert get_permissions(dec)["is_encrypted"] is False
    with pytest.raises(OutputExistsError):
        decrypt_pdf(encrypted_pdf, dec, USER_PW)
    with pytest.raises(OutputExistsError):
        decrypt_pdf(encrypted_pdf, encrypted_pdf, USER_PW, overwrite=True)


def test_decrypt_of_unencrypted_pdf_is_a_plain_copy(tmp_path, text_pdf):
    out = decrypt_pdf(text_pdf, tmp_path / "plain.pdf", "ignored")
    assert "Page 1" in extract_text(out) and get_permissions(out)["is_encrypted"] is False


def test_permission_note_is_honest():
    assert "advisory" in PERMISSION_NOTE and "ignore" in PERMISSION_NOTE


@pytest.mark.parametrize("fixture_name", ["corrupt_pdf", "not_a_pdf", "empty_file"])
def test_security_functions_reject_unreadable_files(request, tmp_path, fixture_name):
    bad = request.getfixturevalue(fixture_name)
    with pytest.raises(PDFFileError):
        protect_pdf(bad, tmp_path / "o.pdf", user_password="x")
    with pytest.raises(PDFFileError):
        get_permissions(bad)
    with pytest.raises(PDFFileError):
        compress_pdf(bad, tmp_path / "c.pdf")
    with pytest.raises(PDFFileError):
        list_form_fields(bad)


def test_form_fields_listing_details(form_pdf, text_pdf):
    fields = {f["name"]: f for f in list_form_fields(form_pdf)}
    assert fields["full_name"]["page"] == 1 and fields["full_name"]["type"] == "Text"
    assert fields["agree"]["type"] == "CheckBox"
    assert list_form_fields(text_pdf) == []                # no form: empty list, not an error


def test_fill_form_values_and_source_untouched(tmp_path, form_pdf):
    before = form_pdf.read_bytes()
    out = fill_form(form_pdf, tmp_path / "f.pdf", {"full_name": "Zoë Ñandú"})
    assert form_pdf.read_bytes() == before
    vals = {f["name"]: f["value"] for f in list_form_fields(out)}
    assert vals["full_name"] == "Zoë Ñandú"
    again = fill_form(out, tmp_path / "f2.pdf", {"full_name": "Second"})            # re-fill an already filled form
    assert {f["name"]: f["value"] for f in list_form_fields(again)}["full_name"] == "Second"


def test_fill_form_unknown_field_lists_available_and_writes_nothing(tmp_path, form_pdf):
    with pytest.raises(UnsupportedFeatureError) as exc:
        fill_form(form_pdf, tmp_path / "f.pdf", {"full_name": "A", "typo_field": "B"})
    assert "typo_field" in str(exc.value) and "full_name" in str(exc.value)
    assert not (tmp_path / "f.pdf").exists()


def test_fill_form_flatten_removes_fields(tmp_path, form_pdf):
    flat = fill_form(form_pdf, tmp_path / "flat.pdf", {"full_name": "Flat Name"}, flatten=True)
    assert list_form_fields(flat) == []
    assert "Flat Name" in extract_text(flat)


def test_fill_form_output_safety(tmp_path, form_pdf):
    out = fill_form(form_pdf, tmp_path / "f.pdf", {"full_name": "A"})
    with pytest.raises(OutputExistsError):
        fill_form(form_pdf, out, {"full_name": "B"})
    with pytest.raises(OutputExistsError):
        fill_form(form_pdf, form_pdf, {"full_name": "B"}, overwrite=True)


def test_fill_form_encrypted_form(tmp_path, form_pdf):
    enc = protect_pdf(form_pdf, tmp_path / "enc.pdf", user_password=USER_PW)
    with pytest.raises(PDFEncryptedError):
        list_form_fields(enc)
    out = fill_form(enc, tmp_path / "filled.pdf", {"full_name": "Pw"}, password=USER_PW)
    assert {f["name"]: f["value"] for f in list_form_fields(out)}["full_name"] == "Pw"


def test_compress_text_pdf_reports_sizes_and_keeps_text(tmp_path, multipage_pdf):
    r = compress_pdf(multipage_pdf, tmp_path / "c.pdf")
    assert set(r) == {"output", "original_bytes", "new_bytes", "ratio"}
    assert r["original_bytes"] == multipage_pdf.stat().st_size and r["new_bytes"] == r["output"].stat().st_size
    assert r["ratio"] is not None and r["ratio"] > 0                      # a text-only PDF may not shrink: no ratio claim
    assert "MARKER3" in extract_text(r["output"], pages="3")
    assert len(pymupdf.open(r["output"])) == 5


def test_compress_image_pdf_still_valid(tmp_path, image_pdf):
    r = compress_pdf(image_pdf, tmp_path / "c.pdf", image_dpi=50, image_quality=30)
    with pymupdf.open(r["output"]) as d:
        assert len(d) == 1 and len(d[0].get_images()) == 2
    assert "Page with pictures" in extract_text(r["output"])


def test_compress_errors(tmp_path, multipage_pdf, encrypted_pdf):
    out = tmp_path / "c.pdf"
    compress_pdf(multipage_pdf, out)
    with pytest.raises(OutputExistsError):
        compress_pdf(multipage_pdf, out)
    with pytest.raises(OutputExistsError):
        compress_pdf(multipage_pdf, multipage_pdf, overwrite=True)
    with pytest.raises(PDFEncryptedError):
        compress_pdf(encrypted_pdf, tmp_path / "e.pdf")
    assert compress_pdf(encrypted_pdf, tmp_path / "e2.pdf", password=USER_PW)["output"].exists()


def test_same_owner_and_user_password_gives_full_rights(tmp_path, text_pdf):
    """Known caveat (also warned about by the CLI): without a distinct owner password the restrictions are moot."""
    out = protect_pdf(text_pdf, tmp_path / "p.pdf", user_password=USER_PW, allow_print=False, allow_copy=False)
    perms = get_permissions(out, USER_PW)
    assert perms["print"] and perms["copy"] and perms["modify"]
