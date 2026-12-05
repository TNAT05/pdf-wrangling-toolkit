"""Password protection and permissions (PyMuPDF, AES-256)."""
from __future__ import annotations

from pathlib import Path

from .._common import PathLike, pdf_doc, pymupdf, prepare_output
from ..exceptions import PDFToolkitError

PERMISSION_NOTE = (
    "Copy/print/modify permissions are advisory flags. Compliant readers honour "
    "them, but some tools ignore or strip them, so they are not strong protection. "
    "Only the user (open) password prevents reading the file.")


def protect_pdf(src: PathLike, output: PathLike, user_password: str = "",
                owner_password: str | None = None, allow_print: bool = True,
                allow_copy: bool = True, allow_modify: bool = False,
                allow_annotate: bool = True, password: str | None = None,
                overwrite: bool = False) -> Path:
    """Encrypt with AES-256 and set permissions.

    ``user_password`` is needed to open the file (empty = anyone can open, only
    permissions apply). ``owner_password`` unlocks full rights and is required to
    be non-empty; it defaults to ``user_password`` if that is non-empty. See
    :data:`PERMISSION_NOTE` for the enforcement caveat.
    """
    owner = owner_password or user_password
    if not owner:
        raise PDFToolkitError("Set owner_password (or a user_password) so permissions can be enforced.")
    out = prepare_output(output, overwrite, src)
    perms = pymupdf.PDF_PERM_ACCESSIBILITY
    if allow_print:
        perms |= pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ
    if allow_copy:
        perms |= pymupdf.PDF_PERM_COPY
    if allow_modify:
        perms |= pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ASSEMBLE | pymupdf.PDF_PERM_FORM
    if allow_annotate:
        perms |= pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM
    with pdf_doc(src, password) as doc:
        doc.save(str(out), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=user_password,
                 owner_pw=owner, permissions=perms)
    return out


def decrypt_pdf(src: PathLike, output: PathLike, password: str,
                overwrite: bool = False) -> Path:
    """Write an unencrypted copy of a PDF you can open with ``password``."""
    out = prepare_output(output, overwrite, src)
    with pdf_doc(src, password) as doc:
        doc.save(str(out), encryption=pymupdf.PDF_ENCRYPT_NONE)
    return out


def get_permissions(src: PathLike, password: str | None = None) -> dict:
    """Return ``{is_encrypted, print, copy, modify, annotate}`` booleans for the file."""
    with pdf_doc(src, password) as doc:
        p = doc.permissions
        return {"is_encrypted": bool(doc.is_encrypted or doc.needs_pass),  # is_encrypted flips to False after authenticate()
                "print": bool(p & pymupdf.PDF_PERM_PRINT), "copy": bool(p & pymupdf.PDF_PERM_COPY),
                "modify": bool(p & pymupdf.PDF_PERM_MODIFY),
                "annotate": bool(p & pymupdf.PDF_PERM_ANNOTATE)}
