"""Step 53, points 1 and 2 of the recipe, and the short way of the pilot's decision (option A):
the window « Imprimer » and its scopes. ``window.print`` is replaced by a counter, as in
tests/e2e/test_e17_impression_page.py: no printer is ever reached. The page images asked are
read from the requests the server receives (``page.on("request")``).
"""

from __future__ import annotations

from urllib.parse import urlsplit

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

COUNTER = """() => {
  window.__prints = [];
  window.print = () => {
    const v = document.getElementById('print-view');
    const imgs = v ? [...v.querySelectorAll('img')] : [];
    window.__prints.push({srcs: imgs.map((i) => i.getAttribute('src')),
      loaded: imgs.length > 0 && imgs.every((i) => i.complete && i.naturalWidth > 0)});
  };
}"""

# The addresses the direct gesture of step 17 asks: every page, in order, at its print zoom
# (print.js before step 53: min(2.8, 6000 / long side, 8)).
DIRECT = """() => Editor.state.doc.pages.map((p, i) => Editor.imageUrl(i,
    Math.min(2.8, 6000 / (Math.max(p.width, p.height) || 1), 8)))"""


def _watch(page) -> list[str]:
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url) if "/api/document/page/" in r.url and "zoom=2.8" in r.url else None)
    return asked


def _prints(page, n):
    page.wait_for_function("(n) => window.__prints.length >= n", arg=n)
    page.wait_for_timeout(300)  # a second, unwanted call would come in this time
    return page.evaluate("window.__prints")


def _pages_of(srcs) -> list[int]:
    return [int(s.split("/api/document/page/")[1].split(".png")[0]) for s in srcs]


def _dialog(page):
    return page.locator("#print-scope-dialog")


def test_ctrl_p_then_enter_prints_what_the_direct_gesture_printed(page):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    expected = page.evaluate(DIRECT)
    asked = _watch(page)
    page.locator("#viewer").click()
    page.keyboard.press("Control+p")
    expect(_dialog(page)).to_be_visible()
    expect(_dialog(page).get_by_label("Tout le document")).to_be_checked()
    expect(_dialog(page).get_by_role("button", name="Imprimer", exact=True)).to_be_focused()
    page.keyboard.press("Enter")
    prints = _prints(page, 1)
    assert len(prints) == 1 and prints[0]["loaded"]
    assert prints[0]["srcs"] == expected
    # exactly those images, once each: the same addresses, the same zoom
    assert sorted(urlsplit(u)._replace(scheme="", netloc="").geturl() for u in asked) == sorted(expected)


def test_escape_closes_and_prepares_nothing(page):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    asked = _watch(page)
    page.get_by_role("button", name="Imprimer", exact=True).click()
    expect(_dialog(page)).to_be_visible()
    page.keyboard.press("Escape")
    expect(_dialog(page)).to_be_hidden()
    page.wait_for_timeout(400)
    assert page.evaluate("window.__prints") == [] and asked == []
    expect(page.locator("#print-view")).to_have_count(0)


def test_current_page_prints_that_page_only(page):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 3).click()
    page.wait_for_function("Editor.state.page === 2")
    asked = _watch(page)
    page.keyboard.press("Control+p")
    _dialog(page).get_by_label("Page courante (3)").check()
    page.keyboard.press("Enter")
    prints = _prints(page, 1)
    assert _pages_of(prints[0]["srcs"]) == [2]
    assert _pages_of(asked) == [2]


def test_pages_chosen_print_in_the_order_of_the_document_and_fill_the_range(page):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    f.thumb(page, 4).click()
    f.thumb(page, 2).click(modifiers=["Control"])
    page.wait_for_function("Editor.state.selection.length === 2")
    page.keyboard.press("Control+p")
    dialog = _dialog(page)
    expect(dialog.get_by_label("Plage de pages")).to_have_value("2, 4")
    dialog.get_by_label("Pages choisies (2, 4)").check()
    dialog.get_by_role("button", name="Imprimer", exact=True).click()
    assert _pages_of(_prints(page, 1)[0]["srcs"]) == [1, 3]


def test_pages_chosen_is_offered_only_when_they_differ_from_the_current_page(page):
    f.open_doc(page, f.words_pdf())
    page.keyboard.press("Control+p")
    expect(_dialog(page).get_by_label("Tout le document")).to_be_visible()
    expect(_dialog(page).locator(".scope-selection")).to_be_hidden()
    page.keyboard.press("Escape")


def test_three_pages_of_300_ask_three_images_in_order(page):
    page.evaluate(COUNTER)
    f.open_doc(page, g.long_pdf(300), name="long.pdf")
    asked = _watch(page)
    page.keyboard.press("Control+p")
    _dialog(page).get_by_label("Plage de pages").fill("3, 1-2, 2")
    expect(_dialog(page).get_by_label("Plage", exact=True)).to_be_checked()
    page.keyboard.press("Enter")
    prints = _prints(page, 1)
    assert _pages_of(prints[0]["srcs"]) == [0, 1, 2]
    assert sorted(_pages_of(asked)) == [0, 1, 2]


def test_a_range_badly_written_is_refused_before_any_image(page):
    page.evaluate(COUNTER)
    f.open_doc(page, g.long_pdf(12), name="douze.pdf")
    asked = _watch(page)
    page.keyboard.press("Control+p")
    dialog = _dialog(page)
    field = dialog.get_by_label("Plage de pages")
    error = dialog.get_by_role("alert")
    for text, message in [("14", "La page 14 n'existe pas\u00a0: ce document en a 12."),
                          ("5-2", "La plage 5-2 est à l'envers\u00a0: écrivez 2-5."),
                          ("0", "Les pages se comptent à partir de 1"),
                          ("", "Indiquez les pages à prendre"),
                          ("deux", "« deux » n'est pas lisible")]:
        field.fill(text)
        dialog.get_by_role("button", name="Imprimer", exact=True).click()
        expect(error).to_contain_text(message)
        expect(dialog).to_be_visible()
    page.wait_for_timeout(300)
    assert asked == [] and page.evaluate("window.__prints") == []
    field.fill("12")
    page.keyboard.press("Enter")
    assert _pages_of(_prints(page, 1)[0]["srcs"]) == [11]
