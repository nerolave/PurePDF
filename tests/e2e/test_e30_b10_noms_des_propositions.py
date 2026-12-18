"""Step 30, B10: each proposal shows on the page the name its field will take, as docs/guide.md says.

Recette 30, point 20 and the guide (« Chaque proposition apparaît en pointillés verts avec son nom,
tiré du libellé voisin »). On the flat form of tests/fixtures/e30_pdfs.py, in both themes: each
proposal holds a visible label whose text is its name; at rest the label keeps to the width of its
proposal (the whole name in its tooltip) so no two labels cover each other and none covers another
proposal (B05 of step 29); on hover the whole name is shown.
"""

from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import expect

from fixtures import e30_pdfs

MODE = '[role=group][aria-label="Partie du formulaire"]'
PROPOSAL = "#formprep-layer .e30-prop"
GUIDE = Path(__file__).resolve().parents[2] / "docs" / "guide.md"


def _labels(page):
    return page.evaluate("""() => [...document.querySelectorAll('#formprep-layer .e30-prop')].map((b) => {
      const s = b.querySelector('.e30-pname');
      const r = s ? s.getBoundingClientRect() : null, box = b.getBoundingClientRect();
      return {name: b.dataset.name, text: s ? s.textContent : null, title: b.title,
              shown: !!s && r.width > 0 && r.height > 0 && getComputedStyle(s).visibility !== 'hidden',
              label: r && [r.left, r.top, r.right, r.bottom], box: [box.left, box.top, box.right, box.bottom]};
    })""")


def _cover(a, b):
    return min(a[2], b[2]) - max(a[0], b[0]) > 0.5 and min(a[3], b[3]) - max(a[1], b[1]) > 0.5


def test_each_proposal_shows_its_name_without_covering_a_neighbour(page, ui, tmp_path):
    if "pointillés verts avec son nom" not in GUIDE.read_text(encoding="utf-8"):
        raise RuntimeError("precondition: the guide promises the name of each proposal on the page")
    ui.open_bytes(page, "fiche.pdf", e30_pdfs.flat_form())
    ui.wait_open(page, "fiche.pdf", 1)
    ui.open_task(page, "Formulaire")
    page.locator(MODE).get_by_role("button", name="Préparer", exact=True).click()
    page.get_by_role("toolbar", name="Outils de préparation").get_by_role(
        "button", name="Détecter les champs", exact=True).click()
    expect(page.locator(PROPOSAL)).to_have_count(len(e30_pdfs.EXPECTED))
    folder = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    folder.mkdir(parents=True, exist_ok=True)
    faults = []
    for _ in range(2):
        theme = page.evaluate("document.documentElement.dataset.theme")
        labels = _labels(page)
        if sorted(x["name"] for x in labels) != sorted(n for n, *_ in e30_pdfs.EXPECTED):
            raise RuntimeError(f"precondition: the proposals of the fixture, read {labels}")
        for x in labels:
            if not x["shown"] or x["text"] != x["name"] or x["name"] not in x["title"]:
                faults.append((theme, "not shown", x))
            elif x["label"][2] - x["label"][0] > x["box"][2] - x["box"][0] + 3.5:
                faults.append((theme, "wider than its proposal at rest", x))
        labels = [x for x in labels if x["label"]]  # a proposal without label is told above
        for i, a in enumerate(labels):
            for b in labels[i + 1:]:
                if _cover(a["label"], b["label"]):
                    faults.append((theme, "labels cover each other", a["name"], b["name"]))
            for b in labels:
                if b is not a and _cover(a["label"], b["box"]):
                    faults.append((theme, "label covers a proposal", a["name"], b["name"]))
        page.screenshot(path=str(folder / f"b10-propositions-{theme}.png"))
        page.locator("#btn-theme").click()
        expect(page.locator("html")).not_to_have_attribute("data-theme", theme)
    assert faults == []
    # on hover the whole name of a small proposal is shown
    box = page.locator(PROPOSAL + '[data-name="Adhérent"]')
    box.hover()
    label = box.locator(".e30-pname")
    width = label.evaluate("(s) => s.getBoundingClientRect().width")
    full = label.evaluate("(s) => s.scrollWidth")
    if width + 0.5 < full:
        faults.append(("hover", "the whole name is not shown", width, full))
    assert faults == []
