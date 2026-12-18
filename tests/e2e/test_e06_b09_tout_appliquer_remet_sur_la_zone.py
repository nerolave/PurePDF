"""Step 06, point 10 (security pass of the closing): a pending redaction over an e-mail
address that carries a ``mailto:`` link (as Word writes one under each address).

Defect: "Tout appliquer", confirmed, then "Enregistrer": the address is erased from the
text, but ``apply_redactions`` puts the link back on purpose (``textedit.erase``
writes back the links MuPDF removes under the zone). The written file keeps the link
annotation with ``/URI (mailto:<the address>)`` over the blank zone: the redacted
address is still in the file, and a click on the zone still opens it.

Expected (point 10, "le contenu sous ces zones sera effacé"): after applying, no link
of the page under the zone carries the redacted address, and no object of the
written file holds it.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from test_e06_panneau_structure import answer_dialogs, open_path, panel

MAIL = "jean.dupont@exemple.invalid"


def mail_rect(page: pymupdf.Page) -> pymupdf.Rect:
    return next(pymupdf.Rect(w[:4]) for w in page.get_text("words") if w[4] == MAIL)


def link_pdf() -> tuple[bytes, pymupdf.Rect]:
    """One page: "Contact :" on a line, the address alone on the next one with a mailto
    link over it, a Redact annotation (not applied) over the address only."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Contact :", fontsize=12, fontname="helv")
    page.insert_text((72, 130), MAIL, fontsize=12, fontname="helv")
    page.insert_text((72, 300), "Ligne hors zone", fontsize=12, fontname="helv")
    r = mail_rect(page)
    page.insert_link({"kind": pymupdf.LINK_URI, "from": r, "uri": "mailto:" + MAIL})
    zone = pymupdf.Rect(r.x0 - 2, r.y0 - 1, r.x1 + 2, r.y1 + 1)
    page.add_redact_annot(zone)
    data = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return data, zone


def holders(doc: pymupdf.Document) -> list[int]:
    """xrefs whose object or decompressed stream holds MAIL (plain or hex)."""
    forms = [MAIL.encode(), MAIL.encode().hex().encode()]
    found = []
    for xref in range(1, doc.xref_length()):
        try:
            source = doc.xref_object(xref, compressed=True).encode("latin-1", "replace").lower()
        except Exception:  # a free entry of the table
            continue
        stream = ((doc.xref_stream(xref) or b"") if doc.xref_is_stream(xref) else b"").lower()
        if any(f.lower() in source or f.lower() in stream for f in forms):
            found.append(xref)
    return found


def test_apply_all_leaves_no_link_to_the_redacted_address(page, tmp_path, ui):
    data, zone = link_pdf()
    path = tmp_path / "contact.pdf"
    path.write_bytes(data)
    # Precondition, read apart on the file: the address is in the text under the zone
    # and a mailto link to it lies inside the zone.
    with pymupdf.open(str(path)) as doc:
        p = doc[0]
        if MAIL not in p.get_text(clip=zone):
            raise RuntimeError("precondition: the address is not under the zone")
        links = [link for link in p.get_links() if link.get("uri") == "mailto:" + MAIL]
        if len(links) != 1 or not zone.contains(pymupdf.Rect(links[0]["from"])):
            raise RuntimeError(f"precondition: one mailto link inside the zone expected: {links}")
        if not holders(doc):
            raise RuntimeError("precondition: the scan of the objects does not see the address")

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
        p = doc[0]
        if MAIL in p.get_text():
            raise RuntimeError("precondition: the text of the address was not erased")
        if "Ligne hors zone" not in p.get_text():
            raise RuntimeError("precondition: the text out of the zone is gone")
        kept = [link.get("uri") for link in p.get_links() if MAIL in (link.get("uri") or "")]
        assert not kept, f"links of the written file still carrying the redacted address: {kept}"
        assert not holders(doc), f"objects of the written file still holding {MAIL!r}: {holders(doc)}"
