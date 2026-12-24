"""Step 13, the task « Protection » in the page: points 2 to 11 and 13 of the recipe.

Every gesture is the user's (rail, fields, boxes, the button, the save dialog of the page);
the files written are read back by PyMuPDF in a new process (``reread`` of the engine test).
The PDF are made here. Named ``_page`` because ``tests/test_e13_protection.py`` (the engine
side) holds the same basename and pytest cannot import two test modules of one name.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs
from test_e06_panneau_structure import answer_dialogs, open_path
from test_e06_protection import choose_target, wait_dialogs
from test_e13_protection import EIGHT, FLAGS, TEXTS, WM_TEXT, reread, three_pages

P = e06_pdfs
OPEN_PW = "Ouvrir-e2e-1"
OWNER_PW = "Droits-e2e-2"
STATIC = Path(__file__).resolve().parents[2] / "app" / "static"


def task(page):
    return page.locator("#panel-protection")


def write_file(tmp_path, data: bytes, name: str = "doc.pdf") -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


def open_task(page, ui) -> None:
    ui.open_task(page, "Protection")
    expect(task(page).get_by_role("heading", name="Filigrane")).to_be_visible()


def open_doc(page, ui, path, password=None) -> None:
    open_path(page, path, password, ui=ui)
    open_task(page, ui)


def press_write(page) -> None:
    # the lines already in the box belong to earlier gestures: written() waits for a new one
    page.locator("#messages > .message").evaluate_all("l => l.forEach(m => { m.dataset.e2eSeen = '1'; })")
    task(page).get_by_role("button", name="Enregistrer avec ces réglages…").click()


def written(page) -> None:
    # notify() appends: after a first write its line is still the last one, so only a line
    # added since the last press_write() proves this write (fix e13-attente)
    expect(page.locator("#messages > .message.success:not([data-e2e-seen])").last).to_contain_text(
        "Réglages enregistrés")


def new_opening(page, first: str, second: str | None = None) -> None:
    task(page).get_by_label("Nouveau", exact=True).check()
    task(page).get_by_label("Nouveau mot de passe d'ouverture").fill(first)
    task(page).get_by_label("Confirmation du mot de passe d'ouverture").fill(second if second is not None else first)


def owner_password(page, first: str, second: str | None = None) -> None:
    task(page).get_by_label("Mot de passe des droits", exact=True).fill(first)
    task(page).get_by_label("Confirmation du mot de passe des droits").fill(second if second is not None else first)


def uncheck(page, *names: str) -> None:
    for name in names:
        task(page).get_by_label(name, exact=True).uncheck()


def watermark(page, text=WM_TEXT, color="#d01010", opacity="30", angle="45", size="48", pages=None) -> None:
    task(page).get_by_label("Ajouter un filigrane").check()
    task(page).get_by_label("Texte du filigrane").fill(text)
    task(page).get_by_label("Corps du texte (points)").fill(size)
    task(page).locator("#protection-wm-color").evaluate(
        "(i, v) => { i.value = v; i.dispatchEvent(new Event('input', {bubbles: true})); }", color)
    task(page).get_by_label("Opacité (%)").fill(opacity)
    task(page).get_by_label("Angle (degrés)").fill(angle)
    if pages is not None:
        task(page).get_by_label("Ces pages\u00a0:").check()
        task(page).get_by_label("Ces pages", exact=True).fill(pages)


def no_password_anywhere(page, *passwords) -> None:
    html = page.content()
    storage = page.evaluate("JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage), location.href])")
    for pw in passwords:
        assert pw not in html and pw not in storage
        assert all(pw not in url for url in page.requests)
    for value in task(page).locator("input[type=password]").evaluate_all("l => l.map(i => i.value)"):
        assert value == ""


# ---- point 2: the task, its panel, the section of Structure ---------------------------------

def test_rail_task_between_structure_and_convertir_with_a_lock(page):
    rail = page.get_by_role("navigation", name="Tâches").get_by_role("button")
    names = [n.strip() for n in rail.all_inner_texts()]
    i = names.index("Protection")
    assert names[i - 1] == "Structure" and names[i + 1] == "Convertir", names
    assert page.locator('#rail button[data-task="protection"] use').get_attribute("href") == "#i-lock"


def test_without_document_the_task_says_to_open_a_pdf(page, ui):
    ui.open_task(page, "Protection")
    expect(task(page)).to_contain_text("Ouvrez un PDF")
    expect(task(page).get_by_role("button", name="Enregistrer avec ces réglages…")).to_be_disabled()


def test_panel_shows_the_state_three_sections_and_one_button(page, tmp_path, ui):
    open_doc(page, ui, write_file(tmp_path, P.encrypted_distinct_pdf()), P.USER_PASSWORD)
    expect(task(page)).to_contain_text("Protégé par mot de passe (AES 256 bits)")
    expect(task(page)).to_contain_text("imprimer, copier le texte")
    heads = task(page).locator("h3").all_inner_texts()
    assert heads == ["État actuel", "Mot de passe des droits actuel", "Mot de passe", "Actions permises",
                     "Filigrane"], heads
    assert task(page).get_by_role("button").count() == 2  # the close button of the panel head, then ours
    assert task(page).locator(".prot-section button, .prot-foot button").count() == 1
    assert task(page).get_by_label("Imprimer", exact=True).is_checked()
    assert not task(page).get_by_label("Modifier", exact=True).is_checked()
    open_doc(page, ui, write_file(tmp_path, three_pages(), "libre.pdf"))
    expect(task(page)).to_contain_text("Non protégé")
    heads = task(page).locator("h3").all_inner_texts()
    assert heads == ["État actuel", "Mot de passe", "Actions permises", "Filigrane"], heads
    for name in ("Imprimer", "Copier le texte", "Modifier", "Annoter et remplir les formulaires"):
        assert task(page).get_by_label(name, exact=True).is_checked()
    assert task(page).get_by_label("Aucun", exact=True).is_checked()
    expect(task(page).get_by_label("Garder l'actuel")).to_have_count(0)


def test_style_from_the_theme_variables_in_both_themes(page, tmp_path, ui):
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    block = css[css.index("/* task « Protection »"):]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b(?!-)|rgba?\(", block), "a colour written in the rules of the task"
    assert "style.color" not in (STATIC / "protection.js").read_text(encoding="utf-8")
    open_doc(page, ui, write_file(tmp_path, three_pages()))
    seen = {}
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
            page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        seen[theme] = page.evaluate("""() => {
          const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
          const probe = document.createElement('i'); document.body.append(probe);
          const rgb = (v) => { probe.style.color = v; return getComputedStyle(probe).color; };
          const t = getComputedStyle(document.querySelector('#panel-protection .prot-title')).color;
          const b = getComputedStyle(document.querySelector('#protection-write')).backgroundColor;
          const out = {title: t, text: rgb(css('--text')), button: b, accent: rgb(css('--accent-fill'))};
          probe.remove(); return out; }""")
        assert seen[theme]["title"] == seen[theme]["text"], seen
        assert seen[theme]["button"] == seen[theme]["accent"], seen
    assert seen["clair"]["title"] != seen["sombre"]["title"]


def test_structure_keeps_the_state_read_only_and_points_to_the_task(page, tmp_path, ui):
    open_path(page, write_file(tmp_path, P.encrypted_same_pdf()), P.SAME_PASSWORD, ui=ui)
    ui.open_section(page, "Protection")
    section = page.locator("#panel-structure section", has=page.get_by_role("heading", name="Protection"))
    expect(section).to_contain_text("Protégé par mot de passe (AES 256 bits).")
    expect(section).to_contain_text("ouvrez « Protection » dans le rail")
    assert section.locator("input").count() == 0
    assert section.locator(".acc-b button").count() == 0


# ---- point 3: unsaved changes, a signature -----------------------------------------------

def test_unsaved_changes_said_before_any_file_choice(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    data = path.read_bytes()
    open_path(page, path, ui=ui)
    page.locator("#panel-structure").get_by_label("Titre", exact=True).fill("Pas enregistré")
    page.locator("#panel-structure").get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées appliquées.")
    open_task(page, ui)
    expect(task(page)).to_contain_text("Enregistrez d'abord vos modifications")
    new_opening(page, OPEN_PW)
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text("Enregistrez d'abord vos modifications")
    expect(page.locator("#save-dialog")).not_to_be_visible()
    assert path.read_bytes() == data


def test_signed_said_before_any_file_choice(page, tmp_path, ui):
    path = write_file(tmp_path, P.CASES["signed"](), "signe.pdf")
    data = path.read_bytes()
    open_doc(page, ui, path)
    expect(task(page)).to_contain_text("Ce PDF porte une signature numérique")
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text("Ce PDF porte une signature numérique")
    expect(page.locator("#save-dialog")).not_to_be_visible()
    assert path.read_bytes() == data and os.listdir(tmp_path) == ["signe.pdf"]


# ---- point 4: the opening password ---------------------------------------------------------

def test_new_then_keep_then_none(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    new_opening(page, OPEN_PW)
    press_write(page)
    choose_target(page, path, expected=path)
    written(page)
    back = reread(path, OPEN_PW, tries=["faux", OPEN_PW])
    assert back["needs_pass"] and back["tries"]["faux"] == 0 and back["tries"][OPEN_PW] == 6
    expect(task(page)).to_contain_text("Protégé par mot de passe (AES 256 bits)")
    no_password_anywhere(page, OPEN_PW)
    # « Garder l'actuel » now offered and chosen: the same password opens the copy
    expect(task(page).get_by_label("Garder l'actuel")).to_be_checked()
    copy = tmp_path / "garde.pdf"
    # step 13, B02: changing an existing protection asks its single password
    task(page).get_by_label("Mot de passe des droits actuel").fill(OPEN_PW)
    press_write(page)
    choose_target(page, copy)
    written(page)
    # B08: authenticate gives 1 on a file without encryption; the copy must ask the password
    back = reread(copy, tries=["faux", OPEN_PW])
    assert back["needs_pass"] and back["tries"]["faux"] == 0 and back["tries"][OPEN_PW] == 6, back
    task(page).get_by_label("Aucun", exact=True).check()
    task(page).get_by_label("Mot de passe des droits actuel").fill(OPEN_PW)
    press_write(page)
    choose_target(page, copy)
    written(page)
    assert reread(copy)["needs_pass"] is False
    expect(task(page)).to_contain_text("Non protégé")


@pytest.mark.parametrize("first,second,message", [
    ("abc", "abd", "Les deux saisies du mot de passe diffèrent."),
    ("x" * 41, "x" * 41, "Le mot de passe doit compter de 1 à 40 caractères"),
    ("éèà", "éèà", "Le mot de passe doit compter de 1 à 40 caractères"),
    ("", "", "Le mot de passe doit compter de 1 à 40 caractères"),
])
def test_bad_new_password_refused_by_the_panel(page, tmp_path, ui, first, second, message):
    path = write_file(tmp_path, three_pages())
    data = path.read_bytes()
    open_doc(page, ui, path)
    new_opening(page, first, second)
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text(message)
    expect(page.locator("#save-dialog")).not_to_be_visible()
    assert path.read_bytes() == data and os.listdir(tmp_path) == ["doc.pdf"]


# ---- points 1, 5 and 6: actions permitted, the owner password -----------------------------------

def test_unchecked_actions_ask_the_owner_password_and_are_written(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    expect(task(page).get_by_label("Mot de passe des droits", exact=True)).to_be_hidden()
    new_opening(page, OPEN_PW)
    uncheck(page, "Imprimer", "Copier le texte")
    expect(task(page).get_by_label("Mot de passe des droits", exact=True)).to_be_visible()
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text("Mot de passe des droits")
    owner_password(page, OPEN_PW)
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text("doit différer du mot de passe d'ouverture")
    expect(page.locator("#save-dialog")).not_to_be_visible()
    owner_password(page, OWNER_PW)
    press_write(page)
    choose_target(page, path)
    written(page)
    back = reread(path, OPEN_PW, tries=[OPEN_PW, OWNER_PW])
    assert back["permissions"] & EIGHT == FLAGS["modify"] | FLAGS["annotate"]
    assert back["needs_pass"] and back["tries"][OWNER_PW] == 4 and back["tries"][OPEN_PW] == 2, back
    expect(task(page)).to_contain_text("modifier, annoter et remplir les formulaires")
    assert not task(page).get_by_label("Imprimer", exact=True).is_checked()
    assert task(page).get_by_label("Modifier", exact=True).is_checked()
    no_password_anywhere(page, OPEN_PW, OWNER_PW)


def test_opened_by_the_opening_password_needs_the_owner_one(page, tmp_path, ui):
    path = write_file(tmp_path, P.encrypted_distinct_pdf())
    data = path.read_bytes()
    open_doc(page, ui, path, P.USER_PASSWORD)
    task(page).get_by_label("Aucun", exact=True).check()
    for name in ("Modifier", "Annoter et remplir les formulaires"):
        task(page).get_by_label(name, exact=True).check()
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text("mot de passe des droits actuel")
    expect(page.locator("#save-dialog")).not_to_be_visible()
    task(page).get_by_label("Mot de passe des droits actuel").fill("pas-le-bon")
    press_write(page)
    choose_target(page, path)
    expect(page.locator(".message.error").last).to_contain_text("Mot de passe des droits incorrect")
    assert path.read_bytes() == data
    task(page).get_by_label("Aucun", exact=True).check()
    for name in ("Modifier", "Annoter et remplir les formulaires"):
        task(page).get_by_label(name, exact=True).check()
    task(page).get_by_label("Mot de passe des droits actuel").fill(P.OWNER_PASSWORD)
    press_write(page)
    choose_target(page, path)
    written(page)
    assert reread(path)["needs_pass"] is False
    no_password_anywhere(page, P.OWNER_PASSWORD, "pas-le-bon")


def test_restrictions_only_removed_with_the_owner_password(page, tmp_path, ui):
    path = write_file(tmp_path, P.restricted_pdf())
    open_doc(page, ui, path)
    expect(task(page)).to_contain_text("Restrictions seules")
    for name in ("Imprimer", "Copier le texte", "Modifier", "Annoter et remplir les formulaires"):
        task(page).get_by_label(name, exact=True).check()
    task(page).get_by_label("Mot de passe des droits actuel").fill(P.OWNER_PASSWORD)
    press_write(page)
    choose_target(page, path)
    written(page)
    back = reread(path)
    assert back["encryption"] is None and back["permissions"] & EIGHT == EIGHT


# ---- points 7 and 8: the watermark -----------------------------------------------------------------

@pytest.mark.parametrize("over,message", [
    ({"size": "300"}, "La taille du filigrane va de 8 à 200 points."),
    ({"opacity": "2"}, "L'opacité du filigrane va de 5 à 100\u00a0%."),
    ({"angle": "200"}, "L'angle du filigrane va de -180 à 180 degrés."),
    ({"text": ""}, "Le texte du filigrane doit compter de 1 à 60 caractères"),
    ({"pages": "2-9"}, "Pages du filigrane illisibles"),
    ({"pages": "1;2"}, "Pages du filigrane illisibles"),
])
def test_watermark_out_of_bounds_refused_by_the_panel(page, tmp_path, ui, over, message):
    path = write_file(tmp_path, three_pages())
    data = path.read_bytes()
    open_doc(page, ui, path)
    watermark(page, **over)
    press_write(page)
    expect(page.locator(".message.error").last).to_contain_text(message)
    expect(page.locator("#save-dialog")).not_to_be_visible()
    assert path.read_bytes() == data


def test_watermark_pages_prefilled_by_the_thumbnails(page, tmp_path, ui):
    open_doc(page, ui, write_file(tmp_path, three_pages()))
    page.locator('.thumb[data-page="0"] .sheet').click()
    page.locator('.thumb[data-page="2"] .sheet').click(modifiers=["Control"])
    task(page).get_by_label("Ajouter un filigrane").check()
    task(page).get_by_label("Ces pages\u00a0:").check()
    expect(task(page).get_by_label("Ces pages", exact=True)).to_have_value("1, 3")


def test_watermark_written_on_the_chosen_pages(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    watermark(page, pages="1, 3", color="#c81e1e")
    press_write(page)
    choose_target(page, path)
    written(page)
    back = reread(path)
    assert WM_TEXT in back["texts"][0] and WM_TEXT in back["texts"][2] and WM_TEXT not in back["texts"][1]
    assert all(text in back["texts"][n] for n, text in enumerate(TEXTS))
    assert any(re.search(r"/ca 0?\.3\b", v) for v in back["opacity"][0])
    with pymupdf.open(path) as doc:
        pix = doc[0].get_pixmap(alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3).astype(int)
    expected = np.array([0xc8, 0x1e, 0x1e]) * 0.3 + 255 * 0.7
    assert np.all(np.abs(img - expected) <= 6, axis=2).sum() > 500
    # changing only the password adds nothing
    new_opening(page, OPEN_PW)
    task(page).get_by_label("Ajouter un filigrane").uncheck()
    other = tmp_path / "sans.pdf"
    press_write(page)
    choose_target(page, other)
    written(page)
    assert [t.count(WM_TEXT) for t in reread(other, OPEN_PW)["texts"]] == [1, 0, 1]


# ---- point 9: the target ---------------------------------------------------------------------------

def test_existing_other_target_asks_first(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    other = tmp_path / "autre.pdf"
    other.write_bytes(b"autre")
    open_doc(page, ui, path)
    seen = answer_dialogs(page, accept=False)
    new_opening(page, OPEN_PW)
    press_write(page)
    choose_target(page, other)
    wait_dialogs(page, seen, 1)
    expect(page.locator(".message.error").last).to_have_text("Ce fichier existe déjà.")
    assert "existe déjà" in seen[0] and other.read_bytes() == b"autre"
    seen.accept = True
    new_opening(page, OPEN_PW)
    press_write(page)
    choose_target(page, other)
    written(page)
    assert reread(other)["needs_pass"] and page.evaluate("Editor.state.doc.path") == str(other)
    assert sorted(n for n in os.listdir(tmp_path) if n.endswith(".pdf") or n.startswith("tmp")) \
        == ["autre.pdf", "doc.pdf"]


# ---- point 10: the next save -----------------------------------------------------------------------

def change_title(page, ui, title: str) -> None:
    ui.open_task(page, "Structure")
    page.locator("#panel-structure").get_by_label("Titre", exact=True).fill(title)
    page.locator("#panel-structure").get_by_role("button", name="Appliquer les métadonnées").click()
    expect(page.locator(".message.success").last).to_have_text("Métadonnées appliquées.")


def test_a_later_save_keeps_both_passwords_and_the_permissions(page, tmp_path, ui):
    path = write_file(tmp_path, three_pages())
    open_doc(page, ui, path)
    new_opening(page, OPEN_PW)
    uncheck(page, "Imprimer", "Copier le texte")
    owner_password(page, OWNER_PW)
    press_write(page)
    choose_target(page, path)
    written(page)

    def check():
        back = reread(path, OPEN_PW, tries=[OPEN_PW, OWNER_PW])
        assert back["tries"][OPEN_PW] == 2 and back["tries"][OWNER_PW] == 4, back["tries"]
        assert back["permissions"] & EIGHT == FLAGS["modify"] | FLAGS["annotate"]

    seen = answer_dialogs(page, accept=False)
    change_title(page, ui, "Après")
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert seen == []  # no question of B16: the opening password stays
    check()
    # later: reopened by its opening password, the owner password given in the task
    open_doc(page, ui, path, OPEN_PW)
    expect(task(page).get_by_label("Garder l'actuel")).to_be_checked()
    task(page).get_by_label("Mot de passe des droits actuel").fill(OWNER_PW)
    owner_password(page, OWNER_PW)
    press_write(page)
    choose_target(page, path)
    written(page)
    check()
    change_title(page, ui, "Encore")
    page.locator("#btn-save-menu").click()
    page.locator("#btn-save").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")
    assert seen == []
    check()
    assert document.info()["modified"] is False


# ---- point 11: Edge reads every setting ----------------------------------------------------------

def edge_pdf(tmp_path, page, ui, with_watermark: bool, restricted: bool = True) -> Path:
    name = "edge-filigrane.pdf" if with_watermark else ("edge-sans.pdf" if restricted else "edge-libre.pdf")
    path = write_file(tmp_path, three_pages(), name)
    open_doc(page, ui, path)
    new_opening(page, OPEN_PW)
    if restricted:
        uncheck(page, "Imprimer", "Copier le texte")
        owner_password(page, OWNER_PW)
    if with_watermark:
        watermark(page, text="CONFIDENTIEL", color="#e00000", opacity="60", size="72")
    press_write(page)
    choose_target(page, path)
    written(page)
    return path


# ---- judges of the captures (B04): each compares a capture with a reference of the same run ----

def rgb(png: bytes) -> np.ndarray:
    pix = pymupdf.Pixmap(png)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].astype(int)


def changed(a: np.ndarray, b: np.ndarray) -> float:
    """Share of the pixels that differ between two images of one size (1.0 when sizes differ)."""
    return 1.0 if a.shape != b.shape else float((a != b).any(axis=2).mean())


def red_pixels(png: bytes) -> int:
    img = rgb(png)
    r, g, b = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    return int(((r > 200) & (g < 150) & (b < 150) & (r - g > 90)).sum())


def edge_asks_the_password(asking: bytes, without_password: bytes) -> bool:
    """Edge's password prompt: the viewer dimmed around a light box in the middle, unlike the
    same file without password, which Edge shows at once."""
    a, ref = rgb(asking), rgb(without_password)
    h, w = a.shape[:2]
    if changed(a, ref) < 0.3:
        return False
    margin = (slice(int(0.15 * h), int(0.85 * h)), slice(0, int(0.12 * w)))
    dimmed = a[margin].mean() < ref[margin].mean() - 30
    box = np.median(a[int(0.40 * h):int(0.45 * h), int(0.40 * w):int(0.60 * w)]) >= 240
    return bool(dimmed and box)


def edge_shows_the_permission_banner(shown: bytes, without_restriction: bytes) -> bool:
    """Edge's banner of limited permissions: a light band of text at the top of the view, under
    Edge's bar, absent from the same file written without restriction."""
    a, ref = rgb(shown), rgb(without_restriction)
    h = a.shape[0]
    band = slice(int(0.047 * h), int(0.083 * h))
    if changed(a[band], ref[band]) < 0.5:
        return False
    text = int((a[band].min(axis=2) < 120).sum())
    return bool(text > 100 and np.median(a[band]) > 230)


