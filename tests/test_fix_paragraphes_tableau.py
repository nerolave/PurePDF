"""Fix « paragraphes tableau »: the paragraphs of a text laid in a drawn table.

Defect (human, 2026-11-27): on a form whose text sits in a drawn table (horizontal and
vertical rules, a narrow column of tick boxes on the left, a column of text on the right,
rows as tight as the lines of a cell), « Corriger » reads wrong paragraphs and writes the
correction at the wrong place: ``_blocks`` and ``_continues`` of richtext.py do not see the
rules, so a block joins the last line of a cell and the first of the next one; the box,
a text glyph of the left column, is melted into the line of text on its baseline, or,
centred in a cell of several lines, comes between them and cuts the cell in two blocks.

Expected: a paragraph never crosses a horizontal rule drawn between two of its lines; the
text of a cell is one block; the glyph of the next column, beyond a vertical rule, is not
in the line of text and does not cut the block; an edit of a cell is written in the cell.
A page without rule reads as before (an underline is not a rule of a table).
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, richtext
from test_e07_richtext import norm, plain, rects

LEFT, MID, RIGHT = 25.0, 50.0, 567.0  # vertical rules: the box column, then the text column
BOX_X, TEXT_X = 33.2, 55.2
SIZE, PITCH = 10.0, 12.4
TOP = 600.0
CELLS = [
    ["Alpha un organisme reconnu par la loi de mille neuf cent un"],
    ["Bravo deux oeuvres ou organismes qui servent le bien commun et qui ont un objet clair,",
     "social ou culturel, selon la liste que donne le code"],
    ["Charlie trois fondations ou associations reconnues comme utiles au public quand elles",
     "remplissent les conditions fixes par le texte, pour les versements faits dans",
     "le courant de la saison"],
    ["Delta quatre un fonds qui remet ses revenus aux oeuvres"],
    ["Echo cinq des organismes publics ou prives dont la gestion reste sans but de gain et",
     "qui montrent au public des spectacles vivants"],
]


def _layout() -> tuple[list, list]:
    """(horizontal rules y, [(baselines of the lines, baseline of the box)] per cell)."""
    rules, cells, y = [TOP], [], TOP
    for lines in CELLS:
        bases = [y + 0.2 + 9.5 + k * PITCH for k in range(len(lines))]
        bottom = y + len(lines) * PITCH + 0.3
        # the box: on the baseline of a cell of one line, centred in height otherwise
        box = bases[0] if len(lines) == 1 else (y + bottom) / 2 + 3.5
        cells.append((bases, box))
        rules.append(bottom)
        y = bottom
    return rules, cells


def table_pdf(underlined: bool = False) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    # a paragraph above the table, no rule in it: it must read as before
    for k, text in enumerate(["Zoulou paragraphe libre au dessus du tableau, premiere ligne du texte",
                              "seconde ligne du meme paragraphe libre, sans aucun filet"]):
        page.insert_text((TEXT_X, 500 + k * PITCH), text, fontname="helv", fontsize=SIZE)
    if underlined:  # an underline is as wide as its line, it does not go beyond the text
        width = pymupdf.get_text_length("Zoulou paragraphe libre au dessus du tableau, premiere ligne du texte",
                                        "helv", SIZE)
        page.draw_line((TEXT_X, 501.2), (TEXT_X + width, 501.2), width=0.6)
    rules, cells = _layout()
    for y in rules:
        page.draw_line((LEFT, y), (RIGHT, y), width=0.5)
    for x in (LEFT, MID, RIGHT):
        page.draw_line((x, rules[0]), (x, rules[-1]), width=0.5)
    for lines, (bases, box) in zip(CELLS, cells):
        page.insert_text((BOX_X, box), "o", fontname="zadb", fontsize=SIZE)  # ZapfDingbats: a box
        for text, base in zip(lines, bases):
            page.insert_text((TEXT_X, base), text, fontname="helv", fontsize=SIZE)
    data = doc.tobytes()
    doc.close()
    return data


def _open(**kw) -> dict:
    document.open_bytes(table_pdf(**kw), name="tableau.pdf")
    return richtext.analyze(0)


def _cell_text(i: int) -> str:
    return norm(" ".join(CELLS[i]))


def _text_blocks(a: dict) -> list:
    """The blocks that reach into the text column (the box reads as a letter of its font)."""
    return [b for b in a["blocks"] if b["rect"][2] > MID]


def test_the_made_up_page_has_the_structure_of_the_form():
    """Precondition: rows as tight between two cells as inside one, the box a text glyph
    left of the vertical rule, at 13 pt of the text (under the gutter of the analysis)."""
    _open()
    rules, cells = _layout()
    with document.locked() as doc:
        page = doc[0]
        words = page.get_text("words")
        boxes = [w for w in words if w[0] < MID and w[2] < MID]
        assert len(boxes) == len(CELLS)
        assert all(TEXT_X - w[2] < richtext.GUTTER * SIZE for w in boxes)
        horizontal = sorted({round(i[1].y, 1) for p in page.get_drawings() for i in p["items"]
                             if i[0] == "l" and abs(i[1].y - i[2].y) < 0.01})
        assert horizontal == [round(y, 1) for y in rules]
    bases = [c[0] for c in cells]
    steps = [b[0] - a[-1] for a, b in zip(bases, bases[1:])]
    assert all(abs(s - PITCH) < 0.5 for s in steps)


def test_no_paragraph_crosses_a_horizontal_rule():
    a = _open()
    rules, _cells = _layout()
    crossed = []
    for b in a["blocks"]:
        bases = [ln["baseline"] for ln in b["lines"]]
        for up, down in zip(bases, bases[1:]):
            crossed += [(b["text"][:30], y) for y in rules if up < y < down]
    assert not crossed, crossed


def test_the_text_of_a_cell_is_one_block():
    a = _open()
    texts = [norm(b["text"]) for b in _text_blocks(a)]
    for i in range(len(CELLS)):
        assert _cell_text(i) in texts, (i, texts)
    # and nothing else than the free paragraph above the table
    assert len(texts) == len(CELLS) + 1, texts


def test_the_box_of_the_next_column_is_not_in_the_line_of_text():
    a = _open()
    known = {norm(text) for lines in CELLS for text in lines} | {
        "Zoulou paragraphe libre au dessus du tableau, premiere ligne du texte",
        "seconde ligne du meme paragraphe libre, sans aucun filet"}
    for b in _text_blocks(a):
        for ln in b["lines"]:
            assert ln["rect"][0] > MID, (ln["text"], ln["rect"])
            assert norm(ln["text"]) in known, ln["text"]
    # the boxes are still read, each alone in its block, left of the rule
    boxes = [b for b in a["blocks"] if b["rect"][2] < MID]
    assert len(boxes) == len(CELLS)
    assert all(len(b["lines"]) == 1 and b["rect"][2] < MID for b in boxes)


def test_the_paragraph_out_of_the_table_reads_as_before():
    a = _open()
    free = next(b for b in a["blocks"] if b["text"].startswith("Zoulou"))
    assert len(free["lines"]) == 2 and free["type"] == "paragraphe"


def test_an_underline_as_wide_as_its_line_does_not_cut_the_paragraph():
    a = _open(underlined=True)
    free = next(b for b in a["blocks"] if b["text"].startswith("Zoulou"))
    assert len(free["lines"]) == 2


def _words_now() -> list:
    with document.locked() as doc:
        return doc[0].get_text("words")


@pytest.mark.parametrize("cell", [0, 1, 2])
def test_an_edit_of_a_cell_is_written_in_the_cell(cell):
    """The correction lands in its cell: between its two rules, right of the vertical
    rule; the box and the other cells stay as they were."""
    a = _open()
    rules, _cells = _layout()
    first = CELLS[cell][0].split()[0]
    b = next(x for x in a["blocks"] if first in x["text"].split())
    before = [w for w in _words_now() if first not in w[4]]
    new = _cell_text(cell).replace(first, "Corrige")
    richtext.edit(0, rects(b), plain(b, new), revision=a["revision"])

    words = _words_now()
    written = [w for w in words if w[4] in new.split()
               and rules[cell] - 1 < (w[1] + w[3]) / 2 < rules[cell + 1] + 1]
    assert " ".join(w[4] for w in sorted(written, key=lambda w: (round(w[3]), w[0]))) == new
    for w in written:
        assert w[0] > MID, w
        assert w[1] > rules[cell] - 1.5 and w[3] < rules[cell + 1] + 3.0, (w, rules[cell], rules[cell + 1])
    # the box of the cell is still at its place, and so is every word of the other cells
    assert len([w for w in words if w[2] < MID]) == len(CELLS)
    others = [(w[4], round(w[0], 1), round(w[1], 1)) for w in words
              if not (rules[cell] - 1 < (w[1] + w[3]) / 2 < rules[cell + 1] + 1 and w[0] > MID)]
    kept = [(w[4], round(w[0], 1), round(w[1], 1)) for w in before
            if not (rules[cell] - 1 < (w[1] + w[3]) / 2 < rules[cell + 1] + 1 and w[0] > MID)]
    assert sorted(others) == sorted(kept)
    # read again, the cell is one block with the new text
    again = richtext.analyze(0)
    assert new in [norm(x["text"]) for x in again["blocks"]]


# ---- second defect: a wrapped line that starts with a letter and a full stop -------------

def wrapped_pdf() -> bytes:
    """A paragraph whose third line starts with « L. » (a reference to an article of law)
    in the middle of a sentence, then a true list introduced by a colon."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    lines = ["Golf les dons faits aux organismes qui remplissent les conditions que fixe le code",
             "au profit des oeuvres dont la gestion reste sans but de gain, selon les articles",
             "L. 100 et suivants du meme code, pour la saison en cours",
             "Hotel la liste des pieces a joindre :",
             "a. la copie du recu",
             "b. la lettre de demande"]
    bases = [100, 100 + PITCH, 100 + 2 * PITCH, 200, 200 + PITCH, 200 + 2 * PITCH]
    for text, base in zip(lines, bases):
        page.insert_text((TEXT_X, base), text, fontname="helv", fontsize=SIZE)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_wrapped_line_that_starts_with_a_letter_and_a_full_stop_stays_in_its_paragraph():
    """Seen in a cell of the form: the line above stops in the middle of its sentence, at
    the same left edge, so « L. 100 » is not the mark of a list item."""
    document.open_bytes(wrapped_pdf(), name="renvoi.pdf")
    a = richtext.analyze(0)
    golf = next(b for b in a["blocks"] if b["text"].startswith("Golf"))
    assert len(golf["lines"]) == 3 and golf["type"] == "paragraphe", [b["text"] for b in a["blocks"]]
    assert golf["text"].endswith("pour la saison en cours")


