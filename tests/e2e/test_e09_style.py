"""Step 09, recipe point 14: the computed styles of the page equal those of the mock-up.

The application (local server, Chromium) and the mock-up B-principal.html (local file,
every other request refused and failing the test) are put in the same state, in the two
themes, at 1440 x 900 and 1024 x 720, and ``getComputedStyle`` is compared element by
element through the table ``MAPPING`` (selector of the application, selector of the
mock-up, properties). Tolerances of the recipe: 1 px on a size, colours equal (same RGBA
components computed), strings equal (fonts, case). The active states (chosen task,
active command row, selected thumbnail) and the hover states (the mouse of Playwright)
are compared too, and, lot B1, the pill of the running tool, the formatting in the panel
(state #edition) and the header of the chosen word (state #mot); lot B2, the Signature
window (state #signature), the window « PDF vers images » (dressed as the window of
#signature, which the mock-up is the only one to draw) and the button « … » of a hovered
thumbnail (shown on the thumbnail of #menu in the mock-up). ``ETATS_A_VENIR`` is empty
since lot B2.

Every difference of a case is gathered in one list, asserted at the end.
"""

from __future__ import annotations

import re

import pytest

import test_e09_captures_aide as aide
from volet_droit import toggle_panel

SIZES = [(1440, 900), (1024, 720)]
THEMES = ["clair", "sombre"]

# (label, selector in the application, selector in the mock-up, properties, how)
# how: "" plain read, "hover" read with the mouse on the element.
# A property ending with "?" compares only its presence (value other than "none").
# A property "::after prop" reads the pseudo element; "panel-bottom-gap" is the distance in px
# from the bottom of the element to the bottom of its view of the panel (.pview: the panel
# less the box of the messages since step 11); "background-on-paper" is the
# background colour laid over the white page (a translucent wash composed into its opaque colour).
BAR_BUTTON_PROPS = ["height", "border-radius", "font-family", "font-size", "color"]
MAPPING = [
    ("barre du haut", "#toolbar", ".top",
     ["height", "background-color", "border-bottom-width", "border-bottom-color", "font-family"], ""),
    ("bouton de barre", "#btn-open", ".top .tb", BAR_BUTTON_PROPS, ""),
    ("bouton de barre, icône seule", "#btn-undo", ".top .tb.icon", ["width", "height", "border-radius"], ""),
    ("bouton de barre au survol", "#btn-open", ".top .tb", ["background-color"], "hover"),
    ("nom du document", "#doc-name", ".doc .name", ["font-family", "font-size", "font-weight", "color"], ""),
    ("colonne des vignettes", ".thumbs", ".thumbs",
     ["width", "background-color", "border-right-width", "border-right-color"], ""),
    ("titre des vignettes", ".thumbs-h .cap", ".thumbs-h .cap",
     ["font-size", "font-weight", "text-transform", "letter-spacing", "color"], ""),
    ("nombre de pages des vignettes", ".thumbs-h b", ".thumbs-h b", ["font-family", "font-size", "color"], ""),
    ("vignette sélectionnée", ".thumb.is-sel", ".thumb.is-sel", ["background-color", "border-radius"], ""),
    ("cadre de la vignette sélectionnée", ".thumb.is-sel .sheet", ".thumb.is-sel .sheet",
     ["width", "box-shadow"], ""),
    ("numéro de la page courante", ".thumb.is-cur .num", ".thumb.is-cur .num",
     ["font-family", "font-size", "background-color", "color", "font-weight"], ""),
    ("rail", "#rail", ".rail", ["width", "background-color", "border-left-color"], ""),
    ("bouton du rail", "#rail button.task:not([aria-pressed=true])", ".rail button:not(.is-on):not(.util)",
     ["width", "height", "border-radius", "color", "font-size"], ""),
    ("bouton du rail au survol", "#rail button.task:not([aria-pressed=true])",
     ".rail button:not(.is-on):not(.util)", ["background-color", "color"], "hover"),
    ("bouton actif du rail", "#rail button[aria-pressed=true]", ".rail button.is-on",
     ["background-color", "color", "font-weight", "::after background-color", "::after width"], ""),
    ("icône du rail", "#rail button.task .ic", ".rail button .ic", ["width", "height"], ""),
    ("bouton utilitaire du rail", "#btn-options", ".rail button.util:last-child", ["width", "height", "color"], ""),
    ("panneau", "#side", ".panel", ["width", "background-color", "border-left-color"], ""),
    ("titre du panneau", "#task-head h2", ".pview:not([hidden]) .ph h2",
     ["font-family", "font-size", "font-weight", "letter-spacing", "color"], ""),
    ("phrase du panneau", "#task-head p", ".pview:not([hidden]) .ph p", ["color", "font-size"], ""),
    ("titre de section", "#side .sec", ".pview:not([hidden]) .sec",
     ["font-size", "font-weight", "text-transform", "color"], ""),
    ("ligne de commande", "#side .cmd", ".pview:not([hidden]) .cmd",
     ["height", "border-radius", "padding-left", "column-gap"], ""),
    ("ligne de commande au survol", "#side .cmd", ".pview:not([hidden]) .cmd", ["background-color"], "hover"),
    ("boîte d'icône", "#side .cmd .ci", ".pview:not([hidden]) .cmd .ci",
     ["width", "height", "border-radius", "background-color", "box-shadow"], ""),
    ("nom d'une commande", "#side .cmd .ct b", ".pview:not([hidden]) .cmd .ct b",
     ["font-size", "font-weight", "color"], ""),
    ("phrase d'une commande", "#side .cmd .ct small", ".pview:not([hidden]) .cmd .ct small",
     ["font-size", "color", "line-height"], ""),
    ("pastille du zoom", "#zoom-pill", ".zoom", ["height", "border-radius", "background-color", "box-shadow?"], ""),
    ("chiffres du zoom", "#zoom-factor", ".zoom .zv", ["font-family", "font-size", "font-weight", "color"], ""),
    ("bouton du zoom", "#btn-zoom-in", ".zoom .zb", ["width", "height", "border-radius"], ""),
    ("corps de page", "body", "body", ["font-family", "font-size"], ""),
]

