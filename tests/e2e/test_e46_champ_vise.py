"""Step 46: the form field aimed at, shown on both sides (recette 46, points 1 to 9).

The field that has the caret, on the page (layer of formulaire.js) or in the list « Remplir »
of the panel « Formulaire » (overlay.js), is shown on both sides: on the page an amber outline
of two pixels, a wash of the accent and a tag with its name above it; in the panel its row takes a
bar of three pixels on its left, a tint and its name in the colour of the accent (amber before step 56,
« Bleu électrique » by default since). The twin of a field under the pointer
takes a dashed outline of one pixel. Every assertion reads the computed state of the page
(getComputedStyle against the colour the theme gives to --accent, boxes, focus, scrolling),
never a class alone.

Point 4, signature field: the panel lists no signature field (overlay.js builds its rows from
`fields`, the signature widgets come in `others`), so the field is shown on the page side only.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

W = pymupdf
PANEL = "#panel-form"

# The colours of the theme, resolved by the browser on an element of the frame.
THEME_JS = """() => {
  const probe = document.createElement('div');
  document.getElementById('app-frame').appendChild(probe);
  const out = {};
  for (const v of ['--accent', '--accent-soft', '--accent-ink', '--accent-on']) {
    probe.style.color = 'var(' + v + ')';
    out[v] = getComputedStyle(probe).color;
  }
  probe.remove();
  return out;
}"""

# The look of the control of `key` on the page (its box for a check box or a radio button).
PAGE_JS = """(key) => {
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  if (!c) return null;
  const el = c.closest('.e08f-box') || c;
  const s = getComputedStyle(el), i = getComputedStyle(c);
  const r = el.getBoundingClientRect();
  return {style: s.outlineStyle, width: s.outlineWidth, color: s.outlineColor, bg: s.backgroundColor,
          inner: el === c ? null : i.outlineStyle, shadow: s.boxShadow,
          rect: [r.left, r.top, r.width, r.height], value: c.value,
          own: el === c && c.classList.contains('e08f-field')};
}"""

# The look of the row of `key` in the panel, of its name and of its control.
ROW_JS = """(key) => {
  const c = document.querySelector('#panel-form [data-key="' + key + '"]');
  if (!c) return null;
  const row = c.closest('.fr');
  const name = row.querySelector(':scope > .lb') || row.querySelector(':scope > span');
  const s = getComputedStyle(row), n = getComputedStyle(name), k = getComputedStyle(c);
  return {bar: [s.borderLeftStyle, s.borderLeftWidth, s.borderLeftColor], bg: s.backgroundColor,
          name: n.color, outline: [s.outlineStyle, s.outlineWidth, s.outlineColor],
          control: [k.boxShadow, k.outlineStyle, k.outlineColor]};
}"""

# The tag of the field aimed at on the page: shown or not, text, box, page box.
TAG_JS = """() => {
  const t = document.querySelector('.e46-tag');
  const img = document.getElementById('page-image').getBoundingClientRect();
  if (!t || t.hidden || !t.getClientRects().length) return {shown: false};
  const r = t.getBoundingClientRect(), s = getComputedStyle(t);
  return {shown: true, text: t.textContent, rect: [r.left, r.top, r.right, r.bottom],
          page: [img.left, img.top, img.right, img.bottom], events: s.pointerEvents, bg: s.backgroundColor,
          color: s.color, overflow: s.textOverflow, cut: t.scrollWidth > t.clientWidth};
}"""

# A colour as [r, g, b, alpha] on 0..255 (Chrome gives color-mix() as color(srgb r g b / a)).
PARSE = """(bg) => {
  const m = bg.match(/[0-9.]+/g).map(Number);
  if (bg.startsWith('color(')) return [Math.round(m[0] * 255), Math.round(m[1] * 255), Math.round(m[2] * 255), m.length > 3 ? m[3] : 1];
  return m.length > 3 ? m : m.concat([1]);
}"""
WASH_JS = PARSE

# Every control of either side shown as aimed at: on the page a solid outline of 2 px over a wash
# of the tint of the accent (its strongest channel above its weakest by more than 10, as red above
# blue for the amber of before; the focus outline of before has a grey background), in the panel a bar.
MARKED_JS = """() => {
  const parse = """ + PARSE + """;
  const probe = document.createElement('span');
  document.body.appendChild(probe);
  probe.style.color = 'var(--accent)';
  const accent = parse(getComputedStyle(probe).color);
  probe.remove();
  const hi = accent.slice(0, 3).indexOf(Math.max(...accent.slice(0, 3)));
  const lo = accent.slice(0, 3).indexOf(Math.min(...accent.slice(0, 3)));
  const page = [...document.querySelectorAll('#form-layer [data-key]')].filter((c) => {
    const s = getComputedStyle(c.closest('.e08f-box') || c);
    const bg = parse(s.backgroundColor);
    return s.outlineStyle === 'solid' && s.outlineWidth === '2px' && bg[3] > 0 && bg[hi] - bg[lo] > 10;
  }).map((c) => c.dataset.key);
  const panel = [...document.querySelectorAll('#panel-form [data-key]')].filter((c) =>
    getComputedStyle(c.closest('.fr')).borderLeftStyle === 'solid').map((c) => c.dataset.key);
  return {page: [...new Set(page)].sort(), panel: [...new Set(panel)].sort()};
}"""


# ---- documents ------------------------------------------------------------------------

def _save(doc) -> bytes:
    data = doc.tobytes()
    doc.close()
    return data


def _long_pdf() -> bytes:
    """Thirty text fields down one page: the panel list is taller than the panel."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i in range(30):
        y = 30 + i * 26
        f._widget(page, W.PDF_WIDGET_TYPE_TEXT, f"ligne{i + 1:02d}", (60, y, 300, y + 20), field_value="")
    return _save(doc)


