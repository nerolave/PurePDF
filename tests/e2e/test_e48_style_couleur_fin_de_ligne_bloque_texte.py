"""Step 48, defect of the security pass (round 2): a style_texte.json whose colour ends with a line
break blocks the tool « Texte ».

The check of the colour of app/routes/mentions.py (``_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")``)
takes ``$``, which admits a final ``\\n`` (the trap B21 that overlay._COLOR avoids with ``\\A...\\Z``).
A damaged style_texte.json holding ``"#ff0000\\n"`` is then read as a valid style: the next case of
« Texte » shows « #ff0000 » in its field, yet its « Valider » is refused (« Couleur non reconnue »),
at every launch, until the user picks another colour than the one shown or resets the style. The
same check of app/routes/signature_gardee.py keeps such a colour for a typed signature.

Expected (recipe point 9): a damaged preference file never blocks the tool « Texte »: the case is
written (the damaged style dropped, or its colour taken as the one shown).
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e03_pdfs

FORMAT = '#side [role=toolbar][aria-label="Mise en forme du texte"]'
SHOTS = "tmp/boucle/editeur-pdf-48/t2-securite"


def test_a_colour_ending_with_a_line_break_in_the_style_file_never_blocks_texte(page, ui, _preferences_file):
    store = _preferences_file.parent / "style_texte.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text('{"font": "tiro", "size": 20, "color": "#ff0000\\n"}', encoding="utf-8")
    # the decor: a damaged file, its colour is not #rrggbb
    assert json.loads(store.read_text(encoding="utf-8"))["color"] == "#ff0000\n"
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    page.wait_for_function("!!document.getElementById('mm-open')")
    ui.open_bytes(page, "style.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "style.pdf", 3)
    ui.command(page, "Texte").click()
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.25, box["y"] + box["height"] * 0.3)
    page.get_by_label("Texte à ajouter").fill("Essai")
    page.locator(FORMAT).get_by_role("button", name="Valider", exact=True).click()
    page.wait_for_timeout(1000)
    if page.locator(".e03-text").count():
        page.locator(".e03-text").screenshot(path=SHOTS + "/style_couleur_fin_de_ligne.png")
    errors = page.locator(".message.error").all_inner_texts()
    assert not errors, ("the case of « Texte » is refused with the style kept", errors)
    expect(page.locator(".e03-text")).to_have_count(0)
    expect(page.locator(".message.success").last).to_have_text("Texte ajouté.")
