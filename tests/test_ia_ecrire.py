"""« Écrire dans le PDF » (``ia_ecrire``): the table read put in the hidden text of a scan, the picture unchanged."""

from __future__ import annotations

import copy
import http.client
import json
import time

import pymupdf
import pytest

from app.engine import document, ia_ecrire, ia_lecture, ocr, selection, structure, tableaux, textedit
from app.engine.document import DocumentError
from fixtures import e01_pdfs, e05_pdfs

ROWS = [["Salle", "Tarif", "Caution"], ["Polyvalente", "219 €", "430 €"], ["Maison du peuple", "330 €", "539 €"]]
X, Y, WIDE, HIGH = (60, 200, 290), (120, 150, 180), (120, 60, 60), 12
RECT = [50, 110, 400, 200]


def box(r: int, c: int) -> list[float]:
    return [X[c], Y[r], X[c] + WIDE[c], Y[r] + HIGH]


def quad(b) -> list[float]:
    return [b[0], b[1], b[2], b[1], b[2], b[3], b[0], b[3]]


PLACES = [[[quad(box(r, c))] for c in range(3)] for r in range(3)]


def scan(rotate: int = 0, hidden: bool = True, ink: str = "", ink_at=(60, 230)) -> bytes:
    """A page whose picture shows the table, with the hidden text of a bad recognition over it."""
    drawn = pymupdf.open()
    page = drawn.new_page(width=500, height=400)
    for r, row in enumerate(ROWS):
        for c, text in enumerate(row):
            page.insert_text((X[c], Y[r] + 10), text.replace("€", "EUR"), fontsize=11)
    page.insert_text((60, 80), "Tarifs des salles", fontsize=11)
    png = page.get_pixmap(dpi=100).tobytes("png")
    out = pymupdf.open()
    page = out.new_page(width=500, height=400)
    page.insert_image(page.rect, stream=png)
    if hidden:
        page.insert_text((60, 90), "Tarifs des salles", fontsize=11, render_mode=3)
        for r in range(3):
            page.insert_text((62, Y[r] + 10), f"Sa1le 21g ligne{r}", fontsize=11, render_mode=3)
        page.insert_text((60, 300), "Fait à Fosses", fontsize=11, render_mode=3)
    if ink:
        page.insert_text(ink_at, ink, fontsize=11)
    page.set_rotation(rotate)
    return out.tobytes()


def opened(data: bytes) -> None:
    document.open_bytes(data, name="scan.pdf", discard=True)


def revision() -> int:
    return document.info()["revision"]


def words() -> list[str]:
    return [w.text for w in textedit.page_words(document._require()[0])]


def pixels() -> bytes:
    return document._require()[0].get_pixmap(dpi=150).samples


def write(rows=ROWS, places=PLACES, rect=RECT, page=1):
    return ia_ecrire.write(page, rect, rows, places, revision())


def refused(code: str, *args, **named) -> None:
    before = document._require().tobytes(no_new_id=True), revision()
    with pytest.raises(DocumentError) as got:
        write(*args, **named)
    assert got.value.code == code
    assert (document._require().tobytes(no_new_id=True), revision()) == before


# ---- the writing ---------------------------------------------------------------------------------

def test_the_table_takes_the_place_of_the_text_of_the_recognition():
    opened(scan())
    before = pixels()
    assert write()["words"] == 15
    got = words()
    assert sorted(got) == sorted("Tarifs des salles Fait à Fosses".split() + " ".join(sum(ROWS, [])).split())
    assert pixels() == before
    where = {w.text: w.rect or None for w in textedit.page_words(document._require()[0])}
    assert set(where) >= {"219", "539"}
    page = document._require()[0]
    found = page.search_for("Polyvalente")[0]
    assert found.intersects(pymupdf.Rect(box(1, 0))) and not found.intersects(pymupdf.Rect(box(2, 0)))


def test_ctrl_z_gives_the_former_text_back():
    opened(scan())
    before = words()
    write()
    assert document.is_modified()
    document.undo()
    assert words() == before
    document.redo()
    assert "Polyvalente" in words()


