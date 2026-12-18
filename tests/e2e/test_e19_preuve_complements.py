"""Step 19 from the page, complements of the proof (recette 19, points 1, 4 to 7 and 9 to 12).

The tests of tests/e2e/test_e19_texte_reeditable.py drive each gesture once; these drive
what the review of the tests found missing: a case open when the page or the document
changes (point 9), the gestures of pages from the page and their undo (point 10), the
thumbnail, the print view and the extraction (point 11), « Enregistrer » into the file of
the document (point 12), the refusals and Ctrl+Entrée (point 1), the handle « Déplacer »
(point 6), and the renderings that prove « no duplicate » under the case (point 4) and
« exactly as before » after Échap (point 5).

Renderings are read from the server (/api/document/page/N.png, the image the page shows)
or from the screen; the texts are red (#c81e1e), the fixture pages hold black text only,
so a red pixel is a pixel of a text of the editor.
"""

from __future__ import annotations

import base64

import httpx
import pymupdf
import pytest
from playwright.sync_api import expect

import test_e17_impression_page as P
import test_e19_texte_reeditable as T
from fixtures import e02_pdfs as f
from fixtures import e03_pdfs

COVER = ".e19-cover"


def _red(pix: pymupdf.Pixmap, box=None) -> int:
    """Red pixels of ``pix`` (within ``box``, pixels x0, y0, x1, y1, when given)."""
    data, n, w, h = pix.samples, pix.n, pix.width, pix.height  # samples is a copy: read once
    x0, y0, x1, y1 = box if box is not None else (0, 0, w, h)
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(w, int(x1) + 1), min(h, int(y1) + 1)
    count = 0
    for y in range(y0, y1):
        row = y * w * n
        for x in range(x0, x1):
            i = row + x * n
            if data[i] > 120 and data[i] - max(data[i + 1], data[i + 2]) > 50:  # antialiased red too
                count += 1
    return count


def _render(server, page_no=0, zoom=2.0) -> bytes:
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.get(f"/api/document/page/{page_no}.png", params={"zoom": zoom})
        assert r.status_code == 200, r.text
        return r.content


def _list(server) -> list:
    """The texts of the editor, read by the route (never through the page)."""
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        return [o for o in client.post("/api/textlayer/list", json={}).json()["objects"] if o["editable"]]


def _info(server) -> dict:
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        return client.get("/api/document").json()


def _fetched(page, src) -> pymupdf.Pixmap:
    """The image the page loads from ``src`` (same origin, token in the address)."""
    data = page.evaluate("""async (src) => {
        const b = new Uint8Array(await (await fetch(src)).arrayBuffer());
        let s = ''; for (const c of b) s += String.fromCharCode(c); return btoa(s); }""", src)
    return pymupdf.Pixmap(base64.b64decode(data))


def _shown(page, selector) -> pymupdf.Pixmap:
    """The pixels of the image ``selector`` as the page holds it (drawn on a canvas, not fetched again)."""
    data = page.evaluate("""(sel) => { const i = document.querySelector(sel);
        const c = document.createElement('canvas'); c.width = i.naturalWidth; c.height = i.naturalHeight;
        c.getContext('2d').drawImage(i, 0, 0); return c.toDataURL('image/png').split(',')[1]; }""", selector)
    return pymupdf.Pixmap(base64.b64decode(data))


def _zone(obj, page_width, pix_width, rotation=0, margin=2):
    """The rectangle of ``obj`` in pixels of an image of its page ``pix_width`` wide (page not turned)."""
    assert rotation == 0
    s = pix_width / page_width
    r = obj["rect"]
    return (r[0] * s - margin, r[1] * s - margin, r[2] * s + margin, r[3] * s + margin)


def _reopen(page, obj):
    T._hover(page, obj)
    page.mouse.click(*T._centre(page, obj))
    expect(page.get_by_label(T.AREA)).to_have_js_property("value", obj["settings"]["text"])


