"""B06 (step 06, point 4; review of 5f16192): an untouched Info value holding a
character XML 1.0 cannot hold breaks the XMP stream.

Defect: since B05 the six final Info values go to XMP, but only the changed ones are
checked. An Info title "A\\x01B\\x0bC" already in the file, untouched, was written raw
into the XMP packet, which was then no longer well-formed XML, and a second
"Appliquer les métadonnées" was refused.

Expected: after applying, the XMP packet is always well-formed XML and a second apply
works; Info keeps its exact value (B02, an untouched field is not rewritten there);
only the XMP copy loses the characters XML 1.0 cannot hold, for typed values as for
untouched ones.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pymupdf

from app.engine import document, structure
from fixtures import e06_pdfs

TITLE = "A\x01B\x0bC"


def _values() -> dict:
    with document.locked() as d:
        return {k: d.metadata[k] or "" for k in structure.FIELDS}


def _packet_body() -> str:
    with document.locked() as d:
        xmp = d.get_xml_metadata()
    body = xmp[xmp.index("<x:xmpmeta"):xmp.rindex("</x:xmpmeta>") + len("</x:xmpmeta>")]
    ET.fromstring(body)  # raises ParseError when not well-formed
    return body


def test_untouched_info_value_with_xml_illegal_characters():
    doc = pymupdf.open("pdf", e06_pdfs.full_pdf())
    info = int(doc.xref_get_key(-1, "Info")[1].split()[0])
    doc.xref_set_key(info, "Title", "(A\\001B\\013C)")
    document.open_bytes(doc.tobytes(), name="b06.pdf", discard=True)
    # Precondition, read apart: the Info title holds the two control characters.
    if _values()["title"] != TITLE:
        raise RuntimeError(f"precondition: title {_values()['title']!r}")

    structure.set_metadata({**_values(), "author": "Z"}, document.info()["revision"])
    body = _packet_body()
    assert "\x01" not in body and "\x0b" not in body and "ABC" in body and "Z" in body
    assert _values()["title"] == TITLE and _values()["author"] == "Z"

    # A second apply is accepted, Info title still exact.
    structure.set_metadata({**_values(), "author": "Y"}, document.info()["revision"])
    body = _packet_body()
    assert "Y" in body and "\x01" not in body
    assert _values()["title"] == TITLE and _values()["author"] == "Y"
