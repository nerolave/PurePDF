"""Step 38, B01: the question « Ouvrir » shows an address the PDF reordered by a bidirectional character.

Defect (security pass t1): liens.js wrote the address of a link, as the PDF gives it, into the
question #e38-open and into the tooltip. With ``https://\\u202Egro.elpmexe@evil.example`` the question
read « https://elpmaxe.live@exemple.org » (the user reads the site exemple.org), while « Ouvrir »
handed ``https://%E2%80%AEgro.elpmexe@evil.example`` to the browser: the site evil.example.

Category: a character that is invisible or that lays out the text, in a text the user must judge.
Rule that closes it (app/engine/liens.py): an address, or the name of another PDF, that carries a
control or format character (Unicode categories Cc and Cf: the bidirectional marks, the
characters of zero width, the byte order mark...), a line or a paragraph separator (Zl, Zp), is
refused by the engine (kind ``refused``, reason ``hidden``) with a message that says so; and the
address the engine gives the page is the very string handed to the system, so that what the
question and the tooltip show is exactly what opens.
"""

from __future__ import annotations

import sys
import unicodedata

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, liens

REVERSED = "https://‮gro.elpmexe@evil.example"
# an address with characters the system receives percent-encoded: a letter out of ASCII, a space
ENCODED = "https://exemple.org/café du coin?q=a b"
ENCODED_SENT = "https://exemple.org/caf%C3%A9%20du%20coin?q=a%20b"
HIDDEN = [chr(c) for c in range(sys.maxunicode + 1)
          if unicodedata.category(chr(c)) in ("Cc", "Cf", "Zl", "Zp")]


def _hex(text: str) -> str:
    return "<FEFF" + text.encode("utf-16-be").hex().upper() + ">"


def _pdf(path, uris, files=()):
    doc = pymupdf.open()
    doc.new_page(width=400, height=600)
    refs = []
    for uri in uris:
        x = doc.get_new_xref()
        doc.update_object(x, "<< /Type /Annot /Subtype /Link /Rect [50 400 350 500] /Border [0 0 0] "
                             f"/A << /S /URI /URI {_hex(uri)} >> >>")
        refs.append(x)
    for name in files:
        x = doc.get_new_xref()
        doc.update_object(x, "<< /Type /Annot /Subtype /Link /Rect [50 100 350 200] /Border [0 0 0] "
                             f"/A << /S /GoToR /F {_hex(name)} /D [0 /Fit] >> >>")
        refs.append(x)
    doc.xref_set_key(doc[0].xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in refs) + "]")
    doc.save(path)
    doc.close()


@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(liens, "_open_external", calls.append)
    return calls


def _centre(page, n=0):
    zone = page.locator(f'.page-slot[data-page="0"] .e38-zone[data-id="{n}"]')
    expect(zone).to_have_count(1)
    box = zone.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def test_every_hidden_character_refuses_the_address_and_the_file(tmp_path, opened):
    """Every character of the categories Cc, Cf, Zl and Zp, put in an address or in the name of
    another PDF, makes the engine refuse the link, and nothing opens."""
    assert len(HIDDEN) > 200 and "‮" in HIDDEN and "​" in HIDDEN and " " in HIDDEN
    uris = ["https://exemple.org/" + c + "x" for c in HIDDEN]
    files = ["autre" + c + ".pdf" for c in ("‮", "​", "⁦", "﻿", " ", "\x07")]
    path = tmp_path / "caches.pdf"
    _pdf(path, uris, files)
    document.open_path(str(path))
    links = liens.page_links(0)["links"]
    assert len(links) == len(uris) + len(files)
    wrong = [(repr(HIDDEN[n] if n < len(uris) else files[n - len(uris)]), l["kind"], l.get("reason"))
             for n, l in enumerate(links) if (l["kind"], l.get("reason")) != ("refused", "hidden")]
    assert not wrong, f"links not refused: {wrong[:10]} ({len(wrong)} in all)"
    # what the page shows of a refused link carries none of these characters
    assert all("uri" not in l and "file" not in l for l in links)
    rev = document.info()["revision"]
    for n in (0, uris.index("https://exemple.org/‮x")):
        with pytest.raises(document.DocumentError) as e:
            liens.open_uri({"page": 0, "link": n}, rev)
        assert e.value.code == "liens_refused_hidden"
    assert opened == []


def test_the_reversed_address_is_refused_with_a_message(page, ui, tmp_path, opened):
    path = tmp_path / "inverse.pdf"
    _pdf(path, [REVERSED])
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "inverse.pdf", 1)
    x, y = _centre(page)
    page.mouse.move(x, y)
    tip = page.locator("#e38-tip")
    expect(tip).to_be_visible()
    shown_tip = tip.text_content()
    assert not any(c in HIDDEN for c in shown_tip), repr(shown_tip)
    assert "refus" in shown_tip, shown_tip
    page.mouse.click(x, y)
    expect(page.locator("#messages .message.error").last).to_contain_text("caractère invisible")
    page.wait_for_timeout(300)
    expect(page.locator("dialog[open]")).to_have_count(0)
    assert opened == []


def test_the_question_and_the_tooltip_show_the_string_handed_to_the_system(page, ui, tmp_path, opened):
    path = tmp_path / "encodee.pdf"
    _pdf(path, [ENCODED])
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "encodee.pdf", 1)
    x, y = _centre(page)
    page.mouse.move(x, y)
    tip = page.locator("#e38-tip")
    expect(tip).to_be_visible()
    shown_tip = tip.text_content()
    page.mouse.click(x, y)
    dialog = page.get_by_role("dialog", name="Ouvrir cette adresse\u00a0?")
    expect(dialog).to_be_visible()
    shown_uri = page.locator("#e38-open-uri").text_content()
    shown_note = page.locator("#e38-open-note").text_content()
    dialog.get_by_role("button", name="Ouvrir").click()
    expect(page.locator("#messages")).to_contain_text("Adresse ouverte dans votre navigateur.")
    assert opened == [ENCODED_SENT]
    assert shown_uri == opened[0], (shown_uri, opened[0])
    assert shown_tip == opened[0], (shown_tip, opened[0])
    assert shown_note == "Ouvrir " + opened[0] + " dans votre navigateur\u00a0?", shown_note