def _questions(page):
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    return asked


def _abandon(page):
    """Step 21 (recette 21, point 8): opening another document asks « Appliquer les textes en
    attente ? »; « Non » drops the inputs, then the document opens, so that the rest of point 9
    holds as it did. (Step 20 asked the three-choice question here; step 21 removed it.)"""
    page.locator("#input-dialog").get_by_role("button", name="Non", exact=True).click()


def _go_keeping(page, number):
    """Step 21 (recette 21, point 6): another page asks nothing; the cases wait on their page."""
    page.locator(f'.thumb[data-page="{number}"]').click()
    expect(page.locator("#page-image")).to_have_attribute("data-page", str(number))
    expect(page.locator("#input-dialog")).to_be_hidden()


def _close_shown(page):
    """Échap in each case shown on the current page closes it, nothing written."""
    while page.locator(f"{T.BLOCK}:visible").count():
        page.locator(f"{T.BLOCK}:visible").first.get_by_label(T.AREA).focus()
        page.keyboard.press("Escape")
        page.wait_for_timeout(100)


# ---- point 9: a case open when the page or the document changes ------------------------------

def test_point9_open_case_goes_as_a_new_block_goes_on_a_change_of_page_and_of_document(page, server, ui,
                                                                                        tmp_path):
    asked = _questions(page)
    T._open(page, ui)
    T._add(page, ui, "Gardé")
    obj = T._one(page, "Gardé")
    # a new block today: typed, then another page: it waits on page 1, nothing written
    ui.command(page, "Texte").click()
    T._click_at(page, 0.6, 0.8)
    page.get_by_label(T.AREA).fill("Neuf jamais validé")
    before = (_info(server)["revision"], _render(server))
    _go_keeping(page, 1)
    expect(page.locator(T.BLOCK)).to_have_count(1)
    expect(page.locator(T.BLOCK)).to_be_hidden()
    new_block = (list(asked), _info(server)["revision"])
    # a reopened case, a changed content and size, then another page: the same
    T._go(page, 0)
    _close_shown(page)
    ui.command(page, "Texte").click()
    _reopen(page, obj)
    page.get_by_label(T.AREA).fill("Changé")
    page.get_by_role("spinbutton", name="Taille").fill("40")
    _go_keeping(page, 1)
    expect(page.locator(T.BLOCK)).to_have_count(1)
    expect(page.locator(T.BLOCK)).to_be_hidden()
    expect(page.locator(COVER)).to_be_hidden()
    assert (list(asked), _info(server)["revision"]) == new_block == ([], before[0])
    assert _list(server) == [obj]
    assert _render(server) == before[1], "the page is not drawn as before"
    # back on its page, Échap gives the text back; it is retouchable again
    T._go(page, 0)
    _close_shown(page)
    expect(page.locator(COVER)).to_have_count(0)
    _reopen(page, obj)
    page.keyboard.press("Escape")
    # a change of document: the first one saved, its case open with a change, another opened
    target = tmp_path / "premier.pdf"
    T._save_as(page, target)
    saved = target.read_bytes()
    _reopen(page, obj)
    page.get_by_label(T.AREA).fill("Changé avant l'autre document")
    ui.open_bytes(page, "autre.pdf", e03_pdfs.pages_pdf())
    _abandon(page)
    ui.wait_open(page, "autre.pdf", 3)
    expect(page.locator(T.BLOCK)).to_have_count(0)
    expect(page.locator(COVER)).to_have_count(0)
    assert asked == [] and target.read_bytes() == saved
    assert _list(server) == []
    T._open(page, ui, saved, name="premier-rouvert.pdf")
    assert [o["settings"] for o in _list(server)] == [obj["settings"]]


# ---- point 10: gestures of pages from the page, then a retouch, then their undo ---------------

