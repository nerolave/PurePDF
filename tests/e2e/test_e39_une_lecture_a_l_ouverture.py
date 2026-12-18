"""Step 39, tour 3: a document opened with the task Formulaire shown in « Préparer » reads its
fields once.

At commit c1f861f (B05) ``app/static/formprep.js`` drops, on the event ``open`` of core, the read
that ``sync`` had just asked on ``change`` for the revision of the document opened, and asks it
again: two ``GET /api/formprep/fields`` for one revision, the first one thrown away (reads piled
up, point 9 of step 38). A revision number never comes back (``_revisions`` of
``app/engine/document.py`` counts for the whole process), so the read under way is already the
read of the document opened.

Expected (recipe of step 39: one read per revision, an opening included): one read after the
opening, and « Préparer » shows the fields of the document opened.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

COUNT = """() => {
  const fetch0 = window.fetch;
  window.__fields = 0;
  window.fetch = function (input, init) {
    const url = String((input && input.url) || input);
    if (/\\/api\\/formprep\\/fields(\\?|$)/.test(url)) window.__fields++;
    return fetch0.apply(this, arguments);
  };
}"""


def _form(path, names) -> None:
    doc = pymupdf.open()
    p = doc.new_page(width=595, height=842)
    p.insert_text((72, 100), "Formulaire", fontsize=14)
    for i, name in enumerate(names):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.rect = pymupdf.Rect(72, 200 + 40 * i, 300, 224 + 40 * i)
        p.add_widget(w)
    doc.save(str(path))
    doc.close()


def test_a_document_opened_in_preparer_reads_its_fields_once(page, ui, tmp_path):
    first, second = tmp_path / "premier.pdf", tmp_path / "second.pdf"
    _form(first, ("Nom", "Ville"))
    _form(second, ("Nom", "Ville", "Pays"))
    side = page.locator("#side")
    fields = page.locator(".e29-field")

    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(first))
    ui.wait_open(page, "premier.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
    side.get_by_role("button", name="Préparer", exact=True).click()
    expect(fields).to_have_count(2)

    page.evaluate(COUNT)
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(second))
    ui.wait_open(page, "second.pdf", 1)
    page.wait_for_function("() => Editor.callsAnswered().then(() => true)")
    page.wait_for_timeout(500)
    reads = page.evaluate("() => window.__fields")
    if page.locator("#app-frame").get_attribute("data-formulaire") == "preparer":
        expect(fields).to_have_count(3)
    assert reads == 1, f"the document opened asked GET /api/formprep/fields {reads} times, not once"
