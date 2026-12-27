"""« Relire le tableau » and the card of « Options » in the page (step 99). The readers are replaced: what they
read is given here, with texts that would do harm if the page took them for HTML or for a formula."""

from __future__ import annotations

import re
import threading
import time

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, ia, ia_ecrire, ia_lecture, ia_moteur, ia_pieces, textedit
from fixtures import e33_pdfs as F33
from options_fenetre import ouvrir, rubrique

HTML, FORMULA = '<img src=x onerror="window.pwned=1"><b>gras</b>', '=HYPERLINK("http://x")'
ROWS = [["Salle", "Tarif"], ["Polyvalente", "219 €"], [HTML, FORMULA]]
X, Y = (60, 260), (120, 150, 180)
FRAME = (50, 105, 400, 205)


def scan(ruled: bool = True) -> bytes:
    drawn = pymupdf.open()
    page = drawn.new_page(width=500, height=400)
    for r, row in enumerate([["Salle", "Tarif"], ["Polyvalente", "219"], ["Maison", "330"]]):
        for c, text in enumerate(row):
            page.insert_text((X[c], Y[r] + 10), text, fontsize=12)
    if ruled:
        for y in (105, 137, 169, 205):
            page.draw_line((50, y), (400, y), width=1)
        for x in (50, 240, 400):
            page.draw_line((x, 105), (x, 205), width=1)
    out = pymupdf.open()
    out.new_page(width=500, height=400).insert_image((0, 0, 500, 400), stream=page.get_pixmap(dpi=150).tobytes("png"))
    return out.tobytes()


