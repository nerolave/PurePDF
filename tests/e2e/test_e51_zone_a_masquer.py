"""Step 51, points 1 to 3: « Zone à masquer » traced with the mouse, applied, saved.

The control of the recipe (``controle_negatif``): a rectangle is drawn by the mouse over the
secret word, « Tout appliquer » then « Enregistrer sous » write the file, and the file read
again by PyMuPDF holds the word nowhere. Without the tool (no mark posed) or without the
application, the word stays and the test falls.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e51_pdfs

ZONE_PILL = "Zone à masquer"


def panel(page):
    return page.locator("#panel-structure")


def open_doc(page, ui, name: str, data: bytes) -> None:
    ui.open_bytes(page, name, data)
    ui.wait_open(page, name, pymupdf.open("pdf", data).page_count)
    ui.open_task(page, "Structure")
    expect(panel(page).get_by_role("heading", name="Caviardages en attente")).to_be_visible()


def answer_dialogs(page, accept: bool = True) -> list:
    seen = []

    def handle(dialog):
        seen.append(dialog.message)
        dialog.accept() if accept else dialog.dismiss()

    page.on("dialog", handle)
    return seen


def screen_point(page, n: int, x: float, y: float) -> tuple[float, float]:
    """The point of the screen of the point (x, y) of the UNROTATED page ``n``."""
    with document.locked() as doc:
        p = doc[n]
        shown = pymupdf.Point(x, y) * p.rotation_matrix
        width = p.rect.width
    box = page.locator(f".page-slot[data-page='{n}']").bounding_box()
    s = box["width"] / width
    return box["x"] + shown.x * s, box["y"] + shown.y * s


def word_rect(n: int, word: str) -> pymupdf.Rect:
    with document.locked() as doc:
        return pymupdf.Rect(next(w for w in doc[n].get_text("words") if w[4] == word)[:4])


def drag(page, a, b) -> None:
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, steps=3)
    page.mouse.move(*b, steps=3)
    page.mouse.up()


def draw_over(page, n: int, rect: pymupdf.Rect, margin: float = 3) -> None:
    """Draw with the mouse a rectangle a little larger than ``rect`` (unrotated page n)."""
    page.locator(f".page-slot[data-page='{n}']").scroll_into_view_if_needed()
    a = screen_point(page, n, rect.x0 - margin, rect.y0 - margin)
    b = screen_point(page, n, rect.x1 + margin, rect.y1 + margin)
    drag(page, a, b)


def start_tool(page) -> None:
    panel(page).get_by_role("button", name="Zone à masquer", exact=True).click()
    expect(page.locator("#tool-pill")).to_contain_text(ZONE_PILL)


def redacts() -> list[list[pymupdf.Rect]]:
    with document.locked() as doc:
        return [[pymupdf.Rect(a.rect) for a in p.annots(types=[pymupdf.PDF_ANNOT_REDACT])] for p in doc]


def wait_marks(page, count: int) -> None:
    """The marks of the revision shown are drawn (the layer says which), and there are ``count``."""
    page.wait_for_function("() => { const l = document.querySelector('.cav-layer');"
                           " return !!Editor.state.doc && l.dataset.revision === String(Editor.state.doc.revision); }")
    expect(page.locator(".cav-mark")).to_have_count(count)


def save_as(page, path) -> None:
    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    dialog = page.get_by_role("dialog", name="Enregistrer sous")
    expect(dialog).to_be_visible()
    page.get_by_label("Chemin du fichier").fill(str(path))
    page.get_by_role("button", name="Valider").click()
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def streams_of(doc: pymupdf.Document) -> bytes:
    out = b""
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref):
            try:
                out += doc.xref_stream(xref) or b""
            except Exception:
                out += doc.xref_stream_raw(xref) or b""
    return out


def test_a_zone_traced_applied_and_saved_leaves_no_word_in_the_file(page, ui, tmp_path):
    open_doc(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    target = word_rect(0, e51_pdfs.SECRET)
    draw_over(page, 0, target)
    wait_marks(page, 1)
    marks = redacts()[0]
    assert len(marks) == 1 and marks[0].contains(target), marks
    # nothing applied yet: the word is still in the page
    with document.locked() as doc:
        assert e51_pdfs.SECRET in doc[0].get_text()
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()
    seen = answer_dialogs(page)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    assert seen
    out = tmp_path / "masque.pdf"
    save_as(page, out)
    saved = pymupdf.open(out)
    assert e51_pdfs.SECRET not in saved[0].get_text()
    assert e51_pdfs.KEPT in saved[0].get_text()
    raw = streams_of(saved)
    assert e51_pdfs.SECRET.encode() not in raw
    assert not list(saved[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))


def test_escape_abandons_the_rectangle_being_drawn(page, ui):
    open_doc(page, ui, "texte.pdf", e51_pdfs.text_page())
    start_tool(page)
    target = word_rect(0, e51_pdfs.SECRET)
    a = screen_point(page, 0, target.x0, target.y0)
    b = screen_point(page, 0, target.x1, target.y1)
    page.mouse.move(*a)
    page.mouse.down()
    page.mouse.move(*b, steps=4)
    expect(page.locator(".cav-rubber")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator(".cav-rubber")).to_have_count(0)
    page.mouse.up()
    # the tool stays for another rectangle; nothing was posed
    expect(page.locator("#tool-pill")).to_contain_text(ZONE_PILL)
    assert redacts() == [[]]
    page.keyboard.press("Escape")
    expect(page.locator("#tool-pill")).to_be_hidden()


def test_a_turned_cropped_page_gets_the_mark_where_it_was_drawn(page, ui, tmp_path):
    open_doc(page, ui, "tournee.pdf", e51_pdfs.turned_cropped())
    start_tool(page)
    target = word_rect(0, e51_pdfs.SECRET)
    draw_over(page, 0, target, margin=2)
    wait_marks(page, 1)
    mark = redacts()[0][0]
    assert mark.contains(target), (mark, target)
    assert not mark.intersects(word_rect(0, e51_pdfs.KEPT))
    # the mark drawn on the page shown covers the word on the screen
    box = page.locator(".cav-mark").bounding_box()
    a = screen_point(page, 0, target.x0, target.y0)
    b = screen_point(page, 0, target.x1, target.y1)
    for x, y in (a, b):
        assert box["x"] - 1 <= x <= box["x"] + box["width"] + 1 and box["y"] - 1 <= y <= box["y"] + box["height"] + 1
    page.keyboard.press("Escape")
    answer_dialogs(page)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    out = tmp_path / "tournee_masquee.pdf"
    save_as(page, out)
    saved = pymupdf.open(out)
    assert e51_pdfs.SECRET not in saved[0].get_text()
    assert e51_pdfs.KEPT in saved[0].get_text()
