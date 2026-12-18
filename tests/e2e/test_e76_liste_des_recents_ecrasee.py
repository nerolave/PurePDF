"""Step 76, ergonomics: in a small window the logo takes the height of the recent files.

With « Rouvrir les onglets de la dernière session » offered, the list keeps less than one row (a
slit of 4 to 34 px, where the same window without the logo shows one row at least), and the home
screen itself does not scroll to make up for it: no recent file can be read nor clicked whole."""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

# one whole row seen inside the list, wherever the two scrolls put it
SEEN = """() => {
  const list = document.getElementById('rc-scroll'), row = list.querySelector('.rc-open');
  row.scrollIntoView({block: 'center'});
  const box = row.getBoundingClientRect(), hole = list.getBoundingClientRect();
  return { list: list.clientHeight, row: Math.round(box.height),
           seen: Math.round(Math.min(box.bottom, hole.bottom) - Math.max(box.top, hole.top)),
           logo: Math.round(document.querySelector('.empty-logo').getBoundingClientRect().height) }; }"""
SESSION = """paths => fetch('/api/recents/session', {method: 'POST',
  headers: {'Content-Type': 'application/json',
            'X-Editor-Token': new URLSearchParams(location.hash.slice(1)).get('token')},
  body: JSON.stringify({paths})}).then((r) => r.ok)"""


@pytest.mark.parametrize("size, panel", [((800, 550), True), ((800, 520), True), ((720, 600), True),
                                         ((640, 480), False), ((800, 641), True),
                                         ((720, 641), True), ((640, 641), True),
                                         ((640, 721), True)])
def test_a_small_window_still_shows_one_recent_file_whole(page, tmp_path, size, panel):
    import pymupdf

    paths = []
    for n in range(4):
        path = tmp_path / f"facture {n:02d}.pdf"
        with pymupdf.open() as doc:
            doc.new_page()
            doc.save(path)
        paths.append(str(path))
        page.evaluate("p => Editor._openPath(p)", str(path))
        page.wait_for_function("Editor.state.doc && Editor.state.doc.name === %r" % path.name)
        page.evaluate("Editor.closeDocument()")
        page.wait_for_function("!document.getElementById('empty-state').hidden")
    page.wait_for_timeout(500)  # the host page has told its tabs, none, to the list
    assert page.evaluate(SESSION, paths[:1])  # what it tells while a file is open in a tab
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    expect(page.locator("#rc-session")).to_be_visible()
    expect(page.locator("#rc-title-recents")).to_be_visible()
    if not panel:
        page.locator(".panel-close:visible").first.click()
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.wait_for_timeout(300)  # the clear strips of the home screen are measured again
    found = page.evaluate(SEEN)
    assert found["seen"] >= found["row"] - 1, found
