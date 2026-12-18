"""Step 25, B51 (07/B27): after a drop in the zone, the viewer kept the dotted outline of
the drag and drop.

The drop of the zone stops its propagation, so the drop listener of core.js, which takes
the class « dragging » off #viewer, never heard it: the outline stayed until the next drop
outside the zone.

Expected: the outline goes at the drop, whatever was dropped (a text, a file), without
changing core.js.
"""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import expect

from fixtures import e07_pdfs
from test_e25_b46_07_b19_un_paragraphe_du_pdf import open_zone
from test_e25_b50_07_b26_un_pdf_depose_sur import drop_file

TEXT_DROP = """() => {
  const dt = new DataTransfer();
  dt.setData('text/plain', 'déposé');
  const el = document.querySelector('.e07-zone');
  const r = el.getBoundingClientRect();
  const at = { dataTransfer: dt, bubbles: true, cancelable: true,
               clientX: r.right - 3, clientY: r.bottom - 3 };
  document.getElementById('viewer').dispatchEvent(new DragEvent('dragover', at));
  el.dispatchEvent(new DragEvent('dragover', at));
  el.dispatchEvent(new DragEvent('drop', at));
}"""


@pytest.mark.parametrize("what", ["text", "file"])
def test_outline_goes_at_a_drop_in_the_zone(page, ui, what):
    open_zone(page, ui, e07_pdfs.CASES["rapport"]["build"](), name="rapport.pdf")
    if what == "text":
        page.evaluate(TEXT_DROP)
        expect(page.locator(".e07-zone")).to_contain_text("déposé")
    else:
        drop_file(page)
    expect(page.locator("#viewer")).not_to_have_class(re.compile(r"\bdragging\b"))
