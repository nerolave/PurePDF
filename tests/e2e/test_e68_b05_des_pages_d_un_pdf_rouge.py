"""Step 68, defect: pages inserted from a red PDF leave the analysis of the document as it was.

``javascript.analyse`` keeps its result on the document object (``doc._e68_scripts``) and nothing
clears it when an operation changes the document in place. Insert the pages of a PDF whose
calculation script calls ``app.launchURL`` and ``this.submitForm`` (``e68_pdfs.output_pdf``, red
banner alone) into a clean form whose JavaScript is allowed: its widgets and their scripts come
with the pages, yet GET /api/javascript still says « 3 calculs automatiques », not dangerous, and
the choice « autorisé » stays. ``_state`` then remembers the content of the next save as allowed,
so the file reopens allowed with a script of output, never through « Détails ». Recette 68,
points 1 to 3 and 6; property 4 (a red PDF is never allowed by memory).

Expected: after the insertion, the reply lists the script of output and says ``dangerous``.
Observed: the same three calculations as before, ``dangerous`` false.
"""

from __future__ import annotations

import base64

from playwright.sync_api import expect

from fixtures import e68_pdfs as f


def _state(page):
    return page.evaluate("() => Editor.api('/api/javascript')")


def test_pages_of_a_red_pdf_inserted_make_the_document_red(page, ui):
    ui.open_bytes(page, "propre.pdf", f.human_scripts_pdf())
    ui.wait_open(page, "propre.pdf", 1)
    before = _state(page)
    assert before["javascript"] and not before["dangerous"], before
    allowed = page.evaluate("() => Editor.api('/api/javascript', {method: 'POST', json: {allowed: true, confirm: false}})")
    assert allowed["allowed"] is True, allowed

    red = base64.b64encode(f.output_pdf()).decode()
    page.evaluate("""async (b64) => {
        const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
        const form = new FormData();
        form.append('files', new Blob([bytes], {type: 'application/pdf'}), 'rouge.pdf');
        form.append('options', JSON.stringify({after: 0}));
        await Editor.api('/api/pages/insert', {form});
        await Editor.refresh();
    }""", red)
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")
    assert len(fields["fields"]) > 8, [x["name"] for x in fields["fields"]]  # the red widgets came

    after = _state(page)
    classes = [s["class"] for s in after["scripts"]]
    assert "output" in classes and after["dangerous"], (classes, after["dangerous"], after["allowed"])


def test_the_choice_allowed_does_not_hold_for_the_red_pages_nor_their_save(page, ui, tmp_path):
    """The other half of the category: the state « allowed » follows the content too. After the
    insertion the JavaScript is blocked again (the banner asks), and a save of that content is
    never remembered as allowed."""
    ui.open_bytes(page, "propre.pdf", f.human_scripts_pdf())
    ui.wait_open(page, "propre.pdf", 1)
    page.evaluate("() => Editor.api('/api/javascript', {method: 'POST', json: {allowed: true, confirm: false}})")
    red = base64.b64encode(f.output_pdf()).decode()
    page.evaluate("""async (b64) => {
        const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
        const form = new FormData();
        form.append('files', new Blob([bytes], {type: 'application/pdf'}), 'rouge.pdf');
        form.append('options', JSON.stringify({after: 0}));
        await Editor.api('/api/pages/insert', {form});
        await Editor.refresh();
    }""", red)
    expect(page.locator("#doc-pages")).to_have_text("2 pages")
    after = _state(page)
    assert after["allowed"] is False, after["allowed"]
    target = str(tmp_path / "melange.pdf")
    page.evaluate("p => Editor.api('/api/document/save', {json: {path: p}})", target)
    saved = _state(page)
    assert saved["allowed"] is False and saved["remembered"] is False, saved
