"""Encryption, forms and compression."""
from .compression import compress_pdf
from .encryption import PERMISSION_NOTE, decrypt_pdf, get_permissions, protect_pdf
from .forms import fill_form, list_form_fields

__all__ = ["compress_pdf", "PERMISSION_NOTE", "decrypt_pdf", "get_permissions",
           "protect_pdf", "fill_form", "list_form_fields"]
