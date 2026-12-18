"""Step 33, closing ergonomics: a drag that ends past the end of a line loses the end of its
last word.

Recette, points 4 and 5: dragging the mouse selects the words under it, and Ctrl+C copies the
selected text. The most common gesture to take a whole line is to start on its first word and
release the button a little to the right of its last word, on the white of the page. There the
pointer is over #page-image, not over a word of the layer, and the selection ends inside the
last word: « Compte rendu de la réunion du con » is highlighted and copied instead of
« Compte rendu de la réunion du conseil » (probe: « co » at 2 px, « con » at 8 and 15 px,
« conse » at 150 px; on the second line « appro », « approu », « approuv »).

Expected: released past the end of a line, the drag selects that line up to its last letter,
and Ctrl+C copies it whole. The test reads the real clipboard of the browser.
"""

from __future__ import annotations

import pymupdf

from fixtures import e33_pdfs as F

LINES = ["Compte rendu de la réunion du conseil", "Les comptes de l'année sont approuvés", "Fin du document"]
PAST_END_PX = 15


def _doc() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = F._arial(page)
    for i, line in enumerate(LINES):
        page.insert_text((72, 90 + 26 * i), line, fontsize=16, fontname=font)
    return doc.tobytes()


def test_a_drag_released_past_the_end_of_a_line_copies_the_whole_line(page, server):
    F.open_pdf(page, server, _doc(), "lignes.pdf", 1)
    words = F.words(page)
    first = words.filter(has_text="Compte").first.bounding_box()
    last = words.filter(has_text="conseil").first.bounding_box()
    # precondition: past the end of the line the pointer is on the white of the page, no word
    end_x = last["x"] + last["width"] + PAST_END_PX
    end_y = last["y"] + last["height"] / 2
    under = page.evaluate("([x, y]) => document.elementFromPoint(x, y).closest('.sel-w') === null", [end_x, end_y])
    assert under, "the end point is on a word: the test exercises nothing"

    page.mouse.move(first["x"] + 1, first["y"] + first["height"] / 2)
    page.mouse.down()
    page.mouse.move(end_x, end_y, steps=8)
    page.mouse.up()
    F.clear_clipboard(page)
    page.keyboard.press("Control+c")
    copied = F.read_clipboard(page, "text/plain")["text/plain"]
    assert copied == LINES[0], f"released {PAST_END_PX} px past the end of the line, copied {copied!r}"


# ---- the whole category (B20): an end of the selection off every word ------------------------
# Added by the developer: an end laid off every word (past the end of a line, before its start,
# between two lines, under the last line, above the first, in a margin, between two columns)
# goes to the edge of the nearest word in the order of reading, never inside a word; an end on
# a word stays on the character under the mouse. Each place on a PDF of text and on a scan read
# by the OCR without a gesture (recette 6 bis), by a drag, a Maj+clic and a double click.

import pytest  # noqa: E402

TWO = LINES[0] + "\n" + LINES[1]
COLUMNS = [("Gauche premier rang", "Droite premier rang"), ("Gauche second rang", "Droite second rang")]


def _columns_doc() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = F._arial(page)
    for i, (left, right) in enumerate(COLUMNS):
        page.insert_text((72, 90 + 26 * i), left, fontsize=16, fontname=font)
        page.insert_text((340, 90 + 26 * i), right, fontsize=16, fontname=font)
    return doc.tobytes()


def _open(make_page, server, monkeypatch, kind):
    if kind == "scan":
        from app.engine import ocr
        from fixtures import e05_pdfs

        folder = e05_pdfs.tessdata_dir()
        if folder is None:
            pytest.skip("no tessdata folder with fra and eng above tests/ (as the tests of step 05)")
        monkeypatch.setenv(ocr.ENV, str(folder))
    page = make_page(server)
    F.grant_clipboard(page, server)
    if kind == "scan":
        from playwright.sync_api import expect

        with page.expect_file_chooser() as chooser:
            page.get_by_role("button", name="Ouvrir", exact=True).click()
        chooser.value.set_files(files=[{"name": "scan.pdf", "mimeType": "application/pdf", "buffer": F.scan_pdf(1)}])
        expect(F.words(page).filter(has_text="approuvés").first).to_be_attached(timeout=60000)
    else:
        F.open_pdf(page, server, _columns_doc() if kind == "columns" else _doc(), kind + ".pdf", 1)
    return page


def _boxes(page) -> dict:
    words = F.words(page)

    def box(text):
        return words.filter(has_text=text).first.bounding_box()

    slot = page.locator('.page-slot[data-page="0"]').bounding_box()
    b = {"c1": box("Compte"), "k1": box("conseil"), "l2": box("Les"), "a2": box("approuvés"), "slot": slot}
    b["last"] = box("document") if words.filter(has_text="document").count() else b["a2"]
    return b


def _mid(b):
    return b["y"] + b["height"] / 2


def _right(b):
    return b["x"] + b["width"]


def _off_word(page, x, y) -> bool:
    return page.evaluate("""([x, y]) => { const v = document.getElementById('viewer');
        v.classList.add('sel-hit');
        try { const el = document.elementFromPoint(x, y); return !!el && el.closest('.sel-w') === null; }
        finally { v.classList.remove('sel-hit'); } }""", [x, y])


def _copy(page) -> str:
    F.clear_clipboard(page)
    page.keyboard.press("Control+c")
    page.wait_for_timeout(150)
    return F.read_clipboard(page)["text/plain"]


def _drag(page, start, end) -> None:
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=8)
    page.mouse.up()


