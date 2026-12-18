"""Step 25, B50 (07/B26): a PDF dropped on the open zone was neither opened nor told.

A PDF file dropped on the zone being modified: nothing happened, no message (the drop of
the zone keeps the text in progress). Dropped outside the zone, the question « Abandonner
le texte en cours de modification ? » came, then the PDF opened (right).

Expected: a word that says a file is dropped outside the zone; the text in progress kept.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e04_pdfs, e07_pdfs
from test_e25_b46_07_b19_un_paragraphe_du_pdf import open_zone

# a file dragged over the viewer, then over the zone, and dropped there (the data of a drop
# from the explorer: a File in the DataTransfer)
FILE_DROP = """([data, target]) => {
  const dt = new DataTransfer();
  dt.items.add(new File([new Uint8Array(data)], 'autre.pdf', { type: 'application/pdf' }));
  const el = document.querySelector(target);
  const r = el.getBoundingClientRect();
  const at = { dataTransfer: dt, bubbles: true, cancelable: true,
               clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
  document.getElementById('viewer').dispatchEvent(new DragEvent('dragover', at));
  el.dispatchEvent(new DragEvent('dragover', at));
  el.dispatchEvent(new DragEvent('drop', at));
}"""


def drop_file(page, target=".e07-zone"):
    page.evaluate(FILE_DROP, [list(e04_pdfs.base14_pdf()), target])


def test_file_dropped_on_the_zone_is_told_and_the_text_kept(page, ui):
    zone = open_zone(page, ui, e07_pdfs.CASES["rapport"]["build"](), name="rapport.pdf")
    zone.click()
    page.keyboard.press("Control+End")
    page.keyboard.type(" garde")
    drop_file(page)
    expect(page.locator(".message.info").last).to_have_text(
        "Pour ouvrir ce fichier, déposez-le hors de la zone de texte en cours de modification.")
    expect(page.locator(".e07-zone")).to_contain_text("garde")
    expect(page.locator("#doc-name")).to_have_text("rapport.pdf")
