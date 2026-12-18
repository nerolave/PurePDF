"""Step 06, point 4 (ergonomics pass t3, targeted on the fix of B05): "Appliquer les
métadonnées" silently erases a title the XMP stream carries and Info does not.

Defect: since the fix of B05, the XMP stream gets the final value of the six fields,
changed or not, and an empty value removes its XMP place. A PDF whose title lives only
in its XMP stream (Info has no /Title: common for PDF 2.0 files, where the Info
dictionary is deprecated) shows an empty "Titre" field without any note. The user
changes only "Auteur" and applies: dc:title is removed from the XMP stream. The user
never saw that title, never emptied the field, and loses it without a word.

Expected: a field the user did not touch is not "emptied" (point 3 removes the
information only for a field the user empties): its XMP value stays, or the page says
the document carries a value it does not show. Here the XMP title stays.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e06_panneau_structure import open_path, panel

XMP_TITLE = "Titre XMP seul"

XMP = """<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">
   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">Titre XMP seul</rdf:li></rdf:Alt></dc:title>
   <dc:creator><rdf:Seq><rdf:li>Auteur A</rdf:li></rdf:Seq></dc:creator>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""


def _pdf(tmp_path):
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), "Texte", fontsize=14)
    doc.set_metadata({"author": "Auteur A"})  # no title in Info
    doc.set_xml_metadata(XMP)
    path = tmp_path / "titre_xmp_seul.pdf"
    path.write_bytes(doc.tobytes())
    doc.close()
    return path


def test_untouched_empty_field_keeps_the_xmp_only_title(page, tmp_path, ui):
    open_path(page, _pdf(tmp_path), ui=ui)
    with document.locked() as d:  # precondition, read apart
        if d.metadata["title"] or XMP_TITLE not in d.get_xml_metadata():
            raise RuntimeError("precondition: the title must live in XMP only")
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value("")

    panel(page).get_by_label("Auteur", exact=True).fill("Auteur B")
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées appliquées.")

    with document.locked() as d:
        xmp = d.get_xml_metadata()
        assert d.metadata["author"] == "Auteur B"
    assert "Auteur B" in xmp
    # "Titre" was never touched: the title of the XMP stream must not vanish.
    assert XMP_TITLE in xmp, xmp
