"""Review of 2026-11-29, finding 4: "save as" of an unmodified document writes the bytes of
its file as they are (a rewrite breaks the digital signature of the copy)."""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytest

from app.engine import document
from app.engine.document import DocumentError
from fixtures import e01_pdfs

WORKTREE = Path(__file__).resolve().parent.parent


def _file(tmp_path, name: str, data: bytes) -> str:
    path = tmp_path / name
    path.write_bytes(data)
    return str(path)


def _leftovers(folder) -> list[str]:
    return [n for n in os.listdir(folder) if n.endswith(".tmp")]


def test_the_engine_under_test_is_the_one_of_this_tree():
    assert Path(document.__file__).resolve().is_relative_to(WORKTREE)


def test_save_as_of_an_unmodified_signed_pdf_is_the_original_bytes(tmp_path):
    original = e01_pdfs.signed_pdf()
    path = _file(tmp_path, "signed.pdf", original)
    document.open_path(path)
    copy = str(tmp_path / "copy.pdf")
    info = document.save(copy)
    assert open(copy, "rb").read() == original
    assert open(path, "rb").read() == original
    assert info["path"] == copy and info["modified"] is False
    assert document.source() == original
    assert _leftovers(tmp_path) == []


def test_save_as_of_an_unmodified_plain_pdf_is_the_original_bytes(tmp_path):
    original = e01_pdfs.simple_pdf()
    document.open_path(_file(tmp_path, "plain.pdf", original))
    copy = str(tmp_path / "copy.pdf")
    document.save(copy)
    assert open(copy, "rb").read() == original


def test_save_as_after_a_save_is_the_bytes_of_that_save(tmp_path):
    path = _file(tmp_path, "plain.pdf", e01_pdfs.simple_pdf())
    document.open_path(path)
    document.apply("rotate", lambda doc: doc[0].set_rotation(90))
    document.save()
    saved = open(path, "rb").read()
    copy = str(tmp_path / "copy.pdf")
    document.save(copy)
    assert open(copy, "rb").read() == saved


def test_a_modified_document_is_still_rewritten(tmp_path):
    original = e01_pdfs.signed_pdf()
    document.open_path(_file(tmp_path, "signed.pdf", original))
    document.apply("rotate", lambda doc: doc[0].set_rotation(90))
    copy = str(tmp_path / "copy.pdf")
    document.save(copy)
    assert open(copy, "rb").read() != original
    with pymupdf.open(copy) as written:
        assert written[0].rotation == 90


def test_the_copy_as_it_is_keeps_the_checks_of_a_save(tmp_path):
    original = e01_pdfs.signed_pdf()
    path = _file(tmp_path, "signed.pdf", original)
    other = _file(tmp_path, "other.pdf", b"other")
    document.open_path(path)
    with pytest.raises(DocumentError) as refused:
        document.save(other)
    assert refused.value.code == "file_exists"
    assert open(other, "rb").read() == b"other"
    with pytest.raises(DocumentError) as refused:
        document.save(path)
    assert refused.value.code == "nothing_to_save"
    with pytest.raises(DocumentError) as refused:
        document.save(str(tmp_path / "copy.txt"))
    assert refused.value.code == "not_pdf_path"


def test_a_failed_replace_of_the_copy_as_it_is_leaves_the_target_and_no_temp(tmp_path, monkeypatch):
    original = e01_pdfs.signed_pdf()
    document.open_path(_file(tmp_path, "signed.pdf", original))
    other = _file(tmp_path, "other.pdf", b"other")

    def refuse(src, dst):
        raise PermissionError("held by another program")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(DocumentError) as failed:
        document.save(other, overwrite=True)
    monkeypatch.undo()
    assert failed.value.code == "save_failed"
    assert open(other, "rb").read() == b"other"
    assert _leftovers(tmp_path) == []
