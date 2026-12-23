"""Step 25, B65 (11/B05): panel closed, a very long message gives a bubble taller than the window.

Defect: the bubble of a message (.toast of app/static/app.css) had no maximum height: with the
panel closed, Editor.notify('error', 'z '.repeat(50000)) drew a bubble from y = -7936 to 830 in
a window 900 px high.

Expected: a brief banner at the top of the page area (step 85), whatever the length of the
message (words or one endless word); the whole message stays in the box of the messages.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e01_pdfs
from volet_droit import toggle_panel


@pytest.mark.parametrize("text", ["z " * 50000, "z" * 100000], ids=["words", "one-word"])
def test_a_very_long_message_gives_a_brief_bubble(page, ui, text):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    toggle_panel(page)
    expect(page.locator("#side")).to_be_hidden()
    page.evaluate("(t) => Editor.notify('error', t)", text)
    bubble = page.locator(".toast.error")
    expect(bubble).to_have_count(1)
    b = bubble.bounding_box()
    stage = page.evaluate("(() => { const r = document.getElementById('stage').getBoundingClientRect();"
                          " return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; })()")
    gaps = []
    if b["height"] > 160:
        gaps.append(f"bubble {b['height']:.0f} px high")
    if b["y"] + b["height"] > stage["top"] + (stage["bottom"] - stage["top"]) * 0.5:
        gaps.append(f"bubble {b} not in the upper half of the page area {stage}")
    if b["x"] < stage["left"] - 0.5 or b["x"] + b["width"] > stage["right"] + 0.5:
        gaps.append(f"bubble {b['x']:.0f} to {b['x'] + b['width']:.0f} out of the page area {stage}")
    assert not gaps, gaps
    # the box of the messages keeps the whole message
    assert page.evaluate("document.querySelector('#messages .message.error').e11Text.length") == len(text)
