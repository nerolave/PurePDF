"""Step 74, the engine of the tables (app.engine.tableaux): recette 74, points 4 to 8."""

from __future__ import annotations

import hashlib
import io
import zipfile

import pymupdf
import pytest
from lxml import etree

from app.engine import document, ocr, pages, selection, tableaux
from app.engine.document import DocumentError
from fixtures import e05_pdfs
from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _open(data: bytes, name: str = "stock.pdf") -> None:
    document.close()
    document.open_bytes(data, name=name)


def _texts(rows: list) -> list:
    return [[None if c is None else c["text"] for c in row] for row in rows]


@pytest.fixture
def with_ocr(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))


# ---- point 5: a table over several pages ----------------------------------------------------

@pytest.mark.parametrize("options", [
    {}, {"repeat": False}, {"lines": False}, {"lines": False, "repeat": False}, {"furniture": False},
    {"bold_head": True}, {"bold_head": True, "repeat": False}, {"rotation": 90}], ids=str)
def test_a_table_over_three_pages_is_one(options):
    _open(F.long_table(3, **options))
    for page in range(3):
        got = tableaux.whole(page, 1)
        assert _texts(got["rows"]) == F.long_rows(3)
        assert [p["page"] for p in got["pieces"]] == [0, 1, 2]
    assert tableaux.link(0)["next"] == {"index": 1, "page": 1, "to": 1}
    assert tableaux.link(2)["next"] is None


@pytest.mark.parametrize("kind", ["titled", "header", "columns", "text"])
def test_two_tables_that_differ_stay_two(kind):
    _open(F.two_tables(kind))
    assert tableaux.link(0)["next"] is None
    assert len(tableaux.whole(0, 1)["rows"]) == 7
    assert [p["page"] for p in tableaux.whole(1, 1)["pieces"]] == [1]


def test_a_row_of_figures_met_twice_is_kept():
    """Only a header is kept once: the same row of figures at the top of two pages stays."""
    doc = pymupdf.open()
    rows = [["A1", "Vis", "5", "2,50"], ["A2", "Crampon", "15", "5,50"]]
    for _ in range(2):
        F.draw(F.new_page(doc), rows, 72)
    _open(F.done(doc))
    assert _texts(tableaux.whole(0, 1)["rows"]) == rows + rows


def test_a_header_of_two_rows_is_kept_once():
    def page_of(doc, rows):
        page = F.new_page(doc)
        for x0, x1, text in ((72, 182, "Article"), (182, 502, "Mouvements")):
            page.draw_rect(pymupdf.Rect(x0, 72, x1, 94), width=0.8)
            F.write(page, x0 + 6, 87, text)
        F.draw(page, [["Code", "Nom", "Entrées", "Sorties"]] + rows, 94)

    doc = pymupdf.open()
    page_of(doc, F.goods(0, 4))
    page_of(doc, F.goods(4, 4))
    _open(F.done(doc))
    got = _texts(tableaux.whole(1, 1)["rows"])
    assert got == [["Article", "Mouvements", None, None], ["Code", "Nom", "Entrées", "Sorties"]] + F.goods(0, 8)


def test_the_pages_of_a_scanned_table_are_read_for_the_copy(with_ocr):
    """The pages are scans nobody has shown: ``link`` says pending, ``whole`` reads them."""
    _open(F.scan(pages=2))
    assert tableaux.link(0) == {"revision": document._s.revision, "page": 0, "next": None, "pending": True}
    selection.read_scan(0)
    assert _texts(tableaux.whole(0, 1)["rows"]) == [F.HEAD] + F.goods(0, 8) * 2


def test_an_operation_on_the_document_is_followed():
    _open(F.long_table(3))
    assert len(tableaux.whole(0, 1)["pieces"]) == 3
    old = document._s.revision
    pages.delete([1])
    with pytest.raises(DocumentError) as e:
        tableaux.whole(0, 1, old)
    assert e.value.code == "stale_revision"
    assert len(tableaux.whole(0, 1)["pieces"]) == 2


def test_nothing_is_written_in_the_document(with_ocr):
    data = F.picture_in_text()
    _open(data)

    def state():
        with document.locked() as doc:
            return hashlib.sha256(doc.tobytes(no_new_id=True)).hexdigest(), document._s.revision

    before = state()
    tableaux.read_pictures(0)
    tableaux.whole(0, 1)
    assert state() == before


