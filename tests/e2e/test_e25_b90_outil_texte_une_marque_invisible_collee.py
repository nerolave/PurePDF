"""Step 25, tour 2 ergonomics: an invisible mark pasted in the tool « Texte » is refused unnamed.

Defect: since B80, the tool « Texte » refuses any format or control character (soft hyphen
U+00AD, zero width space U+200B, left to right mark U+200E, tab) with the phrase « Le texte
contient un caractère invisible (marque de sens d'écriture, espace sans largeur…) :
retirez-le. ». A text pasted from a web page or a spreadsheet carries such marks; in Arial
Regular it was written before the step. The text area shows nothing of the mark, and the
phrase neither names it nor says where it is: the user cannot find what to remove. It is the
defect 07/B25 (B49 of step 25) that the step fixed for « Modifier le paragraphe », where a
pasted mark is left out at the paste and a typed one is named by its code.

Expected (any conforming fix): the pasted mark is left out (the text is written, or the area
no longer holds it), or the refusal names the character it asks to remove.
"""

from __future__ import annotations

import unicodedata
from urllib.parse import urlparse

import pytest
from playwright.sync_api import expect

from test_e03_texte import BLOCK, FORMAT, _open, _start_text


class Precondition(Exception):
    """A step before the assertion failed: not the reported defect."""


@pytest.mark.parametrize("mark", ["­", "​", "‎"])
def test_a_pasted_invisible_mark_is_left_out_or_named(page, ui, mark):
    origin = urlparse(page.url)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"],
                                   origin=f"{origin.scheme}://{origin.netloc}")
    _open(page, ui)
    before = page.evaluate("Editor.state.doc.revision")
    area = _start_text(page, ui=ui)
    page.get_by_label("Police").select_option(label="Arial Regular")
    text = "anti" + mark + "constitutionnel"
    page.evaluate("(t) => navigator.clipboard.writeText(t)", text)
    area.focus()
    page.keyboard.press("Control+V")
    pasted = area.evaluate("(e) => e.value")
    if "anti" not in pasted or "constitutionnel" not in pasted:
        raise Precondition(f"the paste did not reach the text area: {pasted!r}")
    errors_before = page.locator(".message.error").count()
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    # either the text is written (block closed, new revision) or a refusal is shown
    page.wait_for_function(
        """([rev, n]) => Editor.state.doc.revision !== rev
             || document.querySelectorAll('.message.error').length > n""",
        arg=[before, errors_before], timeout=10000)
    written = page.evaluate("Editor.state.doc.revision") != before
    if written:
        return
    still = [c for c in area.evaluate("(e) => e.value") if unicodedata.category(c) in ("Cf", "Cc")]
    message = page.locator(".message.error").first.inner_text()
    code = f"{ord(mark):04X}"
    expect(page.locator(BLOCK)).to_be_visible()
    assert not still or code in message.upper(), (
        f"pasted U+{code} kept in the area and refused unnamed: {message!r}")


def test_a_typed_invisible_mark_is_refused_by_its_name(page, ui):
    """The other half of the rule (B90, as B49 for « Modifier le paragraphe »): a mark that
    enters by typing, not by a paste, stays in the area, and the refusal of the engine names
    it (« espace sans largeur ») with its code."""
    _open(page, ui)
    before = page.evaluate("Editor.state.doc.revision")
    area = _start_text(page, ui=ui)
    page.get_by_label("Police").select_option(label="Arial Regular")
    area.focus()
    # since step 27 the field is the editor of richtext.js, whose mark of an empty passage is the
    # zero width space (dropped from the text sent, as in « Modifier le paragraphe »): the typed mark
    # is another invisible one, the zero width joiner
    page.keyboard.insert_text("anti" + chr(0x200D) + "constitutionnel")
    if chr(0x200D) not in area.evaluate("(e) => e.value"):
        raise Precondition(f"the typed mark did not reach the text area: {area.evaluate("(e) => e.value")!r}")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    message = page.locator(".message.error").filter(has_text="invisible")
    expect(message.first).to_be_visible(timeout=10000)
    text = message.first.inner_text()
    assert "liant sans largeur" in text and "U+200D" in text, text
    assert page.evaluate("Editor.state.doc.revision") == before
