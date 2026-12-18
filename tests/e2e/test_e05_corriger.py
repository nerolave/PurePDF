"""Step 05, the page: tool "Corriger le scan" (recipe 8, 9, 14, 15, 17)."""

from __future__ import annotations

import re

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ocr
from fixtures import e05_pdfs


def tess() -> str:
    found = e05_pdfs.tessdata_dir()
    assert found is not None, "no tessdata folder with fra and eng above tests/"
    return str(found)


@pytest.fixture(scope="module")
def recognised():
    """name -> bytes of each scan after the OCR, run once."""
    out = {}
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(ocr.ENV, tess())
        for name, (build, _w, _p) in e05_pdfs.CASES.items():
            document.close()
            document.open_bytes(build(), name=f"{name}.pdf")
            ocr.recognise()
            with document.locked() as doc:
                out[name] = doc.tobytes()
        document.close()
    return out


@pytest.fixture
def scan_page(monkeypatch, make_page, server):
    monkeypatch.setenv(ocr.ENV, tess())
    return make_page(server)


def open_pdf(page, ui, name, data, pages=1):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pages)
    page.wait_for_function("document.getElementById('page-image').complete")


def displayed(data: bytes, word: str, page_no: int = 0, nth: int = 0):
    """Rectangle of ``word`` on the displayed page, and the displayed page width."""
    doc = pymupdf.open("pdf", data)
    page = doc[page_no]
    r = pymupdf.Rect([w for w in page.get_text("words") if w[4] == word][nth][:4]) * page.rotation_matrix
    r.normalize()
    return r, page.rect.width


def click_at(page, x, y, width):
    img = page.locator("#page-image")
    scale = img.bounding_box()["width"] / width
    img.click(position={"x": x * scale, "y": y * scale})


