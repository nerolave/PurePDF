"""« Fermer le document » in the page (2026-11-24).

The human could not close a document that froze the window (a form of 1 776 fields whose
listing took 36 s): there was no command for it. Expected: a button of the bar and Ctrl+W bring
back the empty screen of the launch; unsaved changes are asked first; a document busy with a
computation says so instead of staying silent, and closes once the computation ends.
"""
from __future__ import annotations

import threading

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from conftest import open_bytes_in_page, wait_open


def _pdf(pages: int = 2) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        doc.new_page()
    return doc.tobytes()


def _close_button(page):
    return page.get_by_role("toolbar", name="Barre d'outils").get_by_role(
        "button", name="Fermer le document", exact=True)


def _expect_closed(page):
    expect(page.locator("#doc-name")).to_have_text("")
    expect(_close_button(page)).to_be_disabled()
    expect(page.get_by_role("button", name="Ouvrir un PDF")).to_be_visible()
    assert page.evaluate("Editor.state.doc") is None
    assert document.info() == {"open": False}


def test_close_button_is_disabled_without_document(page):
    expect(_close_button(page)).to_be_disabled()


def test_close_button_brings_back_the_empty_screen(page):
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    _close_button(page).click()
    _expect_closed(page)
    expect(page.locator(".message.success").last).to_have_text("Document fermé.")
    expect(page.get_by_role("button", name="Ouvrir un PDF")).to_be_focused()


def test_ctrl_w_closes(page):
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    page.locator("#viewer").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+w")
    _expect_closed(page)


def _modified(page):
    document.apply("rotate", lambda doc: doc[0].set_rotation(90), label="Rotation")
    page.evaluate("Editor.refresh()")
    expect(page.locator("#doc-modified")).to_be_visible()


def test_unsaved_changes_are_asked_and_kept_on_cancel(page):
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    _modified(page)
    with page.expect_event("dialog") as asked:
        _close_button(page).click()
    message = asked.value.message
    asked.value.dismiss()
    assert "fermer le document" in message, message
    page.wait_for_timeout(500)  # a close sent despite « Annuler » would have ended by now
    expect(page.locator("#doc-name")).to_have_text("a.pdf")
    assert page.evaluate("Editor.state.doc") is not None
    assert document.info()["open"] is True and document.is_modified()


def test_unsaved_changes_dropped_when_agreed(page):
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    _modified(page)
    page.once("dialog", lambda dialog: dialog.accept())
    _close_button(page).click()
    _expect_closed(page)


class _Busy:
    """The document lock held by another thread, as the listing of a huge form held it."""

    def __enter__(self):
        self.taken, self.release = threading.Event(), threading.Event()

        def computation():
            with document._lock:
                self.taken.set()
                self.release.wait(30)

        self.thread = threading.Thread(target=computation, daemon=True)
        self.thread.start()
        assert self.taken.wait(5)
        return self

    def __exit__(self, *exc):
        self.release.set()
        self.thread.join(5)


def test_a_busy_document_says_so_then_closes(page):
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    with _Busy():
        _close_button(page).click()
        expect(page.locator(".message.info").last).to_contain_text("Le document termine une opération", timeout=5000)
        # still open while the computation runs
        assert page.evaluate("Editor.state.doc") is not None
    _expect_closed(page)


def test_closing_the_window_asks_even_when_the_document_is_busy(page):
    """The closing of the window (Editor.askClose, called by app.window) used to wait for the
    engine without end: the question never came and the window stayed open."""
    open_bytes_in_page(page, "a.pdf", _pdf())
    wait_open(page, "a.pdf", 2)
    with _Busy():
        # what app.window.ask_page sends for a busy document: modified_or_busy() is True
        page.evaluate("() => { Editor.askClose(true); }")
        expect(page.locator("#close-dialog")).to_be_visible(timeout=5000)
