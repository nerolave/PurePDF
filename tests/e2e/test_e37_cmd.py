"""Step 37, points 2 and 4 of the recipe: on a Mac, Cmd does what Ctrl does, in a real page.

WebKit on macOS says "MacIntel" in ``navigator.platform``; Chromium of the tests says
"Win32". A context whose init script makes the platform "MacIntel" is the Mac page: it
loads ``app/static/mac.js`` as every page does, and that script turns Cmd into Ctrl for
every listener of the page (the getter of ``ctrlKey``), and the tooltips into ⌘. The
same page on the platform of Windows keeps Cmd apart and the tooltips in Ctrl.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f

MAC = "Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' });"


@pytest.fixture
def mac_page(browser, server):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    context.add_init_script(MAC)
    page = context.new_page()
    page.set_default_timeout(10000)
    page.requests = []
    page.on("request", lambda request: page.requests.append(request.url))
    page.goto(server.page_url)
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    yield page
    context.close()


def _open(page):
    f2.open_doc(page, f.named_pages_pdf(2), "lettres.pdf")
    expect(page.locator("#page-image")).to_be_visible()


def _meta_wheel(page, dy):
    box = page.locator("#page-image").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.3)
    page.keyboard.down("Meta")
    page.mouse.wheel(0, dy)
    page.keyboard.up("Meta")


def test_mac_js_is_loaded_and_marks_the_page_on_a_mac_only(mac_page, page):
    assert any(u.endswith("/static/mac.js") for u in mac_page.requests)
    assert mac_page.evaluate("Editor.mac === true && document.documentElement.classList.contains('mac')")
    # the page of Windows loads the script too, which does nothing there
    assert any(u.endswith("/static/mac.js") for u in page.requests)
    assert page.evaluate("!Editor.mac && !document.documentElement.classList.contains('mac')")


def test_cmd_reads_as_ctrl_for_a_listener_registered_before_and_after_mac_js(mac_page, page):
    probe = """() => {
        window.__e37 = [];
        const read = (e) => window.__e37.push([e.key, e.ctrlKey, e.metaKey]);
        window.addEventListener('keydown', read, true);
        document.addEventListener('keydown', read);
    }"""
    seen = "() => window.__e37.filter((s) => s[0] === 'k')"
    for p, expected in ((mac_page, True), (page, False)):
        p.evaluate(probe)
        p.keyboard.press("Meta+k")
        got = p.evaluate(seen)
        assert [s[1] for s in got] == [expected, expected], got
        assert all(s[2] for s in got)
    # a real Ctrl stays Ctrl on the Mac
    mac_page.evaluate("window.__e37 = []")
    mac_page.keyboard.press("Control+k")
    assert [s[1:] for s in mac_page.evaluate(seen)] == [[True, False], [True, False]]


def test_cmd_wheel_zooms_the_page_on_a_mac_as_ctrl_wheel_does(mac_page, page):
    # finition.js reads e.ctrlKey alone for the zoom of the wheel
    _open(mac_page)
    _meta_wheel(mac_page, -100)
    expect(mac_page.locator("#zoom-factor")).to_have_text("125 %")
    _meta_wheel(mac_page, 100)
    expect(mac_page.locator("#zoom-factor")).to_have_text("100 %")
    # on Windows, Meta (the Windows key) never zooms
    _open(page)
    before = page.locator("#zoom-factor").text_content()
    _meta_wheel(page, -100)
    page.wait_for_timeout(200)
    expect(page.locator("#zoom-factor")).to_have_text(before)


def test_cmd_shortcuts_of_the_bar_act_on_a_mac(mac_page):
    _open(mac_page)
    expect(mac_page.locator("#doc-name")).to_have_text("lettres.pdf")
    mac_page.keyboard.press("Meta+w")
    expect(mac_page.locator("#doc-name")).not_to_have_text("lettres.pdf")


def test_tooltips_say_cmd_on_a_mac_and_ctrl_on_windows(mac_page, page):
    titles = "() => [...document.querySelectorAll('[title]')].map((e) => e.getAttribute('title'))"
    mac = mac_page.evaluate(titles)
    assert not [t for t in mac if "Ctrl" in t], mac
    assert "Ouvrir (⌘O)" in mac
    assert "Enregistrer sous (⇧⌘S)" in mac
    assert "Rétablir (⇧⌘Z)" in mac
    win = page.evaluate(titles)
    assert "Ouvrir (Ctrl+O)" in win
    # a title the scripts set later is turned too (Annuler names its operation, core.js)
    mac_page.evaluate("document.body.insertAdjacentHTML('beforeend', "
                      "'<button id=e37 title=\"Valider (Ctrl+Entrée)\">x</button>')")
    expect(mac_page.locator("#e37")).to_have_attribute("title", "Valider (⌘+Entrée)")
    mac_page.evaluate("document.getElementById('e37').title = 'Copier (Ctrl+C), Ctrl+clic'")
    expect(mac_page.locator("#e37")).to_have_attribute("title", "Copier (⌘C), ⌘+clic")
    text = mac_page.evaluate("Editor.macText('Annuler (Ctrl+Z) ; Ctrl + molette ; Ctrl+Maj+C')")
    assert text == "Annuler (⌘Z) ; ⌘ + molette ; ⇧⌘C"
