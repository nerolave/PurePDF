"""Fix of 2026-11-29 (review of the engine, finding 1): ``insert_pdf`` from the open document
changed it outside the undo history.

PyMuPDF ``insert_pdf`` deletes ``/Popup`` and ``/P`` of every annotation of the page it copies,
in the document it copies FROM (``page_merge``). ``textlayer.hidden_image`` (a read path, asked
by the page when a text of the editor is clicked) copied the page from the open document, and
``scanedit`` copied its trial page from the working copy that later becomes the document.

Expected: ``hidden_image`` leaves every object of the open document as it was, and a scanned page
made editable keeps the popup and the page of its note.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, ocr, scanedit, textlayer
from fixtures import e05_pdfs, e35_pdfs


def _note(page: pymupdf.Page, at=(400, 40)) -> None:
    """A sticky note with its popup, as a reader writes it."""
    annot = page.add_text_annot(at, "Vu")
    annot.set_popup(pymupdf.Rect(at[0], at[1] + 20, at[0] + 150, at[1] + 80))
    annot.update()


def _objects() -> dict[int, str]:
    with document.locked() as doc:
        return {x: doc.xref_object(x, compressed=False) for x in range(1, doc.xref_length())}


def _notes(page_no: int = 0) -> list[int]:
    with document.locked() as doc:
        return [a.xref for a in doc[page_no].annots(types=[pymupdf.PDF_ANNOT_TEXT])]


def test_hidden_image_leaves_the_annotations_of_the_open_document_as_they_are():
    src = pymupdf.open()
    page = src.new_page()
    page.insert_text((72, 100), "Texte de la page", fontsize=12)
    _note(page)
    document.open_bytes(src.tobytes(), name="note.pdf")
    made = textlayer.add({"page": 0, "x": 120, "y": 200, "text": "Bonjour", "font": "helv",
                          "size": 16, "color": "#1e3c8c"})
    (note,) = _notes()
    before = _objects()
    assert "/Popup" in before[note] and "/P " in before[note]  # precondition: a note with both keys
    with document.locked() as doc:
        snapshot = document._snapshot(doc)
    info = document.info()

    reply = textlayer.hidden_image({"page": 0, "id": made["id"], "zoom": 1})

    assert reply["png"].startswith("data:image/png;base64,")
    after = _objects()
    assert sorted(x for x in before if before[x] != after.get(x)) == []
    assert len(after) == len(before)
    with document.locked() as doc:
        assert document._snapshot(doc) == snapshot
    assert document.info() == info


def test_a_scanned_page_made_editable_keeps_the_popup_of_its_note(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    src = pymupdf.open("pdf", e35_pdfs.letter(150).data)
    _note(src[0])  # in the top margin, away from the letter
    document.open_bytes(src.tobytes(), name="lettre-annotee.pdf")
    (note,) = _notes()
    before = _objects()[note]
    assert "/Popup" in before and "/P " in before
    try:
        done = scanedit.convert()
    finally:
        scanedit.cancel()
        scanedit.wait(120)
    assert done["state"] == "done", done
    assert done["results"][0]["converted"] > 0, done  # the trial copy was made

    (note,) = _notes()
    with document.locked() as doc:
        assert doc.xref_get_key(note, "Popup")[0] == "xref", doc.xref_object(note)
        assert doc.xref_get_key(note, "P") == ("xref", f"{doc[0].xref} 0 R"), doc.xref_object(note)
