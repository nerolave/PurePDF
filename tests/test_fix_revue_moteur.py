"""Fix revue-securite (2026-12-27), the engine. A code review named three weak points, each measured:

* a redaction erased the words of the page and left them in the title, the bookmarks and the attached
  files, without a word about it (``structure.leftovers``, ``structure.remove_leftovers``);
* the OCR drew a page at 300 dpi whatever its size (3.8 GB for an A0), and could not be stopped
  (``ocr.dpi_for``, ``ocr.cancel``);
* each undo step held the whole file (1.2 GB after five changes of a PDF of 200 MB): the steps now
  share what they have in common (``document._Kept``).
"""

from __future__ import annotations

import os
import threading
import time

import pymupdf
import pytest

from app.engine import document, ocr, structure
from app.engine.document import DocumentError
from fixtures import e05_pdfs, e06_pdfs
from fixtures import e41_pdfs as F

SECRET = "ZORGLUB42"
A0, A2, A4 = (2384, 3370), (1191, 1684), (595, 842)
WORDS = [(pymupdf.Rect(20, 20, 60, 32), "Total")]


@pytest.fixture(autouse=True)
def _closed():
    yield
    document.close()


# ---- the undo history -----------------------------------------------------------------------

def _heavy(pages: int = 4) -> bytes:
    doc = pymupdf.open()
    for _ in range(pages):
        pix = pymupdf.Pixmap(pymupdf.csRGB, 400, 400, os.urandom(400 * 400 * 3), False)
        doc.new_page().insert_image(pymupdf.Rect(0, 0, 400, 400), pixmap=pix)
    return doc.tobytes()


def _rotations() -> list[int]:
    with document.locked() as doc:
        return [page.rotation for page in doc]


def _held() -> int:
    """The bytes the two stacks take in memory, a part shared by several steps counted once."""
    parts = {id(p): len(p) for stack in (document._s.undo, document._s.redo) for step in stack for p in step[2].parts}
    return sum(parts.values())


