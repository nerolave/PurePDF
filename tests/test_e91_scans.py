"""Step 91: the tables of a scan or a photo. Made up tables only, drawn then turned into pictures."""

from __future__ import annotations

import hashlib
import io
import re
import threading
import time
import zipfile

import pymupdf
import pytest

from app.engine import document, grille, ocr, partage, selection, tableaux
from app.engine.document import DocumentError
from fixtures import e05_pdfs
from fixtures import e74_pdfs as F
from fixtures.e91_pdfs import HEAD, ROWS, XS, draw, hand, picture, scan

@pytest.fixture
def tessdata(monkeypatch):
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    return str(folder)


def _texts(table):
    return [[c and c["text"].replace("\xa0", " ") for c in row] for row in table["rows"]]


def _tables(data: bytes) -> list:
    document.open_bytes(data, "scan.pdf")
    selection.read_scan(0)
    return selection.tables(0)["tables"]


def test_the_ruled_table_of_a_scan_without_its_neighbours(tessdata):
    def sheet(page):
        bottom = draw(page)
        page.insert_text((XS[0], bottom + 14), "Le texte qui suit le tableau reste un paragraphe de la page.", fontsize=11)

    (table,) = _tables(scan(picture(sheet)))
    assert _texts(table) == [HEAD, *ROWS]


def test_the_merged_cells_of_a_scan(tessdata):
    def sheet(page):
        page.draw_rect((XS[0], 174, XS[-1], 200), width=0.8)
        page.insert_text((XS[0] + 6, 191), "Portefeuille de la semaine", fontsize=11)
        draw(page)

    (table,) = _tables(scan(picture(sheet)))
    first = table["rows"][0]
    assert (first[0]["text"], first[0]["cs"]) == ("Portefeuille de la semaine", 4) and first[1:] == [None] * 3
    assert _texts(table)[1:] == [HEAD, *ROWS]


def test_white_letters_on_a_dark_header(tessdata):
    (table,) = _tables(scan(picture(lambda page: draw(page, dark=True))))
    assert _texts(table) == [HEAD, *ROWS]


def test_a_table_without_lines_in_a_scan(tessdata):
    tables = _tables(scan(picture(lambda page: draw(page, lines=False))))
    assert len(tables) == 1 and _texts(tables[0])[-4:] == ROWS


@pytest.mark.parametrize("turn", [90, 180, 270])
def test_a_scan_lying_or_upside_down(tessdata, turn):
    data = scan(picture(draw), turn)
    (table,) = _tables(data)
    assert _texts(table) == [HEAD, *ROWS]
    box = pymupdf.Rect(table["bbox"])
    with document.locked() as doc:
        whole = doc[0].rect
    # where the table is seen on the page as it lies: 200 to 330 points from the top of the sheet
    from_top = {90: box.x0, 180: whole.height - box.y1, 270: whole.width - box.x1}[turn]
    if turn != 180 and abs(from_top - 200) > 8:  # the way insert_image turns
        from_top = whole.width - box.x1 if turn == 90 else box.x0
    assert whole.contains(box) and abs(from_top - 200) < 8 and (box.height > box.width) == (turn != 180)


def test_a_scan_a_little_tilted(tessdata):
    def sheet(page):
        with pymupdf.open() as doc:
            draw(doc.new_page(width=595, height=842))
            page.insert_image(page.rect, pixmap=_tilted(doc[0], 3))

    (table,) = _tables(scan(picture(sheet)))
    assert _texts(table) == [HEAD, *ROWS]


def _tilted(page, angle):
    import cv2

    gray = grille._array(page.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY))
    h, w = gray.shape
    turned = cv2.warpAffine(gray, cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1), (w, h), borderValue=255)
    return grille._pixmap(turned)


def test_the_photo_of_a_sheet_on_a_dark_table(tessdata):
    import cv2
    import numpy as np

    sheet = grille._array(picture(draw))
    h, w = sheet.shape
    corners = np.float32([[180, 150], [w + 60, 210], [w + 130, h + 90], [110, h + 40]])
    way = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), corners)
    photo = cv2.warpPerspective(sheet, way, (w + 300, h + 260), borderValue=70)
    got = grille.read(grille._pixmap(photo), tessdata)
    (table,) = got["tables"]
    assert _texts(table) == [HEAD, *ROWS]
    assert table["bbox"][0] > 200 and table["bbox"][2] < w + 100  # in the photo, not in the sheet put flat


