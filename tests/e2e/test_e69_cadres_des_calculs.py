"""Step 69, recette point 8 in Chromium: the frames of the fields of a calculation.

The fields a calculation reads (inputs) get a dashed blue frame (#378ADD, 2 px), the fields it fills
(results) a solid green one (#3B6D11, 2 px) with a badge « fx » at the top right; a click on a result
lights the background of its inputs (#EAF3DE), a second click puts it out. A field of no calculation
has no frame. The inputs and results come from the analysis (``calculations`` of GET /api/javascript),
so the frames show with the JavaScript blocked and for the usual calculations the editor makes itself.
The option « Encadrer les champs de calcul » of « Options », ticked by default and kept between two
launches, shows or hides them. The frames are a display only: no request writes anything when they
show, light or go, and the print view is made of the images of the server.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect

from fixtures import e68_pdfs as f

BLUE = "rgb(55, 138, 221)"
GREEN = "rgb(59, 109, 17)"
LIGHT = "rgb(234, 243, 222)"

FRAMES = """() => Object.fromEntries([...document.querySelectorAll('#form-layer .e08f-field')].map((c) => {
  const box = c.closest('.e08f-box') || c;
  const s = getComputedStyle(box);
  return [c.e08Field.name, {style: s.outlineStyle, width: s.outlineWidth, color: s.outlineColor,
                            back: s.backgroundColor}];
}))"""


def _open(page, ui, data, name, count):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("(n) => document.querySelectorAll('#form-layer .e08f-field').length >= n", arg=count)
    page.wait_for_function("() => window.EditorJavascript && EditorJavascript.state()"
                           " && (EditorJavascript.state().calculations || []).length > 0")
    page.wait_for_function("() => document.querySelector('#form-layer .e69-result')")


def _stored_frames_setting(expected, timeout=10.0):
    """The setting as options.json holds it (EDITEUR_PDF_PREFERENCES, a folder of the test)."""
    path = Path(os.environ["EDITEUR_PDF_PREFERENCES"]).parent / "options.json"
    deadline = time.monotonic() + timeout
    while True:
        try:
            got = json.loads(path.read_text(encoding="utf-8")).get("reglages", {}).get("encadrer_calculs")
        except (OSError, ValueError):
            got = None
        if got == expected:
            return
        assert time.monotonic() < deadline, f"options.json holds encadrer_calculs={got}, {expected} expected"
        time.sleep(0.05)


def _badges(page):
    return page.locator("#form-layer .e69-fx")


def _assert_frames(page, inputs, results, free):
    got = page.evaluate(FRAMES)
    bad = []
    for name in inputs:
        if (got[name]["style"], got[name]["width"], got[name]["color"]) != ("dashed", "2px", BLUE):
            bad.append(("input", name, got[name]))
    for name in results:
        if (got[name]["style"], got[name]["width"], got[name]["color"]) != ("solid", "2px", GREEN):
            bad.append(("result", name, got[name]))
    for name in free:
        if got[name]["style"] != "none":
            bad.append(("free", name, got[name]))
    assert not bad, bad


def _assert_badges_at_top_right(page, results):
    where = page.evaluate("""() => [...document.querySelectorAll('#form-layer .e69-fx')].map((b) => {
      const r = b.getBoundingClientRect();
      const hit = [...document.querySelectorAll('#form-layer .e69-result')].find((x) => {
        const f = x.getBoundingClientRect();
        return Math.abs(r.left + r.width * 0.75 - f.right) < 2 && Math.abs(r.top + r.height / 2 - f.top) < 2; });
      return [b.textContent, hit ? (hit.e08Field || hit.querySelector('.e08f-field').e08Field).name : null]; })""")
    assert sorted(where) == sorted(["fx", n] for n in results), where


def test_inputs_blue_results_green_with_fx_and_a_free_field_without_frame_javascript_blocked(page, ui):
    _open(page, ui, f._form(f.OUTPUTS, extra_inputs=("note_libre",)), "cadres.pdf", 11)
    expect(page.locator("#js-banner")).to_be_visible()   # the JavaScript stays blocked
    assert page.evaluate("EditorJavascript.state().allowed") is False
    _assert_frames(page, f.INPUTS, f.OUTPUTS, ["note_libre"])
    expect(_badges(page)).to_have_count(3)
    _assert_badges_at_top_right(page, f.OUTPUTS)


def test_a_click_on_a_result_lights_its_inputs_a_second_one_puts_them_out_and_typing_goes_on(page, ui):
    _open(page, ui, f.human_scripts_pdf(), "eclairage.pdf", 10)
    writes = []
    page.on("request", lambda r: writes.append(urlparse(r.url).path) if r.method != "GET" else None)
    result = page.locator("#form-layer").get_by_label("produit_b4_l4", exact=True)
    result.click(force=True)   # a read only result: a disabled control
    lit = ["produit_b4_l1", "produit_b4_l2", "produit_b4_l3"]
    page.wait_for_function("() => document.querySelectorAll('#form-layer .e69-lit').length === 3")
    got = page.evaluate(FRAMES)
    assert [n for n in got if got[n]["back"] == LIGHT] == lit, got
    # an input stays an input: it takes the text, and keeps its frame while lit
    field = page.locator("#form-layer").get_by_label("produit_b4_l1", exact=True)
    field.fill("7")
    expect(field).to_have_value("7")
    assert page.evaluate(FRAMES)["produit_b4_l1"]["back"] == LIGHT
    # the field with the caret keeps the outline of the focus; its frame comes back once left
    assert page.evaluate(FRAMES)["produit_b4_l1"]["color"] != BLUE
    field.evaluate("(e) => e.blur()")
    _assert_frames(page, f.INPUTS, f.OUTPUTS, [])
    # a second click puts it out
    result.click(force=True)
    page.wait_for_function("() => !document.querySelector('#form-layer .e69-lit')")
    assert [n for n, v in page.evaluate(FRAMES).items() if v["back"] == LIGHT] == []
    # another result lights its own inputs only
    page.locator("#form-layer").get_by_label("ecart_b5_l3_inv1", exact=True).click(force=True)
    page.wait_for_function("() => document.querySelectorAll('#form-layer .e69-lit').length === 2")
    got = page.evaluate(FRAMES)
    assert sorted(n for n in got if got[n]["back"] == LIGHT) == ["ecart_b5_l1_inv1", "ecart_b5_l2_inv1"]
    # nothing of the frames went to the server: only the value typed was written (and the text
    # layer read again, a POST that reads)
    assert set(writes) <= {"/api/overlay/field", "/api/textlayer/list"}, writes


def test_the_usual_calculations_of_the_editor_are_framed(page, ui):
    _open(page, ui, f.simple_calculate_pdf(), "usuels.pdf", 11)
    results = ["somme", "produit", "moyenne", "minimum", "maximum", "fois", "moins", "divise"]
    _assert_frames(page, ["a", "b", "c"], results, [])
    expect(_badges(page)).to_have_count(8)
    _assert_badges_at_top_right(page, results)


def test_a_zoom_and_a_new_revision_keep_the_frames(page, ui):
    _open(page, ui, f.human_scripts_pdf(), "zoom.pdf", 10)
    before = page.evaluate("document.querySelector('#form-layer .e69-result').getBoundingClientRect().width")
    page.locator("#btn-zoom-in").click()
    page.wait_for_function("(w) => document.querySelector('#form-layer .e69-result')"
                           ".getBoundingClientRect().width > w + 5", arg=before)
    _assert_frames(page, f.INPUTS, f.OUTPUTS, [])
    expect(_badges(page)).to_have_count(3)
    _assert_badges_at_top_right(page, f.OUTPUTS)
    # a value typed makes a new revision, the layer is read again
    revision = page.evaluate("Editor.state.doc.revision")
    field = page.locator("#form-layer").get_by_label("produit_b4_l2", exact=True)
    field.fill("3")
    field.press("Enter")
    page.wait_for_function("(r) => Editor.state.doc.revision > r", arg=revision)
    page.wait_for_timeout(300)
    field.evaluate("(e) => e.blur()")
    _assert_frames(page, f.INPUTS, f.OUTPUTS, [])
    expect(_badges(page)).to_have_count(3)


def test_the_option_hides_the_frames_at_once_and_is_kept_at_the_next_launch(page, ui):
    _open(page, ui, f.human_scripts_pdf(), "option.pdf", 10)
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    box = page.locator("#panel-slot").get_by_role("checkbox", name="Encadrer les champs de calcul", exact=True)
    expect(box).to_be_checked()
    box.uncheck()
    page.wait_for_function("() => !document.querySelector('#form-layer .e69-result, #form-layer .e69-input')")
    expect(_badges(page)).to_have_count(0)
    _assert_frames(page, [], [], [*f.INPUTS, *f.OUTPUTS])
    _stored_frames_setting(False)
    # the next launch reads it again: no frame
    page.reload()
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('encadrer_calculs') === false")
    ui.open_bytes(page, "option.pdf", f.human_scripts_pdf())
    ui.wait_open(page, "option.pdf", 1)
    page.wait_for_function("() => document.querySelectorAll('#form-layer .e08f-field').length >= 10")
    page.wait_for_function("() => window.EditorJavascript && EditorJavascript.state()")
    page.wait_for_timeout(300)
    expect(page.locator("#form-layer .e69-result, #form-layer .e69-input")).to_have_count(0)
    # ticked again: the frames come back without reloading
    page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Options", exact=True).click()
    box = page.locator("#panel-slot").get_by_role("checkbox", name="Encadrer les champs de calcul", exact=True)
    expect(box).not_to_be_checked()
    box.check()
    page.wait_for_function("() => document.querySelectorAll('#form-layer .e69-result').length === 3")
    _stored_frames_setting(True)
    _assert_frames(page, f.INPUTS, f.OUTPUTS, [])