# ---- point 6: a table in a picture ----------------------------------------------------------

@pytest.mark.parametrize("lines", [True, False])
@pytest.mark.parametrize("rotation", [0, 90])
def test_a_picture_of_a_table_in_a_page_of_text_is_a_table(with_ocr, lines, rotation):
    _open(F.picture_in_text(lines=lines, rotation=rotation))
    assert selection.tables(0)["tables"] == []
    found = tableaux.read_pictures(0)["tables"]
    assert len(found) == 1
    assert _texts(found[0]["rows"]) == [F.HEAD] + F.goods(0, 8)
    x0, y0, x1, y1 = found[0]["bbox"]
    assert 60 <= x0 <= 90 and 190 <= y0 <= 215 and x1 <= 515 and y1 <= 410
    # the other ways to it, by its index
    assert selection.tables(0)["tables"][0]["index"] == 1
    assert selection.table_csv(0, 1).decode("utf-8-sig").startswith("Référence;Désignation;")


def test_a_picture_is_read_once_whatever_changes_elsewhere(with_ocr, monkeypatch):
    doc = pymupdf.open("pdf", F.picture_in_text())
    F.write(F.new_page(doc), 72, 100, "Une autre page.")
    _open(F.done(doc))
    tableaux.read_pictures(0)
    asked = []
    real = selection._apart
    monkeypatch.setattr(selection, "_apart", lambda kind, *a: asked.append(kind) or real(kind, *a))
    pages.delete([1])
    assert len(tableaux.read_pictures(0)["tables"]) == 1
    assert "read" not in asked


def test_a_picture_without_a_table_gives_none(with_ocr):
    doc = pymupdf.open()
    page = F.new_page(doc)
    F.write(page, 72, 80, "Un paragraphe, puis une image de texte et une photo.")
    text = e05_pdfs._drawn(e05_pdfs.FRENCH)
    page.insert_image(pymupdf.Rect(72, 120, 372, 320), pixmap=text)
    page.insert_image(pymupdf.Rect(72, 400, 372, 600), pixmap=F33._pattern(300, 200))
    _open(F.done(doc))
    assert tableaux.read_pictures(0)["tables"] == []


def test_a_photo_is_not_given_to_the_ocr():
    import numpy as np

    noise = np.linspace(0, 255, 400 * 300).astype(np.uint8)
    doc = pymupdf.open()
    page = F.new_page(doc)
    page.insert_image(pymupdf.Rect(72, 100, 372, 325), pixmap=pymupdf.Pixmap(pymupdf.csGRAY, 400, 300, noise.tobytes(), 0))
    assert tableaux._child_regions(F.done(doc)) == []
    assert len(tableaux._child_regions(F.picture_in_text())) == 1


# ---- point 7: the bars of a scan ------------------------------------------------------------

@pytest.mark.parametrize("width", [0.5, 1.0, 2.0])
def test_a_scanned_table_with_lines_has_no_stray_bar(with_ocr, width):
    _open(F.scan(width=width))
    selection.read_scan(0)
    found = selection.tables(0)["tables"]
    assert len(found) == 1
    assert _texts(found[0]["rows"]) == [F.HEAD] + F.goods(0, 8)


def test_a_bar_of_a_text_stays():
    xs, ys = [0.0, 100.0, 200.0], [0.0, 20.0]
    words = [((2, 4, 30, 16), "A|B"), ((40, 4, 42, 16), "|"), ((80, 4, 99.5, 16), "fin|"), ((101, 4, 130, 16), "|Nom")]
    assert [w for _, w in selection._without_bars(words, xs, ys)] == ["A|B", "|", "fin", "Nom"]
    doc = pymupdf.open()
    F.draw(F.new_page(doc), [["Choix", "Sens"], ["oui | non", "a|b"]], cols=[72, 222, 372])
    _open(F.done(doc))
    assert _texts(tableaux.whole(0, 1)["rows"])[1] == ["oui | non", "a|b"]


