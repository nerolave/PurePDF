"""Step 33, the engine and the routes of the tool « Sélectionner » (app.engine.selection).

The corpus of tests/fixtures/e33_pdfs.py covers each kind of recette 33: the text of each page
is compared with the one PyMuPDF reads in the same file (point 6), the tables with the rows of
the table drawn (T1 to T4), the images with the image put in the file (points 8 to 10). The
measure of point 12 (a layer of 2 000 words, target 300 ms, median of 7) is here too; it asserts
under 1 s only, a guard against a gross regression on a loaded machine (human, 2026-11-26).
"""

from __future__ import annotations

import json
import statistics
import time
import urllib.error
import urllib.request

import pymupdf
import pytest

from app.engine import document, ocr, selection, textlayer
from app.engine.document import DocumentError
from fixtures import e05_pdfs
from fixtures import e33_pdfs as F


def _open(data: bytes, name: str = "corpus.pdf") -> None:
    document.close()
    document.open_bytes(data, name=name)


def _lines_of_layer(reply: dict) -> list[str]:
    lines: dict[int, list[str]] = {}
    for w in reply["words"]:
        lines.setdefault(w[6], []).append(w[5])
    return [" ".join(words) for _, words in sorted(lines.items())]


def _pymupdf_lines(data: bytes, n: int) -> list[str]:
    with pymupdf.open("pdf", data) as doc:
        text = doc[n].get_text("text", flags=selection.FLAGS)
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


# ---- text ---------------------------------------------------------------------------------

@pytest.mark.parametrize("builder", ["fonts_pdf", "type3_pdf", "turned_texts_pdf", "turned_page_pdf",
                                     "form_pdf", "no_copy_pdf"])
def test_the_layer_holds_the_text_pymupdf_reads(builder):
    data = getattr(F, builder)()
    _open(data)
    with document.locked() as doc:
        count = doc.page_count
    for n in range(count):
        assert _lines_of_layer(selection.layer(n)) == _pymupdf_lines(data, n), (builder, n)


def test_ligatures_and_accents_are_letters():
    _open(F.fonts_pdf())
    text = " ".join(_lines_of_layer(selection.layer(0)))
    assert "ﬁ" not in text and "fi" in text
    assert "réglée" in text and "Écrit" in text


def test_type3_fonts_without_unicode_give_their_glyph_names_or_nothing_broken():
    _open(F.type3_pdf())
    lines = _lines_of_layer(selection.layer(0))
    assert "ABC" in " ".join(lines)
    assert all("�" not in line for line in lines if "ABC" in line)


def test_words_are_placed_on_the_displayed_page():
    """A word of a page turned by /Rotate 90 lies in the displayed (turned) page, going down."""
    _open(F.turned_page_pdf())
    reply = selection.layer(0)
    assert (reply["width"], reply["height"]) == (842, 595)
    x, y, w, h, angle = reply["words"][0][:5]
    assert angle == 90
    assert 0 <= x <= 842 and 0 <= y <= 595
    straight = selection.layer(1)
    assert straight["words"][0][4] == 0
    assert (straight["width"], straight["height"]) == (595, 842)


def test_a_text_of_texte_is_in_the_layer_and_marked():
    _open(F.fonts_pdf())
    textlayer.add({"page": 0, "x": 72, "y": 520, "text": "Ajouté par Texte", "font": "helv", "size": 18,
                   "color": "#c81e1e"})
    reply = selection.layer(0)
    added = [w for w in reply["words"] if w[5] in ("Ajouté", "par", "Texte")]
    assert [w[5] for w in added] == ["Ajouté", "par", "Texte"]
    assert all(len(w) > 7 and w[7] == 1 for w in added)
    assert all(len(w) == 7 for w in reply["words"] if w not in added)