@pytest.mark.parametrize("rotate", [90, 180, 270])
def test_on_a_turned_page_the_words_lie_where_they_are_seen(rotate):
    """``rect`` and ``places`` are those of the page as displayed."""
    opened(scan(rotate))
    page = document._require()[0]
    m = page.rotation_matrix
    places = [[[[v for k in (0, 2, 4, 6) for v in pymupdf.Point(q[k], q[k + 1]) * m] for q in cell] for cell in row] for row in PLACES]
    before = pixels()
    write(places=places, rect=list((pymupdf.Rect(RECT) * m).normalize()))
    assert pixels() == before
    page = document._require()[0]
    found = page.search_for("Polyvalente")[0]
    assert found.intersects(pymupdf.Rect(box(1, 0)))
    word = next(w for w in textedit.page_words(page) if w.text == "Polyvalente")
    assert (round(word.dir[0]), round(word.dir[1])) == (1, 0)


@pytest.mark.parametrize("turn", [90, 180, 270])
def test_a_table_lying_on_its_side_is_written_in_its_direction(turn):
    opened(scan())
    m = pymupdf.Matrix(1, 0, 0, 1, -225, -155) * pymupdf.Matrix(turn) * pymupdf.Matrix(1, 0, 0, 1, 250, 200)
    places = [[[[v for k in (0, 2, 4, 6) for v in pymupdf.Point(q[k], q[k + 1]) * m] for q in cell] for cell in row] for row in PLACES]
    write(places=places, rect=[10, 10, 490, 390])
    word = next(w for w in textedit.page_words(document._require()[0]) if w.text == "Polyvalente")
    assert (round(word.dir[0]), round(word.dir[1])) == {90: (0, 1), 180: (-1, 0), 270: (0, -1)}[turn]


# a scan never recognized: the rest of its page is read in the same operation

@pytest.fixture
def reader(monkeypatch):
    """The OCR, its words given: one over the table, two beside."""
    seen = [(pymupdf.Rect(62, 151, 110, 163), "Po1yva1ente"), (pymupdf.Rect(60, 300, 80, 312), "Fait"),
            (pymupdf.Rect(84, 300, 130, 312), "Fosses")]
    asked = []
    monkeypatch.setattr(ocr, "_tessdata", lambda: "folder")
    monkeypatch.setattr(ocr, "_ocr_words", lambda shot, folder: asked.append(folder) or list(seen))
    return asked


@pytest.mark.parametrize("ink", ["", "Page 9"])
def test_a_scan_never_recognized_is_read_with_its_table(reader, ink):
    """With the table alone in its text, « Chercher et masquer » would tell the page wholly read."""
    opened(scan(hidden=False, ink=ink, ink_at=(400, 380)))
    assert structure.find([], "Fosses")["unread_pages"] == [0]
    before = pixels()
    got = write()
    assert got["read"] and reader == ["folder"] and pixels() == before
    assert sorted(words()) == sorted([*" ".join(sum(ROWS, [])).split(), "Fait", "Fosses", *ink.split()])
    found = structure.find([], "Fosses")
    assert found["unread_pages"] == [] and len(found["occurrences"]) == 1
    document.undo()   # one operation for both
    assert words() == ink.split() and structure.find([], "Fosses")["unread_pages"] == [0]


def test_a_page_whose_letters_are_shapes_is_read_with_its_table(reader):
    """No picture, no text: « page non lue » before, and no name told absent after."""
    doc = pymupdf.open()
    page = doc.new_page(width=500, height=400)
    for r, row in enumerate(ROWS):
        for c, text in enumerate(row):
            page.insert_text((X[c], Y[r] + 10), text.replace("€", "EUR"), fontsize=11)
    page.insert_text((60, 310), "Fait Fosses", fontsize=11)
    svg = pymupdf.open("svg", page.get_svg_image(text_as_path=1).encode())
    opened(svg.convert_to_pdf())
    assert words() == [] and ocr._needs_ocr(document._require()[0]) == "no_image"
    assert structure.find([], "Fosses")["unread_pages"] == [0]
    assert write()["read"]
    found = structure.find([], "Fosses")
    assert found["unread_pages"] == [] and len(found["occurrences"]) == 1


@pytest.mark.parametrize("gap", [0.4, 1.0, 1.6])
def test_two_words_side_by_side_stay_two_words(gap, reader, monkeypatch):
    seen = [(pymupdf.Rect(60, 300, 95, 312), "Bernard"), (pymupdf.Rect(95 + gap, 300, 140, 312), "Martin")]
    monkeypatch.setattr(ocr, "_ocr_words", lambda shot, folder: list(seen))
    opened(scan(hidden=False))
    write()
    assert {"Bernard", "Martin"} <= set(words())


