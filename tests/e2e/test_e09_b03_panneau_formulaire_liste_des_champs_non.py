"""Step 09, style pass of lot A: the list of the panel "Formulaire" keeps the look of before the
redesign.

Mock-up (src/B.html, state #formulaire, capture B-clair-formulaire.png): the list starts with
``<div class="frm-h"><span class="cap">Page 3</span><span class="lb">15 champs</span></div>``:
the page as a small capital title (.cap: 11 px, weight 600, uppercase, colour --muted) and, at
its right, the number of fields (.lb: 12 px, colour --muted); every field is ``label.fr`` with
its name in ``.lb`` (12 px, colour --muted), 4 px over the input, a field every 62.8 px.
The application: the page in an h3 of 13 px, weight 700, not in capitals; no number of fields;
the names of the fields in 13 px, colour of the text, 2 px over the input, a field every 60.2 px;
a check box in a row of 18 px (32 px in the mock-up, ``.choices label``).

Expected: on the page of the form, the title of the page, the number of fields ("8 champs" for
the document of the tests, 8 fields on page 3) and the names of the fields have the font size,
weight, capitals and colour of the mock-up, and the fields its pitch within 1 px.
"""

from __future__ import annotations

import test_e09_captures_aide as aide
from test_e09_style import AMBRE_JS

_FORM = """(root) => {
  const top = document.querySelector(root);
  const visible = (e) => e.getClientRects().length > 0;
  const own = (e) => Array.from(e.childNodes).filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
  const all = Array.from(top.querySelectorAll('*')).filter(visible);
  const style = (e) => {
    if (!e) return null;
    const cs = getComputedStyle(e);
    return {'font-size': cs.fontSize, 'font-weight': cs.fontWeight, 'text-transform': cs.textTransform, 'color': cs.color};
  };
  const page = all.find((e) => own(e) === 'Page 3');
  const count = all.find((e) => /^\\d+ champs?$/.test(own(e)));
  const first = all.find((e) => own(e) === 'Nom'), second = all.find((e) => own(e) === 'Prénom');
  const input = first && first.parentElement.querySelector('input');
  const box = all.find((e) => e.tagName === 'INPUT' && e.type === 'checkbox');
  const row = box && box.closest('label');
  return {
    boxRow: row ? row.getBoundingClientRect().height : null,
    boxAccent: box ? getComputedStyle(box).accentColor : null,
    page: style(page), count: count ? own(count) : null, countStyle: style(count), label: style(first),
    pitch: first && second ? second.getBoundingClientRect().top - first.getBoundingClientRect().top : null,
    over: first && input ? input.getBoundingClientRect().top - first.getBoundingClientRect().bottom : null,
  };
}"""


def test_form_panel_has_the_look_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.evaluate(AMBRE_JS)  # step 56: the mock-up draws the accent « Ambre », the application is blue by default
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    page.locator('.thumb[data-page="2"]').click()
    ui.open_task(page, "Formulaire")
    fields = page.locator("#panel-form input")
    fields.first.wait_for(state="visible")
    # precondition: the panel lists the 8 fields of page 3
    assert fields.count() == 8, f"the form panel lists {fields.count()} fields, 8 expected"
    got = page.evaluate(_FORM, "#side")
    assert got["page"] and got["label"], f"precondition: the title Page 3 and the field Nom are shown: {got}"
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        aide.open_mockup(mock, "formulaire", "clair")
        want = mock.evaluate(_FORM, ".pview:not([hidden])")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want["page"] and want["count"] == "15 champs" and want["label"], want
    gaps = []
    for name in ("page", "label"):
        for prop, value in want[name].items():
            if got[name][prop] != value:
                gaps.append(f"{'title of the page' if name == 'page' else 'name of a field'} [{prop}]: "
                            f"app {got[name][prop]}, mock-up {value}")
    if got["count"] != "8 champs":
        gaps.append(f"number of fields: app {got['count']!r}, expected '8 champs' "
                    f"(mock-up: {want['count']!r}, {want['countStyle']})")
    elif got["countStyle"] != want["countStyle"]:
        gaps.append(f"number of fields [style]: app {got['countStyle']}, mock-up {want['countStyle']}")
    for name, label in (("pitch", "from one field to the next"), ("over", "between the name and its input")):
        if abs(got[name] - want[name]) > 1:
            gaps.append(f"{label}: app {got[name]:g} px, mock-up {want[name]:g} px")
    if got["boxRow"] is None or abs(got["boxRow"] - want["boxRow"]) > 1:
        gaps.append(f"row of a check box [height]: app {got['boxRow']} px, mock-up {want['boxRow']} px")
    if got["boxAccent"] != want["boxAccent"]:
        gaps.append(f"check box [accent-color]: app {got['boxAccent']}, mock-up {want['boxAccent']}")
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
