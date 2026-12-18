"""Fix « signature volet » (B05 of step 46): a signature field has its row in the list « Remplir ».

The panel « Formulaire », part « Remplir » (overlay.js), listed the fields of `fields` only; the
signature fields come in `others` of GET /api/overlay/fields and were drawn on the page alone
(formulaire.js, lot D2 of step 08). So the field aimed at of step 46 had no twin in the panel
for a signature (recette 46, point 4).

Expected: one row per signature field, in the list of its page: its name, its state (« à signer »
or « signé », the `signed` the page reads too), no control to type in; a click on the row or the
focus aims at the field as for the other kinds, and the look of step 46 (bar, tint, name in amber;
outline, wash and tag on the page; dashed outline of the twin under the pointer; brought into
view) holds on both sides. Every assertion reads the computed state of the page against the
colours the theme gives to the variables of app.css.

The PDF is made by the test: a text field, an empty signature field and a second signature field
that carries a value /V.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e08_formulaires_pdfs as f

W = pymupdf
PANEL = "#panel-form"
SIG_V = "<< /Type /Sig /Filter /Adobe.PPKLite /SubFilter /adbe.pkcs7.detached /ByteRange [0 0 0 0] /Contents <00> >>"

THEME_JS = """() => {
  const probe = document.createElement('div');
  document.getElementById('app-frame').appendChild(probe);
  const out = {};
  for (const v of ['--accent', '--accent-soft', '--accent-ink']) {
    probe.style.color = 'var(' + v + ')';
    out[v] = getComputedStyle(probe).color;
  }
  probe.remove();
  return out;
}"""

# The rows of the panel: text of the name, of the state, controls to type in, key.
ROWS_JS = """() => [...document.querySelectorAll('#panel-form .e03-form .fr')].map((r) => {
  const name = r.querySelector(':scope > .lb') || r.querySelector(':scope > span');
  const key = r.querySelector('[data-key]');
  return {name: name ? name.textContent : null, text: r.textContent,
          inputs: r.querySelectorAll('input, textarea, select, button, [contenteditable]').length,
          key: key ? key.dataset.key : null, state: key && !key.matches('input, textarea, select') ? key.textContent : null};
})"""

ROW_JS = """(key) => {
  const c = document.querySelector('#panel-form [data-key="' + key + '"]');
  if (!c) return null;
  const row = c.closest('.fr');
  const s = getComputedStyle(row), n = getComputedStyle(row.querySelector(':scope > .lb'));
  return {bar: [s.borderLeftStyle, s.borderLeftWidth, s.borderLeftColor], bg: s.backgroundColor,
          name: n.color, outline: [s.outlineStyle, s.outlineWidth, s.outlineColor]};
}"""

PAGE_JS = """(key) => {
  const s = getComputedStyle(document.querySelector('#form-layer [data-key="' + key + '"]'));
  return [s.outlineStyle, s.outlineWidth, s.outlineColor];
}"""

TAG_JS = """() => { const t = document.querySelector('.e46-tag');
  return t && !t.hidden && t.getClientRects().length ? t.textContent : null; }"""


def _save(doc) -> bytes:
    data = doc.tobytes()
    doc.close()
    return data


def _pdf(lines: int = 0) -> bytes:
    """« nom » (text), « accord » (signature, empty), « visa » (signature with a value /V), and
    `lines` more text fields down the page."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    f._widget(page, W.PDF_WIDGET_TYPE_TEXT, "nom", (50, 30, 300, 50), field_value="")
    for i in range(lines):
        y = 60 + i * 22
        f._widget(page, W.PDF_WIDGET_TYPE_TEXT, f"ligne{i + 1:02d}", (50, y, 300, y + 18), field_value="")
    f._widget(page, W.PDF_WIDGET_TYPE_SIGNATURE, "accord", (320, 30, 560, 80))
    f._widget(page, W.PDF_WIDGET_TYPE_SIGNATURE, "visa", (320, 760, 560, 810))
    data = _save(doc)
    doc = pymupdf.open(stream=data, filetype="pdf")
    (visa,) = [w for w in doc[0].widgets() if w.field_name == "visa"]
    doc.xref_set_key(visa.xref, "V", SIG_V)
    return _save(doc)


