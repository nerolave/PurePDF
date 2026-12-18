"""Step 09, style pass of lot B1: the frame of the edited block (Modifier le paragraphe) is not
the one of the mock-up: square corners, a ring of bare paper inside the frame, and a tag set
back from the frame.

Mock-up (src/document.css, state #edition, capture B-clair-edition.png), ``.blk.is-edit``:
``outline:1.5px solid var(--doc-accent);outline-offset:5px;border-radius:1px`` (the frame has
rounded corners), ``background`` and ``box-shadow:0 0 0 5px`` in the same wash (the wash reaches
the frame), and the tag ``.blk-tag`` at ``right:-6.5px`` (its right edge flush with the outer
edge of the frame).
The application (``.e07-zone``, ``.e07-tag``): ``outline-offset:2px`` without border-radius (the
corners of the frame are square), the fill stops at the box so 2 px of bare paper show between
the fill and the frame, and the right edge of the tag is 3.5 px inside the outer edge of the
frame.

Expected, at 100 % on both sides: no frame colour at the outer corner of the frame, the fill
reaches the frame, the tag ends where the frame ends (1 px of tolerance).
"""

from __future__ import annotations

import re

import test_e09_captures_aide as aide

_FRAME = """([box, tag]) => {
  const el = document.querySelector(box), label = document.querySelector(tag);
  if (!el || !label) return null;
  const cs = getComputedStyle(el), r = el.getBoundingClientRect(), t = label.getBoundingClientRect();
  const outlined = cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0;
  const inner = outlined ? parseFloat(cs.outlineOffset) : -parseFloat(cs.borderLeftWidth);
  const grow = outlined ? parseFloat(cs.outlineOffset) + parseFloat(cs.outlineWidth) : 0;
  return {x: r.x, y: r.y, w: r.width, h: r.height, inner, grow,
          color: outlined ? cs.outlineColor : cs.borderLeftColor,
          tagRight: t.right, tagBottom: t.bottom, dpr: window.devicePixelRatio};
}"""


def _on_page(page, x, y):
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842)


def _near(a, b, tolerance):
    return all(abs(x - y) <= tolerance for x, y in zip(a, b))


def _measure(target, box, tag):
    """What the eye sees of the frame: corner, ring inside the frame, end of the tag."""
    m = target.evaluate(_FRAME, [box, tag])
    assert m is not None, f"precondition: {box} and {tag} are shown"
    pix = aide.pixmap(target.screenshot())
    k = m["dpr"]
    frame = tuple(int(v) for v in re.findall(r"\d+", m["color"])[:3])
    left, top = m["x"] - m["grow"], m["y"] - m["grow"]
    cx, cy = int(left * k), int(top * k)
    corner = sum(_near(pix.pixel(cx + dx, cy + dy)[:3], frame, 40) for dx in (-1, 0, 1) for dy in (-1, 0, 1))
    mid = int((m["y"] + m["h"] / 2) * k)
    ring = pix.pixel(int((m["x"] - m["inner"] / 2) * k), mid)[:3]
    paper = pix.pixel(int((left - 8) * k), mid)[:3]
    return {
        "frame colour at the outer corner (pixels of 9)": corner,
        "bare paper between the fill and the frame": _near(ring, paper, 4),
        "tag ends before the outer edge of the frame (px)": round(m["x"] + m["w"] + m["grow"] - m["tagRight"]),
    }


def test_frame_of_the_edited_block_is_the_one_of_the_mockup(page, ui, browser, server):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    assert page.locator("#zoom-factor").inner_text().strip().startswith("100"), "precondition: zoom of 100 %"
    page.locator('.thumb[data-page="0"] .sheet').click()
    ui.command(page, "Modifier le paragraphe").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    _on_page(page, 200, 150)
    page.wait_for_selector("#panel-slot[role=toolbar]")
    page.mouse.move(1, 300)
    page.wait_for_timeout(300)
    got = _measure(page, ".e07-zone", ".e07-tag")
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    try:
        mock = context.new_page()
        mock.goto(aide.mockup_url("edition", "clair") + "&z=1")
        mock.wait_for_function("document.documentElement.dataset.ready === '1'")
        mock.mouse.move(1, 300)
        want = _measure(mock, ".blk.is-edit", ".blk.is-edit .blk-tag")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert want == {"frame colour at the outer corner (pixels of 9)": 0,
                    "bare paper between the fill and the frame": False,
                    "tag ends before the outer edge of the frame (px)": 0}, want
    gaps = [f"{name}: app {got[name]!r}, mock-up {value!r}" for name, value in want.items() if got[name] != value]
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
