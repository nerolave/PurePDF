"""Step 25, B41 (06/B13): a relative destination of /protect or /unprotect is written in
the current folder of the server.

Defect: POST /api/structure/protect with path « relatif_sonde.pdf » writes the file
in the current folder of the process (the root of the repository under the
launcher): ``_target`` of ``app/engine/structure.py`` takes ``os.path.abspath``.
The window only gives full paths.

Expected (lot M2 of step 25): a path that is not a full path, drive or share
included, is refused by a code (``structure_relative_path``), nothing written.
The same rule holds for every write of ``_target``: protect, unprotect and the
settings of the task « Protection ».
"""

from __future__ import annotations

import pytest

from app.engine import document, structure
from fixtures import e06_pdfs

# written under the current folder (tmp_path here) before the fix
RELATIVE = ["relatif_sonde.pdf", "sous/relatif_sonde.pdf", "sous\\..\\relatif_sonde.pdf",
            "C:relatif_sonde.pdf"]
# relative to the root of the current drive: checked on ``_target`` alone, which
# writes nothing, so that the run before the fix never writes at the root of C:
ROOTED = ["\\relatif_sonde.pdf", "/relatif_sonde.pdf"]


def _rev() -> int:
    return document.info()["revision"]


def _refused(fn, *args) -> str:
    with pytest.raises(document.DocumentError) as err:
        fn(*args)
    return err.value.code


@pytest.mark.parametrize("path", RELATIVE)
def test_protect_refuses_a_relative_path(tmp_path, monkeypatch, path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "sous").mkdir()
    document.open_bytes(e06_pdfs.CASES["plain"](), name="plain.pdf", discard=True)
    assert _refused(structure.protect, "abc", "abc", path, False, _rev()) == "structure_relative_path"
    assert list(tmp_path.rglob("*.pdf")) == []


@pytest.mark.parametrize("path", RELATIVE + ROOTED)
def test_the_target_rule_refuses_every_relative_form(path):
    assert _refused(structure._target, path, True, None) == "structure_relative_path"


def test_unprotect_refuses_a_relative_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = tmp_path / "source" / "chiffre.pdf"
    source.parent.mkdir()
    source.write_bytes(e06_pdfs.CASES["encrypted_same"]())
    document.open_path(str(source), password=e06_pdfs.SAME_PASSWORD, discard=True)
    code = _refused(structure.unprotect, "relatif_sonde.pdf", False, _rev(), e06_pdfs.SAME_PASSWORD)
    assert code == "structure_relative_path"
    assert not (tmp_path / "relatif_sonde.pdf").exists()


def test_a_full_path_is_still_written(tmp_path):
    document.open_bytes(e06_pdfs.CASES["plain"](), name="plain.pdf", discard=True)
    target = tmp_path / "protege.pdf"
    structure.protect("abc", "abc", str(target), False, _rev())
    assert target.is_file()