def test_a_soft_hyphen_read_beside_does_not_refuse_the_table(reader, monkeypatch):
    monkeypatch.setattr(ocr, "_ocr_words", lambda shot, folder: [(pymupdf.Rect(60, 300, 120, 312), "com\u00admune")])
    opened(scan(hidden=False))
    write()
    assert "com-mune" in words()


def test_a_title_beside_a_table_askew_stays():
    """Above the low end of the first row, inside the straight box round the cells."""
    doc = pymupdf.open("pdf", scan(hidden=False))
    doc[0].insert_text((330, 131), "Titre", fontsize=9, render_mode=3)
    opened(doc.tobytes())
    turn = pymupdf.Matrix(1, 0, 0, 1, -60, -120) * pymupdf.Matrix(5) * pymupdf.Matrix(1, 0, 0, 1, 60, 120)
    places = [[[[v for k in (0, 2, 4, 6) for v in pymupdf.Point(q[k], q[k + 1]) * turn] for q in cell] for cell in row]
              for row in PLACES]
    assert places[0][2][0][1] > 135   # the top of the last column is under the title
    write(places=places, rect=[0, 0, 500, 400])
    assert words().count("Titre") == 1


def test_a_page_recognized_already_is_not_read_again(reader):
    opened(scan())
    assert write()["read"] is False and reader == []


def test_a_scan_never_recognized_without_the_language_files_is_refused():
    opened(scan(hidden=False))
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(ocr.ENV, "Z:/nowhere")
        refused("ocr_unavailable")


def test_a_document_changed_while_the_page_is_read_is_refused(reader, monkeypatch):
    opened(scan(hidden=False))

    def read(shot, folder):
        document.apply("other", lambda d: d[0].insert_text((300, 300), "neuf", fontsize=11), label="x")
        return []
    monkeypatch.setattr(ocr, "_ocr_words", read)
    with pytest.raises(DocumentError) as got:
        write()
    assert got.value.code == "stale_revision" and words() == ["neuf"]


@pytest.mark.parametrize("before", ["nothing", "selection", "recognized"])
def test_the_copy_of_the_table_and_the_search_give_the_corrected_values(before, monkeypatch):
    """The whole chain with the real OCR: what « Copier le tableau » and the exports read after."""
    folder = e05_pdfs.tessdata_dir()
    if folder is None:
        pytest.skip("no tessdata folder with fra and eng above tests/")
    monkeypatch.setenv(ocr.ENV, str(folder))
    doc = pymupdf.open()
    page = doc.new_page(width=500, height=400)
    rows = [["Salle", "Tarif", "Caution"], ["Polyvalente", "219", "430"], ["Maison", "330", "539"]]
    xs, ys = (60, 200, 300, 400), (120, 150, 180, 210)
    page.insert_text((60, 300), "Fait par Bernard Martin", fontsize=12)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            page.insert_text((xs[c] + 6, ys[r] + 20), text, fontsize=12)
    for y in ys:
        page.draw_line((60, y), (400, y))
    for x in xs:
        page.draw_line((x, 120), (x, 210))
    out = pymupdf.open()
    sheet = out.new_page(width=500, height=400)
    sheet.insert_image(sheet.rect, stream=page.get_pixmap(dpi=200).tobytes("png"))
    opened(out.tobytes())
    if before == "selection":
        selection.read_scan(0, revision())
    elif before == "recognized":
        ocr.recognise()
    rows[1][1], rows[2][0] = "999", "Mairie annexe"
    places = [[[quad([xs[c] + 6, ys[r] + 9, xs[c] + 66, ys[r] + 23])] for c in range(3)] for r in range(3)]
    write(rows, places, [55, 115, 405, 215])
    tables = tableaux.read_pictures(0, revision())["tables"]
    assert [[c and c["text"] for c in row] for row in tableaux.whole(0, tables[0]["index"], revision())["rows"]] == rows
    assert b"999" in tableaux.file_bytes(0, tables[0]["index"], "csv", revision())
    assert len(structure.find([], "Bernard")["occurrences"]) == 1 and not structure.find([], "219")["occurrences"]


# only what lies where the table is leaves the page

def test_a_title_inside_the_frame_stays():
    """« Toute la page », or a frame drawn too large."""
    opened(scan())
    write(rect=[0, 0, 500, 400])
    assert " ".join(words()).count("Tarifs des salles") == 1 and words().count("Fosses") == 1
    assert not any("Sa1le" in w for w in words())


