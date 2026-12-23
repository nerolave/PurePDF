"""The keyboard focus shows nothing on the switch « Tourner toutes les pages » nor on « Autre couleur ».

Recette 09, point 16 (keyboard navigation, the focus visible) and the mock-up (src/B.html:
``:focus-visible{outline:2px solid var(--accent);outline-offset:2px}`` on every control).
app.css takes the outline away from every input of the panel and of the windows
(``:where(#side, dialog) :where(input, select, textarea):focus{outline:0;box-shadow:inset 0 0
0 2px var(--accent)}``) and replaces it by an inner ring; the switch (``.pages-all input``) and
the fourth ink disc of the Signature window (``.sws input[type=color]:not(.is-on)``) set their
own box-shadow, which wins: reached by Tab they are drawn exactly as when they are not
focused, in both themes. Measured: outline « none 0px », box-shadow the 1 px line of rest.

Expected: the pixels around the control differ between focused by the keyboard and not
focused (any visible mark of the focus is accepted).
"""

from __future__ import annotations

from playwright.sync_api import expect

import test_e09_captures_aide as aide

_CLIP = """(el) => { const r = el.getBoundingClientRect();
  return {x: Math.max(0, r.left - 6), y: Math.max(0, r.top - 6), width: r.width + 12, height: r.height + 12}; }"""


def _open(page, ui):
    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    page.wait_for_function("document.getElementById('page-image').complete")


def _focus_shows(page, control) -> bool:
    """True when the control, focused by the keyboard, is not drawn as when it is not focused."""
    assert control.evaluate("(el) => el === document.activeElement && el.matches(':focus-visible')"), \
        "the control is not the one the keyboard focused"
    page.mouse.move(400, 300)  # no hover on the control
    clip = control.evaluate(_CLIP)
    focused = page.screenshot(clip=clip)
    control.evaluate("(el) => el.blur()")
    page.wait_for_timeout(100)
    rest = page.screenshot(clip=clip)
    return focused != rest


def test_switch_tourner_tout_le_document_shows_the_keyboard_focus(page, ui):
    _open(page, ui)
    ui.open_task(page, "Pages")
    page.get_by_role("button", name="Tourner à droite", exact=True).focus()
    page.keyboard.press("Tab")
    switch = page.locator("#pages-rotate-all")
    expect(switch).to_be_focused()  # the decor: Tab reaches the switch after « Tourner à droite »

    assert _focus_shows(page, switch), (
        "the switch « Tourner toutes les pages », focused by Tab, is drawn exactly as at rest "
        "(outline " + switch.evaluate("(el) => { el.focus(); const s = getComputedStyle(el); "
                                      "return s.outlineStyle + ' ' + s.outlineWidth + ', box-shadow ' + s.boxShadow; }") + ")")


def test_disc_autre_couleur_of_signature_shows_the_keyboard_focus(page, ui):
    _open(page, ui)
    dialog = ui.signature_tab(page, "Dessiner")
    dialog.get_by_role("button", name="Encre bleue", exact=True).focus()
    page.keyboard.press("Tab")
    disc = dialog.locator("input[type=color]:visible")
    expect(disc).to_have_count(1)
    expect(disc).to_be_focused()  # the decor: Tab reaches the colour field after the three inks

    assert _focus_shows(page, disc), (
        "the disc « Autre couleur » of the Signature window, focused by Tab, is drawn exactly as at rest")


# Every control that the keyboard can reach in a place, marked so that it can be found again.
_MARK = """(root) => [...document.querySelectorAll(root)].flatMap((r) => [...r.querySelectorAll(
        'button, input, select, textarea, summary, a[href], [tabindex]:not([tabindex="-1"])')])
    .filter((c) => !c.disabled && c.tabIndex >= 0 && c.getClientRects().length
                   && getComputedStyle(c).visibility !== 'hidden')
    .map((c, i) => { c.dataset.focusProbe = String(i);
                     return (c.getAttribute('aria-label') || c.title || c.textContent || c.id || c.type || c.tagName)
                            .trim().replace(/\\s+/g, ' ').slice(0, 40); })"""


def _unseen(page, root):
    """The controls under root whose keyboard focus does not change a pixel around them."""
    names = page.evaluate(_MARK, root)
    unseen = []
    for i, name in enumerate(names):
        control = page.locator(f"[data-focus-probe='{i}']")
        page.keyboard.press("Shift")  # the last gesture is a key: a focus by script is :focus-visible
        control.evaluate("(el) => el.focus()")
        if not control.evaluate("(el) => el === document.activeElement && el.matches(':focus-visible')"):
            continue
        if not _focus_shows(page, control):
            unseen.append(name)
    page.evaluate("() => document.querySelectorAll('[data-focus-probe]')"
                  ".forEach((c) => delete c.dataset.focusProbe)")
    return unseen


def test_every_control_of_the_panel_and_of_signature_shows_the_keyboard_focus(page, ui):
    """The sweep of the same rule: every control of each task and of the Signature window."""
    _open(page, ui)
    unseen = {}
    for task in ("Pages", "Ajouter", "Annoter", "Corriger", "Formulaire", "Structure", "Convertir"):
        ui.open_task(page, task)
        if task == "Structure":  # every section unfolded, its content reached too
            for section in page.locator("#panel-structure .acc-h").all_inner_texts():
                ui.open_section(page, section.strip())
        unseen[task] = _unseen(page, "#side")
    for way in ("Image", "Dessiner", "Saisir son nom"):
        dialog = ui.signature_tab(page, way)
        unseen["Signature " + way] = _unseen(page, "dialog[open]")
        page.keyboard.press("Escape")
        page.wait_for_timeout(100)
    unseen = {place: names for place, names in unseen.items() if names}

    assert not unseen, f"controls whose keyboard focus is drawn as at rest: {unseen}"
