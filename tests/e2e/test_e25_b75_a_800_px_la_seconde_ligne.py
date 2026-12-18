"""Step 25, ergonomics pass of tour 1: at 800 px the commands of « Cocher » run out of their pill.

Defect: in a window of 800 x 760 (the window accepts 640 px, app/window.py min_size), the side
panel open as it opens by default, the pill of « Cocher » does not fit on one row even with its
short labels (core.js fitToolPill, B49 of step 23), so it takes its second row (class ``two``),
where the full labels come back. That second row is wider than the pill: « Écrire les marques »
and « Fermer » lie past the right edge of the pill (measured: pill 136 to 448 px, « Écrire les
marques » 418 to 545, « Fermer » 555 to 617), drawn without background over the side panel and
over its text (« Par-dessus la page, sans toucher au texte »). Same on main at 4b0af17: the tour
did not bring it, but rule 1 says the pill keeps one row under such a width.

Expected (recipe 25, rule 1; ergonomics of the pill, « une barre tronquée »): every command of
the pill lies inside the pill, at 800 px as at 1024.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e08_cocher_pdfs


class Precondition(Exception):
    """A step before the assertion failed: not the reported defect."""


def test_each_command_of_cocher_lies_inside_its_pill_at_800(page, ui):
    page.set_viewport_size({"width": 800, "height": 760})
    ui.open_bytes(page, "form.pdf", e08_cocher_pdfs.form_pdf())
    ui.wait_open(page, "form.pdf", 3)
    if page.locator("#side").is_hidden():
        raise Precondition("the side panel is not open, as it is by default")
    ui.command(page, "Cocher").click()
    group = page.get_by_role("group", name="Outil Cocher")
    try:
        expect(group).to_be_visible()
    except AssertionError as exc:
        raise Precondition(f"the pill of Cocher does not show: {exc}") from None
    page.wait_for_timeout(300)

    report = page.evaluate("""() => {
      const box = document.getElementById('tool-pill');
      const p = box.getBoundingClientRect();
      return Array.from(box.querySelectorAll('button, select')).map((b) => {
        const r = b.getBoundingClientRect();
        const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        return {name: b.getAttribute('aria-label') || b.textContent.trim(), left: Math.round(r.left),
                right: Math.round(r.right), pill: [Math.round(p.left), Math.round(p.right)],
                inside: r.left >= p.left - 0.5 && r.right <= p.right + 0.5,
                reachable: !!hit && (hit === b || b.contains(hit))};
      });
    }""")
    if len(report) < 4:
        raise Precondition(f"the pill has fewer commands than expected: {report}")
    bad = [r for r in report if not (r["inside"] and r["reachable"])]
    assert not bad, f"at 800 px, commands of Cocher lie out of their pill or under the panel: {bad}"
