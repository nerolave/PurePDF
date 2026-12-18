"""Step 57, point 17 (defect B18 of step 53): with « Tout le document » checked, the refusal of a
pose on a stale view was wiped by the preview drawn again: the document read again under the open
window asks the preview again (tampons.js, Editor.on("change")), and the preview, on success,
hid #tampons-error, about 300 ms after the refusal appeared.

Expected: « Le document a changé entre-temps : les pages sont à jour, recommencez. » stays
readable under the preview once the preview of the document of now is drawn, until the human acts
again. The wait is for that drawing (the answer of the preview, then two frames), never a delay.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401

STALE = "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez."

TURN_BEHIND = """async (i) => {
  const t = new URLSearchParams(location.hash.slice(1)).get('token');
  const r = await fetch('/api/pages/rotate', {method: 'POST',
    headers: {'X-Editor-Token': t, 'Content-Type': 'application/json'},
    body: JSON.stringify({pages: [i], delta: 90})});
  return r.status; }"""

FRAMES = "() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))"


def test_the_stale_refusal_stays_under_the_preview_drawn_again(page, ui):
    f.open_doc(page, g.long_pdf(5), name="cinq.pdf")
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Contenu").select_option(label="Copie")
    expect(dialog.get_by_label("Tout le document")).to_be_checked()
    page.wait_for_function("() => !!document.querySelector('#tampons-preview').getAttribute('src')")
    now = page.evaluate("() => Editor.state.doc.revision") + 1
    assert page.evaluate(TURN_BEHIND, 2) == 200
    error = dialog.locator("#tampons-error")
    # the refusal, then the preview of the document of now that the reading again asks
    with page.expect_response(lambda r: r.url.endswith("/api/tampons/preview")
                              and f'"revision":{now}' in (r.request.post_data or "")):
        dialog.get_by_role("button", name="Valider", exact=True).click()
        expect(error).to_have_text(STALE)
    page.wait_for_function("() => Editor.state.doc.pages[2].rotation === 90")
    page.evaluate(FRAMES)
    expect(error).to_be_visible()
    expect(error).to_have_text(STALE)
    under = page.evaluate("""() => document.getElementById('tampons-error').getBoundingClientRect().top
      >= document.getElementById('tampons-preview').getBoundingClientRect().bottom - 0.5""")
    assert under, "the refusal is not under the preview"
