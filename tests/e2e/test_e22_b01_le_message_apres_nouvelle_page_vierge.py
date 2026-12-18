"""Step 22, defect: the message after « Nouvelle page vierge » says « Document ouvert : Sans titre.pdf ».

Defect: a click on the button of the bar (or of the empty screen, or Ctrl+N) creates the blank
document, never written to the disk, but the message of the panel says « Document ouvert : Sans
titre.pdf », the words of « Ouvrir » for a file of the disk: the human can believe a file named
« Sans titre.pdf » was opened, and is not told that the page is new and not saved yet.

Expected: the message says what happened, a new blank page created (as « Images vers PDF » says
« Nouveau document de 1 page créé à partir des images (non enregistré). »), and not that a document
was opened.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect


class PreconditionError(Exception):
    pass


def test_message_after_new_blank_page_says_it_was_created_not_opened(page):
    page.get_by_role("toolbar", name="Barre d'outils").get_by_role(
        "button", name="Nouvelle page vierge (Ctrl+N)", exact=True).click()
    try:
        expect(page.locator("#doc-name")).to_have_text("Sans titre.pdf")
    except AssertionError as exc:
        raise PreconditionError(f"the blank document is not shown: {exc}") from None
    # precondition, read apart: the blank document is open, without a file
    doc = page.evaluate("Editor.state.doc")
    if doc["path"] is not None or doc["page_count"] != 1:
        raise PreconditionError(f"not the blank document: {doc['path']!r}, {doc['page_count']} pages")
    message = page.locator(".message.success").last
    expect(message).to_be_visible()
    text = message.inner_text()
    assert not text.startswith("Document ouvert"), text
    assert re.search(r"vierge|cré|nouve", text, re.IGNORECASE), text
