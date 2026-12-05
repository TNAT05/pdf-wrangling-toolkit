import pytest
import pymupdf
from pdf_toolkit.exceptions import PDFEncryptedError, UnsupportedFeatureError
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
