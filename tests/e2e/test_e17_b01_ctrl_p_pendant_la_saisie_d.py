"""Defect B01: Ctrl+P or "Imprimer" while typing in a Formulaire text field prints the page without the value shown.

Recette 17, point 6: the print view carries the current document as shown, unsaved changes
included. A text field of the Formulaire panel writes its value on "change" (leaving the
field); Ctrl+S, Ctrl+O and the buttons first write the field being typed (formulaire.js,
holdUntilWritten, after the defect of test_e03_formulaire_ctrl_s_oublie_la_saisie.py), but
Ctrl+P and the button Imprimer did not: the images of the print view are asked at the revision before the value,
so the sheet goes to the printer without the name the field shows.
Expected: the image printed for page 1 is that of the page holding the value typed.
"""

from __future__ import annotations

import base64
import re

import pytest

from fixtures import e03_pdfs

COUNTER = """() => {
  window.__prints = [];
  window.print = () => {
    const v = document.getElementById('print-view');
    window.__prints.push(v ? [...v.querySelectorAll('img')].map((i) => i.getAttribute('src')) : []);
  };
}"""

FETCH = """async (url) => {
  const bytes = new Uint8Array(await (await fetch(url)).arrayBuffer());
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}"""


class PreconditionError(Exception):
    pass


@pytest.mark.parametrize("how", ["ctrl_p", "button"])
def test_print_from_a_form_field_prints_the_value_typed(page, ui, how):
    page.evaluate(COUNTER)
    ui.open_bytes(page, "formulaire.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire.pdf", 2)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    panel.get_by_label("nom").click()
    page.keyboard.type("Jeanne Martin")
    if panel.get_by_label("nom").input_value() != "Jeanne Martin":
        raise PreconditionError("the field does not show the value typed")

    if how == "ctrl_p":
        page.keyboard.press("Control+p")
    else:
        page.locator("#btn-print").click()
    page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
    try:
        page.wait_for_function("window.__prints.length >= 1", timeout=10000)
    except Exception:
        # before the fix, the click on the button left the field: the write then changed
        # the document during the preparation and nothing was printed
        notes = page.locator("#messages, .toast, [role=status]").all_inner_texts()
        raise AssertionError(f"nothing printed within 10 s after {how}; messages: {notes}")
    page.wait_for_timeout(300)  # a second, unwanted call would come in this time
    prints = page.evaluate("window.__prints")
    assert len(prints) == 1, f"window.print called {len(prints)} times after {how}"
    srcs = prints[0]
    printed_rev = int(re.search(r"[?&]rev=(\d+)", srcs[0]).group(1))
    # a write landing after the print is the defect itself: the sheet left without the value
    page.wait_for_timeout(500)
    after = page.evaluate("Editor.state.doc.revision")
    assert after == printed_rev, (
        f"printed at revision {printed_rev}, the value typed was written after, at revision {after}")
    # the server renders the current document: read at once, it is the image printed
    printed = base64.b64decode(page.evaluate(FETCH, srcs[0]))

    # the value is written once the field is left: the page image of that revision is the
    # page as the field shows it
    page.keyboard.press("Tab")
    page.wait_for_timeout(800)
    holding = page.evaluate("Editor.state.doc.revision")
    current = base64.b64decode(page.evaluate(FETCH, re.sub(r"rev=\d+", f"rev={holding}", srcs[0])))
    if not current.startswith(b"\x89PNG"):
        raise PreconditionError(f"page image at revision {holding} not read")
    same = printed == current  # bytes compared outside the assert: its diff of 30 kB never ends
    assert same, (
        f"printed at revision {printed_rev}, the value typed is written at revision {holding}: "
        "the sheet does not carry the name shown in the field")
