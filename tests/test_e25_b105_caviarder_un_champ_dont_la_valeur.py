"""Step 25, security pass of tour 5: redacting a field whose own /V hides the /V of an
object above it shows that older value on page 2 of the saved file.

Defect: a root R (``/T()``, or a named /T(a)) carries /V « Ancien-Secret »; its kid, the
field « nom » (/T(nom)), has two widgets, page 1 and page 2, and its own /V that hides
the value of R. The same file comes out of the application itself: « nom » inherits the
value of R, the user types « Nouveau » in it (``overlay.set_field`` writes /V on « nom »
and leaves R as it was). The zone over page 1 erases the value of « nom »
(``_forget_value`` of ``app/engine/structure.py``), but ``_holder`` of
``app/engine/overlay.py`` stops at « nom », which carries a /V: R is not among the objects
of the field. Once « nom » has no /V, it reads the value of R again: the widget of
page 2 of the saved file shows « Ancien-Secret », and the bytes keep it.

Expected (rule 3 of recipe 25): the field a zone covers loses its value everywhere; once
redacted, none of its widgets shows a value, and the value it read before the redaction,
nor the one an erasure lets come through from above, stays anywhere on its chain.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, overlay, structure

SECRET = "Ancien-Secret-25"
ZONE = pymupdf.Rect(90, 110, 310, 150)  # page 1, over the widget at [100 700 300 720] of the file
DR = ("/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1"
      "/BaseFont/Helvetica>>>>>>")


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _form(root_t: str, own_value: str) -> tuple[bytes, int]:
    """R (root_t, /V secret) -> « nom » (own_value, two widgets, page 1 and 2)."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    root, field = doc.get_new_xref(), doc.get_new_xref()
    kids = []
    for n in (0, 1):
        x = doc.get_new_xref()
        doc.update_object(x, f"<</Type/Annot/Subtype/Widget/Rect[100 700 300 720]"
                             f"/P {doc.page_xref(n)} 0 R/F 4/Parent {field} 0 R/DA(/Helv 12 Tf 0 g)>>")
        doc.xref_set_key(doc.page_xref(n), "Annots", f"[{x} 0 R]")
        kids.append(x)
    doc.update_object(field, f"<</T(nom)/Parent {root} 0 R{own_value}/Kids[{kids[0]} 0 R {kids[1]} 0 R]>>")
    doc.update_object(root, f"<<{root_t}/FT/Tx/V({SECRET})/Kids[{field} 0 R]>>")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", f"<</Fields[{root} 0 R]{DR}>>")
    data = doc.tobytes()
    doc.close()
    return data, kids[0]


def _read(doc: pymupdf.Document) -> list:
    return [[w.field_value for w in page.widgets()] for page in doc]


def _redact_and_save(tmp_path) -> tuple[list, bool, bytes]:
    with document.locked() as doc:
        doc[0].add_redact_annot(ZONE)
    structure.apply_redactions(0, document.info()["revision"])
    target = tmp_path / "caviarde.pdf"
    document.save(str(target))
    out = pymupdf.open(target)
    shown = _read(out)
    kept = any(SECRET in out.xref_object(x, compressed=True) for x in range(1, out.xref_length()))
    out.close()
    return shown, kept, target.read_bytes()


@pytest.mark.parametrize("root_t", ["/T()", "/T(a)"], ids=["root_of_empty_name", "named_root"])
def test_redacting_a_field_typed_over_does_not_bring_back_the_former_value(tmp_path, root_t):
    data, w1 = _form(root_t, "")
    document.open_bytes(data, name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        if _read(doc) != [[SECRET], [SECRET]]:
            raise PreconditionError(f"« nom » does not read the value of the root: {_read(doc)}")
    document.apply("set_field", lambda d: overlay.set_field(d, page=0, xref=w1, value="Nouveau"))
    with document.locked() as doc:
        if _read(doc) != [["Nouveau"], ["Nouveau"]]:
            raise PreconditionError(f"the value typed is not read on both widgets: {_read(doc)}")
    shown, kept, raw = _redact_and_save(tmp_path)
    assert shown == [[], [""]] and not kept and SECRET.encode() not in raw, \
        f"the redacted field shows the former value of its root: shown {shown}, in the objects {kept}"


@pytest.mark.parametrize("root_t", ["/T()", "/T(a)"], ids=["root_of_empty_name", "named_root"])
def test_redacting_a_field_whose_own_value_hides_the_root_shows_nothing(tmp_path, root_t):
    data, _w1 = _form(root_t, "/V(Visible)")
    document.open_bytes(data, name="formulaire.pdf", discard=True)
    with document.locked() as doc:
        if _read(doc) != [["Visible"], ["Visible"]]:
            raise PreconditionError(f"« nom » does not read its own value: {_read(doc)}")
    shown, kept, raw = _redact_and_save(tmp_path)
    assert shown == [[], [""]] and not kept and SECRET.encode() not in raw, \
        f"the redacted field shows the value of its root: shown {shown}, in the objects {kept}"
