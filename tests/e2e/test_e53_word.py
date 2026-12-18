"""Step 53, points 3 and 4 of the recipe: « PDF vers Word » on a range. The .docx written is read
back by python-docx; the refusals of before (protected document, page without text, write
impossible) hold for a range.
"""

from __future__ import annotations

import docx
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g


def _text(path) -> str:
    return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)


def _ask(page, ui):
    ui.command(page, "PDF vers Word").click()
    dialog = page.locator("#pages-word-dialog")
    expect(dialog).to_be_visible()
    return dialog


def test_word_of_a_range_holds_only_its_pages_in_order(page, tmp_path, ui):
    f.open_doc(page, g.long_pdf(6), name="six.pdf")
    dialog = _ask(page, ui)
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/convert/pdf-to-word") else None)
    dialog.get_by_label("Plage de pages").fill("5, 2")
    page.keyboard.press("Enter")
    out = tmp_path / "plage.docx"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Document Word écrit\u00a0: " + str(out))
    text = _text(out)
    assert "Feuille 2" in text and "Feuille 5" in text and text.index("Feuille 2") < text.index("Feuille 5")
    assert not any(f"Feuille {k}" in text for k in (1, 3, 4, 6))
    assert sent[-1]["pages"] == [1, 4]


def test_word_of_the_current_page_holds_that_page_only(page, tmp_path, ui):
    f.open_doc(page, g.long_pdf(6), name="six.pdf")
    f.thumb(page, 4).click()
    page.wait_for_function("Editor.state.page === 3")
    dialog = _ask(page, ui)
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/convert/pdf-to-word") else None)
    dialog.get_by_label("Page courante (4)").check()
    dialog.get_by_role("button", name="Choisir le fichier").click()
    out = tmp_path / "courante.docx"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Document Word écrit\u00a0: " + str(out))
    text = _text(out)
    assert "Feuille 4" in text
    assert not any(f"Feuille {k}" in text for k in (1, 2, 3, 5, 6)), text
    assert sent[-1]["pages"] == [3]


def test_word_of_the_pages_chosen_holds_them_only_in_the_order_of_the_document(page, tmp_path, ui):
    f.open_doc(page, g.long_pdf(6), name="six.pdf")
    # chosen out of order and not side by side: 5, then 2 by Ctrl+click
    f.thumb(page, 5).click()
    f.thumb(page, 2).click(modifiers=["Control"])
    dialog = _ask(page, ui)
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/convert/pdf-to-word") else None)
    dialog.get_by_label("Pages choisies (2, 5)").check()
    dialog.get_by_role("button", name="Choisir le fichier").click()
    out = tmp_path / "choisies.docx"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Document Word écrit\u00a0: " + str(out))
    text = _text(out)
    assert "Feuille 2" in text and "Feuille 5" in text and text.index("Feuille 2") < text.index("Feuille 5")
    assert not any(f"Feuille {k}" in text for k in (1, 3, 4, 6)), text
    assert sent[-1]["pages"] == [1, 4]


def test_enter_converts_the_whole_document_as_before(page, tmp_path, ui):
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    dialog = _ask(page, ui)
    expect(dialog.get_by_label("Tout le document")).to_be_checked()
    expect(dialog.get_by_role("button", name="Choisir le fichier")).to_be_focused()
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/convert/pdf-to-word") else None)
    page.keyboard.press("Enter")
    out = tmp_path / "tout.docx"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Document Word écrit")
    assert all(f"Feuille {k}" in _text(out) for k in (1, 2, 3))
    assert "pages" not in sent[-1]


def test_escape_and_a_bad_range_ask_no_path(page, tmp_path, ui):
    f.open_doc(page, g.long_pdf(4), name="quatre.pdf")
    dialog = _ask(page, ui)
    dialog.get_by_label("Plage de pages").fill("9")
    page.keyboard.press("Enter")
    expect(dialog.get_by_role("alert")).to_have_text("La page 9 n'existe pas\u00a0: ce document en a 4.")
    expect(page.get_by_label("Chemin du fichier")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    expect(page.get_by_label("Chemin du fichier")).to_be_hidden()
    assert list(tmp_path.iterdir()) == []


def test_a_protected_document_asks_first_on_a_range_too(page, tmp_path, ui):
    f.open_doc(page, g.no_copy_pdf(), name="secret.pdf")
    dialog = _ask(page, ui)
    dialog.get_by_label("Plage de pages").fill("2")
    page.keyboard.press("Enter")
    out = tmp_path / "secret.docx"
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    f.answer_path(page, out)
    f.wait_message(page, "info", "Opération annulée.")
    assert asked and "interdit la copie" in asked[0]
    assert not out.exists()
    dialog = _ask(page, ui)
    dialog.get_by_label("Plage de pages").fill("2")
    page.keyboard.press("Enter")
    page.once("dialog", lambda d: d.accept())
    f.answer_path(page, out)
    f.wait_message(page, "success", "Document Word écrit")
    text = _text(out)
    assert "Secret 2" in text and "Secret 1" not in text and "Secret 3" not in text


def test_a_write_impossible_and_a_page_without_text_say_what_they_said(page, tmp_path, ui):
    f.open_doc(page, g.mixed_pdf(), name="m.pdf")
    blank = g.index_of("vide") + 1
    dialog = _ask(page, ui)
    dialog.get_by_label("Plage de pages").fill(str(blank))
    page.keyboard.press("Enter")
    f.answer_path(page, tmp_path / "absent" / "x.docx")
    f.wait_message(page, "error", "Le dossier de destination n'existe pas.")
    # the page without text converts as the whole document does: a Word file, no refusal
    dialog = _ask(page, ui)
    dialog.get_by_label("Plage de pages").fill(str(blank))
    page.keyboard.press("Enter")
    out = tmp_path / "vide.docx"
    f.answer_path(page, out)
    f.wait_message(page, "success", "Document Word écrit")
    assert out.exists() and _text(out).strip() == ""
