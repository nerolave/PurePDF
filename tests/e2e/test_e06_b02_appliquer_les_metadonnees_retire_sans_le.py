"""B02 (step 06, point 3, validator, ergonomics pass t1): a field the user did not touch
is changed by "Appliquer les métadonnées".

Defect: the six fields are <input type="text">, whose value drops every line break.
A PDF whose title holds a line break ("Ligne 1\\nLigne 2") shows "Ligne 1Ligne 2";
changing only "Auteur" then applying writes the title without its line break, with
no message: the title is changed although the user never touched it (and a line
break is a control character the recipe refuses, not one it silently removes).

Expected: a field the user did not touch is never rewritten, whatever value the
document holds that a field of the page cannot hold as it is. The page sends the
value of the document for an untouched field and says under it that the field
cannot show it; the engine takes a value equal to the current one for no change
(neither checked nor rewritten in Info; B05: XMP gets it exactly as it is), so an over-long or control value
already in the file does not block a change of another field either.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document, structure
from fixtures import e06_pdfs
from test_e06_panneau_structure import open_path, panel

TITLE = "Ligne 1\nLigne 2"


def _pdf(tmp_path, metadata: dict, xmp: str | None = None):
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), "Texte", fontsize=14)
    doc.set_metadata(metadata)
    if xmp is not None:
        doc.set_xml_metadata(xmp)
    path = tmp_path / "titre_deux_lignes.pdf"
    path.write_bytes(doc.tobytes())
    doc.close()
    return path


def test_untouched_title_keeps_its_line_break(page, tmp_path, ui):
    path = _pdf(tmp_path, {"title": TITLE, "author": "Auteur A"})
    open_path(page, path, ui=ui)
    # Precondition, read apart: the open document holds the line break in its title.
    with document.locked() as d:
        if d.metadata["title"] != TITLE:
            raise RuntimeError(f"precondition: title {d.metadata['title']!r}")

    # The page says the field cannot show the value, which stays as it is.
    expect(panel(page).locator("#structure-title-note")).to_contain_text("retour à la ligne")
    expect(panel(page).locator("#structure-author-note")).to_have_count(0)

    panel(page).get_by_label("Auteur", exact=True).fill("Auteur B")
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message").last).to_contain_text("Métadonnées")

    with document.locked() as d:
        assert d.metadata["author"] == "Auteur B"
        assert d.metadata["title"] == TITLE, d.metadata["title"]


def test_a_touched_title_is_written_as_typed(page, tmp_path, ui):
    path = _pdf(tmp_path, {"title": TITLE, "author": "Auteur A"})
    open_path(page, path, ui=ui)
    panel(page).get_by_label("Titre", exact=True).fill("Titre neuf")
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message").last).to_contain_text("Métadonnées")
    with document.locked() as d:
        assert d.metadata["title"] == "Titre neuf" and d.metadata["author"] == "Auteur A"


def test_engine_leaves_values_equal_to_the_current_ones_alone():
    # Values the engine refuses as a change (control character, over 1 000 characters),
    # already in the file, sent back unchanged with a change of the author.
    long_subject = "s" * 1500
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    doc.set_metadata({**doc.metadata, "title": TITLE, "subject": long_subject})
    xmp_before = doc.get_xml_metadata()
    document.open_bytes(doc.tobytes(), name="b02.pdf", discard=True)
    with document.locked() as d:
        values = {k: d.metadata[k] or "" for k in structure.FIELDS}
        revision = document.info()["revision"]
    structure.set_metadata({**values, "author": "Auteur B"}, revision)
    with document.locked() as d:
        assert d.metadata["title"] == TITLE and d.metadata["subject"] == long_subject
        assert d.metadata["author"] == "Auteur B"
        xmp = d.get_xml_metadata()
    # XMP gets the final values of Info (B05), the untouched ones passed exactly as
    # they are, line break and length included: the old title of the stream is gone.
    assert "Auteur B" in xmp
    assert xmp_before.count("Rapport annuel") == 1 and "Rapport annuel" not in xmp
    assert TITLE in xmp and long_subject in xmp
    # Nothing changed: no operation, nothing to undo.
    with document.locked() as d:
        values = {k: d.metadata[k] or "" for k in structure.FIELDS}
    info = document.info()
    assert structure.set_metadata(values, info["revision"])["revision"] == info["revision"]