def test_a_true_list_of_letters_after_a_colon_is_still_a_list():
    document.open_bytes(wrapped_pdf(), name="renvoi.pdf")
    a = richtext.analyze(0)
    kinds = {b["text"][:2]: b["type"] for b in a["blocks"]}
    assert kinds["a."] == "liste" and kinds["b."] == "liste", kinds


def test_a_patch_filled_and_stroked_under_a_word_is_not_a_cell():
    """« Corriger le scan » paints such a patch of paper under the word it rewrites (B16 of
    step 35): the word stays in its paragraph."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    grey = (0.96, 0.96, 0.96)
    head, word, tail = "India une ligne dont un mot", "repose", "sur une retouche de papier"
    gap = richtext.GUTTER * SIZE + 1.0  # wider than a gutter: the word is a segment of its own
    x = TEXT_X + pymupdf.get_text_length(head, "helv", SIZE) + gap
    end = x + pymupdf.get_text_length(word, "helv", SIZE)
    page.draw_rect(pymupdf.Rect(x - 1, 93, end + 1, 100.5), color=grey, fill=grey)
    page.insert_text((TEXT_X, 100), head, fontname="helv", fontsize=SIZE)
    page.insert_text((x, 100), word, fontname="helv", fontsize=SIZE)  # written apart, as the retouch does
    page.insert_text((end + gap, 100), tail, fontname="helv", fontsize=SIZE)
    page.insert_text((TEXT_X, 100 + PITCH), "puis la seconde ligne du meme paragraphe", fontname="helv",
                     fontsize=SIZE)
    data = doc.tobytes()
    doc.close()
    document.open_bytes(data, name="retouche.pdf")
    a = richtext.analyze(0)
    (b,) = a["blocks"]
    assert len(b["lines"]) == 2 and norm(b["text"]).startswith("India une ligne dont un mot repose sur")
