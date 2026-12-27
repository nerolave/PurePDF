"""Step 09, style pass of lot A: a section title after the first one sits 4 px under the row
above it instead of 14 px.

Mock-up (src/B.html): ``.sec{margin:14px 6px 6px}`` and ``.sec:first-child{margin-top:4px}``; the
titles and the rows are siblings in ``.pb``, so only the first title of a panel gets 4 px. In
"Pages" the title "Document" starts 14 px under the row "Supprimer", in "Corriger" "PDF scanné"
14 px under "Modifier le paragraphe", in "Convertir" "Exporter ce PDF" 14 px under "Images vers
PDF".
The application wraps each section in its own ``div.sec-list``: every title is the first child of
its wrapper and gets ``margin-top:4px``; the three titles above sit 4 px under the row before
them, and everything below is 10 px higher than in the mock-up.

Expected: in Pages, Corriger and Convertir, the distance between the bottom of the row above a
section title (other than the first) and the top of that title equals the mock-up within 1 px.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

# the section of the readers of tables (step 99) came after the mock-up: same distance as the others
AFTER_THE_MOCKUP = {"Corriger": ["Tableaux scannés, lecture par IA"]}
TASKS = {"pages": "Pages", "corriger": "Corriger", "convertir": "Convertir"}

_GAPS = """(root) => {
  const top = document.querySelector(root);
  const items = Array.from(top.querySelectorAll('.sec, .cmd, .pages-all')).filter((e) => e.getClientRects().length);
  const out = [];
  items.forEach((e, i) => {
    if (e.classList.contains('sec') && i > 0) {
      out.push({title: e.textContent.trim(),
                gap: e.getBoundingClientRect().top - items[i - 1].getBoundingClientRect().bottom});
    }
  });
  return out;
}"""


def test_section_titles_keep_the_distance_of_the_mockup(page, ui, browser):
    page.set_viewport_size({"width": 1440, "height": 900})
    ui.open_bytes(page, "dossier-inscription-2026.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier-inscription-2026.pdf", 6)
    context = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
    refused = aide.guard_mockup(context)
    mock = context.new_page()
    gaps = []
    try:
        for key, name in TASKS.items():
            ui.open_task(page, name)
            got = page.evaluate(_GAPS, "#side")
            mock.goto("about:blank")
            mock.goto(aide.mockup_url("principal", "clair") + f"&mode={key}")
            mock.wait_for_function("document.documentElement.dataset.ready === '1'")
            want = mock.evaluate(_GAPS, ".pview:not([hidden])")
            want += [{"title": title, "gap": want[-1]["gap"]} for title in AFTER_THE_MOCKUP.get(name, []) if want]
            # precondition: the same section titles after the first, in the application and the mock-up
            assert want and [g["title"] for g in got] == [w["title"] for w in want], (name, got, want)
            for a, m in zip(got, want):
                if abs(a["gap"] - m["gap"]) > 1:
                    gaps.append(f"{name}, title {a['title']!r}: {a['gap']:g} px under the row above in the"
                                f" application, {m['gap']:g} px in the mock-up")
    finally:
        context.close()
    assert not refused, f"the mock-up made requests: {refused}"
    assert not gaps, f"{len(gaps)} differences with the mock-up:\n" + "\n".join(gaps)
