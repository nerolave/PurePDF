"""Step 49, recette point 7, found by the ergonomics pass of turn 1.

Defect: with no document open, the palette (Ctrl+K) shows « Corriger le texte », « Modifier la
ligne » and « Modifier le paragraphe » as available (no aria-disabled, not greyed), though each
needs a document: Entrée on « Modifier la ligne » or « Modifier le paragraphe » does nothing but
open the task « Corriger » on an empty screen, and « Corriger le texte » arms a tool with no page
to click. The other commands that need a document (Enregistrer, Tourner, Texte, Signature...)
are greyed in the same list.

Expected (point 7): « Une commande indisponible sans document est montrée grisée. » Any fix
that greys them (aria-disabled) or that hides them holds this test; a fix that makes them really
work without a document is not one here, since they correct the text of a page.
"""

from __future__ import annotations

from playwright.sync_api import expect

OPTIONS = "#palette-list [role=option]"
NEEDS_A_DOCUMENT = ["Corriger le texte", "Modifier la ligne", "Modifier le paragraphe"]


def _rows(page):
    return page.evaluate("""() => [...document.querySelectorAll('#palette-list [role=option]')].map(
        (li) => ({name: li.querySelector('span').textContent, disabled: li.getAttribute('aria-disabled') === 'true',
                  color: getComputedStyle(li).color, opacity: getComputedStyle(li).opacity}))""")


def test_correction_commands_are_greyed_in_the_palette_without_a_document(page):
    # precondition, read apart: no document is open, and the palette greys the commands of a document
    assert page.evaluate("Editor.state.doc") is None
    page.keyboard.press("Control+k")
    expect(page.locator('#find-panel[data-mode="commands"]')).to_be_visible()
    rows = {r["name"]: r for r in _rows(page)}
    assert rows["Enregistrer"]["disabled"] and rows["Signature"]["disabled"], rows

    shown_active = [n for n in NEEDS_A_DOCUMENT if n in rows and not rows[n]["disabled"]]
    assert not shown_active, (
        f"commands that need a document shown available without one: {shown_active}; "
        f"rows: {[(n, rows[n]['disabled'], rows[n]['opacity']) for n in NEEDS_A_DOCUMENT if n in rows]}")