def test_the_steps_share_what_did_not_change_and_give_back_every_state():
    data = _heavy()
    document.open_bytes(data, name="lourd.pdf")
    states = [_rotations()]
    for n in range(6):
        document.apply("rotate", lambda d, n=n: d[n % 4].set_rotation(90 * (n // 4 + 1)))
        states.append(_rotations())
    assert len(document._s.undo) == 6
    assert _held() < 1.1 * len(data), "one file and the differences, not six files"
    for state in reversed(states[:-1]):
        document.undo()
        assert _rotations() == state
    assert _held() < 1.1 * len(data), "the redo steps share too"
    for state in states[1:]:
        document.redo()
        assert _rotations() == state


@pytest.mark.parametrize("data", [b"", b"endobj", b"a endobj endobj", b"no end", b"x" * 50 + b"endobj\ntail"])
def test_a_step_gives_back_its_bytes(data):
    first = document._Kept(data, [])
    second = document._Kept(data, [first])
    assert bytes(first) == bytes(second) == data and len(second) == len(data)
    assert all(a is b for a, b in zip(first.parts, second.parts))


# ---- the size of a page read ------------------------------------------------------------------

@pytest.mark.parametrize("size, dpi", [(A4, 300), (A2, 300), (A0, 196)])
def test_the_resolution_goes_down_only_for_a_very_large_page(size, dpi):
    assert ocr.dpi_for(pymupdf.Rect(0, 0, *size)) == dpi


def test_a_very_large_page_is_drawn_within_the_budget_and_read(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    words = [f"montant{n}" for n in "ABCDEFGH"]
    ink = pymupdf.open()
    page = ink.new_page(width=A0[0], height=A0[1])
    for i, word in enumerate(words):  # letters of 12 points: those of a plan
        page.insert_text((200, 300 + 350 * i), f"Plan du niveau {i} {word}", fontsize=12)
    pix = page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
    scan = pymupdf.open()
    page = scan.new_page(width=A0[0], height=A0[1])
    page.insert_image(page.rect, pixmap=pix)
    shot = ocr._Shot(page)
    assert shot.image[0] * shot.image[1] <= ocr.PIXELS * 1.01
    document.open_bytes(scan.tobytes(), name="plan.pdf")
    assert ocr.recognise()["recognised"] == [0]
    with document.locked() as doc:
        text = doc[0].get_text()
        found = [w for w in doc[0].get_text("words") if w[4] == "niveau"]
    assert sum(f"niveau {i}" in text.replace("\n", " ") for i in range(8)) >= 7, text
    assert all(195 < w[0] < 330 for w in found), "the words lie on those of the picture"


# ---- a reading stopped --------------------------------------------------------------------------

def _started(monkeypatch) -> tuple:
    """A reading whose first page waits for the test: (go, thread, out)."""
    go, reached, out = threading.Event(), threading.Event(), {}

    def words(_page, _tessdata):
        reached.set()
        assert go.wait(10)
        return list(WORDS)

    monkeypatch.setattr(ocr, "_tessdata", lambda: "fake")
    monkeypatch.setattr(ocr, "_ocr_words", words)

    def run():
        try:
            out["result"] = ocr.recognise()
        except DocumentError as exc:
            out["code"] = exc.code

    thread = threading.Thread(target=run)
    thread.start()
    assert reached.wait(10)
    return go, thread, out


def test_a_reading_stopped_writes_nothing_and_the_next_one_works(monkeypatch):
    document.open_bytes(F.scan_pdf(3, size=(300, 424)), name="scan.pdf")
    revision = document.info()["revision"]
    go, thread, out = _started(monkeypatch)
    assert ocr.cancel() == {"stopped": True}
    go.set()
    thread.join(10)
    assert out == {"code": "ocr_cancelled"}
    info = document.info()
    assert info["revision"] == revision and not info["modified"] and not info["can_undo"]
    assert ocr.progress()["running"] is False and ocr._jobs == []
    assert ocr.recognise()["recognised"] == [0, 1, 2]


def test_nothing_to_stop():
    assert ocr.cancel() == {"stopped": False}


def test_the_page_being_read_is_left_at_once(monkeypatch):
    """The real child: without the stop, this page of small letters takes several seconds."""
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    ink = pymupdf.open()
    page = ink.new_page(width=1191, height=1684)
    for i in range(130):
        page.insert_text((40, 40 + i * 12), "Une ligne de petites lettres pour occuper la lecture " * 4, fontsize=9)
    scan = pymupdf.open()
    page = scan.new_page(width=1191, height=1684)
    page.insert_image(page.rect, pixmap=ink[0].get_pixmap(dpi=200))
    document.open_bytes(scan.tobytes(), name="dense.pdf")
    out = {}

    def run():
        try:
            ocr.recognise()
        except DocumentError as exc:
            out["code"], out["at"] = exc.code, time.monotonic()

    thread = threading.Thread(target=run)
    thread.start()
    end = time.monotonic() + 30
    from app.engine import selection
    while not selection._busy.get("ocr") and time.monotonic() < end:
        time.sleep(0.01)
    asked = time.monotonic()
    assert ocr.cancel()["stopped"]
    thread.join(60)
    assert out["code"] == "ocr_cancelled" and out["at"] - asked < 2
    assert not document.info()["modified"]


def test_the_route_stops_the_reading(make_server):
    import httpx

    server = make_server()
    url = server.url + "/api/ocr/cancel"
    assert httpx.post(url, json={}, headers=server.headers()).json() == {"stopped": False}
    assert httpx.post(url, json={}).status_code == 403


# ---- what a redaction leaves ---------------------------------------------------------------------

def _telling(note: bool = False) -> bytes:
    """A page with the secret, and the secret in the title, the XMP, a bookmark and an attached file,
    the file cited by /AF too, as in an electronic invoice."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), f"Nom {SECRET} fin", fontsize=14)
    if note:
        page.add_file_annot((300, 300), b"visible sur la page", "plan.txt")
    doc.set_metadata({"title": f"Dossier {SECRET}", "producer": "essai"})
    doc.set_xml_metadata('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
                         '<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title><rdf:Alt><rdf:li '
                         f'xml:lang="x-default">{SECRET}</rdf:li></rdf:Alt></dc:title></rdf:Description></rdf:RDF></x:xmpmeta>')
    doc.set_toc([[1, f"Fiche {SECRET}", 1], [2, "Suite", 1]])
    doc.embfile_add("note.txt", f"piece {SECRET}".encode(), desc=SECRET)
    # MuPDF writes the record of the file inline: /AF cites one of its own, on the same content
    file = next(x for x in range(1, doc.xref_length()) if doc.xref_get_key(x, "Type")[1] == "/EmbeddedFile"
                and SECRET.encode() in doc.xref_stream(x))
    spec = doc.get_new_xref()
    doc.update_object(spec, f"<</Type/Filespec/F({SECRET}.txt)/EF<</F {file} 0 R>>>>")
    doc.xref_set_key(doc.pdf_catalog(), "AF", f"[{spec} 0 R]")
    return doc.tobytes()


def _redact() -> None:
    with document.locked() as doc:
        rect = doc[0].search_for(SECRET)[0]
    structure.add_marks([{"page": 0, "rects": [list(rect)]}], document.info()["revision"])
    assert structure.leftovers()["pending"] == 1
    structure.apply_redactions(None, document.info()["revision"])


def test_what_a_redaction_leaves_is_told_then_removed_from_the_file(tmp_path):
    document.open_bytes(_telling(), name="dossier.pdf")
    _redact()
    left = structure.leftovers()
    assert {k: left[k] for k in ("pending", "metadata", "bookmarks", "attachments")} == {
        "pending": 0, "metadata": True, "bookmarks": 2, "attachments": 1}
    out = tmp_path / "avant.pdf"
    document.save(str(out), copy=True)
    assert e06_pdfs.file_holders(out.read_bytes(), SECRET), "control: the word is still in the file"
    structure.remove_leftovers(left["revision"])
    out = tmp_path / "apres.pdf"
    document.save(str(out), copy=True)
    assert e06_pdfs.file_holders(out.read_bytes(), SECRET) == []
    with pymupdf.open(out) as doc:
        assert doc.page_count == 1 and "Nom" in doc[0].get_text()
    left = structure.leftovers()
    assert not (left["metadata"] or left["bookmarks"] or left["attachments"])
    document.undo()  # one step
    left = structure.leftovers()
    assert left["metadata"] and left["bookmarks"] == 2 and left["attachments"] == 1


def test_a_file_attached_by_a_note_of_the_page_stays():
    document.open_bytes(_telling(note=True), name="dossier.pdf")
    structure.remove_leftovers(document.info()["revision"])
    with document.locked() as doc:
        page = doc[0]  # kept: a note is bound to its page
        note = next(page.annots(types=[pymupdf.PDF_ANNOT_FILE_ATTACHMENT]))
        assert note.get_file() == b"visible sur la page" and note.file_info["filename"] == "plan.txt"


def test_the_program_and_the_dates_alone_are_nothing_to_tell():
    doc = pymupdf.open()
    doc.new_page()
    doc.set_metadata({"producer": "essai", "creator": "essai", "creationDate": "D:20260101000000Z"})
    document.open_bytes(doc.tobytes(), name="sobre.pdf")
    left = structure.leftovers()
    assert (left["metadata"], left["bookmarks"], left["attachments"]) == (False, 0, 0)
    revision = left["revision"]
    assert structure.remove_leftovers(revision)["revision"] == revision, "nothing to remove: no step"


def test_a_removal_asked_on_a_former_document_is_refused():
    document.open_bytes(_telling(), name="dossier.pdf")
    with pytest.raises(DocumentError) as err:
        structure.remove_leftovers(document.info()["revision"] - 1)
    assert err.value.code == "structure_stale"
