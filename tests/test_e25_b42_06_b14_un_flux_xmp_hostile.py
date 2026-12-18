"""Step 25, B42 (06/B14): a hostile XMP stream changes, for the whole process, the
prefix written for the RDF namespace.

Defect: an XMP stream that declares xmlns:x2 for the RDF URI (beside rdf) is
rewritten by « Appliquer » of a title with x2:RDF, x2:Description, and the prefix
registry of ElementTree stays changed for the next documents of the process:
``_new_xmp`` of ``app/engine/structure.py`` called ``ET.register_namespace``
(global) for every prefix of the stream.

Expected: the rdf prefixes are kept, and one stream never changes how another
is written. Rule: the prefixes of a stream serve the writing of that stream
only, the first prefix of each namespace kept, rdf, dc, pdf and xmp always
written under their own name.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pymupdf

from app.engine import document, structure

RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
FIELDS = ("title", "author", "subject", "keywords", "creator", "producer")


def _xmp(extra: str = "") -> str:
    return ('<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>'
            '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
            f'<rdf:RDF xmlns:rdf="{RDF}"{extra}>'
            '<rdf:Description rdf:about="" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:format>application/pdf</dc:format></rdf:Description>'
            '</rdf:RDF></x:xmpmeta><?xpacket end="w"?>')


def _pdf(xmp: str) -> bytes:
    doc = pymupdf.open()
    doc.new_page()
    doc.set_metadata({"title": "Ancien"})
    doc.set_xml_metadata(xmp)
    data = doc.tobytes()
    doc.close()
    return data


def _apply_title(xmp: str, title: str) -> str:
    document.open_bytes(_pdf(xmp), name="xmp.pdf", discard=True)
    values = {k: "" for k in FIELDS} | {"title": title}
    with document.locked() as doc:
        values |= {k: doc.metadata.get(k) or "" for k in FIELDS if k != "title"}
    structure.set_metadata(values, document.info()["revision"])
    with document.locked() as doc:
        return doc.get_xml_metadata()


def test_a_second_prefix_of_rdf_neither_wins_nor_stays():
    written = _apply_title(_xmp(f' xmlns:x2="{RDF}"'), "Nouveau")
    assert "<rdf:RDF" in written and "<rdf:Description" in written and "x2:" not in written
    assert "Nouveau" in written
    assert ET._namespace_map.get(RDF) == "rdf"
    assert "x2" not in ET._namespace_map.values()
    # the next document of the process is written as before
    after = _apply_title(_xmp(), "Suivant")
    assert "<rdf:RDF" in after and "x2" not in after
