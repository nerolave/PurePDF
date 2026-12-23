"""Step 93, « Retour à l'original »: what the ergonomics pass of the first turn found, one test each, by
Playwright without a real window."""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import index_biffage
from fixtures import e05_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e93_moteur import NAMES, OTHER, VALUES, chart, index_of, value
from test_e93_retour import ANSWER, _answer, _found, _open, nothing_told, tessdata  # noqa: F401 - autouse fixtures

pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


def _paste(page, text):
    area = page.get_by_label("Texte à convertir")
    area.fill(text)
    return area


def _long(tmp_path):
    with pymupdf.open(stream=chart("100001", "100002"), filetype="pdf") as one, pymupdf.open() as doc:
        for _ in range(8):
            doc.insert_pdf(one)
        return doc.tobytes()


def _announced(page):
    return page.evaluate("""() => [...document.querySelectorAll('#back [role=status], #back [role=alert], #back [aria-live=polite], #back [aria-live=assertive]')]
        .filter((e) => !e.hidden).map((e) => e.textContent).join(' ')""")


def test_escape_pressed_again_while_reading_keeps_the_window(page, tmp_path):
    index_of("Dossier Exemple")
    _open(page, tmp_path, _long(tmp_path))
    page.evaluate("Editor.retour()")
    window = page.locator("#back")
    expect(window).to_be_visible()
    expect(page.locator("#back-cancel")).to_be_disabled()          # it reads: closing is held
    try:
        for _k in range(3):
            page.keyboard.press("Escape")
            page.wait_for_timeout(60)
        still = window.is_visible()
        page.evaluate("Editor.retour()")                           # what the user does next
        page.wait_for_timeout(500)
        assert still, "the window vanished while the document is still read"
    finally:
        page.evaluate("Editor.api('/api/partage/annuler', {json: {}, quiet: true, own: true}).catch(() => {})")
        page.wait_for_timeout(4000)


def test_no_index_can_be_read_here(page):
    ident = index_of("Dossier Exemple")
    (index_biffage.folder() / f"{ident}.index").write_bytes(b"abime")
    page.evaluate("Editor.retour()")
    _paste(page, ANSWER)
    window = page.locator("#back")
    expect(page.locator("#back-indexes option", has_text="illisible")).to_have_count(1)
    expect(page.locator("#back-indexes")).to_be_disabled()
    page.wait_for_timeout(1200)
    expect(window).not_to_contain_text("Choisissez l'index", timeout=1000)


def test_a_text_too_long_is_never_said_without_a_value(page):
    ident = index_of("Dossier Exemple")
    index_of("Dossier Voisin", OTHER[1], OTHER[0])
    page.evaluate("Editor.retour()")
    _paste(page, ANSWER + " mot" * 80_000)                          # holds three values of the index
    expect(page.locator("#back-error")).to_contain_text("trop long", timeout=20_000)
    page.locator("#back-indexes").select_option(ident)
    page.wait_for_timeout(800)
    expect(page.locator("#back .none")).not_to_contain_text("Aucune valeur de cet index", timeout=1000)


def test_a_line_unticked_stays_so_when_the_text_is_completed(page):
    index_of("Dossier Exemple")
    page.evaluate("Editor.retour()")
    area = _paste(page, ANSWER)
    _found(page, 3)
    box = page.get_by_role("checkbox", name="100002")
    box.uncheck()
    expect(box).not_to_be_checked()
    area.press("Control+End")
    area.type(" Merci.")
    page.wait_for_timeout(1500)
    _found(page, 3)
    expect(page.locator("#back-ok")).to_be_enabled()
    page.locator("#back-ok").click()
    result = page.get_by_role("textbox", name="Texte converti")
    expect(result).to_have_value(re.compile("14328"))
    assert "0009-4477-12" not in result.input_value(), "the line the user had unticked was converted"


def test_what_the_reading_found_is_announced(page):
    index_of("Dossier Exemple")
    other = index_of("Dossier Voisin", OTHER[1], OTHER[0])
    page.evaluate("Editor.retour()")
    _paste(page, "Bonjour, rien à signaler.")
    page.locator("#back-indexes").select_option(other)
    expect(page.locator("#back .none")).to_contain_text("Aucune valeur de cet index")      # seen
    assert "Aucune valeur de cet index" in _announced(page), "seen, never announced"


