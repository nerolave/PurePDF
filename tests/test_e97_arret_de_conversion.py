"""Step 97, 35/B07: « Arrêter » accepted while the conversion of a scan waits for the document."""

from __future__ import annotations

import time

import pymupdf

from app.engine import document, scanedit


def test_a_stop_during_the_wait_for_the_document_is_kept(monkeypatch):
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Bonjour")

    def convert(page, *args):
        page.insert_text((72, 200), "converti")
        return {"page": page.number, "converted": 1, "low": 0, "words": 1}

    monkeypatch.setattr(scanedit, "_convert_page", convert)
    monkeypatch.setattr(scanedit, "scanned", lambda: {"pages": [0]})
    monkeypatch.setattr(scanedit.ocr, "_tessdata", lambda: "")  # no OCR here
    document.open_bytes(doc.tobytes(), name="a.pdf")
    try:
        with document._lock:  # a page being drawn, say
            started = scanedit.start(None, "all")
            assert started["state"] == "running"
            deadline = time.monotonic() + 20
            while scanedit.progress()["done"] < 1:
                assert time.monotonic() < deadline, "the page was never converted"
                time.sleep(0.01)
            assert scanedit.cancel()["state"] == "running"
        assert scanedit.wait(20)["state"] == "cancelled"
        assert not document.info()["can_undo"]
        with document.locked() as shown:
            assert "converti" not in shown[0].get_text()
    finally:
        scanedit.wait(20)
        document.close()
