"""Step 06, points 10 and 11 (B11, security pass of the closing): a note or a highlight
whose text carries the redacted word stays on the page after "Tout appliquer".

Rule of ``structure.apply_redactions``: once a zone is applied, nothing that touches it
stays on the page (links, form fields, annotations other than the Redact ones); what
does not touch the zone stays, and Ctrl+Z before saving gives everything back.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e06_panneau_structure import answer_dialogs, open_path, panel, undo_key

MAIL = "jean.dupont@exemple.invalid"
OTHER = "autre.adresse@exemple.invalid"
KEPT_VALUE = "Valeur-hors-zone"
ZONE = pymupdf.Rect(60, 80, 360, 110)


def annot_pdf() -> bytes:
    """One page: the address on a line with a mailto link, a note and a highlight that
    carry it, all inside ZONE (a pending Redact); out of the zone, a link, a filled
    field and a note that must survive."""
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), f"Contact {MAIL}", fontsize=12, fontname="helv")
    p.insert_text((72, 300), f"Ligne hors zone {OTHER}", fontsize=12, fontname="helv")
    r = next(pymupdf.Rect(w[:4]) for w in p.get_text("words") if w[4] == MAIL)
    p.insert_link({"kind": pymupdf.LINK_URI, "from": r, "uri": "mailto:" + MAIL})
    p.add_text_annot((300, 90), "Note " + MAIL)
    hl = p.add_highlight_annot(r)
    hl.set_info(content="Surligne " + MAIL)
    hl.update()
    o = next(pymupdf.Rect(w[:4]) for w in p.get_text("words") if w[4] == OTHER)
    p.insert_link({"kind": pymupdf.LINK_URI, "from": o, "uri": "mailto:" + OTHER})
    p.add_text_annot((400, 400), "Note hors zone")
    field = pymupdf.Widget()
    field.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    field.field_name = "garde"
    field.field_value = KEPT_VALUE
    field.rect = pymupdf.Rect(72, 500, 272, 520)
    p.add_widget(field)
    p.add_redact_annot(ZONE)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data


def holders(doc: pymupdf.Document, text: str) -> list[int]:
    """xrefs whose object or decompressed stream holds ``text`` (plain or hex)."""
    forms = [text.encode().lower(), text.encode().hex().encode()]
    found = []
    for xref in range(1, doc.xref_length()):
        try:
            source = doc.xref_object(xref, compressed=True).encode("latin-1", "replace").lower()
        except Exception:  # a free entry of the table
            continue
        stream = ((doc.xref_stream(xref) or b"") if doc.xref_is_stream(xref) else b"").lower()
        if any(f in source or f in stream for f in forms):
            found.append(xref)
    return found


def state(doc: pymupdf.Document) -> dict:
    """What the page carries: annotation kinds and texts, link URIs, field values."""
    p = doc[0]
    return {
        "annots": sorted((a.type[1], a.info.get("content", "")) for a in p.annots()),
        "links": sorted(doc.xref_get_key(x, "A/URI")[1] for x, k, _i in p.annot_xrefs()
                        if k == pymupdf.PDF_ANNOT_LINK),
        "fields": sorted((w.field_name, w.field_value) for w in p.widgets()),
    }


def check_precondition(path) -> dict:
    with pymupdf.open(str(path)) as doc:
        before = state(doc)
        if before["annots"] != sorted([("Text", "Note " + MAIL), ("Highlight", "Surligne " + MAIL),
                                       ("Text", "Note hors zone"), ("Redact", "")]):
            raise RuntimeError(f"precondition: unexpected annotations {before['annots']}")
        if len(before["links"]) != 2 or before["fields"] != [("garde", KEPT_VALUE)]:
            raise RuntimeError(f"precondition: two links and the kept field expected: {before}")
        if not holders(doc, MAIL):
            raise RuntimeError("precondition: the scan of the objects does not see the address")
    return before


def apply_all(page) -> list:
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    if len(seen) != 1:
        raise RuntimeError(f"precondition: one confirmation expected: {seen}")
    return seen


def test_apply_all_removes_what_touches_the_zone_and_keeps_the_rest(page, tmp_path, ui):
    path = tmp_path / "notes.pdf"
    path.write_bytes(annot_pdf())
    check_precondition(path)

    open_path(page, path, ui=ui)
    apply_all(page)
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")

    with pymupdf.open(str(path)) as doc:
        after = state(doc)
        assert after["annots"] == [("Text", "Note hors zone")], after["annots"]
        assert after["links"] == [f"mailto:{OTHER}"], after["links"]
        assert after["fields"] == [("garde", KEPT_VALUE)], after["fields"]
        assert OTHER in doc[0].get_text(), "the text out of the zone is gone"
        assert not holders(doc, MAIL), f"objects of the written file still holding {MAIL!r}"


def test_ctrl_z_gives_back_what_the_zone_removed(page, tmp_path, ui):
    path = tmp_path / "notes_annuler.pdf"
    path.write_bytes(annot_pdf())
    before = check_precondition(path)

    open_path(page, path, ui=ui)
    apply_all(page)
    with document.locked() as doc:
        applied = state(doc)
    if applied["annots"] != [("Text", "Note hors zone")]:
        raise RuntimeError(f"precondition: the zone was not applied with its rule: {applied}")
    undo_key(page, "Control+z")
    expect(panel(page)).not_to_contain_text("Aucun caviardage en attente.")
    with document.locked() as doc:
        assert state(doc) == before
        assert MAIL in doc[0].get_text()