class Readers:
    """The two modes, installed or not, and what they read."""

    def __init__(self, installed) -> None:
        self.installed = set(installed)
        self.errors, self.progress, self.asked = {}, {}, []
        self.hold: threading.Event | None = None
        self.fail: Exception | None = None
        self.answer = "".join("".join(f"<fcel>{t}" for t in row) + "<nl>" for row in [["Salle", "Tarif"], ["Polyvalente", "219 €"], ["Maison", "33O €"]])
        self.rows = ROWS
        self.least = {FORMULA: 0.3}
        self.found = [[50.0, 105.0, 400.0, 205.0]]

    def status(self) -> dict:
        def one(mode):
            running = mode in self.progress
            return {"installed": mode in self.installed, "error": self.errors.get(mode), "size": 1 if mode in self.installed else None,
                    "progress": self.progress.get(mode), "phase": "installation" if running else "installe" if mode in self.installed else "absent"}
        return {"available": True, "reason": None, "modes": {m: one(m) for m in ia_pieces.MODES}}

    def apart(self, reading, fn, *args):
        self.asked.append((reading.mode, fn.__name__))
        self._wait(reading.cancel.is_set)
        if self.fail:
            raise self.fail
        if fn is ia_lecture.find:
            return [[v * 200 / 72 for v in box] for box in self.found]
        lines = [[t, self.least.get(t, 0.99)] for row in self.rows for t in row if t]
        left, top = args[3][0], args[3][1]
        few = len(self.rows) <= len(Y)
        at = [(X[c], Y[r], 90) if few else (10 + 50 * c, 10 + 9 * r, 40) for r, row in enumerate(self.rows) for c, t in enumerate(row) if t]
        boxes = [[x * 200 / 72 - left, y * 200 / 72 - top, (x + w) * 200 / 72 - left, (y + 14) * 200 / 72 - top] for x, y, w in at]
        return {"quarters": 0, "lines": lines, "boxes": boxes, "size": [args[3][2] - left, args[3][3] - top],
                "home": [[1, 0, left], [0, 1, top], [0, 0, 1]], "png": b"PNG", "rows": self.rows, "drawn": self.rows}

    def _wait(self, cancelled) -> None:
        while self.hold is not None and not self.hold.is_set():
            if cancelled():
                raise ia_moteur.Stopped()
            time.sleep(0.01)

    def read(self, folders, png, step, told, cancelled):
        step("demarrage")
        step("lecture")
        told(self.answer[: len(self.answer) // 2])
        self._wait(cancelled)
        return self.answer, True, False


@pytest.fixture()
def readers(monkeypatch):
    one = Readers(("rapide", "poussee"))
    monkeypatch.setattr(ia_pieces, "reason", lambda: None)
    monkeypatch.setattr(ia_pieces, "status", one.status)
    monkeypatch.setattr(ia_pieces, "installed", lambda mode: {"x": 1} if mode in one.installed else None)
    monkeypatch.setattr(ia_pieces, "check", lambda mode, names=None: {n: n for n in names or ()})
    monkeypatch.setattr(ia, "_apart", one.apart)
    monkeypatch.setattr(ia_moteur, "read", one.read)
    monkeypatch.setattr(ia, "_now", None)
    # the scans of these tests were never recognized: their page is read with the table written. Only the
    # writing is given its words (``ocr`` patched, the selection would read the page too, with the real OCR)
    monkeypatch.setattr(ia_ecrire, "_rest", lambda page_no, revision: [] if words() else
                        [(pymupdf.Rect(60, 300, 120, 312), "Alentour")])
    yield one
    if one.hold is not None:
        one.hold.set()
    if ia._now is not None:
        ia._now.ended.wait(10)


def tool(page):
    page.locator('#rail button', has_text="Corriger").first.click()
    page.locator("#tool-ia-tableau").click()
    expect(page.locator("#tool-pill")).to_contain_text("Relire un tableau")


def draw(page, box=FRAME):
    slot = page.locator('.page-slot[data-page="0"]').bounding_box()
    z = slot["width"] / 500
    page.mouse.move(slot["x"] + box[0] * z, slot["y"] + box[1] * z)
    page.mouse.down()
    page.mouse.move(slot["x"] + box[2] * z, slot["y"] + box[3] * z, steps=4)
    page.mouse.up()


def dialog(page):
    return page.locator("#ia-dialog")


def cell(page, r, c):
    return page.locator(f'#ia-dialog td[data-r="{r}"][data-c="{c}"]')


def opened(page, server, data=None):
    F33.open_pdf(page, server, data or scan(ruled=False), "tarifs.pdf", 1)
    tool(page)
    draw(page)
    expect(dialog(page)).to_be_visible()


def read(page, server):
    opened(page, server)
    expect(cell(page, 1, 0)).to_be_visible()


# ---- the window ----------------------------------------------------------------------------------

def test_a_table_not_found_is_read_in_a_frame_drawn(page, server, readers):
    read(page, server)
    box = dialog(page)
    expect(box.get_by_role("heading", name="Relire le tableau, page 1")).to_be_visible()
    expect(box.get_by_role("button", name="Lecture rapide", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(box.locator(".ia-notes")).to_contain_text("Lecture rapide\xa0: relisez tout le tableau.")
    expect(box.locator(".ia-notes")).to_contain_text("1\xa0valeur à vérifier. Une valeur non surlignée peut aussi être fausse.")
    expect(box.locator("td.ia-doubt")).to_have_count(1)
    expect(box.locator("td.ia-doubt .ic")).to_have_count(1)
    expect(box.locator("svg.ia-picture image")).to_have_count(1)
    chosen, other = (box.get_by_role("button", name=n, exact=True).evaluate("b => getComputedStyle(b).backgroundColor")
                     for n in ("Lecture rapide", "Analyse poussée"))
    assert chosen != other   # the mode in use is seen, not only told
    expect(page.locator("#tool-pill")).to_be_hidden()


def test_a_text_read_is_never_html(page, server, readers):
    read(page, server)
    expect(cell(page, 2, 0)).to_have_text(HTML)
    expect(dialog(page).locator("td img, td b")).to_have_count(0)
    cell(page, 2, 0).click()
    dialog(page).locator("textarea").press("Enter")
    expect(cell(page, 2, 0)).to_have_text(HTML)
    assert page.evaluate("window.pwned") is None


def test_the_copy_holds_the_corrections_and_no_formula(page, server, readers):
    read(page, server)
    cell(page, 1, 1).click()
    dialog(page).locator("textarea").fill("220 €")
    dialog(page).locator("textarea").press("Enter")
    F33.clear_clipboard(page)
    dialog(page).get_by_role("button", name="Copier", exact=True).click()
    expect(dialog(page).get_by_role("status").filter(has_text="Tableau copié.")).to_be_visible()
    got = F33.read_clipboard(page, "text/html")
    assert got["text/plain"].replace("\xa0", " ").splitlines() == ["Salle\tTarif", "Polyvalente\t220 €", f"{HTML}\t'{FORMULA}"]
    assert "<img" not in got["text/html"] and "&lt;img" in got["text/html"]


def test_the_csv_holds_the_corrections_and_no_formula(page, server, readers):
    read(page, server)
    with page.expect_download() as wait:
        dialog(page).get_by_role("button", name="Enregistrer en CSV").click()
    assert wait.value.suggested_filename == "tarifs_page1_tableau.csv"
    text = open(wait.value.path(), encoding="utf-8-sig", newline="").read()
    assert text.splitlines()[1] == "Polyvalente;219 €"
    assert text.splitlines()[2].endswith(';"\'=HYPERLINK(""http://x"")"')
    expect(dialog(page).locator(".ia-foot p")).to_have_text("Tableau enregistré.")


def words():
    return {w.text for w in textedit.page_words(document._require()[0])}


def test_the_table_is_written_in_the_pdf_and_ctrl_z_undoes_it(page, server, readers):
    read(page, server)
    assert words() == set()
    expect(dialog(page).get_by_role("button", name="Écrire dans le PDF")).to_have_accessible_description(
        "« Écrire dans le PDF » corrige le texte que lisent la recherche et la copie. L'image de la page ne change pas.")
    expect(dialog(page).locator(".ia-foot p")).to_be_visible()
    cell(page, 1, 0).click()
    dialog(page).locator("textarea").fill("Omnisports")
    dialog(page).get_by_role("button", name="Écrire dans le PDF").click()
    expect(dialog(page)).to_have_count(0)
    said = page.locator("#messages")
    expect(said).to_contain_text("Le texte du tableau est corrigé pour la recherche et la copie. L'image de la page ne change pas.")
    expect(said).to_contain_text("Le reste de la page, jamais reconnu, l'est maintenant aussi. Ctrl+Z annule.")
    assert {"Omnisports", "219", "€", "Alentour"} <= words()
    page.keyboard.press("Control+z")
    expect(page.locator("#btn-undo")).to_be_disabled()
    assert words() == set()


def test_nothing_changes_without_a_gesture(page, server, readers):
    read(page, server)
    revision = document.info()["revision"]
    dialog(page).get_by_role("button", name="Fermer").click()
    expect(dialog(page)).to_have_count(0)
    assert document.info()["revision"] == revision and not document.is_modified()


def test_a_real_text_refuses_the_writing_with_a_sentence(page, server, readers):
    doc = pymupdf.open()
    sheet = doc.new_page(width=500, height=400)
    for r, row in enumerate([["Salle", "Tarif"], ["Polyvalente", "219"], ["Maison", "330"]]):
        for c, text in enumerate(row):
            sheet.insert_text((X[c], Y[r] + 10), text, fontsize=12)
    opened(page, server, doc.tobytes())
    expect(cell(page, 1, 0)).to_be_visible()
    dialog(page).get_by_role("button", name="Écrire dans le PDF").click()
    expect(dialog(page).locator(".ia-foot p")).to_contain_text("contient déjà du vrai texte")
    expect(dialog(page).get_by_role("button", name="Copier", exact=True)).to_be_enabled()


def test_the_corrections_of_the_other_mode_are_asked_before_they_are_lost(page, server, readers):
    read(page, server)
    cell(page, 1, 0).click()
    dialog(page).locator("textarea").fill("Rapide corrigée")
    dialog(page).get_by_role("button", name="Relire en analyse poussée").click()
    expect(cell(page, 2, 0)).to_contain_text("Maison")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    with page.expect_event("dialog"):
        dialog(page).get_by_role("button", name="Écrire dans le PDF").click()
    assert asked[0].startswith("Fermer sans garder vos corrections")
    assert {"Maison", "Alentour"} <= words()
    dialog(page).get_by_role("button", name="Lecture rapide", exact=True).click()
    expect(cell(page, 1, 0)).to_have_text("Rapide corrigée")
    dialog(page).get_by_role("button", name="Écrire dans le PDF").click()   # the revision followed
    expect(dialog(page)).to_have_count(0)
    assert "corrigée" in words() and "Maison" not in words()


def test_after_a_writing_refused_the_other_mode_still_reads(page, server, readers, monkeypatch):
    monkeypatch.setattr(ia_ecrire, "_content", lambda *args: b"")
    read(page, server)
    dialog(page).get_by_role("button", name="Écrire dans le PDF").click()
    expect(dialog(page).locator(".ia-foot p")).to_contain_text("n'a pas pu être écrit dans cette page")
    dialog(page).get_by_role("button", name="Analyse poussée", exact=True).click()
    expect(cell(page, 2, 0)).to_contain_text("Maison")


def test_a_long_writing_is_not_a_document_that_does_not_answer(page, server, readers, monkeypatch):
    """The OCR of a page takes seconds; closed meanwhile, the window still says that the writing was refused."""
    go, asked = threading.Event(), threading.Event()

    def slow(page_no, revision):
        asked.set()
        assert go.wait(30)
        raise document.DocumentError("ocr_unavailable", "no files", status=503)
    monkeypatch.setattr(ia_ecrire, "_rest", slow)
    read(page, server)
    cell(page, 1, 0).click()
    dialog(page).locator("textarea").fill("Omnisports")
    dialog(page).get_by_role("button", name="Écrire dans le PDF").click()
    expect(dialog(page).locator(".ia-foot p")).to_contain_text("quelques secondes")
    assert asked.wait(5)
    page.wait_for_timeout(6500)   # the banner comes after 5 s
    expect(page.locator("#stuck-banner")).to_be_hidden()
    said = []
    page.once("dialog", lambda d: (said.append(d.message), d.accept()))
    dialog(page).get_by_role("button", name="Fermer").click()
    expect(dialog(page)).to_have_count(0)
    assert said == ["Fermer pendant l'écriture\xa0? Si elle n'aboutit pas, vos corrections seront perdues."]
    go.set()
    expect(page.locator("#messages")).to_contain_text("Le texte de cette page n'a jamais été reconnu")


def test_the_signs_left_out_are_told(page, server, readers):
    readers.rows = [["Salle", "Tarif"], ["\u2713 oui", "\u6f22"], ["Maison", "330"]]
    read(page, server)
    dialog(page).get_by_role("button", name="Écrire dans le PDF").click()
    expect(page.locator("#messages")).to_contain_text("2\xa0cases contiennent des signes que PurePDF ne sait pas écrire")


# ---- the corrections -----------------------------------------------------------------------------

def test_a_doubt_checked_leaves_and_the_corrections_are_asked_before_closing(page, server, readers):
    read(page, server)
    dialog(page).get_by_role("button", name="Valeur suivante").click()
    expect(cell(page, 2, 1)).to_be_focused()
    expect(dialog(page).locator("svg.ia-picture polygon")).to_have_count(1)
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")   # the value is right: checked, not changed
    expect(dialog(page).locator("td.ia-doubt")).to_have_count(0)
    expect(dialog(page).locator(".ia-notes")).to_contain_text("relisez tout le tableau. Une valeur non surlignée peut aussi être fausse.")
    cell(page, 1, 1).focus()
    page.keyboard.type("5")
    page.keyboard.press("Enter")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    with page.expect_event("dialog"):
        page.keyboard.press("Escape")
    expect(dialog(page)).to_be_visible()
    assert len(asked) == 1 and asked[0].startswith("Fermer sans garder vos corrections")
    page.once("dialog", lambda d: d.accept())
    dialog(page).get_by_role("button", name="Fermer").click()
    expect(dialog(page)).to_have_count(0)


def test_all_by_the_keyboard(page, server, readers):
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    page.locator('#rail button', has_text="Corriger").first.click()
    page.locator("#tool-ia-tableau").focus()
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Toute la page").focus()
    page.keyboard.press("Enter")
    expect(cell(page, 0, 0)).to_be_visible()
    cell(page, 0, 0).focus()
    page.keyboard.press("ArrowDown")
    expect(cell(page, 1, 0)).to_be_focused()
    page.keyboard.press("End")
    expect(cell(page, 1, 1)).to_be_focused()
    page.keyboard.press("F2")
    page.keyboard.type("x")
    page.keyboard.press("Escape")   # the correction is given up, the window stays
    expect(cell(page, 1, 1)).to_have_text("219 €")
    expect(cell(page, 1, 1)).to_be_focused()
    page.keyboard.press("Control+z")   # no shortcut of the editor from here
    page.keyboard.press("Escape")
    expect(dialog(page)).to_have_count(0)


def test_each_mode_keeps_its_corrections(page, server, readers):
    read(page, server)
    cell(page, 1, 0).click()
    dialog(page).locator("textarea").fill("Corrigée")
    dialog(page).get_by_role("button", name="Relire en analyse poussée").click()
    expect(cell(page, 2, 0)).to_contain_text("Maison")
    expect(dialog(page).locator(".ia-notes")).not_to_contain_text("relisez tout le tableau")
    expect(dialog(page).locator(".ia-notes")).to_contain_text("Une valeur non surlignée peut aussi être fausse.")
    dialog(page).get_by_role("button", name="Lecture rapide", exact=True).click()
    expect(cell(page, 1, 0)).to_have_text("Corrigée")
    assert [mode for mode, _ in readers.asked].count("rapide") == 1


def test_a_short_word_is_never_cut(page, server, readers):
    readers.rows = [["Cautions", "Utilisateurs"], ["430 €", "Association gardannaise et particuliers " * 6], ["860 €", "Entreprise"]]
    read(page, server)
    lines = cell(page, 0, 0).evaluate("td => { const r = document.createRange(); r.selectNodeContents(td); return r.getClientRects().length; }")
    assert lines == 1


def test_a_merged_cell_and_an_empty_place(page, server, readers):
    readers.rows = [["Tarifs", None], ["A", "1"], [None, "2"]]
    read(page, server)
    expect(cell(page, 0, 0)).to_have_attribute("colspan", "2")
    expect(cell(page, 1, 0)).to_have_attribute("rowspan", "2")
    cell(page, 2, 1).focus()
    page.keyboard.press("ArrowLeft")
    expect(cell(page, 1, 0)).to_be_focused()


# ---- the readings --------------------------------------------------------------------------------

def test_a_reading_says_its_share_and_stops(page, server, readers):
    readers.installed = {"poussee"}
    readers.hold = threading.Event()
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    page.locator('#rail button', has_text="Corriger").first.click()
    page.locator("#tool-ia-tableau").click()
    readers.hold.set()
    draw(page)
    expect(cell(page, 1, 0)).to_be_visible()
    dialog(page).get_by_role("button", name="Fermer").click()
    readers.hold = threading.Event()
    page.locator("#tool-ia-tableau").click()
    draw(page)
    expect(dialog(page).get_by_role("button", name="Arrêter")).to_be_visible()
    dialog(page).get_by_role("button", name="Arrêter").click()
    expect(dialog(page).get_by_text("Lecture arrêtée.")).to_be_visible()
    readers.hold.set()
    dialog(page).get_by_role("button", name="Relire", exact=True).click()
    expect(cell(page, 1, 0)).to_be_visible()


def test_closing_ends_the_reading(page, server, readers):
    readers.hold = threading.Event()
    opened(page, server)
    expect(dialog(page).get_by_role("button", name="Arrêter")).to_be_visible()
    foot, window = (dialog(page).locator(".ia-foot").bounding_box(), dialog(page).bounding_box())
    assert foot["y"] + foot["height"] <= window["y"] + window["height"] + 1   # whole, with no notes above
    dialog(page).get_by_role("button", name="Fermer").click()
    expect(dialog(page)).to_have_count(0)
    end = time.monotonic() + 5
    while ia.busy():
        assert time.monotonic() < end
        time.sleep(0.02)
    assert ia.state()["phase"] == "annulee"


def test_a_reading_stopped_while_its_page_is_drawn_does_not_go_on(page, server, readers, monkeypatch):
    """« Fermer » at once: the reader had not begun, there was nothing to stop yet."""
    readers.hold = threading.Event()   # a reading left alone would never end
    drawing, go, real = threading.Event(), threading.Event(), ia._picture

    def slow(*args):
        drawing.set()
        assert go.wait(20)
        return real(*args)
    monkeypatch.setattr(ia, "_picture", slow)
    opened(page, server)
    end = time.monotonic() + 10
    while not drawing.is_set():
        assert time.monotonic() < end
        page.wait_for_timeout(20)
    with page.expect_response("**/api/ia/arreter"):
        dialog(page).get_by_role("button", name="Fermer").click()
    with page.expect_response("**/api/ia/arreter"):
        go.set()
    end = time.monotonic() + 5
    while ia.busy():
        assert time.monotonic() < end
        page.wait_for_timeout(20)
    assert ia.state()["phase"] == "annulee"


def test_a_reading_stopped_before_it_began_says_so(page, server, readers, monkeypatch):
    """« Arrêter » while the search of the tables still holds the reader: the window stayed on « Lecture du tableau… »."""
    readers.hold = threading.Event()
    drawing, go, real = threading.Event(), threading.Event(), ia._picture

    def slow(*args):
        drawing.set()
        assert go.wait(20)
        return real(*args)
    monkeypatch.setattr(ia, "_picture", slow)
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    tool(page)
    end = time.monotonic() + 10
    while not drawing.is_set():   # the search is asked
        assert time.monotonic() < end
        page.wait_for_timeout(20)
    draw(page)
    dialog(page).get_by_role("button", name="Arrêter").click()
    go.set()
    expect(dialog(page).get_by_text("Lecture arrêtée.")).to_be_visible()
    assert ia.state()["phase"] == "annulee"   # the search, no reading after it


def test_a_failure_is_a_sentence_and_the_other_mode_stays_offered(page, server, readers):
    readers.fail = ia_moteur.EngineError("stopped")
    opened(page, server)
    expect(dialog(page).get_by_role("alert")).to_contain_text("La lecture s'est arrêtée avant la fin.")
    readers.fail = None
    dialog(page).get_by_role("button", name="Analyse poussée", exact=True).click()
    expect(cell(page, 2, 0)).to_contain_text("Maison")


def test_the_modes_changed_quickly_end_on_the_last_one(page, server, readers):
    readers.hold = threading.Event()
    opened(page, server)
    for name in ("Analyse poussée", "Lecture rapide", "Analyse poussée"):
        dialog(page).get_by_role("button", name=name, exact=True).click()
    readers.hold.set()
    expect(cell(page, 2, 0)).to_contain_text("Maison")
    expect(dialog(page).get_by_role("alert")).to_have_count(0)


# ---- the ways in ---------------------------------------------------------------------------------

def test_the_icon_of_a_table_opens_it_by_a_right_click(page, server, readers):
    from fixtures import e74_pdfs as F
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tag = page.locator('.page-slot[data-page="0"] > .tab-layer .tab-tag').first
    expect(tag).to_be_visible(timeout=30000)
    tag.click(button="right")
    page.locator("#sel-menu").get_by_role("menuitem", name="Relire le tableau…").click()
    expect(dialog(page)).to_be_visible()
    expect(cell(page, 1, 0)).to_be_visible()


def test_the_deep_reader_finds_the_tables_of_the_page(page, server, readers):
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    page.locator('#rail button', has_text="Corriger").first.click()
    page.locator("#tool-ia-tableau").click()
    frame = page.get_by_role("button", name="Relire le tableau 1 de la page 1")
    expect(frame).to_be_visible(timeout=30000)
    frame.click()
    expect(cell(page, 1, 0)).to_be_visible()


def test_escape_gives_up_the_choice(page, server, readers):
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    tool(page)
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    expect(page.locator("#tool-ia-tableau")).to_have_attribute("aria-pressed", "false")
    expect(page.locator(".ia-layer")).to_have_count(0)


# ---- installed or not ----------------------------------------------------------------------------

def test_a_mode_not_installed_is_offered_then_reads(page, server, readers, monkeypatch):
    readers.installed = set()
    calls = []

    def install(mode):
        calls.append(mode)
        readers.progress[mode] = {"done": 590_000_000, "total": 1_400_000_000}
    monkeypatch.setattr(ia_pieces, "start_install", install)
    opened(page, server)
    expect(dialog(page)).to_contain_text("« Lecture rapide » n'est pas installée sur ce PC.")
    expect(dialog(page)).to_contain_text("aucun document n'est envoyé")
    assert calls == []
    dialog(page).get_by_role("button", name="Installer (Analyse poussée)").click()
    expect(dialog(page)).to_contain_text("Téléchargement\xa0: 590\xa0Mo sur 1\u202f400")
    expect(dialog(page).get_by_role("button", name="Annuler l'installation (Analyse poussée)")).to_be_enabled()
    expect(dialog(page).get_by_role("button", name="Installer (Lecture rapide)")).to_be_disabled()
    readers.progress.clear()
    readers.installed.add("poussee")
    expect(cell(page, 2, 0)).to_contain_text("Maison")
    assert calls == ["poussee"]
    expect(dialog(page).get_by_role("button", name="Analyse poussée", exact=True)).to_have_attribute("aria-pressed", "true")


def test_the_card_of_the_options(page, server, readers, monkeypatch):
    readers.installed = {"rapide"}
    readers.errors = {"poussee": "network"}
    removed = []
    monkeypatch.setattr(ia, "remove", lambda mode: (removed.append(mode), readers.installed.discard(mode)))
    page.goto(server.page_url)
    ouvrir(page)
    rubrique(page, "Sécurité et mises à jour")
    card = page.locator("#ia-card")
    expect(card).to_be_visible()
    expect(card).to_contain_text("ou une page entière à rendre modifiable")
    fast, deep = card.locator('[data-mode="rapide"]'), card.locator('[data-mode="poussee"]')
    expect(fast).to_contain_text("Installée")
    expect(deep.get_by_role("alert")).to_contain_text("GitHub ne répond pas")
    expect(deep.get_by_role("button", name="Installer (Analyse poussée)")).to_be_enabled()
    page.once("dialog", lambda d: d.dismiss())
    fast.get_by_role("button", name="Désinstaller (Lecture rapide)").click()
    assert removed == []
    page.once("dialog", lambda d: d.accept())
    fast.get_by_role("button", name="Désinstaller (Lecture rapide)").click()
    expect(fast.get_by_role("button", name="Installer (Lecture rapide)")).to_be_visible()
    assert removed == ["rapide"]


def corriger(page, server):
    F33.open_pdf(page, server, scan(), "tarifs.pdf", 1)
    page.locator('#rail button', has_text="Corriger").first.click()
    return page.locator("#ia-about")


def test_the_task_says_what_the_readers_are_for_and_leads_to_the_options(page, server, readers):
    readers.installed = set()
    about = corriger(page, server)
    expect(page.get_by_role("heading", name="Tableaux scannés, lecture par IA")).to_be_visible()
    expect(about).to_contain_text("retrouve aussi les lignes et les colonnes d'un tableau scanné")
    expect(about).to_contain_text("relire une page entière, par « Rendre le texte modifiable »")
    expect(about).to_contain_text("aucun document n'est envoyé")
    for mode, words in (("rapide", "Pour un tableau net."), ("poussee", "Pour un scan difficile")):
        expect(about.locator(f'[data-mode="{mode}"]')).to_contain_text(words)
        expect(about.locator(f'[data-mode="{mode}"]')).to_contain_text("À installer")
    page.locator("#btn-options").click()   # another heading was seen last
    rubrique(page, "Apparence")
    page.keyboard.press("Escape")
    expect(page.locator("#options-dialog")).to_have_count(0)
    go = about.get_by_role("button", name="Installer dans les options…")
    go.focus()
    page.keyboard.press("Enter")
    expect(page.locator("#options-dialog").get_by_role("tab", name="Sécurité et mises à jour")).to_have_attribute("aria-selected", "true")
    expect(page.locator("#ia-card").get_by_role("button", name="Installer (Analyse poussée)")).to_be_in_viewport()
    page.keyboard.press("Escape")
    expect(page.locator("#options-dialog")).to_have_count(0)
    expect(go).to_be_focused()
    # the gear, afterwards, takes the focus back as before
    page.locator("#btn-options").click()
    page.keyboard.press("Escape")
    expect(page.locator("#btn-options")).to_be_focused()


def test_the_options_open_again_at_once_after_their_closing(page, server, readers):
    corriger(page, server)
    # in one task of the page: the event « close » of the window is not there yet
    page.evaluate("""() => { const go = document.getElementById('ia-to-options'); go.click();
        document.getElementById('options-dialog').close(); go.click(); }""")
    expect(page.locator("#options-dialog")).to_have_count(1)
    expect(page.locator("#ia-card")).to_be_in_viewport()
    page.keyboard.press("Escape")
    expect(page.locator("#options-dialog")).to_have_count(0)
    expect(page.locator("#ia-to-options")).to_be_focused()


def test_the_task_follows_an_installation(page, server, readers, monkeypatch):
    readers.installed = set()
    monkeypatch.setattr(ia_pieces, "start_install", lambda mode: readers.progress.update({mode: {"done": 1, "total": 10}}))
    about = corriger(page, server)
    fast = about.locator('[data-mode="rapide"]')
    about.get_by_role("button", name="Installer dans les options…").click()
    page.locator("#ia-card").get_by_role("button", name="Installer (Lecture rapide)").click()
    page.keyboard.press("Escape")
    expect(fast).to_contain_text("En cours…")
    readers.progress.clear()
    readers.installed.add("rapide")
    expect(fast).to_contain_text("Installée")
    expect(about.locator('[data-mode="poussee"]')).to_contain_text("À installer")
    expect(about.get_by_role("button", name="Gérer dans les options…")).to_be_visible()
    expect(page.locator("#tool-ia-tableau")).to_contain_text("Choisissez un tableau de la page")
    expect(about.get_by_text("Facultatif et gratuit.")).to_be_hidden()
    expect(about.get_by_text("L'OCR lit les mots.")).to_be_hidden()
    # removed by another window of PurePDF: read again when the task is shown again
    readers.installed.clear()
    page.locator('#rail button', has_text="Pages").first.click()
    expect(about).to_be_hidden()
    page.locator('#rail button', has_text="Corriger").first.click()
    expect(fast).to_contain_text("À installer")
    expect(about.get_by_role("button", name="Installer dans les options…")).to_be_visible()


@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_nothing_of_the_section_is_cut(page, server, readers, theme):
    page.set_viewport_size({"width": 1100, "height": 620})
    page.evaluate("t => { document.documentElement.dataset.theme = t; }", theme)
    about = corriger(page, server)
    for installed in (set(), {"rapide"}, {"rapide", "poussee"}):
        readers.installed = installed
        page.evaluate("Editor.ia.refresh().then(() => Editor.ia.refresh())")  # the first may join an older question
        expect(about.locator(".ia-in")).to_have_count(len(installed))
        cut = about.evaluate("""box => { const r = box.getBoundingClientRect();
            return [...box.querySelectorAll('*')].filter((n) => { const b = n.getBoundingClientRect();
              return b.width && (b.left < r.left || b.right > r.right || n.scrollWidth > n.clientWidth + 1 && getComputedStyle(n).display !== 'inline'); })
              .map((n) => n.className || n.tagName); }""")
        assert cut == [], installed
        about.locator("#ia-to-options").scroll_into_view_if_needed()
        expect(about.locator("#ia-to-options")).to_be_in_viewport()


def test_outside_windows_nothing_of_it_is_shown(page, server, monkeypatch):
    monkeypatch.setattr(ia_pieces, "reason", lambda: "systeme")
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready.then(() => true)")
    F33.open_pdf(page, server, scan(), "tarifs.pdf", 1)
    page.locator('#rail button', has_text="Corriger").first.click()
    expect(page.locator("#tool-ia-tableau")).to_be_hidden()
    expect(page.locator("#ia-about")).to_be_hidden()
    expect(page.get_by_text("Tableaux scannés, lecture par IA")).to_be_hidden()
    ouvrir(page)
    rubrique(page, "Sécurité et mises à jour")
    expect(page.locator("#ia-card")).to_be_hidden()


@pytest.mark.parametrize("size", [(420, 640), (760, 560), (1500, 950)])
def test_in_any_window_the_buttons_are_reachable(page, server, readers, size):
    readers.rows = [[f"L{r} C{c}" for c in range(9)] for r in range(40)]
    F33.open_pdf(page, server, scan(ruled=False), "tarifs.pdf", 1)
    tool(page)
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.get_by_role("button", name="Toute la page").click()
    expect(cell(page, 1, 0)).to_be_visible()
    for name in ("Copier", "Enregistrer en CSV", "Écrire dans le PDF", "Fermer"):
        box = dialog(page).get_by_role("button", name=name, exact=True).bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= size[0] and box["y"] + box["height"] <= size[1], name
    view = dialog(page).locator(".ia-scroll").last.bounding_box()
    assert view["height"] >= 90 and view["width"] >= 250
    assert dialog(page).evaluate("d => d.scrollWidth <= d.clientWidth")


def test_the_doubts_read_in_both_themes(page, server, readers):
    read(page, server)
    script = """() => { const s = getComputedStyle(document.querySelector('#ia-dialog td.ia-doubt'));
        return [s.color, s.backgroundColor, getComputedStyle(document.querySelector('#ia-dialog')).backgroundColor]; }"""

    def light(rgb, under):
        n = [float(v) for v in re.findall(r"[\d.]+", rgb)]
        a = n[3] if len(n) > 3 else 1
        c = [(v * a + u * (1 - a)) / 255 for v, u in zip(n, under)]
        lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    for theme in ("clair", "sombre"):
        page.evaluate("t => { document.documentElement.dataset.theme = t; }", theme)
        ink, back, window = page.evaluate(script)
        under = [float(v) for v in re.findall(r"[\d.]+", window)][:3]
        a, b = sorted((light(ink, under), light(back, under)), reverse=True)
        assert (a + 0.05) / (b + 0.05) >= 4.5, theme
