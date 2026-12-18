"""Step 57, point 13 (defect B03 of step 53): Ctrl+P pressed a few milliseconds after Échap in
« Imprimer » was ignored without a message. Échap closes the window at once, but print.js only
learnt it at the « close » event, handled a moment later: until then it stayed busy and dropped
the Ctrl+P (Editor.print was called, nothing opened; with 600 ms of wait it opened again).

Expected: the window opens again. The closing and the Ctrl+P happen in the same task of the page,
before the « close » event is handled: the moment of the defect, without any timing luck.
``window.print`` is replaced by a counter: no printer is ever reached, the test stops at the
window of the editor.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401
from test_e53_imprimer import COUNTER

CLOSE_THEN_CTRL_P = """() => {
  const d = document.getElementById('print-scope-dialog');
  d.close();
  const closedBefore = !d.open;
  document.body.dispatchEvent(new KeyboardEvent('keydown',
    {key: 'p', code: 'KeyP', ctrlKey: true, bubbles: true, cancelable: true}));
  return closedBefore;
}"""


def test_ctrl_p_right_after_escape_opens_print_again(page):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    dialog = page.locator("#print-scope-dialog")
    page.locator("#viewer").click()
    page.keyboard.press("Control+p")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Page courante").check()
    assert page.evaluate(CLOSE_THEN_CTRL_P) is True
    expect(dialog).to_be_visible()
    expect(dialog.get_by_label("Tout le document")).to_be_checked()
    expect(dialog.get_by_role("button", name="Imprimer", exact=True)).to_be_focused()
    assert page.evaluate("window.__prints") == []
