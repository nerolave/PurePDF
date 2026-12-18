"""Step 30, B14 of step 29 (recette 30, point 19): a choice deleted while the default is written.

Defect: in a Liste with the choices Alpha, Beta, Gamma, the user chooses Beta in « Choix par
défaut », then at once deletes Alpha while that write is still running: the panel is built again
from the document of before the write, and « Choix par défaut » shows « Aucun » until every write
has ended.

Expected: « Choix par défaut » keeps Beta all along; the document ends with Beta, Gamma, default Beta.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e29_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"


def _until(page, expr, arg=None, timeout=10.0):
    """Poll `expr` until true. It may return a promise (Editor.api): page.wait_for_function takes
    a pending promise for a truthy value and returns at once, page.evaluate awaits it."""
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still false after {timeout} s: {expr}")


def _props(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"][0]["props"]


def test_the_default_stays_shown_while_another_choice_is_deleted(page, ui):
    ui.open_bytes(page, "liste.pdf", e29_pdfs.no_field_pdf())
    ui.wait_open(page, "liste.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.locator(TYPES).get_by_role("button", name="Liste", exact=True).click()
    img = page.locator("#page-image").bounding_box()
    page.mouse.click(round(img["x"] + 120), round(img["y"] + 120))
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 1)")
    for n, label in enumerate(["Alpha", "Beta", "Gamma"], start=1):
        new = page.locator(PROPS).get_by_label("Nouveau choix", exact=True)
        new.fill(label)
        new.press("Enter")
        _until(page, "(n) => Editor.api('/api/formprep/fields')"
                               ".then(d => d.fields[0].props.choices.length === n)", arg=n)
        expect(page.locator(PROPS).get_by_label(f"Choix {n}", exact=True)).to_have_value(label)
    before = _props(page)
    if [c["label"] for c in before["choices"]] != ["Alpha", "Beta", "Gamma"] or before.get("default"):
        raise RuntimeError(f"precondition: choices Alpha, Beta, Gamma without default, read {before}")

    # each write of a property answers 1 s late: the next gesture comes while it is still running
    page.evaluate("""() => {
      const real = window.fetch;
      window.fetch = async (path, init) => {
        const reply = await real(path, init);
        if (String(path).includes('/api/formprep/props')) await new Promise((r) => setTimeout(r, 1000));
        return reply;
      };
    }""")
    default = page.locator(PROPS).get_by_label("Choix par défaut", exact=True)
    default.select_option(label="Beta")
    page.locator(PROPS).get_by_role("button", name="Supprimer : Alpha", exact=True).click()
    # read while both writes run: the list of the default shows Beta, never « Aucun »
    seen = []
    for _ in range(8):
        seen.append(page.locator(PROPS).get_by_label("Choix par défaut", exact=True).evaluate(
            "(s) => s.options[s.selectedIndex] && s.options[s.selectedIndex].textContent"))
        page.wait_for_timeout(150)
    page.wait_for_timeout(2500)  # every write queued has ended
    after = _props(page)
    if [c["label"] for c in after["choices"]] != ["Beta", "Gamma"]:
        raise RuntimeError(f"precondition: Alpha deleted, read {after['choices']}")
    assert after.get("default") == "Beta", after
    assert seen == ["Beta"] * len(seen), f"« Choix par défaut » shown while the writes ran: {seen}"
    expect(page.locator(PROPS).get_by_label("Choix par défaut", exact=True)).to_have_value("Beta")