# Step 11: the messages are lines of the box of the panel; the bubble of the mock-up shows only
# while the panel is closed, so it is measured at the end of the case, panel closed.
BUBBLE_MAPPING = [
    ("bulle de message", "#toast-slot .toast.success", ".toast.success",
     ["background-color", "border-radius", "box-shadow"], ""),
    ("icône de succès", "#toast-slot .toast.success .ic", ".toast.success .ic", ["color"], ""),
]

# The active command row: "Texte" armed in the application, "Signature" in the state
# #signature of the mock-up (the only row of the mock-up marked is-on).
ACTIVE_MAPPING = [
    ("ligne de commande active", "#side .cmd[aria-pressed=true]", ".pview:not([hidden]) .cmd.is-on",
     ["background-color", "box-shadow"], ""),
    ("boîte d'icône active", "#side .cmd[aria-pressed=true] .ci", ".pview:not([hidden]) .cmd.is-on .ci",
     ["background-color", "color", "box-shadow"], ""),
]

# Lot B1: the pill of the running tool (state #edition and #mot of the mock-up), the
# formatting in the panel (state #edition) and the header of the chosen word (state #mot).
PILL_MAPPING = [
    ("pastille de l'outil en cours", "#tool-pill", ".ctx",
     ["height", "border-radius", "background-color", "box-shadow?", "padding-left", "column-gap", "top"], ""),
    ("icône de la pastille d'outil", "#tool-pill .ic", ".ctx .ic", ["width", "height", "color"], ""),
    ("nom de l'outil en cours", "#tool-pill > b", ".ctx > b", ["font-weight", "font-size", "color"], ""),
    ("explication de l'outil en cours", "#tool-pill > span", ".ctx > span", ["font-size", "color"], ""),
    ("bouton Quitter de la pastille", "#tool-pill .pillb.line", ".ctx .pillb.line",
     ["height", "border-radius", "box-shadow", "font-size", "color"], ""),
]
VIEW = ".pview:not([hidden])"
HEAD_MAPPING = [
    ("titre de la vue du panneau", "#panel-slot .ph h2", f"{VIEW} .ph h2",
     ["font-family", "font-size", "font-weight", "color"], ""),
    ("phrase de la vue du panneau", "#panel-slot .ph p", f"{VIEW} .ph p", ["font-size", "color"], ""),
    ("bouton de retour", "#panel-slot .ph .back", f"{VIEW} .ph .back",
     ["height", "border-radius", "font-size", "color", "background-color"], ""),
    ("icône du bouton de retour", "#panel-slot .ph .back .ic", f"{VIEW} .ph .back .ic", ["width", "height"], ""),
    ("pied de la vue", "#panel-slot .pfoot", f"{VIEW} .pfoot",
     ["border-top-width", "border-top-color", "column-gap"], ""),
    ("touches du pied", "#panel-slot .pfoot p", f"{VIEW} .pfoot p", ["font-size", "color"], ""),
    ("touche du pied", "#panel-slot .pfoot kbd", f"{VIEW} .pfoot kbd",
     ["font-family", "font-size", "color", "box-shadow"], ""),
    ("bouton principal du pied", "#panel-slot .pfoot .btn.primary", f"{VIEW} .pfoot .btn.primary",
     ["height", "border-radius", "background-color", "color", "font-size"], ""),
    ("bouton Annuler du pied", "#panel-slot .pfoot .btn:not(.primary)", f"{VIEW} .pfoot .btn:not(.primary)",
     ["height", "border-radius", "background-color", "color"], ""),
]
FORMAT_MAPPING = HEAD_MAPPING + [
    ("liste de police", "#panel-slot .pb > .pf:first-child .dd", f"{VIEW} .pb > .pf:first-child .dd",
     ["height", "border-radius", "background-color", "box-shadow", "font-size", "padding-left"], ""),
    ("chevron de la liste de police", "#panel-slot .pb > .pf:first-child .dd .ic",
     f"{VIEW} .pb > .pf:first-child .dd .ic", ["width", "height", "color"], ""),
    ("fond du bloc édité sur la page", ".e07-zone", ".blk.is-edit", ["background-on-paper"], ""),
    ("champ de mise en forme", "#panel-slot .pf", f"{VIEW} .pf", ["padding-left", "margin-bottom"], ""),
    ("étiquette d'un champ", "#panel-slot .pf .lb", f"{VIEW} .pf .lb", ["font-size", "color", "margin-bottom"], ""),
    ("segment de boutons", "#panel-slot .segb", f"{VIEW} .segb",
     ["border-radius", "background-color", "box-shadow", "padding-left", "column-gap"], ""),
    ("bouton de segment", "#panel-slot .segb button:not([aria-pressed=true])", f"{VIEW} .segb button:not(.is-on)",
     ["height", "border-radius", "color", "background-color", "box-shadow"], ""),
    ("bouton de segment actif", "#panel-slot .segb button[aria-pressed=true]", f"{VIEW} .segb button.is-on",
     ["background-color", "color"], ""),
    ("champ à boutons moins et plus", "#panel-slot .stepper", f"{VIEW} .stepper",
     ["height", "border-radius", "background-color", "box-shadow", "font-family", "font-size", "font-weight"], ""),
    ("icône du champ à boutons", "#panel-slot .stepper .ic", f"{VIEW} .stepper .ic", ["width", "height", "color"], ""),
    ("champ de couleur", "#panel-slot .dd", f"{VIEW} .dd",
     ["height", "border-radius", "background-color", "box-shadow"], ""),
    ("pastille de couleur", "#panel-slot .dd i", f"{VIEW} .dd i", ["width", "height", "border-radius", "box-shadow"], ""),
    ("code de la couleur", "#panel-slot .dd span", f"{VIEW} .dd span", ["font-family", "font-size"], ""),
    ("encart d'aide", "#panel-slot .tip", f"{VIEW} .tip",
     ["background-color", "border-radius", "font-size", "color", "padding-left", "line-height"], ""),
    ("ampoule de l'encart d'aide", "#panel-slot .tip .ic", f"{VIEW} .tip .ic", ["width", "height", "color"], ""),
    ("cadre du bloc édité", ".e07-zone", ".blk.is-edit", ["outline-color", "outline-style", "outline-width"], ""),
    ("étiquette du bloc édité", ".e07-tag", ".blk.is-edit .blk-tag",
     ["background-color", "color", "font-size", "font-weight", "border-radius"], ""),
]
WORD_MAPPING = HEAD_MAPPING + [
    ("cadre du mot choisi", "#textedit-frame", ".paper .word",
     ["outline-color", "outline-style", "outline-width", "outline-offset", "background-color", "border-top-style"], ""),
    ("champ du nouveau texte", "#panel-slot input[type=text], #panel-slot input:not([type])", f"{VIEW} .in",
     ["height", "border-radius", "background-color", "font-size", "color"], ""),
    ("étiquette du nouveau texte", "#panel-slot .pf .lb", f"{VIEW} .pf .lb",
     ["font-size", "font-weight", "color", "margin-bottom"], ""),
    ("faits du texte d'origine", "#panel-slot .facts", f"{VIEW} .facts",
     ["border-radius", "background-color", "font-size", "padding-left", "row-gap"], ""),
    ("nom d'un fait", "#panel-slot .facts dt", f"{VIEW} .facts dt", ["color"], ""),
    ("bouton Remplacer en bas du panneau", "#panel-slot .pfoot .btn.primary", f"{VIEW} .pfoot .btn.primary",
     ["panel-bottom-gap"], ""),
    ("encart d'aide", "#panel-slot .tip", f"{VIEW} .tip",
     ["background-color", "border-radius", "font-size", "color", "padding-left", "line-height"], ""),
    ("ampoule de l'encart d'aide", "#panel-slot .tip .ic", f"{VIEW} .tip .ic", ["width", "height", "color"], ""),
]

