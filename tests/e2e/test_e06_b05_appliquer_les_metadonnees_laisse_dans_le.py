"""B05 (step 06, point 4; validator, closing ergonomics pass t2): "Appliquer les métadonnées"
leaves in the XMP stream an old title the panel does not show.

Defect: since the fix of B02, a value equal to the one of the Info dictionary is not
written at all, in Info nor in XMP. A PDF whose XMP stream disagrees with its Info
dictionary (Info title "Titre à jour", XMP dc:title "Titre périmé", common when a
program updated only one of them) shows "Titre à jour" in the field "Titre"; the user
changes "Auteur" and applies: the XMP stream keeps "Titre périmé". Even typing the
title again does not write it. A reader that prefers XMP shows the old title.

Expected (point 4): when the document carries an XMP stream, the values of the six
fields applied by the panel are written at their XMP place, and the old title no
longer appears in it; the foreign element of the stream stays.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from test_e06_panneau_structure import open_path, panel

STALE = "Titre périmé"
CURRENT = "Titre à jour"

XMP = """<?xpacket begin="﻿" id="W5M0MpCehiHzreSzNTczkc9d"?>
<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">
   <dc:title><rdf:Alt><rdf:li xml:lang="x-default">Titre périmé</rdf:li></rdf:Alt></dc:title>
   <dc:creator><rdf:Seq><rdf:li>Auteur A</rdf:li></rdf:Seq></dc:creator>
  </rdf:Description>
  <rdf:Description rdf:about="" xmlns:pdfaid="http://www.aiim.org/pdfa/ns/id/">
   <pdfaid:part>2</pdfaid:part>
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
<?xpacket end="w"?>"""


def _pdf(tmp_path):
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), "Texte", fontsize=14)
    doc.set_metadata({"title": CURRENT, "author": "Auteur A"})
    doc.set_xml_metadata(XMP)
    path = tmp_path / "xmp_divergent.pdf"
    path.write_bytes(doc.tobytes())
    doc.close()
    return path


def test_applied_title_replaces_the_stale_xmp_title(page, tmp_path, ui):
    open_path(page, _pdf(tmp_path), ui=ui)
    # Preconditions, read apart: Info and XMP disagree on the title; the field shows Info.
    with document.locked() as d:
        if d.metadata["title"] != CURRENT or STALE not in d.get_xml_metadata():
            raise RuntimeError("precondition: Info and XMP titles do not disagree")
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value(CURRENT)

    panel(page).get_by_label("Auteur", exact=True).fill("Auteur B")
    panel(page).get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message").last).to_contain_text("Métadonnées appliquées")

    with document.locked() as d:
        xmp = d.get_xml_metadata()
        assert d.metadata["author"] == "Auteur B"
    assert "Auteur B" in xmp and "pdfaid:part" in xmp
    # The panel showed and applied "Titre à jour": XMP must carry it, not the old one.
    assert STALE not in xmp, xmp
    assert CURRENT in xmp, xmp
