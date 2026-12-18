"""Step 51, B10: on a tagged PDF, the /Alt and /ActualText of the structure tree kept what an
applied and saved redaction erased.

Defect: ``structure.apply_redactions`` never read the /StructTreeRoot. After « Appliquer »
and « Enregistrer », ``get_text`` no longer had the word, but the /StructElem whose marked
content (MCID) held it still carried it in its /Alt and /ActualText.

Expected (rule of the step): after « Appliquer », no replacement or description text attached
to the content under the zone stays in the file: /Alt, /ActualText, /E and /T of every
structure element whose marked content (MCID of the page, /MCR, /OBJR of an annotation,
nested /K, /Pg inherited from the parent) is on the redacted page go, from the element and
from its ancestors; the content a marked sequence covers is not measured, so the whole page
is taken. The tree itself stays (tags serve accessibility), and an element of another page
keeps its texts.
"""

from __future__ import annotations

import zlib

import pymupdf
import pytest

from app.engine import document, structure

SECRET = "ZORGLUB"
KEPT = "AUTREPAGE"  # texts of an element of the second page, never redacted


@pytest.fixture(autouse=True)
def closed():
    yield
    document.close()


def _tagged(variant: str) -> bytes:
    """Page 1 draws SECRET in marked content MCID 0, under the zone; page 2 draws KEPT in its
    own MCID 0. ``variant`` says how the structure element of page 1 reaches its content."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.new_page(width=595, height=842)
    page, other = doc[0], doc[1]
    for p, text in ((page, SECRET), (other, KEPT)):
        p.insert_text((72, 100), "Bonjour", fontsize=14)
        p.insert_font(fontname="helv")
        xref = doc.get_new_xref()
        doc.update_object(xref, "<<>>")
        doc.update_stream(xref, f"/Span <</MCID 0>> BDC BT /helv 20 Tf 72 240 Td ({text}) Tj ET EMC".encode())
        old = p.get_contents()
        doc.xref_set_key(p.xref, "Contents", f"[{old[0]} 0 R {xref} 0 R]")
        doc.xref_set_key(p.xref, "StructParents", "0" if p is page else "1")
    pg, og = page.xref, other.xref
    texts = f"/Alt ({SECRET} alt) /ActualText ({SECRET} actual) /E ({SECRET} e) /T ({SECRET} t)"
    root = doc.get_new_xref()
    keep = doc.get_new_xref()
    doc.update_object(keep, f"<< /Type /StructElem /S /Figure /P {root} 0 R /Pg {og} 0 R /K 0 "
                            f"/Alt ({KEPT} alt) /ActualText ({KEPT} actual) >>")
    if variant == "indirect":  # the probe of the arbiter
        elem = doc.get_new_xref()
        doc.update_object(elem, f"<< /Type /StructElem /S /Figure /P {root} 0 R /Pg {pg} 0 R /K 0 {texts} >>")
        kids = f"{elem} 0 R"
    elif variant == "nested_direct":  # direct elements in /K, /Pg inherited from the parent
        kids = (f"<< /Type /StructElem /S /Sect /Pg {pg} 0 R {texts} /K [ "
                f"<< /Type /StructElem /S /Span {texts} /K [ 0 ] >> ] >>")
    elif variant == "ancestor":  # the texts sit on a parent without /Pg, the MCID on its child
        parent, child = doc.get_new_xref(), doc.get_new_xref()
        doc.update_object(child, f"<< /Type /StructElem /S /Span /P {parent} 0 R /Pg {pg} 0 R /K 0 >>")
        doc.update_object(parent, f"<< /Type /StructElem /S /Figure /P {root} 0 R {texts} /K [{child} 0 R] >>")
        kids = f"{parent} 0 R"
    elif variant == "mcr":  # a marked content reference carrying its own /Pg
        elem = doc.get_new_xref()
        doc.update_object(elem, f"<< /S /Figure /P {root} 0 R {texts} "
                                f"/K << /Type /MCR /Pg {pg} 0 R /MCID 0 >> >>")
        kids = f"{elem} 0 R"
    elif variant == "indirect_text":  # /Alt and /ActualText as references to string objects
        alt, actual, elem = doc.get_new_xref(), doc.get_new_xref(), doc.get_new_xref()
        doc.update_object(alt, f"({SECRET} alt)")
        doc.update_object(actual, f"({SECRET} actual)")
        doc.update_object(elem, f"<< /Type /StructElem /S /Figure /P {root} 0 R /Pg {pg} 0 R /K 0 "
                                f"/Alt {alt} 0 R /ActualText {actual} 0 R >>")
        kids = f"{elem} 0 R"
    else:  # "no_page": no /Pg anywhere, the page of the MCID cannot be told
        elem = doc.get_new_xref()
        doc.update_object(elem, f"<< /Type /StructElem /S /Figure /P {root} 0 R /K 0 {texts} >>")
        kids = f"{elem} 0 R"
    doc.update_object(root, f"<< /Type /StructTreeRoot /K [{kids} {keep} 0 R] >>")
    doc.xref_set_key(doc.pdf_catalog(), "StructTreeRoot", f"{root} 0 R")
    data = doc.tobytes(garbage=3)
    doc.close()
    return data


def _everywhere(path: str) -> str:
    """Every object source and every decompressed stream of the file ``path``, with its raw bytes."""
    out = pymupdf.open(path)
    parts = [open(path, "rb").read().decode("latin-1")]
    for x in range(1, out.xref_length()):
        parts.append(out.xref_object(x) or "")
        if out.xref_is_stream(x):
            parts.append(out.xref_stream(x).decode("latin-1"))
            raw = out.xref_stream_raw(x)
            try:
                parts.append(zlib.decompress(raw).decode("latin-1"))
            except zlib.error:
                pass
    out.close()
    return "\n".join(parts)


@pytest.mark.parametrize("variant", ["indirect", "nested_direct", "ancestor", "mcr",
                                     "indirect_text", "no_page"])
def test_applied_zone_leaves_no_alt_or_actualtext_of_the_tree(tmp_path, variant):
    data = _tagged(variant)
    assert SECRET in pymupdf.open("pdf", data).tobytes().decode("latin-1")  # the decor holds it
    document.open_bytes(data, name="balise.pdf", discard=True)
    structure.add_marks([{"page": 0, "rects": [[60, 570, 400, 615]]}], document.info()["revision"])
    structure.apply_redactions(None, document.info()["revision"])
    path = str(tmp_path / "out.pdf")
    document.save(path)

    saved = pymupdf.open(path)
    assert SECRET not in saved[0].get_text()
    assert KEPT in saved[1].get_text()
    kind, tree = saved.xref_get_key(saved.pdf_catalog(), "StructTreeRoot")
    assert kind == "xref"  # the tree stays
    saved.close()
    everything = _everywhere(path)
    assert SECRET not in everything, f"{variant}: the erased word stays in the file"
    assert f"{KEPT} alt" in everything and f"{KEPT} actual" in everything, \
        "an element of a page left alone keeps its texts"
    assert "/Figure" in everything  # the elements stay, only their texts go
