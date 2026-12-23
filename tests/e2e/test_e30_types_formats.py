"""Step 30 from the page: the types Date and Signature and the formats (recette 30, points 6 to 10).

The page is driven as a user does: « Préparer », the types Date and Signature of the bar, a click
on the page, the panel (Général, Apparence, Format), « Remplir » (the list of the panel and the
controls of the page), « Signer ici », Enregistrer sous. Each effect is read on the page and by
GET /api/formprep/fields, GET /api/overlay/fields or a reading of the saved file by PyMuPDF. The
PDF are those of tests/fixtures/e29_pdfs.py (a page without field) and e30_pdfs.py (fields of
standard formats).

Point 8 in Edge (EDITOR_TEST_EDGE=1): the saved file is opened in Microsoft Edge, captured with and
without the date typed. What it proves: Edge draws something in the zone of the signature field
(its border and background, a field of signature) and the date typed changes a zone wider than
high (a line of text read upright). What it does not prove: that Edge offers to sign the field (no
certificate on the station), nor the look in Acrobat (not on the station); the captures are kept
for a human look.
"""

from __future__ import annotations

import os
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e29_pdfs, e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
TYPES = '[role=toolbar][aria-label="Types de champ"]'
PROPS = "#panel-form .e29-props"
LIST = "#panel-form .e03-form"
ERRORS = "#messages .message.error"


def _until(page, expr, arg=None, timeout=10.0):
    """Poll `expr` until true. It may return a promise (Editor.api): page.wait_for_function takes
    a pending promise for a truthy value and returns at once, page.evaluate awaits it."""
    for _ in range(int(timeout * 10)):
        if page.evaluate(expr, arg):
            return
        page.wait_for_timeout(100)
    raise AssertionError(f"still false after {timeout} s: {expr}")


def _captures(tmp_path) -> Path:
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _mode(page, name):
    return page.locator(MODE).get_by_role("button", name=name, exact=True)


def _open(page, ui, data, name="e30.pdf"):
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, 1)
    ui.open_task(page, "Formulaire")


def _at(page, x, y):
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    box = page.locator("#page-image").bounding_box()
    s = box["width"] / width
    return box["x"] + x * s, box["y"] + y * s


def _fields(page):
    return page.evaluate("Editor.api('/api/formprep/fields')")["fields"]


def _one(page, name):
    (field,) = [f for f in _fields(page) if f["name"] == name]
    return field


def _create(page, label, x, y):
    before = len(_fields(page))
    page.locator(TYPES).get_by_role("button", name=label, exact=True).click()
    page.mouse.click(*_at(page, x, y))
    _until(page, "(n) => Editor.api('/api/formprep/fields').then(d => d.fields.length === n)", arg=before + 1)


def _headings(page):
    return [h.strip().lower() for h in page.locator(f"{PROPS} h3").all_inner_texts()]


def _save_as(page, path):
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("dialog", name="Enregistrer sous").get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    for _ in range(100):
        if path.exists():
            return
        page.wait_for_timeout(100)
    raise RuntimeError(f"precondition: the file {path} is saved")


def _overlay(page, name):
    (field,) = [f for f in page.evaluate("Editor.api('/api/overlay/fields')")["fields"] if f["name"] == name]
    return field


def _clear(page):
    """Empty the message area: a message repeated merges into one line, newest at the top."""
    page.evaluate("document.querySelectorAll('#messages .message').forEach(m => m.remove())")


def _list_control(page, name):
    return page.locator(LIST).get_by_label(name, exact=True)


def _type_in_list(page, name, text):
    control = _list_control(page, name)
    control.fill(text)
    control.press("Enter")


