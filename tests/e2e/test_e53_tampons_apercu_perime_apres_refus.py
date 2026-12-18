"""Defect (t5 ergonomics, step 53): after a stale refusal the preview keeps the page of before.

« Numéros et tampons » is open on page 1 (portrait). Behind the page, page 1 is turned by 90
degrees (a stale view). « Valider » is refused with « Le document a changé entre-temps : les
pages sont à jour, recommencez. »; validate() refreshes the document and resets the scope
(reset({ keep: true })), but asks no new preview: the image still shows the portrait page,
while the page the next « Valider » stamps is now landscape. Recette point 6: the preview shows
the current page before « Valider ».

Expected: after the refusal, once the document is read again, the preview shows the current
page as it is now (landscape: image wider than tall).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

STALE = "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez."
SHAPE = "() => { const i = document.querySelector('#tampons-preview'); return [i.naturalWidth, i.naturalHeight]; }"


def test_the_preview_follows_the_page_turned_after_a_stale_refusal(page, ui):
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Page courante (1)").check()
    page.wait_for_function("() => { const i = document.querySelector('#tampons-preview');"
                           " return i.getAttribute('src') && i.complete && i.naturalWidth > 0; }")
    page.wait_for_timeout(800)
    w, h = page.evaluate(SHAPE)
    assert w < h, (w, h)  # precondition: portrait page in the preview
    status = page.evaluate("""async () => {
      const t = new URLSearchParams(location.hash.slice(1)).get('token');
      const r = await fetch('/api/pages/rotate', {method: 'POST',
        headers: {'X-Editor-Token': t, 'Content-Type': 'application/json'},
        body: JSON.stringify({pages: [0], delta: 90})});
      return r.status; }""")
    assert status == 200
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog.locator("#tampons-error")).to_have_text(STALE)
    page.wait_for_function("() => Editor.state.doc.pages[0].rotation === 90")
    page.wait_for_timeout(3000)
    w2, h2 = page.evaluate(SHAPE)
    print("preview before", (w, h), "after", (w2, h2))
    assert w2 > h2, f"the preview still shows the page of before the change: {(w2, h2)}"
