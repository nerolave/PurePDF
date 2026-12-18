"""Step 43, point 3: the page images (zoom 2) of a settled form are those of the file as it is,
pixel for pixel, for each page of the corpus (forms of steps 03, 08, 25, 29, 30 and 43, the flag
forced), and for the form of the human when it is present. The fields listed stay the same.

« The file as it is »: the same PDF opened by the engine that sees no flag
(``e43_pdfs.world(False)``, over the whole world).
"""

from __future__ import annotations

import pytest

from app.engine import document, overlay
from fixtures import e43_pdfs

CORPUS = e43_pdfs.corpus()


def _fields() -> list:
    with document.locked() as doc:
        return overlay.list_fields(doc)["fields"]


def _world(data: bytes, password: str | None, settled: bool, name: str) -> tuple[list, list, bool]:
    document.close()
    with e43_pdfs.world(settled):  # the whole world, the images and the fields read in it
        document.open_bytes(data, name=name, password=password)
        with document.locked() as doc:
            flag = e43_pdfs.flag_of(doc)
        return e43_pdfs.images(), _fields(), flag


def _same(name: str, data: bytes, password: str | None) -> None:
    images_before, fields_before, flag_before = _world(data, password, False, name)
    images_after, fields_after, flag_after = _world(data, password, True, name)
    assert flag_before is True and flag_after is False, (flag_before, flag_after)
    differing = [i for i, (a, b) in enumerate(zip(images_before, images_after)) if a != b]
    assert len(images_before) == len(images_after) and not differing, f"{name}: pages {differing} differ"
    assert fields_after == fields_before


@pytest.mark.parametrize("name,data,password", CORPUS, ids=[c[0] for c in CORPUS])
def test_page_images_are_those_of_the_file_as_it_is(name, data, password):
    _same(name, data, password)


def test_the_corpus_holds_what_the_recipe_names():
    names = {c[0] for c in CORPUS}
    assert {"e08_tourne", "e29_protege_restrictions", "e43_protege_ouverture", "e03_hybride_xfa",
            "e29_xfa", "e43_sans_apparence"} <= names
    for prefix in ("e03_", "e08_", "e25_", "e29_", "e30_"):
        assert any(n.startswith(prefix) for n in names), prefix


def test_the_form_of_the_human_when_present():
    path = e43_pdfs.human_form()
    if path is None:
        pytest.skip("the form of the human is not on this computer (ignored by git)")
    _same(path.name, path.read_bytes(), None)