def test_a_writing_that_is_not_read_gives_empty_cells_that_say_it(tessdata):
    document.open_bytes(scan(picture(hand)), "scan.pdf")
    selection.read_scan(0)
    (table,) = selection.tables(0)["tables"]
    cells = [c for row in table["rows"] for c in row if c]
    assert len(cells) == 20 and not any(c["text"] for c in cells)
    assert sum(bool(c.get("unread")) for c in cells) >= 18
    assert tableaux.is_table(table["rows"])  # its icon is shown, the copy says it


def test_a_scan_whose_text_was_recognised_keeps_its_grid(tessdata):
    """The words of the hidden layer go in the cells of the table drawn in the image."""
    with pymupdf.open("pdf", scan(picture(draw))) as doc:
        page = doc[0]
        for n, row in enumerate([HEAD, *ROWS]):
            for x, text in zip(XS, row):
                page.insert_text((x + 6, 200 + 26 * n + 17), text, fontsize=11, render_mode=3)
        data = doc.tobytes()
    document.open_bytes(data, "scan.pdf")
    (table,) = selection.tables(0)["tables"]
    assert _texts(table) == [HEAD, *ROWS]


def test_the_document_is_left_as_it_is(tessdata):
    document.open_bytes(scan(picture(draw), 90), "scan.pdf")

    def state():
        with document.locked() as doc:
            return hashlib.sha256(doc.tobytes(no_new_id=True)).hexdigest(), document._s.revision, document.is_modified()

    before = state()
    selection.read_scan(0)
    tableaux.whole(0, selection.tables(0)["tables"][0]["index"])
    assert state() == before


def test_a_colour_picture_reads_as_a_grey_one(tessdata):
    with pymupdf.open() as doc:
        draw(doc.new_page(width=595, height=842))
        pix = doc[0].get_pixmap(dpi=200, alpha=True)
    assert grille._array(pix).shape == (pix.height, pix.width)


# ---- the workbook ---------------------------------------------------------------------------

def test_the_scan_goes_to_excel_with_its_numbers(tessdata, tmp_path):
    target = tmp_path / "book.xlsx"
    document.open_bytes(scan(picture(draw)), "scan.pdf")
    out = partage._workbook(str(target), [0], document._s.revision)
    assert out == {"tables": 1, "unread": 0, "failed": 0, "empty": 0, "illegible": 0}
    with zipfile.ZipFile(io.BytesIO(target.read_bytes())) as book:
        sheet = book.read("xl/worksheets/sheet1.xml").decode()
    assert re.search(r"<v>1250(\.0+)?</v>", sheet) and re.search(r"<v>77\.25</v>", sheet)


def test_a_table_written_by_hand_is_told_and_not_sent(tessdata, tmp_path):
    document.open_bytes(scan(picture(hand)), "scan.pdf")
    with pytest.raises(DocumentError) as error:
        partage._workbook(str(tmp_path / "book.xlsx"), [0], document._s.revision)
    assert error.value.code == "share_no_table" and error.value.extra["empty"] == 1


# ---- the long reading -----------------------------------------------------------------------

def test_the_reading_of_a_long_table_says_its_page_and_stops_at_once(tessdata):
    document.open_bytes(F.scan(pages=4), "scan.pdf")
    selection.read_scan(0)
    index = selection.tables(0)["tables"][0]["index"]
    out: list = []

    def work():
        try:
            out.append(tableaux.whole_asked(0, index))
        except DocumentError as error:
            out.append(error)

    thread = threading.Thread(target=work)
    thread.start()
    limit = time.monotonic() + 30
    while tableaux.progress()["page"] in (None, 0) and time.monotonic() < limit:
        time.sleep(0.05)
    assert tableaux.progress()["page"] in (1, 2, 3)
    time.sleep(0.5)  # a child is reading
    asked = time.monotonic()
    tableaux.stop()
    thread.join(20)
    assert time.monotonic() - asked < 3
    assert isinstance(out[0], DocumentError) and out[0].code == "tables_stopped" and out[0].status == 409
    assert tableaux.progress() == {"page": None}
    assert len(tableaux.whole(0, index)["pieces"]) == 4  # nothing broken: read on a new demand
