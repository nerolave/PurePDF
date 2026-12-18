"""Step 09, style pass of lot A: the rail never shows the number of fields on "Formulaire".

Recipe point 4: "panneau « Formulaire » vers Formulaire, avec le nombre de champs en pastille sur
le rail" (and "pastille du nombre de caviardages en attente" on Structure). Mock-up (src/B.html,
rail): ``Formulaire<span class="n">15</span>``, ``.rail .n{position:absolute;right:6px;top:3px;
font:700 10px/15px var(--mono);min-width:15px;border-radius:8px;background:var(--accent);
color:var(--accent-on)}``: an amber pill at the top right of the button, in every capture B-*.png.
The application creates the pill hidden (core.js, ``badge.hidden = true``) and offers
``Editor.setTaskBadge(task, n)``, but no script calls it: with a document of 8 fields, page of
the form shown and task Formulaire open, the button of the rail carries no number.

Expected: with the six page document of the tests (8 fields, all on page 3) and page 3 shown, the
button "Formulaire" of the rail shows a pill reading 8, on the accent (--accent, text --accent-on):
since step 56 the accent of the light theme is « Bleu électrique » by default, the amber of the
mock-up being the accent « Ambre ».
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_PILL = """() => {
  const button = document.querySelector('#rail button[data-task="formulaire"]');
  const pill = button && Array.from(button.querySelectorAll('.n')).find((e) => e.getClientRects().length);
  if (!pill) return null;
  const cs = getComputedStyle(pill);
  const probe = document.createElement('span');
  document.body.appendChild(probe);
  probe.style.color = 'var(--accent)';
  const accent = getComputedStyle(probe).color;
  probe.style.color = 'var(--accent-on)';
  const on = getComputedStyle(probe).color;
  probe.remove();
  return {text: pill.textContent.trim(), background: cs.backgroundColor, colour: cs.color, accent, on};
}"""


def test_rail_shows_the_number_of_fields_on_formulaire(page, ui):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    page.locator('.thumb[data-page="2"]').click()
    ui.open_task(page, "Formulaire")
    # precondition: the panel of the form lists the 8 fields of page 3 (6 texts, 2 check boxes)
    fields = page.locator("#panel-form input")
    fields.first.wait_for(state="visible")
    assert fields.count() == 8, f"the form panel lists {fields.count()} fields, 8 expected"
    got = page.evaluate(_PILL)
    assert got is not None, ("no number shown on the button Formulaire of the rail; mock-up: a pill "
                             ".n with the number of fields, background of the accent")
    assert got["text"] == "8", f"pill of Formulaire: {got['text']!r}, 8 fields in the document"
    # the default accent of the light theme (step 56): « Bleu électrique », white text
    assert got["background"] == "rgb(31, 99, 240)" and got["colour"] == "rgb(255, 255, 255)", got
    assert got["background"] == got["accent"] and got["colour"] == got["on"], got
