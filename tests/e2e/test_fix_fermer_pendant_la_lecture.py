"""Closing PurePDF while the scanned pages of a long document are read, nothing changed.

Found by the full suite of 1.45 (2026-12-23): with pages of one second to read and to draw, the
question of the closing (``GET /api/document``) had no answer within its 2 s, and the page asked to
save a document nobody had changed. Now the engine answers while pages are read or drawn
(``document.unsaved``); busy with anything else, it still counts as changed (test_fix_fermer_document).
"""

from __future__ import annotations

import pymupdf
from fixtures import e33_pdfs as F33
from test_fix_detection_scans import contents_page

ROUNDS, PAGES = 10, 90
# the closing as app.window asks it; outside the window it ends without closing anything
CLOSE = """async () => {
  const t = performance.now();
  const shown = new Promise((resolve) => {
    const dialog = document.getElementById('close-dialog');
    new MutationObserver((_, o) => { if (dialog.open) { o.disconnect(); resolve('asked to save'); } })
      .observe(dialog, { attributes: true });
  });
  const said = await Promise.race([Editor.askClose(true).then(() => 'closed'), shown]);
  return [said, Math.round(performance.now() - t)];
}"""


def test_nothing_is_asked_when_an_unchanged_document_closes_while_it_is_read(page, server, ui):
    one, long = contents_page(4000), pymupdf.open()
    for _ in range(PAGES):
        long.insert_pdf(one)
    F33.open_pdf(page, server, long.tobytes(), "long.pdf", PAGES)
    ui.open_task(page, "Corriger")
    page.wait_for_function("Editor.api('/api/scanedit/analysis').then((a) => a.done > 1)", timeout=60_000)
    said = []
    for n in range(ROUNDS):
        page.wait_for_timeout(330)  # never twice at the same moment of the reading of a page
        # the page asks for the pages it shows at the same time, as when the user scrolls then closes
        page.evaluate("(n) => { document.getElementById('viewer').scrollTop = n * 3000; }", n)
        said.append(page.evaluate(CLOSE))
        assert said[-1][0] == "closed", said
    reading = page.evaluate("Editor.api('/api/scanedit/analysis')")
    assert reading["done"] < reading["total"], "the pages were all read before the end: nothing proved"
    print("said", said)
