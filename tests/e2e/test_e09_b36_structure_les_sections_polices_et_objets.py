"""Structure: inside « Polices » and « Objets », a second fold of 18 px high has to be clicked.

Recette 09, point 16 (« toute cible cliquable mesure 32 px au moins de haut ») and point 4
(Structure in sections that fold, as the mock-up: the header of the section, 40 px high, is
the one target that unfolds it). Once the section « Polices » or « Objets » is unfolded by
its header, its content is still hidden behind a native ``<details>`` whose ``<summary>``
repeats the summary of the header (« 1 police », « Détail du fichier ») and measures
287 x 18 px: a second click, on a target under 32 px, to read the list. The existing test
of the 32 px (test_e09_atelier.py) only looks at the bar, the rail, the zoom pill, the
commands and the thumbnails.

Expected: every target of the panel Structure that can be clicked is 32 px high at least.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_SMALL = """() => [...document.querySelectorAll(
        '#panel-structure button, #panel-structure summary, #panel-structure [role=button], #panel-structure a[href]')]
    .filter((b) => b.getClientRects().length && !b.disabled)
    .map((b) => [(b.getAttribute('aria-label') || b.textContent).trim().replace(/\\s+/g, ' '), b.getBoundingClientRect()])
    .filter(([, r]) => r.height < 31.5)
    .map(([n, r]) => n + ' ' + Math.round(r.width) + 'x' + Math.round(r.height))"""


def test_every_target_of_the_sections_polices_and_objets_is_32_px_high(page, ui):
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    ui.open_section(page, "Polices")
    ui.open_section(page, "Objets")

    small = page.evaluate(_SMALL)

    assert not small, f"targets under 32 px high in the panel Structure: {small}"
