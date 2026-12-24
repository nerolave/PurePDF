"""A copied table holds no formula either (2026-12-24): the rule of the CSV of step 97, in the page.

Found by step 97 (33/B18, 74/B31): the files were protected, not the clipboard, and Excel computes
a cell pasted « =1+1 » from the HTML as from the text."""

from __future__ import annotations

import pytest

from app.engine import tableaux

CASES = ["=1+1", "+cmd|' /C calc'!A0", "-2+3", "@SUM(A1:A2)", "  =1", "\uff1d1+1", "\t=1", "- Loyer", '=HYPERLINK("x")',
         "-12,50", "+3", "-5 %", "-1 200,00 €", "-$1,200.00", "-1'200 CHF", "-1.5E-3", "-", "12,50", "Loyer", "", "a=1"]


@pytest.fixture
def parts(page):
    def of(text):
        return page.evaluate("(t) => Editor.selection.tableParts({rows: [[{text: t, rs: 1, cs: 1}, {text: 'x', rs: 1, cs: 1}]]})",
                             text)
    page.wait_for_function("() => window.Editor && !!Editor.selection")
    return of


def test_the_page_and_the_file_agree_on_what_a_formula_is(parts):
    said = {text: parts(text)["text"].removesuffix("\tx") for text in CASES}
    assert said == {text: tableaux._plain(text) for text in CASES}
    assert said["=1+1"] == "'=1+1" and said["-12,50"] == "-12,50"


def test_the_cell_pasted_with_its_borders_is_a_text_for_excel(parts):
    assert "<td style=\"mso-number-format:'\\@'\">=1+1</td><td>x</td>" in parts("=1+1")["html"]
    assert "mso-number-format" not in parts("-12,50")["html"]


def test_a_formula_after_a_line_break_or_in_a_merged_cell_is_caught(page, parts):
    assert parts("\n=1+1")["text"].startswith("'")
    got = page.evaluate("() => Editor.selection.tableParts({rows: [[{text: '=2', rs: 1, cs: 2}, null]]}).html")
    assert "<td colspan=\"2\" style=\"mso-number-format:'\\@'\">=2</td>" in got
