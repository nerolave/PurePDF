"""B16 (step 53): after a refusal on a stale view, a choice of pages is asked again in every window.

A page number chosen on the old document designates nothing sure on the new one. The rule of
scopeField (app/static/pages.js), common to « Numéros et tampons », « Imprimer » and « PDF vers
Word »: « Tout le document » checked stays checked; any other scope is unchecked, the range keeps
its text as typed, « Le document a changé : choisissez de nouveau les pages. » stands under the
field (role alert), the focus goes to the first radio button, and the main button prepares and
sends nothing while no scope is checked.

« Imprimer » and « PDF vers Word » meet the refusal in read(), when the engine reads the range
on a revision the document left. ``window.print`` is replaced by a counter, as in
tests/e2e/test_e17_impression_page.py: no printer is ever reached. « Tout le document » is never
refused there (read() asks the engine nothing for it), so its case is the stamp's, refused by the
pose itself.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

AGAIN = "Le document a changé\u00a0: choisissez de nouveau les pages."
STALE = "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez."
COUNTER = """() => {
  window.__prints = [];
  window.print = () => { window.__prints.push(1); };
}"""


def _turn_behind(page, index: int) -> None:
    """A change made on the engine behind the page: the view shown becomes stale."""
    status = page.evaluate("""async (i) => {
      const t = new URLSearchParams(location.hash.slice(1)).get('token');
      const r = await fetch('/api/pages/rotate', {method: 'POST',
        headers: {'X-Editor-Token': t, 'Content-Type': 'application/json'},
        body: JSON.stringify({pages: [i], delta: 90})});
      return r.status; }""", index)
    assert status == 200, status


def _checked(dialog) -> list[str]:
    return dialog.evaluate("(d) => [...d.querySelectorAll('.scope input[type=radio]')]"
                           ".filter((r) => r.checked).map((r) => r.value)")


def _asked_again(page, dialog, typed: str) -> None:
    expect(dialog.get_by_role("alert")).to_have_text(AGAIN)
    page.wait_for_function("() => Editor.state.doc.pages[2].rotation === 90")
    page.wait_for_timeout(500)
    assert _checked(dialog) == [], _checked(dialog)
    expect(dialog.get_by_label("Plage de pages")).to_have_value(typed)
    expect(dialog.locator(".scope input[type=radio]").first).to_be_focused()


def test_print_refused_on_a_stale_range_unchecks_it_and_enter_prints_nothing(page):
    page.evaluate(COUNTER)
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/document/page/" in r.url and "zoom=2.8" in r.url else None)
    page.keyboard.press("Control+p")
    dialog = page.locator("#print-scope-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Plage de pages").fill("2-3")
    expect(dialog.get_by_label("Plage", exact=True)).to_be_checked()
    _turn_behind(page, 2)
    page.keyboard.press("Enter")
    _asked_again(page, dialog, "2-3")
    # Entrée again, nothing checked: nothing prepared, nothing printed, the window stays
    page.keyboard.press("Enter")
    page.wait_for_timeout(800)
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("alert")).to_have_text(AGAIN)
    assert asked == [] and page.evaluate("window.__prints") == []
    # the choice made again on the document of now prints exactly those pages
    dialog.get_by_label("Plage", exact=True).check()
    expect(dialog.get_by_role("alert")).to_be_hidden()
    page.keyboard.press("Enter")
    page.wait_for_function("() => window.__prints.length === 1")
    assert sorted({int(u.split("/api/document/page/")[1].split(".png")[0]) for u in asked}) == [1, 2]


def test_word_refused_on_a_stale_range_unchecks_it_and_writes_nothing(page, ui):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    ui.command(page, "PDF vers Word").click()
    dialog = page.locator("#pages-word-dialog")
    expect(dialog).to_be_visible()
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.url.endswith("/api/convert/pdf-to-word") else None)
    dialog.get_by_label("Plage de pages").fill("4")
    _turn_behind(page, 2)
    dialog.get_by_role("button", name="Choisir le fichier").click()
    _asked_again(page, dialog, "4")
    dialog.get_by_role("button", name="Choisir le fichier").click()
    page.wait_for_timeout(800)
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("alert")).to_have_text(AGAIN)
    # no file asked, nothing converted: the window is still the one of the scopes
    expect(page.locator("dialog[open]")).to_have_count(1)
    assert sent == []
    # typing in the range checks « Plage » again and takes the message away
    dialog.get_by_label("Plage de pages").fill("4")
    expect(dialog.get_by_label("Plage", exact=True)).to_be_checked()
    expect(dialog.get_by_role("alert")).to_be_hidden()


def test_the_whole_document_checked_before_a_stale_refusal_stays_checked(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Contenu").select_option(label="Copie")
    assert _checked(dialog) == ["all"]
    _turn_behind(page, 2)
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog.locator("#tampons-error")).to_have_text(STALE)
    page.wait_for_function("() => Editor.state.doc.pages[2].rotation === 90")
    page.wait_for_timeout(500)
    # « Tout le document » still means the same pages: kept, nothing asked
    assert _checked(dialog) == ["all"]
    expect(dialog.locator(".scope .error")).to_be_hidden()
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog).to_be_hidden()
    out = tmp_path / "tampon.pdf"
    f.save_as(page, out)
    page.wait_for_function("(p) => Editor.state.doc && Editor.state.doc.path === p && !Editor.state.doc.modified",
                           arg=str(out))
    with pymupdf.open(str(out)) as doc:
        assert ["Copie" in doc[k].get_text() for k in range(doc.page_count)] == [True] * 5
