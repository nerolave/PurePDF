"""Step 50, the required fields in « Remplir » (recette 50, points 1 to 4).

A required field still empty carries a mark on the page and in the list of the panel: a bar of
four pixels on its right side in the red of the theme (--danger) and the description « Champ
obligatoire, encore vide. ». The field aimed at of step 46 keeps its amber outline: the two
never look alike. The part above the panel counts the required fields left and « Champ
obligatoire suivant » goes to the next one, every page included. A save with required fields
still empty asks first: « Voir le premier » writes nothing, « Enregistrer quand même » saves
without asking again. The mark changes no value, no order of Tab, no « modifié », no history.

Every assertion reads the computed state of the page (getComputedStyle against the colour the
theme gives to --danger and --accent), the files on disk and the engine, never a class alone.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs, e50_pdfs

PANEL = "#panel-form"
SUMMARY = '[role=region][aria-label="Champs obligatoires"]'
REMINDER = "#e50-reminder"

COLOURS_JS = """() => {
  const probe = document.createElement('div');
  document.getElementById('app-frame').appendChild(probe);
  const out = {};
  for (const v of ['--danger', '--accent']) {
    probe.style.color = 'var(' + v + ')';
    out[v] = getComputedStyle(probe).color;
  }
  probe.remove();
  return out;
}"""

# The mark of every control of either side: {key: {page, panel}}, each the computed box-shadow
# (of a text field or list on the page, of the row in the panel; for a check box or radio button,
# the bar its box paints by ::after, 50/B07) and the
# description read by a screen reader.
MARKS_JS = """() => {
  const out = {};
  const desc = (c) => {
    const id = c.getAttribute('aria-describedby');
    const d = id && document.getElementById(id);
    return d ? d.textContent : null;
  };
  for (const c of document.querySelectorAll('#form-layer .e08f-field[data-key]')) {
    const box = c.closest('.e08f-box');
    const el = box || c;
    const s = getComputedStyle(el);
    // the bar of a check box or radio button is the ::after of its box, above the input (50/B07):
    // written here in the form of the inset shadow of the other fields
    const a = box && getComputedStyle(box, '::after');
    const mark = !box ? s.boxShadow
      : a.content === 'none' || a.content === 'normal' ? 'none' : a.backgroundColor + ' -' + a.width + ' 0px 0px 0px inset';
    out[c.dataset.key] = Object.assign(out[c.dataset.key] || {}, {page: mark, pageDesc: desc(c),
      outline: [s.outlineStyle, s.outlineColor]});
  }
  for (const c of document.querySelectorAll('#panel-form [data-key]')) {
    const row = c.closest('.fr');
    out[c.dataset.key] = Object.assign(out[c.dataset.key] || {}, {panel: getComputedStyle(row).boxShadow,
      panelDesc: desc(c)});
  }
  return out;
}"""

NOTE = "Champ obligatoire, encore vide."


def _open(page, ui, data=None, name="obligatoires.pdf"):
    ui.open_bytes(page, name, data or e50_pdfs.required_form())
    ui.wait_open(page, name, 2)
    ui.open_task(page, "Formulaire")
    expect(page.locator(PANEL + " [data-key]").first).to_be_attached()


def _fields(page) -> list:
    return page.evaluate("async () => (await Editor.api('/api/overlay/fields')).fields")


def _keys(page, name) -> list:
    return [f"{f['page']}:{f['xref']}" for f in _fields(page) if f["name"] == name]


def _settle(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _marked(got: dict, colours: dict) -> bool:
    return colours["--danger"] in got and "inset" in got and "-4px" in got


def _names_marked(page, colours) -> dict:
    """{name: (page side marked, panel side marked)} for the fields drawn on each side."""
    marks = page.evaluate(MARKS_JS)
    out = {}
    for f in _fields(page):
        m = marks.get(f"{f['page']}:{f['xref']}")
        if not m:
            continue
        side = (_marked(m["page"], colours) if "page" in m else None,
                _marked(m["panel"], colours) if "panel" in m else None)
        assert (m.get("pageDesc") == NOTE) == bool(side[0]) or "page" not in m, (f["name"], m)
        assert (m.get("panelDesc") == NOTE) == bool(side[1]) or "panel" not in m, (f["name"], m)
        out.setdefault(f["name"], side)
    return out


def _wait_count(page, text):
    expect(page.locator(SUMMARY).locator("p")).to_have_text(text)


# ---- point 1: the mark ------------------------------------------------------------------------

def test_point_1_required_empty_fields_are_marked_on_the_page_and_in_the_panel_in_both_themes(page, ui):
    _open(page, ui)
    _wait_count(page, "4 champs obligatoires à remplir")
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        _settle(page)
        colours = page.evaluate(COLOURS_JS)
        assert colours["--danger"] != colours["--accent"], colours
        got = _names_marked(page, colours)
        # page 1 is drawn; « remarque » (page 2) is in the panel
        assert got["nom"] == (True, True), got
        assert got["accord"] == (True, True), got
        assert got["reponse"] == (True, True), got
        assert got["remarque"][1] is True, got
        # optional fields and the read only required field carry no mark
        assert got["ville"] == (False, False), got
        assert got["fixe"] == (False, False), got
        # the field aimed at (step 46) keeps its amber outline beside the red bar: never one
        # look for both
        nom = _keys(page, "nom")[0]
        page.locator(f'#form-layer [data-key="{nom}"]').focus()
        _settle(page)
        m = page.evaluate(MARKS_JS)[nom]
        assert m["outline"] == ["solid", colours["--accent"]], m
        assert _marked(m["page"], colours), m
        ville = _keys(page, "ville")[0]
        page.locator(f'#form-layer [data-key="{ville}"]').focus()
        _settle(page)
        m = page.evaluate(MARKS_JS)[ville]
        assert m["outline"][1] == colours["--accent"] and m["page"] == "none", m


def test_point_1_the_mark_leaves_while_typing_and_a_radio_group_counts_once(page, ui):
    _open(page, ui)
    colours = page.evaluate(COLOURS_JS)
    _wait_count(page, "4 champs obligatoires à remplir")
    nom = _keys(page, "nom")[0]
    control = page.locator(f'#form-layer [data-key="{nom}"]')
    control.click()
    page.keyboard.type("J")  # not written yet: the mark follows the typing
    _settle(page)
    assert _names_marked(page, colours)["nom"][0] is False
    _wait_count(page, "3 champs obligatoires à remplir")
    page.keyboard.press("Backspace")
    _settle(page)
    assert _names_marked(page, colours)["nom"][0] is True
    _wait_count(page, "4 champs obligatoires à remplir")
    # a radio group is empty until one button is chosen; one button chosen fills the group
    radios = _keys(page, "reponse")
    page.locator(f'#form-layer [data-key="{radios[1]}"]').click()
    _wait_count(page, "3 champs obligatoires à remplir")
    for _ in range(50):
        if any(f["value"] for f in _fields(page) if f["name"] == "reponse"):
            break
        page.wait_for_timeout(100)
    _settle(page)
    assert _names_marked(page, colours)["reponse"] == (False, False)
    # a check box: empty until ticked
    page.locator(f'#form-layer [data-key="{_keys(page, "accord")[0]}"]').click()
    _wait_count(page, "2 champs obligatoires à remplir")


# ---- point 2: the count and the next one ---------------------------------------------------------

def test_point_2_the_count_and_the_next_one_across_the_pages(page, ui):
    _open(page, ui)
    _wait_count(page, "4 champs obligatoires à remplir")
    nxt = page.locator(SUMMARY).get_by_role("button", name="Champ obligatoire suivant", exact=True)
    order = [_keys(page, n)[0] for n in ("nom", "accord", "reponse", "remarque")]
    seen = []
    for _ in range(5):
        nxt.click()
        _settle(page)
        seen.append(page.evaluate("document.activeElement.dataset.key"))
    assert seen == order + [order[0]], seen
    # the field of page 2 is brought into view on the page too (the field aimed at of step 46)
    nxt.click()
    nxt.click()
    nxt.click()
    expect(page.locator(f'#form-layer [data-key="{order[3]}"]')).to_be_in_viewport()
    # everything filled: the count says so and the button leaves
    page.keyboard.type("Rien")
    page.keyboard.press("Tab")
    for key in order[:3]:
        el = page.locator(f'#panel-form [data-key="{key}"]')
        if el.get_attribute("type") in ("checkbox", "radio"):
            el.check()
        else:
            el.fill("Jeanne")
            el.press("Enter")
    _wait_count(page, "Tous les champs obligatoires sont remplis.")
    expect(nxt).to_be_hidden()


def test_point_2_no_summary_without_required_field(page, ui):
    _open(page, ui, e03_pdfs.form_pdf(), "formulaire.pdf")
    page.wait_for_timeout(500)
    expect(page.locator(SUMMARY)).to_be_hidden()


# ---- point 3: the reminder ------------------------------------------------------------------------

def _save_as(page, target):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()


def _value_in(path, name):
    doc = pymupdf.open(path)
    try:
        return next(w.field_value for p in doc for w in p.widgets() if w.field_name == name)
    finally:
        doc.close()


def test_point_3_see_the_first_writes_no_file_and_keeps_name_and_path(page, ui, tmp_path):
    _open(page, ui)
    before = page.evaluate("[Editor.state.doc.name, Editor.state.doc.path, Editor.state.doc.revision]")
    target = tmp_path / "rempli.pdf"
    _save_as(page, target)
    expect(page.locator(REMINDER)).to_be_visible()
    expect(page.locator("#e50-reminder-text")).to_contain_text("4 champs obligatoires sont encore vides.")
    page.locator(REMINDER).get_by_role("button", name="Voir le premier", exact=True).click()
    expect(page.locator(REMINDER)).to_be_hidden()
    page.wait_for_timeout(500)
    assert not target.exists()
    assert page.evaluate("[Editor.state.doc.name, Editor.state.doc.path, Editor.state.doc.revision]") == before
    # the first one has the caret, in « Remplir »
    assert page.evaluate("document.activeElement.dataset.key") == _keys(page, "nom")[0]
    expect(page.locator(".message", has_text="Document enregistré")).to_have_count(0)


def test_point_3_escape_stops_the_save_without_moving(page, ui, tmp_path):
    _open(page, ui)
    target = tmp_path / "rempli.pdf"
    _save_as(page, target)
    expect(page.locator(REMINDER)).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(REMINDER)).to_be_hidden()
    page.wait_for_timeout(500)
    assert not target.exists()


def test_point_3_save_anyway_saves_and_asks_once_even_over_an_existing_file(page, ui, tmp_path):
    _open(page, ui)
    target = tmp_path / "rempli.pdf"
    target.write_bytes(b"old")  # the save asks again to replace it: the reminder does not
    page.evaluate("""() => { window.e50Asked = 0;
      new MutationObserver(() => { if (document.getElementById('e50-reminder').open) window.e50Asked++; })
        .observe(document.getElementById('e50-reminder'), {attributes: true, attributeFilter: ['open']}); }""")
    page.on("dialog", lambda d: d.accept())
    _save_as(page, target)
    page.locator(REMINDER).get_by_role("button", name="Enregistrer quand même", exact=True).click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert target.read_bytes()[:4] == b"%PDF"
    assert page.evaluate("window.e50Asked") == 1


def test_point_3_the_text_typed_before_the_save_counts(page, ui, tmp_path):
    _open(page, ui)
    nom = _keys(page, "nom")[0]
    page.locator(f'#panel-form [data-key="{nom}"]').click()
    page.keyboard.type("Jeanne Martin")
    target = tmp_path / "rempli.pdf"
    page.keyboard.press("Control+Shift+s")
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator("#e50-reminder-text")).to_contain_text("3 champs obligatoires sont encore vides.")
    page.locator(REMINDER).get_by_role("button", name="Enregistrer quand même", exact=True).click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert _value_in(target, "nom") == "Jeanne Martin"


def test_point_3_no_reminder_without_required_field_nor_once_all_are_filled(page, ui, tmp_path):
    _open(page, ui, e03_pdfs.form_pdf(), "formulaire.pdf")
    first = tmp_path / "sans.pdf"
    _save_as(page, first)
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert first.exists()
    expect(page.locator(REMINDER)).to_be_hidden()

    _open(page, ui)
    for name in ("nom", "remarque"):
        el = page.locator(f'#panel-form [data-key="{_keys(page, name)[0]}"]')
        el.fill("Rempli")
        el.press("Enter")
    page.locator(f'#panel-form [data-key="{_keys(page, "accord")[0]}"]').check()
    page.locator(f'#panel-form [data-key="{_keys(page, "reponse")[0]}"]').check()
    _wait_count(page, "Tous les champs obligatoires sont remplis.")
    second = tmp_path / "rempli.pdf"
    _save_as(page, second)
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré\u00a0: " + str(second))
    expect(page.locator(REMINDER)).to_be_hidden()
    assert _value_in(second, "remarque") == "Rempli"


def test_point_3_the_save_asked_at_the_closing_of_the_window_asks_too(page, ui, tmp_path):
    _open(page, ui)
    nom = _keys(page, "nom")[0]
    el = page.locator(f'#panel-form [data-key="{nom}"]')
    el.fill("Modifié")
    el.press("Enter")
    expect(page.locator(PANEL)).to_be_visible()
    for _ in range(50):
        if page.evaluate("Editor.state.doc.modified"):
            break
        page.wait_for_timeout(100)
    page.evaluate("() => { Editor.askClose(true); }")
    expect(page.locator("#close-dialog")).to_be_visible()
    page.locator("#close-dialog").get_by_role("button", name="Enregistrer", exact=True).click()
    target = tmp_path / "ferme.pdf"
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator("#e50-reminder-text")).to_contain_text("3 champs obligatoires sont encore vides.")
    page.locator(REMINDER).get_by_role("button", name="Voir le premier", exact=True).click()
    page.wait_for_timeout(500)
    assert not target.exists()
    assert page.evaluate("document.activeElement.dataset.key") == _keys(page, "accord")[0]


# ---- point 4: nothing else changes -----------------------------------------------------------------

STATE_JS = """async () => {
  const doc = Editor.state.doc;
  const tabs = (sel) => [...document.querySelectorAll(sel)].map((c) => [c.getAttribute('aria-label') || c.dataset.key, c.tabIndex]);
  return {modified: doc.modified, undo: doc.can_undo, label: doc.undo_label, revision: doc.revision,
          values: (await Editor.api('/api/overlay/fields')).fields.map((f) => [f.name, f.value]),
          page: tabs('#form-layer [data-key]'), panel: tabs('#panel-form [data-key]').map((t) => t[1])};
}"""


def test_point_4_the_mark_changes_no_value_tab_order_modified_nor_history(page, ui):
    # the same form without any flag « required »: same controls, same order of Tab
    _open(page, ui, e03_pdfs.form_pdf(), "formulaire.pdf")
    page.wait_for_timeout(300)
    plain = page.evaluate(STATE_JS)
    _open(page, ui)
    _wait_count(page, "4 champs obligatoires à remplir")
    page.locator(SUMMARY).get_by_role("button", name="Champ obligatoire suivant", exact=True).click()
    _settle(page)
    marked = page.evaluate(STATE_JS)
    assert (marked["modified"], marked["undo"]) == (False, False), marked
    assert marked["values"] == plain["values"]
    assert marked["page"] == plain["page"]
    assert marked["panel"] == plain["panel"]
    # the tab order of the page follows the order of its fields, as before
    names = [c[0] for c in marked["page"]]
    assert names.index("nom") < names.index("accord") < names.index("ville")
