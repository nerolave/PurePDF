"""Step 57, point 19 (defect B02 of step 54): « Assembler » with no file readable, while a document
is open in the window, leaves a new tab holding a blank page.

Defect: ``assemble`` of app/static/assembler.js clicked « Nouvelle page vierge » (#btn-new) for a tab
before it asked the engine anything; when no file could be assembled, the error was said in that new
tab, which stayed, holding « Sans titre.pdf ». The guide of step 54 says « Si aucun fichier ne peut
l'être, rien ne s'ouvre et le message les nomme tous. »

Expected: the message names every file left out, in the tab the human sees, and the window keeps
the one tab it had.

The tabs are driven without a real window, by the fixture of the kept test of step 54
(app.window._Engine and _Tabs, the native API answered by Python).
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e54_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences
from test_e54_b02_assembler_sans_aucun_fichier_lisible_un import NOTHING, Precondition, _wait_tabs, window_page  # noqa: F401 - fixture


def test_nothing_assembled_opens_no_tab_and_says_it_where_the_human_is(window_page, tmp_path):
    page = window_page
    made = e54_pdfs.write_set(tmp_path / "choix", {
        "courant.pdf": e54_pdfs.labelled("courant"),
        "protege.pdf": e54_pdfs.protected(),
        "notes.pdf": e54_pdfs.not_a_pdf(),
    })
    page.evaluate("(p) => Editor.tabs.openPath(p)", str(made["courant.pdf"]))
    before = _wait_tabs(page, 1)
    if not (len(before) == 1 and before[0]["path"] and before[0]["path"].endswith("courant.pdf")):
        raise Precondition(before)

    page.evaluate("(p) => { Editor.e54.assemble(p); }", [str(made["protege.pdf"]), str(made["notes.pdf"])])
    # the tab of the window was the only one: its page says it (the host page holds courant.pdf)
    said = page.locator(".message.error", has_text=NOTHING)
    expect(said).to_have_count(1, timeout=30000)
    text = said.inner_text()
    assert "protege.pdf" in text and "notes.pdf" in text, text
    tabs = page.evaluate("Editor.tabs.list()")
    assert len(tabs) == 1, f"a new tab was opened while nothing could be assembled: {tabs}"
    assert page.evaluate("Editor.state.doc && Editor.state.doc.name") == "courant.pdf"
