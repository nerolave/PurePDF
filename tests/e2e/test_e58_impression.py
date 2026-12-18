"""Step 58, recette points 4, 5 and 11 in Chromium: « Impression » and « Formulaires ».

« Demander quelles pages imprimer » unticked: « Imprimer » and Ctrl+P print the whole document at
once, « Imprimer une plage » appears in « Pages » and asks the scope, « PDF vers Word » asks the
file directly. Ticked (the default), the window of step 53 comes first and no « Imprimer une plage »
exists. ``window.print`` is replaced by a counter (as tests/e2e/test_e53_imprimer.py): no printer is
ever reached. « Rappeler les champs obligatoires vides à l'enregistrement » unticked: the save asks
nothing, the marks and the count stay.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e50_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences

COUNTER = """() => {
  window.__prints = [];
  window.print = () => {
    const v = document.getElementById('print-view');
    window.__prints.push(v ? v.querySelectorAll('img').length : 0);
  };
}"""


def put(page, **values):
    page.evaluate("""(v) => fetch('/api/options/reglages', {method: 'PUT', headers: {'Content-Type': 'application/json',
      'X-Editor-Token': new URLSearchParams(location.hash.slice(1)).get('token')}, body: JSON.stringify(v)})""", values)


def set_in_view(page, name, on):
    rail = page.get_by_role("navigation", name="Tâches")
    rail.get_by_role("button", name="Options", exact=True).click()
    box = page.locator("#panel-slot").get_by_role("checkbox", name=name, exact=True)
    box.set_checked(on)
    rail.get_by_role("button", name="Options", exact=True).click()


def prints(page, n):
    page.wait_for_function("(n) => window.__prints.length >= n", arg=n)
    page.wait_for_timeout(300)
    return page.evaluate("window.__prints")


def test_by_default_the_window_of_the_scope_comes_first_and_no_range_entry(page, ui):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    page.get_by_role("button", name="Imprimer", exact=True).click()
    expect(page.locator("#print-scope-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    ui.open_task(page, "Pages")
    expect(page.locator("#tool-print-range")).to_have_count(0)


def test_unticked_print_and_ctrl_p_print_everything_at_once(page):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    set_in_view(page, "Choisir les pages à imprimer", False)
    page.get_by_role("button", name="Imprimer", exact=True).click()
    assert prints(page, 1) == [5]
    expect(page.locator("#print-scope-dialog")).to_be_hidden()
    page.locator("#viewer").click()
    page.keyboard.press("Control+p")
    assert prints(page, 2) == [5, 5]
    expect(page.locator("#print-scope-dialog")).to_be_hidden()


def test_unticked_print_a_range_stays_in_pages_and_asks_the_scope(page, ui):
    page.evaluate(COUNTER)
    f.open_doc(page, f.words_pdf())
    set_in_view(page, "Choisir les pages à imprimer", False)
    ui.open_task(page, "Pages")
    entry = page.locator("#side").get_by_role("button", name="Imprimer une plage", exact=True)
    expect(entry).to_be_visible()
    entry.click()
    dialog = page.locator("#print-scope-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label("Page courante").check()
    dialog.get_by_role("button", name="Imprimer", exact=True).click()
    assert prints(page, 1) == [1]
    # ticked again: the entry goes, the window comes back
    set_in_view(page, "Choisir les pages à imprimer", True)
    ui.open_task(page, "Pages")
    expect(entry).to_be_hidden()
    page.get_by_role("button", name="Imprimer", exact=True).click()
    expect(dialog).to_be_visible()


def test_unticked_pdf_to_word_asks_the_file_directly(page, ui):
    f.open_doc(page, f.words_pdf())
    put(page, demander_portee=False)
    page.reload()
    page.evaluate("Editor.ready")
    page.wait_for_function("Editor.reglage('demander_portee') === false")
    ui.click_command(page, "PDF vers Word")
    expect(page.get_by_label("Chemin du fichier")).to_be_visible()
    expect(page.locator("#pages-word-dialog")).to_have_count(0)


def test_ticked_pdf_to_word_asks_the_scope_first(page, ui):
    f.open_doc(page, f.words_pdf())
    ui.click_command(page, "PDF vers Word")
    expect(page.locator("#pages-word-dialog")).to_be_visible()


# ---- « Formulaires » --------------------------------------------------------------------------

REMINDER = "#e50-reminder"


def _open_form(page, ui):
    ui.open_bytes(page, "obligatoires.pdf", e50_pdfs.required_form())
    ui.wait_open(page, "obligatoires.pdf", 2)
    ui.open_task(page, "Formulaire")


def _save_as(page, target):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(target))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()


def test_unticked_the_save_asks_nothing_and_the_marks_stay(page, ui, tmp_path):
    _open_form(page, ui)
    expect(page.get_by_text("4 champs obligatoires à remplir")).to_be_visible()
    set_in_view(page, "Rappel des champs obligatoires", False)
    ui.open_task(page, "Formulaire")
    target = tmp_path / "rempli.pdf"
    _save_as(page, target)
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    expect(page.locator(REMINDER)).to_be_hidden()
    assert target.exists()
    expect(page.get_by_text("4 champs obligatoires à remplir")).to_be_visible()


def test_ticked_the_save_asks_as_before(page, ui, tmp_path):
    _open_form(page, ui)
    _save_as(page, tmp_path / "rempli.pdf")
    expect(page.locator(REMINDER)).to_be_visible()
