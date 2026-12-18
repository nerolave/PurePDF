"""Step 25, B13 (02/B11): a target in an NTFS stream (doc.pdf:x.pdf), with a character
Windows forbids (? * < > " | or a control character) or with a name over 255 characters is
refused by a 500 ``write_failed``.

Defect: ``pages.check_target`` accepted those names, then ``write_atomic`` failed on them
(OSError) and answered 500 ``write_failed``, as for a failure of the disk.

Expected: such a name is refused before any write by a coded 4xx (``bad_name``) for every
file written apart (extract, PDF to images, PDF to Word), with a French message in the page;
nothing is written, the document is unchanged. An ordinary long name (255) still writes.
"""

from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest

from app.engine import convert, document, pages
from app.engine.document import DocumentError
from fixtures import e25_m3_pdfs as f

ROOT = Path(__file__).resolve().parents[1]
BAD = ["doc.pdf:x.pdf", "a?.pdf", "a*.pdf", "a<b.pdf", "a>b.pdf", 'a"b.pdf', "a|b.pdf",
       "a\x01b.pdf", "a\tb.pdf", "x" * 252 + ".pdf", "\U0001F600" * 127 + ".pdf"]


def _files(folder: Path) -> list[str]:
    return sorted(p.name for p in folder.iterdir())


@pytest.fixture
def opened():
    document.open_bytes(f.words_pdf(), name="doc.pdf")


@pytest.mark.parametrize("name", BAD, ids=range(len(BAD)))
@pytest.mark.parametrize("kind", ["extract", "images", "word"])
def test_a_name_windows_refuses_is_a_4xx_before_any_write(tmp_path, opened, name, kind):
    ext = {"extract": ".pdf", "images": ".png", "word": ".docx"}[kind]
    target = str(tmp_path / (name[:-4] + ext))
    with pytest.raises(DocumentError) as err:
        if kind == "extract":
            pages.extract([0], target)
        elif kind == "images":
            convert.pdf_to_images(None, target, dpi=72)
        else:
            convert.pdf_to_word(target)
    assert err.value.code == "bad_name", (err.value.code, err.value.detail)
    assert 400 <= err.value.status < 500
    assert _files(tmp_path) == []
    assert not document.is_modified()


def test_the_longest_ordinary_name_still_writes(tmp_path, opened):
    name = "x" * 251 + ".pdf"
    pages.extract([0], str(tmp_path / name))
    assert _files(tmp_path) == [name]


def test_the_route_answers_400_with_its_code(make_server, tmp_path, opened):
    server = make_server()
    reply = httpx.post(server.url + "/api/pages/extract", headers=server.headers(),
                       json={"pages": [0], "path": str(tmp_path / "doc.pdf:x.pdf")}, timeout=30)
    assert reply.status_code == 400 and reply.json()["error"] == "bad_name", reply.text
    assert _files(tmp_path) == []


def test_the_page_says_it_in_french():
    script = (ROOT / "app" / "static" / "pages.js").read_text(encoding="utf-8")
    block = script[script.index("const MESSAGES = {"):]
    block = block[:block.index("};")]
    assert re.search(r'\bbad_name: ".+Windows', block), "no French message for bad_name in pages.js"
