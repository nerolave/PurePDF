"""Step 57, point 21 (defect B05 of step 54): a PDF that carries only an owner password (its
restrictions: printing only, no copy) enters « Assembler » in silence.

Defect: app/engine/assembler.py opens each file as « Fusionner » does: a PDF with restrictions
and no password to open is assembled, and the new document, never protected, keeps none of its
restrictions; nothing told the human, while « Ouvrir » asks before it drops them.

Expected: the file is assembled, and a message names it and says that its restrictions are not
carried over to the new document. A file without restrictions is not named.
"""

from __future__ import annotations

import json
from urllib.parse import quote

from playwright.sync_api import expect

from fixtures import e01_pdfs, e54_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def test_restrictions_of_an_assembled_file_are_said_not_kept(make_page, server, ui, tmp_path):
    made = e54_pdfs.write_set(tmp_path / "choix", {
        "a.pdf": e54_pdfs.labelled("a"),
        "restreint.pdf": e01_pdfs.restricted_pdf(),
    })
    page = make_page(server, wait_ready=False)
    page.goto(server.page_url + "&e54assemble=" + quote(json.dumps([str(p) for p in made.values()]), safe=""))
    page.wait_for_function("window.Editor && Editor.ready && Editor.e54")
    ui.wait_open(page, "Sans titre.pdf", 2)
    expect(page.locator(".message.success").last).to_have_text(
        "Nouveau document de 2 pages assemblé à partir de 2 fichiers (non enregistré).")
    said = page.locator(".message.warning", has_text="restrictions")
    expect(said).to_have_count(1, timeout=10000)
    text = said.inner_text()
    assert "« restreint.pdf »" in text and "ne sont pas reprises" in text, text
    assert "a.pdf" not in text.replace("restreint.pdf", ""), text
