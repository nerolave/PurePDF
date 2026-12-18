"""Step 74, ergonomics: « Enregistrer pour Excel… » replaces an existing file without a question.

app/window.py (_save_types) knows no « .xlsx »: the dialog of Windows opens with « Tous les fichiers
(*.*) », which adds no extension to a name typed without one, and asks nothing about « bilan.xlsx »
when « bilan » is typed. The engine then adds « .xlsx » and writes over the file that was there.
Expected: an existing file is replaced only once the user has said so. The dialog of Windows is
replaced here by its rule: with a filter of one extension it completes the name and asks (the answer
is « Non »); with « *.* » it gives the name as typed."""

from playwright.sync_api import expect

import app.window as appwin
from fixtures import e33_pdfs as F33
from fixtures import e74_pdfs as F


def test_an_existing_excel_file_is_not_replaced_without_a_question(page, server, tmp_path):
    target = tmp_path / "bilan.xlsx"
    target.write_bytes(b"the work of the user")
    asked = []

    def dialog(suggested):
        asked.append(suggested)
        completes = not any("*.*" in kind for kind in appwin._save_types(suggested))
        return None if completes else str(tmp_path / "bilan")

    page.expose_function("dialogOfWindows", dialog)
    F33.open_pdf(page, server, F.long_table(1), "stock.pdf", 1)
    tag = page.locator(".tab-tag")
    expect(tag).to_be_visible(timeout=20000)
    page.evaluate("() => { Editor.native = true; Editor.pickSavePath = (o) => window.dialogOfWindows(o.suggested); }")
    tag.click()
    page.locator("#sel-menu").get_by_role("menuitem", name="Enregistrer pour Excel…").click()
    page.wait_for_timeout(3000)
    assert asked and asked[0].endswith(".xlsx"), asked
    assert target.read_bytes()[:20] == b"the work of the user", "bilan.xlsx was replaced without a question"
