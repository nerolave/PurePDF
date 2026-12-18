"""Defect (validator, ergonomics pass, round 1): after opening a second document, the
thumbnail and the displayed page still show the images of the previous document.

Both documents start at revision 1, so the image addresses of the new document
(/api/document/page/0.png?zoom=...&rev=1&token=...) are the same as those of the
previous one, and Chromium (WebView2 too) reuses the image it already holds for that
address. The user opens B and reads the pages of A.

Expected (recipe points 6 and 11): once B is open, its thumbnail and its displayed
page show B's own pages.
"""

from __future__ import annotations

import re

from playwright.sync_api import expect

from fixtures import e01_pdfs

_DISPLAYED = """async (sel) => {
  const img = document.querySelector(sel);
  if (!img.complete || !img.naturalWidth) await new Promise((r) => img.addEventListener('load', r, {once: true}));
  const c = document.createElement('canvas');
  c.width = img.naturalWidth; c.height = img.naturalHeight;
  c.getContext('2d').drawImage(img, 0, 0);
  return c.toDataURL();
}"""

_FRESH = """async (sel) => {
  const img = document.querySelector(sel);
  const r = await fetch(img.src + '&fresh=' + Math.random(), {cache: 'no-store'});
  const bitmap = await createImageBitmap(await r.blob());
  const c = document.createElement('canvas');
  c.width = bitmap.width; c.height = bitmap.height;
  c.getContext('2d').drawImage(bitmap, 0, 0);
  return c.toDataURL();
}"""

_THUMB = '.thumb[data-page="0"] img'
_PAGE = "#page-image"


def test_second_document_shows_its_own_images(page, ui):
    ui.open_bytes(page, "premier.pdf", e01_pdfs.multi_page_pdf())
    ui.wait_open(page, "premier.pdf", 3)
    first_thumb = page.evaluate(_DISPLAYED, _THUMB)
    first_page = page.evaluate(_DISPLAYED, _PAGE)

    ui.open_bytes(page, "second.pdf", e01_pdfs.simple_pdf("Bonjour"))
    ui.wait_open(page, "second.pdf", 1)
    expect(page.locator(".thumb")).to_have_count(1)

    # the thumbnails get their address after the page: without it the control read is a 404
    expect(page.locator(_THUMB)).to_have_attribute("src", re.compile(r"/api/document/page/0\.png"))

    # Precondition, read apart: the server renders the second document differently.
    fresh_thumb = page.evaluate(_FRESH, _THUMB)
    fresh_page = page.evaluate(_FRESH, _PAGE)
    assert fresh_thumb != first_thumb and fresh_page != first_page

    stale = []
    if page.evaluate(_DISPLAYED, _THUMB) != fresh_thumb:
        stale.append("thumbnail of page 1")
    if page.evaluate(_DISPLAYED, _PAGE) != fresh_page:
        stale.append("displayed page")
    assert not stale, f"second.pdf is open but these still show premier.pdf: {stale}"
