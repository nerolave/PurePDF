"""Step 43, points 7 and 8: every PDF file the editor writes from a settled document carries the
flag again (« Enregistrer », « Enregistrer sous », the extract of pages, the protection and its
removal, the watermark), through ``document.copy_of``, no writer changed; read back, the file
written gives the images of the file written by the code of before for the same gestures. A PDF
opened without the flag is written without it.

« The file as it is »: the same PDF opened by the engine that sees no flag
(``e43_pdfs.world(False)``, over the whole world), which is the code of before step 43.
"""

from __future__ import annotations

import pathlib

import pymupdf
import pytest

from app.engine import document, pages, structure
from fixtures import e08_formulaires_pdfs, e25_m2_pdfs, e43_pdfs

KINDS = e43_pdfs.flagged(e08_formulaires_pdfs.kinds_pdf())
PROTECTED = e43_pdfs.flagged(e43_pdfs.user_protected_form(), e43_pdfs.USER_PASSWORD)
NEW_PASSWORD = "nouveau-e43"


def _fill_nom() -> None:
    nom = [f for f in e25_m2_pdfs.fields() if f["name"] in ("nom", "client.nom")][0]
    e25_m2_pdfs.write_field(nom["page"], nom["xref"], "Dupont")


def _save_as(folder: pathlib.Path) -> tuple[pathlib.Path, str | None]:
    _fill_nom()
    target = folder / "enregistre_sous.pdf"
    document.save(str(target))
    return target, None


def _save(folder: pathlib.Path) -> tuple[pathlib.Path, str | None]:
    target = folder / "enregistre.pdf"
    target.write_bytes(document.source())
    document.close()
    document.open_path(str(target))
    _fill_nom()
    document.save()
    return target, None


def _extract(folder: pathlib.Path) -> tuple[pathlib.Path, str | None]:
    target = folder / "extrait.pdf"
    pages.extract([0], str(target))
    return target, None


def _protect(folder: pathlib.Path) -> tuple[pathlib.Path, str | None]:
    target = folder / "protege.pdf"
    structure.protect(NEW_PASSWORD, NEW_PASSWORD, str(target), False, document.info()["revision"])
    return target, NEW_PASSWORD


def _watermark(folder: pathlib.Path) -> tuple[pathlib.Path, str | None]:
    target = folder / "filigrane.pdf"
    settings = {"opening": {"mode": "none"},
                "permissions": {"print": True, "copy": True, "modify": True, "annotate": True},
                "watermark": {"text": "Brouillon", "size": 60, "color": "#888888", "opacity": 30,
                              "angle": 45, "pages": "all"}}
    structure.write_settings(settings, str(target), False, document.info()["revision"])
    return target, None


def _unprotect(folder: pathlib.Path) -> tuple[pathlib.Path, str | None]:
    target = folder / "sans_protection.pdf"
    structure.unprotect(str(target), False, document.info()["revision"],
                        current_owner_password=e43_pdfs.OWNER_PASSWORD)
    return target, None


WRITERS = {
    "enregistrer_sous": (KINDS, None, _save_as),
    "enregistrer": (KINDS, None, _save),
    "proteger": (KINDS, None, _protect),
    "filigrane": (KINDS, None, _watermark),
    "retirer_protection": (PROTECTED, e43_pdfs.OWNER_PASSWORD, _unprotect),
    "enregistrer_sous_protege": (PROTECTED, e43_pdfs.OWNER_PASSWORD, _save_as),
    "extraire": (KINDS, None, _extract),
}
# Gap of the step, reported to the arbiter (strict: it fails today). The extract selects its pages
# by ``Document.select`` (pages.py), which drops the whole /AcroForm: the file written has no flag,
# before the step as after, so it shows the appearances of the copy it comes from, those of origin
# before the step and the ones MuPDF redrew after.
GAPS = {"extraire": "Document.select drops /AcroForm: no flag to carry, the appearances differ"}


def _read_back(path: pathlib.Path, password: str | None) -> tuple[bool | None, list[bytes]]:
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            assert doc.authenticate(password or "")
        images = [doc[i].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).tobytes("png")
                  for i in range(doc.page_count)]
        return e43_pdfs.flag_of(doc), images


def _world(folder: pathlib.Path, name: str, settled: bool):
    data, password, write = WRITERS[name]
    folder.mkdir()
    document.close()
    # the whole world in its block: « Enregistrer » reopens the file, the protection, its
    # removal and the watermark open the file they write (B01 of step 43)
    with e43_pdfs.world(settled):
        document.open_bytes(data, name="formulaire.pdf", password=password)
        with document.locked() as doc:
            assert e43_pdfs.flag_of(doc) is (not settled)
        target, read_password = write(folder)
        if settled:
            with document.locked() as doc:
                assert e43_pdfs.flag_of(doc) is False  # the open document stays settled
        e43_pdfs.check_world()
        flag, images = _read_back(target, read_password or password)
    document.close()
    return flag, images


@pytest.mark.parametrize("name", [
    pytest.param(n, marks=pytest.mark.xfail(strict=True, raises=AssertionError, reason=GAPS[n])) if n in GAPS else n
    for n in WRITERS])
def test_a_file_written_carries_the_flag_and_the_images_of_before(tmp_path, name):
    flag_before, images_before = _world(tmp_path / "avant", name, False)
    flag_after, images_after = _world(tmp_path / "apres", name, True)
    differing = [i for i, (a, b) in enumerate(zip(images_before, images_after)) if a != b]
    assert len(images_before) == len(images_after) and not differing, f"{name}: pages {differing} differ"
    assert flag_after is flag_before
    assert flag_before is True


def test_a_protected_file_written_keeps_its_protection(tmp_path):
    document.open_bytes(PROTECTED, name="protege.pdf", password=e43_pdfs.USER_PASSWORD)
    _fill_nom()
    target = tmp_path / "protege_sous.pdf"
    document.save(str(target))
    with pymupdf.open(target) as doc:
        assert doc.needs_pass
        assert doc.authenticate(e43_pdfs.USER_PASSWORD)
        assert e43_pdfs.flag_of(doc) is True


def test_a_pdf_opened_without_the_flag_is_written_without_it(tmp_path):
    data = e08_formulaires_pdfs.kinds_pdf()
    assert e43_pdfs.flag_of_bytes(data) is not True
    document.open_bytes(data, name="sans_drapeau.pdf")
    _fill_nom()
    target = tmp_path / "sans_drapeau.pdf"
    document.save(str(target))
    with pymupdf.open(target) as doc:
        assert e43_pdfs.flag_of(doc) is not True