def _wait_list(page, server, check, what):
    for _ in range(50):
        got = _list(server)
        if check(got):
            return got
        page.wait_for_timeout(100)
    raise AssertionError(f"{what}: {got}")


def test_point10_turn_delete_move_pages_then_retouch_and_undo(page, server, ui):
    T._open(page, ui)
    T._go(page, 2)
    T._add(page, ui, "Suivi", 0.3, 0.3)
    obj = T._one(page, "Suivi")
    assert obj["page"] == 2
    # another page turned: the text stays as it is
    T._go(page, 0)
    ui.command(page, "Tourner à droite").click()
    page.wait_for_function("Editor.state.doc.pages[0].rotation === 90")
    assert _list(server) == [obj]
    # another page deleted: the text follows its page (index 2 -> 1)
    T._go(page, 1)
    ui.command(page, "Supprimer").click()
    expect(page.locator(".thumb")).to_have_count(2)
    moved = _wait_list(page, server, lambda g: len(g) == 1 and g[0]["page"] == 1, "after the deletion")
    assert moved[0]["settings"] == obj["settings"] and moved[0]["rect"] == obj["rect"]
    # its page moved before the first one (index 1 -> 0)
    f.thumb(page, 2).drag_to(f.thumb(page, 1), target_position={"x": 20, "y": 4})
    moved = _wait_list(page, server, lambda g: len(g) == 1 and g[0]["page"] == 0, "after the move")
    assert moved[0]["settings"] == obj["settings"] and moved[0]["rect"] == obj["rect"]
    # retouched and validated on the page that moved: it does not jump
    T._go(page, 0)
    _reopen(page, moved[0])
    page.get_by_label(T.AREA).fill("Suivi retouché")
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte modifié.")
    edited = T._one(page, "Suivi retouché")
    assert (edited["page"], edited["settings"]["x"], edited["settings"]["y"]) == (0, obj["settings"]["x"],
                                                                                obj["settings"]["y"])
    assert abs(edited["rect"][0] - obj["rect"][0]) < 0.5 and abs(edited["rect"][1] - obj["rect"][1]) < 0.5
    # Ctrl+Z: the retouch, then the move, then the deletion, one gesture at a time
    page.evaluate("document.activeElement && document.activeElement.blur()")
    page.keyboard.press("Control+z")
    _wait_list(page, server, lambda g: [o["settings"]["text"] for o in g] == ["Suivi"] and g[0]["page"] == 0,
               "after undoing the retouch")
    page.keyboard.press("Control+z")
    _wait_list(page, server, lambda g: len(g) == 1 and g[0]["page"] == 1, "after undoing the move")
    page.keyboard.press("Control+z")
    back = _wait_list(page, server, lambda g: len(g) == 1 and g[0]["page"] == 2, "after undoing the deletion")
    assert back == [obj]
    expect(page.locator(".thumb")).to_have_count(3)
    # given back by the history, it is retouched again
    T._go(page, 2)
    _reopen(page, obj)


# ---- point 11: thumbnail, print view, extraction --------------------------------------------

