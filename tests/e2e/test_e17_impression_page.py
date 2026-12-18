"""Step 17, points 1 to 11 and 13 of the recette: printing the current document.

``window.print`` is replaced by a counter that returns at once and records what the print
view held when it was called (sources, loaded state, natural sizes, on screen display, and
a copy of the view). The native print dialog and the paper are not driven by Playwright
(recette point 15): the sheets are checked through ``page.pdf()``, the print engine of
headless Chromium in print media, read back by PyMuPDF.

Captures go to ``EDITEUR_PDF_CAPTURES`` (a ``captures`` folder of the test otherwise).
"""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f

COUNTER = """() => {
  window.__prints = [];
  window.print = () => {
    const v = document.getElementById('print-view');
    const imgs = v ? [...v.querySelectorAll('img')] : [];
    window.__prints.push({
      srcs: imgs.map((i) => i.getAttribute('src')),
      loaded: imgs.length > 0 && imgs.every((i) => i.complete && i.naturalWidth > 0),
      sizes: imgs.map((i) => [i.naturalWidth, i.naturalHeight]),
      display: v ? getComputedStyle(v).display : null,
      html: v ? v.outerHTML : null,
    });
  };
  window.__prevented = [];
  window.addEventListener('keydown', (e) => {
    if (e.key.toLowerCase() === 'p') window.__prevented.push(e.defaultPrevented);
  });
}"""

UI_WORDS = ["Enregistrer", "Pages", "Messages", "Imprimer"]
ZOOM_PATTERN = "**/api/document/page/*.png?zoom=2.8000*"


def _install(page):
    page.evaluate(COUNTER)


def _prints(page):
    return page.evaluate("window.__prints")


def _wait_prints(page, n):
    page.wait_for_function("(n) => window.__prints.length >= n", arg=n)
    page.wait_for_timeout(300)  # a second, unwanted call would come in this time
    return _prints(page)


def _captures(tmp_path) -> Path:
    target = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    target.mkdir(parents=True, exist_ok=True)
    return target


def _local_only(page, server):
    outside = [u for u in page.requests
               if not (u.startswith(server.url + "/") or u.startswith("data:") or u.startswith("blob:"))]
    assert outside == [], outside


def _sized_pdf(sizes) -> bytes:
    doc = pymupdf.open()
    for i, (w, h) in enumerate(sizes):
        p = doc.new_page(width=w, height=h)
        p.insert_text((40, 80), f"feuille {i + 1}", fontsize=28)
    data = doc.tobytes()
    doc.close()
    return data


def _replay_view(page, html):
    """Put the view the counter saw back in the page, and wait for its images."""
    page.evaluate("""async (html) => {
      document.body.insertAdjacentHTML('beforeend', html);
      const imgs = [...document.getElementById('print-view').querySelectorAll('img')];
      await Promise.all(imgs.map((i) => i.complete && i.naturalWidth ? null
        : new Promise((ok, ko) => { i.onload = ok; i.onerror = ko; })));
    }""", html)


# ---- points 1 to 3: the button, Ctrl+P, no document, a dialog open ------------------------

def test_button_follows_document_and_no_document_says_so(page, server):
    _install(page)
    button = page.get_by_role("button", name="Imprimer", exact=True)
    expect(button).to_be_disabled()
    expect(button).to_have_attribute("title", "Imprimer (Ctrl+P)")
    assert page.locator("#toolbar #btn-print use").get_attribute("href") == "#i-print"
    page.locator("#viewer").click()
    page.keyboard.press("Control+p")
    f.wait_message(page, "warning", "Aucun document à imprimer")
    page.wait_for_timeout(300)
    assert _prints(page) == []
    assert page.evaluate("window.__prevented") == [True], "the print of the browser must not start"
    f.open_doc(page, f.words_pdf())
    expect(button).to_be_enabled()
    _local_only(page, server)


