"""Step 52, defect of the validator (t1 ergonomics): « Jeter » by the keyboard loses the focus.

With two copies of rescue proposed, « Jeter » on one (Entrée, then the question accepted) rebuilds the
list: the button that held the focus is gone and the focus falls on <body>, behind the modal
« Copies de secours » that stays open. Expected: the keyboard suffices, the focus stays in the
proposal (on the copy left, or a button of the dialog).
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e52_copie_de_secours import Served, _copies, _document, _open_and_change, _wait_copy


def test_throw_by_the_keyboard_keeps_the_focus_in_the_proposal(tmp_path, make_page, _preferences_file):
    started = []
    try:
        for name in ("un.pdf", "deux.pdf"):
            s = Served(tmp_path / f"run{len(started)}", _preferences_file)
            started.append(s)
            _open_and_change(s, _document(tmp_path, name))
            _wait_copy(_preferences_file, len(started))
            s.kill()
        third = Served(tmp_path / "run9", _preferences_file)
        started.append(third)
        page = make_page(third)
        page.on("dialog", lambda d: d.accept())
        dialog = page.locator("#secours-dialog")
        expect(dialog.locator(".secours-copy")).to_have_count(2)
        dialog.get_by_role("button", name="Jeter un.pdf").focus()
        assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Jeter un.pdf"
        page.keyboard.press("Enter")
        expect(dialog.locator(".secours-copy")).to_have_count(1)
        assert len(_copies(_preferences_file)) == 1
        page.wait_for_timeout(300)
        assert page.evaluate("document.getElementById('secours-dialog').open") is True
        where = page.evaluate(
            "(() => { const a = document.activeElement; return a ? a.tagName + ' in dialog: ' + "
            "!!a.closest('#secours-dialog') : null; })()")
        assert where and where.endswith("true"), (
            f"after « Jeter » the focus is on {where}, out of the proposal still open")
    finally:
        for s in started:
            s.kill()


def test_take_of_the_last_copy_puts_the_focus_on_the_page(tmp_path, make_page, _preferences_file):
    """« Reprendre » of the last copy closes the proposal: the focus goes to the page shown, as
    after an opening (focusPage of core.js), never to <body>."""
    started = []
    try:
        s = Served(tmp_path / "run0", _preferences_file)
        started.append(s)
        _open_and_change(s, _document(tmp_path, "seul.pdf"))
        _wait_copy(_preferences_file, 1)
        s.kill()
        second = Served(tmp_path / "run1", _preferences_file)
        started.append(second)
        page = make_page(second)
        dialog = page.locator("#secours-dialog")
        expect(dialog.locator(".secours-copy")).to_have_count(1)
        dialog.get_by_role("button", name="Reprendre seul.pdf").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#doc-name")).to_have_text("seul.pdf")
        expect(dialog).not_to_be_visible()
        page.wait_for_timeout(300)
        where = page.evaluate(
            "(() => { const a = document.activeElement; return a ? (a.id || a.tagName) + ' in viewer: ' + "
            "!!a.closest('#viewer') : null; })()")
        assert where and where.endswith("true"), (
            f"after « Reprendre » of the last copy the focus is on {where}, not on the page shown")
    finally:
        for s in started:
            s.kill()