def test_point11_thumbnail_print_and_extraction_show_the_text(page, server, ui, tmp_path):
    T._open(page, ui)
    T._add(page, ui, "Imprimé")
    obj = T._one(page, "Imprimé")
    width = T._doc(page)["pages"][0]["width"]
    # the thumbnail of the page as the page shows it, at the revision of the text
    revision = T._doc(page)["revision"]
    # step 42, point 8: the thumbnail carries the revision of its page
    page_rev = T._doc(page)["page_revisions"][0]
    page.wait_for_function("(r) => { const i = document.querySelector('.thumb[data-page=\"0\"] img');"
                           " return i && i.src.includes('page_rev=' + r + '&') && i.complete && i.naturalWidth > 0; }",
                           arg=page_rev)
    pix = _shown(page, '.thumb[data-page="0"] img')
    inside = _red(pix, _zone(obj, width, pix.width))
    assert inside > 5 and _red(pix) - inside <= 2, (inside, _red(pix))
    # the print view (step 17): window.print replaced by a counter
    P._install(page)
    page.get_by_role("button", name="Imprimer", exact=True).click()
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    prints = P._wait_prints(page, 1)
    assert len(prints) == 1 and prints[0]["loaded"] and len(prints[0]["srcs"]) == 3
    assert f"&rev={revision}&" in prints[0]["srcs"][0], prints[0]["srcs"][0]
    pix = _fetched(page, prints[0]["srcs"][0])
    inside = _red(pix, _zone(obj, width, pix.width))
    assert inside > 50 and _red(pix) - inside <= 5, (inside, _red(pix))
    # the extraction of the page (step 02): the file written carries the text, drawn and readable
    f.thumb(page, 1).click()
    f.thumb(page, 1).click(button="right")
    page.get_by_role("menuitem", name="Enregistrer dans un nouveau PDF", exact=True).click()
    out = tmp_path / "extrait.pdf"
    f.answer_path(page, out)
    f.wait_message(page, "success", "1 page enregistrée dans " + str(out))
    doc = pymupdf.open(out)
    try:
        assert "Imprimé" in doc[0].get_text()
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(2, 2))
        inside = _red(pix, _zone(obj, doc[0].rect.width, pix.width))
        assert inside > 50 and _red(pix) - inside <= 5, (inside, _red(pix))
    finally:
        doc.close()


# ---- point 12: « Enregistrer » into the file of the document ------------------------------------

def test_point12_enregistrer_writes_the_last_state_and_the_texts_stay_retouchable(page, server, ui, tmp_path):
    T._open(page, ui)
    T._add(page, ui, "Premier état")
    target = tmp_path / "e19-enregistrer.pdf"
    T._save_as(page, target)
    obj = T._one(page, "Premier état")
    _reopen(page, obj)
    page.get_by_label(T.AREA).fill("Dernier état")
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte modifié.")
    last = T._one(page, "Dernier état")
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer", exact=True).click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    expect(page.locator("#doc-modified")).to_be_hidden()
    text = pymupdf.open(target)[0].get_text()
    assert "Dernier état" in text and "Premier" not in text
    # still retouchable after the save, and in the file reopened
    _reopen(page, last)
    page.keyboard.press("Escape")
    T._open(page, ui, target.read_bytes(), name="rouvert.pdf")
    assert [o["settings"] for o in _list(server)] == [last["settings"]]
    _reopen(page, _list(server)[0])


# ---- point 1: refusals leave nothing, Ctrl+Entrée validates ------------------------------------

def test_point1_refusals_leave_nothing_and_ctrl_enter_validates(page, server, ui):
    T._open(page, ui)
    revision = _info(server)["revision"]
    ui.command(page, "Texte").click()
    T._click_at(page, 0.3, 0.3)
    expect(page.locator(T.BLOCK)).to_be_visible()
    page.get_by_label(T.AREA).fill("   ")
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.error", has_text="Le texte est vide")).to_have_count(1)
    page.get_by_label(T.AREA).fill("Trop grand")
    page.get_by_role("spinbutton", name="Taille").fill("500")
    page.get_by_label(T.AREA).focus()
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.error", has_text="La taille doit être comprise entre 2 et 144 points")
           ).to_have_count(1)
    expect(page.locator(T.BLOCK)).to_have_count(1)  # the block stays to correct the text
    assert _info(server)["revision"] == revision and _list(server) == []
    page.get_by_role("spinbutton", name="Taille").fill("24")
    page.get_by_label(T.AREA).focus()
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
    assert [o["settings"]["text"] for o in _list(server)] == ["Trop grand"]
    assert _info(server)["undo_label"] == "Ajout de texte"


# ---- point 6: the handle « Déplacer » of the case ------------------------------------------------