def test_ctrl_p_prints_once_after_images_loaded(page, server):
    _install(page)
    f.open_doc(page, f.words_pdf())
    held = []
    page.route(ZOOM_PATTERN, lambda route: held.append(route))
    page.locator("#viewer").click()
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    f.wait_message(page, "info", "Préparation de l'impression")
    for _ in range(100):
        if len(held) == 5:
            break
        page.wait_for_timeout(50)
    assert len(held) == 5, "one image asked per page"
    # point 10: never on screen during the preparation
    assert page.evaluate("getComputedStyle(document.getElementById('print-view')).display") == "none"
    assert page.evaluate("document.getElementById('print-view').getBoundingClientRect().height") == 0
    # point 2: a second Ctrl+P and a click during the preparation start nothing more
    page.keyboard.press("Control+p")
    page.get_by_role("button", name="Imprimer", exact=True).click()
    assert _prints(page) == []
    for route in held:
        route.continue_()
    prints = _wait_prints(page, 1)
    assert len(prints) == 1
    assert prints[0]["loaded"] is True
    assert prints[0]["display"] == "none"
    assert all(page.evaluate("window.__prevented"))
    # point 5: the view goes once printed
    expect(page.locator("#print-view")).to_have_count(0)
    _local_only(page, server)


def test_button_prints_once(page, server):
    _install(page)
    f.open_doc(page, f.words_pdf())
    page.get_by_role("button", name="Imprimer", exact=True).click()
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    prints = _wait_prints(page, 1)
    assert len(prints) == 1 and prints[0]["loaded"]
    assert len(prints[0]["srcs"]) == 5
    expect(page.locator("#print-view")).to_have_count(0)


def test_nothing_while_a_dialog_is_open(page):
    _install(page)
    f.open_doc(page, f.words_pdf())
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    expect(page.locator("#save-dialog")).to_be_visible()
    page.keyboard.press("Control+p")
    page.wait_for_timeout(400)
    assert _prints(page) == []
    assert page.evaluate("window.__prevented") == [True]
    expect(page.locator("#print-view")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(page.locator("#save-dialog")).to_be_hidden()


# ---- point 4: an image that does not load ------------------------------------------------

def test_image_failure_prints_nothing_and_says_so(page, server):
    _install(page)
    f.open_doc(page, f.words_pdf())

    def fail_third(route):
        if "/page/2.png" in route.request.url:
            route.fulfill(status=500, body="no")
        else:
            route.continue_()

    page.route(ZOOM_PATTERN, fail_third)
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    f.wait_message(page, "error", "n'a pas pu être préparée\u00a0: l'impression est annulée")
    page.wait_for_timeout(300)
    assert _prints(page) == []
    expect(page.locator("#print-view")).to_have_count(0)
    # the next print, the server answering, works again
    page.unroute(ZOOM_PATTERN)
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    assert len(_wait_prints(page, 1)) == 1


# ---- point 5: the view shown before is kept -----------------------------------------------

def test_state_shown_before_is_restored(page):
    _install(page)
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 3).click()
    page.get_by_role("button", name="Zoom avant").click()
    page.wait_for_timeout(400)
    before = page.evaluate("""() => ({page: Editor.state.page, zoom: Editor.state.zoom,
        scroll: document.getElementById('viewer').scrollTop,
        left: document.getElementById('viewer').scrollLeft,
        src: document.getElementById('page-image').getAttribute('src'),
        layout: document.getElementById('layout').getBoundingClientRect().toJSON()})""")
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    _wait_prints(page, 1)
    after = page.evaluate("""() => ({page: Editor.state.page, zoom: Editor.state.zoom,
        scroll: document.getElementById('viewer').scrollTop,
        left: document.getElementById('viewer').scrollLeft,
        src: document.getElementById('page-image').getAttribute('src'),
        layout: document.getElementById('layout').getBoundingClientRect().toJSON()})""")
    assert after == before
    expect(page.locator("#print-view")).to_have_count(0)


# ---- points 6 and 7: one image per page, as shown, sharp ----------------------------------

def test_one_image_per_page_with_unsaved_rotation(page):
    _install(page)
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 2).click()
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    f.wait_message(page, "success", "Rotation à droite")
    revision = page.evaluate("Editor.state.doc.revision")
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    printed = _wait_prints(page, 1)[0]
    assert [s.split(".png")[0].rsplit("/", 1)[1] for s in printed["srcs"]] == ["0", "1", "2", "3", "4"]
    assert all(f"&rev={revision}&" in s for s in printed["srcs"])
    landscape = [w > h for w, h in printed["sizes"]]
    assert landscape == [False, True, False, False, False]


