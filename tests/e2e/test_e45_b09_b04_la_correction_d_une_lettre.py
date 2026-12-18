"""Defect B09 of step 45: the proof of B04 was weak.

``test_e45_ligne_rouverte_perd_styles.py`` erased the last letter and typed the same one again, never
read the line after « Valider » and only counted one line and one fill, not where they lie. Expected:
on a line of which one word is struck and highlighted by « Modifier la ligne », reopened, one letter of
the styled word replaced by another letter, then « Valider »: the PDF reads the changed text, the
styles still on the same letters (the line and the fill under the styled letters, nothing under the
others), and no line nor fill left orphan.
"""

from __future__ import annotations

from playwright.sync_api import expect

from app.engine import document
from test_e07_parcours import analysis, at, open_case, tool, zone
from test_e45_barre_surligne import YELLOW, button, fills, strokes, styles

TEXT = "Résultats de l'exercice"
FIXED = "Résultats de l'exercise"
HEAD, WORD = "Résultats de l'", "exercise"


def _line(page, text):
    return next(ln for b in analysis(page)["blocks"] for ln in b["lines"] if ln["text"] == text)


def _open_line(page, text):
    page.locator("#page-image").click(position=at(page, _line(page, text)["display_rect"]))
    expect(zone(page)).to_be_visible()


def _letters(text):
    """(character, x0, x1) of the letters of the line ``text`` of page 0, as the PDF draws them."""
    with document.locked() as doc:
        for b in doc[0].get_text("rawdict")["blocks"]:
            for ln in b.get("lines", []):
                chars = [c for s in ln["spans"] for c in s["chars"]]
                if "".join(c["c"] for c in chars).replace("’", "'") == text:
                    return [(c["c"], c["bbox"][0], c["bbox"][2]) for c in chars]
    raise AssertionError(text)


def _key(rect):
    return tuple(round(v, 1) for v in rect)


def test_a_letter_of_a_styled_word_replaced_by_another_keeps_the_styles_on_the_same_letters(page, ui):
    open_case(page, ui, "rapport")
    tool(page, "Modifier la ligne", ui=ui)
    before = len(strokes())
    origin = {_key(d["rect"]) for d in strokes()}
    _open_line(page, TEXT)
    zone(page).click()
    page.keyboard.press("End")
    for _ in range(len("exercice")):
        page.keyboard.press("Shift+ArrowLeft")
    button(page, "Barré").click()
    button(page, "Surligné").click()
    assert styles(zone(page)) == [[HEAD, False, None, False], ["exercice", True, YELLOW, False]], \
        styles(zone(page))
    button(page, "Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Ligne modifiée.")
    assert len(strokes()) == before + 1 and len(fills(YELLOW)) == 1, (before, strokes(), fills(YELLOW))

    # reopened: the second « c » of « exercice » replaced by « s », inside the styled word
    _open_line(page, TEXT)
    zone(page).click()
    page.keyboard.press("End")
    page.keyboard.press("ArrowLeft")
    page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.type("s")
    assert styles(zone(page)) == [[HEAD, False, None, False], [WORD, True, YELLOW, False]], styles(zone(page))
    button(page, "Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Ligne modifiée")

    # the PDF read again: the text changed, the styles on the same letters
    spans = [(s["text"], bool(s.get("strike")), s.get("highlight")) for s in _line(page, FIXED)["spans"]]
    assert spans == [(HEAD, False, None), (WORD, True, YELLOW)], spans
    yellow = fills(YELLOW)
    added = [d["rect"] for d in strokes() if _key(d["rect"]) not in origin]
    assert len(strokes()) == before + 1 and len(added) == 1 and len(yellow) == 1, \
        ("a line or a fill orphan or missing", strokes(), yellow)
    letters = _letters(FIXED)
    styled = letters[len(HEAD):]
    plain = [c for c in letters[:len(HEAD)] if not c[0].isspace()]
    assert "".join(c[0] for c in styled) == WORD, styled
    for name, r in (("fill", yellow[0]), ("line", added[0])):
        under = lambda c: r.x0 <= (c[1] + c[2]) / 2 <= r.x1  # noqa: E731
        assert all(under(c) for c in styled), (name, r, [c for c in styled if not under(c)])
        assert not any(under(c) for c in plain), (name, r, [c for c in plain if under(c)])
