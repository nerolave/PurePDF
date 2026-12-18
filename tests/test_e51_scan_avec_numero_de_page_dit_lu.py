"""Step 51, security pass t2: a scan that carries a page number is said read by the search.

Defect: a scanned page not made searchable, on which a program added a small text (a page
number, a stamp), counts as read for « Chercher et masquer »: ``unread`` is 0, no page is
announced, and the IBAN printed in the scan is not found. The search pretends to have read
the page, and the user leaves the IBAN in the file thinking there was none. Expected (recipe
point 7): the pages whose content is a scan without searchable text are announced with
their number, whatever small text a program put over them.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure
from fixtures import e51_pdfs as F


def _scan_with_page_number() -> bytes:
    pix = F._ink_page([("IBAN " + F.iban(), (72, 250)), ("Bonjour Madame", (72, 400))])
    doc = pymupdf.open()
    page = doc.new_page(width=F.A4[0], height=F.A4[1])
    page.insert_image(page.rect, stream=pix.tobytes("png"))
    page.insert_text((280, 820), "Page 1", fontsize=9)
    return doc.tobytes(garbage=3, deflate=True)


def test_a_scan_with_a_page_number_is_announced_not_read():
    document.open_bytes(_scan_with_page_number(), name="scan.pdf", discard=True)
    with document.locked() as doc:  # precondition: one image over the page, the IBAN not in its text
        page = doc[0]
        assert len(page.get_images()) == 1 and F.iban().split()[0] not in page.get_text()
        assert page.get_text().split() == ["Page", "1"]
    found = structure.find(["iban"], "")
    assert found["occurrences"] == []
    assert found["unread"] == 1 and found["unread_pages"] == [0], \
        f"the scan is said read: unread={found['unread']}, unread_pages={found['unread_pages']}"
