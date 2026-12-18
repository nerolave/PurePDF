"""Step 25, B18 (02/B21): « Images vers PDF » asks to drop the changes before knowing whether
the file is an image.

Defect: ``convert.images_to_pdf`` called ``_agreed_drop`` (the ``unsaved_changes`` refusal the
page turns into « Les abandonner et ouvrir l'autre document ? ») before decoding the files; a
text file named .png got the question first, then the refusal.

Expected: every file is decoded first; a file that is not a readable image is refused
(``not_image``, naming it) without the question, the current document kept, still modified.
Readable images still get the question.
"""

from __future__ import annotations

import httpx
import pytest

from app.engine import convert, document, pages
from app.engine.document import DocumentError
from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f


def _modified():
    document.open_bytes(f.words_pdf(), name="courant.pdf")
    pages.rotate([0], 90)
    assert document.is_modified()
    return document.info()["revision"]


@pytest.mark.parametrize("files", [
    [(b"not an image at all\n", "faux.png")],
    [(e02.png_image(), "a.png"), (b"not an image at all\n", "faux.png")],
])
def test_a_file_that_is_not_an_image_is_refused_before_the_question(files):
    revision = _modified()
    with pytest.raises(DocumentError) as err:
        convert.images_to_pdf(files)
    assert err.value.code == "not_image", err.value.code
    assert err.value.extra["name"] == "faux.png"
    info = document.info()
    assert info["name"] == "courant.pdf" and info["modified"] and info["revision"] == revision


def test_readable_images_still_ask_first():
    _modified()
    with pytest.raises(DocumentError) as err:
        convert.images_to_pdf([(e02.png_image(), "a.png")])
    assert err.value.code == "unsaved_changes"
    assert document.info()["name"] == "courant.pdf"


def test_the_route_answers_not_image_without_the_question(make_server):
    server = make_server()
    _modified()
    reply = httpx.post(server.url + "/api/convert/images-to-pdf", headers=server.headers(),
                       files=[("files", ("faux.png", b"not an image at all\n", "image/png"))],
                       data={"options": "{}"}, timeout=30)
    assert reply.status_code == 400 and reply.json()["error"] == "not_image", reply.text
    assert document.info()["name"] == "courant.pdf" and document.is_modified()
