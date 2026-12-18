"""PDF files of the step 38 tests: links and bookmarks whose target is known.

``liens_pdf(folder)`` writes ``liens.pdf`` and its neighbour ``autre.pdf`` in ``folder`` (a
link to another PDF is relative to the file that holds it) and returns the path of the first.
The link annotations and the outline are written as raw PDF objects, so that every kind of
destination of the PDF reference (XYZ, Fit, FitH, FitV, FitR, FitB, FitBH, FitBV), both ways of
naming one (the name tree /Names /Dests and the old /Dests dictionary of the catalog), and
every action (GoTo, GoToR, URI, Launch, Named, JavaScript) is the one the PDF says, whatever
PyMuPDF would have written.

``LINKS`` lists, for each link of page 1 (index 0) of ``liens.pdf`` in the order of its
/Annots, its key, its rectangle (PDF space of page 1, which is neither turned nor cropped),
and what the engine must read of it: ``expect`` holds the fields of the link the engine
returns. Pages: 1 plain, 2 plain, 3 turned by 90 degrees, 4 with a cropbox that starts at
(50, 60), 5 plain, 6 plain; every page is 400 x 600 points of mediabox.

``BOOKMARKS`` is the outline, three levels deep, with its expected reading.

``no_bookmark_pdf()`` returns the bytes of a PDF of two pages without outline nor link.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

W, H = 400.0, 600.0
PAGES = 6
CROP = (50.0, 60.0, 350.0, 560.0)


def _rect(i: int) -> list[float]:
    """The rectangle of the i-th link of page 1: two columns of boxes of 18 points."""
    col, row = divmod(i, 25)
    x0, y_top = 20.0 + col * 190.0, H - 20.0 - row * 22.0
    return [x0, y_top - 18.0, x0 + 170.0, y_top]


# (key, action written in the annotation, expected reading)
# In the actions, {p1}..{p6} become the references of the page objects.
_SPEC = [
    ("xyz", "/Dest [{p2} /XYZ 100 500 2]",
     {"kind": "page", "page": 1, "fit": "XYZ", "zoom": 2.0, "point": [100.0, 100.0]}),
    ("fit", "/A << /S /GoTo /D [{p2} /Fit] >>",
     {"kind": "page", "page": 1, "fit": "Fit"}),
    ("fith", "/A << /S /GoTo /D [{p2} /FitH 400] >>",
     {"kind": "page", "page": 1, "fit": "FitH", "point": [None, 200.0]}),
    ("fitv", "/A << /S /GoTo /D [{p2} /FitV 150] >>",
     {"kind": "page", "page": 1, "fit": "FitV", "point": [150.0, None]}),
    ("fitr", "/A << /S /GoTo /D [{p2} /FitR 100 100 300 300] >>",
     {"kind": "page", "page": 1, "fit": "FitR", "view": [100.0, 300.0, 300.0, 500.0]}),
    ("fitb", "/A << /S /GoTo /D [{p2} /FitB] >>",
     {"kind": "page", "page": 1, "fit": "Fit"}),
    ("fitbh", "/A << /S /GoTo /D [{p2} /FitBH 450] >>",
     {"kind": "page", "page": 1, "fit": "FitH", "point": [None, 150.0]}),
    ("xyz_null", "/A << /S /GoTo /D [{p5} /XYZ null null null] >>",
     {"kind": "page", "page": 4, "fit": "XYZ", "zoom": None, "point": [None, None]}),
    ("named_tree", "/A << /S /GoTo /D (chapitre\\0502\\051) >>",
     {"kind": "page", "page": 5, "fit": "XYZ", "zoom": None, "point": [72.0, 100.0],
      "name": "chapitre(2)"}),
    ("named_old", "/Dest /NomAncien",
     {"kind": "page", "page": 4, "fit": "Fit", "name": "NomAncien"}),
    ("named_dict", "/Dest (avecD)",
     {"kind": "page", "page": 2, "fit": "Fit", "name": "avecD"}),
    ("turned", "/Dest [{p3} /XYZ 100 500 0]",
     {"kind": "page", "page": 2, "fit": "XYZ", "zoom": None, "point": [500.0, 100.0]}),
    ("cropped", "/Dest [{p4} /XYZ 100 500 0]",
     {"kind": "page", "page": 3, "fit": "XYZ", "zoom": None, "point": [50.0, 60.0]}),
    ("uri", "/A << /S /URI /URI (https://exemple.org/page?x=1&y=2) >>",
     {"kind": "uri", "uri": "https://exemple.org/page?x=1&y=2"}),
    ("mailto", "/A << /S /URI /URI (mailto:quelqu.un@exemple.org) >>",
     {"kind": "uri", "uri": "mailto:quelqu.un@exemple.org"}),
    ("http_upper", "/A << /S /URI /URI (HTTP://EXEMPLE.ORG/) >>",
     {"kind": "uri", "uri": "HTTP://EXEMPLE.ORG/"}),
    ("javascript_uri", "/A << /S /URI /URI (javascript:alert\\(1\\)) >>",
     {"kind": "refused", "reason": "scheme", "uri": "javascript:alert(1)"}),
    ("file_uri", "/A << /S /URI /URI (file:///C:/Windows/notepad.exe) >>",
     {"kind": "refused", "reason": "scheme", "uri": "file:///C:/Windows/notepad.exe"}),
    ("gotor", "/A << /S /GoToR /F (autre.pdf) /D [1 /Fit] >>",
     {"kind": "file", "file": "autre.pdf", "page": 1, "exists": True}),
    ("gotor_dict", "/A << /S /GoToR /F << /Type /Filespec /F (autre.pdf) /UF (autre.pdf) >> /D [2 /XYZ 10 590 0] >>",
     {"kind": "file", "file": "autre.pdf", "page": 2, "exists": True}),
    ("gotor_absent", "/A << /S /GoToR /F (absent.pdf) /D [0 /Fit] >>",
     {"kind": "file", "file": "absent.pdf", "page": 0, "exists": False}),
    ("gotor_unc", "/A << /S /GoToR /F (//serveur/partage/x.pdf) /D [0 /Fit] >>",
     {"kind": "refused", "reason": "network"}),
    ("gotor_unc_back", "/A << /S /GoToR /F (\\\\\\\\serveur\\\\partage\\\\x.pdf) /D [0 /Fit] >>",
     {"kind": "refused", "reason": "network"}),
    ("gotor_exe","/A << /S /GoToR /F (programme.exe) /D [0 /Fit] >>",
     {"kind": "refused", "reason": "not_pdf"}),
    ("launch", "/A << /S /Launch /F (C:\\\\Windows\\\\notepad.exe) >>",
     {"kind": "refused", "reason": "launch"}),
    ("launch_win", "/A << /S /Launch /Win << /F (cmd.exe) /P (/c calc) >> >>",
     {"kind": "refused", "reason": "launch"}),
    ("javascript", "/A << /S /JavaScript /JS (app.alert\\(1\\)) >>",
     {"kind": "refused", "reason": "script"}),
    ("next", "/A << /S /Named /N /NextPage >>",
     {"kind": "named", "action": "NextPage"}),
    ("last", "/A << /S /Named /N /LastPage >>",
     {"kind": "named", "action": "LastPage"}),
    ("missing_index", "/Dest [99 /Fit]",
     {"kind": "missing"}),
    ("missing_name", "/Dest (inconnu)",
     {"kind": "missing", "name": "inconnu"}),
    ("missing_ref", "/Dest [{notpage} /Fit]",
     {"kind": "missing"}),
    ("empty", "",
     {"kind": "missing"}),
]

LINKS = [(key, _rect(i), action, expect) for i, (key, action, expect) in enumerate(_SPEC)]

# (level, title, destination written, expected reading, open)
_BOOK = [
    (1, "Introduction", "/Dest [{p1} /XYZ 0 600 0]",
     {"kind": "page", "page": 0, "fit": "XYZ", "point": [0.0, 0.0]}, True),
    (2, "Contexte", "/Dest [{p2} /FitH 300]",
     {"kind": "page", "page": 1, "fit": "FitH", "point": [None, 300.0]}, True),
    (3, "Détail é", "/A << /S /GoTo /D (chapitre\\0502\\051) >>",
     {"kind": "page", "page": 5, "fit": "XYZ", "point": [72.0, 100.0], "name": "chapitre(2)"}, True),
    (3, "Page tournée", "/Dest [{p3} /Fit]",
     {"kind": "page", "page": 2, "fit": "Fit"}, True),
    (2, "Annexe repliée", "/Dest [{p4} /Fit]",
     {"kind": "page", "page": 3, "fit": "Fit"}, False),
    (3, "Sous-annexe", "/Dest [{p5} /Fit]",
     {"kind": "page", "page": 4, "fit": "Fit"}, True),
    (1, "Site", "/A << /S /URI /URI (https://exemple.org/) >>",
     {"kind": "uri", "uri": "https://exemple.org/"}, True),
    (1, "Perdu", "/Dest (inconnu)", {"kind": "missing"}, True),
    (1, "Programme", "/A << /S /Launch /F (calc.exe) >>", {"kind": "refused", "reason": "launch"}, True),
]
BOOKMARKS = [(level, title, expect, opened) for level, title, _, expect, opened in _BOOK]


def _pdf_string(text: str) -> str:
    """A PDF text string (UTF-16BE with its mark) as a hex string."""
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


def _page_refs(doc: pymupdf.Document) -> dict:
    refs = {f"p{i + 1}": f"{doc[i].xref} 0 R" for i in range(doc.page_count)}
    refs["notpage"] = f"{doc.pdf_catalog()} 0 R"
    return refs


def _base(pages: int, text: str) -> pymupdf.Document:
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=W, height=H)
        page.insert_text((60, 300), f"{text} {i + 1}", fontsize=28)
        # words under the links of page 1, for the drag that selects text (point 5)
        if i == 0:
            for k in range(8):
                r = _rect(k)
                page.insert_text((r[0] + 4, H - r[1] - 5), f"lien numero {k + 1}", fontsize=11)
    return doc


def _outline(doc: pymupdf.Document, refs: dict) -> None:
    """Write the outline of _BOOK by hand: /First, /Last, /Next, /Prev, /Parent, /Count."""
    cat = doc.pdf_catalog()
    root = doc.get_new_xref()
    xrefs = [doc.get_new_xref() for _ in _BOOK]
    parents: list[int] = []  # xref of the parent of each item
    stack = [(0, root)]
    for i, (level, *_rest) in enumerate(_BOOK):
        while stack[-1][0] >= level:
            stack.pop()
        parents.append(stack[-1][1])
        stack.append((level, xrefs[i]))
    children: dict[int, list[int]] = {}
    for i, p in enumerate(parents):
        children.setdefault(p, []).append(i)

    def visible(x: int) -> int:
        n = 0
        for c in children.get(x, []):
            n += 1
            if _BOOK[c][4]:
                n += visible(xrefs[c])
        return n

    for i, (level, title, dest, _expect, opened) in enumerate(_BOOK):
        me = xrefs[i]
        sib = children[parents[i]]
        k = sib.index(i)
        parts = [f"/Title {_pdf_string(title)}", f"/Parent {parents[i]} 0 R", dest.format(**refs)]
        if k > 0:
            parts.append(f"/Prev {xrefs[sib[k - 1]]} 0 R")
        if k < len(sib) - 1:
            parts.append(f"/Next {xrefs[sib[k + 1]]} 0 R")
        kids = children.get(me, [])
        if kids:
            parts += [f"/First {xrefs[kids[0]]} 0 R", f"/Last {xrefs[kids[-1]]} 0 R",
                      f"/Count {visible(me) if opened else -len(kids)}"]
        doc.update_object(me, "<< " + " ".join(parts) + " >>")
    top = children[root]
    doc.update_object(root, f"<< /Type /Outlines /First {xrefs[top[0]]} 0 R "
                            f"/Last {xrefs[top[-1]]} 0 R /Count {visible(root)} >>")
    doc.xref_set_key(cat, "Outlines", f"{root} 0 R")


def liens_pdf(folder: Path) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    doc = _base(PAGES, "Page")
    doc[2].set_rotation(90)
    doc[3].set_cropbox(pymupdf.Rect(CROP[0], H - CROP[3], CROP[2], H - CROP[1]))
    refs = _page_refs(doc)
    page1 = doc[0].xref
    annots = []
    for _key, rect, action, _expect in LINKS:
        x = doc.get_new_xref()
        doc.update_object(x, "<< /Type /Annot /Subtype /Link /Rect [%s] /Border [0 0 0] %s >>"
                          % (" ".join(f"{v:g}" for v in rect), action.format(**refs)))
        annots.append(f"{x} 0 R")
    doc.xref_set_key(page1, "Annots", "[" + " ".join(annots) + "]")
    # a link on page 3 (turned) and one on page 4 (cropped), both to page 1
    for i, rect in ((2, [100, 400, 200, 450]), (3, [100, 400, 200, 450])):
        x = doc.get_new_xref()
        doc.update_object(x, "<< /Type /Annot /Subtype /Link /Rect [%s] /Border [0 0 0] /Dest [%s /Fit] >>"
                          % (" ".join(str(v) for v in rect), refs["p1"]))
        doc.xref_set_key(doc[i].xref, "Annots", f"[{x} 0 R]")
    # named destinations: a name tree with two levels (Kids, Limits), and the old /Dests
    cat = doc.pdf_catalog()
    leaf_a = doc.get_new_xref()
    doc.update_object(leaf_a, "<< /Limits [(avecD) (avecD)] /Names [(avecD) << /D [%s /Fit] >>] >>" % refs["p3"])
    leaf_b = doc.get_new_xref()
    doc.update_object(leaf_b, "<< /Limits [(chapitre\\0502\\051) (chapitre\\0502\\051)] "
                              "/Names [(chapitre\\0502\\051) [%s /XYZ 72 500 0]] >>" % refs["p6"])
    tree = doc.get_new_xref()
    doc.update_object(tree, f"<< /Kids [{leaf_a} 0 R {leaf_b} 0 R] >>")
    doc.xref_set_key(cat, "Names", f"<< /Dests {tree} 0 R >>")
    doc.xref_set_key(cat, "Dests", "<< /NomAncien [%s /Fit] >>" % refs["p5"])
    _outline(doc, refs)
    target = folder / "liens.pdf"
    doc.save(target)
    doc.close()
    other = _base(3, "Autre")
    other.save(folder / "autre.pdf")
    other.close()
    return target


def no_bookmark_pdf() -> bytes:
    doc = _base(2, "Sans signet")
    data = doc.tobytes()
    doc.close()
    return data
