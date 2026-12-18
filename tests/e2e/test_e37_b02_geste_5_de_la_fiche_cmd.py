"""Step 37, recipe point 7 (validator, ergonomics pass t1): geste 5 of the test sheet.

Defect: ``docs/essai_mac.md`` (« Fiche d'essai.txt » of the Mac kit) asks the friend, geste 5,
« Appuyez sur Cmd+0 (zéro) » and says « À voir : la page s'ajuste à la largeur ». On the Mac
page (``navigator.platform`` = MacIntel, ``mac.js`` loaded), Cmd+0 leaves the zoom as it was:
no script of the page handles Ctrl+0 / Cmd+0 in this branch, and the Ctrl+0 that step 33 brings
puts the zoom back to 100 %, not to the width of the page. The friend checks a geste the editor
cannot pass.

Expected: what the sheet tells the friend to see after Cmd+0 is what the page does. The test
reads the sheet: if it promises the width, the zoom after Cmd+0 must be that of « Ajuster à la
largeur »; if it promises 100 %, the zoom must read 100 %. Any fix that makes the two agree
(the sheet, the page, or both) passes.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f8

SHEET = Path(__file__).resolve().parents[2] / "docs" / "essai_mac.md"
MAC = "Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' });"


def _geste_with(text: str) -> str:
    blocks = re.split(r"\n\s*\n", SHEET.read_text(encoding="utf-8"))
    found = [b for b in blocks if re.match(r"\s*\[ \] \d+\.", b) and text in b]
    assert len(found) == 1, f"one geste of the sheet names {text!r}: {found}"
    return found[0]


@pytest.fixture
def mac_page(browser, server):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    context.add_init_script(MAC)
    page = context.new_page()
    page.set_default_timeout(10000)
    page.goto(server.page_url)
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    yield page
    context.close()


def test_cmd_zero_does_on_the_mac_page_what_the_sheet_says(mac_page):
    geste = _geste_with("Cmd+0")
    seen = geste.split("À voir", 1)[1]
    p = mac_page
    f2.open_doc(p, f8.named_pages_pdf(3), "logiciel.pdf")
    expect(p.locator("#page-image")).to_be_visible()
    assert p.evaluate("Editor.mac === true")

    # the zoom that « Ajuster à la largeur » gives, then a zoom far from it and from 100 %
    p.locator("#btn-fit").click()
    expect(p.locator("#zoom-factor")).not_to_have_text("100 %")
    fit = p.locator("#zoom-factor").text_content()
    for _ in range(3):
        p.locator("#btn-zoom-in").click()
    before = p.locator("#zoom-factor").text_content()
    assert before not in (fit, "100 %"), (before, fit)

    if "largeur" in seen:
        wanted = fit
    elif "100" in seen:
        wanted = "100 %"
    else:
        pytest.fail(f"the sheet says nothing the page can show after Cmd+0: {seen!r}")
    p.locator("#page-image").click()
    p.keyboard.press("Meta+0")
    expect(p.locator("#zoom-factor"), f"sheet: {seen.strip()!r}; zoom before Cmd+0: {before}").to_have_text(
        wanted, timeout=3000)
