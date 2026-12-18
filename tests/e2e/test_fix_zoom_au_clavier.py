"""Addition of 2026-11-29 (ergonomics review of the owner): Ctrl and plus, Ctrl and minus zoom the
page in and out, on the main keyboard and on the numeric pad, by the steps of the buttons
« Zoom avant » and « Zoom arrière ».

Expected: each key gives the zoom its button gives; at the last step the key does nothing; the
zoom of the browser never takes the key while a document is shown; a field of text keeps the keys.
"""

from __future__ import annotations

import pymupdf
import pytest

from fixtures import e08_formulaires_pdfs as f

IN_KEYS = ["Control+Equal", "Control+Shift+Equal", "Control+NumpadAdd"]
OUT_KEYS = ["Control+Minus", "Control+NumpadSubtract"]


def _pdf() -> bytes:
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page(width=595, height=842).insert_text((60, 90), f"Page {n + 1}", fontsize=22)
    data = doc.tobytes()
    doc.close()
    return data


def _open(page, ui):
    ui.open_bytes(page, "zoom.pdf", _pdf())
    ui.wait_open(page, "zoom.pdf", 2)
    page.evaluate("Editor.setZoom(1)")
    page.evaluate("""() => { window.__keys = [];
      window.addEventListener('keydown', (e) => window.__keys.push([e.key, e.defaultPrevented])); }""")


def _zoom(page) -> float:
    return page.evaluate("Editor.state.zoom")


def _by_button(page, button_id: str, start: float) -> float:
    page.evaluate("z => Editor.setZoom(z)", start)
    page.locator(button_id).click()
    result = _zoom(page)
    page.evaluate("z => Editor.setZoom(z)", start)
    return result


@pytest.mark.parametrize("key", IN_KEYS)
def test_ctrl_plus_zooms_in_as_the_button(page, ui, key):
    _open(page, ui)
    want = _by_button(page, "#btn-zoom-in", 1)
    assert want > 1  # precondition: the button zooms in

    page.keyboard.press(key)

    assert _zoom(page) == want
    assert page.evaluate("window.__keys.filter((k) => k[0] !== 'Control' && k[0] !== 'Shift').every((k) => k[1])"), \
        "the key is taken from the browser"
    page.keyboard.press(key)
    assert _zoom(page) == _by_button(page, "#btn-zoom-in", want)


@pytest.mark.parametrize("key", OUT_KEYS)
def test_ctrl_minus_zooms_out_as_the_button(page, ui, key):
    _open(page, ui)
    want = _by_button(page, "#btn-zoom-out", 1)
    assert want < 1  # precondition: the button zooms out

    page.keyboard.press(key)

    assert _zoom(page) == want
    assert page.evaluate("window.__keys.filter((k) => k[0] !== 'Control').every((k) => k[1])")


def test_a_zoom_between_two_steps_goes_to_the_next_step(page, ui):
    _open(page, ui)
    page.evaluate("Editor.setZoom(1.1)")
    page.keyboard.press("Control+NumpadAdd")
    assert _zoom(page) == 1.25
    page.evaluate("Editor.setZoom(1.1)")
    page.keyboard.press("Control+Minus")
    assert _zoom(page) == 1


def test_the_last_step_stays(page, ui):
    _open(page, ui)
    page.evaluate("Editor.setZoom(8)")
    page.keyboard.press("Control+Equal")
    assert _zoom(page) == 8
    page.evaluate("Editor.setZoom(0.25)")
    page.keyboard.press("Control+Minus")
    assert _zoom(page) == 0.25


def test_without_a_document_the_keys_do_nothing(page):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.keyboard.press("Control+Equal")
    page.keyboard.press("Control+Minus")
    page.wait_for_timeout(200)
    assert errors == []
    assert page.evaluate("Editor.state.doc") is None


def test_a_field_of_text_keeps_the_keys(page, ui):
    ui.open_bytes(page, "types.pdf", f.kinds_pdf())
    ui.wait_open(page, "types.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    page.evaluate("Editor.setZoom(1)")
    page.locator("#panel-form").get_by_label("nom", exact=True).click()

    page.keyboard.press("Control+Minus")
    page.keyboard.press("Control+NumpadAdd")
    page.keyboard.press("Control+NumpadAdd")

    assert _zoom(page) == 1