# Lot B2: the Signature window of the state #signature (tab Dessiner, the tab of the mock-up). Its width, its
# margins and the height of its frame left this mock-up at step 96 (two frames side by side, on the mock-up
# validated for that step): what is compared here is the dressing they still share.
DLG = "dialog.sig-dlg[open]"
SIGNATURE_MAPPING = [
    ("fenêtre Signature", DLG, ".scrim .dlg", ["border-radius", "background-color", "color"], ""),
    ("titre de la fenêtre", f"{DLG} .dlg-h h2", ".dlg-h h2", ["font-family", "font-size", "font-weight"], ""),
    ("croix Fermer", f"{DLG} .dlg-close", ".dlg-h .tb.icon", ["width", "height", "border-radius"], ""),
    ("onglets", f"{DLG} .tabs3", ".tabs3", ["border-bottom-color"], ""),
    ("onglet", f"{DLG} .tabs3 [role=tab]", ".tabs3 button", ["height", "color", "font-size"], ""),
    ("onglet actif", f"{DLG} .tabs3 [aria-selected=true]", ".tabs3 button.is-on",
     ["color", "font-weight", "::after background-color", "::after height"], ""),
    ("cadre de dessin blanc", f"{DLG} .pad", ".pad",
     ["border-radius", "background-color", "box-shadow"], ""),
    ("ligne de base du cadre", f"{DLG} .pad .base", ".pad .base",
     ["border-top-style", "border-top-color"], ""),
    ("phrase du cadre", f"{DLG} .pad .hint", ".pad .hint", ["font-size", "color"], ""),
    ("note de la fenêtre", f"{DLG} .dlg-n", ".dlg-n", ["font-size", "color", "padding-left"], ""),
    ("pied de la fenêtre", f"{DLG} .dlg-f", ".dlg-f", ["column-gap", "padding-left", "padding-bottom"], ""),
    ("bouton Valider", f"{DLG} .dlg-f .btn.primary", ".dlg-f .btn.primary",
     ["height", "border-radius", "background-color", "color"], ""),
    ("bouton Annuler", f"{DLG} .dlg-f .btn.ghost", ".dlg-f .btn.ghost", ["height", "background-color", "color"], ""),
]
# the window « PDF vers images », dressed as the window of #signature
IMAGES = "#pages-images-dialog[open]"
IMAGES_MAPPING = [
    ("fenêtre PDF vers images", IMAGES, ".scrim .dlg", ["border-radius", "background-color", "color"], ""),
    ("titre de PDF vers images", f"{IMAGES} .dlg-h h2", ".dlg-h h2", ["font-family", "font-size", "font-weight"], ""),
    ("croix Fermer de PDF vers images", f"{IMAGES} .dlg-close", ".dlg-h .tb.icon", ["width", "height"], ""),
    ("pied de PDF vers images", f"{IMAGES} .dlg-f", ".dlg-f", ["column-gap", "padding-left", "padding-bottom"], ""),
    ("bouton principal de PDF vers images", f"{IMAGES} .dlg-f .btn.primary", ".dlg-f .btn.primary",
     ["height", "border-radius", "background-color", "color"], ""),
]
# the button « … » of the thumbnail under the mouse; the mock-up shows it on the thumbnail of #menu
MORE_MAPPING = [
    ("bouton « … » d'une vignette au survol", ".thumb:hover .more", ".thumb.is-menu .more",
     ["width", "height", "border-radius", "background-color", "box-shadow", "top", "right", "color"], ""),
    ("icône du bouton « … »", ".thumb:hover .more .ic", ".thumb.is-menu .more .ic", ["width", "height"], ""),
]

