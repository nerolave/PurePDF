"""Step 51, B18: since the trimming of B17, « Chercher » takes 31 s instead of 1.2 s for
1 000 occurrences on dense pages.

Defect: ``_trimmed`` (``app/engine/structure.py``) tests by ``_covered`` every character of
the page for every line of every occurrence: on pages of 60 lines of 60 characters, about
3 600 tests per zone, millions for one search.

Expected: the same order of cost as before the trimming, without changing what it
guarantees (the tests of B17 stay green): only the characters whose box can reach a zone are
examined. Measured without the clock of the machine: the number of ``_covered`` calls per
zone stays bounded by a few lines of characters, whatever the number of lines of the page.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, structure

PAGES = 17
LINES = 60


def _dense_pdf() -> tuple[bytes, int]:
    doc = pymupdf.open()
    longest = 0
    for _ in range(PAGES):
        page = doc.new_page(width=595, height=842)
        y = 40
        for i in range(LINES):
            line = f"ligne {i} du texte avec le mot ordinaire et contact{i}@exemple.test fin"
            longest = max(longest, len(line))
            page.insert_text((40, y), line, fontsize=10)
            y += 12.5
    data = doc.tobytes()
    doc.close()
    return data, longest


def test_find_examines_only_the_characters_next_to_each_zone(monkeypatch):
    data, longest = _dense_pdf()
    document.open_bytes(data, name="dense.pdf", discard=True)
    calls = 0
    covered = structure._covered

    def counted(box, zone):
        nonlocal calls
        calls += 1
        return covered(box, zone)

    monkeypatch.setattr(structure, "_covered", counted)
    found = structure.find([], "ordinaire")
    zones = sum(len(o["rects"]) for o in found["occurrences"])
    assert zones >= 1000, f"only {zones} zones found: the document does not show the defect"
    # a zone of one line can reach the line above and the line below: three lines of
    # characters at most, against the whole page (``LINES`` lines) before the fix
    bound = 3 * longest * zones
    assert calls <= bound, (
        f"{calls} calls of _covered for {zones} zones ({calls // zones} per zone), "
        f"more than {bound} (3 lines of {longest} characters per zone): every character "
        f"of the page is tested for each zone")
