"""The thumbnails of a folded left pane never make « Le document ne répond plus » (2026-12-11).

Every tab but the first is an iframe of the host, its page served by a child of its own, on a
port of its own (step 34). In such a frame, with the left pane folded, the thumbnails of a
document are lazy images in a hidden pane that the browser never asks, which is right; at the top
level the browser asks them all the same. The banner of step 31 took them for late page images
(they stick out of the folded pane, inside the window) and showed « Le document ne répond plus
depuis N s. » on a document that answered: 1126 s seen, six PDF of a NAS opened at once in tabs.
An image the user cannot see is not waited for.

The frame is built here as onglets.js builds it: an iframe of the host page on a second server.
"""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect


def _pages_pdf(path, count: int = 30):
    doc = pymupdf.open()
    for i in range(count):
        doc.new_page(width=595, height=842).insert_text((72, 100), f"Page {i + 1}", fontsize=14)
    doc.save(path)
    return path


def _tab_frame(page, second):
    page.evaluate("""u => { const f = document.createElement('iframe'); f.src = u;
        f.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;border:0;z-index:50';
        document.body.appendChild(f); }""", second.page_url)
    page.wait_for_function("u => [...document.querySelectorAll('iframe')].some(f => f.src === u)", arg=second.page_url)
    frame = None
    for _ in range(100):
        frame = next((f for f in page.frames if f.url.startswith(second.url)), None)
        if frame:
            break
        page.wait_for_timeout(100)
    frame.wait_for_function("window.Editor && Editor.ready")
    return frame


def test_a_folded_pane_in_a_tab_shows_no_banner_for_its_thumbnails(page, make_server, tmp_path):
    frame = _tab_frame(page, make_server())
    frame.get_by_role("button", name="Replier le volet de gauche", exact=True).click()
    expect(frame.locator("#app-frame")).to_have_attribute("data-e38-volet", "masque")
    frame.evaluate("p => { Editor._openPath(p); }", str(_pages_pdf(tmp_path / "trente.pdf")))
    expect(frame.locator("#doc-pages")).to_have_text("30 pages", timeout=20000)
    # the thumbnails of the folded pane are there, never asked by the browser
    frame.wait_for_function("""() => [...document.querySelectorAll('#thumbnails img')]
        .some(i => i.loading === 'lazy' && !i.complete)""")
    frame.wait_for_timeout(7000)
    assert frame.evaluate("() => [...document.querySelectorAll('#thumbnails img')].some(i => !i.complete)"), \
        "the browser asked the thumbnails of the folded pane: the case is not built"
    expect(frame.locator("#stuck-banner")).to_be_hidden()
    # opened again, the pane loads the thumbnails it shows, and no banner either
    frame.get_by_role("button", name="Rouvrir le volet de gauche", exact=True).click()
    frame.wait_for_function("() => document.querySelector('#thumbnails img').complete", timeout=20000)
    expect(frame.locator("#stuck-banner")).to_be_hidden()
