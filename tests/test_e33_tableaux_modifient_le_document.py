"""Validateur, cloture securite 33: the search of the tables of a page changes the open PDF.

Recette 33: « Le PDF n'est jamais modifié par l'outil », and 6 bis: the tables are found from the
opening, without any gesture of the human (the page asks /api/selection/tables/N by itself).
``selection.tables`` copies the page by ``copy.insert_pdf(doc, ...)`` from the open document; on a
page carrying form fields, the widgets of the open document come out of it changed (their ``/P``
key, the page they belong to, is gone). The document is not marked modified, yet the file that
« Enregistrer sous » writes afterwards is not the one it wrote before the tables were read.

Expected: every object of the open document is the same before and after the route of the tables,
and the file written by « Enregistrer sous » after it holds the same objects as the one written
before it.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document, ocr, textlayer
from fixtures import e05_pdfs
from fixtures import e33_pdfs as F


def _objects_of_open_document() -> dict[int, str]:
    with document.locked() as doc:
        return {x: doc.xref_object(x, compressed=False) for x in range(1, doc.xref_length())}


def _objects_of_file(path) -> dict[int, str]:
    with pymupdf.open(str(path)) as doc:
        return {x: doc.xref_object(x, compressed=False) for x in range(1, doc.xref_length())}


def test_reading_the_tables_of_a_form_page_leaves_the_pdf_as_it_is(make_server, tmp_path):
    source = tmp_path / "formulaire.pdf"
    source.write_bytes(F.form_pdf())
    server = make_server()
    document.open_path(str(source))
    with document.locked() as doc:
        widgets = [w.xref for w in doc[0].widgets()]
    assert len(widgets) == 2  # precondition: a page with two form fields
    before = _objects_of_open_document()
    assert all("/P " in before[x] for x in widgets)  # each widget names its page in the file
    document.save(str(tmp_path / "avant.pdf"))
    assert _objects_of_open_document() == before  # saving alone changes nothing
    rev = document.info()["revision"]

    req =urllib.request.Request(f"{server.url}/api/selection/tables/0?rev={rev}", headers=server.headers())
    with urllib.request.urlopen(req, timeout=60) as r:
        assert r.status == 200
        json.load(r)

    assert not document.is_modified()
    after = _objects_of_open_document()
    changed = sorted(x for x in before if before[x] != after.get(x))
    assert not changed, f"objects of the open PDF changed by the tables route: {changed}"
    document.save(str(tmp_path / "apres.pdf"))
    a, b = _objects_of_file(tmp_path / "avant.pdf"), _objects_of_file(tmp_path / "apres.pdf")
    assert a == b, "the file saved after the tables route differs from the one saved before"


# ---- the category of B16: no route of /api/selection/ touches the open document --------------
# Every route of the tool, on every PDF of the corpus of tests/fixtures/e33_pdfs.py (and the scan
# of step 05): the objects of the open document, and the data of its streams, are compared one by
# one before and after each route, as the test above compares them. Every difference is gathered,
# per route, and asserted at the end.


def _state_of_open_document() -> dict[int, tuple]:
    with document.locked() as doc:
        return {x: (doc.xref_object(x, compressed=False), doc.xref_stream_raw(x) if doc.xref_is_stream(x) else None)
                for x in range(1, doc.xref_length())}


def _with_texte() -> bytes:
    return F.fonts_pdf()


def _scan_with_annotations() -> bytes:
    """A scan whose page carries a note and a check box: its reading by the OCR copies the page
    of the open document, widgets and annotations included."""
    doc = pymupdf.open("pdf", F.scan_pdf(1))
    page = doc[0]
    page.add_text_annot((500, 700), "Note du lecteur")
    box = pymupdf.Widget()
    box.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
    box.field_name = "vu"
    box.rect = pymupdf.Rect(500, 780, 515, 795)
    page.add_widget(box)
    data = doc.tobytes(garbage=3)
    doc.close()
    return data


CORPUS = {
    "fonts": F.fonts_pdf, "type3": F.type3_pdf, "turned_texts": F.turned_texts_pdf,
    "turned_page": F.turned_page_pdf, "form": F.form_pdf, "no_copy": F.no_copy_pdf,
    "words": lambda: F.words_pdf(300), "images": F.images_pdf, "bleeding_inline": F.bleeding_inline_pdf,
    **{f"table_{kind}": (lambda kind=kind: F.table_pdf(kind)) for kind in F.TABLES},
    "scan": lambda: F.scan_pdf(1), "scan_e05": e05_pdfs.gray_png_pdf, "texte": _with_texte,
    "scan_annotated": _scan_with_annotations,
}


def _call(server, method: str, path: str, body: dict | None = None) -> tuple[int, bytes]:
    data = None if body is None else json.dumps(body).encode()
    headers = {**server.headers(), **({"Content-Type": "application/json"} if body is not None else {})}
    req = urllib.request.Request(server.url + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


@pytest.mark.parametrize("name", list(CORPUS))
def test_no_route_of_the_selection_changes_the_open_pdf(name, make_server, tmp_path, monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is not None:
        monkeypatch.setenv(ocr.ENV, str(folder))  # the scans are read by the OCR when it is there
    server = make_server()
    document.close()
    document.open_bytes(CORPUS[name](), name=f"{name}.pdf")
    if name == "texte":
        textlayer.add({"page": 0, "x": 72, "y": 520, "text": "Ajouté par Texte", "font": "helv", "size": 18,
                       "color": "#c81e1e"})
    info = document.info()
    rev, modified = info["revision"], document.is_modified()
    with document.locked() as doc:
        count = doc.page_count

    # the images and the tables are listed by the measured calls themselves: no route runs
    # before its own comparison
    queue: list[tuple[str, str, dict | None]] = [("GET", f"/api/selection/scans?rev={rev}", None)]
    for n in range(count):
        queue += [("GET", f"/api/selection/read/{n}?rev={rev}", None),
                  ("GET", f"/api/selection/page/{n}?rev={rev}", None),
                  ("GET", f"/api/selection/tables/{n}?rev={rev}", None)]
    queue.append(("GET", f"/api/selection/text?rev={rev}", None))
    changes, done = [], []
    while queue:
        method, path, body = queue.pop(0)
        before = _state_of_open_document()
        status, reply = _call(server, method, path, body)
        after = _state_of_open_document()
        done.append((path.split("?")[0], status))
        changed = sorted(x for x in set(before) | set(after) if before.get(x) != after.get(x))
        if changed:
            changes.append(f"{method} {path} ({status}): objects {changed}")
        if status != 200:
            continue
        if path.startswith("/api/selection/page/"):
            got = json.loads(reply)
            n = got["page"]
            for i in range(1, len(got["images"]) + 1):
                queue += [("GET", f"/api/selection/image/{n}/{i}.png?rev={rev}", None),
                          ("GET", f"/api/selection/image/{n}/{i}/file?rev={rev}", None),
                          ("POST", "/api/selection/save-image",
                           {"page": n, "index": i, "path": str(tmp_path / f"i{n}_{i}.png"), "revision": rev})]
        elif path.startswith("/api/selection/tables/"):
            got = json.loads(reply)
            n = got["page"]
            for i in range(1, len(got["tables"]) + 1):
                queue += [("GET", f"/api/selection/table/{n}/{i}.csv?rev={rev}", None),
                          ("POST", "/api/selection/save-table",
                           {"page": n, "index": i, "path": str(tmp_path / f"t{n}_{i}.csv"), "revision": rev})]
    # every route answered but the reading of a page that is no scan, or of a scan without the OCR
    assert all(s == 200 for p, s in done if "/read/" not in p), done
    if folder is not None and name.startswith("scan"):
        assert ("/api/selection/read/0", 200) in done  # the scan was read by the OCR
    assert document.info()["revision"] == rev and document.is_modified() == modified
    assert not changes, "routes that changed the open PDF:\n" + "\n".join(changes)
