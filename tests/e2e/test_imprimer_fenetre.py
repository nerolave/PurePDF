"""The window « Imprimer » in the page: its choices, its preview, what the printer receives.
Printers of the test only (tests/fixtures/imprimantes.py), never one of this PC."""

from __future__ import annotations

import time

import re

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f
from fixtures import e53_pdfs as g
from fixtures import imprimantes as im


@pytest.fixture
def printers(monkeypatch):
    return im.install(monkeypatch)


@pytest.fixture
def ui(page, printers):
    page.evaluate("window.__prints = 0; window.print = () => { window.__prints += 1; }; null")
    f.open_doc(page, f.words_pdf())     # five pages
    return page


def pr(page, name):
    return page.locator("#pr-" + name)


def ask(page):
    page.keyboard.press("Control+p")
    expect(pr(page, "sheet")).to_be_visible()
    expect(pr(page, "ok")).to_be_enabled()


def preview(page, text):
    expect(pr(page, "where")).to_have_text(re.compile(text))


def done(page, printers, count=1):
    expect(page.locator("#print-dialog")).to_be_hidden()
    assert len(printers.jobs) == count and printers.jobs[-1].state == "done"
    return printers.jobs[-1]


def test_ctrl_p_then_enter_prints_the_whole_document(ui, printers):
    ask(ui)
    preview(ui, "Feuille 1 sur 5\u00a0: page 1")
    expect(pr(ui, "ok")).to_be_focused()
    expect(pr(ui, "state")).to_contain_text("Prête")
    ui.keyboard.press("Enter")
    job = done(ui, printers)
    assert len(job.pages) == 5 and job.name == im.LASER
    f.wait_message(ui, "success", "Document envoyé à l'imprimante « Laser d'essai »")
    assert ui.evaluate("window.__prints") == 0, "the window of Windows is not asked"
    outside = [u for u in ui.requests if not u.startswith(("http://127.0.0.1", "data:", "blob:"))]
    assert outside == []


def test_the_preview_goes_through_the_sheets(ui, printers):
    ask(ui)
    first = pr(ui, "image").get_attribute("src")
    pr(ui, "next").click()
    preview(ui, "Feuille 2 sur 5")
    assert pr(ui, "image").get_attribute("src") != first
    pr(ui, "slide").focus()
    ui.keyboard.press("End")
    preview(ui, "Feuille 5 sur 5")
    expect(pr(ui, "next")).to_be_disabled()


def test_a_range_of_pages_and_its_mistakes(ui, printers):
    ask(ui)
    ui.locator("#pr-scope").get_by_label("Plage de pages").fill("2-3")
    preview(ui, "Feuille 1 sur 2\u00a0: page 2")
    ui.locator("#pr-scope").get_by_label("Plage de pages").fill("9")
    expect(pr(ui, "wait")).to_have_text("Écrivez les pages à imprimer.")
    pr(ui, "ok").click()
    expect(ui.locator("#pr-scope [role=alert]")).to_contain_text("La page 9 n'existe pas")
    assert printers.jobs == []
    ui.locator("#pr-scope").get_by_label("Plage de pages").fill("4,1")
    preview(ui, "sur 2\u00a0: page 1")
    pr(ui, "ok").click()
    assert len(done(ui, printers).pages) == 2


def test_several_pages_on_a_sheet(ui, printers):
    ask(ui)
    ui.get_by_role("button", name="Multiple").click()
    preview(ui, "Feuille 1 sur 3\u00a0: pages 1, 2")
    pr(ui, "per").select_option("2x2")
    preview(ui, "Feuille 1 sur 2\u00a0: pages 1, 2, 3, 4")
    pr(ui, "per").select_option("custom")
    pr(ui, "cols").fill("5")
    pr(ui, "rows").fill("1")
    preview(ui, "Feuille 1 sur 1\u00a0: pages 1, 2, 3, 4, 5")
    pr(ui, "cols").fill("40")
    expect(pr(ui, "wait")).to_have_text("Le nombre de colonnes va de 1 à 10.")
    pr(ui, "ok").click()
    expect(pr(ui, "error")).to_have_text("Le nombre de colonnes va de 1 à 10.")
    pr(ui, "cols").fill("5")
    preview(ui, "Feuille 1 sur 1")
    ui.keyboard.press("Enter")
    assert len(done(ui, printers).pages) == 1


def test_a_booklet_on_both_faces(ui, printers):
    ask(ui)
    ui.get_by_role("button", name="Livret").click()
    preview(ui, "Feuille 1 sur 2, recto\u00a0: page 1")
    pr(ui, "next").click()
    preview(ui, "Feuille 1 sur 2, verso\u00a0: page 2")
    pr(ui, "ok").click()
    job = done(ui, printers)
    assert job.want["duplex"] == "short" and len(job.pages) == 4