def test_a_cell_emptied_by_the_user_loses_its_former_text():
    opened(scan())
    rows = copy.deepcopy(ROWS)
    rows[2] = ["", "", ""]
    write(rows)
    assert not any(w.startswith(("Sa1le", "ligne", "Maison")) for w in words())


@pytest.mark.parametrize(("x", "stays"), [(385, False), (396, True)])
def test_a_word_across_the_side_goes_whole_or_stays_whole(x, stays):
    """By its middle; the line of beside, a hair lower, is not touched."""
    doc = pymupdf.open("pdf", scan())
    doc[0].insert_text((x - 40, Y[1] + 10), "bord", fontsize=11, render_mode=3)
    doc[0].insert_text((60, Y[2] + 34), "ligne voisine entiere", fontsize=11, render_mode=3)
    opened(doc.tobytes())
    frame = [50, 110, x - 40 + (4 if stays else 18), 200]
    places = copy.deepcopy(PLACES)
    for row in places:
        row[2] = [quad([290, row[2][0][1], frame[2], row[2][0][5]])]
    write(places=places, rect=frame)
    assert words().count("bord") == stays
    assert " ".join(words()).count("ligne voisine entiere") == 1


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
@pytest.mark.parametrize("tilt", [0, 4, 90, -90, 184])
def test_the_search_and_the_selection_fall_on_the_cell(rotate, tilt):
    """A turned page, a table lying on its side or askew: the word selected lies on its cell as displayed."""
    opened(scan(rotate))
    page = document._require()[0]
    turn = pymupdf.Matrix(1, 0, 0, 1, -225, -155) * pymupdf.Matrix(tilt) * pymupdf.Matrix(1, 0, 0, 1, 250, 200) * page.rotation_matrix
    places = [[[[v for k in (0, 2, 4, 6) for v in pymupdf.Point(q[k], q[k + 1]) * turn] for q in cell] for cell in row]
              for row in PLACES]
    write(places=places, rect=[0, 0, page.rect.width, page.rect.height])
    q = places[1][0][0]
    centre = pymupdf.Point((q[0] + q[4]) / 2, (q[1] + q[5]) / 2)
    x, y, wide, high, angle, *_ = next(w for w in selection.layer(0, revision())["words"] if w[5] == "Polyvalente")
    middle = pymupdf.Point(x, y) + pymupdf.Point(wide / 2, high / 2) * pymupdf.Matrix(angle)
    assert abs(middle - centre) < 3
    way = pymupdf.Point(q[2] - q[0], q[3] - q[1])
    assert abs(pymupdf.Point(1, 0) * pymupdf.Matrix(angle) - way / abs(way)) < 0.05
    page = document._require()[0]
    (one,) = structure.find([], "Polyvalente")["occurrences"]
    assert any((pymupdf.Rect(r) * page.rotation_matrix).normalize().contains(centre) for r in one["rects"])


# a document signed or protected: as for any other tool

def test_a_signed_document_asks_before_its_signature_is_lost(tmp_path):
    doc = pymupdf.open("pdf", scan())
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm", "<< /Fields [] /SigFlags 3 >>")
    path = tmp_path / "signe.pdf"
    path.write_bytes(doc.tobytes())
    document.open_path(str(path))
    write()
    with pytest.raises(DocumentError) as got:
        document.save()
    assert got.value.code == "would_invalidate_signature"
    document.save(str(tmp_path / "copie.pdf"))


def test_a_protected_document_keeps_its_protection(tmp_path):
    doc = pymupdf.open("pdf", scan())
    path = tmp_path / "protege.pdf"
    path.write_bytes(doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=e01_pdfs.PASSWORD, owner_pw="droits",
                                 permissions=pymupdf.PDF_PERM_PRINT))
    document.open_path(str(path), e01_pdfs.PASSWORD)
    write()
    document.save(str(tmp_path / "copie.pdf"))
    kept = pymupdf.open(tmp_path / "copie.pdf")
    assert kept.needs_pass and kept.authenticate(e01_pdfs.PASSWORD)
    assert "Polyvalente" in kept[0].get_text() and not kept.permissions & pymupdf.PDF_PERM_MODIFY