def test_date_and_signature_are_posed_by_a_click_at_their_default_size(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _mode(page, "Préparer").click()
    bar = page.locator(TYPES)
    for label, icon in (("Date", "#i-fdate"), ("Signature", "#i-fsig")):
        button = bar.get_by_role("button", name=label, exact=True)
        expect(button).to_be_visible()
        assert button.locator("svg use").get_attribute("href") == icon
    _create(page, "Date", 100, 100)
    date = _one(page, "Date1")
    assert date["kind"] == "text" and date["props"]["format"]["type"] == "date"
    r = date["rect"]
    assert abs((r[2] - r[0]) - 90) < 0.5 and abs((r[3] - r[1]) - 22) < 0.5, r
    expect(page.locator(PROPS).get_by_label("Format", exact=True)).to_have_value("date")
    page.keyboard.press("Escape")
    _create(page, "Signature", 100, 200)
    sign = _one(page, "Signature1")
    assert sign["kind"] == "signature" and not sign["limited"]
    r = sign["rect"]
    assert abs((r[2] - r[0]) - 180) < 0.5 and abs((r[3] - r[1]) - 50) < 0.5, r
    # Général and Apparence only (no Texte, no Format), then the copies
    expect(page.locator(f"{PROPS} h3")).to_have_text(["Général", "Apparence", "Créer des copies"], ignore_case=True)
    for label in ("Nom", "Info-bulle", "Bordure", "Épaisseur de la bordure (points)", "Fond"):
        expect(page.locator(PROPS).get_by_label(label, exact=True)).to_have_count(1)
    for label in ("Police", "Obligatoire", "Couleur du texte"):
        expect(page.locator(PROPS).get_by_label(label, exact=True)).to_have_count(0)
    tip = page.locator(PROPS).get_by_label("Info-bulle", exact=True)
    tip.fill("Signature du titulaire")
    tip.press("Enter")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.some("
                           "f => f.name === 'Signature1' && f.props.tooltip === 'Signature du titulaire'))")
    # The panel is drawn again once the tooltip is saved: a width typed while it is redrawn is lost with the
    # old field (two whole runs of the night of 2026-12-01 fell here, never the test alone). Typed again,
    # three times at most; the last wait fails as before.
    wide = ("Editor.api('/api/formprep/fields').then(d => d.fields.some("
            "f => f.name === 'Signature1' && f.props.border_width === 2))")
    for attempt in range(3):
        page.locator(PROPS).get_by_label("Épaisseur de la bordure (points)", exact=True).fill("2")
        page.locator(PROPS).get_by_label("Épaisseur de la bordure (points)", exact=True).press("Enter")
        try:
            _until(page, wide, timeout=10.0 if attempt == 2 else 3.0)
            break
        except AssertionError:
            if attempt == 2:
                raise
    folder = _captures(tmp_path)
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            expect(page.locator("html")).to_have_attribute("data-theme", theme)
        page.locator("#side").screenshot(path=str(folder / f"e30-barre-signature-{theme}.png"))


def test_the_format_section_writes_the_standard_actions(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _mode(page, "Préparer").click()
    _create(page, "Texte", 100, 100)
    fmt = page.locator(PROPS).get_by_label("Format", exact=True)
    expect(fmt).to_have_value("none")
    fmt.select_option("number")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields[0].props.format.type === 'number')")
    decimals = page.locator(PROPS).get_by_label("Décimales", exact=True)
    expect(decimals).to_have_value("2")
    decimals.select_option("1")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields[0].props.format.decimals === 1)")
    target = tmp_path / "nombre.pdf"
    _save_as(page, target)
    widget = next(pymupdf.open(target)[0].widgets())
    assert "AFNumber_Format(1" in (widget.script_format or ""), widget.script_format
    assert "AFNumber_Keystroke(1" in (widget.script_stroke or ""), widget.script_stroke
    page.locator(PROPS).get_by_label("Format", exact=True).select_option("zip")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields[0].props.format.type === 'zip')")
    expect(page.locator(PROPS).get_by_label("Décimales", exact=True)).to_have_count(0)
    target = tmp_path / "postal.pdf"
    _save_as(page, target)
    widget = next(pymupdf.open(target)[0].widgets())
    assert "AFSpecial_Format(0)" in (widget.script_format or ""), widget.script_format
    page.locator(PROPS).get_by_label("Format", exact=True).select_option("none")
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields[0].props.format.type === 'none')")
    target = tmp_path / "aucun.pdf"
    _save_as(page, target)
    widget = next(pymupdf.open(target)[0].widgets())
    assert not widget.script_format and not widget.script_stroke