# States of the table that the application does not build yet: empty since lot B2.
ETATS_A_VENIR: dict[str, str] = {}

_READ = """([sel, props]) => {
  const all = Array.from(document.querySelectorAll(sel));
  const el = all.find((e) => e.getClientRects().length) || all[0];
  if (!el) return null;
  const rect = el.getBoundingClientRect();
  const out = {};
  for (const prop of props) {
    let name = prop, pseudo = null;
    if (prop.startsWith('::')) { [pseudo, name] = prop.split(' '); }
    name = name.replace('?', '');
    const cs = getComputedStyle(el, pseudo);
    if (name === 'panel-bottom-gap') {  // distance from the element to the bottom of the panel
      // step 11: the box of the messages takes the bottom of the panel, under the view; the
      // bottom of the view (.pview) is then the bottom of the panel the content can use
      const side = el.closest('#side, .panel');
      const view = el.closest('.pview');
      const bottom = view ? view.getBoundingClientRect().bottom : side && side.getBoundingClientRect().bottom;
      out[prop] = side ? (bottom - rect.bottom) + 'px' : 'none';
    } else if (name === 'background-on-paper') {  // rgba over white, rounded per channel
      const m = cs.backgroundColor.match(/[0-9.]+/g) || [];
      const [r, g, b] = m.slice(0, 3).map(Number);
      const a = m.length > 3 ? Number(m[3]) : 1;
      const mix = (c) => Math.round(c * a + 255 * (1 - a));
      out[prop] = m.length >= 3 ? `rgb(${mix(r)}, ${mix(g)}, ${mix(b)})` : 'none';
    } else if (!pseudo && name === 'width') out[prop] = rect.width + 'px';
    else if (!pseudo && name === 'height') out[prop] = rect.height + 'px';
    else out[prop] = cs.getPropertyValue(name);
  }
  return out;
}"""

