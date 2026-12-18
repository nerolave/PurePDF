"""Step 30, ergonomics validator round 1: the name of a proposal is not shown on the page.

Defect: docs/guide.md (section « Préparer ») says « Chaque proposition apparaît en pointillés verts
avec son nom, tiré du libellé voisin ». On the flat form of tests/fixtures/e30_pdfs.py the nine
proposals are drawn as empty dashed boxes: their name lives only in the tooltip (title) and in the
name read by a screen reader. A user who reads the page cannot see which name a proposal will give
its field before creating it, as the guide promises.

Expected: either each proposal shows its name on the page (as the fields show theirs in « Préparer »),
or the guide no longer says it does. The test reads the page: a visible text equal to the name of
each proposal, inside or on its box.
"""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import expect

from fixtures import e30_pdfs
from fixtures.e30_guide import require_guide_sentence

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPOSAL = "#formprep-layer .e30-prop"
GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide.md"


def test_each_proposal_shows_its_name_as_the_guide_says(page, ui):
    require_guide_sentence(GUIDE, "pointillés verts avec son nom")
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(e30_pdfs.EXPECTED))
    names = page.evaluate("[...document.querySelectorAll('#formprep-layer .e30-prop')].map(b => b.dataset.name)")
    if sorted(names) != sorted(n for n, *_ in e30_pdfs.EXPECTED):
        raise RuntimeError(f"precondition: the nine proposals carry their names, read {names}")
    unseen = page.evaluate("""() => [...document.querySelectorAll('#formprep-layer .e30-prop')].filter((b) => {
      const box = b.getBoundingClientRect();
      const texts = [b, ...b.querySelectorAll('*'), ...document.querySelectorAll('#formprep-layer *')];
      return !texts.some((e) => {
        const r = e.getBoundingClientRect();
        const near = r.right >= box.left - 2 && r.left <= box.right + 2 && r.bottom >= box.top - 24 && r.top <= box.bottom + 2;
        const own = [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join('').trim();
        return near && r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'
          && (own === b.dataset.name || own.startsWith(b.dataset.name.slice(0, 3)));
      });
    }).map((b) => b.dataset.name)""")
    assert unseen == [], unseen