def test_the_cells_of_which_a_sign_is_left_out_are_counted():
    opened(scan())
    rows = copy.deepcopy(ROWS)
    rows[1][1], rows[1][2] = "\u2713 oui", "\u6f22"
    assert write(rows)["lost"] == 2 and "oui" in words()
    opened(scan())
    assert write()["lost"] == 0


def test_the_words_of_beside_stay_even_under_the_same_line():
    """A word across the side of the box, whose middle is outside, stays as it was read."""
    doc = pymupdf.open("pdf", scan())
    doc[0].insert_text((396, Y[1] + 10), "voisinage", fontsize=11, render_mode=3)
    opened(doc.tobytes())
    write()
    assert words().count("voisinage") == 1


def test_two_same_letters_in_a_narrow_place_are_kept():
    rows, places = [["culturelles", "intellectuelles"]], [[[quad([60, 120, 84, 134])], [quad([200, 120, 226, 134])]]]
    opened(scan())
    write(rows, places)
    assert {"culturelles", "intellectuelles"} <= set(words())


def test_a_cell_of_two_lines_is_shared_between_them():
    opened(scan())
    write([["Association gardannaise"]], [[[quad([60, 120, 140, 132]), quad([60, 134, 140, 146])]]])
    page = document._require()[0]
    first, second = page.search_for("Association")[0], page.search_for("gardannaise")[0]
    assert first.y0 < 130 < second.y0 + 6 and abs(first.x0 - second.x0) < 2


def test_a_cell_the_user_filled_gets_a_place_in_its_row():
    places = copy.deepcopy(PLACES)
    places[1][2] = None
    opened(scan())
    write(places=places)
    found = document._require()[0].search_for("430")[0]
    assert abs((found.y0 + found.y1) / 2 - (Y[1] + HIGH / 2)) < 3 and X[1] + WIDE[1] < (found.x0 + found.x1) / 2 < 400


def test_a_table_without_any_place_is_written_all_the_same():
    opened(scan())
    write(places=[[None] * 3 for _ in ROWS])
    assert "Polyvalente" in words()


@pytest.mark.parametrize("text", ["ŒUVRE", "m²", "≥ 12", "Ελλάδα", "日本", "1\u202f200,00", "a\u200bb", "e\u0301t\u00e9", "x\x00y", "\U0001f600 rire"])
def test_any_letter_is_written_or_left_out(text):
    opened(scan())
    write([[text, "témoin"]], [[[quad(box(0, 0))], [quad(box(0, 1))]]])
    assert "témoin" in words()


def test_an_annotation_a_link_and_a_field_stay():
    doc = pymupdf.open("pdf", scan())
    page = doc[0]
    page.add_highlight_annot(pymupdf.Rect(60, 150, 120, 162))
    page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(60, 120, 100, 132), "uri": "https://example.org"})
    field = pymupdf.Widget()
    field.field_type, field.field_name, field.rect = pymupdf.PDF_WIDGET_TYPE_TEXT, "nom", pymupdf.Rect(200, 150, 260, 165)
    page.add_widget(field)
    opened(doc.tobytes())
    write()
    page = document._require()[0]
    assert (len(list(page.annots())), len(list(page.links())), len(list(page.widgets()))) == (1, 1, 1)


def test_a_dense_table_is_written_quickly():
    rows = [[f"{r},{c:02d}" for c in range(20)] for r in range(100)]
    places = [[[quad([20 + 23 * c, 10 + 3.7 * r, 40 + 23 * c, 13.4 + 3.7 * r])] for c in range(20)] for r in range(100)]
    opened(scan())
    start = time.perf_counter()
    assert write(rows, places, [10, 5, 490, 395])["words"] == 2000
    assert time.perf_counter() - start < 10


# ---- the refusals --------------------------------------------------------------------------------

def test_a_table_of_a_page_written_by_a_software_is_refused():
    doc = pymupdf.open()
    page = doc.new_page(width=500, height=400)
    for r, row in enumerate(ROWS):
        for c, text in enumerate(row):
            page.insert_text((X[c], Y[r] + 10), text, fontsize=11)
    opened(doc.tobytes())
    refused("ia_visible_text")


def test_a_stamp_beside_the_table_stays():
    opened(scan(ink="Page 9", ink_at=(340, 196)))
    before = pixels()
    write()
    assert "Page" in words() and pixels() == before


