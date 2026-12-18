"""Step 25, B01 (01/B05): opening a file that is not a PDF while the current document is
modified first asks to drop the changes.

Defect: ``document.open_bytes`` checked ``unsaved_changes`` before reading the file, so the
page asked « Les abandonner et ouvrir l'autre document ? » and only then refused the file
(« n'est pas un PDF lisible »).

Expected: the file is read and checked first; a file that is not a readable PDF is refused
(``not_pdf``) without the question, the current document kept as it is, still modified. A
readable PDF still gets the question (``unsaved_changes``).
"""

from __future__ import annotations

import httpx
import pytest

from app.engine import document, pages
from app.engine.document import DocumentError
from fixtures import e25_m3_pdfs as f

NOT_PDF = {
    "text": b"This is a plain text file, not a PDF.\n",
    "empty": b"",
    "header_only": b"%PDF-1.7\n",
    "png": b"\x89PNG\r\n\x1a\n" + b"\x00" * 64,
}


def _modified():
    document.open_bytes(f.words_pdf(), name="courant.pdf")
    pages.rotate([0], 90)
    assert document.is_modified()
    return document.info()["revision"]


@pytest.mark.parametrize("kind", sorted(NOT_PDF))
def test_a_file_that_is_not_a_pdf_is_refused_before_the_question(kind):
    revision = _modified()
    with pytest.raises(DocumentError) as err:
        document.open_bytes(NOT_PDF[kind], name="note.txt")
    assert err.value.code == "not_pdf", err.value.code
    info = document.info()
    assert info["name"] == "courant.pdf" and info["modified"] and info["revision"] == revision


def test_open_path_of_a_text_file_is_refused_before_the_question(tmp_path):
    _modified()
    note = tmp_path / "note.txt"
    note.write_bytes(NOT_PDF["text"])
    with pytest.raises(DocumentError) as err:
        document.open_path(str(note))
    assert err.value.code == "not_pdf"
    assert document.info()["name"] == "courant.pdf" and document.is_modified()


def test_a_readable_pdf_still_asks_and_opens_once_agreed():
    _modified()
    with pytest.raises(DocumentError) as err:
        document.open_bytes(f.words_pdf(["autre"]), name="autre.pdf")
    assert err.value.code == "unsaved_changes" and err.value.status == 409
    assert document.info()["name"] == "courant.pdf"
    document.open_bytes(f.words_pdf(["autre"]), name="autre.pdf", discard=True)
    assert document.info()["name"] == "autre.pdf"


def test_the_route_answers_not_pdf_without_the_question(make_server):
    server = make_server()
    _modified()
    reply = httpx.post(server.url + "/api/document/open-file", headers=server.headers(),
                       files={"file": ("note.txt", NOT_PDF["text"], "text/plain")}, timeout=30)
    assert reply.status_code == 400 and reply.json()["error"] == "not_pdf", reply.text
    assert document.info()["name"] == "courant.pdf" and document.is_modified()
