"""Step 49, the bar « Rechercher » opened by Ctrl+F (recette 49, points 1 to 6), by Playwright
without a real window. Each test names the point it holds.

The places of the highlights are read on the screen (their box against the box of their page,
divided by the zoom) and compared to the place of the word that PyMuPDF finds in the document of
the engine (``search_for`` turned by the rotation of the page), at two zooms, on a turned page,
in two pages side by side and after a rotation of the page.

Since step 86 the bar is the field of the top bar, and what is found shows in a panel under it: the
first Entrée goes to the passage chosen in the panel and closes it, the next ones go on.
"""

from __future__ import annotations

import time

from playwright.sync_api import expect

from app.engine import document
from fixtures import e49_pdfs as F

try:
    from app.engine import recherche
except ImportError:      # the start of the step, where this file is the negative control
    recherche = None

BAR = "#find-panel"
INPUT = "#find-input"
COUNT = "#find-count"
TOL = 2.0  # points

_SHOWN = """() => [...document.querySelectorAll('.find-hit')].map((h) => {
  const slot = h.closest('.page-slot');
  const s = slot.getBoundingClientRect(), r = h.getBoundingClientRect();
  const z = Editor.state.zoom;
  return {page: Number(slot.dataset.page), cur: h.classList.contains('find-cur'),
          box: [(r.left - s.left) / z, (r.top - s.top) / z, (r.right - s.left) / z, (r.bottom - s.top) / z],
          color: getComputedStyle(h).backgroundColor};
})"""


def _open(page, ui, data=None, name="recherche.pdf", pages=5):
    ui.open_bytes(page, name, data or F.mixed())
    ui.wait_open(page, name, pages)


def _search(page, text):
    page.locator("#viewer").focus()
    page.keyboard.press("Control+f")
    expect(page.locator(INPUT)).to_be_focused()
    page.locator(INPUT).fill(text)


def _expected(*words):
    """{page: [boxes]} of `words` on the displayed pages of the document of the engine."""
    out = {}
    with document.locked() as doc:
        for n in range(doc.page_count):
            p = doc[n]
            for r in [r for w in words for r in p.search_for(w)]:
                r = r * p.rotation_matrix
                r.normalize()
                out.setdefault(n, []).append([r.x0, r.y0, r.x1, r.y1])
    return out


def _close(a, b):
    return all(abs(x - y) <= TOL for x, y in zip(a, b))


def _check_places(page, *words):
    shown = page.evaluate(_SHOWN)
    assert shown, "no highlight on the page"
    want = _expected(*words)
    for h in shown:
        assert any(_close(h["box"], w) for w in want.get(h["page"], [])), (h, want)
    return shown


def test_point1_ctrl_f_opens_the_bar_with_the_selection_and_escape_gives_the_focus_back(page, ui):
    _open(page, ui)
    expect(page.locator(".sel-layer .sel-w", has_text="Résumé").first).to_be_attached()
    page.evaluate("""() => {
      const w = [...document.querySelectorAll('.sel-layer .sel-w')].find((s) => s.textContent === 'Résumé');
      window.getSelection().selectAllChildren(w);
    }""")
    page.locator("#btn-zoom-in").focus()
    page.keyboard.press("Control+f")
    expect(page.locator(BAR)).to_be_visible()
    expect(page.locator(INPUT)).to_be_focused()
    expect(page.locator(INPUT)).to_have_value("Résumé")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.keyboard.press("Escape")
    expect(page.locator(BAR)).to_be_hidden()
    assert page.evaluate("document.activeElement.id") == "btn-zoom-in"


def test_point1_escape_of_the_bar_does_not_quit_the_tool_in_use(page, ui):
    _open(page, ui)
    ui.command(page, "Texte").click()
    expect(page.locator("#tool-pill")).to_be_visible()
    _search(page, "girafe")
    expect(page.locator(COUNT)).to_have_text("1 sur 1")
    page.keyboard.press("Escape")
    expect(page.locator(BAR)).to_be_hidden()
    expect(page.locator("#tool-pill")).to_be_visible()
    expect(page.locator("#tool-text")).to_have_attribute("aria-pressed", "true")


