"""Step 43, B01: the case « enregistrer » compared two settled documents.

Defect: in ``test_e43_ecrire.py`` the world of reference, « the file as it is », was kept from
settling only during ``document.open_bytes``; the writer « Enregistrer » then did
``document.close()`` and ``document.open_path(target)`` outside of that block, which settled the
file (the flag raised in it). Both worlds compared for point 7 were then settled, and the
comparison exercised nothing. Same leak for every writer that opens the file it writes
(protection, its removal, watermark: ``structure`` opens the written file).

Expected: the world of reference stays « the file as it is » through the whole writer and the
reading of the images. This test plays the world of reference of each writer of
``test_e43_ecrire``, counts every settling of the engine (``document._freeze``) from the opening
on, and asserts, just before the images are read, that there was none and that the open document
still carries the flag. The flag alone is not the proof: a gesture of the code of before can lower
it (PyMuPDF ``Page.add_widget`` does, see B02); a settling is.
"""

from __future__ import annotations

import pytest

import test_e43_ecrire as ecrire
from app.engine import document
from fixtures import e43_pdfs


@pytest.mark.parametrize("name", list(ecrire.WRITERS))
def test_the_world_of_reference_of_a_writer_stays_the_file_as_it_is(tmp_path, monkeypatch, name):
    real_freeze, real_read_back = document._freeze, ecrire._read_back
    settlings, checked = [], []

    def freeze(doc):
        settlings.append(1)
        real_freeze(doc)

    def read_back(path, password):
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
        assert not settlings, f"the world of reference was settled {len(settlings)} time(s) (flag {flag})"
        assert flag is True, f"the open document of the world of reference has the flag {flag}"
        checked.append(path)
        return real_read_back(path, password)

    monkeypatch.setattr(document, "_freeze", freeze)
    monkeypatch.setattr(ecrire, "_read_back", read_back)
    ecrire._world(tmp_path / "avant", name, False)
    assert len(checked) == 1
