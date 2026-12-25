"""Step 99-ecrans, ergonomics pass: what the window shows and tells while a table is read, and at its end."""

from __future__ import annotations

import threading

from playwright.sync_api import expect

from fixtures import e33_pdfs as F33
from test_ia_ecrans import cell, dialog, opened, read, readers, scan, tool  # noqa: F401 (readers is a fixture)

LOOK = "b => { const s = getComputedStyle(b); return [s.color, s.backgroundColor, s.opacity, s.borderStyle, s.filter].join('|'); }"
LISTEN = """() => { window.told = [];
  const live = (n) => { const e = n.nodeType === 1 ? n : n.parentElement; return e && e.closest('[aria-live],[role=status],[role=alert]'); };
  new MutationObserver((list) => { for (const m of list) { const zone = live(m.target);
    if (zone) window.told.push(zone.textContent);
    for (const a of m.addedNodes) if (a.nodeType === 1) for (const q of [a, ...a.querySelectorAll('*')])
      if (q.matches('[aria-live],[role=status],[role=alert]')) window.told.push(q.textContent); } })
    .observe(document.body, { subtree: true, childList: true, characterData: true }); }"""


def test_the_buttons_that_do_nothing_yet_look_so(page, server, readers):  # noqa: F811
    """Défaut : pendant la lecture (6 à 30 s), « Copier », « Enregistrer en CSV » et « Écrire dans le PDF » ne
    répondent pas mais gardent l'aspect de boutons actifs, « Écrire dans le PDF » en bleu vif.
    Attendu : un bouton inactif se voit, comme dans la fenêtre « Options » (gris, bord en pointillés)."""
    readers.hold = threading.Event()
    opened(page, server)
    same = []
    names = ("Copier", "Enregistrer en CSV", "Écrire dans le PDF")
    off = {}
    for name in names:
        node = dialog(page).get_by_role("button", name=name, exact=True)
        expect(node).to_be_disabled()   # precondition: it does nothing
        off[name] = node.evaluate(LOOK)
    readers.hold.set()
    expect(cell(page, 1, 0)).to_be_visible()
    page.mouse.move(2, 2)
    page.wait_for_timeout(300)
    for name in names:
        node = dialog(page).get_by_role("button", name=name, exact=True)
        expect(node).to_be_enabled()
        if node.evaluate(LOOK) == off[name]:
            same.append(name)
    assert same == [], "same look, active or not"


def test_the_end_of_a_fast_reading_is_told_to_a_screen_reader(page, server, readers):  # noqa: F811
    """Défaut : à la fin d'une lecture rapide le focus reste sur « Lecture rapide » et aucune zone annoncée ne
    change : un lecteur d'écran se tait, ni « tableau lu », ni le nombre de valeurs à vérifier.
    Attendu (recette 4 et 6) : la fin de la lecture est annoncée, ou le focus passe au tableau."""
    readers.hold = threading.Event()
    opened(page, server)
    expect(dialog(page).get_by_role("button", name="Arrêter")).to_be_visible()
    page.evaluate(LISTEN)
    page.wait_for_timeout(300)
    readers.hold.set()
    expect(cell(page, 1, 0)).to_be_visible()   # precondition: the table is read, with a doubt to tell
    expect(dialog(page).locator("td.ia-doubt")).to_have_count(1)
    page.wait_for_timeout(800)
    told = [t for t in page.evaluate("window.told") if t.strip()]
    on_table = page.evaluate("!!document.activeElement.closest('#ia-dialog .ia-table')")
    assert told or on_table, "nothing is told, the focus stays on the button of the mode"


def test_the_focus_is_not_lost_when_the_deep_reading_starts(page, server, readers):  # noqa: F811
    """Défaut : « Relire en analyse poussée » au clavier disparaît sous le focus ; pendant les 15 à 40 s de la
    lecture, aucun élément n'a le focus et « Arrêter » se cherche depuis le haut de la fenêtre.
    Attendu (recette 6) : le focus passe à un élément visible, « Arrêter » par exemple."""
    read(page, server)
    readers.hold = threading.Event()
    button = dialog(page).get_by_role("button", name="Relire en analyse poussée")
    button.focus()
    expect(button).to_be_focused()   # precondition
    page.keyboard.press("Enter")
    expect(dialog(page).get_by_role("button", name="Arrêter")).to_be_visible()
    page.wait_for_timeout(500)
    where = page.evaluate("document.activeElement.tagName")
    assert where not in ("BODY", "DIALOG"), "no visible element has the focus during the reading"


def test_a_tiny_frame_says_to_change_it(page, server, readers):  # noqa: F811
    """Défaut : un cadre minuscule (16 pixels, zoom à 400 %) répond « La lecture n'a pas abouti. Réessayez. » ;
    « Relire » échoue alors toujours, le cadre étant refusé.
    Attendu (charte R5) : dire que le cadre est trop petit et d'en tracer un autre."""
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    for _ in range(12):
        if page.evaluate("Editor.state.zoom") >= 4:
            break
        page.keyboard.press("Control+=")
        page.wait_for_timeout(250)
    assert page.evaluate("Editor.state.zoom") >= 4   # precondition
    tool(page)
    view = page.locator("#viewer").bounding_box()
    x, y = view["x"] + 300, view["y"] + 300
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 16, y + 16, steps=3)
    page.mouse.up()
    said = dialog(page).get_by_role("alert")
    expect(said).to_be_visible()
    assert not [a for a in readers.asked if a[1] != "find"]   # precondition: refused before any reading
    expect(said).to_contain_text("cadre")
