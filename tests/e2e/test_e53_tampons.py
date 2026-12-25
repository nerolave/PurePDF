"""Step 53, points 5 to 9 of the recipe: the tool « Numéros et tampons », in the page.

The frozen negative control of the recipe: on the code of departure (5ca2a46) the tool does not
exist and every test falls. The stamps are read back by PyMuPDF in the file saved by the page
(« Enregistrer sous »), and their place is measured on the image of the page as shown (red ink
in the band of the margin asked); the preview is read from the PNG the window shows.
"""

from __future__ import annotations

import base64
import datetime
import time

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g

RED = "#ff0000"


def _open_tool(page, ui):
    ui.open_task(page, "Ajouter")
    ui.command(page, "Numéros et tampons").click()
    dialog = page.locator("#tampons-dialog")
    expect(dialog).to_be_visible()
    return dialog


def _validate(dialog):
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog).to_be_hidden()


def _saved(page, tmp_path, name="tampon.pdf") -> pymupdf.Document:
    out = tmp_path / name
    f.save_as(page, out)
    # a success message of an earlier save may already be shown: wait for this very file
    page.wait_for_function("(p) => Editor.state.doc && Editor.state.doc.path === p && !Editor.state.doc.modified",
                           arg=str(out))
    return pymupdf.open(str(out))


def _ink(pix: pymupdf.Pixmap):
    samples, n = pix.samples, pix.n
    xs, ys = [], []
    for y in range(pix.height):
        row = y * pix.stride
        for x in range(pix.width):
            r, g_, b = samples[row + x * n:row + x * n + 3]
            if r > 180 and g_ < 110 and b < 110:
                xs.append(x)
                ys.append(y)
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1) if xs else None


# ---- point 5: the contents -----------------------------------------------------------------------

def test_point5_page_numbers_in_their_three_forms_and_first_number(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(4), name="quatre.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Forme du numéro").select_option(label="Page 3 sur 12")
    dialog.get_by_label("Premier numéro").fill("3")
    _validate(dialog)
    f.wait_message(page, "success", "Tampon posé sur 4 pages.")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Forme du numéro").select_option(label="3 / 12")
    dialog.get_by_label("Premier numéro").fill("1")
    dialog.get_by_label("Place").select_option(label="En haut à droite")
    _validate(dialog)
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Forme du numéro").select_option(label="3")
    dialog.get_by_label("Place").select_option(label="En haut à gauche")
    _validate(dialog)
    with _saved(page, tmp_path) as doc:
        for k in range(4):
            lines = doc[k].get_text().splitlines()
            assert f"Page {k + 3} sur 6" in lines and f"{k + 1} / 4" in lines and str(k + 1) in lines, lines


def test_point5_header_copy_received_and_free_text(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(2), name="deux.pdf")
    received = ()
    for kind, text, place in [("En-tête ou pied de page", "Rapport annuel 2026", None),
                              ("Copie", None, "En bas à gauche"),
                              ("Reçu le et la date du jour", None, "En bas à droite"),
                              ("Texte libre", "Confidentiel", "En haut à droite")]:
        dialog = _open_tool(page, ui)
        dialog.get_by_label("Contenu").select_option(label=kind)
        if text:
            dialog.get_by_label("Texte", exact=True).fill(text)
        if place:
            dialog.get_by_label("Place").select_option(label=place)
        # the day is read around the laying of « Reçu le » itself: either side of midnight serves
        before = datetime.date.today()
        _validate(dialog)
        if kind.startswith("Reçu le"):
            received = (before, datetime.date.today())
    assert received
    with _saved(page, tmp_path) as doc:
        for k in range(2):
            lines = doc[k].get_text().splitlines()
            assert "Rapport annuel 2026" in lines and "Copie" in lines and "Confidentiel" in lines, lines
            months = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
                      "septembre", "octobre", "novembre", "décembre")
            days = {f"Reçu le {'1er' if d.day == 1 else d.day} {months[d.month - 1]} {d.year}" for d in received}
            assert days & set(lines), lines
        # the header goes to the top of the page by default
        header = doc[0].search_for("Rapport annuel 2026")[0]
        assert header.y1 < doc[0].rect.height / 4


def test_point5_a_range_takes_the_stamp_and_the_other_pages_do_not(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(6), name="six.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Plage de pages").fill("2-4")
    dialog.get_by_label("Forme du numéro").select_option(label="3 / 12")
    _validate(dialog)
    f.wait_message(page, "success", "Tampon posé sur 3 pages.")
    with _saved(page, tmp_path) as doc:
        texts = [doc[k].get_text() for k in range(6)]
    assert "1 / 3" in texts[1] and "2 / 3" in texts[2] and "3 / 3" in texts[3]
    assert all("/" not in texts[k] for k in (0, 4, 5))


def test_point5_a_bad_range_is_refused_in_the_window(page, ui):
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Plage de pages").fill("2-7")
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog.locator(".scope [role=alert]")).to_have_text("La page 7 n'existe pas\u00a0: ce document en a 3.")
    expect(dialog).to_be_visible()
    assert not f.doc_state(page)["can_undo"]


