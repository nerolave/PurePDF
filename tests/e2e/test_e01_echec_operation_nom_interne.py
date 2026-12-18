"""Defect (validator, ergonomics pass, round 1): the message of a failed operation shows
the internal code name given to ``document.apply(name, fn)``, an English identifier.

The contract documents ``document.apply("rotate", ...)``; core.js builds the message
"L'opération « <name> » a échoué ..." from that raw name, so the user reads
"L'opération « broken » a échoué" (here the fake module of the tests), and in the
next steps "« rotate »", "« redact »", and so on.

Expected (recipe points 18 and 24): the failure is said by a message entirely in
French; no internal English identifier is shown to the user.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


def test_failed_operation_message_has_no_internal_name(ext_page, ui):
    page = ext_page
    ui.open_bytes(page, "doc.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "doc.pdf", 1)
    page.get_by_role("button", name="Opération en échec").click()
    message = page.locator(".message.error").last
    expect(message).to_contain_text("a échoué")
    text = message.inner_text()
    # The fake route registers its operation as apply("broken", ...).
    assert "broken" not in text, f"internal operation name shown to the user: {text!r}"
