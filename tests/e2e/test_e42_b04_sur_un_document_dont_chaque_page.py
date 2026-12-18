"""Step 42, ergonomics pass t2: Annuler redraws every page of a document whose pages all carry a
transparency group.

Defect: Word and many PDF producers put a /Group of transparency on every page. Since B03
(``_transparent`` of ``app/engine/document.py``), Annuler and Rétablir give a new revision to every
page that names /Group, even when its content is the same in the state found again. On such a
document, Annuler a rotation of page 4 asks again every page and every thumbnail, and every
thumbnail shows blank until its rendering comes back: the behaviour before the step.

Expected (recette 42, points 5 and 8): Annuler a gesture on one page gives back to the other pages,
whose content is the same, the revision they had; they are not asked again and do not blank out.
"""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import document

_THUMBS = """() => [...document.querySelectorAll('#thumbnails .thumb')].map((t) => {
  const i = t.querySelector('img'); return i && i.complete && i.naturalWidth > 0; })"""


def _logo() -> bytes:
    """A PNG with alpha: inserted, it is an image with an /SMask, as the logo of a letterhead."""
    samples = bytearray(40 * 20 * 4)
    for x in range(5, 35):
        samples[(10 * 40 + x) * 4:(10 * 40 + x) * 4 + 4] = bytes([200, 0, 0, 128])
    return pymupdf.Pixmap(pymupdf.csRGB, 40, 20, bytes(samples), True).tobytes("png")


def _pdf(group: str) -> bytes:
    doc = pymupdf.open()
    for i in range(8):
        p = doc.new_page(width=595, height=842)
        p.insert_text((60, 90), f"Page {i + 1}", fontsize=40)
        if group:
            doc.xref_set_key(p.xref, "Group", "<</S/Transparency/CS/DeviceRGB/Type/Group>>")
        if group == "and_image":
            p.insert_image(pymupdf.Rect(60, 200, 260, 300), stream=_logo())
    data = doc.tobytes()
    doc.close()
    return data


def _page_of(url: str) -> int:
    return int(url.split("/api/document/page/")[1].split(".png")[0])


# Step 42, B04: the rule of B03 counted the /Group of a page as transparency, by prudence, and
# undo redrew such pages. The rule is narrowed since (``_TRANSPARENCY`` of document.py, proof in
# tests/test_e42_b04_ce_qui_compte_comme_transparence.py): the group of the page itself is aside,
# and a page that carries its own transparency group never counts, whatever it reaches (third
# case: what the exports of a word processor look like, a group and an image with a soft mask).
@pytest.mark.parametrize("group", ["", "alone", "and_image"],
                         ids=["control_without_group", "with_group", "with_group_and_soft_masked_image"])
def test_undo_on_pages_with_a_group_does_not_redraw_the_others(page, ui, monkeypatch, group):
    """The control without /Group and the same document with a /Group on each page behave alike."""
    ui.open_bytes(page, "groupe.pdf", _pdf(group))
    ui.wait_open(page, "groupe.pdf", 8)
    page.wait_for_function(f"() => ({_THUMBS})().every(Boolean)", timeout=20000)
    asked = []
    page.on("request", lambda r: asked.append(_page_of(r.url))
            if "/api/document/page/" in r.url and "page_rev=" in r.url else None)

    page.evaluate("Editor.api('/api/pages/rotate', {json: {pages: [3], delta: 90}}).then(() => Editor.refresh())")
    page.wait_for_function("Editor.state.doc.can_undo", timeout=10000)
    page.wait_for_function(f"() => ({_THUMBS})().every(Boolean)", timeout=20000)
    page.wait_for_timeout(300)
    # precondition: an operation on page 4 asks page 4 alone (the step works for an operation)
    assert set(asked) == {3}, asked
    revs = page.evaluate("Editor.state.doc.page_revisions")
    asked.clear()

    real = document.render_png

    def slow(*a, **k):  # a rendering of 0.4 s, as a heavy page, so that a blank can be seen
        time.sleep(0.4)
        return real(*a, **k)

    monkeypatch.setattr(document, "render_png", slow)
    n = page.evaluate("Editor.state.doc.revision")
    page.click("#btn-undo")
    page.wait_for_function("(n) => Editor.state.doc.revision !== n", arg=n, timeout=10000)
    page.wait_for_timeout(150)
    shown = page.evaluate(_THUMBS)
    # positive mark: page 4, turned back, is asked and shown again
    page.wait_for_function(f"() => ({_THUMBS})()[3]", timeout=20000)
    page.wait_for_timeout(300)
    after = page.evaluate("Editor.state.doc.page_revisions")
    assert after[3] != revs[3], (revs, after)
    others_new = [i for i in range(8) if i != 3 and after[i] != revs[i]]
    others_asked = sorted({i for i in asked if i != 3})
    others_blank = [i for i, ok in enumerate(shown) if not ok and i != 3]
    assert not others_new and not others_asked and not others_blank, (
        f"after Annuler, pages other than 4 got a new revision {others_new}, were asked again "
        f"{others_asked}, thumbnails blank 150 ms after the click {others_blank}")
