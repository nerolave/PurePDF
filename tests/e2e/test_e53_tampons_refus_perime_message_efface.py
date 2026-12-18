"""Defect (t6 ergonomics, step 53): with « Tout le document » checked, the refusal of a pose on a
stale view is wiped by the preview drawn again, a fraction of a second after it appears.

The window « Numéros et tampons » is opened, « Tout le document » checked (the default). The
document changes on the engine before « Valider » (a page turned behind the page, a stale view).
The pose is refused and « Le document a changé entre-temps : les pages sont à jour, recommencez. »
appears in #tampons-error. Turn 6 asks the preview again when the document is read again under
the open window (tampons.js, Editor.on("change") then schedule()); the preview, on success,
hides #tampons-error. « Tout le document » stays checked, so the field writes no message of its
own: about 300 ms after the click the window shows no message at all, nothing was posed, and
the human cannot tell why « Valider » did nothing (the focus is on the body, B13).

Expected: the refusal of the pose stays readable until the human acts again (a setting, a scope,
a second « Valider »), as it did before turn 6, when nothing drew the preview again on its own.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

STALE = "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez."


class Precondition(Exception):
    """A precondition that failed: never taken for the expected failure of the strict xfail."""


def _pre(check, what: str) -> None:
    try:
        check()
    except AssertionError as e:
        raise Precondition(what + ": " + str(e)) from e


def _turn_behind(page, index: int) -> None:
    status = page.evaluate("""async (i) => {
      const t = new URLSearchParams(location.hash.slice(1)).get('token');
      const r = await fetch('/api/pages/rotate', {method: 'POST',
        headers: {'X-Editor-Token': t, 'Content-Type': 'application/json'},
        body: JSON.stringify({pages: [i], delta: 90})});
      return r.status; }""", index)
    if status != 200:
        raise Precondition(f"the turn behind the page answered {status}")


def test_the_stale_refusal_stays_readable_with_the_whole_document_checked(page, ui):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    _pre(lambda: expect(dialog).to_be_visible(), "the window is open")
    dialog.get_by_label("Contenu").select_option(label="Copie")
    _pre(lambda: expect(dialog.get_by_label("Tout le document")).to_be_checked(), "the whole document is checked")
    # precondition: the first preview is drawn, the window rests
    page.wait_for_function("() => !!document.querySelector('#tampons-preview').getAttribute('src')")
    page.wait_for_timeout(600)
    revision = page.evaluate("() => Editor.state.doc.revision")
    _turn_behind(page, 2)
    dialog.get_by_role("button", name="Valider", exact=True).click()
    _pre(lambda: expect(dialog.locator("#tampons-error")).to_have_text(STALE), "the pose is refused")
    page.wait_for_function("() => Editor.state.doc.pages[2].rotation === 90")
    # precondition: the pose was refused, nothing was stamped (only the turn changed the revision)
    now = page.evaluate("() => Editor.state.doc.revision")
    if now != revision + 1:
        raise Precondition(f"revision {now}, expected {revision + 1}: something was stamped")
    _pre(lambda: expect(dialog).to_be_visible(), "the window stays open")
    # the human reads: two seconds later, no gesture made in between
    page.wait_for_timeout(2000)
    shown = page.evaluate("""() => [...document.querySelectorAll('#tampons-dialog [role=alert], #tampons-dialog .error')]
      .filter((e) => !e.hidden && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().height > 0)
      .map((e) => e.textContent)""")
    assert STALE in shown, shown