def test_point2_case_accents_and_a_word_cut_by_a_hyphen(page, ui):
    _open(page, ui)
    _search(page, "resume")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.locator(INPUT).fill("ÉLÈVE")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.locator(INPUT).fill("document")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")   # DOCUMENT, and docu- ment
    page.locator(INPUT).fill("porte-monnaie")
    expect(page.locator(COUNT)).to_have_text("1 sur 1")   # the hyphen inside a line stays
    page.locator(INPUT).fill("du porte")
    expect(page.locator(COUNT)).to_have_text("1 sur 1")   # a run of words
    page.locator(INPUT).fill("Café")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    case = page.get_by_label("Respecter la casse")
    case.check()
    expect(page.locator(COUNT)).to_have_text("1 sur 1")
    page.locator(INPUT).fill("CAFÉ")
    expect(page.locator(COUNT)).to_have_text("Aucun résultat")
    # the word cut over two lines has a highlight on each line
    case.uncheck()
    # « CAFÉ » without the case also counts « 1 sur 2 »: a query of another count first, so the
    # « 1 sur 2 » read below can only be the reply for « document », not the one before it
    page.locator(INPUT).fill("porte-monnaie")
    expect(page.locator(COUNT)).to_have_text("1 sur 1")
    page.locator(INPUT).fill("document")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.keyboard.press("Enter")   # the passage chosen
    page.keyboard.press("Enter")
    expect(page.locator(COUNT)).to_have_text("2 sur 2")
    cur = [h for h in page.evaluate(_SHOWN) if h["cur"]]
    assert len(cur) == 2 and cur[0]["box"][1] < cur[1]["box"][1] - 10, cur


def test_point3_current_colour_enter_and_shift_enter_loop(page, ui):
    _open(page, ui)
    _search(page, "cafe")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    shown = _check_places(page, "café", "Café")
    assert len(shown) == 2
    cur = [h for h in shown if h["cur"]]
    other = [h for h in shown if not h["cur"]]
    assert len(cur) == 1 and len(other) == 1
    assert cur[0]["color"] != other[0]["color"]
    first = cur[0]["box"]
    page.keyboard.press("Enter")   # the passage chosen, already shown
    expect(page.locator(BAR)).to_be_hidden()
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.keyboard.press("Enter")
    expect(page.locator(COUNT)).to_have_text("2 sur 2")
    now = [h for h in page.evaluate(_SHOWN) if h["cur"]][0]["box"]
    assert not _close(now, first)
    page.keyboard.press("Enter")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.keyboard.press("Shift+Enter")
    expect(page.locator(COUNT)).to_have_text("2 sur 2")
    page.locator(INPUT).fill("ornithorynque")
    expect(page.locator(COUNT)).to_have_text("Aucun résultat")
    expect(page.locator(".find-hit")).to_have_count(0)


def test_point3_the_page_scrolls_to_show_the_current_occurrence(page, ui):
    _open(page, ui, F.long_doc(), "long.pdf", 300)
    _search(page, "aiguille")
    expect(page.locator(COUNT)).to_have_text("1 sur 3", timeout=20000)
    for step, number in (("Enter", 8), ("Enter", 151), ("Enter", 300), ("Enter", 8), ("Shift+Enter", 300)):
        page.keyboard.press(step)
        expect(page.locator(".find-cur")).to_have_count(1)
        page.wait_for_function("""(n) => {
          const h = document.querySelector('.find-cur');
          if (!h || h.closest('.page-slot').dataset.page !== String(n)) return false;
          const v = document.getElementById('viewer').getBoundingClientRect(), r = h.getBoundingClientRect();
          return r.top >= v.top && r.bottom <= v.bottom && r.left >= v.left && r.right <= v.right;
        }""", arg=number - 1)
    expect(page.locator(COUNT)).to_have_text("3 sur 3")


def test_point4_a_searchable_scan_is_found_and_pages_without_text_are_told(page, ui):
    _open(page, ui)
    _search(page, "facture scannee")
    expect(page.locator(COUNT)).to_have_text("1 sur 1")
    expect(page.locator("#find-note")).to_contain_text("2 pages sans texte ne sont pas cherchées.")
    _check_places(page, "Facture scannée")
    assert page.evaluate("Editor.state.page") == 2
    # no OCR started: neither the recognition of step 05 nor the reading of the selection
    assert not [u for u in page.requests if "/api/ocr/recognise" in u or "/api/selection/read/" in u]


