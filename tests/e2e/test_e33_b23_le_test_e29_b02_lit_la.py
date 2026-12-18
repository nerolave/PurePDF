"""Step 33, B23: the click of a form field in the tests of step 29 survives a redraw of the layer.

formprep.js redraws the whole layer of the fields (``layer.replaceChildren``) at each load of the
page image. In the copy of step 33 that load came after the reply the test of step 29 waits for in
2 runs of 10 (never in 10 on main), and ``_click_box`` read the box of a node the redraw had just
removed (``bounding_box`` gives None: the proof of ``clore`` failed on it). Here the layer is redrawn every few milliseconds while the helper clicks Texte1: the click
must still choose it.
"""

from __future__ import annotations

from test_e29_b02_reponse_tardive_garde_le_choix import _chosen, _click_box, _two_fields

REDRAWS = 60


def test_the_click_of_a_field_survives_redraws_of_the_layer(page, ui):
    _two_fields(page, ui)
    # a storm of redraws, the way the load of #page-image makes them, then quiet
    page.evaluate("""(n) => {
      const img = document.querySelector('#page-image');
      let left = n;
      const tick = () => { img.dispatchEvent(new Event('load')); if (--left > 0) setTimeout(tick, 4); };
      tick();
    }""", REDRAWS)
    _click_box(page, "Texte1")
    page.wait_for_function("document.querySelector('#formprep-layer .e29-sel')?.dataset.name === 'Texte1'",
                           timeout=5000)
    assert _chosen(page) == "Texte1"
