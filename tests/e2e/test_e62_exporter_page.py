"""Step 62, points 1 to 7, 12 and 13 of the recipe, by the page: the button « Exporter » of
« Convertir », its scope, Échap, its format, the name proposed, the message of success, the page
and the zoom that do not move, the PDF whose copy is forbidden, and « Annuler » of a long export.
"""

from __future__ import annotations

import os

from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g
from fixtures import e62_pdfs as h
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def _ask(page, ui):
    ui.command(page, "Exporter").click()
    dialog = page.locator("#export-scope-dialog")
    expect(dialog).to_be_visible()
    return dialog


def _format(page, label):
    dialog = page.locator("#export-format-dialog")
    expect(dialog).to_be_visible()
    dialog.get_by_label(label).check()
    dialog.get_by_role("button", name="Choisir le fichier").click()


def _view(page) -> dict:
    return page.evaluate("() => ({page: Editor.state.page, zoom: Editor.state.zoom, "
                         "selection: Editor.state.selection.slice(), top: document.getElementById('viewer').scrollTop})")


def test_the_button_joins_convertir_after_pdf_vers_word(page, ui):
    labels = page.evaluate("""() => Array.from(document.querySelectorAll(
        '#extra-tools .task-cmds[data-task="convertir"] .cmd')).map(b => b.getAttribute('aria-label'))""")
    # Step 63 adds « Données du formulaire » right after « Exporter ».
    assert labels == ["Images vers PDF", "PDF vers images", "PDF vers Word", "Exporter", "Données du formulaire"]
    expect(ui.command(page, "Exporter")).to_be_disabled()
    f.open_doc(page, h.plain_pdf(2), name="deux.pdf")
    expect(ui.command(page, "Exporter")).to_be_enabled()


def test_markdown_of_the_whole_document_with_its_name_and_message(page, tmp_path, ui):
    f.open_doc(page, h.report_pdf(), name="rapport.pdf")
    f.thumb(page, 2).click()
    page.wait_for_function("Editor.state.page === 1")
    before = _view(page)
    dialog = _ask(page, ui)
    expect(dialog.get_by_label("Tout le document")).to_be_checked()
    page.keyboard.press("Enter")
    _format(page, "Markdown (.md)")
    field = page.get_by_label("Chemin du fichier")
    expect(field).to_have_value("rapport.md")
    out = tmp_path / "rapport.md"
    f.answer_path(page, out)
    f.wait_message(page, "warning", "Fichier exporté\u00a0: " + str(out) + ".")
    f.wait_message(page, "warning", "1 page sans texte (page scannée)")
    f.wait_message(page, "warning", "2 images écrites dans le dossier " + str(tmp_path / "rapport_images"))
    text = out.read_text(encoding="utf-8")
    assert "# Rapport annuel" in text and "| Crème | 12 | 4 |" in text
    assert sorted(os.listdir(tmp_path / "rapport_images")) == ["p002_01.png", "p003_01.png"]
    assert _view(page) == before


def test_text_of_a_range_and_html_of_the_current_page(page, tmp_path, ui):
    f.open_doc(page, g.long_pdf(6), name="six.pdf")
    dialog = _ask(page, ui)
    dialog.get_by_label("Plage de pages").fill("5, 2")
    page.keyboard.press("Enter")
    _format(page, "Texte (.txt)")
    out = tmp_path / "plage.txt"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Fichier exporté\u00a0: " + str(out) + ".")
    text = out.read_text(encoding="utf-8")
    assert "--- Page 2 ---" in text and "--- Page 5 ---" in text
    assert "Feuille 2" in text and "Feuille 5" in text and text.index("Feuille 2") < text.index("Feuille 5")
    assert not any(f"Feuille {k}" in text for k in (1, 3, 4, 6))

    f.thumb(page, 4).click()
    page.wait_for_function("Editor.state.page === 3")
    dialog = _ask(page, ui)
    dialog.get_by_label("Page courante (4)").check()
    dialog.get_by_role("button", name="Continuer").click()
    _format(page, "HTML (.html)")
    out = tmp_path / "courante.html"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Fichier exporté\u00a0: " + str(out) + ".")
    html = out.read_text(encoding="utf-8")
    assert "Feuille 4" in html and "Feuille 3" not in html and "<script" not in html.lower()