def test_point5_300_pages_first_answer_quick_window_alive_and_search_abandoned(page, ui, monkeypatch):
    _open(page, ui, F.long_doc(), "long.pdf", 300)
    # The search of « aiguille » made long by the test alone, whatever the speed of the PC: every
    # page the engine reads costs 50 ms more (15 s for the 300 pages), so the zoom below is served
    # while the search still runs. Absent at the start of the step: the bar fails first there.
    if recherche is not None:
        read = recherche._page_text

        def slow(doc, n):
            time.sleep(0.05)
            return read(doc, n)

        monkeypatch.setattr(recherche, "_page_text", slow)
    _search(page, "aiguille")
    began = time.monotonic()
    expect(page.locator(COUNT)).to_have_text("1 sur 1…", timeout=5000)
    assert time.monotonic() - began < 3.0   # 1.1 to 1.3 s alone, 2.1 s seen with four suites at once
    # the page answers while the search goes on: a zoom step is shown at once
    before = page.locator("#zoom-factor").text_content()
    page.locator("#btn-zoom-out").click()
    expect(page.locator("#zoom-factor")).not_to_have_text(before, timeout=1500)
    assert "…" in page.locator(COUNT).text_content()
    if recherche is not None:
        monkeypatch.setattr(recherche, "_page_text", read)   # « foin » at the speed of the PC
    # a new search drops the one before: no slice of « aiguille » is asked any more
    page.locator(INPUT).fill("foin")
    mark = len(page.requests)
    expect(page.locator(COUNT)).to_have_text("1 sur 3", timeout=20000)
    later = [u for u in page.requests[mark:] if "/api/recherche" in u and "q=aiguille" in u]
    assert len(later) <= 1, later
    assert [u for u in page.requests[mark:] if "/api/recherche" in u and "q=foin" in u]


def test_point6_highlights_follow_zoom_rotation_and_two_pages(page, ui):
    _open(page, ui)
    _search(page, "girafe")
    expect(page.locator(COUNT)).to_have_text("1 sur 1")
    _check_places(page, "girafe")        # page 2, turned by 90 degrees
    page.locator("#btn-zoom-in").click()
    page.wait_for_function("Editor.state.zoom > 1.01")
    _check_places(page, "girafe")
    page.locator(INPUT).fill("une")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.locator("#btn-two-pages").click()
    page.wait_for_function("""() => { const s = [...document.querySelectorAll('.page-slot')];
      return s.length > 1 && Math.abs(s[0].getBoundingClientRect().top - s[1].getBoundingClientRect().top) < 2; }""")
    page.wait_for_timeout(200)
    shown = _check_places(page, "une")
    assert {h["page"] for h in shown} >= {0, 1}


def test_point6_an_operation_redoes_the_search_and_nothing_is_written(page, ui):
    _open(page, ui)
    with document.locked() as doc:
        contents = [doc[n].read_contents() for n in range(doc.page_count)]
    revision = document.info()["revision"]
    _search(page, "résumé")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    _check_places(page, "Résumé", "résumé")
    page.keyboard.press("Enter")   # the passage chosen
    page.keyboard.press("Enter")
    expect(page.locator(COUNT)).to_have_text("2 sur 2")
    # never written in the PDF, never « modifié »
    assert document.info()["revision"] == revision
    assert not document.is_modified()
    expect(page.locator("#doc-modified")).to_be_hidden()
    with document.locked() as doc:
        assert [doc[n].read_contents() for n in range(doc.page_count)] == contents
        assert not any(list(doc[n].annots()) for n in range(doc.page_count))
    # an operation on the page: the highlights follow the turned page
    page.locator(f'.thumb[data-page="0"]').click()
    ui.click_command(page, "Tourner à droite")
    page.wait_for_function(f"Editor.state.doc.revision !== {revision} && Editor.state.doc.pages[0].rotation === 90")
    expect(page.locator(COUNT)).to_have_text("1 sur 2")
    page.wait_for_function("""() => { const h = document.querySelector('.find-hit');
      return h && h.closest('.page-slot').getBoundingClientRect().width > h.closest('.page-slot').getBoundingClientRect().height; }""")
    _check_places(page, "Résumé", "résumé")