def _edges_pdf() -> bytes:
    """A field on the top edge of the page with a long name, one on the right edge, one plain."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    f._widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom_tres_long_" + "x" * 80, (40, 0, 300, 20), field_value="")
    f._widget(page, W.PDF_WIDGET_TYPE_TEXT, "droite", (535, 200, 595, 220), field_value="")
    f._widget(page, W.PDF_WIDGET_TYPE_TEXT, "milieu", (200, 400, 400, 420), field_value="")
    f._widget(page, W.PDF_WIDGET_TYPE_TEXT, "bas", (200, 800, 400, 820), field_value="")
    return _save(doc)


def _two_pages_pdf() -> bytes:
    doc = pymupdf.open()
    for i in range(2):
        page = doc.new_page(width=595, height=842)
        f._widget(page, W.PDF_WIDGET_TYPE_TEXT, f"texte{i + 1}", (60, 100, 300, 124), field_value="")
    return _save(doc)


def _signed_pdf() -> bytes:
    """The signature PDF of step 08 whose signature field carries a value /V (as in 08/B07)."""
    doc = pymupdf.open(stream=f.signature_pdf(), filetype="pdf")
    (widget,) = [w for w in doc[0].widgets() if w.field_type == W.PDF_WIDGET_TYPE_SIGNATURE]
    doc.xref_set_key(widget.xref, "V", "<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached "
                     "/ByteRange [0 0 0 0] /Contents <00> >>")
    return _save(doc)


# ---- helpers --------------------------------------------------------------------------

def _open(page, ui, data, name="e46.pdf", pages=1, panel=True):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    if panel:
        ui.open_task(page, "Formulaire")
        page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")


def _key(page, label, exact=True):
    return page.locator("#form-layer").get_by_label(label, exact=exact).first.get_attribute("data-key")


def _page_ctl(page, key):
    return page.locator(f'#form-layer [data-key="{key}"]')


def _panel_ctl(page, key):
    return page.locator(f'{PANEL} [data-key="{key}"]')


def _theme(page):
    return page.evaluate(THEME_JS)


def _settle(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _assert_page_on(page, key, theme):
    got = page.evaluate(PAGE_JS, key)
    assert got["style"] == "solid" and got["width"] == "2px" and got["color"] == theme["--accent"], got
    rgb = page.evaluate(WASH_JS, got["bg"])
    accent = page.evaluate(WASH_JS, theme["--accent"])
    # the accent, light, mixed into the background of the control: the wash takes the tint of the
    # accent (its strongest channel above its weakest by more than 10, as red above blue for the amber
    # of before); opaque on a control that draws its value itself,
    # so that the value printed by the page image does not show under it (46/B04)
    hi = accent[:3].index(max(accent[:3]))
    lo = accent[:3].index(min(accent[:3]))
    assert accent[hi] - accent[lo] > 10 and rgb[hi] - rgb[lo] > 10, got
    assert rgb[3] == 1 if got["own"] else 0.05 <= rgb[3] < 1, got
    return got


def _assert_row_on(page, key, theme):
    got = page.evaluate(ROW_JS, key)
    assert got["bar"] == ["solid", "3px", theme["--accent"]], got
    assert got["bg"] == theme["--accent-soft"] and got["name"] == theme["--accent-ink"], got
    return got


def _marked(page):
    _settle(page)
    return page.evaluate(MARKED_JS)


def _nothing_marked(page):
    m = _marked(page)
    assert m == {"page": [], "panel": []}, m
    assert page.evaluate(TAG_JS) == {"shown": False}


# ---- point 1: page side aimed at, the panel shows its row -----------------------------

def test_point_1_a_field_focused_on_the_page_shows_its_row_and_the_panel_scrolls_to_it(page, ui):
    _open(page, ui, _long_pdf())
    theme = _theme(page)
    key = _key(page, "ligne30")
    row = page.locator(PANEL).locator(f'[data-key="{key}"]')
    # the last row lies below the visible part of the panel before
    assert not row.evaluate("""(c) => { let p = c.parentElement;
        while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
        const a = p.getBoundingClientRect(), b = c.closest('.fr').getBoundingClientRect();
        return b.top >= a.top && b.bottom <= a.bottom; }""")
    _page_ctl(page, key).click()
    _settle(page)
    _assert_row_on(page, key, theme)
    assert page.evaluate("document.activeElement.dataset.key") == key
    assert page.evaluate("!!document.activeElement.closest('#form-layer')")
    assert row.evaluate("""(c) => { let p = c.parentElement;
        while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
        const a = p.getBoundingClientRect(), b = c.closest('.fr').getBoundingClientRect();
        return b.top >= a.top - 1 && b.bottom <= a.bottom + 1; }""")


# ---- point 2: panel side aimed at, the page shows its twin -----------------------------

def test_point_2_a_field_focused_in_the_panel_shows_its_twin_and_the_page_scrolls_to_it(page, ui):
    _open(page, ui, _edges_pdf())
    theme = _theme(page)
    while page.locator("#zoom-factor").inner_text() != "300 %":
        page.locator("#btn-zoom-in").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    key = _key(page, "bas")
    viewer_box = "() => { const v = document.getElementById('viewer'); let p = v; " \
        "while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;" \
        " const r = (p || v).getBoundingClientRect(); return [r.top, r.bottom]; }"
    before = page.evaluate(PAGE_JS, key)["rect"]
    top, bottom = page.evaluate(viewer_box)
    assert before[1] > bottom, (before, top, bottom)   # out of view before
    shown = page.evaluate("Editor.state.page")
    _panel_ctl(page, key).focus()
    _settle(page)
    got = _assert_page_on(page, key, theme)
    top, bottom = page.evaluate(viewer_box)
    assert got["rect"][1] >= top - 1 and got["rect"][1] + got["rect"][3] <= bottom + 1, (got, top, bottom)
    assert page.evaluate("document.activeElement.closest('#panel-form') !== null")
    assert page.evaluate("Editor.state.page") == shown


def test_point_2_a_field_of_another_page_is_brought_into_view_on_its_page(page, ui):
    # Decision of the human of 2026-11-29, against the first reading of point 2 (« never changes the
    # page shown »): a field of another page aimed at in the panel is scrolled to and marked on its
    # page; the caret stays in the panel.
    _open(page, ui, _two_pages_pdf(), pages=2)
    theme = _theme(page)
    other = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields.find((x) => x.page === 1)")
    key = f"1:{other['xref']}"
    _panel_ctl(page, key).focus()
    _settle(page)
    page.wait_for_function(
        """(key) => { const c = document.querySelector('#form-layer [data-key="' + key + '"]');
                      if (!c || !c.classList.contains('e46-on')) return false;
                      const v = document.getElementById('viewer').getBoundingClientRect(), r = c.getBoundingClientRect();
                      return r.top >= v.top - 1 && r.bottom <= v.bottom + 1; }""", arg=key)
    assert page.evaluate("document.activeElement.closest('#panel-form') !== null")
    _assert_row_on(page, key, theme)


# ---- point 3: the tag of the name ----------------------------------------------------

def test_point_3_the_tag_names_the_field_above_it_takes_no_click_and_follows_the_zoom(page, ui):
    _open(page, ui, _edges_pdf())
    theme = _theme(page)
    key = _key(page, "milieu")
    _page_ctl(page, key).click()
    _settle(page)
    tag = page.evaluate(TAG_JS)
    box = page.evaluate(PAGE_JS, key)["rect"]
    assert tag["shown"] and tag["text"] == "milieu" and tag["events"] == "none", tag
    assert tag["bg"] == theme["--accent"] and tag["color"] == theme["--accent-on"], tag
    assert abs(tag["rect"][3] - box[1]) <= 1 and abs(tag["rect"][0] - box[0]) <= 1, (tag, box)
    # the name of the panel is the same
    assert page.locator(PANEL).locator(f'[data-key="{key}"]').evaluate(
        "c => c.closest('.fr').querySelector('.lb').textContent") == "milieu"
    # a click on the tag reaches what lies under it (here the field itself)
    x = (tag["rect"][0] + tag["rect"][2]) / 2
    y = (tag["rect"][1] + tag["rect"][3]) / 2
    assert page.evaluate("([x, y]) => document.elementFromPoint(x, y).classList.contains('e46-tag')", [x, y]) is False
    # it follows the zoom
    page.locator("#btn-zoom-in").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    _page_ctl(page, key).focus()
    page.wait_for_timeout(200)
    _settle(page)
    tag = page.evaluate(TAG_JS)
    box = page.evaluate(PAGE_JS, key)["rect"]
    assert abs(tag["rect"][3] - box[1]) <= 1 and abs(tag["rect"][0] - box[0]) <= 1, (tag, box)
    # and the scrolling of the page
    page.evaluate("""() => { let p = document.getElementById('viewer');
        while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
        p.scrollTop += 40; }""")
    _settle(page)
    tag = page.evaluate(TAG_JS)
    box = page.evaluate(PAGE_JS, key)["rect"]
    assert abs(tag["rect"][3] - box[1]) <= 1 and abs(tag["rect"][0] - box[0]) <= 1, (tag, box)


def test_point_3_the_tag_stays_on_the_page_at_its_edges_and_cuts_a_long_name(page, ui):
    _open(page, ui, _edges_pdf())
    top = _key(page, "nom_tres_long_", exact=False)
    _page_ctl(page, top).click()
    _settle(page)
    tag = page.evaluate(TAG_JS)
    box = page.evaluate(PAGE_JS, top)["rect"]
    assert tag["rect"][1] >= tag["page"][1] - 0.5, tag              # below, not above the page
    assert abs(tag["rect"][1] - (box[1] + box[3])) <= 1, (tag, box)
    assert tag["overflow"] == "ellipsis" and tag["cut"], tag
    assert tag["rect"][2] <= tag["page"][2] + 0.5
    right = _key(page, "droite")
    _page_ctl(page, right).click()
    _settle(page)
    tag = page.evaluate(TAG_JS)
    assert tag["text"] == "droite" and tag["rect"][2] <= tag["page"][2] + 0.5 and tag["rect"][0] >= tag["page"][0] - 0.5, tag


# ---- point 4: every kind, from either side --------------------------------------------

KINDS = [("texte", "nom"), ("plusieurs lignes", "remarque"), ("case", "accord"),
         ("liste déroulante", "ville"), ("liste", "couleurs")]


@pytest.mark.parametrize("side", ["page", "panel"])
@pytest.mark.parametrize("kind,label", KINDS, ids=[k for k, _ in KINDS])
def test_point_4_both_sides_shown_for_every_kind(page, ui, side, kind, label):
    _open(page, ui, f.kinds_pdf())
    theme = _theme(page)
    key = _key(page, label)
    (_page_ctl(page, key) if side == "page" else _panel_ctl(page, key)).focus()
    _settle(page)
    _assert_page_on(page, key, theme)
    _assert_row_on(page, key, theme)
    assert page.evaluate(TAG_JS)["text"] == label
    assert _marked(page)["panel"] == [key]


@pytest.mark.parametrize("side", ["page", "panel"])
def test_point_4_a_radio_group_shows_every_button_of_the_group(page, ui, side):
    _open(page, ui, f.kinds_pdf())
    theme = _theme(page)
    keys = sorted(_key(page, "Nature : " + n) for n in f.NATURE)
    first = keys[0]
    (_page_ctl(page, first) if side == "page" else _panel_ctl(page, first)).focus()
    _settle(page)
    for key in keys:
        _assert_page_on(page, key, theme)
    _assert_row_on(page, first, theme)
    assert page.evaluate(TAG_JS)["text"] == "Nature"


def test_point_4_a_signature_field_is_shown_on_the_page(page, ui):
    _open(page, ui, f.signature_pdf())
    theme = _theme(page)
    sig = page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: signature")
    sig.focus()
    _settle(page)
    _assert_page_on(page, sig.get_attribute("data-key"), theme)
    assert page.evaluate(TAG_JS)["text"] == "signature"


@pytest.mark.parametrize("side", ["page", "panel"])
def test_point_4_a_read_only_field_clicked_is_shown_on_both_sides(page, ui, side):
    _open(page, ui, f.kinds_pdf())
    theme = _theme(page)
    key = _key(page, "fixe")
    if side == "page":
        _page_ctl(page, key).click(force=True)
    else:
        page.locator(PANEL).locator(f'[data-key="{key}"]').locator("xpath=..").locator(".lb").click(force=True)
    _settle(page)
    got = _assert_page_on(page, key, theme)
    assert got["value"] == "Valeur fixe"
    _assert_row_on(page, key, theme)
    assert page.evaluate(TAG_JS)["text"] == "fixe"


# ---- point 5: the highlight goes --------------------------------------------------------

def test_point_5_one_field_at_a_time_and_gone_when_the_caret_leaves(page, ui):
    _open(page, ui, f.kinds_pdf())
    nom, ville = _key(page, "nom"), _key(page, "ville")
    _page_ctl(page, nom).click()
    _panel_ctl(page, ville).focus()
    m = _marked(page)
    assert m["panel"] == [ville] and nom not in m["page"], m
    page.evaluate("document.activeElement.blur()")
    _nothing_marked(page)


def test_point_5_gone_when_the_panel_closes(page, ui):
    _open(page, ui, f.kinds_pdf())
    _page_ctl(page, _key(page, "nom")).click()
    assert _marked(page)["panel"]
    page.locator(PANEL).locator("xpath=ancestor::*[contains(@class,'panel')][1]").get_by_role(
        "button", name="Fermer le panneau").first.evaluate("b => b.click()")
    expect(page.locator("#app-frame")).to_have_attribute("data-volet", "ferme")
    _nothing_marked(page)
    styles = page.evaluate(PAGE_JS, _key(page, "nom"))
    assert styles["bg"] != page.evaluate(THEME_JS)["--accent"]


def test_point_5_gone_on_preparer_on_another_tool_and_on_another_document(page, ui):
    _open(page, ui, f.kinds_pdf())
    nom = _key(page, "nom")
    _page_ctl(page, nom).click()
    assert _marked(page)["panel"] == [nom]
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role("button", name="Préparer").evaluate("b => b.click()")
    _nothing_marked(page)
    page.locator('[role=group][aria-label="Partie du formulaire"]').get_by_role("button", name="Remplir").click()
    _panel_ctl(page, nom).focus()
    assert _marked(page)["panel"] == [nom]
    # another tool: test_e46_b02_point_5_l_autre_outil_est.py presses a real one
    # another document: the field is gone with the first one
    ui.open_bytes(page, "autre.pdf", f.readonly_pdf())
    ui.wait_open(page, "autre.pdf", 1)
    page.wait_for_function("document.querySelector('#form-layer [aria-label=\"libre\"]')")
    _nothing_marked(page)


# ---- point 6: hovering ------------------------------------------------------------------

# The scroll of the page (the scroller of #viewer) and of the panel (the scroller of #panel-form).
SCROLLER = """(el) => { let p = el;
  while (p && !(p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY))) p = p.parentElement;
  return p || document.scrollingElement; }"""
SCROLLS_JS = """() => { const at = """ + SCROLLER + """;
  const v = at(document.getElementById('viewer')), s = at(document.getElementById('panel-form'));
  return {page: [v.scrollTop, v.scrollLeft], panel: [s.scrollTop, s.scrollLeft]}; }"""
# Scroll the page so that the control of `key` is out of view; true when it is.
AWAY_JS = """(key) => { const at = """ + SCROLLER + """;
  const c = document.querySelector('#form-layer [data-key="' + key + '"]'), p = at(document.getElementById('viewer'));
  const out = () => { const a = p.getBoundingClientRect(), b = c.getBoundingClientRect();
    return b.bottom <= a.top || b.top >= a.bottom; };
  for (const top of [0, p.scrollHeight]) { p.scrollTop = top; if (out()) return true; }
  return false; }"""


def test_point_6_hovering_gives_the_twin_a_dashed_outline_only(page, ui):
    _open(page, ui, f.kinds_pdf())
    theme = _theme(page)
    # zoomed in, the page scrolls: a scroll to the twin would show
    while page.locator("#zoom-factor").inner_text() != "300 %":
        page.locator("#btn-zoom-in").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    nom, ville = _key(page, "nom"), _key(page, "ville")
    _panel_ctl(page, nom).focus()
    _settle(page)
    _page_ctl(page, ville).scroll_into_view_if_needed()
    _settle(page)
    scrolls = page.evaluate(SCROLLS_JS)
    _page_ctl(page, ville).hover()
    _settle(page)
    assert page.evaluate(SCROLLS_JS) == scrolls                         # neither side scrolls
    row = page.evaluate(ROW_JS, ville)
    assert row["outline"] == ["dashed", "1px", theme["--accent"]], row
    assert row["bg"] != theme["--accent-soft"] and row["bar"][0] != "solid", row
    assert page.evaluate(TAG_JS)["text"] == "nom"                      # the field aimed at stays
    assert page.evaluate("document.activeElement.dataset.key") == nom
    page.mouse.move(2, 2)
    _settle(page)
    assert page.evaluate(ROW_JS, ville)["outline"][0] == "none"
    # from the panel: the field of the page takes the dashed outline, no wash, no tag
    assert page.evaluate(AWAY_JS, ville)                                # the twin out of view
    hovered = page.locator(PANEL).locator(f'[data-key="{ville}"]').locator("xpath=..")
    hovered.scroll_into_view_if_needed()
    _settle(page)
    scrolls = page.evaluate(SCROLLS_JS)
    hovered.hover()
    _settle(page)
    assert page.evaluate(SCROLLS_JS) == scrolls                         # neither side scrolls
    got = page.evaluate(PAGE_JS, ville)
    assert [got["style"], got["width"], got["color"]] == ["dashed", "1px", theme["--accent"]], got
    assert page.evaluate(WASH_JS, got["bg"])[3] == 1, got             # its own opaque background
    assert page.evaluate(TAG_JS)["text"] == "nom"
    page.mouse.move(2, 2)
    _settle(page)
    assert page.evaluate(PAGE_JS, ville)["style"] == "none"


# ---- point 7: nothing changes ---------------------------------------------------------

def test_point_7_no_value_no_order_no_change_no_history_and_no_request(page, ui):
    _open(page, ui, f.kinds_pdf())
    before = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")
    label = page.evaluate("Editor.state.doc.undo_label")
    requests = []
    page.on("request", lambda r: requests.append(r.url))
    nom = _key(page, "nom")
    _page_ctl(page, nom).click()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "remarque"
    _panel_ctl(page, _key(page, "ville")).focus()
    _page_ctl(page, _key(page, "accord")).hover()
    page.locator(PANEL).locator(f'[data-key="{nom}"]').locator("xpath=..").hover()
    _page_ctl(page, _key(page, "fixe")).click(force=True)
    page.wait_for_timeout(300)
    # the text layer of selection.js reads the tables of the page in its slow lane after an
    # opening, whatever the fields do: left aside, every other request counts
    assert [u for u in requests if "/api/selection/" not in u] == []
    assert page.evaluate("Editor.state.doc.modified") is False
    assert page.evaluate("Editor.state.doc.undo_label") == label
    assert page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields") == before


# ---- point 8: both themes, filled, read only, signed, one outline ---------------------

def test_point_8_both_themes_filled_read_only_and_one_outline_only(page, ui):
    _open(page, ui, f.kinds_pdf())
    for theme_name in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme_name:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme_name)
        theme = _theme(page)
        for label in ("ville", "accord"):           # a filled list, a box
            key = _key(page, label)
            _page_ctl(page, key).focus()
            _settle(page)
            got = _assert_page_on(page, key, theme)
            _assert_row_on(page, key, theme)
            assert got["shadow"] == "none", got
            if got["inner"] is not None:
                assert got["inner"] == "none", got     # the box has the outline, not also the box inside
        key = _key(page, "fixe")
        _page_ctl(page, key).click(force=True)
        _settle(page)
        assert _assert_page_on(page, key, theme)["value"] == "Valeur fixe"


def test_point_8_a_signed_field_is_shown_and_its_signature_shows_through(page, ui):
    _open(page, ui, _signed_pdf())
    theme = _theme(page)
    sig = page.locator("#form-layer").get_by_role("button", name="Champ signé\u00a0: signature")
    sig.focus()
    _settle(page)
    _assert_page_on(page, sig.get_attribute("data-key"), theme)


# ---- point 9: after a redraw ------------------------------------------------------------

def test_point_9_kept_after_filling_undoing_and_rotating_lost_when_the_field_is_gone(page, ui):
    _open(page, ui, f.kinds_pdf())
    theme = _theme(page)
    nom = _key(page, "nom")
    _page_ctl(page, nom).click()
    page.keyboard.type("Jeanne")
    page.keyboard.press("Enter")
    f.wait_fields(page, "(fs) => fs.find((x) => x.name === 'nom').value === 'Jeanne'")
    page.wait_for_timeout(300)
    _settle(page)
    _assert_page_on(page, nom, theme)
    _assert_row_on(page, nom, theme)
    # a box ticked then Ctrl+Z on it (the document is undone, the panel and the page read again)
    accord = _key(page, "accord")
    _page_ctl(page, accord).click()
    f.wait_fields(page, "(fs) => fs.find((x) => x.name === 'accord').value === true")
    page.keyboard.press("Control+z")
    f.wait_fields(page, "(fs) => fs.find((x) => x.name === 'accord').value === false")
    page.wait_for_timeout(300)
    _settle(page)
    _assert_page_on(page, accord, theme)
    _assert_row_on(page, accord, theme)
    # the page turned while the caret stays in the field: shown again on its new place
    _panel_ctl(page, nom).focus()
    page.evaluate("async () => { await Editor.api('/api/pages/rotate', {json: {pages: [0], delta: 90}}); await Editor.refresh(); }")
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    _settle(page)
    got = _assert_page_on(page, nom, theme)
    tag = page.evaluate(TAG_JS)
    assert tag["text"] == "nom" and abs(tag["rect"][0] - got["rect"][0]) <= 1, (tag, got)


def test_point_9_lost_on_both_sides_when_the_field_is_gone(page, ui):
    _open(page, ui, _two_pages_pdf(), pages=2)
    other = page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields.find((x) => x.page === 1)")
    _panel_ctl(page, f"1:{other['xref']}").focus()
    assert _marked(page)["panel"] == [f"1:{other['xref']}"]
    page.evaluate("async () => { await Editor.api('/api/pages/delete', {json: {pages: [1]}}); await Editor.refresh(); }")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length === 1")
    _nothing_marked(page)