def test_a_poster(ui, printers):
    ask(ui)
    ui.get_by_role("button", name="Affiche", exact=True).click()
    preview(ui, "Feuille 1 sur [1-9]")
    pr(ui, "poster-scale").fill("")
    expect(pr(ui, "wait")).to_have_text("L'échelle de l'affiche va de 1 à 1\u202f000.")


def test_what_the_driver_receives(ui, printers):
    ask(ui)
    pr(ui, "copies").fill("3")
    expect(pr(ui, "facts")).to_contain_text("15\u00a0feuilles pour 5\u00a0pages en 3\u00a0copies")
    pr(ui, "duplex").select_option("long")
    preview(ui, "Feuille 1 sur 3, recto")
    pr(ui, "gray").check()
    pr(ui, "bin").select_option("1")
    pr(ui, "paper").select_option("8")
    expect(pr(ui, "facts")).to_contain_text("A3")
    pr(ui, "ok").click()
    want = done(ui, printers).want
    assert (want["copies"], want["duplex"], want["color"], want["bin"], want["paper"]) == (3, "long", False, 1, 8)


def test_a_printer_that_prints_one_face(ui, printers):
    ask(ui)
    pr(ui, "printer").select_option(im.SIMPLE)
    expect(pr(ui, "state")).to_contain_text("recto seul")
    expect(pr(ui, "duplex")).to_be_disabled()
    expect(pr(ui, "gray")).to_be_checked()
    ui.get_by_role("button", name="Livret").click()
    expect(pr(ui, "faces")).to_have_value("front")
    expect(pr(ui, "booklet-hint")).to_contain_text("imprimez les versos")


def test_the_window_of_the_driver_changes_the_choices(ui, printers):
    printers.dialog = {"duplex": "long", "copies": 2, "paper": 8}
    ask(ui)
    pr(ui, "props").click()
    expect(pr(ui, "duplex")).to_have_value("long")
    expect(pr(ui, "copies")).to_have_value("2")
    expect(pr(ui, "paper")).to_have_value("8")
    printers.dialog = None              # « Annuler »: the choices made since stay
    pr(ui, "copies").fill("4")
    pr(ui, "props").click()
    expect(pr(ui, "props")).to_be_focused()
    expect(pr(ui, "copies")).to_have_value("4")


def test_escape_during_the_printing_gives_it_up(ui, printers):
    printers.slow = 0.6
    ask(ui)
    ui.keyboard.press("Enter")
    expect(pr(ui, "run")).to_be_visible()
    expect(pr(ui, "close")).to_have_text("Annuler")
    ui.keyboard.press("Escape")
    expect(pr(ui, "error")).to_contain_text("Impression annulée")
    expect(pr(ui, "close")).to_have_text("Fermer")
    assert printers.jobs[0].state == "aborted" and len(printers.jobs[0].pages) < 5
    printers.slow = 0
    pr(ui, "ok").click()
    done(ui, printers, 2)


def test_a_refusal_stays_in_the_window(ui, printers):
    printers.refuse = "printer_refused"
    ask(ui)
    pr(ui, "ok").click()
    expect(pr(ui, "error")).to_contain_text("L'imprimante a refusé l'impression")
    expect(ui.locator("#print-dialog")).to_be_visible()
    printers.refuse = None
    pr(ui, "ok").click()
    done(ui, printers)


def test_a_printer_in_trouble_says_so(ui, printers):
    printers.state = ["no_paper"]
    ask(ui)
    expect(pr(ui, "state")).to_contain_text("Plus de papier")


def test_a_printer_that_writes_a_file_asks_where(ui, printers, tmp_path):
    target = tmp_path / "sortie.pdf"
    ask(ui)
    pr(ui, "printer").select_option(im.FILE)
    expect(pr(ui, "state")).to_contain_text("écrit un fichier .pdf")
    expect(pr(ui, "ok")).to_be_enabled()
    pr(ui, "ok").click()
    expect(ui.locator("#save-dialog")).to_be_visible()
    ui.keyboard.press("Escape")
    expect(ui.locator("#save-dialog")).to_be_hidden()
    assert printers.jobs == []
    expect(pr(ui, "ok")).to_be_enabled()
    pr(ui, "ok").click()
    ui.locator("#save-dialog input[type=text]").fill(str(target))
    ui.keyboard.press("Enter")
    done(ui, printers)
    f.wait_message(ui, "success", "Document imprimé dans le fichier")
    assert target.read_bytes().startswith(b"%PDF") and [p.name for p in tmp_path.iterdir()] == ["sortie.pdf"]


