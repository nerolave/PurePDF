"""Step 06, point 10, B19 (security pass of turn 5, targeted on ``_zones``): a Redact
annotation that marks two words by /QuadPoints, the array being an indirect object
(``/QuadPoints 12 0 R``, legal in PDF), or each of its numbers being one, its /Rect the
box around both quads.

Defect: "Tout appliquer", confirmed: MuPDF reads the two quads through the reference
(``annot.vertices`` has 8 points), but ``_zones`` now also wants the raw numbers of the
file and gets none from a reference, so it falls back to the whole /Rect. Everything in
the box around the two marked words is erased, the words between them the user never
marked included. Before turn 4 the zone was the quads (``annot.vertices``).

Expected (point 10: hors des zones, le texte et les rectangles des mots restent; a number
is read through a reference): only the two marked words are erased, from the text of the
page and from the bytes of the written file; the other words of both lines stay.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures.e06_pdfs import file_holders
from test_e06_panneau_structure import answer_dialogs, open_path, panel

KEPT = ["MOTGARDE1", "BBBB", "CCCC", "MOTGARDE2"]
MARKED = ["AAAA", "DDDD"]


def indirect_quads_pdf(form: str) -> bytes:
    """Two lines; a Redact whose two quads mark AAAA (start of line 1) and DDDD (end of
    line 2), the /QuadPoints moved into an object of its own (``array``), or each of its
    numbers moved into an object of its own (``numbers``)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "AAAA MOTGARDE1 BBBB", fontsize=12, fontname="helv")
    page.insert_text((72, 120), "CCCC MOTGARDE2 DDDD", fontsize=12, fontname="helv")
    words = {w[4]: pymupdf.Rect(w[:4]) for w in page.get_text("words")}
    annot = page.add_redact_annot(words["AAAA"].quad)
    height = page.rect.height
    numbers = []
    for r in (words["AAAA"], words["DDDD"]):
        x0, y0, x1, y1 = r.x0, height - r.y1, r.x1, height - r.y0
        numbers += [x0, y1, x1, y1, x0, y0, x1, y0]
    box = words["AAAA"] | words["DDDD"]
    doc.xref_set_key(annot.xref, "Rect",
                     f"[{box.x0:.2f} {height - box.y1:.2f} {box.x1:.2f} {height - box.y0:.2f}]")
    if form == "array":
        quads = doc.get_new_xref()
        doc.update_object(quads, "[" + " ".join(f"{n:.2f}" for n in numbers) + "]")
        doc.xref_set_key(annot.xref, "QuadPoints", f"{quads} 0 R")
    else:
        refs = []
        for n in numbers:
            x = doc.get_new_xref()
            doc.update_object(x, f"{n:.2f}")
            refs.append(f"{x} 0 R")
        doc.xref_set_key(annot.xref, "QuadPoints", "[" + " ".join(refs) + "]")
    data = doc.tobytes(garbage=0, deflate=True)
    doc.close()
    return data


@pytest.mark.parametrize("form", ["array", "numbers"])
def test_apply_all_erases_only_the_quads_read_through_a_reference(page, tmp_path, form, ui):
    path = tmp_path / f"quadpoints-indirects-{form}.pdf"
    path.write_bytes(indirect_quads_pdf(form))
    # Precondition, read apart on the file: the /QuadPoints is a reference (or holds
    # references), MuPDF reads two quads through it, they cover AAAA and DDDD and none
    # of the KEPT words; every word is in the bytes of the file.
    with pymupdf.open(str(path)) as doc:
        p = doc[0]
        words = {w[4]: pymupdf.Rect(w[:4]) for w in p.get_text("words")}
        redacts = list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        raw = doc.xref_get_key(redacts[0].xref, "QuadPoints") if len(redacts) == 1 else None
        if raw is None or (raw[0] != "xref" if form == "array" else " R" not in raw[1]):
            raise RuntimeError(f"precondition: one Redact whose /QuadPoints is indirect expected: {raw}")
        points = redacts[0].vertices or []
        if len(points) != 8:
            raise RuntimeError(f"precondition: two quads read by MuPDF expected: {points}")
        quads = [pymupdf.Quad(points[i:i + 4]).rect for i in (0, 4)]
        if not (quads[0].intersects(words["AAAA"]) and quads[1].intersects(words["DDDD"])):
            raise RuntimeError(f"precondition: the quads do not mark AAAA and DDDD: {quads}")
        if any(q.intersects(words[k]) for q in quads for k in KEPT):
            raise RuntimeError("precondition: a quad touches a word that must stay")
    before = path.read_bytes()
    if [w for w in KEPT + MARKED if not file_holders(before, w)]:
        raise RuntimeError("precondition: the scan of the bytes does not see every word")

    open_path(page, path, ui=ui)
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    if len(seen) != 1 or "sera effacé" not in seen[0]:
        raise RuntimeError(f"precondition: one confirmation of the erasing expected: {seen}")
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")

    after = path.read_bytes()
    with pymupdf.open(str(path)) as doc:
        text = doc[0].get_text()
        if "AAAA" in text or "DDDD" in text:
            raise RuntimeError(f"precondition: the marked words were not erased: {text!r}")
        lost = [k for k in KEPT if k not in text]
        assert not lost, f"words out of the marked quads erased: {lost}, text left: {text!r}"
    assert not [w for w in MARKED if file_holders(after, w)], "a marked word stays in the bytes"
    lost = [w for w in KEPT if not file_holders(after, w)]
    assert not lost, f"words out of the marked quads gone from the bytes of the file: {lost}"