def test_a_text_with_ink_on_the_text_to_erase_is_refused():
    opened(scan(ink="Ville", ink_at=(64, Y[1] - 4)))
    refused("ia_visible_text")


def test_a_text_with_ink_right_on_a_hidden_line_stays_too():
    """``ocr._inkless`` takes it for the hidden line it lies on: the pixels, compared last, tell."""
    opened(scan(ink="Ville", ink_at=(64, Y[1] + 6)))
    before = words(), pixels()
    with pytest.raises(DocumentError) as got:
        write()
    assert got.value.code == "ia_not_written" and (words(), pixels()) == before


def test_what_does_not_read_back_is_refused_and_put_back(monkeypatch):
    opened(scan())
    monkeypatch.setattr(ia_ecrire, "_content", lambda *args: b"")
    before = words(), pixels()
    with pytest.raises(DocumentError) as got:
        write()
    assert got.value.code == "ia_not_written" and (words(), pixels()) == before


def test_a_redaction_not_applied_yet_is_refused():
    doc = pymupdf.open("pdf", scan())
    doc[0].add_redact_annot(pymupdf.Rect(300, 300, 340, 320))
    opened(doc.tobytes())
    refused("ia_pending_redaction")


def test_a_document_changed_since_the_reading_is_refused():
    opened(scan())
    with pytest.raises(DocumentError) as got:
        ia_ecrire.write(1, RECT, ROWS, PLACES, revision() + 1)
    assert got.value.code == "stale_revision"


NAN = float("nan")


@pytest.mark.parametrize(("rows", "places", "rect"), [
    ([], [], RECT), ([[""]], [[None]], RECT), ([["a"]], [], RECT), ([["a"]], [[]], RECT), ([[1]], [[None]], RECT),
    (["ab"], [[None, None]], RECT), ([["a"]], [[[]]], RECT), ([["a"]], [[[[1] * 7]]], RECT), ([["a"]], [[[[NAN] * 8]]], RECT),
    ([["a"]], [[None]], [1, 2, 3]), ([["a"]], [[None]], [5, 5, 5, 9]), ([["a"]], [[None]], [0, 0, NAN, 9]),
    ([["a"]], [[None]], [900, 900, 990, 990]), ({"a": 1}, {"a": 1}, RECT), ([["a" * 200_001]], [[None]], RECT),
    ([["a"]], [[None]], [0, 0, 10 ** 400, 9]), ([["a"]], [[None]], [0, 0, 1e300, 9]), ([["\ud800"]], [[None]], RECT),
    ([["\u200b"]], [[None]], RECT), ([[""] * 20_001], [[None] * 20_001], RECT),
])
def test_what_is_not_a_table_is_refused(rows, places, rect):
    opened(scan())
    refused("ia_bad_request", rows, places, rect)


@pytest.mark.parametrize("page", [0, 2, -1])
def test_a_page_that_is_not_there_is_refused(page):
    opened(scan())
    refused("no_such_page", page=page)


def test_a_place_out_of_the_page_is_brought_back():
    opened(scan())
    write([["loin", "dehors"]], [[[quad([-40, 120, 60, 132])], [quad([450, 120, 9000, 132])]]])
    page = document._require()[0]
    assert all(pymupdf.Rect(w[:4]) in page.rect + (-20, -20, 20, 20) for w in page.get_text("words"))


# ---- where the cells are -------------------------------------------------------------------------

def spots(rows, lines, boxes, size=(400, 200)):
    return ia_ecrire.placed(rows, lines, boxes, size)


def test_each_cell_takes_the_box_of_its_line():
    rows = [["A1", "0,00", "0,00"], ["B2", "0,00", "12,50"]]
    boxes = [[10, 10, 50, 30], [100, 10, 150, 30], [200, 10, 250, 30], [10, 60, 50, 80], [100, 60, 150, 80], [200, 60, 250, 80]]
    lines = ["A1", "0,00", "0,00", "B2", "0,00", "12,50"]
    assert spots(rows, lines, boxes) == [[[boxes[0]], [boxes[1]], [boxes[2]]], [[boxes[3]], [boxes[4]], [boxes[5]]]]


def test_a_cell_of_several_lines_takes_all_of_them_in_order():
    boxes = [[10, 40, 90, 55], [10, 20, 90, 35], [200, 30, 250, 45]]
    got = spots([["Privé Gardanne (particulier)", "162"]], ["(particulier)", "Privé Gardanne", "162"], boxes)
    assert got[0][0] == [boxes[1], boxes[0]]