def test_the_window_of_windows_stays_at_hand(ui, printers):
    ask(ui)
    ui.locator("#pr-scope").get_by_label("Plage de pages").fill("2,4")
    pr(ui, "system").click()
    expect(ui.locator("#print-dialog")).to_be_hidden()
    ui.wait_for_function("window.__prints === 1")
    assert printers.jobs == []


def test_what_would_surprise_is_back_to_its_default_at_the_next_opening(ui, printers):
    ask(ui)
    ui.get_by_role("button", name="Livret").click()
    pr(ui, "copies").fill("7")
    pr(ui, "reverse").check()
    pr(ui, "quality").select_option("normal")
    pr(ui, "paper").select_option("page")
    ui.keyboard.press("Escape")
    expect(ui.locator("#print-dialog")).to_be_hidden()
    ask(ui)
    preview(ui, "Feuille 1 sur 5\u00a0: page 1")
    expect(pr(ui, "copies")).to_have_value("1")
    expect(pr(ui, "reverse")).not_to_be_checked()
    expect(pr(ui, "quality")).to_have_value("normal")
    ui.keyboard.press("Enter")
    assert len(done(ui, printers).pages) == 5


def test_a_change_of_the_document_is_seen_at_the_next_opening(ui, printers):
    ask(ui)
    ui.keyboard.press("Escape")
    ui.evaluate("Editor.api('/api/pages/delete', {json: {pages: [0]}}).then(() => Editor.refresh())")
    ui.wait_for_function("Editor.state.doc.pages.length === 4")
    ask(ui)
    preview(ui, "Feuille 1 sur 4")


def test_without_a_printer_the_window_of_before(ui, printers):
    printers.names = []
    ui.keyboard.press("Control+p")
    expect(ui.locator("#print-scope-dialog")).to_be_visible()
    ui.keyboard.press("Enter")
    ui.wait_for_function("window.__prints === 1")


@pytest.mark.parametrize("size", [(1280, 820), (900, 620), (700, 560), (420, 640)])
def test_the_window_fits_in_the_page(ui, printers, size):
    ui.set_viewport_size({"width": size[0], "height": size[1]})
    ask(ui)
    for mode in ("Multiple", "Livret", "Affiche", "Taille"):
        ui.get_by_role("button", name=mode, exact=True).click()
        over = ui.evaluate("""() => {
          const d = document.querySelector('#print-dialog').getBoundingClientRect();
          const out = [];
          for (const e of document.querySelectorAll('#print-dialog :is(button, input, select, dd, p)')) {
            const r = e.getBoundingClientRect();
            if (r.width && (r.left < d.left - 1 || r.right > d.right + 1)) out.push(e.id || e.outerHTML.slice(0, 80));
          }
          if (d.bottom > innerHeight + 1 || d.right > innerWidth + 1) out.push('dialog');
          return out;
        }""")
        assert over == [], mode
    ok = pr(ui, "ok").bounding_box()
    assert ok["y"] + ok["height"] <= size[1], "« Imprimer » is always in sight"


def test_a_long_document_opens_at_once(ui, printers):
    f.open_doc(ui, g.long_pdf(300), name="long.pdf")
    ask(ui)
    preview(ui, "Feuille 1 sur 300")


@pytest.mark.parametrize("answer", ["stay", "close"])
def test_closing_during_a_printing_asks_first(ui, printers, answer):
    printers.slow = 0.4
    asked = []
    ui.on("dialog", lambda d: (asked.append(d.message), d.accept() if answer == "close" else d.dismiss()))
    ask(ui)
    pr(ui, "ok").click()
    expect(pr(ui, "run")).to_be_visible()
    # what does not answer during the printing does not look as if it did
    assert ui.locator(".pr-nav").evaluate("(n) => n.inert")
    assert float(pr(ui, "ok").evaluate("(n) => getComputedStyle(n).opacity")) < 1
    ui.evaluate("Editor.closeDocument().then(() => null)")
    assert len(asked) == 1 and "Une impression est en cours" in asked[0]
    until = time.monotonic() + 15
    while printers.jobs[0].state == "open" and time.monotonic() < until:
        ui.wait_for_timeout(50)
    expect(ui.locator("#print-dialog")).to_be_hidden()
    assert printers.jobs[0].state == ("aborted" if answer == "close" else "done")
    assert ui.evaluate("!!Editor.state.doc") == (answer == "stay")