def test_the_true_value_of_a_line_to_check_reads_as_in_the_mock_up(page):
    index_of("Dossier Exemple")
    page.evaluate("Editor.retour()")
    _paste(page, "Mme Alvane Modèle, compte 100001. Un Modèle de calcul.")
    page.locator("#back .back-tag").wait_for()
    line = page.locator("#back tr[data-row]", has=page.locator(".back-tag")).first
    assert not line.locator("input").is_checked()
    style = line.locator(".c2").evaluate("(e) => [Number(getComputedStyle(e).fontWeight), Number(getComputedStyle(e).opacity)]")
    assert style[0] >= 600 and style[1] == 1, f"mock-up: bold and black, unticked too; obtained {style}"


def test_the_box_under_the_keyboard_is_never_behind_the_header(page):
    index_of("Dossier long", [value("compte", str(500000 + 7 * k), str(100001 + k)) for k in range(60)] + VALUES[:1], NAMES)
    page.evaluate("Editor.retour()")
    _paste(page, "Mme Alvane Modèle\n" + "\n".join(f"Compte {100001 + k}" for k in range(60)))
    _found(page, 61)
    page.locator("#back tbody input").nth(40).focus()
    hidden = []
    for _k in range(20):
        page.keyboard.press("Shift+Tab")
        page.wait_for_timeout(30)
        gap = page.evaluate("""() => { const a = document.activeElement; if (a.type !== 'checkbox') return 0;
            return a.getBoundingClientRect().bottom - document.querySelector('.back-t th').getBoundingClientRect().bottom; }""")
        if gap <= 0:
            hidden.append(page.evaluate("document.activeElement.ariaLabel"))
    assert not hidden, f"{len(hidden)} of 20 boxes focused entirely behind the header"


def test_the_smallest_window_shows_at_least_one_line__found(page):
    """app/window.py lets the window go down to 640 x 480: 624 x 441 for the page."""
    page.set_viewport_size({"width": 624, "height": 441})
    index_of("Dossier Exemple")
    page.evaluate("Editor.retour()")
    _paste(page, ANSWER)
    _found(page, 3)
    expect(page.locator("#back-ok")).to_be_enabled()
    view, line = page.evaluate("""() => [document.querySelector('.back-c').getBoundingClientRect().bottom,
        document.querySelector('#back tbody tr[data-row]').getBoundingClientRect().bottom]""")
    assert line <= view, f"the first line ends at {line:.0f}, the visible part at {view:.0f}: nothing found is seen"


def test_a_picture_of_an_ai_has_a_way_in(page, tmp_path):
    """The guide says the answer may be a picture: the file is refused, and nothing says how to do."""
    index_of("Dossier Exemple")
    with pymupdf.open(stream=_answer("Compte 100001 de Mme Alvane Modèle"), filetype="pdf") as doc:
        doc[0].get_pixmap(dpi=150).save(str(tmp_path / "graphique.png"))
    page.evaluate("p => Editor._openPath(p)", str(tmp_path / "graphique.png"))
    told = page.locator(".message").first
    expect(told).to_be_visible()
    guide = (Path(__file__).resolve().parents[2] / "docs" / "guide.md").read_text("utf-8").split("### Retour à l'original d'un document biffé")[1].split("\n### ")[0]
    assert "une image ou un simple texte" in guide
    assert "Images vers PDF" in told.inner_text() or "Images vers PDF" in guide, told.inner_text()


def test_a_line_to_check_ticked_stays_so_only_while_its_text_is_there(page):
    index_of("Dossier Exemple")
    page.evaluate("Editor.retour()")
    area = _paste(page, "Mme Alvane Modèle. Un Modèle de calcul.")
    _found(page, 2)
    box = page.locator("#back tr.is-why input")
    box.check()
    area.press("Control+End")
    area.type(" Merci.")
    expect(page.locator("#back-ok")).to_be_enabled(timeout=20_000)
    expect(box).to_be_checked()                          # the text was only completed
    area.fill("Mme Alvane Modèle. Le Modèle du devis.")
    expect(page.locator("#back-ok")).to_be_enabled(timeout=20_000)
    expect(box).not_to_be_checked()                      # another text: to be checked again
