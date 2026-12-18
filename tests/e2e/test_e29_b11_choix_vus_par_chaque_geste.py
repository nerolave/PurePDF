"""Step 29, B11 (category): every gesture on the choices starts from the choices the user sees.

The defect B11 (test_e29_choix_renomme_puis_descendu.py) is one case: a gesture on the choices of
a list was computed from the choices of the document, before the writes still queued were done,
and its own write put back what an earlier gesture had changed. These tests check the other
gestures of the category: a choice renamed then another one deleted, a choice renamed then chosen
as the default, a choice moved twice before the first write ended, and a new choice being typed
while another gesture rebuilds the panel.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"


def _field(page):
    fields = page.evaluate("Editor.api('/api/formprep/fields')")["fields"]
    return fields[0]["props"] if fields else None


def _labels(page):
    props = _field(page)
    return [c["label"] for c in props["choices"]] if props else None


def _list_with_alpha_beta_gamma(page, ui):
    ui.open_bytes(page, "liste.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "liste.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Liste déroulante", exact=True).click()
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(round(img["x"] + 120), round(img["y"] + 120))
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    for n, label in enumerate(["Alpha", "Beta", "Gamma"], start=1):
        new = page.locator(PROPS).get_by_label("Nouveau choix", exact=True)
        new.fill(label)
        new.press("Enter")
        page.wait_for_function("(n) => Editor.api('/api/formprep/fields')"
                               ".then(d => d.fields[0].props.choices.length === n)", arg=n)
        expect(page.locator(PROPS).get_by_label(f"Choix {n}", exact=True)).to_have_value(label)
    if _labels(page) != ["Alpha", "Beta", "Gamma"]:
        raise RuntimeError(f"precondition: the choices Alpha, Beta, Gamma, read {_labels(page)}")


def _type_over_first(page, text):
    first = page.locator(PROPS).get_by_label("Choix 1", exact=True)
    first.click()
    first.press("Control+a")
    page.keyboard.type(text)


def _slow_writes(page):
    """Each write of a property answers 1 s late: a second gesture comes before the first ended."""
    page.evaluate("""() => {
      const real = window.fetch;
      window.fetch = async (path, init) => {
        const reply = await real(path, init);
        if (String(path).includes('/api/formprep/props')) await new Promise((r) => setTimeout(r, 1000));
        return reply;
      };
    }""")


def _settled(page):
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => true)")
    page.wait_for_timeout(3000)  # every write queued has ended


def test_a_choice_renamed_then_another_deleted_keeps_its_new_name(page, ui):
    _list_with_alpha_beta_gamma(page, ui)
    _type_over_first(page, "Alfa")
    page.locator(PROPS).get_by_role("button", name="Supprimer : Gamma", exact=True).click()
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices.length === 2)")
    _settled(page)
    assert _labels(page) == ["Alfa", "Beta"], f"the name typed before « Supprimer » is lost: {_labels(page)}"


def test_a_choice_moved_twice_at_once_goes_down_twice(page, ui):
    _list_with_alpha_beta_gamma(page, ui)
    _slow_writes(page)
    page.locator(PROPS).get_by_role("button", name="Descendre : Alpha", exact=True).click()
    # at once, before the first write ended: the panel shows Alpha second, its button moves it last
    expect(page.locator(PROPS).get_by_label("Choix 2", exact=True)).to_have_value("Alpha", timeout=300)
    page.locator(PROPS).get_by_role("button", name="Descendre : Alpha", exact=True).click()
    _settled(page)
    assert _labels(page) == ["Beta", "Gamma", "Alpha"], f"the second « Descendre » did not move Alpha: {_labels(page)}"


def test_a_choice_renamed_then_chosen_as_default_is_the_default(page, ui):
    _list_with_alpha_beta_gamma(page, ui)
    _slow_writes(page)
    _type_over_first(page, "Alfa")
    page.locator(PROPS).get_by_role("button", name="Descendre : Alpha", exact=True).click()
    expect(page.locator(PROPS).get_by_label("Choix 2", exact=True)).to_have_value("Alfa", timeout=300)
    page.locator(PROPS).get_by_label("Choix par défaut", exact=True).select_option(label="Alfa")
    _settled(page)
    props = _field(page)
    assert [c["label"] for c in props["choices"]] == ["Beta", "Alfa", "Gamma"], props["choices"]
    assert props["default"] == "Alfa", f"the default chosen is not the choice renamed: {props['default']!r}"


def test_a_new_choice_being_typed_stays_typed_when_another_choice_moves(page, ui):
    _list_with_alpha_beta_gamma(page, ui)
    new = page.locator(PROPS).get_by_label("Nouveau choix", exact=True)
    new.fill("Delta")
    page.locator(PROPS).get_by_role("button", name="Descendre : Alpha", exact=True).click()
    page.wait_for_function("Editor.api('/api/formprep/fields').then(d => d.fields[0].props.choices[0].label === 'Beta')")
    _settled(page)
    expect(page.locator(PROPS).get_by_label("Nouveau choix", exact=True)).to_have_value("Delta")
    assert _labels(page) == ["Beta", "Alpha", "Gamma"], _labels(page)
