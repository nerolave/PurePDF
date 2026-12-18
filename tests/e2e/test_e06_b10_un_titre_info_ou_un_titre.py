"""Step 06, points 2 and 3 (security pass of the closing, hostile metadata): a PDF whose
Info title is a UTF-16 string holding an unpaired surrogate (``<FEFFD800>``).

Defect: ``doc.metadata["title"]`` comes back with surrogate code points; ``GET
/api/structure`` then fails while its reply is written (UnicodeEncodeError, 500
"Internal Server Error"), and the panel "Structure" stays on "Lecture de la
structure…" without any message: no metadata, no protection, no redaction can be
shown or changed for this document. The same happens for a bookmark title.

Expected (points 2 and 3): the panel shows its sections for this document too, the
six fields included (the broken title shown in some readable form, the others as
they are).
"""

from __future__ import annotations

import re

import httpx
import pymupdf
from playwright.sync_api import expect

from test_e06_panneau_structure import panel, wait_loaded

AUTHOR = "Auteur-du-fichier-casse"
CONTROL_AUTHOR = "Auteur-du-temoin"


def pdf_with_title(raw_title: str | None, author: str) -> bytes:
    """One page, Info author ``author``; ``raw_title`` (PDF source of a string) as the
    Info title when given."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842).insert_text((72, 100), "Texte", fontsize=14,
                                                     fontname="helv")
    doc.set_metadata({"title": "Titre", "author": author})
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open("pdf", data)
    if raw_title is not None:
        info = int(doc.xref_get_key(-1, "Info")[1].split()[0])
        doc.xref_set_key(info, "Title", raw_title)
    data = doc.tobytes()
    doc.close()
    return data


def open_and_wait(page, path) -> None:
    page.evaluate("p => { window.__opened = Editor._openPath(p); }", str(path))
    page.wait_for_function("n => Editor.state.doc && Editor.state.doc.name === n", arg=path.name)


def test_panel_shows_a_document_whose_title_holds_an_unpaired_surrogate(page, tmp_path, ui):
    control = tmp_path / "titre_valide.pdf"
    control.write_bytes(pdf_with_title(None, CONTROL_AUTHOR))
    broken = tmp_path / "titre_demi_caractere.pdf"
    broken.write_bytes(pdf_with_title("<FEFFD800>", AUTHOR))
    # Precondition, read apart on the file: the title PyMuPDF reads holds surrogate
    # code points (the lone UTF-16 surrogate of the file), and its author is AUTHOR.
    with pymupdf.open(str(broken)) as doc:
        title = doc.metadata.get("title") or ""
        if not any(0xD800 <= ord(c) <= 0xDFFF for c in title):
            raise RuntimeError(f"precondition: the title read holds no surrogate: {title!r}")
        if doc.metadata.get("author") != AUTHOR:
            raise RuntimeError("precondition: the author of the file is not AUTHOR")

    # Control: the same file with a valid title (another author) fills the panel.
    open_and_wait(page, control)
    wait_loaded(page, ui=ui)
    expect(panel(page).get_by_label("Auteur", exact=True)).to_have_value(CONTROL_AUTHOR)

    open_and_wait(page, broken)
    expect(panel(page).get_by_label("Auteur", exact=True)).to_have_value(AUTHOR, timeout=5000)
    wait_loaded(page, ui=ui)
    # The broken title is shown in a readable form: replacement characters only.
    expect(panel(page).get_by_label("Titre", exact=True)).to_have_value(re.compile("^\ufffd+$"))


def pdf_with_bookmark(raw_title: str) -> bytes:
    """One page, one bookmark whose title is the PDF string source ``raw_title``."""
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)
    doc.set_toc([[1, "Signet", 1]])
    data = doc.tobytes()
    doc.close()
    doc = pymupdf.open("pdf", data)
    outline = int(doc.xref_get_key(doc.pdf_catalog(), "Outlines")[1].split()[0])
    first = int(doc.xref_get_key(outline, "First")[1].split()[0])
    doc.xref_set_key(first, "Title", raw_title)
    data = doc.tobytes()
    doc.close()
    return data


def _open_sent(client, name: str, data: bytes) -> dict:
    r = client.post("/api/document/open-file", files={"file": (name, data, "application/pdf")},
                    data={"discard": "true"})
    if r.status_code != 200:
        raise RuntimeError(f"precondition: {name} did not open: {r.text[:200]}")
    return r.json()


def test_structure_reply_with_a_bookmark_title_holding_an_unpaired_surrogate(server):
    """The same 500 came from a bookmark title (<FEFFDC00>): the reply is now read."""
    data = pdf_with_bookmark("<FEFFDC00>")
    with pymupdf.open("pdf", data) as doc:
        if not any(0xD800 <= ord(c) <= 0xDFFF for c in doc.get_toc()[0][1]):
            raise RuntimeError("precondition: the bookmark title read holds no surrogate")
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        _open_sent(client, "signet.pdf", data)
        r = client.get("/api/structure")
    assert r.status_code == 200, r.text[:200]
    titles = [m["title"] for m in r.json()["bookmarks"]]
    assert len(titles) == 1 and titles[0] and set(titles[0]) == {"\ufffd"}, titles


def test_untouched_broken_title_is_not_rewritten(server):
    """Rule B02 of step 06: sending back the six fields as the panel shows them (the title
    in its readable form) changes nothing; the title of the file stays as it was."""
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        _open_sent(client, "titre.pdf", pdf_with_title("<FEFFD800>", AUTHOR))
        shown = client.get("/api/structure")
        if shown.status_code != 200:
            raise RuntimeError(f"precondition: GET /api/structure answers {shown.status_code}")
        before = shown.json()
        r = client.post("/api/structure/metadata",
                        json={"metadata": before["metadata"], "revision": before["revision"]})
        after = client.get("/api/document").json()
    assert r.status_code == 200, r.text[:200]
    assert after["revision"] == before["revision"] and after["can_undo"] is False
