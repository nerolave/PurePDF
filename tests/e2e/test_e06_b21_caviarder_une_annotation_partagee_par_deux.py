"""Step 06, point 10, B21 (review of turn 6, ``_remove_touching``): one link, form field or
note object cited by the /Annots of two pages, a pending redaction over it on page 1 only.

Defect: "Tout appliquer", confirmed, then "Enregistrer": the object is emptied (rule 1 of
``apply_redactions``) though page 2 still cites it, out of any zone: the link of page 2
is lost (``doc[1].get_links() == []``).

Expected (rule 1 and its exception for a shared object):
* link: a link draws nothing, so the object is only detached from page 1; page 2 keeps
  its link with its address. With a zone over it on both pages it goes from both and is
  emptied.
* field, note: they draw what they carry at the same place on both pages (the value, the
  icon), so the content of the zone would stay visible on page 2: emptied anyway, and
  taken out of the /Annots of every page; nothing of it stays in the bytes of the file.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e06_pdfs import file_holders
from test_e06_panneau_structure import answer_dialogs, open_path, panel

SECRET = "Secret-8164"
OBJECT = pymupdf.Rect(72, 200, 272, 220)
ZONE = pymupdf.Rect(60, 190, 290, 230)
URI = f"mailto:{SECRET}@exemple.invalid"


def shared_pdf(kind: str) -> bytes:
    """Two pages, each with a line of text; one object holding SECRET created on page 1
    and cited by the /Annots of page 2 too; a Redact over it on page 1 (and on page 2
    for ``link_both``)."""
    doc = pymupdf.open()
    for _n in range(2):
        doc.new_page(width=595, height=842)
    first, second = doc[0], doc[1]
    first.insert_text((72, 100), "Page un", fontsize=14, fontname="helv")
    second.insert_text((72, 100), "Page deux", fontsize=14, fontname="helv")
    if kind in ("link", "link_both"):
        first.insert_link({"kind": pymupdf.LINK_URI, "from": OBJECT, "uri": URI})
        xref = first.annot_xrefs()[0][0]
    elif kind == "field":
        field = pymupdf.Widget()
        field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        field.field_name = "nom"
        field.field_value = SECRET
        field.rect = OBJECT
        xref = first.add_widget(field).xref
    else:
        xref = first.add_text_annot((OBJECT.x0 + 20, OBJECT.y0 + 4), SECRET).xref
    doc.xref_set_key(second.xref, "Annots", f"[{xref} 0 R]")
    first.add_redact_annot(ZONE)
    if kind == "link_both":
        doc[1].add_redact_annot(ZONE)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def objects(page: pymupdf.Page) -> list[int]:
    return [x for x, k, _i in page.annot_xrefs()
            if k not in (pymupdf.PDF_ANNOT_REDACT, pymupdf.PDF_ANNOT_POPUP)]


@pytest.mark.parametrize("kind", ["link", "link_both", "field", "note"])
def test_apply_all_on_an_object_shared_by_two_pages(page, tmp_path, kind, ui):
    path = tmp_path / f"partage-{kind}.pdf"
    path.write_bytes(shared_pdf(kind))
    # Precondition, read apart on the file: both pages cite the same object, the zone of
    # page 1 covers it, and the bytes hold SECRET.
    with pymupdf.open(str(path)) as doc:
        cited = [objects(doc[0]), objects(doc[1])]
        if len(cited[0]) != 1 or cited[0] != cited[1]:
            raise RuntimeError(f"precondition: one object cited by both pages expected: {cited}")
        zones = [pymupdf.Rect(a.rect) for a in doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        if len(zones) != 1 or not zones[0].contains(OBJECT):
            raise RuntimeError(f"precondition: one zone over the object on page 1 expected: {zones}")
        if kind.startswith("link") and [l.get("uri") for l in doc[1].get_links()] != [URI]:
            raise RuntimeError("precondition: page 2 does not show the link")
    if not file_holders(path.read_bytes(), SECRET):
        raise RuntimeError("precondition: the scan of the bytes does not see the secret")

    open_path(page, path, ui=ui)
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    if len(seen) != 1 or "sera effacé" not in seen[0]:
        raise RuntimeError(f"precondition: one confirmation of the erasing expected: {seen}")
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")

    data = path.read_bytes()
    with pymupdf.open(str(path)) as doc:
        assert not doc[0].annot_xrefs(), f"page 1 still cites {doc[0].annot_xrefs()}"
        assert "Page deux" in doc[1].get_text(), "the text of page 2 is gone"
        if kind == "link":
            assert [l.get("uri") for l in doc[1].get_links()] == [URI], (
                f"page 2, out of any zone, lost its link: {doc[1].get_links()}")
            assert file_holders(data, SECRET), "the address of the link of page 2 left the file"
            return
        assert not doc[1].annot_xrefs(), f"page 2 still cites an emptied object: {doc[1].annot_xrefs()}"
    places = file_holders(data, SECRET)
    assert not places, f"bytes of the written file still holding {SECRET!r}: {places}"