def watermark_is_shown(shown: bytes, without_watermark: bytes) -> bool:
    """Pixels of the watermark's red in the page, absent from the same page written without it."""
    return red_pixels(shown) > 2000 and red_pixels(without_watermark) < 50


def capture_is_1440_wide(png: bytes, ratio: float = 1.0) -> bool:
    """A capture of a view 1440 CSS px wide, at the device pixel ratio ``ratio``."""
    return pymupdf.Pixmap(png).width == round(1440 * ratio)


def themes_differ(light: bytes, dark: bytes) -> bool:
    """Light and dark captures of one view: most pixels differ, the dark one is darker."""
    a, b = rgb(light), rgb(dark)
    return changed(a, b) > 0.3 and a.mean() - b.mean() > 30


def panel_is_shown(after: bytes, before: bytes, box: dict) -> bool:
    """The panel drawn in ``box`` (CSS px of the capture) differs from the capture taken before
    the task was opened, and is not a flat area. The box is cut to the capture (a panel
    scrolled down starts above it)."""
    a, b = rgb(after), rgb(before)
    h, w = a.shape[:2]
    y0, y1 = max(0, int(box["y"])), min(h, int(box["y"] + box["height"]))
    x0, x1 = max(0, int(box["x"])), min(w, int(box["x"] + box["width"]))
    if y1 - y0 < 50 or x1 - x0 < 50 or a.shape != b.shape:
        return False
    zone = (slice(y0, y1), slice(x0, x1))
    return changed(a[zone], b[zone]) > 0.2 and a[zone].std() > 10


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_EDGE") != "1", reason="set EDITOR_TEST_EDGE=1 to drive Edge")
def test_edge_reads_the_password_the_restrictions_and_the_watermark(page, tmp_path, ui, browser, chromium_launcher):
    marked = edge_pdf(tmp_path, page, ui, True)
    plain = edge_pdf(tmp_path, page, ui, False)
    free = edge_pdf(tmp_path, page, ui, False, restricted=False)
    bare = write_file(tmp_path, three_pages(), "edge-ouvert.pdf")  # the same file without password
    captures = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    edge = chromium_launcher(browser.browser_type, channel="msedge", headless=True)
    try:
        shots = {}
        for name, pdf in (("marked", marked), ("plain", plain), ("free", free), ("bare", bare)):
            tab = edge.new_page(viewport={"width": 1280, "height": 900})
            tab.goto(pdf.as_uri())
            tab.wait_for_timeout(3000)
            asking = tab.screenshot()
            shown = asking
            if name != "bare":
                tab.keyboard.type(OPEN_PW)
                tab.keyboard.press("Enter")
                tab.wait_for_timeout(3000)
                shown = tab.screenshot()
            shots[name] = (asking, shown)
            tab.close()
    finally:
        edge.close()
    (captures / "edge-mot-de-passe.png").write_bytes(shots["marked"][0])
    (captures / "edge-autorisations.png").write_bytes(shots["marked"][1])
    asking, shown = shots["marked"]
    assert edge_asks_the_password(asking, shots["bare"][1])
    assert red_pixels(asking) < 50  # no page drawn before the password
    assert edge_shows_the_permission_banner(shown, shots["free"][1])
    assert edge_shows_the_permission_banner(shots["plain"][1], shots["free"][1])
    assert watermark_is_shown(shown, shots["plain"][1])
    assert reread(marked, OPEN_PW)["permissions"] & (FLAGS["print"] | FLAGS["copy"]) == 0


