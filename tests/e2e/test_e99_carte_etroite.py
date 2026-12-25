"""Step 99-ecrans, ergonomics pass: the card of « Options » in a narrow window."""

from __future__ import annotations

from options_fenetre import ouvrir, rubrique
from test_ia_ecrans import readers  # noqa: F401 (a fixture)

OUT = """() => { const card = document.querySelector('#ia-card'), end = card.getBoundingClientRect().right;
  return [...card.querySelectorAll('button, .ia-in, .ia-progress span')].filter((n) => n.offsetWidth)
    .map((n) => { const r = document.createRange(); r.selectNodeContents(n);
      return [n.textContent, Math.round(Math.max(n.getBoundingClientRect().right, r.getBoundingClientRect().right) - end)]; }); }"""


def test_the_card_of_the_readers_fits_a_narrow_window(page, server, readers):  # noqa: F811
    """Défaut : dans une fenêtre de 420 pixels, « Désinstaller » et « Téléchargement : 590 Mo sur 1 400 » sortent
    de la carte et sont coupés au bord de la fenêtre « Options ».
    Attendu (recette 1 et 6) : boutons et progression entiers dans la carte."""
    readers.installed = {"rapide"}
    readers.progress["poussee"] = {"done": 590_000_000, "total": 1_400_000_000}
    page.goto(server.page_url)
    ouvrir(page)
    rubrique(page, "Sécurité et mises à jour")
    page.wait_for_timeout(300)
    wide = page.evaluate(OUT)
    assert len(wide) == 4 and all(over <= 0 for _, over in wide), wide   # precondition: whole in a wide window
    page.set_viewport_size({"width": 420, "height": 640})
    page.wait_for_timeout(300)
    assert [one for one in page.evaluate(OUT) if one[1] > 0] == []
