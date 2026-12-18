"""Step 06, point 10 (security pass of turn 6, ``_remove_touching``, exception of rule 1 for
a shared object, B21): a link and a note, both cited by the /Annots of page 1 and page 2,
both under a pending redaction on page 1 only; page 2 lists the note before the link.

Defect: "Tout appliquer", confirmed, then "Enregistrer": page 2, out of any zone, loses
its link. ``_remove_touching`` walks the shared objects in the order page 2 lists them;
for the note it calls ``_drop_refs`` on the /Annots of page 2 with the whole set of
removed objects, the link still in it, and only then meets the link and keeps it out of
the set. The link, cited by no page any more, is dropped by the save. With page 2 listing
the link first, the same file keeps it (the order alone decides). Distinct from B21,
whose test has one shared object per file.

Expected (rule 1 and its exception, B21: a link that another page cites too is only
detached from the redacted page; a shared note is emptied everywhere): page 2 keeps its
link with its address, whatever the order of its /Annots; the note leaves both pages.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from test_e06_panneau_structure import answer_dialogs, open_path, panel

URI = "mailto:garde-9174@exemple.invalid"
LINK = pymupdf.Rect(72, 200, 272, 220)
NOTE = pymupdf.Point(100, 205)
ZONE = pymupdf.Rect(60, 190, 290, 230)


def shared_pdf(order: str) -> bytes:
    """Two pages with a line of text each; a link and a note created on page 1 and cited
    by the /Annots of page 2 too, in ``order``; a Redact over both on page 1."""
    doc = pymupdf.open()
    for _n in range(2):
        doc.new_page(width=595, height=842)
    first, second = doc[0], doc[1]
    first.insert_text((72, 100), "Page un", fontsize=14, fontname="helv")
    second.insert_text((72, 100), "Page deux", fontsize=14, fontname="helv")
    first.insert_link({"kind": pymupdf.LINK_URI, "from": LINK, "uri": URI})
    first.add_text_annot(NOTE, "Note partagée")
    kinds = {k: x for x, k, _i in first.annot_xrefs()}
    link, note = kinds[pymupdf.PDF_ANNOT_LINK], kinds[pymupdf.PDF_ANNOT_TEXT]
    listed = [note, link] if order == "note_first" else [link, note]
    doc.xref_set_key(second.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in listed) + "]")
    first.add_redact_annot(ZONE)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


@pytest.mark.parametrize("order", ["link_first", "note_first"])
def test_page_two_keeps_its_shared_link_whatever_the_order(page, tmp_path, order, ui):
    path = tmp_path / f"partage-{order}.pdf"
    path.write_bytes(shared_pdf(order))
    # Precondition, read apart on the file: page 2 cites the link and the note of page 1,
    # in the order of the case, shows the link, and the zone of page 1 covers both.
    with pymupdf.open(str(path)) as doc:
        first = {k: x for x, k, _i in doc[0].annot_xrefs() if k != pymupdf.PDF_ANNOT_REDACT}
        second = [x for x, _k, _i in doc[1].annot_xrefs()]
        expected = ([first[pymupdf.PDF_ANNOT_TEXT], first[pymupdf.PDF_ANNOT_LINK]]
                    if order == "note_first"
                    else [first[pymupdf.PDF_ANNOT_LINK], first[pymupdf.PDF_ANNOT_TEXT]])
        if second != expected:
            raise RuntimeError(f"precondition: page 2 does not cite {expected} in order: {second}")
        if [l.get("uri") for l in doc[1].get_links()] != [URI]:
            raise RuntimeError("precondition: page 2 does not show the link")
        zones = [pymupdf.Rect(a.rect) for a in doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        notes = [pymupdf.Rect(a.rect) for a in doc[0].annots(types=[pymupdf.PDF_ANNOT_TEXT])]
        if len(zones) != 1 or not zones[0].contains(LINK) or not zones[0].intersects(notes[0]):
            raise RuntimeError(f"precondition: one zone over the link and the note: {zones}, {notes}")

    open_path(page, path, ui=ui)
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    if len(seen) != 1 or "sera effacé" not in seen[0]:
        raise RuntimeError(f"precondition: one confirmation of the erasing expected: {seen}")
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")

    with pymupdf.open(str(path)) as doc:
        if doc[0].annot_xrefs():
            raise RuntimeError(f"precondition: page 1 still cites {doc[0].annot_xrefs()}")
        notes = [a.info.get("content") for a in doc[1].annots(types=[pymupdf.PDF_ANNOT_TEXT])]
        if notes:
            raise RuntimeError(f"precondition: the shared note stays on page 2: {notes}")
        links = [l.get("uri") for l in doc[1].get_links()]
        assert links == [URI], f"page 2, out of any zone, lost its shared link: {links}"