def test_point6_move_by_the_handle_of_the_case(page, server, ui):
    T._open(page, ui)
    T._add(page, ui, "Par la poignée")
    obj = T._one(page, "Par la poignée")
    _reopen(page, obj)
    grip = page.locator(T.BLOCK + " .e03-grip")
    expect(grip).to_have_text("Déplacer")
    g = grip.bounding_box()
    x, y = g["x"] + g["width"] / 2, g["y"] + g["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 30, y + 20)
    page.mouse.move(x + 60, y + 40)
    page.mouse.up()
    page.get_by_label(T.AREA).focus()
    page.keyboard.press("Control+Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte déplacé.")
    assert _info(server)["undo_label"] == "Déplacement du texte"
    moved = T._one(page, "Par la poignée")
    s = page.locator("#page-image").bounding_box()["width"] / T._doc(page)["pages"][0]["width"]
    assert abs(moved["settings"]["x"] - obj["settings"]["x"] - 60 / s) < 2
    assert abs(moved["settings"]["y"] - obj["settings"]["y"] - 40 / s) < 2
    assert {k: v for k, v in moved["settings"].items() if k not in ("x", "y")} == \
        {k: v for k, v in obj["settings"].items() if k not in ("x", "y")}


# ---- reinforcements of points 4, 5 and 7 ------------------------------------------------------

def test_delete_key_in_the_field_of_the_case_deletes_nothing(page, server, ui):
    T._open(page, ui)
    T._add(page, ui, "Pas supprimé")
    obj = T._one(page, "Pas supprimé")
    revision = _info(server)["revision"]
    _reopen(page, obj)
    area = page.get_by_label(T.AREA)
    area.focus()
    page.keyboard.press("Home")
    page.keyboard.press("Delete")
    expect(area).to_have_js_property("value", "as supprimé")  # a letter went, in the field
    page.wait_for_timeout(800)  # a request sent by the key would be answered by now
    expect(page.locator(T.BLOCK)).to_have_count(1)
    assert _info(server)["revision"] == revision and _list(server) == [obj]
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert _info(server)["revision"] == revision and _list(server) == [obj]


def test_no_duplicate_under_the_case_and_escape_renders_exactly_as_before(page, server, ui):
    T._open(page, ui)
    T._add(page, ui, "Sans doublon")
    obj = T._one(page, "Sans doublon")
    before = _render(server)
    x0, y0, x1, y1 = T._shown_box(page, obj)
    clip = {"x": x0 - 2, "y": y0 - 2, "width": x1 - x0 + 4, "height": y1 - y0 + 4}
    page.mouse.move(5, 5)
    shown = _red(pymupdf.Pixmap(page.screenshot(clip=clip)))
    assert shown > 50, shown  # precondition: the text is drawn on the screen
    _reopen(page, obj)
    expect(page.locator(COVER)).to_be_visible()
    page.wait_for_function("() => { const i = document.querySelector('.e19-cover img');"
                           " return i && i.complete && i.naturalWidth > 0; }")
    page.get_by_label(T.AREA).fill("Autre contenu")
    page.get_by_role("spinbutton", name="Taille").fill("12")
    # the case itself left out of the capture: what lies under it on the screen
    page.evaluate("document.querySelector('.e03-text').style.visibility = 'hidden'")
    under = _red(pymupdf.Pixmap(page.screenshot(clip=clip)))
    page.evaluate("document.querySelector('.e03-text').style.visibility = ''")
    assert under == 0, f"{under} red pixels of the old drawing under the case"
    page.keyboard.press("Escape")
    expect(page.locator(T.BLOCK)).to_have_count(0)
    expect(page.locator(COVER)).to_have_count(0)
    assert _render(server) == before, "the page is not rendered exactly as before Échap"
    page.wait_for_function("() => { const i = document.getElementById('page-image');"
                           " return i.complete && i.naturalWidth > 0; }")
    assert _red(pymupdf.Pixmap(page.screenshot(clip=clip))) == shown
