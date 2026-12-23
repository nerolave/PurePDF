"""Step 09, the base of the "Atelier" interface, read without a browser.

Recipe points proven here: 1 (identifiers of the base kept), 3 (six tasks of the rail,
in order), 6 (the inventory of maquette/notes.md, "Inventaire relevé dans le code", held
as a list, each label still written in the page or a tool script), 13 (no colour
outside the variables of app.css in the base) and 19 (no external address, and only
.js, .html and .css files in app/static, the proof level of the step).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
INDEX = STATIC / "index.html"
CORE = STATIC / "core.js"
CSS = STATIC / "app.css"

SOCLE_IDS = ["btn-open", "btn-save", "btn-save-as", "btn-undo", "btn-redo", "doc-name", "doc-pages",
             "doc-modified", "zoom-factor", "btn-zoom-in", "btn-zoom-out", "btn-fit",
             # also read by the tool scripts and the tests of steps 01 to 08
             "viewer", "page-image", "thumbnails", "extra-tools", "panels", "messages", "empty-state",
             "signature-warning", "password-dialog", "password-input", "password-error", "save-dialog",
             "save-input", "toolbar"]

# Step 88 added « Annoter » after « Ajouter ». Step 13 added the task « Protection » between « Structure » and « Convertir ».
TASKS = ["Pages", "Ajouter", "Annoter", "Corriger", "Formulaire", "Structure", "Protection", "Convertir"]

# The inventory of notes.md, function by function, with the exact labels of today.
INVENTORY = {
    "Fichier et historique": ["Ouvrir", "Enregistrer", "Enregistrer sous", "Annuler", "Rétablir"],
    "Zoom": ["Zoom arrière", "Facteur de zoom", "Zoom avant", "Ajuster à la largeur"],
    "Pages": ["Tourner à gauche", "Tourner à droite", "Tourner toutes les pages", "Supprimer", "Insérer un PDF"],
    "Vignettes": ["Enregistrer dans un nouveau PDF", "Insérer un PDF après cette page"],
    "Convertir": ["Images vers PDF", "PDF vers images", "PDF vers Word"],
    "Ajouter": ["Texte", "Signature", "Image", "Dessiner", "Saisir son nom", "Cocher"],
    "Mise en forme": ["Police", "Taille", "Gras", "Italique", "Souligné", "Couleur", "Aligner à gauche", "Centrer",
                      "Aligner à droite", "Justifier", "Interligne", "Valider", "Annuler"],
    "Corriger le texte": ["Corriger le texte", "Modifier la ligne", "Modifier le paragraphe"],
    "Scans": ["Reconnaissance Textuelle du document (OCR)", "Corriger le scan"],
    "Formulaire": ["Formulaire", "Signer ici"],
    "Structure": ["Métadonnées", "Protection", "Caviardages en attente", "Signets", "Polices", "Objets"],
}

# The commands of the inventory that the rail reaches, by task (tests/e2e/test_e09_atelier.py
# clicks each one by its exact name after opening its task).
RAIL_COMMANDS = {
    "Pages": ["Tourner à gauche", "Tourner à droite", "Supprimer", "Insérer un PDF"],
    "Ajouter": ["Texte", "Signature", "Cocher"],
    "Corriger": ["Corriger le texte", "Modifier la ligne", "Modifier le paragraphe", "Reconnaissance Textuelle du document (OCR)",
                 "Corriger le scan"],
    "Convertir": ["Images vers PDF", "PDF vers images", "PDF vers Word"],
}
RAIL_PANELS = {"Annoter": "Commentaires", "Formulaire": "Formulaire", "Structure": "Structure", "Protection": "Protection"}


def _notes() -> Path | None:
    """The notes of the mock-up, kept in the repository (docs/maquette-atelier/notes.md)."""
    path = ROOT / "docs" / "maquette-atelier" / "notes.md"
    return path if path.is_file() else None


def _sources() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(STATIC.glob("*.js")) + [INDEX])


def test_identifiers_of_the_base_are_kept():
    html = INDEX.read_text(encoding="utf-8")
    missing = [i for i in SOCLE_IDS if f'id="{i}"' not in html]
    assert not missing, f"identifiers of the base missing in index.html: {missing}"


def test_undo_and_redo_are_icon_buttons_with_name_and_tooltip():
    html = INDEX.read_text(encoding="utf-8")
    for ident, name, tip in (("btn-undo", "Annuler", "Annuler (Ctrl+Z)"), ("btn-redo", "Rétablir", "Rétablir (Ctrl+Y)")):
        tag = re.search(rf'<button[^>]*id="{ident}"[^>]*>([^<]*)</button>', html)
        assert tag, ident
        assert 'class="tb icon"' in tag.group(0) and f'title="{tip}"' in tag.group(0)
        assert tag.group(1) == name


def test_six_tasks_of_the_rail_in_order():
    core = CORE.read_text(encoding="utf-8")
    block = core[core.index("const TASKS = ["):core.index("const OTHER_TASK")]
    assert re.findall(r'label: "([^"]+)"', block) == TASKS


def test_icons_are_inline_symbols_of_the_mock_up_set():
    html = INDEX.read_text(encoding="utf-8")
    symbols = re.findall(r'<symbol id="(i-[a-z0-9]+)"', html)
    # 59, plus i-print of step 17, i-new (the blank page) of step 22, i-brush (the format painter) of
    # step 24 and the five types of field of « Préparer » of step 29 (i-ftext, i-fcheck, i-fradio,
    # i-fcombo, i-flist, drawn by formprep.js), and the twelve of step 30 (the types Date and
    # Signature, « Détecter les champs », « Ordre de tabulation », six alignments, two spreads), and
    # the two of step 33 (i-select, « Sélectionner », and i-zoom100, « Réinitialiser le zoom »), and
    # i-twopages of step 36 (« Deux pages côte à côte », accord of the lead of 2026-11-27)
    # and i-onepage of step 95 (« Une page »), and the three of step 88 (i-comment, i-highlight, i-strike)
    assert len(symbols) == 86 and len(set(symbols)) == 86
    assert {"i-select", "i-zoom100", "i-twopages", "i-onepage"} <= set(symbols)
    assert {"i-ftext", "i-fcheck", "i-fradio", "i-fcombo", "i-flist"} <= set(symbols)
    assert {"i-fdate", "i-fsig", "i-detect", "i-taborder", "i-alleft", "i-alcenter", "i-alright", "i-altop",
            "i-almiddle", "i-albottom", "i-disth", "i-distv"} <= set(symbols)
    used = set(re.findall(r'icon: "([a-z0-9]+)"', CORE.read_text(encoding="utf-8")))
    used |= set(re.findall(r'data-icon="([a-z0-9]+)"', html))
    used |= set(re.findall(r'href="#i-([a-z0-9]+)"', html))
    assert used and not {f"i-{n}" for n in used} - set(symbols)


def test_no_external_address_in_static():
    for path in (p for p in STATIC.iterdir() if p.suffix != ".png"):
        text = path.read_text(encoding="utf-8")
        # the namespace of SVG is a name, never fetched
        text = text.replace("http://www.w3.org/2000/svg", "")
        assert not re.search(r"https?://|//[a-z0-9.-]+\.[a-z]{2,}/", text, re.I), path.name


def test_only_js_html_css_and_the_two_images_of_the_brand_in_static():
    images = {"logo.png", "demarrage.png"}  # step 76; the proof levels know the .png since then
    others = [p.name for p in STATIC.rglob("*")
              if p.is_file() and p.suffix not in (".js", ".html", ".css") and p.name not in images]
    assert not others, f"files that would raise the proof level of the step: {others}"


def test_colours_of_the_base_are_variables():
    """Point 13 for the base: no colour written in core.js, and in app.css only inside the
    variable blocks, the marks of the document (white page) and the shadows of the mock-up."""
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", CORE.read_text(encoding="utf-8"))
    css = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    for selector, body in rules:
        selector = selector.strip()
        if selector in (":root", ".app[data-theme=sombre]", ".app[data-theme=clair]", ".app"):
            continue
        for decl in body.split(";"):
            if not re.search(r"#[0-9a-fA-F]{3,8}\b", decl):
                continue
            pytest.fail(f"colour outside a variable in {selector}: {decl.strip()}")


def test_marks_of_the_text_tools_are_variables():
    """Point 13 for the tools that mark the page: the frame of the chosen word, the block being
    edited and the pressed tool buttons are drawn with the variables of app.css (--doc-accent,
    --doc-sel, --doc-edit-bg, the base rules of the pressed buttons), never with a colour written
    in the script."""
    drawn = re.compile(r"boxShadow|cssText|border|outline|background")
    for name in ("textedit.js", "ocr.js", "richtext.js"):
        for number, line in enumerate((STATIC / name).read_text(encoding="utf-8").splitlines(), 1):
            if drawn.search(line) and re.search(r"#[0-9a-fA-F]{3,8}\b", line):
                pytest.fail(f"colour written in {name}:{number}: {line.strip()}")


def test_inventory_of_the_notes_is_held_here():
    notes = _notes()
    assert notes is not None, "docs/maquette-atelier/notes.md not found in the copy"
    text = notes.read_text(encoding="utf-8")
    section = text.split("## Inventaire relevé dans le code", 1)[1].split("\n## ", 1)[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0] not in ("Fonction", "---"):
            rows[cells[0]] = cells[1]
    assert set(rows) >= set(INVENTORY) - {"Messages"}
    for function, labels in INVENTORY.items():
        for label in labels:
            assert label.lower() in rows[function].lower(), (function, label)


def test_each_label_of_the_inventory_is_still_written():
    source = _sources()
    missing = [label for labels in INVENTORY.values() for label in labels
               if not re.search(r'["«>]\s?' + re.escape(label) + r'\s?["»<]', source)]
    assert not missing, f"labels of the inventory no longer written: {missing}"


def test_rail_commands_cover_the_inventory():
    """Every command of a toolbar group in the inventory is listed under a task of the rail
    (the switch "Tourner toutes les pages", the three ways to sign and the formatting are
    reached inside a task, not as commands of their own)."""
    flat = {label for labels in RAIL_COMMANDS.values() for label in labels}
    expected = [label for function in ("Pages", "Convertir", "Corriger le texte", "Scans")
                for label in INVENTORY[function] if label != "Tourner toutes les pages"]
    expected += ["Texte", "Signature", "Cocher"]
    assert not [label for label in expected if label not in flat]
    assert set(RAIL_COMMANDS) | set(RAIL_PANELS) == set(TASKS)


TOOL_SCRIPTS = ("cocher.js", "formulaire.js", "ocr.js", "overlay.js", "pages.js", "richtext.js", "textedit.js")

# Named exceptions: a colour that is data, not drawing. "#000000" is the default colour of the text a
# user types or corrects (sent to the engine as the colour of the PDF text, step 03 and 07); it is
# the value of an <input type=color>, which accepts no CSS variable.
COLOUR_EXCEPTIONS = {
    ("overlay.js", 'color: "#000000"'),
    ("richtext.js", 'color: "#000000"'),
    ("richtext.js", 'value.color || "#000000"'),
    ("richtext.js", 'return "#000000"'),
    ("richtext.js", 'v.color || "#000000"'),
    # step 45: the four tints of « Surligné », written into the PDF as the colour of the highlight
    ("richtext.js", 'const HIGHLIGHTS = [["Jaune", "#fff176"]'),
}
_COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}(?![\w-])|\brgba?\(|\bhsla?\(")


def test_tool_scripts_write_no_colour_outside_the_named_exceptions():
    """Point 13 for every tool script: each colour drawn by cocher, formulaire, ocr, overlay,
    pages, richtext and textedit is a variable of app.css (both themes); the light blue of the
    form fields laid on the page stays light blue, but through its variables (--form-*). A colour
    written in a script outside COLOUR_EXCEPTIONS fails, as does a variable the scripts use and
    app.css never defines."""
    found = []
    used = set()
    for name in TOOL_SCRIPTS:
        for number, line in enumerate((STATIC / name).read_text(encoding="utf-8").splitlines(), 1):
            used.update(re.findall(r"var\(\s*(--[\w-]+)", line))
            if _COLOUR.search(line) and not any(name == n and part in line for n, part in COLOUR_EXCEPTIONS):
                found.append(f"{name}:{number}: {line.strip()}")
    assert not found, "colours written in the tool scripts:\n" + "\n".join(found)
    css = CSS.read_text(encoding="utf-8")
    # a variable a script sets on an element (style.setProperty("--page-zoom", ...)) is not a colour
    scripts = "".join(p.read_text(encoding="utf-8") for p in STATIC.glob("*.js"))
    set_by_script = set(re.findall(r"setProperty\(\s*[\"'](--[\w-]+)", scripts))
    undefined = sorted(v for v in used - set_by_script if not re.search(re.escape(v) + r"\s*:", css))
    assert not undefined, f"variables used by the tool scripts and never defined in app.css: {undefined}"
    for variable in ("--form-line", "--form-bg"):
        assert re.search(re.escape(variable) + r"\s*:\s*#(7ea6e0|dce9fc)", css), variable