# ---- point 13: the real window ---------------------------------------------------------------------

@pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                    reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")
def test_captures_of_the_task_in_the_real_window(browser, tmp_path):
    from fixtures.e08_fenetre import real_window
    from test_e09_fenetre_reelle import _set_size

    captures = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    captures.mkdir(parents=True, exist_ok=True)
    pdf = write_file(tmp_path, three_pages(), "fenetre.pdf")
    shots, before = {}, {}
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=3) as page:
        _set_size(page, page.context.browser, (1440, 900), captures)
        assert page.evaluate("innerWidth") == 1440
        ratio = page.evaluate("devicePixelRatio")
        rail = page.get_by_role("navigation", name="Tâches")
        for theme in ("clair", "sombre"):
            if page.evaluate("document.documentElement.dataset.theme") != theme:
                page.locator("#btn-theme").click()
                page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
            # the reference: the same view, task « Pages » instead of « Protection »
            rail.get_by_role("button", name="Pages", exact=True).click()
            page.wait_for_function("document.getElementById('page-image').complete")
            page.mouse.move(2, 400)
            page.wait_for_timeout(300)
            before[theme] = page.screenshot()
            rail.get_by_role("button", name="Protection", exact=True).click()
            expect(page.locator("#panel-protection").get_by_role("heading", name="Filigrane")).to_be_visible()
            page.locator("#protection-perm-print").uncheck()
            page.locator("#protection-watermark").check()
            page.wait_for_function("document.getElementById('page-image').complete")
            page.mouse.move(2, 400)
            page.wait_for_timeout(300)
            box = page.locator("#panel-protection").bounding_box()
            box = {k: box[k] * ratio for k in ("x", "y", "width", "height")}
            shots[theme] = page.screenshot()
            (captures / f"protection-{theme}.png").write_bytes(shots[theme])
            assert capture_is_1440_wide(shots[theme], ratio), (theme, pymupdf.Pixmap(shots[theme]).width)
            assert panel_is_shown(shots[theme], before[theme], box), theme
        if page.evaluate("document.documentElement.dataset.theme") != "clair":
            page.locator("#btn-theme").click()
    assert themes_differ(shots["clair"], shots["sombre"])