def test_escape_at_the_scope_or_the_format_writes_nothing(page, tmp_path, ui):
    f.open_doc(page, h.plain_pdf(3), name="trois.pdf")
    dialog = _ask(page, ui)
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page.locator("#export-format-dialog")).to_be_hidden()
    expect(page.get_by_label("Chemin du fichier")).to_be_hidden()
    _ask(page, ui)
    page.keyboard.press("Enter")
    fmt = page.locator("#export-format-dialog")
    expect(fmt).to_be_visible()
    page.keyboard.press("Escape")
    expect(fmt).to_be_hidden()
    expect(page.get_by_label("Chemin du fichier")).to_be_hidden()
    assert list(tmp_path.iterdir()) == []


def test_a_pdf_whose_copy_is_forbidden_asks_first(page, tmp_path, ui):
    f.open_doc(page, g.no_copy_pdf(), name="secret.pdf")
    out = tmp_path / "secret.txt"
    _ask(page, ui)
    page.keyboard.press("Enter")
    _format(page, "Texte (.txt)")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    f.answer_path(page, out)
    f.wait_message(page, "info", "Opération annulée.")
    assert asked and "interdit la copie" in asked[0]
    assert not out.exists()
    _ask(page, ui)
    page.keyboard.press("Enter")
    _format(page, "Texte (.txt)")
    page.once("dialog", lambda d: d.accept())
    f.answer_path(page, out)
    f.wait_message(page, "success", "Fichier exporté\u00a0: " + str(out) + ".")
    assert "Secret 1" in out.read_text(encoding="utf-8")


def test_an_existing_file_is_asked_and_a_missing_folder_refused(page, tmp_path, ui):
    f.open_doc(page, h.plain_pdf(2), name="deux.pdf")
    out = tmp_path / "deux.txt"
    out.write_bytes(b"ancien")
    _ask(page, ui)
    page.keyboard.press("Enter")
    _format(page, "Texte (.txt)")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    f.answer_path(page, out)
    f.wait_message(page, "info", "Opération annulée.")
    assert asked and "existe déjà" in asked[0]
    assert out.read_bytes() == b"ancien"
    _ask(page, ui)
    page.keyboard.press("Enter")
    _format(page, "Texte (.txt)")
    f.answer_path(page, tmp_path / "absent" / "deux.txt")
    f.wait_message(page, "error", "Le dossier de destination n'existe pas.")
    assert sorted(os.listdir(tmp_path)) == ["deux.txt"]


def test_a_long_export_shows_its_progress_and_annuler_writes_nothing(page, tmp_path, ui):
    f.open_doc(page, h.slow_pdf(300), name="long.pdf")
    before = _view(page)
    _ask(page, ui)
    page.keyboard.press("Enter")
    _format(page, "Markdown (.md)")
    f.answer_path(page, tmp_path / "long.md")
    progress = page.locator("#export-progress-dialog")
    expect(progress).to_be_visible()
    expect(progress.get_by_role("status")).to_contain_text("sur 300")
    # the page keeps answering: the engine reads a copy, off the lock of the document
    assert page.evaluate("async () => (await Editor.api('/api/document')).page_count") == 300
    progress.get_by_role("button", name="Annuler").click()
    f.wait_message(page, "info", "Exportation annulée\u00a0: aucun fichier écrit.")
    expect(progress).to_be_hidden()
    assert list(tmp_path.iterdir()) == []
    assert _view(page) == before
    expect(ui.command(page, "Exporter")).to_be_enabled()
