"""Step 21: the gestures the first turn did not exercise (recette 21, points 6, 10, 11 and 12).

« Images vers PDF » with a case in progress asks the question of the texts in progress with
« Annuler » (point 10): « Annuler » keeps the document and the case, « Oui » or « Non » open the new
document without any case of the old one. A merge with open cases keeps each case on its page
(point 11), and « Annuler » of a merge that would remove a page bearing a case asks first, refused
then accepted (point 12). The thumbnails show neither a case nor a frame (point 6).

« Fusionner » left the toolbar at step 08 (its place is « Insérer un PDF » after the last page):
the merge is called from the page by Editor.api, as test_e02_inserer_fusionner.py does, so that
the watch of the calls (core.js watchCalls) sees it as a gesture of the page would be seen.
"""

from __future__ import annotations

import base64
import hashlib

import pymupdf
from playwright.sync_api import expect

import test_e02_inserer_fusionner as M
import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e21_pages_et_historique as P
import test_e21_question_en_attente as Q
from fixtures import e02_pdfs as f
from fixtures import e03_pdfs


def images_to_pdf(page, ui):
    with page.expect_file_chooser() as chooser:
        ui.click_command(page, "Images vers PDF")
    chooser.value.set_files(files=[{"name": "photo.png", "mimeType": "image/png", "buffer": f.png_image()}])


def doc_name(page):
    return page.evaluate("Editor.state.doc && Editor.state.doc.name")


def test_images_vers_pdf_with_a_case_asks_annuler_keeps_then_oui_opens_the_new_document(page, ui):
    state = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "En attente image")
    images_to_pdf(page, ui)
    Q.asked(page, "page 1", 1, cancel=True)
    # « Annuler »: nothing done, the document and the case kept
    Q.answer(page, "Annuler")
    page.wait_for_timeout(400)
    assert doc_name(page) == "e19.pdf" and page.evaluate("Editor.state.doc.page_count") == 3
    expect(page.locator(C.CASE)).to_have_count(1)
    expect(page.locator(C.CASE).get_by_label(T.AREA)).to_have_js_property("value", "En attente image")
    assert state["asked"] == []
    ui.open_task(page, "Ajouter")
    assert C.shown_cases(page) == ["En attente image"]
    # again, « Oui »: the case validated, then the question of the changes (accepted), the new document
    images_to_pdf(page, ui)
    Q.asked(page, "page 1", 1, cancel=True)
    Q.answer(page, "Oui")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.name === 'photo.pdf'")
    assert len(state["asked"]) == 1 and "modifications non enregistrées" in state["asked"][0], state["asked"]
    assert page.evaluate("Editor.state.doc.page_count") == 1
    expect(page.locator(C.CASE)).to_have_count(0)
    assert C.editable(page) == []
    ui.open_task(page, "Ajouter")
    expect(page.locator(C.CASE)).to_have_count(0)
    expect(page.locator(C.FRAME).filter(visible=True)).to_have_count(0)  # frames are kept hidden for reuse


def test_images_vers_pdf_non_drops_the_cases_and_opens_the_new_document(page, ui):
    state = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Jeté par Non")
    T._go(page, 1)
    C.lay(page, 0.3, 0.3, "Jeté aussi")
    images_to_pdf(page, ui)
    Q.asked(page, "pages 1 et 2", 2, cancel=True)
    Q.answer(page, "Non")
    page.wait_for_function("Editor.state.doc && Editor.state.doc.name === 'photo.pdf'")
    # the document had no change once the cases were dropped: no question of the changes
    assert state["asked"] == []
    expect(page.locator(C.CASE)).to_have_count(0)
    assert C.editable(page) == []
    ui.open_task(page, "Ajouter")
    expect(page.locator(C.CASE)).to_have_count(0)


