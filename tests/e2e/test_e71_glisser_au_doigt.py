"""Step 71, the negative control: a finger that slides moves a case of « Texte » and selects words.

Recipe: .claude/conv/editeur-pdf/recettes/71.md, points 1, 2 and 9. The finger is Chromium's own:
a context with ``has_touch`` and the touch events of the DevTools protocol
(``Input.dispatchTouchEvent``), which the browser turns into pointer events of type « touch »,
decides to scroll or not by ``touch-action``, and never turns into mousemove during a slide.
Nothing is made up in JavaScript. Before the step, the slide got ``pointercancel`` then nothing:
the case stayed where it was and no word was selected.

The helpers (``finger_page``, ``slide``, ``tap``) serve the other tests of the step.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs
from fixtures import e33_pdfs as F

AREA = "Texte à ajouter"


@pytest.fixture
def finger_page(browser, server):
    """The page on a touch screen: the same as ``page``, its context with ``has_touch``."""
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce",
                                  has_touch=True)
    page = context.new_page()
    page.set_default_timeout(10000)
    page.goto(server.page_url)
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    page.cdp = context.new_cdp_session(page)
    yield page
    context.close()


def slide(page, a, b, steps: int = 10, hold_ms: int = 0) -> None:
    """One finger put at ``a``, held ``hold_ms``, slid to ``b`` in ``steps`` moves, lifted."""
    def touch(kind, x, y):
        points = [] if kind == "touchEnd" else [{"x": x, "y": y, "id": 1}]
        page.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    touch("touchStart", *a)
    if hold_ms:
        page.wait_for_timeout(hold_ms)
    for k in range(1, steps + 1):
        touch("touchMove", a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps)
        page.wait_for_timeout(16)
    touch("touchEnd", *b)
    page.wait_for_timeout(100)


def tap(page, x, y) -> None:
    page.touchscreen.tap(x, y)


def centre(box) -> tuple[float, float]:
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def open_doc(page, ui, data=None, name="doigt.pdf", pages=3) -> None:
    ui.open_bytes(page, name, data or e03_pdfs.pages_pdf())
    ui.wait_open(page, name, pages)


def test_a_finger_moves_a_case_of_texte_by_its_grip(finger_page, ui):
    page = finger_page
    open_doc(page, ui)
    ui.command(page, "Texte").click()
    img = page.locator("#page-image").bounding_box()
    tap(page, img["x"] + img["width"] * 0.25, img["y"] + img["height"] * 0.3)  # a tap lays the case
    expect(page.get_by_label(AREA)).to_be_visible()
    page.get_by_label(AREA).fill("Au doigt")
    before = page.get_by_label(AREA).bounding_box()
    a = centre(page.locator(".e03-grip").bounding_box())
    slide(page, a, (a[0] + 90, a[1] + 60))
    after = page.get_by_label(AREA).bounding_box()
    assert after["x"] > before["x"] + 60 and after["y"] > before["y"] + 40, (before, after)


def test_a_finger_selects_words_and_copier_copies_them(finger_page, server, ui):
    page = finger_page
    F.grant_clipboard(page, server)
    open_doc(page, ui)
    expect(page.locator("#btn-select")).to_have_attribute("aria-pressed", "true")
    F.wait_layer(page, 0)
    words = F.words(page)
    first, last = words.nth(0), words.nth(2)
    expect(first).to_be_visible()
    expected = " ".join(t.strip() for t in words.all_inner_texts()[:3])
    a, b = first.bounding_box(), last.bounding_box()
    F.clear_clipboard(page)
    slide(page, (a["x"] + 1, a["y"] + a["height"] / 2), (b["x"] + b["width"] - 1, b["y"] + b["height"] / 2))
    # the layer of words holds no spaces between its words: compared without them
    selected = "".join(page.evaluate("String(window.getSelection())").split())
    assert selected == "".join(expected.split()), (selected, expected)
    # « Copier » of the menu of the page copies what the finger selected
    page.mouse.click(*centre(first.bounding_box()), button="right")
    page.locator("#sel-menu").get_by_role("menuitem", name="Copier", exact=True).click()
    copied = " ".join(F.read_clipboard(page, "text/plain")["text/plain"].split())
    assert copied == expected, (copied, expected)
