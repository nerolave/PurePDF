"""B15, step 06, point 10 (ergonomics pass, tour 4): "Tout appliquer" on a page that is cropped
(CropBox not at the origin of the MediaBox, as many scanned PDFs are) and turned by
"Tourner à droite".

Defect: the zone is erased from the text, but the link, the note and the form field
that lie over the zone all stay on the page and in the written file (the link keeps
``/URI (https://secret.invalid)``, the note keeps "Note SECRET", the field keeps its
value). ``structure._annot_rect`` mapped the /Rect of each annotation by
``page.transformation_matrix``, which, on a rotated page, ignores the offset of the
CropBox: the rectangles are compared with the zone at the wrong place (now both stay in the space of the file). Same page not
turned, or turned but not cropped: the rule works.

Expected (rule of commit 72adb4d, and the confirmation "sera effacé, avec les liens,
champs et notes qui touchent ces zones"): after "Tout appliquer", nothing that touches
the zone stays (link, note, field), and what lies out of the zone stays.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e06_panneau_structure import answer_dialogs, open_path, panel

CROP = pymupdf.Rect(40, 50, 500, 700)


def cropped_pdf() -> bytes:
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "SECRET mot", fontsize=12, fontname="helv")
    p.insert_text((72, 400), "LIBRE autre", fontsize=12, fontname="helv")
    s = next(pymupdf.Rect(w[:4]) for w in p.get_text("words") if w[4] == "SECRET")
    o = next(pymupdf.Rect(w[:4]) for w in p.get_text("words") if w[4] == "LIBRE")
    p.insert_link({"kind": pymupdf.LINK_URI, "from": s, "uri": "https://secret.invalid"})
    p.insert_link({"kind": pymupdf.LINK_URI, "from": o, "uri": "https://libre.invalid"})
    p.add_text_annot((s.x1 + 2, s.y0), "Note SECRET")
    p.add_text_annot((o.x1 + 2, o.y0), "Note LIBRE")
    for name, r in (("f_in", s), ("f_out", o)):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.field_value = "valeur " + name
        w.rect = pymupdf.Rect(r.x1 + 30, r.y0, r.x1 + 130, r.y1)
        p.add_widget(w)
    zone = pymupdf.Rect(s.x0 - 2, s.y0 - 2, s.x1 + 140, s.y1 + 2)
    p.set_cropbox(CROP)
    p.add_redact_annot(zone - (CROP.x0, CROP.y0, CROP.x0, CROP.y0))
    data = doc.tobytes()
    doc.close()
    return data


def state(doc: pymupdf.Document) -> dict:
    p = doc[0]
    return {
        "notes": sorted(a.info.get("content", "") for a in p.annots()
                        if a.type[0] != pymupdf.PDF_ANNOT_REDACT),
        "links": sorted(doc.xref_get_key(x, "A/URI")[1] for x, k, _i in p.annot_xrefs()
                        if k == pymupdf.PDF_ANNOT_LINK),
        "fields": sorted(w.field_name for w in p.widgets()),
    }


def test_apply_all_on_a_cropped_turned_page_removes_what_touches_the_zone(page, tmp_path, ui):
    path = tmp_path / "recadree.pdf"
    path.write_bytes(cropped_pdf())
    with pymupdf.open(str(path)) as doc:
        if state(doc) != {"notes": ["Note LIBRE", "Note SECRET"],
                          "links": ["https://libre.invalid", "https://secret.invalid"],
                          "fields": ["f_in", "f_out"]}:
            raise RuntimeError(f"precondition: unexpected page {state(doc)}")
        if "SECRET" not in doc[0].get_text():
            raise RuntimeError("precondition: the secret word is not in the cropped page")

    open_path(page, path, ui=ui)
    revision = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("r => Editor.state.doc.revision > r", arg=revision)
    ui.open_task(page, "Structure")  # back from the task Pages
    expect(panel(page)).to_contain_text("Tout appliquer")
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    assert len(seen) == 1 and "liens, champs et notes" in seen[0], seen
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")

    with pymupdf.open(str(path)) as doc:
        if doc[0].rotation != 90:
            raise RuntimeError(f"precondition: the page was not turned ({doc[0].rotation})")
        if "SECRET" in doc[0].get_text():
            raise RuntimeError("precondition: the zone was not applied over the secret word")
        assert state(doc) == {"notes": ["Note LIBRE"], "links": ["https://libre.invalid"],
                              "fields": ["f_out"]}, state(doc)


def grid_pdf() -> tuple[bytes, set[str]]:
    """A cropped page covered by a grid of notes, a pending Redact over a few of them;
    returns the PDF and the contents of the notes whose rectangle does not cut it."""
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.set_cropbox(CROP)
    zone = pymupdf.Rect(100, 100, 250, 130)
    for x in range(0, 440, 30):
        for y in range(0, 630, 30):
            p.add_text_annot((x, y), f"note {x},{y}")
    outside = {a.info["content"] for a in p.annots() if not a.rect.intersects(zone)}
    p.add_redact_annot(zone)
    data = doc.tobytes()
    doc.close()
    return data, outside


def test_apply_all_on_a_cropped_turned_page_keeps_the_notes_out_of_the_zone(page, tmp_path, ui):
    """Same defect, other face: notes that do not touch the zone (about 150 points below
    it on the page) are removed, a loss of data the confirmation does not announce.

    Expected: every note whose rectangle does not cut the zone stays after "Tout
    appliquer" and "Enregistrer"."""
    data, outside = grid_pdf()
    path = tmp_path / "grille.pdf"
    path.write_bytes(data)
    if len(outside) < 200:
        raise RuntimeError(f"precondition: the grid holds too few notes out of the zone ({len(outside)})")

    open_path(page, path, ui=ui)
    revision = page.evaluate("Editor.state.doc.revision")
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("r => Editor.state.doc.revision > r", arg=revision)
    ui.open_task(page, "Structure")  # back from the task Pages
    expect(panel(page)).to_contain_text("Tout appliquer")
    answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.", timeout=60000)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré", timeout=60000)

    with pymupdf.open(str(path)) as doc:
        if doc[0].rotation != 90:
            raise RuntimeError(f"precondition: the page was not turned ({doc[0].rotation})")
        left = {a.info.get("content", "") for a in doc[0].annots()}
    lost = sorted(outside - left)
    assert not lost, f"{len(lost)} notes out of the zone removed: {lost[:6]}"
