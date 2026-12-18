"""Step 48, defect of the security pass (round 2): the place typed in « Mes mentions », then a click on
« Supprimer » of a mention, loses one of the two changes.

Leaving the field « Lieu » sends PUT /api/mentions/lieu (its change event), the click sends DELETE
/api/mentions/<id> at once: two calls in flight. Each route of app/routes/mentions.py reads
mentions.json, changes its copy and writes it back, without a lock, and mentions.js does not wait
for one call before the next: the last write wins. Either the place typed is lost, or the deleted
mention comes back in mentions.json (five times out of five in the probe of the pass).

Expected (recipe point 6: the mentions and the place live in mentions.json, each change kept):
both changes are in mentions.json, the place typed and the mention deleted.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from fixtures import e03_pdfs


def test_the_place_typed_then_supprimer_keeps_both_changes(page, ui, _preferences_file):
    store = _preferences_file.parent / "mentions.json"
    ui.open_bytes(page, "mentions.pdf", e03_pdfs.pages_pdf())
    ui.wait_open(page, "mentions.pdf", 3)
    ui.open_task(page, "Ajouter")
    page.locator("#mm-open").click()
    for i in range(3):
        page.locator("#mm-new").fill(f"Mention {i}")
        page.locator("#mm-new").press("Enter")
        expect(page.get_by_role("button", name=f"Supprimer la mention « Mention {i} »")).to_be_visible()
    before = json.loads(store.read_text(encoding="utf-8"))
    assert [m["text"] for m in before["mentions"]] == ["Mention 0", "Mention 1", "Mention 2"]  # the decor
    assert before["place"] == ""

    seen = []
    for i, town in enumerate(["Lyon", "Nantes", "Brest"]):
        page.locator("#mm-place").fill(town)
        page.get_by_role("button", name=f"Supprimer la mention « Mention {i} »").click()
        page.wait_for_timeout(800)  # both answers back (the drawer shows the last one, whatever it holds)
        data = json.loads(store.read_text(encoding="utf-8"))
        shown = page.get_by_role("button", name=f"Supprimer la mention « Mention {i} »").count()
        seen.append((town, data["place"], [m["text"] for m in data["mentions"]], "shown" if shown else "gone"))
    lost = [s for i, s in enumerate(seen) if s[1] != s[0] or f"Mention {i}" in s[2]]
    assert not lost, ("a change of « Mes mentions » is lost in mentions.json", lost)