# ---- point 6: place, margin, font, size, colour, and the preview --------------------------------

def test_point6_the_preview_shows_the_current_page_with_the_settings(page, ui):
    f.open_doc(page, g.long_pdf(3), name="trois.pdf")
    dialog = _open_tool(page, ui)
    asked = []
    page.on("request", lambda r: asked.append(r.post_data_json) if r.url.endswith("/api/tampons/preview") else None)
    dialog.get_by_label("Contenu").select_option(label="Texte libre")
    dialog.get_by_label("Place").select_option(label="En bas à droite")
    dialog.get_by_label("Marge (points)").fill("40")
    dialog.get_by_label("Police").select_option(label="Courier")
    dialog.get_by_label("Taille (points)").fill("20")
    dialog.get_by_label("Couleur", exact=True).fill(RED)
    text = dialog.get_by_label("Texte", exact=True)
    text.click()
    count = len(asked)
    page.keyboard.type("Brouillon", delay=30)
    page.wait_for_function("""() => {
      const i = document.getElementById('tampons-preview');
      return i.src.startsWith('data:image/png') && i.complete && i.naturalWidth > 0; }""")
    page.wait_for_timeout(600)
    # under load the grouped request of the last keys may leave after these 600 ms: wait for it
    # (whole suite of step 54, 2026-12-01)
    for _ in range(50):
        if asked and (asked[-1].get("stamp") or {}).get("text") == "Brouillon":
            break
        page.wait_for_timeout(100)
    # grouped: not one request per key typed
    assert len(asked) - count <= 2, len(asked) - count
    last = asked[-1]
    assert last["stamp"]["text"] == "Brouillon" and last["stamp"]["font"] == "mono"
    assert last["stamp"]["color"] == RED and last["stamp"]["size"] == 20 and last["stamp"]["margin"] == 40
    src = dialog.locator("#tampons-preview").get_attribute("src")
    pix = pymupdf.Pixmap(base64.b64decode(src.split(",", 1)[1]))
    zoom = pix.width / g.A4[0]
    box = _ink(pix)
    assert box is not None
    x0, y0, x1, y1 = (v / zoom for v in box)
    assert g.A4[0] - 40 - 4 <= x1 <= g.A4[0] - 40 + 2, box
    assert g.A4[1] - 40 - 20 * 1.5 <= y0 and y1 <= g.A4[1] - 40 + 2, box
    state = f.doc_state(page)
    assert not state["can_undo"] and not state["modified"]
    expect(dialog.locator("#tampons-preview")).to_have_attribute("alt", "Aperçu de la page 1 avec le tampon")


def test_point6_the_preview_follows_a_current_page_other_than_the_first(page, ui):
    # a preview stuck on the first page would pass the test above: here the current page is the
    # fifth of mixed_pdf, an A4 page turned a quarter (shown landscape), unlike the first one
    f.open_doc(page, g.mixed_pdf(), name="m.pdf")
    index = g.index_of("r90")
    assert index > 0
    # mixed_pdf carries bookmarks, so the pane opens on « Signets »: show the thumbnails first
    page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Pages", exact=True).click()
    f.thumb(page, index + 1).click()
    page.wait_for_function("(i) => Editor.state.page === i", arg=index)
    asked = []
    page.on("request", lambda r: asked.append(r.post_data_json) if r.url.endswith("/api/tampons/preview") else None)
    dialog = _open_tool(page, ui)
    preview = dialog.locator("#tampons-preview")
    expect(preview).to_have_attribute("alt", f"Aperçu de la page {index + 1} avec le tampon")
    page.wait_for_function("""() => {
      const i = document.getElementById('tampons-preview');
      return i.src.startsWith('data:image/png') && i.complete && i.naturalWidth > 0; }""")
    assert asked and asked[-1]["page"] == index, [a["page"] for a in asked]
    pix = pymupdf.Pixmap(base64.b64decode(preview.get_attribute("src").split(",", 1)[1]))
    # the page as shown: A4 turned a quarter, 842 wide for 595 high
    assert abs(pix.width / pix.height - g.A4[1] / g.A4[0]) < 0.02, (pix.width, pix.height)


def test_point6_font_size_and_colour_reach_the_file(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(1), name="un.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Contenu").select_option(label="Copie")
    dialog.get_by_label("Police").select_option(label="Times")
    dialog.get_by_label("Taille (points)").fill("18")
    dialog.get_by_label("Couleur", exact=True).fill(RED)
    _validate(dialog)
    with _saved(page, tmp_path) as doc:
        spans = [s for b in doc[0].get_text("dict")["blocks"] for line in b.get("lines", [])
                 for s in line["spans"] if s["text"] == "Copie"]
    assert len(spans) == 1
    assert spans[0]["font"].startswith("Times") and round(spans[0]["size"]) == 18
    assert spans[0]["color"] == 0xFF0000


