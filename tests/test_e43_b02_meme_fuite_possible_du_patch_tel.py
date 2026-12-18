"""Step 43, B02: the same leak of the patch « as it is » on the gestures that reopen the document.

Defect: in ``test_e43_gestes.py`` the world of reference, « the file as it is », was kept from
settling only during ``document.open_bytes``; the gesture then ran with the real engine. Undo and
redo go through ``document._reopen``, which settles bytes that carry the flag: the snapshot of the
world of reference carries it, so « annuler_retablir » compared a settled document against a
settled document.

Expected: the world of reference stays « the file as it is » through the whole gesture and the
reading of the images. This test plays the world of reference of each gesture of
``test_e43_gestes``, counts every settling of the engine (``document._freeze``) from the opening
on, and asserts, just before the images are read, that there was none. The flag of the open
document is no proof by itself: the code of before lowers it when « Préparer » creates a field
(PyMuPDF ``Page.add_widget`` calls ``need_appearances(False)``), and drops it with the whole
/AcroForm on a move or a deletion of pages (``Document.select``).
"""

from __future__ import annotations

import pytest

import test_e43_gestes as gestes
from app.engine import document
from fixtures import e43_pdfs


@pytest.mark.parametrize("name", list(gestes.GESTURES))
def test_the_world_of_reference_of_a_gesture_stays_the_file_as_it_is(make_server, monkeypatch, name):
    real_freeze, real_images = document._freeze, e43_pdfs.images
    settlings, checked = [], []

    def freeze(doc):
        settlings.append(1)
        real_freeze(doc)

    def images(*args, **kwargs):
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
        assert not settlings, f"the world of reference was settled {len(settlings)} time(s) (flag {flag})"
        checked.append(name)
        return real_images(*args, **kwargs)

    monkeypatch.setattr(document, "_freeze", freeze)
    monkeypatch.setattr(e43_pdfs, "images", images)
    server = make_server()
    data, gesture = gestes.GESTURES[name]
    gestes._world(server, data, gesture, False)
    assert checked == [name]