def test_a_merge_keeps_each_case_on_its_page_and_annuler_of_it_asks_first(page, ui):
    state = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Sur un")
    T._go(page, 2)
    C.lay(page, 0.3, 0.3, "Sur trois")
    # a merge appends the pages of another PDF: each case stays on its page
    out = M._merge_by_api(page, [("fusion.pdf", e03_pdfs.pages_pdf())])
    assert "info" in out, out
    expect(page.locator(".thumb")).to_have_count(6)
    assert state["asked"] == []
    assert P.on_page(page, 0) == ["Sur un"]
    assert P.on_page(page, 2) == ["Sur trois"]
    assert [P.on_page(page, n) for n in (1, 3, 4, 5)] == [[], [], [], []]
    # a case on a page brought by the merge, then « Annuler » the merge: asked, refused, nothing done
    T._go(page, 4)
    C.lay(page, 0.4, 0.4, "Sur une page fusionnée")
    state["accept"] = False
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    page.locator("#btn-undo").click()
    page.wait_for_timeout(300)
    assert len(state["asked"]) == 1, state["asked"]
    assert "« Annuler » la fusion des documents" in state["asked"][0], state["asked"]
    assert "page 5\u00a0: 1 zone" in state["asked"][0], state["asked"]
    expect(page.locator(".thumb")).to_have_count(6)
    expect(page.locator(C.CASE)).to_have_count(3)
    assert P.on_page(page, 4) == ["Sur une page fusionnée"]
    # accepted: the pages of the merge and their case gone, the other cases on their page
    state["accept"] = True
    page.locator("#viewer").evaluate("() => document.activeElement.blur()")
    page.locator("#btn-undo").click()
    expect(page.locator(".thumb")).to_have_count(3)
    assert len(state["asked"]) == 2
    expect(page.locator(C.CASE)).to_have_count(2)
    assert P.on_page(page, 0) == ["Sur un"]
    assert P.on_page(page, 2) == ["Sur trois"]


IN_THUMBS = ("() => document.querySelectorAll('#thumbnails .e21-case, #thumbnails .e21-frame, "
             "#thumbnails .e19-cover, #thumbnails .e27-input').length")

THUMB = """async (n) => { const img = document.querySelector('.thumb[data-page="' + n + '"] img');
    const r = await fetch(img.currentSrc || img.src);
    const b = new Uint8Array(await r.arrayBuffer()); let s = '';
    for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
    return [img.getAttribute('src'), btoa(s)]; }"""


def thumb_image(page, n):
    """The src of the thumbnail of page `n` (0 based) and the bytes of its image."""
    thumb = page.locator(f'.thumb[data-page="{n}"] img')
    thumb.scroll_into_view_if_needed()
    page.wait_for_function("(el) => el.complete && el.naturalHeight > 0", arg=thumb.element_handle())
    src, data = page.evaluate(THUMB, n)
    return src, base64.b64decode(data)


def frame_pixels(png):
    """How many pixels of the image have the colour of the orange or of the blue frame."""
    pix = pymupdf.Pixmap(png)
    if pix.alpha:
        pix = pymupdf.Pixmap(pix, 0)
    samples, n = pix.samples, pix.n
    found = 0
    for i in range(0, len(samples), n):
        rgb = samples[i:i + 3]
        for want in ((232, 89, 12), (31, 95, 214)):
            if all(abs(a - b) <= 24 for a, b in zip(rgb, want)):
                found += 1
    return found


def test_the_thumbnails_show_neither_a_case_nor_a_frame(page, ui):
    state = C.confirms(page)
    T._open(page, ui)
    C.arm(page, ui)
    C.lay(page, 0.2, 0.2, "Bleu de la page").press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    obj = T._one(page, "Bleu de la page")
    before_src, before = thumb_image(page, 0)
    C.lay(page, 0.4, 0.6, "Orange de la page")
    # on the page: the blue frame and the orange case are seen
    C.frame_matches(page, obj)
    expect(page.locator(C.CASE).filter(visible=True)).to_have_count(1)
    # in the column of thumbnails: no case, no frame, no cover, and the image of page 1 unchanged
    assert page.evaluate(IN_THUMBS) == 0
    after_src, after = thumb_image(page, 0)
    assert after_src == before_src
    assert hashlib.sha256(after).hexdigest() == hashlib.sha256(before).hexdigest()
    assert frame_pixels(after) == 0, "a thumbnail shows the colour of a frame"
    assert state["asked"] == []
