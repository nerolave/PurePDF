"""Step 98 (31/B11): « Fermer » pressed while a long operation changes a document not modified yet: the
message promises the closing, then the question on the changes comes."""

from __future__ import annotations

import time

from playwright.sync_api import expect

import test_e24_pinceau_page as e24
from app.engine import document


def test_a_closing_asked_during_an_operation_is_not_promised(page, ui, monkeypatch):
    asked = []
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    e24.open_doc(page, ui)
    real = document.apply

    def slow(name, fn, *args, **kwargs):
        def held(doc):
            time.sleep(4)
            return fn(doc)
        return real(name, held, *args, **kwargs)

    monkeypatch.setattr(document, "apply", slow)
    ui.command(page, "Tourner à droite").click()
    page.wait_for_timeout(300)
    page.locator("#btn-close").click()
    told = page.locator(".message.info").filter(has_text="Le document termine une opération")
    expect(told).to_have_count(1)
    text = told.inner_text()
    for _ in range(60):
        if asked:
            break
        page.wait_for_timeout(100)
    assert asked, "precondition: the question on the changes came"
    assert "il se fermera ensuite" not in text, text
