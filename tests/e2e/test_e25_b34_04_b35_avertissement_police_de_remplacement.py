"""Step 25, B34 (04/B35): « Police de remplacement : « Arial » au lieu de « ArialMT » ».

In a PDF whose Arial is partial (subset_fonts), a correction with letters the subset
lacks is written with the whole Arial of Windows; the warning then named the two as two
fonts (« Arial » au lieu de « Arial Regular », then « ArialMT » on the following
corrections), as if the text had changed of font.

Expected: a warning that does not present two names of the same font as two fonts; a
replacement by a font of another family still says « au lieu de ».
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e04_pdfs
from test_e04_selection import activate, click_word, open_pdf


# successes shown so far: a repeated message is one line with its count (core.js notify)
SUCCESSES = ("() => [...document.querySelectorAll('#messages > .message.success')]"
             ".reduce((s, m) => s + Number(m.dataset.count || 1), 0)")


def _correct(page, data, word, new):
    click_word(page, data, word)
    field = page.locator("#textedit-input")
    expect(field).to_have_value(word)
    field.fill(new)
    count = page.evaluate(SUCCESSES)
    field.press("Enter")
    page.wait_for_function(f"({SUCCESSES})() > {count}")


def _substitutions(page):
    return [t for t in page.locator(".message.warning").all_inner_texts() if "Police de remplacement" in t]


def test_same_family_replacement_is_not_named_as_another_font(page, ui):
    data = e04_pdfs.arial_subset_pdf()
    open_pdf(page, ui, "a.pdf", data)
    activate(page, ui=ui)
    _correct(page, data, "Facture", "global")
    data_now = _document_bytes()
    _correct(page, data_now, "global", "Wqkz")
    warnings = _substitutions(page)
    assert warnings, "precondition: no substitution warning at all"
    wrong = [w for w in warnings if "au lieu de" in w]
    assert not wrong, f"two names of the same font shown as two fonts: {wrong!r}"
    assert all("même famille" in w for w in warnings), warnings


def test_other_family_replacement_still_says_au_lieu_de(page, ui):
    data = e04_pdfs.base14_pdf()
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    _correct(page, data, "Facture", "Жук")
    warnings = _substitutions(page)
    assert len(warnings) == 1 and "au lieu de « Helvetica" in warnings[0], warnings


def _document_bytes():
    from app.engine import document
    with document.locked() as doc:
        return doc.tobytes()
