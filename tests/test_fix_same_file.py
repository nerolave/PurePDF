"""Review of 2026-11-29, finding 7: one notion of "the same file" in the engine, by the
identity of the file first (a hard link, a ``\\\\?\\`` prefix), by the names second. The guard
of the signature of ``document.save`` holds for a hard link to the signed original."""

from __future__ import annotations

import os

import pytest

from app.engine import document, pages, structure
from app.engine.document import DocumentError
from fixtures import e01_pdfs


def _signed(tmp_path) -> tuple[str, str, bytes]:
    original = e01_pdfs.signed_pdf()
    path = tmp_path / "signed.pdf"
    path.write_bytes(original)
    link = tmp_path / "link.pdf"
    os.link(path, link)
    return str(path), str(link), original


def _rotate() -> None:
    document.apply("rotate", lambda doc: doc[0].set_rotation(90))


def test_saving_into_a_hard_link_of_the_signed_original_asks_first(tmp_path):
    path, link, original = _signed(tmp_path)
    document.open_path(path)
    _rotate()
    with pytest.raises(DocumentError) as refused:
        document.save(link, overwrite=True)
    assert refused.value.code == "would_invalidate_signature"
    assert open(path, "rb").read() == original
    assert open(link, "rb").read() == original
    assert [n for n in os.listdir(tmp_path) if n.endswith(".tmp")] == []
    # the answer given, the write goes on as for the original itself
    document.save(link, overwrite=True, confirm_invalidate_signature=True)
    assert open(link, "rb").read() != original


def test_a_hard_link_of_the_own_file_is_the_own_file(tmp_path):
    path, link, original = _signed(tmp_path)
    document.open_path(path)
    # nothing to save, and no "file exists" question: it is the file of the document
    with pytest.raises(DocumentError) as refused:
        document.save(link)
    assert refused.value.code == "nothing_to_save"
    assert open(path, "rb").read() == original


def test_a_long_path_prefix_names_the_same_file(tmp_path):
    path, _link, original = _signed(tmp_path)
    document.open_path(path)
    _rotate()
    with pytest.raises(DocumentError) as refused:
        document.save("\\\\?\\" + path, overwrite=True)
    assert refused.value.code == "would_invalidate_signature"
    assert open(path, "rb").read() == original


def test_names_decide_when_a_file_does_not_exist(tmp_path):
    a = str(tmp_path / "absent.pdf")
    assert document.same_file(a, str(tmp_path / "ABSENT.PDF"))
    assert document.same_file(a, str(tmp_path / "sub" / ".." / "absent.pdf"))
    assert not document.same_file(a, str(tmp_path / "other.pdf"))
    assert not document.same_file(a, None)
    assert not document.same_file(a, "")


def test_two_files_of_the_same_content_are_not_the_same_file(tmp_path):
    path, link, original = _signed(tmp_path)
    twin = tmp_path / "twin.pdf"
    twin.write_bytes(original)
    assert document.same_file(path, link)
    assert not document.same_file(path, str(twin))


def test_pages_and_structure_use_the_implementation_of_document(tmp_path):
    path, link, _original = _signed(tmp_path)
    assert pages.same_file is document.same_file
    # structure: the hard link of the current file is the current file, so no "file exists"
    assert structure._target(link, False, path) == os.path.abspath(link)
    twin = tmp_path / "twin.pdf"
    twin.write_bytes(b"other")
    with pytest.raises(DocumentError) as refused:
        structure._target(str(twin), False, path)
    assert refused.value.code == "structure_file_exists"
