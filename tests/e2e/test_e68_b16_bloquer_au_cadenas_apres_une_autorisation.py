"""Step 68, tour 8 ergonomics: blocking by the lock brings back the banner the user had closed.

Path of the user: open the clean form (three calculations), click « Laisser bloqué » on the
banner, allow by the lock of « Protection » (« JavaScript autorisé »), then click the lock
again to block (« JavaScript bloqué », message « JavaScript bloqué pour ce fichier. »). The
banner « Ce PDF contient 3 calculs automatiques… » with « Activer les calculs » and « Laisser
bloqué » shows again at the top of the document, right after the user's own choice to block.
Since tour 8 an allowing forgets « Laisser bloqué » (dismissed.delete in take()), and the
block of the user does not set it again; before tour 8 the banner stayed closed here.

Expected: a block the user chose by the lock is his answer; the banner does not come back for
it (it comes back only for a content blocked again without his choice).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e68_pdfs as f


def test_a_block_chosen_at_the_lock_does_not_bring_back_the_banner(page, ui):
    ui.open_bytes(page, "propre.pdf", f.human_scripts_pdf())
    ui.wait_open(page, "propre.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    banner = page.locator("#js-banner")
    expect(banner).to_be_visible()
    banner.get_by_role("button", name="Laisser bloqué").click()
    expect(banner).to_be_hidden()
    ui.open_task(page, "Protection")
    lock = page.locator("#protection-javascript")
    lock.click()
    expect(lock).to_have_text("JavaScript autorisé")
    lock.click()
    expect(lock).to_have_text("JavaScript bloqué")
    # precondition, read apart: the block is the user's (its own line), and the same scripts
    expect(page.locator(".message", has_text="JavaScript bloqué pour ce fichier")).to_have_count(1)
    state = page.evaluate("() => Editor.api('/api/javascript')")
    assert state["allowed"] is False and len(state["scripts"]) == 3, state
    page.wait_for_timeout(800)
    expect(banner).to_be_hidden()
