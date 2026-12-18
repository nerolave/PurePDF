"""Step 28, point 10: typing at the caret, without any selection, is unchanged by B10.

The letters typed at a caret take the formatting they took at step 27: the one of the letter next to the
caret, or the one set at the caret by Ctrl+G, Ctrl+I, Ctrl+U or a setting of the panel (with no selection a
setting of the panel goes to the whole text, recette 27). In a case of « Texte » and in an open block of
« Modifier le paragraphe », read on screen and, for the case, in the PDF after « Valider ».

These tests pass on the code before the step (eb945c1) as after it: they guard what B10 must not change.
"""

from __future__ import annotations

from fixtures import e24_pdfs
from test_e24_pinceau_page import open_block, tool, zone
from test_e24_pinceau_page import open_doc as open_pinceau
from test_e27_pinceau_texte import arm, bar, lay, open_doc, spans
from test_e28_frappe_sur_selection import (field, holding, is_bold, is_italic, select, validate_block, validate_case,
                                           written, zone_spans)


def test_case_caret_takes_the_letter_next_to_it_then_ctrl_i_and_ctrl_u_at_the_caret(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "abc def")
    for _ in range(3):
        page.keyboard.press("Shift+ArrowLeft")
    bar(page).get_by_role("button", name="Gras", exact=True).click()
    field(case).press("End")
    field(case).press("ArrowLeft")
    page.keyboard.type("Q")  # inside the bold passage: bold
    field(case).press("End")
    field(case).press("Control+i")
    page.keyboard.type("it")  # Ctrl+I at the caret: bold and italic
    field(case).press("Control+u")
    page.keyboard.type("uu")  # then Ctrl+U: underlined as well
    shown = spans(case)
    assert [(s[0], s[3], s[4], s[5]) for s in shown] == [
        ("abc ", False, False, False), ("deQf", True, False, False), ("it", True, True, False),
        ("uu", True, True, True)], shown
    validate_case(page)
    assert is_bold(written(0, "deQf")) and not is_italic(written(0, "deQf")), written(0, "deQf")
    it = written(0, "it")
    assert is_bold(it) and is_italic(it), it
    assert not is_bold(written(0, "abc")), written(0, "abc")


def test_case_panel_setting_without_selection_then_typing_at_the_caret(page, ui):
    open_doc(page, ui)
    arm(page, ui)
    case = lay(page, 0.2, 0.2, "Un deux")
    bar(page).get_by_label("Taille").fill("20")  # no selection: the whole text
    field(case).press("End")
    page.keyboard.type(" trois")
    shown = spans(case)
    assert [(s[0], s[2]) for s in shown] == [("Un deux trois", 20.0)], shown
    validate_case(page)
    assert abs(written(0, "Un deux trois")["size"] - 20) < 0.1, written(0, "Un deux trois")


def test_paragraph_block_caret_inside_a_passage_then_ctrl_u_at_the_caret(page, ui):
    open_pinceau(page, ui, "pinceau.pdf", e24_pdfs.build(), pages=2)
    tool(page, ui, "Modifier le paragraphe")
    open_block(page, 0, "Une phrase")
    important = holding(zone_spans(page), "Important")
    select(page, zone(page), "portant", 0)  # a caret between « Im » and « portant »
    page.keyboard.type("W")
    shown = zone_spans(page)
    assert holding(shown, "ImWportant")[1:] == important[1:], (shown, important)
    page.keyboard.press("Control+u")
    page.keyboard.type("uu")
    uu = holding(zone_spans(page), "uu")
    assert uu[0] == "uu" and uu[5] is True and uu[1:5] == important[1:5], zone_spans(page)
    validate_block(page)
    imw = written(0, "ImW")
    assert is_bold(imw) and abs(imw["size"] - 14) < 0.2, imw
    assert not is_bold(written(0, "Une phrase")), written(0, "Une phrase")
