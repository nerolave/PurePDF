"""Step 68, tour 8 ergonomics: deleting a page that carries a calculation turns the PDF red.

Path of the user: a two-page form, its calculations allowed (lock of « Protection »:
« JavaScript autorisé »); page 2 holds one field with its own calculation. The user deletes
page 2 (task « Pages », « Supprimer »). The script of the deleted field stays in the file,
read again as « suspect », trigger « autre endroit du fichier », no field, no page: the
JavaScript goes back to blocked, the red banner says « Ce PDF contient 3 calculs
automatiques et 1 script suspect. Lisez les détails avant de l'activer. » and « Messages »
says « Le contenu du PDF a changé : son JavaScript est de nouveau bloqué ». Nothing suspect
came in: the user only removed a page. The remaining calculations stop, and to get them back
the user must go through « Activer quand même » of a red banner. Same after « Laisser
bloqué »: the banner comes back red with the line « de nouveau bloqué ».

Expected: removing a page adds no script; the scripts left are the three calculations of
page 1, the document is not red, and an allowed JavaScript stays allowed (recette 68, points 1
and 2: the class says what the script does; point 4: the page shows the values computed).
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e68_pdfs as f


def _two_pages() -> bytes:
    """Page 1: the clean form of three calculations; page 2: one more field with its own calculation."""
    doc = pymupdf.open(stream=f.human_scripts_pdf(), filetype="pdf")
    page = doc.new_page(width=595, height=842)
    page.insert_text((50, 40), "Page deux", fontsize=14)
    w = pymupdf.Widget()
    w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
    w.field_name = "total_page_deux"
    w.field_label = "total_page_deux"
    w.rect = pymupdf.Rect(230, 60, 430, 78)
    w.field_value = ""
    page.add_widget(w)
    doc.xref_set_key(w.xref, "AA", "<< /C << /S /JavaScript /JS (AFSimple_Calculate\\(\"SUM\", "
                     "new Array \\(\"produit_b4_l1\"\\)\\);) >> >>")
    return doc.tobytes(garbage=3, deflate=True)


def _state(page):
    return page.evaluate("() => Editor.api('/api/javascript')")


def test_deleting_a_page_with_a_calculation_keeps_the_pdf_allowed_and_not_red(page, ui):
    ui.open_bytes(page, "deux.pdf", _two_pages())
    ui.wait_open(page, "deux.pdf", 2)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    ui.open_task(page, "Protection")
    lock = page.locator("#protection-javascript")
    lock.click()
    expect(lock).to_have_text("JavaScript autorisé")
    # precondition, read apart: four calculations, nothing suspect, allowed
    before = _state(page)
    assert before["allowed"] is True and before["dangerous"] is False, before
    assert [s["class"] for s in before["scripts"]] == ["calculation"] * 4, before["scripts"]

    revision = page.evaluate("() => Editor.state.doc.revision")
    page.evaluate("async () => { await Editor.api('/api/pages/delete', {json: {pages: [1]}}); "
                  "await Editor.refresh(); }")
    page.wait_for_function("(r) => Editor.state.doc.revision !== r", arg=revision)
    expect(page.locator("#doc-pages")).to_have_text("1 page")
    page.wait_for_timeout(800)

    after = _state(page)
    classes = [(s["class"], s["trigger"], s["field"]) for s in after["scripts"]]
    assert not any(c == "suspect" for c, _t, _f in classes), classes
    assert after["dangerous"] is False, after
    assert after["allowed"] is True, after
    expect(page.locator(".message", has_text="de nouveau bloqué")).to_have_count(0)


def test_scripts_of_a_deleted_page_keep_their_class_and_a_stray_action_stays_suspect():
    """The whole category, read by the engine alone: a field and a link of a deleted page keep
    the class of their code (calculation, interaction); an action that belongs to nothing is still
    suspect."""
    from app.engine import javascript

    doc = pymupdf.open(stream=_two_pages(), filetype="pdf")
    doc[1].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(50, 100, 150, 120), "uri": "x"})
    xref = doc[1].get_links()[-1]["xref"]
    doc.xref_set_key(xref, "A", "<< /S /JavaScript /JS (app.alert\\(\"bonjour\"\\);) >>")
    doc.delete_page(1)
    stray = doc.get_new_xref()
    doc.update_object(stray, "<< /S /JavaScript /JS (var a = 1;) >>")
    doc = pymupdf.open("pdf", doc.tobytes())
    found = sorted((s["class"], s["trigger"], s["field"] or "") for s in javascript.analyse(doc))
    assert ("calculation", "calcul", "total_page_deux") in found, found
    assert ("interaction", "lien", "") in found, found
    assert [s for s in found if s[0] == "suspect"] == [("suspect", "autre endroit du fichier", "")], found
