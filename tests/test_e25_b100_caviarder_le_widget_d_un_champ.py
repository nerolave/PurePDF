"""Step 25, B100 (found in tour 5): redacting the widget of a field whose value is held above
it keeps that value in the saved file, shown on page 2.

Defect: a root node R (``/T()`` or no /T at all, /FT/Tx, ``/V`` the secret) has the field
« nom » (/T(nom), no /V of its own) as kid; « nom » has two widgets, page 1 and page 2. MuPDF
reads both as « nom » showing the secret, inherited from R up the /Parent chain. The zone
over page 1 erases the value of « nom » (``_forget_value`` of ``app/engine/structure.py``
through ``overlay.field_xrefs``), but R, above the field, is not among its objects: the
saved file keeps the secret on R, and the widget of page 2 shows it. Already so at 4b0af17.

Expected (rule 3 of recipe 25): the value the field reads, its own or that of the nearest
object above it that carries /V, is erased; the saved file keeps it nowhere on the chain of
the field. Another field below that object that read the same value keeps it as its own: the
redaction of « nom » takes nothing from « prenom ».
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, structure

SECRET = "Secret-Haut-77"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
DR = ("/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1"
      "/BaseFont/Helvetica>>>>>>")


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form(root_t: str, sibling: bool) -> tuple[bytes, int]:
    """R (root_t, /V secret) -> « nom » (two widgets, page 1 and 2) [and « prenom », page 2]."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    root = doc.get_new_xref()
    field = doc.get_new_xref()
    kids, annots = [], {0: [], 1: []}
    for n in (0, 1):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]"
                             f"/P {doc.page_xref(n)} 0 R/F 4/Parent {field} 0 R/DA(/Helv 12 Tf 0 g)>>")
        kids.append(x)
        annots[n].append(x)
    doc.update_object(field, f"<</T(nom)/Parent {root} 0 R/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    fields = [field]
    if sibling:
        other = doc.get_new_xref()
        doc.update_object(other, f"<</Type/Annot/Subtype/Widget/Rect[100 500 300 520]"
                                 f"/P {doc.page_xref(1)} 0 R/F 4/Parent {root} 0 R/T(prenom)"
                                 f"/DA(/Helv 12 Tf 0 g)>>")
        annots[1].append(other)
        fields.append(other)
    doc.update_object(root, f"<<{root_t}/FT/Tx/V({SECRET})/Kids[{' '.join(f'{f} 0 R' for f in fields)}]>>")
    for n in (0, 1):
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{' '.join(f'{x} 0 R' for x in annots[n])}]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{root} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open(stream=data)
    doc[0].add_redact_annot(ZONE)
    data = doc.tobytes()
    doc.close()
    return data, root


def _everything(doc: pymupdf.Document) -> str:
    parts = []
    for xref in range(1, doc.xref_length()):
        parts.append(doc.xref_object(xref, compressed=True))
        if doc.xref_is_stream(xref):
            parts.append((doc.xref_stream(xref) or b"").decode("latin-1"))
    return "\n".join(parts)


def _redacted(tmp_path, root_t: str, sibling: bool, expected: list) -> tuple[pymupdf.Document, bytes, int]:
    data, root = _form(root_t, sibling)
    document.open_bytes(data, name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        read = [[(w.field_name, w.field_value) for w in page.widgets()] for page in doc]
        covered = [w.rect.intersects(ZONE) for w in doc[0].widgets()]
        if read != expected or covered != [True]:
            raise PreconditionError(f"the widgets do not read the secret held by the root: {read} {covered}")
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    return pymupdf.open(target), target.read_bytes(), root


@pytest.mark.parametrize("root_t", ["/T()", ""], ids=["root_of_empty_name", "root_without_name"])
def test_redacting_a_field_erases_the_value_it_inherits_from_above(tmp_path, root_t):
    expected = [[("nom", SECRET)], [("nom", SECRET)]]
    out, raw, _root = _redacted(tmp_path, root_t, False, expected)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    kept = SECRET in _everything(out)
    out.close()
    assert not kept and SECRET.encode() not in raw, \
        f"the value of « nom » stays in the saved file (objects {kept}), shown {shown}"


def test_the_other_field_that_read_the_same_value_keeps_it(tmp_path):
    expected = [[("nom", SECRET)], [("nom", SECRET), ("prenom", SECRET)]]
    out, _raw, root = _redacted(tmp_path, "/T()", True, expected)
    shown = [[(w.field_name, w.field_value) for w in page.widgets()] for page in out]
    held = out.xref_get_key(root, "V")
    out.close()
    assert shown == [[], [("nom", ""), ("prenom", SECRET)]] and held == ("null", "null"), \
        f"« nom » keeps the value of the root or « prenom » loses it: shown {shown}, root /V {held}"