# each place: start point, end point, which of the two lies off every word, text copied
PLACES = {
    "past the end of a line": (
        lambda b: (b["c1"]["x"] + 1, _mid(b["c1"])),
        lambda b: (_right(b["k1"]) + 15, _mid(b["k1"])), "end", LINES[0]),
    "before the start of a line": (
        lambda b: (b["c1"]["x"] - 20, _mid(b["c1"])),
        lambda b: (_right(b["k1"]) + 4, _mid(b["k1"])), "both", LINES[0]),
    "in the left and right margins": (
        lambda b: (b["slot"]["x"] + 6, _mid(b["c1"])),
        lambda b: (_right(b["slot"]) - 6, _mid(b["k1"])), "both", LINES[0]),
    "between two lines": (
        lambda b: (b["c1"]["x"] + 1, _mid(b["c1"])),
        lambda b: (b["k1"]["x"] + b["k1"]["width"] / 2, (b["k1"]["y"] + b["k1"]["height"] + b["a2"]["y"]) / 2),
        "end", LINES[0]),
    # the last line of the text: « Fin du document »; of the scan: its paragraph, a table under it
    "under the last line": (
        lambda b: (b["c1"]["x"] + 1, _mid(b["c1"])),
        lambda b: (b["l2"]["x"] + 30, b["last"]["y"] + b["last"]["height"] + 12), "end", None),
    "above the first line": (
        lambda b: (b["k1"]["x"] + 2, b["c1"]["y"] - 12),
        lambda b: (_right(b["a2"]) + 15, _mid(b["a2"])), "both", TWO),
    "backwards, from past the end to before the start": (
        lambda b: (_right(b["a2"]) + 15, _mid(b["a2"])),
        lambda b: (b["c1"]["x"] - 20, _mid(b["c1"])), "both", TWO),
}


@pytest.mark.parametrize("kind", ["text", "scan"])
@pytest.mark.parametrize("place", list(PLACES))
def test_an_end_off_every_word_goes_to_the_edge_of_the_nearest_word(make_page, server, monkeypatch, kind, place):
    page = _open(make_page, server, monkeypatch, kind)
    b = _boxes(page)
    start_of, end_of, off, expected = PLACES[place]
    start, end = start_of(b), end_of(b)
    for name, point in (("start", start), ("end", end)):
        if off in (name, "both"):
            assert _off_word(page, *point), f"{place}: the {name} point is on a word, the case exercises nothing"
    if expected is None:  # under the last line: every line of the text, the paragraph of the scan
        expected = "\n".join(LINES) if kind == "text" else TWO
    _drag(page, start, end)
    assert _copy(page) == expected, f"{kind}, {place}"


@pytest.mark.parametrize("kind", ["text", "scan"])
def test_an_end_on_a_word_stays_on_the_character_under_the_mouse(make_page, server, monkeypatch, kind):
    page = _open(make_page, server, monkeypatch, kind)
    b = _boxes(page)
    k1 = b["k1"]
    _drag(page, (b["c1"]["x"] + 1, _mid(b["c1"])), (k1["x"] + k1["width"] * 0.45, _mid(k1)))
    copied = _copy(page)
    head = "Compte rendu de la réunion du "
    tail = copied[len(head):]
    assert copied.startswith(head) and 0 < len(tail) < len("conseil"), f"{kind}: {copied!r}"
    assert "conseil".startswith(tail), f"{kind}: {copied!r}"


@pytest.mark.parametrize("kind", ["text", "scan"])
def test_a_shift_click_past_the_end_of_a_line_takes_the_whole_line(make_page, server, monkeypatch, kind):
    page = _open(make_page, server, monkeypatch, kind)
    b = _boxes(page)
    end = (_right(b["k1"]) + 15, _mid(b["k1"]))
    assert _off_word(page, *end)
    # a selection to extend, from the start of « Compte » to inside it, then Maj+clic past the end
    _drag(page, (b["c1"]["x"] + 1, _mid(b["c1"])), (b["c1"]["x"] + b["c1"]["width"] / 2, _mid(b["c1"])))
    page.keyboard.down("Shift")
    page.mouse.click(*end)
    page.keyboard.up("Shift")
    assert _copy(page) == LINES[0], kind


@pytest.mark.parametrize("kind", ["text", "scan"])
def test_a_double_click_on_the_last_letter_takes_the_word(make_page, server, monkeypatch, kind):
    page = _open(make_page, server, monkeypatch, kind)
    k1 = _boxes(page)["k1"]
    page.mouse.dblclick(_right(k1) - 1, _mid(k1))
    assert _copy(page) == "conseil", kind


@pytest.mark.parametrize("side, expected", [("left", COLUMNS[0][0]), ("right", COLUMNS[0][1])])
def test_an_end_between_two_columns_goes_to_the_nearest_column(make_page, server, monkeypatch, side, expected):
    page = _open(make_page, server, monkeypatch, "columns")
    words = F.words(page)
    rang = words.filter(has_text="rang").first.bounding_box()      # end of the left column, line 1 (first in the page)
    droite = words.filter(has_text="Droite").first.bounding_box()  # start of the right column, line 1
    gap = droite["x"] - _right(rang)
    y = _mid(rang)
    if side == "left":  # from the start of the left column to the gap, nearer the left column
        start = (words.filter(has_text="Gauche").first.bounding_box()["x"] + 1, y)
        end = (_right(rang) + gap * 0.3, y)
        assert _off_word(page, *end)
    else:  # from the gap, nearer the right column, to past the end of the right column
        last = next(r for r in (w.bounding_box() for w in words.filter(has_text="rang").all())
                    if r["x"] > droite["x"] and abs(r["y"] - droite["y"]) < 4)
        start = (_right(rang) + gap * 0.7, y)
        end = (_right(last) + 15, y)
        assert _off_word(page, *start) and _off_word(page, *end)
    _drag(page, start, end)
    assert _copy(page) == expected, side