_PX = re.compile(r"^-?[0-9.]+px$")


def _read(page, selector, props, how):
    if how == "hover":
        target = page.locator(selector).first
        if not target.count():
            return None
        target.hover(timeout=3000)
        page.wait_for_timeout(50)
    values = page.evaluate(_READ, [selector, props])
    if how == "hover":
        page.mouse.move(1, 300)
    return values


def _equal(prop, a, b) -> bool:
    if prop.endswith("?"):
        return (a not in ("", "none")) == (b not in ("", "none"))
    if _PX.match(a or "") and _PX.match(b or ""):
        return abs(float(a[:-2]) - float(b[:-2])) <= 1
    return a == b


# Step 86: the top bar also holds the field « Rechercher » and the button « Partager », which the mock-up of
# step 09 does not draw. At 1024 px the labels of the buttons leave (barre.js, room 3) so that the name of
# the document is read whole: their size is compared at 1440 px only.
# Step 99-notes: the bar of the zoom also holds the commands of the comments (mock-up accepted on
# 2026-12-25) and goes on two rows in a page area of 560 px: its height and its corners, at 1440 px only.
NARROW_BAR = {"bouton de barre": {"font-size"}, "pastille du zoom": {"height", "border-radius"}}


def _mapping(size):
    if size[0] >= 1440:
        return MAPPING
    return [(label, a, m, [p for p in props if p not in NARROW_BAR.get(label, ())], how)
            for label, a, m, props, how in MAPPING]