def test_remplir_applies_the_formats_refuses_with_the_form_expected_and_keeps_the_value(page, ui):
    _open(page, ui, e30_pdfs.format_fields(), name="formats.pdf")
    expect(_list_control(page, "prix")).to_be_visible()
    errors = page.locator(ERRORS)
    cases = [
        ("prix", "douze", "1 234,50", "1234,5", "1 234,50"),
        ("montant", "1,2,3", "un point pour les décimales (par exemple 1,234.50)", "1234.5", "1,234.50"),  # B06
        ("naissance", "31/02/2026", "jj/mm/aaaa", "14/07/2026", "14/07/2026"),
        ("code_postal", "7500", "75001", "75001", "75001"),
    ]
    for name, bad, said, good, written in cases:
        _clear(page)
        _type_in_list(page, name, bad)
        expect(errors).to_have_count(1)
        assert said in errors.first.inner_text(), (name, errors.first.inner_text())
        expect(_list_control(page, name)).to_have_value("")
        assert _overlay(page, name)["value"] == ""
        _type_in_list(page, name, good)
        _until(page, "([n, v]) => Editor.api('/api/overlay/fields').then(d => d.fields.some("
                               "f => f.name === n && f.value === v))", arg=[name, written])
        expect(_list_control(page, name)).to_have_value(written)
    # any other script stays ignored: the value is taken as typed
    _type_in_list(page, "majuscules", "abc")
    _until(page, "Editor.api('/api/overlay/fields').then(d => d.fields.some("
                           "f => f.name === 'majuscules' && f.value === 'abc'))")
    # the control of the page refuses alike and takes its value back
    page.locator(LIST).get_by_label("code_postal", exact=True).focus()
    control = page.locator('#form-layer .e08f-field[aria-label="code_postal"]')
    expect(control).to_be_visible()
    _clear(page)
    control.fill("12")
    control.press("Enter")
    expect(errors).to_have_count(1)
    assert "cinq chiffres" in errors.first.inner_text()
    expect(control).to_have_value("75001")
    assert _overlay(page, "code_postal")["value"] == "75001"


def test_a_signature_field_created_is_signed_in_remplir_and_both_survive_the_save(page, ui, tmp_path):
    _open(page, ui, e29_pdfs.no_field_pdf())
    _mode(page, "Préparer").click()
    _create(page, "Date", 100, 120)
    page.keyboard.press("Escape")
    _create(page, "Signature", 100, 200)
    _mode(page, "Remplir").click()
    date = page.locator('#form-layer .e08f-field[aria-label="Date1"]')
    date.fill("14/07/2026")
    date.press("Enter")
    _until(page, "Editor.api('/api/overlay/fields').then(d => d.fields.some("
                           "f => f.name === 'Date1' && f.value === '14/07/2026'))")
    sign = page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: Signature1")
    expect(sign).to_have_text("Signer ici")
    target = tmp_path / "vide.pdf"
    _save_as(page, target)
    fonts = page.evaluate("Editor.api('/api/overlay/signature-fonts')")["fonts"]
    if not fonts:
        pytest.skip("no handwriting font installed")
    sign.click()
    dialog = ui.signature_tab(page, "Saisir son nom", opened=True)
    dialog.get_by_label("Nom", exact=True).fill("Jeanne Martin")
    dialog.get_by_role("button", name="Poser la signature seule").click()
    block = page.locator(".e03-image")
    expect(block).to_be_visible()
    # the signature chosen is fitted in the field
    field = page.evaluate("Editor.api('/api/formprep/fields')")["fields"]
    (rect,) = [f["rect"] for f in field if f["name"] == "Signature1"]
    x0, y0 = _at(page, rect[0], rect[1])
    x1, y1 = _at(page, rect[2], rect[3])
    b = block.bounding_box()
    assert x0 - 2 <= b["x"] and b["x"] + b["width"] <= x1 + 2 and y0 - 2 <= b["y"] and b["y"] + b["height"] <= y1 + 2, (b, rect)
    block.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_have_text("Signature ajoutée.")
    signed = tmp_path / "signe.pdf"
    _save_as(page, signed)
    # saved: the field of signature stays a field of signature (/FT /Sig), the date its value
    for path in (target, signed):
        doc = pymupdf.open(path)
        widgets = {w.field_name: w for w in doc[0].widgets()}
        assert widgets["Signature1"].field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE, path
        assert widgets["Date1"].field_value == "14/07/2026"
        assert "AFDate_FormatEx" in (widgets["Date1"].script_format or "")
    words = pymupdf.open(signed)[0].get_text("words", clip=pymupdf.Rect(rect))
    assert any("Jeanne" in w[4] for w in words) or pymupdf.open(signed)[0].get_images(), words
    # opened again: the two fields come back as they were
    ui.open_bytes(page, "vide.pdf", target.read_bytes())
    ui.wait_open(page, "vide.pdf", 1)
    expect(page.locator("#form-layer").get_by_role("button", name="Signer\u00a0: Signature1")).to_have_text("Signer ici")
    _mode(page, "Préparer").click()
    _until(page, "Editor.api('/api/formprep/fields').then(d => d.fields.length === 2)")
    assert _one(page, "Date1")["props"]["format"]["type"] == "date"
    assert _one(page, "Signature1")["kind"] == "signature"


