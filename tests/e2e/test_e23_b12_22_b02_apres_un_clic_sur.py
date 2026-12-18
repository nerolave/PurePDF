"""Step 23, B12 (B02 of step 22): after a button of the empty screen, the keyboard focus falls on BODY.

Defect: « Nouvelle page vierge » or « Ouvrir un PDF » of the empty screen, clicked or activated by
the keyboard, opens the document, but the button disappears with the empty screen and the focus is
left on the body of the page: Tab starts again from the top, the arrows scroll nothing.

Expected (decision of the human, 2026-11-18, option 1): after either button of the empty screen,
the keyboard focus is on the page shown (#viewer, « Page affichée »).
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e01_pdfs

FOCUS = "(() => { const a = document.activeElement; return a ? (a.id || a.tagName) : null; })()"


def home(page, name):
    return page.locator("#empty-state").get_by_role("button", name=name, exact=True)


def wait_doc(page, name, pages):
    expect(page.locator("#doc-name")).to_have_text(name)
    expect(page.locator("#doc-pages")).to_have_text(f"{pages} page" + ("s" if pages > 1 else ""))
    expect(page.locator("#empty-state")).to_be_hidden()


@pytest.mark.parametrize("how", ["click", "keyboard"])
def test_new_blank_page_of_the_empty_screen_puts_the_focus_on_the_page(page, how):
    button = home(page, "Nouvelle page vierge")
    if how == "click":
        button.click()
    else:
        button.focus()
        if page.evaluate(FOCUS) != "btn-new-empty":
            raise RuntimeError("precondition: the button of the empty screen does not take the focus")
        page.keyboard.press("Enter")
    wait_doc(page, "Sans titre.pdf", 1)
    expect(page.locator("#viewer")).to_be_focused()


@pytest.mark.parametrize("how", ["click", "keyboard"])
def test_open_a_pdf_of_the_empty_screen_puts_the_focus_on_the_page(page, how):
    button = home(page, "Ouvrir un PDF")
    with page.expect_file_chooser() as chooser:
        if how == "click":
            button.click()
        else:
            button.focus()
            page.keyboard.press("Enter")
    chooser.value.set_files(files=[{"name": "trois.pdf", "mimeType": "application/pdf",
                                    "buffer": e01_pdfs.multi_page_pdf()}])
    wait_doc(page, "trois.pdf", 3)
    expect(page.locator("#viewer")).to_be_focused()


def test_the_bar_button_keeps_its_focus(page):
    """The button of the bar stays visible: the focus stays on it (the fix touches only a lost focus)."""
    bar = page.get_by_role("toolbar", name="Barre d'outils").get_by_role(
        "button", name="Nouvelle page vierge (Ctrl+N)", exact=True)
    bar.focus()
    page.keyboard.press("Enter")
    wait_doc(page, "Sans titre.pdf", 1)
    expect(bar).to_be_focused()
