"""Step 30, B13 of step 29 (recette 30, point 18): « Préparer » lets go of a tool of the other tasks.

Defect: a tool armed in another task (« Texte », « Cocher », « Signature » being placed, « Corriger le
texte ») stayed armed after the rail « Formulaire » then « Préparer »: its pill stayed on the page, and
a click on the page did what the tool does (a case of text laid, the task back to « Ajouter »).

Expected: entering « Préparer » lets the tool go (its pill hidden, its button no longer pressed); a
click on the page with no type pressed lays nothing, and with a type pressed creates only the field;
going back to the tool arms it again as usual.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PILL = "#tool-pill"


def _until(page, expr, arg=None, timeout=10.0):
    """Poll `expr` until true. It may return a promise (Editor.api): page.wait_for_function takes
    a pending promise for a truthy value and returns at once, page.evaluate awaits it."""
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still false after {timeout} s: {expr}")


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return round(box["x"] + x * s), round(box["y"] + y * s)


def _arm(page, ui, tool):
    """Arm the tool as a user does, and give the name its pill shows."""
    if tool == "Signature":
        dialog = ui.signature_tab(page, "Saisir son nom")
        dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
        dialog.get_by_role("button", name="Poser la signature seule").click()
        expect(dialog).to_have_count(0)
        expect(page.locator(".e03-image")).to_have_count(1)
        return "Signature"
    button = ui.command(page, tool)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")
    return {"Corriger le texte": "Corriger le texte"}.get(tool, tool)


@pytest.mark.parametrize("tool", ["Texte", "Cocher", "Signature", "Corriger le texte"])
def test_preparer_lets_go_of_the_tool_armed_before(page, ui, tool):
    ui.open_bytes(page, "outil.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "outil.pdf", 1)
    shown = _arm(page, ui, tool)
    pill = page.locator(PILL)
    expect(pill).to_be_visible()
    if shown not in pill.inner_text():
        raise RuntimeError(f"precondition: the pill of {tool} is shown, read {pill.inner_text()!r}")

    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    expect(page.locator(MODE).get_by_role("button", name="Préparer", exact=True)).to_have_attribute("aria-pressed", "true")
    # the tool is let go: no pill, no button pressed, no signature waiting on the page
    expect(pill).to_be_hidden()
    assert page.locator('.toolbar [aria-pressed="true"]').count() == 0
    expect(page.locator(".e03-image")).to_have_count(0)

    # a click on a word of the page, no type pressed: nothing is laid, nothing chosen
    page.mouse.click(*_at(page, 100, 56))
    page.wait_for_timeout(500)
    assert page.evaluate("Editor.currentTask()") == "formulaire"
    assert page.evaluate("EditorFormPrep.mode()") == "preparer"
    expect(pill).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert not page.locator("#textedit-frame").is_visible()

    # a type pressed: the click creates the field, and only it
    page.locator(TYPES).get_by_role("button", name="Texte", exact=True).click()
    page.mouse.click(*_at(page, 100, 200))
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    assert page.evaluate("Editor.currentTask()") == "formulaire"
    expect(pill).to_be_hidden()
    overlay = page.evaluate("Editor.api('/api/overlay/fields')")
    assert len(overlay["fields"]) == 1, overlay

    # back to the tool: it arms again as usual
    ui.open_task(page, "Ajouter")
    _arm(page, ui, tool)
    expect(pill).to_be_visible()
    assert shown in pill.inner_text()
