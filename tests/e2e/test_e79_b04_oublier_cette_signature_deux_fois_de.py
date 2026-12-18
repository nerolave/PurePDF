"""Step 79, B04: a slow second click on « Oublier cette signature » forgot the next signature, which had taken
the place of the first under the same button, without a word. Expected with several signatures kept: each
« Oublier » asks first and names the signature; refused, nothing is forgotten. One signature alone is
forgotten at once, as before.
"""

from __future__ import annotations

import base64

import pymupdf
from playwright.sync_api import expect

from fixtures import e03_pdfs


def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))  # a transparent background, as a drawn signature has
    pix.set_rect(pymupdf.IRect(10, 5, 40, 15), (shade, 30, 90, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def test_each_forgetting_names_the_signature_and_asks(page, ui):
    for shade, name in ((10, "Moi"), (20, "Pro")):
        page.evaluate("(json) => Editor.api('/api/signature-gardee', {json})",
                      {"kind": "draw", "width": 100, "height": 50, "png": _url(shade), "name": name})
    asked, answers = [], [False, True, False]

    def answer(d):
        asked.append(d.message)
        d.accept() if answers[len(asked) - 1] else d.dismiss()

    page.on("dialog", answer)
    ui.open_bytes(page, "contrat.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "contrat.pdf", 3)
    ui.command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    forget = dialog.get_by_role("button", name="Oublier cette signature")
    expect(dialog.get_by_role("radio")).to_have_count(2)
    forget.click()
    assert len(asked) == 1  # asked before anything is sent
    expect(dialog.get_by_role("radio")).to_have_count(2)  # « Annuler » of the question: nothing forgotten
    forget.click()
    expect(dialog.get_by_role("radio")).to_have_count(1)
    forget.click()  # the slow second click: the next one is named and asked about too
    expect(dialog.get_by_role("radio")).to_have_count(1)
    end = "\u00a0? Ses fichiers sont supprimés de ce PC."
    assert asked == ["Oublier la signature « Pro »" + end, "Oublier la signature « Pro »" + end,
                     "Oublier la signature « Moi »" + end]
    assert [s["name"] for s in page.evaluate("Editor.api('/api/signature-gardee/liste')")["signatures"]] == ["Moi"]
