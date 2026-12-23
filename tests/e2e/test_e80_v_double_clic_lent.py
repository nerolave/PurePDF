"""Step 80, validator: an ordinary double click (Windows allows 500 ms between the two presses) or
Enter held down opens the remark once, not two mails or several tickets.

``test_a_double_click_opens_one_ticket`` clicks twice in the same task, while the first call is
still out; here the first call has already answered when the second press comes, as it does with a
hand on a mouse. The browser and the mail program are never opened: ``liens._open_external`` is
replaced by a record that takes 100 ms.
"""

from __future__ import annotations

import time

import pytest
from playwright.sync_api import expect

from app.engine import liens


@pytest.fixture
def opened(monkeypatch):
    seen = []

    def opens(uri):
        time.sleep(0.1)
        seen.append(uri)
    monkeypatch.setattr(liens, "_open_external", opens)
    return seen


@pytest.fixture
def shown(page, opened):
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="À propos", exact=True).click()
    page.get_by_role("button", name="Envoyer une remarque", exact=True).click()
    dialog = page.get_by_role("dialog", name="Envoyer une remarque")
    expect(dialog).to_be_visible()
    dialog.get_by_role("textbox", name="Titre").fill("Le bouton ne répond pas")
    return dialog


@pytest.mark.parametrize("name", ["Par mail", "Sur GitHub"])
def test_a_double_click_of_300_ms_opens_the_remark_once(page, shown, opened, name):
    box = shown.get_by_role("button", name=name, exact=True).bounding_box()
    # in the upper part of the button: the message said after the first press makes the window higher,
    # which moves the button up by 10 to 25 px under the pointer
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 6)
    page.mouse.down(click_count=1)
    page.mouse.up(click_count=1)
    page.wait_for_timeout(300)
    page.mouse.down(click_count=2)
    page.mouse.up(click_count=2)
    page.wait_for_timeout(600)
    assert len(opened) == 1, f"one double click opened {len(opened)} remarks"


def test_enter_held_down_opens_one_ticket(page, shown, opened):
    shown.get_by_role("button", name="Sur GitHub", exact=True).focus()
    for _ in range(12):   # the first press, then the repetition of the keyboard
        page.keyboard.down("Enter")
        page.wait_for_timeout(35)
    page.keyboard.up("Enter")
    page.wait_for_timeout(600)
    assert len(opened) == 1, f"one press of Enter opened {len(opened)} tickets"
