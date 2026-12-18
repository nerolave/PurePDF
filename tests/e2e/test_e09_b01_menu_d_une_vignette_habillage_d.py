"""Step 09, style pass of lot A: the menu of a thumbnail keeps the look of before the redesign,
and in the dark theme its commands cannot be read.

Mock-up (src/B.html, state #menu, capture B-clair-menu.png): ``.menu{min-width:270px;padding:6px;
background:var(--float);border-radius:var(--r-lg);box-shadow:var(--float-shadow)}``, a header
``.menu-h`` ("2 pages sélectionnées : 1 et 3", 11.5 px, colour --muted), items of 36 px with a
radius of 6 px and no line around them, an icon of 18 px before each name, ``<kbd>Suppr</kbd>``
at the right of "Supprimer", and the item under the pointer in --accent-on on --accent.
The application (pages.js, style injected for #thumb-menu, written with the variables of before
the redesign: ``background: var(--panel-bg, #fff)``): 230 px wide, padding 4px 0, radius 4 px,
shadow 0 4px 14px rgba(0,0,0,.18), no header, items of 32 px each with the inset line of a
default button, no icon, no key, the item under the pointer written in white; and the menu stays
white in the dark theme, where the text is rgb(236, 238, 242): light grey on white.

Expected: in both themes, with pages 1 and 3 selected and the menu open by a right click, the
box of the menu (width, padding, radius, shadow, background), its header, its items (height,
radius, no line, icons, colour, key of Supprimer) and the colours of the item under the pointer
equal the mock-up.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

_MENU = """() => {
  const menu = document.querySelector('#thumb-menu');
  const visible = (e) => e.getClientRects().length > 0;
  const cs = getComputedStyle(menu);
  const items = Array.from(menu.querySelectorAll('button')).filter(visible);
  const head = Array.from(menu.children)
    .find((e) => visible(e) && e.tagName !== 'BUTTON' && e.tagName !== 'HR' && e.textContent.trim());
  const hs = head ? getComputedStyle(head) : null;
  const second = items[1], ss = getComputedStyle(second);
  const del = items.find((b) => b.textContent.includes('Supprimer'));
  const key = del && del.querySelector('kbd');
  return {
    'menu width': Math.round(menu.getBoundingClientRect().width),
    'menu padding': cs.padding, 'menu border-radius': cs.borderRadius, 'menu box-shadow': cs.boxShadow,
    'menu background': cs.backgroundColor,
    'header': head ? head.textContent.replace(/\\s+/g, ' ').trim() : null,
    'header font-size': hs ? hs.fontSize : null, 'header color': hs ? hs.color : null,
    'item height': Math.round(second.getBoundingClientRect().height),
    'item border-radius': ss.borderRadius, 'item box-shadow': ss.boxShadow, 'item color': ss.color,
    'items without icon': items.filter((b) => !b.querySelector('svg')).length,
    'key of Supprimer': key ? key.textContent.trim() : null,
  };
}"""

_HOT = """() => {
  const items = Array.from(document.querySelectorAll('#thumb-menu button')).filter((e) => e.getClientRects().length);
  const cs = getComputedStyle(items[1]);
  return {'pointed item color': cs.color, 'pointed item background': cs.backgroundColor};
}"""


def _read(target):
    target.mouse.move(1, 300)
    target.wait_for_timeout(250)
    values = target.evaluate(_MENU)
    target.locator("#thumb-menu button").nth(1).hover()
    target.wait_for_timeout(250)
    values.update(target.evaluate(_HOT))
    # step 61: the application writes a no-break space before « : », the mock-up a plain one; same look
    values["header"] = values["header"].replace("\u00a0", " ")
    return values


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


def test_thumbnail_menu_has_the_look_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.evaluate(AMBRE_JS)
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    mock = context.new_page()
    gaps = []
    try:
        for theme in ("clair", "sombre"):
            if page.evaluate("document.documentElement.dataset.theme") != theme:
                page.locator("#btn-theme").click()
            page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
            page.locator('.thumb[data-page="0"]').click()
            page.locator('.thumb[data-page="2"]').click(modifiers=["Control"])
            page.locator('.thumb[data-page="2"]').click(button="right")
            page.wait_for_selector("#thumb-menu:not([hidden])")
            # precondition: the menu is open with its commands
            assert page.locator("#thumb-menu").get_by_role("menuitem", name="Tourner à droite").is_visible()
            got = _read(page)
            page.keyboard.press("Escape")
            aide.open_mockup(mock, "menu", theme)
            want = _read(mock)
            assert want["header"] == "2 pages sélectionnées : 1 et 3" and want["menu width"] == 270, want
            gaps += [f"theme {theme}, {name}: app {got[name]!r}, mock-up {value!r}"
                     for name, value in want.items() if got[name] != value]
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