def _compare(app, mock, rows, where) -> list[str]:
    gaps = []
    for label, app_sel, mock_sel, props, how in rows:
        got = _read(app, app_sel, props, how)
        want = _read(mock, mock_sel, props, how)
        if got is None or want is None:
            gaps.append(f"{where} {label}: element missing (app {app_sel!r}: {got is not None},"
                        f" mock-up {mock_sel!r}: {want is not None})")
            continue
        for prop in props:
            if not _equal(prop, got[prop], want[prop]):
                gaps.append(f"{where} {label} [{prop}]: app {got[prop]!r}, mock-up {want[prop]!r}")
    return gaps


def _step(gaps, where, what, action):
    """A gesture of the set up: a failure is a difference of the case, not a stop, so that the
    measures still run and are all reported."""
    try:
        action()
    except Exception as exc:  # noqa: BLE001 (reported in the list of differences)
        gaps.append(f"{where} set up, {what}: {str(exc).splitlines()[0]}")


# Step 56: the mock-up draws the accent « Ambre », the accent before step 56; the application, blue by
# default, is put on « Ambre » (menu « Options », attribute data-accent of <html>) before the comparison.
AMBRE_JS = """() => new Promise((done) => {
  const html = document.documentElement;
  const ready = () => html.dataset.fond && html.dataset.fondClair;
  const go = () => { html.dataset.accent = 'ambre'; requestAnimationFrame(() => requestAnimationFrame(done)); };
  if (ready()) go();
  else new MutationObserver((_, o) => { if (ready()) { o.disconnect(); go(); } })
    .observe(html, { attributes: true });
})"""


def _app(page, ui, theme, size, gaps, where):
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.evaluate(AMBRE_JS)
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    _step(gaps, where, "message of the opening",
          lambda: page.wait_for_selector("#messages .message.success", timeout=3000))
    if theme == "sombre":
        _step(gaps, where, "theme button", lambda: page.locator("#btn-theme").click(timeout=3000))
    _step(gaps, where, "theme", lambda: page.wait_for_function(
        "(t) => document.documentElement.dataset.theme === t", arg=theme, timeout=3000))
    _step(gaps, where, "task Pages", lambda: ui.open_task(page, "Pages"))
    page.mouse.move(1, 300)


def _on_page(page, x, y):
    """A click on the page image at (x, y) in points of the A4 page of the document."""
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def _quit_tool(page):
    page.locator("#tool-pill").get_by_role("button", name="Quitter", exact=True).click(timeout=3000)
    page.wait_for_selector("#tool-pill", state="hidden", timeout=3000)


def _edition(page, ui):
    """State #edition: Modifier le paragraphe on the first paragraph of page 1."""
    page.locator('.thumb[data-page="0"] .sheet').click(timeout=3000)
    ui.command(page, "Modifier le paragraphe").click(timeout=3000)
    page.wait_for_function("document.getElementById('page-image').complete", timeout=5000)
    _on_page(page, 200, 150)
    page.wait_for_selector("#panel-slot[role=toolbar]", timeout=5000)


def _word(page, ui):
    """State #mot: Corriger le texte, the word « Dossier » of the title of page 1."""
    ui.command(page, "Corriger le texte").click(timeout=3000)
    page.wait_for_function("document.getElementById('page-image').complete", timeout=5000)
    _on_page(page, 90, 83)
    page.wait_for_selector("#panel-slot .ph .back", timeout=5000)


def _signature(page, ui):
    """State #signature: the command Signature of Ajouter, the window on its tab Dessiner."""
    page.locator('.thumb[data-page="2"] .sheet').click(timeout=3000)
    ui.command(page, "Signature").click(timeout=3000)
    page.wait_for_selector(DLG, timeout=5000)
    page.mouse.move(1, 300)


def _images(page, ui):
    ui.command(page, "PDF vers images").click(timeout=3000)
    page.wait_for_selector(IMAGES, timeout=5000)
    page.mouse.move(1, 300)


