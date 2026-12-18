"""Step 27, security pass: the memory of the listing grows by the passages of a key times the number
of names under which a page draws it, for a PDF of under a megabyte.

Defect: ``textlayer._page_objects`` reads the key of an XObject once per resource name that names
it (a page may name the same XObject under many names, each drawn once), and keeps the settings
of every reading, a key of version 2 with its 500 passages each time, until the readings are
dropped as ``same_id``. A forged key of 500 passages (each of a ``win:`` font no longer on this
PC, a name of 300 characters, as ``_read_runs`` keeps it) named 400 times by one page is a PDF of
under a megabyte, and listing it peaks at about 150 MB (380 MB for 1000 names, measured, 60 s).
The same PDF with a key of version 1 at its own bounds (10 000 letters, a missing font) peaks at
1.2 MB for 100 names (measured; about 5 MB for 400): the passages of step 27 multiply the memory
of each reading by about thirty.

Expected (the property of the cost of a forged key, recette 27, point 6): a key read back costs
memory bounded by the key, not by the key times the names that draw it; here the listing of the
document stays under 50 MB.
"""

from __future__ import annotations

import json
import tracemalloc

import pymupdf

from app.engine import document, textlayer
from fixtures import e03_pdfs

NAMES = 400
BOUND_MB = 50
STYLE = {"size": 14, "color": "#000000", "italic": False, "underline": False}


def _forged(tmp_path) -> bytes:
    document.close()
    document.open_bytes(e03_pdfs.pages_pdf(), name="e27_mem.pdf")
    passages = [{"text": t, "font": "helv", "bold": i == 1, **STYLE} for i, t in enumerate(["aa ", "bb ", "cc"])]
    textlayer.add({"page": 0, "x": 100, "y": 150, "text": "aa bb cc", "font": "helv", "bold": False,
                   **STYLE, "runs": passages})
    target = tmp_path / "base.pdf"
    document.save(str(target))
    document.close()
    doc = pymupdf.open(stream=target.read_bytes(), filetype="pdf")
    (xref,), = [(x,) for x, _n, r, _b in doc[0].get_xobjects()
                if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] != "null"]
    k = json.loads(doc.xref_get_key(xref, textlayer.KEY)[1])
    # the forged key is made from a real key of several passages: without version 2 keys (before step
    # 27) the scenario does not exist, and the bound below would hold without reading any passage
    if k.get("v") != getattr(textlayer, "VERSION_RUNS", None) or not isinstance(k.get("runs"), list):
        raise RuntimeError(f"precondition: a text of several passages is not written as a key of version 2 ({k.get('v')})")
    runs = [{"text": "a" * 10, "font": f"win:absente{i}.ttf", "font_name": "y" * 300, "size": 14.0,
             "color": "#000000", "bold": i % 2 == 0, "italic": False, "underline": False} for i in range(500)]
    key = {**k, "runs": runs, "font": runs[0]["font"], "font_name": runs[0]["font_name"], "bold": True,
           "text": "".join(p["text"] for p in runs)}
    doc.xref_set_key(xref, textlayer.KEY, pymupdf.get_pdf_str(json.dumps(key, separators=(",", ":"))))
    page = doc[0]
    kind, res = doc.xref_get_key(page.xref, "Resources")
    if kind != "xref":
        raise RuntimeError(f"precondition: the resources of the page are not an object ({kind})")
    doc.xref_set_key(int(res.split()[0]), "XObject", "<<" + "".join(f"/Fz{i} {xref} 0 R" for i in range(NAMES)) + ">>")
    doc.update_stream(page.get_contents()[0], b"".join(f"q /Fz{i} Do Q\n".encode() for i in range(NAMES)))
    data = doc.tobytes()
    doc.close()
    return data


def test_a_key_of_500_passages_drawn_under_400_names_is_listed_in_bounded_memory(tmp_path):
    data = _forged(tmp_path)
    if len(data) > 1_000_000:
        raise RuntimeError(f"precondition: the forged PDF weighs {len(data)} bytes")
    document.open_bytes(data, name="e27_mem.pdf")
    with document.locked() as doc:
        names = [n for x, n, r, _b in doc[0].get_xobjects() if r == 0]
        if len(names) != NAMES:
            raise RuntimeError(f"precondition: the page names {len(names)} XObjects, not {NAMES}")
    tracemalloc.start()
    try:
        with document.locked() as doc:
            objs = textlayer.objects(doc, 0)
        _cur, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert len(objs) == NAMES and not any(o["editable"] for o in objs), [o.get("reason") for o in objs[:3]]
    assert peak / 1e6 < BOUND_MB, (
        f"listing one key of 500 passages drawn under {NAMES} names peaked at {peak / 1e6:.0f} MB "
        f"(bound {BOUND_MB} MB) for a PDF of {len(data)} bytes")