def test_point6_out_of_bounds_settings_are_refused_in_french(page, ui):
    f.open_doc(page, g.long_pdf(1), name="un.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Marge (points)").fill("500")
    dialog.get_by_role("button", name="Valider", exact=True).click()
    expect(dialog.locator("#tampons-error")).to_have_text("La marge va de 0 à 144 points.")
    assert not f.doc_state(page)["can_undo"]


# ---- point 7: rotation and formats -----------------------------------------------------------------

def test_point7_each_page_as_shown_takes_it_upright_in_its_margin_and_the_tiny_page_is_named(page, ui, tmp_path):
    f.open_doc(page, g.mixed_pdf(), name="m.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Contenu").select_option(label="Copie")
    dialog.get_by_label("Place").select_option(label="En haut à droite")
    dialog.get_by_label("Marge (points)").fill("30")
    dialog.get_by_label("Taille (points)").fill("16")
    dialog.get_by_label("Couleur", exact=True).fill(RED)
    _validate(dialog)
    tiny = g.index_of("minuscule") + 1
    f.wait_message(page, "success", f"Tampon posé sur {len(g.MIXED) - 1} pages.")
    f.wait_message(page, "warning", f"Page trop petite pour le tampon, laissée sans tampon\u00a0: {tiny}.")
    wrong = []
    with _saved(page, tmp_path) as doc:
        ref = None
        for label, *_ in g.MIXED:
            p = doc[g.index_of(label)]
            box = _ink(p.get_pixmap(alpha=False))
            if label == "minuscule":
                if box is not None or "Copie" in p.get_text():
                    wrong.append((label, box))
                continue
            w = p.rect.width
            if box is None or not (w - 30 - 3 <= box[2] <= w - 30 + 1 and 29 <= box[1] and box[3] <= 30 + 1.5 * 16):
                wrong.append((label, (w, p.rect.height), box))
                continue
            band = p.get_pixmap(alpha=False, clip=pymupdf.Rect(box)).samples
            if ref is None:
                ref = band
            elif sum(1 for a, b in zip(ref, band) if abs(a - b) > 60) > len(ref) // 50:
                wrong.append((label, "not upright"))
    assert wrong == []


# ---- point 8: one step of undo, no object touched, real text -------------------------------------

def _objects(doc):
    widgets = [(n, w.field_name, tuple(w.rect)) for n in range(doc.page_count) for w in doc[n].widgets()]
    links = [(n, tuple(link["from"])) for n in range(doc.page_count) for link in doc[n].get_links()]
    return widgets, links, doc.get_toc()


def test_point8_one_step_of_undo_and_forms_links_bookmarks_kept(page, ui, tmp_path):
    with pymupdf.open("pdf", g.mixed_pdf()) as src:
        objects = _objects(src)
    f.open_doc(page, g.mixed_pdf(), name="m.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Contenu").select_option(label="Texte libre")
    dialog.get_by_label("Texte", exact=True).fill("Pièce jointe numéro 7")
    _validate(dialog)
    state = f.doc_state(page)
    assert state["undo_label"] == "Numéros et tampons"
    with _saved(page, tmp_path, "pose.pdf") as doc:
        assert _objects(doc) == objects
        for label in ("a4", "r90", "r270", "recadree", "groupe", "formulaire", "vide"):
            assert doc[g.index_of(label)].search_for("Pièce jointe numéro 7"), label
    page.get_by_role("button", name="Annuler", exact=True).click()
    page.wait_for_function("Editor.state.doc && !Editor.state.doc.can_undo")
    with _saved(page, tmp_path, "annule.pdf") as doc:
        assert _objects(doc) == objects
        assert not any(doc[k].search_for("Pièce jointe") for k in range(doc.page_count))


# ---- point 9: 300 pages, the window answers ------------------------------------------------------

def test_point9_300_pages_in_less_than_ten_seconds_and_the_window_answers(page, ui, tmp_path):
    f.open_doc(page, g.long_pdf(300), name="long.pdf")
    dialog = _open_tool(page, ui)
    dialog.get_by_label("Forme du numéro").select_option(label="Page 3 sur 12")
    held = []
    page.route("**/api/tampons/stamp", lambda route: held.append(route))
    dialog.get_by_role("button", name="Valider", exact=True).click()
    page.wait_for_function("() => true")
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(50)
    assert len(held) == 1
    status = dialog.get_by_role("status")
    expect(status).to_have_text("Pose des tampons en cours…")
    expect(dialog.get_by_role("button", name="Valider", exact=True)).to_be_disabled()
    # the page answers while the stamping runs
    assert page.evaluate("() => 6 * 7") == 42
    start = time.perf_counter()
    held[0].continue_()
    f.wait_message(page, "success", "Tampon posé sur 300 pages.")
    assert time.perf_counter() - start < 10
    with _saved(page, tmp_path, "long.pdf") as doc:
        assert "Page 300 sur 300" in doc[299].get_text().splitlines()
        assert "Page 1 sur 300" in doc[0].get_text().splitlines()
