"""Step 25, B79: in a narrow window, the instruction of the pill of a tool is cut.

Defect: at 800 px, the side panel open as by default, the pill of « Cocher » goes on two rows
and its instruction shows cut (« Cliquez sur un… », 92 px of 170); at 700 px it has no width at
all. The pill of « Texte » cuts its own the same way at 800 px (220 px in 102).

Expected (rule of the pills, tour 2 of step 25): an instruction is whole or absent, never cut;
when it goes, its text stays in the tooltip of the pill. Checked at 800 and 700 px for
« Cocher » and « Texte ».
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e08_cocher_pdfs


class Precondition(Exception):
    """A step before the assertion failed: not the reported defect."""


HINT = """() => {
  const box = document.getElementById('tool-pill');
  const hint = box.querySelector(':scope > span');
  if (!hint) return null;
  const r = hint.getBoundingClientRect();
  const shown = getComputedStyle(hint).display !== 'none' && r.width > 0;
  return {text: hint.textContent, shown, sw: hint.scrollWidth, cw: hint.clientWidth, title: box.title};
}"""


@pytest.mark.parametrize("width", [800, 700])
@pytest.mark.parametrize("tool", ["Cocher", "Texte"])
def test_the_instruction_of_the_pill_is_whole_or_absent(page, ui, tool, width):
    page.set_viewport_size({"width": width, "height": 760})
    ui.open_bytes(page, "form.pdf", e08_cocher_pdfs.form_pdf())
    ui.wait_open(page, "form.pdf", 3)
    if page.locator("#side").is_hidden():
        raise Precondition("the side panel is not open, as it is by default")
    ui.command(page, tool).click()
    try:
        expect(page.locator("#tool-pill")).to_be_visible()
    except AssertionError as exc:
        raise Precondition(f"the pill of {tool} does not show: {exc}") from None
    page.wait_for_timeout(300)
    hint = page.evaluate(HINT)
    if not hint or not hint["text"]:
        raise Precondition(f"the pill of {tool} has no instruction: {hint}")

    cut = hint["shown"] and hint["sw"] > hint["cw"] + 0.5
    assert not cut, f"at {width} px the instruction of {tool} is cut: {hint}"
    if not hint["shown"]:
        assert hint["text"] in hint["title"], (
            f"at {width} px the instruction of {tool} is gone without its text in the tooltip: {hint}")