def _changed_box(before: bytes, after: bytes):
    """Bounding box (width, height, count) of the pixels that differ between two captures."""
    a, b = pymupdf.Pixmap(before), pymupdf.Pixmap(after)
    if (a.width, a.height, a.n) != (b.width, b.height, b.n):
        raise RuntimeError("precondition: two captures of the same size")
    da, db, n, w = a.samples, b.samples, a.n, a.width
    xs, ys = [], []
    for y in range(a.height):
        row = y * w * n
        for x in range(w):
            i = row + x * n
            if abs(da[i] - db[i]) + abs(da[i + 1] - db[i + 1]) + abs(da[i + 2] - db[i + 2]) > 120:
                xs.append(x)
                ys.append(y)
    if not xs:
        return 0, 0, 0
    return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, len(xs)


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_EDGE") != "1",
                    reason="Microsoft Edge shows the saved file only with EDITOR_TEST_EDGE=1")
def test_in_edge_the_empty_signature_shows_as_a_field_and_the_date_reads_upright(
        page, ui, tmp_path, browser, chromium_launcher):
    _open(page, ui, e29_pdfs.no_field_pdf())
    folders = {name: tmp_path / name for name in ("blanc", "vide", "rempli")}
    for folder in folders.values():
        folder.mkdir()
    _save_as(page, folders["blanc"] / "fiche.pdf")
    _mode(page, "Préparer").click()
    _create(page, "Date", 100, 120)
    page.keyboard.press("Escape")
    _create(page, "Signature", 100, 200)
    _mode(page, "Remplir").click()
    _save_as(page, folders["vide"] / "fiche.pdf")
    date = page.locator('#form-layer .e08f-field[aria-label="Date1"]')
    date.fill("14/07/2026")
    date.press("Enter")
    _until(page, "Editor.api('/api/overlay/fields').then(d => d.fields.some("
                           "f => f.name === 'Date1' && f.value === '14/07/2026'))")
    _save_as(page, folders["rempli"] / "fiche.pdf")
    edge = chromium_launcher(browser.browser_type, channel="msedge", headless=True)
    shots = {}
    try:
        for name, folder in folders.items():
            tab = edge.new_page(viewport={"width": 1280, "height": 900})
            tab.goto((folder / "fiche.pdf").as_uri())
            tab.wait_for_timeout(3000)
            shots[name] = tab.screenshot(path=str(_captures(tmp_path) / f"e30-edge-{name}.png"))
            tab.close()
    finally:
        edge.close()
    fields = _changed_box(shots["blanc"], shots["vide"])
    value = _changed_box(shots["vide"], shots["rempli"])
    # the two empty fields are drawn: the zone of the signature (180 x 50 points) at least
    assert fields[2] > 200 and fields[1] > 30, f"Edge draws nothing where the fields are: {fields}"
    assert value[2] > 30 and value[0] > 2 * value[1], f"the date typed does not read upright in Edge: {value}"
