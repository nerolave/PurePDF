"""Step 06, points 3 to 5 (ergonomics pass t3, targeted on the fix of B05 and B06).

"Appliquer les métadonnées" of the panel "Structure", seen from the page:
* after applying, every field shows the value Info holds, re-read apart;
* Ctrl+Z gives back the XMP stream as well as Info, Ctrl+Y writes it again;
* "Enregistrer sous" then reopening keeps the new Info and XMP values;
* an emptied field is gone from Info and from XMP, the foreign element stays.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs
from test_e06_panneau_structure import LABELS, FIELDS, open_path, panel, undo_key


@pytest.fixture(autouse=True)
def _no_save_hooks(monkeypatch):
    """No before_save hook during these tests.

    The fixture ``fake_extension`` of tests/conftest.py is session scoped: the
    before_save hook of its fake module, registered by tests/e2e/test_e01_reseau.py
    early in the suite, stays active to the end and rewrites the keywords on every
    save. These tests read back untouched keywords after a save, so they run with an
    empty list of hooks."""
    monkeypatch.setattr(document, "_hooks", [])


def _full(tmp_path):
    path = tmp_path / "complet.pdf"
    path.write_bytes(e06_pdfs.full_pdf())
    return path


def _apply(page, values: dict) -> None:
    for label, value in values.items():
        panel(page).get_by_label(label, exact=True).fill(value)
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées appliquées.")


def _state():
    with document.locked() as d:
        return dict(d.metadata), d.get_xml_metadata()


def _save_as(page, path) -> None:
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("button", name="Valider").click()
    expect(dialog).to_be_hidden()


CHANGES = {"Titre": "Rapport révisé", "Sujet": "", "Producteur": "Éditeur PDF",
           "Application": "Logiciel & <test>"}


def test_page_shows_info_after_apply(page, tmp_path, ui):
    """After applying, each of the six fields shows the Info value re-read apart (point 3)."""
    open_path(page, _full(tmp_path), ui=ui)
    _apply(page, CHANGES)
    meta, _ = _state()
    for label, key in zip(LABELS, FIELDS):
        expect(panel(page).get_by_label(label, exact=True)).to_have_value(meta[key])
    assert panel(page).locator(".structure-note").count() == 0


def test_untouched_line_break_title_keeps_note_and_goes_to_xmp(page, tmp_path, ui):
    """An untouched title with a line break keeps its note after applying, Info keeps it
    as it is, XMP carries the same value (points 3, 4; B02 and B05 together)."""
    doc = pymupdf.open(stream=e06_pdfs.full_pdf())
    doc.set_metadata({**doc.metadata, "title": "Ligne un\nLigne deux"})
    path = tmp_path / "saut.pdf"
    path.write_bytes(doc.tobytes())
    open_path(page, path, ui=ui)
    expect(panel(page).locator("#structure-title-note")).to_be_visible()
    _apply(page, {"Auteur": "Autre auteur"})
    meta, xmp = _state()
    assert meta["title"] == "Ligne un\nLigne deux" and meta["author"] == "Autre auteur"
    assert "Ligne un\nLigne deux" in xmp and "Rapport annuel" not in xmp
    expect(panel(page).locator("#structure-title-note")).to_be_visible()


def test_undo_redo_cover_the_xmp_stream(page, tmp_path, ui):
    """Ctrl+Z gives back the XMP stream exactly, Ctrl+Y writes the new one again (points 3, 4)."""
    open_path(page, _full(tmp_path), ui=ui)
    meta0, xmp0 = _state()
    _apply(page, CHANGES)
    meta1, xmp1 = _state()
    assert "Rapport révisé" in xmp1 and "Rapport annuel" not in xmp1
    assert "Logiciel &amp; &lt;test&gt;" in xmp1 and "Éditeur PDF" in xmp1
    undo_key(page, "Control+z")
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value("Rapport annuel")
    meta, xmp = _state()
    assert xmp == xmp0
    assert {k: meta[k] for k in FIELDS} == {k: meta0[k] for k in FIELDS}
    undo_key(page, "Control+y")
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value("Rapport révisé")
    meta, xmp = _state()
    assert xmp == xmp1
    assert {k: meta[k] for k in FIELDS} == {k: meta1[k] for k in FIELDS}


def test_save_as_then_reopen_keeps_info_and_xmp(page, tmp_path, ui):
    """"Enregistrer sous" then reopening the file keeps Info and XMP (point 5)."""
    open_path(page, _full(tmp_path), ui=ui)
    _apply(page, CHANGES)
    target = tmp_path / "sortie.pdf"
    _save_as(page, target)
    expect(page.locator("#doc-modified")).to_be_hidden()
    with pymupdf.open(target) as d:
        meta, xmp = d.metadata, d.get_xml_metadata()
    assert meta["title"] == "Rapport révisé" and meta["subject"] == ""
    assert meta["producer"] == "Éditeur PDF" and meta["creator"] == "Logiciel & <test>"
    assert meta["author"] == "Claire Martin" and meta["keywords"] == "bilan, exercice, 2025"
    assert "Rapport révisé" in xmp and "Rapport annuel" not in xmp
    assert "pdfaid:part" in xmp and "pdfaid:conformance" in xmp
    open_path(page, target, ui=ui)
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value("Rapport révisé")
    expect(panel(page).get_by_label("Sujet", exact=True)).to_have_value("")


def test_emptied_field_gone_from_info_and_xmp(page, tmp_path, ui):
    """An emptied field removes the information from Info and its XMP place (points 3, 4)."""
    open_path(page, _full(tmp_path), ui=ui)
    _apply(page, {"Auteur": "", "Titre": ""})
    meta, xmp = _state()
    assert meta["title"] == "" and meta["author"] == ""
    assert "dc:title" not in xmp and "dc:creator" not in xmp, xmp
    assert "Claire Martin" not in xmp and "Rapport annuel" not in xmp
    assert "pdfaid:part" in xmp
    with document.locked() as d:
        kind, ref = d.xref_get_key(-1, "Info")
        info = int(ref.split()[0])
        assert d.xref_get_key(info, "Title")[0] == "null"
        assert d.xref_get_key(info, "Author")[0] == "null"
