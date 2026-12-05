"""Interactive (AcroForm) form fields (PyMuPDF)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

from .._common import PathLike, pdf_doc, prepare_output
from ..exceptions import UnsupportedFeatureError


def list_form_fields(src: PathLike, password: str | None = None) -> list[dict]:
    """Return ``{page, name, type, value, choices}`` for each fillable field."""
    out = []
    with pdf_doc(src, password) as doc:
        for page in doc:
            for w in page.widgets() or []:
                out.append({"page": page.number + 1, "name": w.field_name,
                            "type": w.field_type_string, "value": w.field_value,
                            "choices": list(w.choice_values or []) or None})
    return out


def fill_form(src: PathLike, output: PathLike, values: Mapping[str, Any],
              flatten: bool = False, password: str | None = None,
              overwrite: bool = False) -> Path:
    """Fill AcroForm fields by name.

    Text fields take strings, check boxes/radio buttons take ``True``/``False``,
    combo/list boxes take one of their choices. Raises UnsupportedFeatureError if
    the PDF has no fillable fields (e.g. XFA-only or flat "print and fill" forms)
    or if a name in ``values`` does not exist. With ``flatten=True`` fields become
    static page content (no longer editable).
    """
    out = prepare_output(output, overwrite, src)
    with pdf_doc(src, password) as doc:
        widgets = [(p, w) for p in doc for w in (p.widgets() or [])]
        if not widgets:
            raise UnsupportedFeatureError(
                "This PDF has no interactive AcroForm fields (it may be a flat form or "
                "use XFA, which is unsupported).")
        names = {w.field_name for _, w in widgets}
        missing = sorted(set(values) - names)
        if missing:
            raise UnsupportedFeatureError(
                f"Unknown field name(s) {missing}. Available: {sorted(names)}")
        for page, w in widgets:
            if w.field_name in values:
                w.field_value = values[w.field_name]
                w.update()
        if flatten:
            doc.bake(annots=False, widgets=True)
        doc.save(str(out), garbage=3, deflate=True)
    return out