def test_a_cell_never_seen_is_laid_at_its_crossing():
    boxes = [[10, 10, 50, 30], [200, 10, 250, 30], [10, 60, 50, 80]]
    x0, y0, x1, y1 = spots([["A", "B"], ["C", "9,99"]], ["A", "B", "C"], boxes)[1][1][0]
    assert abs((x0 + x1) / 2 - 225) < 2 and abs((y0 + y1) / 2 - 70) < 2


def test_no_line_seen_and_empty_cells():
    got = spots([["A", ""], [None, "B"]], [], [])
    assert got[0][1] is None and got[1][0] is None and len(got[0][0]) == len(got[1][1]) == 1


def test_a_line_read_in_the_wrong_row_does_not_reverse_the_table():
    boxes = [[10, y, 50, y + 10] for y in (10, 50, 90, 130)]
    ys = ia_ecrire._along({0: [15], 1: [135], 2: [55], 3: [95]}, 4, 200)
    assert ys == sorted(ys) and len(boxes) == 4


@pytest.mark.parametrize("quarters", [0, 1, 2, 3])
def test_the_way_back_from_the_picture_to_the_page(quarters):
    """A point marked on the page is found again from the picture cut and set upright."""
    import numpy as np

    img = np.full((300, 500, 3), 255, np.uint8)
    img[118:123, 208:213] = 0
    corners = [[100, 50], [400, 50], [400, 250], [100, 250]]
    piece = ia_lecture._turned(ia_lecture._cut(img, corners), quarters)
    y, x = (float(v.mean()) for v in np.nonzero(piece[:, :, 0] < 128))
    a, b, w = (m[0] * x + m[1] * y + m[2] for m in ia_lecture._home(corners, quarters))
    assert abs(a / w - 210) < 1.5 and abs(b / w - 120) < 1.5


# ---- the file ------------------------------------------------------------------------------------

def test_the_csv_holds_the_corrected_cells_and_no_formula(tmp_path):
    rows = [["=1+1", "<b>x</b>"], ["-12,50 €", None], ["a;b", ""]]
    assert ia_ecrire.csv(rows).decode("utf-8-sig") == "'=1+1;<b>x</b>\r\n-12,50 €;\r\n\"a;b\";\r\n"
    path = tmp_path / "t"
    assert ia_ecrire.save_csv(rows, str(path)) == {"path": str(path) + ".csv"}
    assert (tmp_path / "t.csv").read_bytes() == ia_ecrire.csv(rows)


@pytest.mark.parametrize("rows", [None, [], "ab", [None], [[""]], [[1]], [["\ud800"]]])
def test_a_csv_of_no_table_is_refused(rows):
    with pytest.raises(DocumentError) as got:
        ia_ecrire.csv(rows)
    assert got.value.code == "ia_bad_request"


# ---- routes --------------------------------------------------------------------------------------

def ask(live, path, body, headers=None):
    link = http.client.HTTPConnection("127.0.0.1", live.port, timeout=30)
    try:
        link.request("POST", "/api/ia" + path, json.dumps(body).encode(),
                     {**(live.headers() if headers is None else headers), "Content-Type": "application/json"})
        answer = link.getresponse()
        return answer.status, answer.read()
    finally:
        link.close()


def test_the_routes(make_server, tmp_path):
    opened(scan())
    live = make_server()
    body = {"page": 1, "rect": RECT, "rows": ROWS, "places": PLACES, "revision": revision()}
    status, raw = ask(live, "/ecrire", body)
    assert status == 200 and json.loads(raw)["words"] == 15
    status, raw = ask(live, "/ecrire", body)
    assert status == 409 and json.loads(raw)["error"] == "stale_revision"
    status, raw = ask(live, "/csv", {"rows": ROWS, "path": None})
    assert status == 200 and raw.startswith("\ufeffSalle;Tarif".encode())
    status, raw = ask(live, "/csv", {"rows": ROWS, "path": str(tmp_path / "x.csv")})
    assert status == 200 and (tmp_path / "x.csv").exists()
    for path, sent in (("/ecrire", {"page": 1}), ("/csv", {"rows": ROWS})):
        assert ask(live, path, sent)[0] == 422
    for path in ("/ecrire", "/csv"):
        assert ask(live, path, {}, headers={})[0] in (401, 403)
