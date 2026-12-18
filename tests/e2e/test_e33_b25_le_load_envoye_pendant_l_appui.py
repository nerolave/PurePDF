"""Step 33, B25 (review of B23): a human press on a field survives a redraw asked during the press.

The human presses at a place of the screen, not on an element kept in memory. formprep.js chooses
the field at the mousedown (startDrag) and, while the button is held, ``draw`` redraws nothing
(``if (drag) return``): a load of the page image during the press leaves the node under the
pointer in place, and the release draws the layer once. The test checks that very node: the same
one, still attached, before and after the load sent during the press; then the field is chosen.
"""

from __future__ import annotations

from playwright.sync_api import expect

from test_e29_b02_reponse_tardive_garde_le_choix import LAYER, _chosen, _click_box, _two_fields


def test_a_press_on_a_field_keeps_its_node_through_a_redraw_asked_during_the_press(page, ui):
    _two_fields(page, ui)
    # Texte2 chosen first, so that only the press can choose Texte1
    _click_box(page, "Texte2")
    page.wait_for_function("document.querySelector('#formprep-layer .e29-sel')?.dataset.name === 'Texte2'",
                           timeout=5000)
    page.wait_for_timeout(300)
    if _chosen(page) != "Texte2":
        raise RuntimeError(f"precondition: Texte2 chosen expected, read {_chosen(page)}")
    expect(page.locator(f'{LAYER} .e29-field[data-name="Texte1"]')).to_be_visible()
    at = page.evaluate("""() => { const r = document.querySelector('#formprep-layer .e29-field[data-name="Texte1"]')
                                   .getBoundingClientRect(); return [r.x + 20, r.y + r.height / 2]; }""")
    page.mouse.move(*at)
    page.mouse.down()
    # the node under the pointer once pressed (the press itself chose Texte1 and drew the layer)
    page.evaluate("([x, y]) => { window.__b25 = document.elementFromPoint(x, y).closest('.e29-field'); }", at)
    page.evaluate("document.querySelector('#page-image').dispatchEvent(new Event('load'))")
    kept = page.evaluate("""([x, y]) => {
      const now = document.elementFromPoint(x, y).closest('.e29-field');
      return { same: !!window.__b25 && now === window.__b25, attached: !!window.__b25 && window.__b25.isConnected,
               name: window.__b25 && window.__b25.dataset.name };
    }""", at)
    page.mouse.up()
    page.wait_for_function("document.querySelector('#formprep-layer .e29-sel')?.dataset.name === 'Texte1'",
                           timeout=5000)
    page.wait_for_timeout(300)
    faults = []
    if kept["name"] != "Texte1":
        faults.append(f"the node under the pressed pointer is {kept['name']!r}, not Texte1")
    if not (kept["same"] and kept["attached"]):
        faults.append(f"the load during the press replaced the node under the pointer: {kept}")
    if _chosen(page) != "Texte1":
        faults.append(f"the field chosen is {_chosen(page)}, not Texte1")
    if page.locator(f"{LAYER} .e29-sel").count() != 1:
        faults.append("more than one field is chosen")
    assert not faults, faults
