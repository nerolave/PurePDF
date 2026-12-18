"""Step 38, B05: an absolute path without a drive says « Enregistrez d'abord le document ».

Defect (security pass t1, probe s4_unc.py): a link to another PDF named by a path absolute but
without a drive (``/serveur/partage/x.pdf``, ``\\??\\UNC\\serveur\\...``, ``\\dossier\\x.pdf``,
``C:dossier\\x.pdf``) got ``path: None`` from ``app.engine.liens._file_path``, and liens.js then said
« Ce document n'a pas encore de fichier [...] Enregistrez d'abord le document. », false for a
document opened from its file. A name that reads as a URL (``file://serveur/...``) was joined to
the folder of the document and looked for there.

Expected: such a name is refused (kind ``refused``) before any access to the disk, with a true
message: a network form (``\\??\\UNC\\``, ``/\\serveur``) as a file on another computer (reason
``network``), any other one as a file the editor cannot situate (reason ``unplaced``). The message
« Enregistrez d'abord » stays for a relative name in a document that has no file yet.
"""

from __future__ import annotations

import ntpath
import os
import re
from pathlib import Path

import pymupdf
import pytest

from app.engine import document, liens

UNPLACED = ["/serveur/partage/x.pdf", "\\dossier\\x.pdf", "C:dossier\\x.pdf", "c:x.pdf",
            "file://serveur/partage/x.pdf", "file:///C:/dossier/x.pdf", "\\??\\C:\\dossier\\x.pdf",
            "dossier\\sous:flux.pdf"]
NETWORK = ["\\??\\UNC\\serveur\\partage\\x.pdf", "/\\serveur\\partage\\x.pdf", "\\/serveur/partage/x.pdf",
           "\\\\?\\UNC\\serveur\\partage\\x.pdf"]
LIENS_JS = Path(__file__).resolve().parents[1] / "app" / "static" / "liens.js"


def _hex(text: str) -> str:
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


def _open(tmp_path, names, on_disk=True):
    doc = pymupdf.open()
    doc.new_page(width=200, height=200)
    refs = []
    for name in names:
        x = doc.get_new_xref()
        doc.update_object(x, "<< /Type /Annot /Subtype /Link /Rect [0 0 10 10] "
                             f"/A << /S /GoToR /F {_hex(name)} /D [0 /Fit] >> >>")
        refs.append(f"{x} 0 R")
    doc.xref_set_key(doc[0].xref, "Annots", "[" + " ".join(refs) + "]")
    if on_disk:
        path = tmp_path / "doc.pdf"
        doc.save(path)
        doc.close()
        document.open_path(str(path))
    else:
        document.open_bytes(doc.tobytes(), name="neuf.pdf")
        doc.close()


@pytest.fixture
def disk(monkeypatch):
    """Every look at the disk the engine could make for the other PDF, recorded."""
    seen = []
    for mod, attr in ((ntpath, "isfile"), (ntpath, "exists"), (os, "stat"), (os, "lstat"), (os, "access")):
        real = getattr(mod, attr)

        def spy(*a, _real=real, _attr=attr, **k):
            seen.append((_attr, a[0] if a else None))
            return _real(*a, **k)

        monkeypatch.setattr(mod, attr, spy)
    return seen


def test_a_path_the_editor_cannot_situate_is_refused_without_any_access(tmp_path, disk):
    _open(tmp_path, UNPLACED + NETWORK)
    disk.clear()  # the opening of the document itself reads its file
    links = liens.page_links(0)["links"]
    got = {name: (l["kind"], l.get("reason")) for name, l in zip(UNPLACED + NETWORK, links)}
    want = {**{n: ("refused", "unplaced") for n in UNPLACED}, **{n: ("refused", "network") for n in NETWORK}}
    assert got == want
    assert all(l.get("file") for l in links if l.get("reason") == "unplaced")
    assert disk == [], f"the disk was read for a link: {disk}"


def test_the_message_of_a_path_not_situated_says_so():
    """liens.js says, for reason « unplaced », that the file cannot be situated, never to save."""
    text = LIENS_JS.read_text(encoding="utf-8")
    m = re.search(r'\n\s*unplaced: "([^"]+)"', text)
    assert m, "liens.js has no message for the reason unplaced"
    assert "Enregistrez" not in m.group(1) and "situer" in m.group(1), m.group(1)


def test_a_relative_name_in_a_document_without_a_file_still_asks_to_save(tmp_path, disk):
    _open(tmp_path, ["autre.pdf"], on_disk=False)
    disk.clear()
    (link,) = liens.page_links(0)["links"]
    assert (link["kind"], link["path"], link["exists"]) == ("file", None, False)
    assert disk == []


def test_a_relative_and_an_absolute_name_are_still_looked_for(tmp_path, disk):
    other = tmp_path / "autre.pdf"
    d = pymupdf.open()
    d.new_page()
    d.save(other)
    d.close()
    _open(tmp_path, ["autre.pdf", str(other), "/" + str(other)[0] + "/" + str(other)[3:].replace("\\", "/")])
    links = liens.page_links(0)["links"]
    assert [(l["kind"], l["exists"]) for l in links] == [("file", True)] * 3
    assert all(ntpath.normcase(l["path"]) == ntpath.normcase(str(other)) for l in links)