@pytest.mark.parametrize("sizes", [
    [(595, 842), (842, 595)],          # A4 portrait and landscape
    [(842, 1191), (200, 300)],          # A3, a small page
    [(3000, 2000)],                     # larger than A3: the long side is bounded
])
def test_sharpness_independent_of_display_zoom(page, sizes):
    _install(page)
    f.open_doc(page, _sized_pdf(sizes))
    page.get_by_role("button", name="Zoom arrière").click()
    page.evaluate("Object.defineProperty(window, 'devicePixelRatio', {value: 0.5, configurable: true})")
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    printed = _wait_prints(page, 1)[0]
    assert len(printed["sizes"]) == len(sizes)
    for (w, h), (pw, ph) in zip(sizes, printed["sizes"]):
        assert max(pw, ph) <= 6000
        if max(w, h) <= 1191:
            assert pw >= 200 / 72 * w, (w, pw)
            assert ph >= 200 / 72 * h, (h, ph)
        assert abs(pw / ph - w / h) < 0.01


# ---- points 8 to 10: the layout of print ----------------------------------------------------

HIDDEN = ["#toolbar", ".thumbs", "#rail", "#side", "#zoom-pill", "#tool-pill", "#toast-slot",
          "#messages", "#signature-warning", "#save-dialog", "#password-dialog", "#app-frame"]


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_print_media_shows_only_the_view(page, theme):
    _install(page)
    f.open_doc(page, f.words_pdf(["ambre", "bleu", "cuivre"]))
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        page.locator("#btn-theme").click()
        expect(page.locator("html")).to_have_attribute("data-theme", theme)
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    printed = _wait_prints(page, 1)[0]
    _replay_view(page, printed["html"])
    # point 10: on screen the view is not shown, the layout is that of before
    assert page.evaluate("getComputedStyle(document.getElementById('print-view')).display") == "none"
    page.emulate_media(media="print")
    state = page.evaluate("""(sel) => ({
      shown: sel.filter((s) => { const e = document.querySelector(s); return e && e.checkVisibility(); }),
      view: document.getElementById('print-view').checkVisibility(),
      images: [...document.querySelectorAll('#print-view img')].filter((i) => i.checkVisibility()).length,
      html: getComputedStyle(document.documentElement).backgroundColor,
      body: getComputedStyle(document.body).backgroundColor})""", HIDDEN)
    page.emulate_media(media="screen")
    assert state["shown"] == []
    assert state["view"] is True and state["images"] == 3
    assert state["html"] in ("rgb(255, 255, 255)", "rgba(0, 0, 0, 0)")
    assert state["body"] == "rgb(255, 255, 255)"


def test_pdf_of_print_has_one_sheet_per_page(page, server, tmp_path):
    _install(page)
    sizes = [(595, 842), (842, 595), (595, 842), (612, 792)]
    f.open_doc(page, _sized_pdf(sizes))
    captures = _captures(tmp_path)
    page.wait_for_function("""() => [document.getElementById('page-image'),
        ...document.querySelectorAll('.thumb img')].every((i) => i.complete && i.naturalWidth > 0)""")
    page.screenshot(path=str(captures / "e17-avant-impression.png"))
    page.keyboard.press("Control+p")
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    printed = _wait_prints(page, 1)[0]
    _replay_view(page, printed["html"])
    data = page.pdf(format="A4")
    page.evaluate("document.getElementById('print-view').remove()")
    (captures / "e17-impression.pdf").write_bytes(data)
    doc = pymupdf.open(stream=data, filetype="pdf")
    try:
        assert doc.page_count == len(sizes)
        for i, sheet in enumerate(doc):
            text = sheet.get_text()
            assert not any(w in text for w in UI_WORDS), (i, text)
            infos = sheet.get_image_info()
            assert len(infos) == 1, (i, infos)
            x0, y0, x1, y1 = infos[0]["bbox"]
            # whole on the sheet, proportions kept
            assert x0 >= -0.5 and y0 >= -0.5 and x1 <= sheet.rect.width + 0.5 and y1 <= sheet.rect.height + 0.5
            w, h = sizes[i]
            assert abs((x1 - x0) / (y1 - y0) - w / h) < 0.01, (i, infos[0]["bbox"])
        for i in (0, 1):
            doc[i].get_pixmap(dpi=60).save(str(captures / f"e17-feuille-{i + 1}.png"))
    finally:
        doc.close()
    _local_only(page, server)
