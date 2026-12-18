"""Step 25, B16 (02/B16): « PDF vers images » replaces a read-only PNG and leaves its former
content in a ``.~old-*.tmp`` file after a success.

Defect: ``convert._replace_all`` moved each existing target aside before putting the new file
in its place; a read-only target was replaced all the same (its attribute lost) and the copy
of its former content, read-only too, could not be removed (the error was silenced).

Expected: the same fate as the extract and PDF to Word, which refuse a read-only target
(``write_failed``): nothing replaced, every former file intact (its attribute kept), and no
file left in the folder but the former ones; after a success, no ``.~`` file either.
"""

from __future__ import annotations

import os
import stat

import pytest

from app.engine import convert, document
from app.engine.document import DocumentError
from fixtures import e25_m3_pdfs as f


def _old(folder):
    for n in (1, 2, 3):
        (folder / f"img_p00{n}.png").write_bytes(f"OLD {n}".encode())


def _read_only(path):
    os.chmod(path, stat.S_IREAD)


@pytest.fixture
def three_pages():
    document.open_bytes(f.words_pdf(), name="doc.pdf")


def test_a_read_only_target_is_refused_and_nothing_changes(tmp_path, three_pages):
    _old(tmp_path)
    locked = tmp_path / "img_p002.png"
    _read_only(locked)
    try:
        with pytest.raises(DocumentError) as err:
            convert.pdf_to_images(None, str(tmp_path / "img.png"), dpi=72, overwrite=True)
        assert err.value.code == "write_failed", err.value.code
        names = sorted(p.name for p in tmp_path.iterdir())
        assert names == ["img_p001.png", "img_p002.png", "img_p003.png"], names
        for n in (1, 2, 3):
            assert (tmp_path / f"img_p00{n}.png").read_bytes() == f"OLD {n}".encode()
        assert not os.access(locked, os.W_OK), "the read-only attribute was lost"
    finally:
        for p in tmp_path.iterdir():
            os.chmod(p, stat.S_IWRITE | stat.S_IREAD)


def test_a_success_leaves_no_file_aside(tmp_path, three_pages):
    _old(tmp_path)
    info = convert.pdf_to_images(None, str(tmp_path / "img.png"), dpi=72, overwrite=True)
    assert info["count"] == 3
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == ["img_p001.png", "img_p002.png", "img_p003.png"], names
    for n in (1, 2, 3):
        assert (tmp_path / f"img_p00{n}.png").read_bytes().startswith(b"\x89PNG")
