"""Step 38, B03: a deep name tree is walked again by every reading, about 5 s each, under the lock.

Defect (security pass t1): ``app.engine.liens._Reader.named`` walked the whole name tree
/Names /Dests (up to ``_MAX_TREE`` = 200 000 nodes) the first time a named destination was
resolved, and a new ``_Reader`` is built by every call (``page_links``, ``outline``,
``open_uri``). A hostile PDF of 12 MB whose name tree is a chain of 200 000 nodes made each reading
of a page that holds a named link last about 6 s under the document lock; three pages shown,
three times that.

Category: work without bound under the lock of the document, on a hostile PDF. Expected: the
tree is read at most once per revision of the document, and that reading is bounded in time
(bounds below, with a wide margin for a shared machine); a new revision reads it again, so that a
name changed by an operation resolves to its new place.
"""

from __future__ import annotations

import time

import pymupdf

from app.engine import document, liens

NODES = 200_000
PAGES = 3
FIRST_S = 2.5   # the first reading: the tree within its time, the page and its link
AGAIN_S = 0.3   # each later reading of the same revision: the tree is not walked again


def _hostile() -> bytes:
    doc = pymupdf.open()
    for _ in range(PAGES):
        doc.new_page(width=200, height=200)
    first = doc[0].xref
    chain = [doc.get_new_xref() for _ in range(NODES)]
    for i, x in enumerate(chain):
        if i + 1 < NODES:
            doc.update_object(x, f"<< /Kids [{chain[i + 1]} 0 R] >>")
        else:
            doc.update_object(x, f"<< /Names [(fin) [{first} 0 R /Fit]] >>")
    doc.xref_set_key(doc.pdf_catalog(), "Names", f"<< /Dests {chain[0]} 0 R >>")
    for i in range(PAGES):
        link = doc.get_new_xref()
        doc.update_object(link, "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /Dest (fin) >>")
        doc.xref_set_key(doc[i].xref, "Annots", f"[{link} 0 R]")
    data = doc.tobytes()
    doc.close()
    return data


def test_a_deep_name_tree_is_not_walked_again_by_every_reading():
    document.open_bytes(_hostile(), name="arbre.pdf")
    # precondition, read apart: each page holds one link to a named destination, and the name
    # tree is a chain of NODES nodes
    with document.locked() as doc:
        for i in range(PAGES):
            assert len(doc.xref_get_key(doc[i].xref, "Annots")[1].split()) == 3
        node = int(doc.xref_get_key(doc.pdf_catalog(), "Names/Dests")[1].split()[0])
        depth = 0
        while True:
            depth += 1
            kind, kids = doc.xref_get_key(node, "Kids")
            if kind != "array":
                break
            node = int(kids.strip("[]").split()[0])
        assert depth == NODES
    took = []
    for i in range(PAGES):
        t = time.perf_counter()
        liens.page_links(i)
        took.append(time.perf_counter() - t)
    shown = " + ".join(f"{s:.2f}" for s in took)
    assert took[0] < FIRST_S, f"the first reading took {took[0]:.1f} s under the document lock ({shown} s)"
    assert max(took[1:]) < AGAIN_S, f"the name tree was walked again by each reading: {shown} s"
    # the outline and the opening of an address read the same names, not walked again either
    t = time.perf_counter()
    liens.outline()
    assert time.perf_counter() - t < AGAIN_S


def _named(page_of_name: int) -> bytes:
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page(width=200, height=200)
    leaf = doc.get_new_xref()
    doc.update_object(leaf, f"<< /Names [(cible) [{doc[page_of_name].xref} 0 R /Fit]] >>")
    doc.xref_set_key(doc.pdf_catalog(), "Names", f"<< /Dests {leaf} 0 R >>")
    link = doc.get_new_xref()
    doc.update_object(link, "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] /Dest (cible) >>")
    doc.xref_set_key(doc[0].xref, "Annots", f"[{link} 0 R]")
    data = doc.tobytes()
    doc.close()
    return data


def test_a_new_revision_reads_the_names_again():
    """The names kept for a revision are never those of another: an operation that moves the
    destination, then another document, are read anew."""
    document.open_bytes(_named(1), name="noms.pdf")
    assert liens.page_links(0)["links"][0]["page"] == 1

    def move(doc):
        leaf = int(doc.xref_get_key(doc.pdf_catalog(), "Names/Dests")[1].split()[0])
        doc.update_object(leaf, f"<< /Names [(cible) [{doc[2].xref} 0 R /Fit]] >>")

    document.apply("move_name", move)
    assert liens.page_links(0)["links"][0]["page"] == 2
    document.undo()
    assert liens.page_links(0)["links"][0]["page"] == 1
    document.open_bytes(_named(2), name="autres_noms.pdf")
    assert liens.page_links(0)["links"][0]["page"] == 2