def click_word(page, data, word, page_no=0):
    r, width = displayed(data, word, page_no)
    page.evaluate("document.getElementById('ocr-input') && (document.getElementById('ocr-input').value = '')")
    click_at(page, (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2, width)
    # the answer of the server fills the field: wait for it before typing
    expect(page.get_by_label("Texte corrigé")).to_have_value(word)


def activate(page, *, ui):
    tool = ui.command(page, "Corriger le scan")
    tool.click()
    expect(tool).to_have_attribute("aria-pressed", "true")
    return tool


def words(n=0) -> list:
    with document.locked() as doc:
        return doc[n].get_text().split()


def test_click_selects_word_frames_it_and_fills_the_field(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    open_pdf(page, ui, "g.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "numéro")
    field = page.get_by_label("Texte corrigé")
    expect(field).to_have_value("numéro")
    expect(field).to_be_focused()
    frame = page.locator("#ocr-frame")
    expect(frame).to_be_visible()
    r, width = displayed(data, "numéro")
    img = page.locator("#page-image").bounding_box()
    scale = img["width"] / width
    fb = frame.bounding_box()
    assert abs(fb["x"] - (img["x"] + r.x0 * scale)) < 4 and abs(fb["width"] - r.width * scale) < 8


def test_frame_on_rotated_page_and_after_zoom(scan_page, ui, recognised):
    page = scan_page
    data = recognised["rotated"]
    open_pdf(page, ui, "r.pdf", data)
    activate(page, ui=ui)
    page.get_by_role("button", name="Zoom avant").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    click_word(page, data, "tourné")
    expect(page.get_by_label("Texte corrigé")).to_have_value("tourné")
    r, width = displayed(data, "tourné")
    img = page.locator("#page-image").bounding_box()
    scale = img["width"] / width
    fb = page.locator("#ocr-frame").bounding_box()
    cx, cy = img["x"] + (r.x0 + r.x1) / 2 * scale, img["y"] + (r.y0 + r.y1) / 2 * scale
    assert fb["x"] < cx < fb["x"] + fb["width"] and fb["y"] < cy < fb["y"] + fb["height"]
    assert fb["width"] > fb["height"]  # the word runs left to right on the displayed page


def test_enter_replaces_and_marks_modified(scan_page, ui, recognised):
    page = scan_page
    data = recognised["beige_jpeg"]
    open_pdf(page, ui, "b.pdf", data)
    activate(page, ui=ui)
    src = page.locator("#page-image").get_attribute("src")
    click_word(page, data, "prévue")
    field = page.get_by_label("Texte corrigé")
    field.fill("payée")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Mot du scan corrigé.")
    expect(page.locator("#doc-modified")).to_be_visible()
    expect(page.locator("#page-image")).not_to_have_attribute("src", src)
    expect(page.locator("#ocr-frame")).to_be_hidden()
    assert "payée" in words() and "prévue" not in words()


def test_button_replaces_then_ctrl_z_ctrl_y(scan_page, ui, recognised):
    page = scan_page
    data = recognised["repeated"]
    open_pdf(page, ui, "t.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Total")
    page.get_by_label("Texte corrigé").fill("Tout")
    page.locator("#panel-ocr").get_by_role("button", name="Remplacer").click()
    expect(page.locator(".message.success").last).to_have_text("Mot du scan corrigé.")
    assert words().count("Total") == 1 and "Tout" in words()
    page.keyboard.press("Control+z")
    expect(page.get_by_role("button", name="Rétablir")).to_be_enabled()
    assert words().count("Total") == 2 and "Tout" not in words()
    page.keyboard.press("Control+y")
    expect(page.get_by_role("button", name="Rétablir")).to_be_disabled()
    assert words().count("Total") == 1


def test_escape_and_cancel_change_nothing(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    open_pdf(page, ui, "g.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Montant")
    field = page.get_by_label("Texte corrigé")
    field.fill("Somme")
    field.press("Escape")
    expect(page.locator("#panel-ocr")).to_be_hidden()
    click_word(page, data, "Montant")
    page.get_by_label("Texte corrigé").fill("Somme")
    page.locator("#panel-ocr").get_by_role("button", name="Annuler").click()
    expect(page.locator("#panel-ocr")).to_be_hidden()
    expect(page.locator("#doc-modified")).to_be_hidden()
    assert "Montant" in words()


def test_click_off_a_word_and_page_not_recognised(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    open_pdf(page, ui, "g.pdf", data)
    activate(page, ui=ui)
    click_at(page, 280, 190, 300)
    expect(page.locator(".message.error").last).to_have_text(
        "Aucun mot reconnu à cet endroit\u00a0: cliquez sur un mot. Si la page n'est pas encore reconnue, "
        "utilisez « Reconnaissance Textuelle du document (OCR) ».")
    document.close()
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    open_pdf(page, ui, "brut.pdf", e05_pdfs.gray_png_pdf())
    activate(page, ui=ui)
    click_at(page, 100, 45, 300)
    expect(page.locator(".message.error").last).to_have_text(
        "Cette page n'a pas encore de texte reconnu. Utilisez « Reconnaissance Textuelle du document (OCR) » d'abord.")
    expect(page.locator("#panel-ocr")).to_be_hidden()


def test_reduced_and_too_long_are_said(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    open_pdf(page, ui, "g.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "Facture")
    field = page.get_by_label("Texte corrigé")
    field.fill("Facturations trimestrielles")
    field.press("Enter")
    expect(page.locator(".message.error").last).to_have_text(re.compile(
        r"^Le nouveau texte ne tient pas dans la place disponible, même à la moitié de la taille "
        r"d'origine \(\d+(,\d)? pt, minimum \d+(,\d)? pt\)\. Raccourcissez-le\.$"))
    expect(page.locator("#doc-modified")).to_be_hidden()
    field.fill("Factures")
    field.press("Enter")
    expect(page.locator(".message.warning").last).to_have_text(re.compile(
        r"^Texte réduit de \d+(,\d)? pt à \d+(,\d)? pt pour tenir dans la place disponible\.$"))
    expect(page.locator(".message.success").last).to_have_text("Mot du scan corrigé.")


def test_empty_text_erases(scan_page, ui, recognised):
    page = scan_page
    data = recognised["one_bit"]
    open_pdf(page, ui, "u.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "comptant")
    field = page.get_by_label("Texte corrigé")
    field.fill("")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Mot du scan effacé.")
    assert "comptant" not in words() and "Payé" in words()


def test_refusals_are_said_in_french(scan_page, ui, recognised):
    page = scan_page
    data = recognised["gray_png"]
    open_pdf(page, ui, "g.pdf", data)
    activate(page, ui=ui)
    click_word(page, data, "hier")
    expect(page.get_by_label("Texte corrigé")).to_have_value("hier")
    page.evaluate("""() => { const i = document.getElementById('ocr-input');
        i.removeAttribute('maxlength'); i.value = 'x'.repeat(501); }""")
    page.get_by_label("Texte corrigé").press("Enter")
    expect(page.locator(".message.error").last).to_have_text("Le nouveau texte dépasse 500 caractères.")
    page.get_by_label("Texte corrigé").fill("a\tb")
    page.get_by_label("Texte corrigé").press("Enter")
    expect(page.locator(".message.error").last).to_have_text(re.compile("^Le nouveau texte contient un caractère invisible"))
    for text in page.locator(".message").all_inner_texts():
        assert not re.search(r"\b(the|word|text|error|failed)\b", text), text


def test_every_code_has_its_french_message():
    """Each ocr_... code the engine can raise (its own and those translated from
    textedit_...) has its message in ocr.js; the base does not know them."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    engine = (root / "app" / "engine" / "ocr.py").read_text(encoding="utf-8")
    textedit = (root / "app" / "engine" / "textedit.py").read_text(encoding="utf-8")
    fonts = (root / "app" / "engine" / "fonts.py").read_text(encoding="utf-8")
    script = (root / "app" / "static" / "ocr.js").read_text(encoding="utf-8")
    codes = set(re.findall(r'(?:_refuse|DocumentError)\(\s*"(ocr_[a-z_]+)"', engine))
    codes |= {"ocr_" + c for c in re.findall(r'"textedit_([a-z_]+)"', textedit + fonts)}
    assert {"ocr_unavailable", "ocr_too_long", "ocr_no_such_page", "ocr_control_char"} <= codes
    for code in sorted(codes):
        assert re.search(rf'\b{code}\b', script), code