def test_the_ocr_of_a_scan_is_copied(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    _open(e05_pdfs.gray_png_pdf())
    assert selection.layer(0)["words"] == []
    ocr.recognise()
    lines = _lines_of_layer(selection.layer(0))
    for expected in e05_pdfs.FRENCH:
        assert expected in lines


def test_the_whole_document_text_separates_pages_by_an_empty_line():
    data = F.turned_page_pdf()
    _open(data)
    text = selection.document_text()["text"]
    assert text.split("\n\n") == ["\n".join(_pymupdf_lines(data, 0)), "\n".join(_pymupdf_lines(data, 1))]


def test_a_document_that_forbids_copying_is_read():
    data = F.no_copy_pdf()
    with pymupdf.open("pdf", data) as doc:
        assert doc.needs_pass == 0 and not doc.permissions & pymupdf.PDF_PERM_COPY
    _open(data)
    assert _lines_of_layer(selection.layer(0)) == ["Copie interdite mais permise ici"]
    png, ext = selection.image(0, 1)
    assert ext == ".png" and pymupdf.Pixmap(png).width == 60


def test_a_stale_revision_or_a_bad_page_is_a_coded_error():
    _open(F.fonts_pdf())
    with pytest.raises(DocumentError) as e:
        selection.layer(0, 5)
    assert e.value.code == "stale_revision"
    with pytest.raises(DocumentError) as e:
        selection.layer(9)
    assert e.value.code == "no_such_page"
    with pytest.raises(DocumentError) as e:
        selection.layer("x")
    assert e.value.code == "invalid_input"


# ---- tables -------------------------------------------------------------------------------

def _texts(rows: list) -> list:
    return [[None if c is None else c["text"] for c in row] for row in rows]


@pytest.mark.parametrize("kind", list(F.TABLES))
def test_tables_are_found_with_their_rows_and_columns(kind):
    _open(F.table_pdf(kind))
    for n, rows in F.TABLES[kind].items():
        found = selection.tables(n)["tables"]
        assert len(found) == 1, (kind, n)
        assert _texts(found[0]["rows"]) == rows, (kind, n)


def test_a_merged_cell_spans_its_places():
    _open(F.table_pdf("merged"))
    first = selection.tables(0)["tables"][0]["rows"][0]
    assert (first[1]["cs"], first[1]["rs"]) == (2, 1) and first[2] is None


def test_the_csv_is_utf8_with_bom_and_semicolons():
    _open(F.table_pdf("empty"))
    data = selection.table_csv(0, 1)
    assert data.startswith(b"\xef\xbb\xbf")
    assert data[3:].decode("utf-8").split("\r\n")[:3] == ["Produit;Prix;Remarque", "Pomme;;bio", "Poire;2,50;"]
    _open(F.table_pdf("wrapped"))
    assert '"Rue des\nLilas"' in selection.table_csv(0, 1)[3:].decode("utf-8")


def test_a_paragraph_out_of_the_table_is_not_in_it():
    _open(F.table_pdf("lined"))
    table = selection.tables(0)["tables"][0]
    assert table["bbox"][3] < 300  # the paragraph lies at y = 400


# ---- images -------------------------------------------------------------------------------

def _pix(data: bytes) -> pymupdf.Pixmap:
    return pymupdf.Pixmap(data)


def test_every_image_is_copied_at_its_resolution():
    _open(F.images_pdf())
    page1 = selection.layer(0)["images"]
    assert [(im["width"], im["height"]) for im in page1] == [(80, 60), (64, 48), (50, 40), (4, 2)]
    sizes = []
    for im in page1:
        png, ext = selection.image(0, im["index"])
        assert ext == ".png" and png.startswith(b"\x89PNG")
        pix = _pix(png)
        sizes.append((pix.width, pix.height, pix.n, pix.alpha))
    assert sizes[0] == (80, 60, 3, 0)  # JPEG
    assert sizes[1] == (64, 48, 4, 1)  # PNG with its transparency
    assert sizes[2] == (50, 40, 3, 0)  # CMYK turned into RGB
    assert sizes[3][:2] == (4, 2)  # inline image, no xref
    assert page1[3]["xref"] == 0


def test_images_of_a_form_xobject_stacked_and_scanned():
    _open(F.images_pdf())
    form = selection.layer(1)["images"]
    assert len(form) == 1 and _pix(selection.image(1, 1)[0]).width == 40
    stacked = selection.layer(2)["images"]
    assert [(im["width"], im["height"]) for im in stacked] == [(70, 70), (30, 30)]  # under, then over
    scan = selection.layer(3)["images"]
    assert _pix(selection.image(3, 1)[0]).width == 625 and scan[0]["width"] == 625


def test_an_image_without_data_to_read_is_rendered_at_300_dpi_in_its_frame():
    """Point 9: an inline image bleeding off the page has no object number (extract_image cannot
    take it) and no image block, so its data cannot be read: it is copied as the page draws it,
    at 300 dpi in the part of its frame inside the page."""
    _open(F.bleeding_inline_pdf())
    images = selection.layer(0)["images"]
    assert len(images) == 1 and images[0]["xref"] == 0
    assert images[0]["bbox"] == list(map(float, F.BLEED_SHOWN))
    with document.locked() as doc:  # precondition: no image block for it, its data are not read
        blocks = doc[0].get_text("dict", flags=pymupdf.TEXT_PRESERVE_IMAGES)["blocks"]
        assert not [b for b in blocks if b["type"] == 1]
    png, ext = selection.image(0, 1)
    pix = _pix(png)
    x0, y0, x1, y1 = F.BLEED_SHOWN
    want = ((x1 - x0) * selection.RENDER_DPI / 72, (y1 - y0) * selection.RENDER_DPI / 72)
    assert ext == ".png" and abs(pix.width - want[0]) <= 2 and abs(pix.height - want[1]) <= 2, (
        pix.width, pix.height, want)
    # its content is the image as drawn: red over the top 42 points, blue below, nothing else
    top = pix.pixel(pix.width // 2, round(pix.height * 15 / 142))[:3]
    low = pix.pixel(pix.width // 2, round(pix.height * 100 / 142))[:3]
    assert all(abs(a - b) <= 30 for a, b in zip(top, (255, 0, 0))), top
    assert all(abs(a - b) <= 30 for a, b in zip(low, (0, 0, 255))), low


def test_the_original_format_is_kept_for_a_jpeg_only():
    _open(F.images_pdf())
    images = selection.layer(0)["images"]
    assert [im["ext"] for im in images] == [".jpg", ".png", ".png", ".png"]
    data, ext = selection.image(0, 1, original=True)
    assert ext == ".jpg" and data.startswith(b"\xff\xd8")


def test_saving_an_image_or_a_table_writes_through_a_temporary_file(tmp_path, monkeypatch):
    _open(F.images_pdf(), name="photos.pdf")
    replaced = []
    real = __import__("os").replace

    def spy(src, dst):
        replaced.append((str(src), str(dst)))
        return real(src, dst)

    monkeypatch.setattr("os.replace", spy)
    target = tmp_path / "photo"
    reply = selection.save_image(0, 1, str(target), None)
    assert reply["path"].endswith("photo.jpg")
    assert (tmp_path / "photo.jpg").read_bytes().startswith(b"\xff\xd8")
    assert replaced and replaced[-1][1].endswith("photo.jpg") and replaced[-1][0] != replaced[-1][1]
    reply = selection.save_image(0, 2, str(tmp_path / "logo.png"), None)
    assert _pix((tmp_path / "logo.png").read_bytes()).alpha
    _open(F.table_pdf("lined"))
    reply = selection.save_table(0, 1, str(tmp_path / "t"), None)
    assert reply["path"].endswith("t.csv")
    assert (tmp_path / "t.csv").read_bytes().startswith(b"\xef\xbb\xbfNom;")
    assert not [p for p in tmp_path.iterdir() if p.suffix not in (".jpg", ".png", ".csv")]


def test_a_bad_index_or_path_is_a_coded_error(tmp_path):
    _open(F.images_pdf())
    with pytest.raises(DocumentError):
        selection.image(0, 9)
    with pytest.raises(DocumentError):
        selection.save_image(0, 1, "relative.jpg", None)
    with pytest.raises(DocumentError):
        selection.save_table(0, 1, str(tmp_path / "x.csv"), None)  # no table on this page


# ---- routes -------------------------------------------------------------------------------

def _get(server, path: str):
    req = urllib.request.Request(server.url + path, headers=server.headers())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read()


def _post(server, path: str, body: dict):
    req = urllib.request.Request(server.url + path, data=json.dumps(body).encode(), method="POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


def test_routes_read_and_write(make_server, tmp_path):
    server = make_server()
    _open(F.images_pdf(), name="photos.pdf")
    rev = document.info()["revision"]
    status, kind, body = _get(server, f"/api/selection/page/0?rev={rev}")
    assert status == 200 and json.loads(body)["name"] == "photos"
    status, kind, body = _get(server, f"/api/selection/image/0/2.png?rev={rev}")
    assert status == 200 and kind == "image/png" and _pix(body).alpha
    status, kind, body = _get(server, f"/api/selection/image/0/1/file?rev={rev}")
    assert status == 200 and kind == "image/jpeg"
    status, kind, body = _get(server, f"/api/selection/page/0?rev={rev + 1}")
    assert status == 409 and json.loads(body)["error"] == "stale_revision"
    status, reply = _post(server, "/api/selection/save-image",
                          {"page": 0, "index": 3, "path": str(tmp_path / "cmjn.png"), "revision": rev})
    assert status == 200 and _pix((tmp_path / "cmjn.png").read_bytes()).n == 3
    status, reply = _post(server, "/api/selection/save-image", ["not", "an", "object"])
    assert status == 400
    assert document.info()["revision"] == rev  # nothing changed the document
    _open(F.table_pdf("merged"))
    rev = document.info()["revision"]
    status, kind, body = _get(server, f"/api/selection/tables/0?rev={rev}")
    assert status == 200 and _texts(json.loads(body)["tables"][0]["rows"]) == F.MERGED
    status, kind, body = _get(server, f"/api/selection/table/0/1.csv?rev={rev}")
    assert status == 200 and body.startswith(b"\xef\xbb\xbfTitre;Fusion large;")
    status, kind, body = _get(server, f"/api/selection/text?rev={rev}")
    assert "Fusion large" in json.loads(body)["text"]


def test_a_route_without_token_is_refused(make_server):
    server = make_server()
    _open(F.fonts_pdf())
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(server.url + "/api/selection/page/0", timeout=10)
    assert e.value.code in (401, 403)


# ---- measure of point 12 ------------------------------------------------------------------

def test_a_layer_of_2000_words_is_ready_in_under_300_ms(make_server):
    server = make_server()
    _open(F.words_pdf(2000))
    engine, route = [], []
    for _ in range(7):
        start = time.perf_counter()
        reply = selection.layer(0)
        engine.append(time.perf_counter() - start)
        start = time.perf_counter()
        status, _, body = _get(server, "/api/selection/page/0")
        route.append(time.perf_counter() - start)
        assert status == 200
    assert len(reply["words"]) == 2000
    # target 300 ms (point 12); asserted under 1 s, the machine often runs other suites at once
    assert statistics.median(engine) < 1.0, ("target 0.3 s", engine)
    assert statistics.median(route) < 1.0, ("target 0.3 s", route)


# ---- a scan read by the OCR for the selection only (recette 6 bis) ------------------------

def test_a_scan_is_read_for_the_selection_without_changing_the_document(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/ (as the tests of step 05)")
    monkeypatch.setenv(ocr.ENV, str(folder))
    _open(F.scan_pdf(2), name="scan.pdf")
    before = document.info()
    assert selection.scans()["pages"] == [0, 1]
    first = selection.layer(0)
    assert first["scan"] == "pending" and first["words"] == []
    read = selection.read_scan(0)
    assert read["scan"] == "read"
    lines = _lines_of_layer(read)
    for line in F.SCAN_PARAGRAPH:
        assert line in lines
    found = selection.tables(0)["tables"]
    assert len(found) == 1 and _texts(found[0]["rows"]) == F.SCAN_TABLE
    assert selection.table_csv(0, 1)[3:].decode("utf-8").startswith("Nom;Ville;Total\r\n")
    assert selection.scans()["pages"] == [1]
    assert selection.document_text()["pending"] == [1]
    after = document.info()
    assert (after["revision"], after["modified"], after["can_undo"]) == (
        before["revision"], before["modified"], before["can_undo"])
    with document.locked() as doc:
        assert doc[0].get_text().strip() == ""  # nothing written in the open document


def test_without_the_languages_a_scan_is_not_pending(monkeypatch, tmp_path):
    monkeypatch.setenv(ocr.ENV, str(tmp_path))
    _open(F.scan_pdf(1))
    assert selection.layer(0)["scan"] is None
    assert selection.scans() == {"revision": document.info()["revision"], "available": False, "pages": []}
    with pytest.raises(DocumentError) as e:
        selection.read_scan(0)
    assert e.value.code == "ocr_unavailable"


CHILD_SCRIPT = r'''
import os, sys
sys.path[:0] = [sys.argv[1], os.path.join(sys.argv[1], "tests")]
from app.engine import document, ocr, selection
from fixtures import e33_pdfs as F

if __name__ == "__main__":
    os.environ[ocr.ENV] = sys.argv[2]
    document.open_bytes(F.scan_pdf(1), name="scan.pdf")
    selection.read_scan(0)
    import pymupdf
    blank = pymupdf.open()
    blank.new_page()
    selection._apart("tables", selection._child_tables, blank.tobytes())  # the child of the tables too
    assert set(selection._pools) == {"read", "tables"}
    with open(sys.argv[3], "w") as f:
        f.write(" ".join(str(p.pid) for pool in selection._pools.values() for p in pool._processes.values()))
    os._exit(0)  # the server ends at once, as a server ended by force
'''


def test_the_child_of_the_reading_ends_with_its_server(tmp_path):
    """A server ended by force (step 31) leaves no child of the reading behind."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    import psutil

    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/ (as the tests of step 05)")
    script = tmp_path / "server.py"
    script.write_text(CHILD_SCRIPT, encoding="utf-8")
    root = str(Path(__file__).resolve().parents[1])
    pid_file = tmp_path / "pids.txt"
    # the child gets the path of this process: under the Python of the machine, conftest.py
    # put the site-packages of the .venv in sys.path, which a child would not inherit
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    # no pipe: a child left behind would hold it open and hang the test instead of failing it
    subprocess.run([sys.executable, str(script), root, str(folder), str(pid_file)], timeout=120, env=env,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pids = [int(p) for p in pid_file.read_text().split()]
    assert pids
    end = time.monotonic() + 15
    while any(psutil.pid_exists(p) for p in pids) and time.monotonic() < end:
        time.sleep(0.2)
    left = [p for p in pids if psutil.pid_exists(p)]
    for p in left:  # never leave one on the PC, even when the test fails
        psutil.Process(p).kill()
    assert not left, f"children of the reading still alive after their server: {left}"
