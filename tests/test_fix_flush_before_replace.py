"""Review of 2026-11-29, finding 14 (first half): every atomic write flushes its temporary
file to the disk (``os.fsync``) before ``os.replace`` puts it in place of the target."""

from __future__ import annotations

import os

import pymupdf
import pytest

from app.engine import convert, document, pages, structure
from app.engine.document import DocumentError
from app.routes import preferences
from fixtures import e01_pdfs


@pytest.fixture
def calls(monkeypatch):
    """Every ``os.replace`` of the test, with whether its source is the file flushed by the
    ``os.fsync`` that came just before it (same volume and file index)."""
    real_fsync, real_replace = os.fsync, os.replace
    seen: list[tuple[str, bool]] = []
    last: list = [None]

    def fsync(fd):
        real_fsync(fd)
        info = os.fstat(fd)
        last[0] = (info.st_dev, info.st_ino)

    def replace(src, dst, **kwargs):
        info = os.stat(src)
        seen.append((os.path.basename(os.fspath(dst)), last[0] == (info.st_dev, info.st_ino)))
        last[0] = None
        real_replace(src, dst, **kwargs)

    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "replace", replace)
    return seen


def _open(tmp_path) -> str:
    path = tmp_path / "doc.pdf"
    path.write_bytes(e01_pdfs.simple_pdf())
    document.open_path(str(path))
    return str(path)


def test_save_flushes_the_rewritten_file(tmp_path, calls):
    path = _open(tmp_path)
    document.apply("rotate", lambda doc: doc[0].set_rotation(90))
    document.save()
    assert calls == [("doc.pdf", True)]
    with pymupdf.open(path) as written:
        assert written[0].rotation == 90


def test_save_as_flushes_the_copy_as_it_is(tmp_path, calls):
    _open(tmp_path)
    document.save(str(tmp_path / "copy.pdf"))
    assert calls == [("copy.pdf", True)]


def test_write_atomic_flushes(tmp_path, calls):
    target = tmp_path / "out.bin"

    def write(tmp):
        with open(tmp, "wb") as fh:
            fh.write(b"content")

    pages.write_atomic(str(target), write)
    assert calls == [("out.bin", True)]
    assert target.read_bytes() == b"content"


def test_the_write_of_structure_flushes(tmp_path, calls):
    _open(tmp_path)
    target = tmp_path / "emitted.pdf"
    with document.locked() as doc:
        written = structure._emit(doc, str(target), {"garbage": 1, "deflate": True})
    assert calls == [("emitted.pdf", True)]
    assert target.read_bytes() == written


def test_pdf_to_images_flushes_each_image(tmp_path, calls):
    _open(tmp_path)
    result = convert.pdf_to_images([0], str(tmp_path / "img.png"), dpi=convert.DPI_CHOICES[0])
    assert calls == [(os.path.basename(name), True) for name in result["files"]]
    assert len(calls) == 1


def test_the_preferences_are_flushed(tmp_path, calls, monkeypatch):
    target = tmp_path / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    preferences.write({"theme": "sombre"})
    assert calls == [("preferences.json", True)]
    assert preferences.read() == {"theme": "sombre"}


def test_a_volume_that_refuses_the_flush_still_saves(tmp_path, monkeypatch):
    # decision of the lead of 2026-11-29: the flush is tried, never required (a network share that
    # refuses it must not make a save fail that succeeded before the flush existed)
    path = _open(tmp_path)
    original = open(path, "rb").read()
    document.apply("rotate", lambda doc: doc[0].set_rotation(90))

    def refuse(fd):
        raise OSError(5, "input/output error")

    monkeypatch.setattr(os, "fsync", refuse)
    document.save()
    monkeypatch.undo()
    assert open(path, "rb").read() != original
    assert os.listdir(tmp_path) == ["doc.pdf"]
    assert document.info()["modified"] is False
