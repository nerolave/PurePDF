"""Step 06, the pending redactions in the page: points 9 to 11 of the recipe."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from app.engine import document
from fixtures import e06_pdfs
from test_e06_panneau_structure import answer_dialogs, open_case, panel, undo_key


def redact_counts() -> list[int]:
    with document.locked() as doc:
        return [len(list(p.annots(types=[pymupdf.PDF_ANNOT_REDACT]))) for p in doc]


def secret_gone() -> bool:
    with document.locked() as doc:
        return e06_pdfs.SECRET_WORD not in doc[0].get_text()


def row(page, n: int):
    return panel(page).locator(f"li[data-page='{n}']")


def test_list_page_by_page(page, ui):
    open_case(page, ui, "redactions")
    spans = panel(page).locator("li[data-page] span")
    assert [t.strip() for t in spans.all_inner_texts()] == ["Page 1\u00a0: 1 zone", "Page 2\u00a0: 1 zone"]
    for name in ("Tout appliquer", "Tout retirer"):
        expect(panel(page).get_by_role("button", name=name, exact=True)).to_be_visible()


def test_apply_refused_changes_nothing(page, ui):
    open_case(page, ui, "redactions")
    revision = page.evaluate("Editor.state.doc.revision")
    seen = answer_dialogs(page, accept=False)
    row(page, 0).get_by_role("button", name="Appliquer", exact=True).click()
    expect(row(page, 0)).to_be_visible()
    assert len(seen) == 1
    assert "sera effacé, avec les liens, champs et notes qui touchent ces zones" in seen[0] and "définitif à l'enregistrement" in seen[0]
    assert page.evaluate("Editor.state.doc.revision") == revision
    assert redact_counts() == [1, 1, 0] and not secret_gone()


def test_apply_one_page_then_ctrl_z_ctrl_y(page, ui):
    open_case(page, ui, "redactions")
    seen = answer_dialogs(page, accept=True)
    row(page, 0).get_by_role("button", name="Appliquer", exact=True).click()
    expect(page.locator(".message.success").last).to_have_text("Caviardages appliqués.")
    expect(row(page, 0)).to_have_count(0)
    expect(row(page, 1)).to_be_visible()
    assert len(seen) == 1 and redact_counts() == [0, 1, 0] and secret_gone()
    undo_key(page, "Control+z")
    expect(row(page, 0)).to_be_visible()
    assert redact_counts() == [1, 1, 0] and not secret_gone()
    undo_key(page, "Control+y")
    expect(row(page, 0)).to_have_count(0)
    assert secret_gone()


def test_apply_all(page, ui):
    open_case(page, ui, "redactions")
    seen = answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    assert "toutes les zones" in seen[0] and "définitif à l'enregistrement" in seen[0]
    assert redact_counts() == [0, 0, 0] and secret_gone()


def test_remove_keeps_the_text(page, ui):
    open_case(page, ui, "redactions")
    with document.locked() as doc:
        texts = [p.get_text() for p in doc]
    seen = answer_dialogs(page, accept=False)
    row(page, 1).get_by_role("button", name="Retirer", exact=True).click()
    assert len(seen) == 1 and redact_counts() == [1, 1, 0]
    seen.accept = True
    panel(page).get_by_role("button", name="Tout retirer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    assert redact_counts() == [0, 0, 0]
    with document.locked() as doc:
        assert [p.get_text() for p in doc] == texts
    undo_key(page, "Control+z")
    expect(row(page, 1)).to_be_visible()
    assert redact_counts() == [1, 1, 0]


def test_textedit_accepts_the_page_after_apply_all(page, ui):
    open_case(page, ui, "redactions")
    answer_dialogs(page, accept=True)
    panel(page).get_by_role("button", name="Tout appliquer").click()
    expect(panel(page)).to_contain_text("Aucun caviardage en attente.")
    tool = ui.command(page, "Corriger le texte")
    tool.click()
    with document.locked() as doc:
        r = next(pymupdf.Rect(w[:4]) for w in doc[0].get_text("words") if w[4] == "visible")
        width = doc[0].rect.width
    img = page.locator("#page-image")
    scale = img.bounding_box()["width"] / width
    img.click(position={"x": (r.x0 + r.x1) / 2 * scale, "y": (r.y0 + r.y1) / 2 * scale})
    field = page.locator("#textedit-input")
    expect(field).to_have_value("visible")
    field.fill("lisible")
    field.press("Enter")
    expect(page.locator(".message.success").last).to_have_text("Texte remplacé.")
    with document.locked() as doc:
        assert "lisible" in doc[0].get_text().split()