def _only_signature_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    f._widget(page, W.PDF_WIDGET_TYPE_SIGNATURE, "accord", (320, 30, 560, 80))
    return _save(doc)


def _open(page, ui, data, name="signature-volet.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelector('#panel-form .e03-form').textContent.length > 0")


def _settle(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _sig(page, label):
    return page.locator("#form-layer").get_by_role("button", name=label, exact=True)


def _row(page, name):
    """The row of the panel whose name is `name`, found by what the human reads."""
    rows = [r for r in page.evaluate(ROWS_JS) if r["name"] == name]
    assert len(rows) == 1, f"one row named {name!r} is expected in the panel, got {page.evaluate(ROWS_JS)}"
    return rows[0]


def test_each_signature_field_has_a_row_with_its_name_and_its_state_and_nothing_to_type_in(page, ui):
    _open(page, ui, _pdf())
    # the page says which one is signed (08/B07): the panel says the same
    expect(_sig(page, "Signer\u00a0: accord")).to_have_text("Signer ici")
    expect(_sig(page, "Champ signé\u00a0: visa")).to_have_count(1)
    accord, visa = _row(page, "accord"), _row(page, "visa")
    assert accord["state"] == "à signer" and visa["state"] == "signé", (accord, visa)
    assert accord["inputs"] == 0 and visa["inputs"] == 0, (accord, visa)
    # the same key page:xref as the twin of the page
    assert accord["key"] == _sig(page, "Signer\u00a0: accord").get_attribute("data-key")
    assert visa["key"] == _sig(page, "Champ signé\u00a0: visa").get_attribute("data-key")
    # after the fields the human fills, as Tab goes on the page; counted with them
    names = [r["name"] for r in page.evaluate(ROWS_JS)]
    assert names == ["nom", "accord", "visa"], names
    expect(page.locator(f"{PANEL} .frm-h .lb")).to_have_text("3 champs")
    expect(page.get_by_role("navigation", name="Tâches").get_by_role("button", name="Formulaire", exact=True)
           ).to_contain_text("3")


def test_a_document_with_a_signature_field_only_lists_it(page, ui):
    _open(page, ui, _only_signature_pdf())
    assert _row(page, "accord")["state"] == "à signer"
    expect(page.locator(f"{PANEL} .e03-form")).not_to_contain_text("Ce document n'a aucun champ de formulaire.")
    expect(page.locator(f"{PANEL} .frm-h .lb")).to_have_text("1 champ")


def test_a_signature_field_aimed_at_on_the_page_shows_its_row(page, ui):
    """The test set aside at step 46 (B05): Tab from « nom » on the page reaches the signature."""
    _open(page, ui, _pdf())
    theme = page.evaluate(THEME_JS)
    page.locator("#form-layer").get_by_label("nom", exact=True).click()
    page.keyboard.press("Tab")
    _settle(page)
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Signer\u00a0: accord"
    key = _sig(page, "Signer\u00a0: accord").get_attribute("data-key")
    assert page.evaluate(PAGE_JS, key) == ["solid", "2px", theme["--accent"]]
    row = page.evaluate(ROW_JS, _row(page, "accord")["key"])
    assert row["bar"] == ["solid", "3px", theme["--accent"]], row
    assert row["bg"] == theme["--accent-soft"] and row["name"] == theme["--accent-ink"], row
    # one field at a time: the row of the other signature is not shown
    other = page.evaluate(ROW_JS, _row(page, "visa")["key"])
    assert other["bar"][0] == "none" and other["bg"] != theme["--accent-soft"], other
    # the signed one too, by the caret
    _sig(page, "Champ signé\u00a0: visa").focus()
    _settle(page)
    row = page.evaluate(ROW_JS, _row(page, "visa")["key"])
    assert row["bar"] == ["solid", "3px", theme["--accent"]], row
    assert page.evaluate(ROW_JS, _row(page, "accord")["key"])["bar"][0] == "none"


def test_a_click_on_the_row_or_tab_in_the_panel_aims_at_the_field_on_the_page(page, ui):
    _open(page, ui, _pdf())
    theme = page.evaluate(THEME_JS)
    accord, visa = _row(page, "accord"), _row(page, "visa")
    # a click on the name of the row, as on the label of another kind
    page.locator(f"{PANEL} .e03-form .fr > .lb", has_text="accord").click()
    _settle(page)
    assert page.evaluate("document.activeElement.closest('#panel-form .fr') && document.activeElement.dataset.key") == accord["key"]
    assert page.evaluate(PAGE_JS, accord["key"]) == ["solid", "2px", theme["--accent"]]
    assert page.evaluate(TAG_JS) == "accord"
    row = page.evaluate(ROW_JS, accord["key"])
    assert row["bar"] == ["solid", "3px", theme["--accent"]] and row["bg"] == theme["--accent-soft"], row
    # Tab goes on to the next row, the signed one; the page follows
    page.keyboard.press("Tab")
    _settle(page)
    assert page.evaluate("document.activeElement.dataset.key") == visa["key"]
    assert page.evaluate(PAGE_JS, visa["key"]) == ["solid", "2px", theme["--accent"]]
    assert page.evaluate(TAG_JS) == "visa"
    assert page.evaluate(PAGE_JS, accord["key"])[0] != "solid" or page.evaluate(PAGE_JS, accord["key"])[1] != "2px"
    # and from the field before it in the panel, Tab reaches the first signature row
    page.locator(PANEL).get_by_label("nom", exact=True).click()
    page.keyboard.press("Tab")
    _settle(page)
    assert page.evaluate("document.activeElement.dataset.key") == accord["key"]
    # nothing was written, nothing opened: aiming at a field is not signing it
    assert page.evaluate("Editor.state.doc.can_undo") is False
    expect(page.get_by_role("dialog")).to_have_count(0)


def test_the_twin_of_a_signature_under_the_pointer_takes_the_dashed_outline(page, ui):
    _open(page, ui, _pdf())
    theme = page.evaluate(THEME_JS)
    key = _row(page, "accord")["key"]
    page.locator(f"{PANEL} .e03-form .fr > .lb", has_text="accord").hover()
    _settle(page)
    assert page.evaluate(PAGE_JS, key) == ["dashed", "1px", theme["--accent"]]
    assert page.evaluate(TAG_JS) is None
    _sig(page, "Champ signé\u00a0: visa").hover()
    _settle(page)
    assert page.evaluate(ROW_JS, _row(page, "visa")["key"])["outline"] == ["dashed", "1px", theme["--accent"]]
    assert page.evaluate(PAGE_JS, key)[0] != "dashed"
    page.mouse.move(2, 2)
    _settle(page)
    assert page.evaluate(ROW_JS, _row(page, "visa")["key"])["outline"][0] != "dashed"


def test_the_row_of_a_signature_aimed_at_on_the_page_is_brought_into_view(page, ui):
    _open(page, ui, _pdf(lines=30))
    seen_js = """(key) => {
      const row = document.querySelector('#panel-form [data-key="' + key + '"]').closest('.fr');
      let sc = row.parentElement;
      while (sc && !(sc.scrollHeight > sc.clientHeight && /auto|scroll/.test(getComputedStyle(sc).overflowY))) sc = sc.parentElement;
      const r = row.getBoundingClientRect(), b = sc.getBoundingClientRect();
      return {seen: r.top >= b.top && r.bottom <= b.bottom, scrolled: sc.scrollTop};
    }"""
    key = _row(page, "visa")["key"]
    before = page.evaluate(seen_js, key)
    assert not before["seen"] and before["scrolled"] == 0, before   # precondition: the row is below the fold
    _sig(page, "Champ signé\u00a0: visa").focus()
    _settle(page)
    after = page.evaluate(seen_js, key)
    assert after["seen"] and after["scrolled"] > 0, after
    assert page.evaluate("document.activeElement.getAttribute('aria-label')") == "Champ signé\u00a0: visa"
