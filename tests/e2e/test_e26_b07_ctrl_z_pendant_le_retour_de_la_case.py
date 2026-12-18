"""Step 26, defect of the review (tour 2): while a case removed on another page comes back by
Ctrl+Z, the view first goes to its page (waitForPage, up to 5 s when the change of page waits).
Nothing held « Annuler » meanwhile: a second Ctrl+Z found the steps of the client empty and undid
an operation of the document, and the case came back on a document changed, or on another
document opened during the wait.

Expected: while a step of the client runs, another Ctrl+Z does not touch the history of the
document; the case comes back only on the same document, unchanged; otherwise the step is dropped,
with no case left on the other document.

The slow change of page is made by the test: the first click on a thumbnail after `hold` waits
2 s before it reaches the thumbnail, as a slow page or a question would.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e03_pdfs

import test_e19_texte_reeditable as T
import test_e21_cases_multiples as C
import test_e26_suppr_case as S

HOLD = """() => {
  if (!window.__e26hookset) {
    window.__e26hookset = true;
    document.addEventListener("click", (e) => {
      const thumb = e.target.closest && e.target.closest(".thumb");
      if (!thumb || !window.__e26hold) return;
      window.__e26hold = false;
      e.stopImmediatePropagation();
      e.preventDefault();
      setTimeout(() => thumb.click(), 2000);
    }, true);
  }
  window.__e26hold = true;
}"""


def _removed_on_page_two(page, ui, text):
    T._go(page, 1)
    C.arm(page, ui)
    C.lay(page, 0.3, 0.3, text)
    S.select(S.the_case(page, text))
    page.keyboard.press("Delete")
    expect(page.locator(".e21-case")).to_have_count(0)
    T._go(page, 0)
    page.evaluate("document.activeElement.blur()")


def test_a_second_ctrl_z_while_the_case_comes_back_does_not_undo_the_document(page, ui):
    T._open(page, ui)
    T._add(page, ui, "Opération du document")
    before = S.history(page)
    if before[1] != "Ajout de texte":
        raise RuntimeError(f"the document has no operation to undo: {before}")
    _removed_on_page_two(page, ui, "Page deux")
    if S.history(page) != before:
        raise RuntimeError("the removal of the new case changed the history of the document")
    page.evaluate(HOLD)
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    page.wait_for_timeout(3000)
    assert S.history(page) == before, (
        f"a Ctrl+Z pressed while the case came back undid the document: {before} became {S.history(page)}")
    assert C.shown_cases(page) == ["Page deux"], C.shown_cases(page)


def test_another_document_opened_while_the_case_comes_back_never_gets_it(page, ui):
    T._open(page, ui)
    _removed_on_page_two(page, ui, "Page deux")
    page.evaluate(HOLD)
    page.keyboard.press("Control+z")
    T._open(page, ui, e03_pdfs.pages_pdf(), name="autre.pdf")
    page.wait_for_timeout(3500)
    count = page.locator(".e21-case").count()
    assert count == 0, (
        f"the case of the first document came back on the other one: {count} case(s), "
        f"{C.shown_cases(page)}, page shown {page.evaluate('Editor.state.page') + 1}")
    # nothing of the first document is left to give back on this one
    page.keyboard.press("Control+z")
    page.wait_for_timeout(500)
    assert page.locator(".e21-case").count() == 0