@pytest.mark.parametrize("rotation", [90, 180, 270])
@pytest.mark.parametrize("cropped", [False, True])
def test_the_place_of_a_table_on_a_turned_page(rotation, cropped):
    """Point 1: the icon lies on the table as it is displayed, on a page turned by /Rotate too."""
    doc = pymupdf.open("pdf", F.long_table(1, rotation=rotation))
    if cropped:
        box = doc[0].mediabox
        doc[0].set_cropbox(pymupdf.Rect(30, 20, box.x1 - 10, box.y1 - 25))
    _open(F.done(doc))
    table = selection.tables(0)["tables"][0]
    with document.locked() as opened:
        page = opened[0]
        word = next(w for w in page.get_text("words") if w[4] == "Prix")
        seen = pymupdf.Rect(word[:4]) * page.rotation_matrix
    cell = pymupdf.Rect(table["cells"][0][3])
    assert cell.contains(seen.normalize())
    assert pymupdf.Rect(table["bbox"]).contains(cell)


# ---- point 8 ---------------------------------------------------------------------------------

def test_two_columns_of_prose_are_no_table():
    _open(F.prose())
    assert [t for t in selection.tables(0)["tables"] if tableaux.is_table(t["rows"])] == []


# ---- point 4: the files ----------------------------------------------------------------------

def _sheet(data: bytes):
    with zipfile.ZipFile(io.BytesIO(data)) as pack:
        assert pack.testzip() is None
        parts = {name: etree.fromstring(pack.read(name)) for name in pack.namelist()}
    return parts["xl/worksheets/sheet1.xml"], parts["xl/styles.xml"]


def _cells(sheet) -> dict:
    return {c.get("r"): "".join(c.itertext()) for c in sheet.findall(".//m:c", NS)}


def test_the_workbook_holds_every_page_and_its_figures():
    _open(F.long_table(3))
    sheet, styles = _sheet(tableaux.file_bytes(1, 1, "xlsx"))
    cells = _cells(sheet)
    assert len(sheet.findall(".//m:row", NS)) == 19
    assert [cells[x] for x in ("A1", "B1", "C1", "D1")] == F.HEAD
    assert (cells["A19"], cells["C19"], cells["D19"]) == ("A117", "175", "53.50")
    price = sheet.find(".//m:c[@r='D19']", NS)
    assert price.get("t") is None  # a number, shown with its two decimals
    style = styles.findall("./m:cellXfs/m:xf", NS)[int(price.get("s"))]
    codes = {f.get("numFmtId"): f.get("formatCode") for f in styles.findall(".//m:numFmt", NS)}
    assert codes[style.get("numFmtId")] == "0.00"


@pytest.mark.parametrize("text, value, code", [
    ("12", "12", "0"), ("-3,5", "-3.5", "0.0"), ("1 234,50", "1234.50", "#,##0.00"), ("0,07", "0.07", "0.00")])
def test_a_figure_is_a_number(text, value, code):
    assert tableaux._figure(text) == (value, code)


@pytest.mark.parametrize("text", ["007", "06 12 34 56 78", "12/05/2026", "1.234", "12 €", "", "1234567890123456",
                                  "=1+1", "A12", "1 23"])
def test_a_code_stays_a_text(text):
    assert tableaux._figure(text) is None


def test_merged_cells_lines_and_odd_characters_in_the_workbook():
    _open(F33.table_pdf("merged"))
    sheet, _ = _sheet(tableaux.file_bytes(0, 1, "xlsx"))
    assert [m.get("ref") for m in sheet.findall(".//m:mergeCell", NS)] == ["B1:C1"]
    rows = [[{"text": "a\x0b<b>&퟿", "cs": 1, "rs": 1}, {"text": "deux\nlignes", "cs": 1, "rs": 1}]]
    sheet, _ = _sheet(tableaux.xlsx(rows))
    assert _cells(sheet) == {"A1": "a<b>&퟿", "B1": "deux\nlignes"}


def test_saving_the_whole_table(tmp_path):
    _open(F.long_table(2))
    reply = tableaux.save(1, 1, "csv", str(tmp_path / "t"))
    assert reply["path"].endswith("t.csv")
    lines = (tmp_path / "t.csv").read_bytes().decode("utf-8-sig").split("\r\n")
    assert len(lines) == 14 and lines[0] == ";".join(F.HEAD) and lines[12].startswith("A111;")
    assert tableaux.save(0, 1, "xlsx", str(tmp_path / "t.xlsx"))["path"].endswith("t.xlsx")
    with pytest.raises(DocumentError) as e:
        tableaux.save(0, 1, "doc", str(tmp_path / "t.doc"))
    assert e.value.code == "invalid_input"
    with pytest.raises(DocumentError) as e:
        tableaux.whole(0, 9)
    assert e.value.code == "no_such_table"