def _hover_thumb(page, ui):
    """The mouse on the second thumbnail of Pages: its button « … » shows."""
    ui.open_task(page, "Pages")
    page.locator('.thumb[data-page="1"] .sheet').hover(timeout=3000)
    page.wait_for_selector('.thumb[data-page="1"] .more', state="visible", timeout=3000)


def _bubble(page):
    """The panel closed by its rail button, a message of success: the single bubble of the page."""
    toggle_panel(page, timeout=3000)
    page.wait_for_selector("#side", state="hidden", timeout=3000)
    page.evaluate("Editor.notify('success', 'Texte remplacé.')")
    page.wait_for_selector("#toast-slot .toast.success", timeout=3000)
    page.mouse.move(1, 300)


def _mockup(browser, theme, size, state):
    context = browser.new_context(viewport={"width": size[0], "height": size[1]}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    mock = context.new_page()
    aide.open_mockup(mock, state, theme)
    return context, mock, refused


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
@pytest.mark.parametrize("theme", THEMES)
def test_computed_styles_equal_the_mockup(page, ui, browser, server, theme, size):
    where = f"[{theme} {size[0]}x{size[1]}]"
    gaps = []
    _app(page, ui, theme, size, gaps, where)
    context, mock, refused = _mockup(browser, theme, size, "principal")
    try:
        gaps += _compare(page, mock, _mapping(size), where)
        aide.open_mockup(mock, "signature", theme)
        _step(gaps, where, "command Texte", lambda: ui.click_command(page, "Texte"))
        page.mouse.move(1, 300)
        gaps += _compare(page, mock, ACTIVE_MAPPING, where)
        _step(gaps, where, "Quitter of the pill of Texte", lambda: _quit_tool(page))
        aide.open_mockup(mock, "edition", theme)
        _step(gaps, where, "state edition", lambda: _edition(page, ui))
        page.mouse.move(1, 300)
        gaps += _compare(page, mock, PILL_MAPPING + FORMAT_MAPPING, f"{where} edition")
        _step(gaps, where, "Annuler of the formatting", lambda: page.locator("#panel-slot").get_by_role(
            "button", name="Annuler", exact=True).click(timeout=3000))
        _step(gaps, where, "Quitter of the pill of the paragraph", lambda: _quit_tool(page))
        aide.open_mockup(mock, "mot", theme)
        _step(gaps, where, "state mot", lambda: _word(page, ui))
        page.mouse.move(1, 300)
        gaps += _compare(page, mock, PILL_MAPPING + WORD_MAPPING, f"{where} mot")
        _step(gaps, where, "Escape of the chosen word", lambda: page.keyboard.press("Escape"))
        _step(gaps, where, "Quitter of the pill of the word", lambda: _quit_tool(page))
        aide.open_mockup(mock, "signature", theme)
        _step(gaps, where, "window Signature", lambda: _signature(page, ui))
        gaps += _compare(page, mock, SIGNATURE_MAPPING, f"{where} signature")
        _step(gaps, where, "Annuler of the window Signature", lambda: page.locator(DLG).get_by_role(
            "button", name="Annuler", exact=True).click(timeout=3000))
        _step(gaps, where, "window PDF vers images", lambda: _images(page, ui))
        gaps += _compare(page, mock, IMAGES_MAPPING, f"{where} pdf-vers-images")
        _step(gaps, where, "Escape of PDF vers images", lambda: page.keyboard.press("Escape"))
        aide.open_mockup(mock, "menu", theme)
        _step(gaps, where, "thumbnail under the mouse", lambda: _hover_thumb(page, ui))
        gaps += _compare(page, mock, MORE_MAPPING, f"{where} vignette")
        aide.open_mockup(mock, "principal", theme)
        _step(gaps, where, "bubble, panel closed", lambda: _bubble(page))
        gaps += _compare(page, mock, BUBBLE_MAPPING, f"{where} bulle")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    foreign = [u for u in page.requests if not u.startswith(f"http://127.0.0.1:{server.port}/")]
    assert not foreign, f"the application made requests outside the local server: {foreign}"
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)


def test_no_state_is_left_to_build():
    assert not ETATS_A_VENIR, f"states of point 14 not built: {sorted(ETATS_A_VENIR)}"
