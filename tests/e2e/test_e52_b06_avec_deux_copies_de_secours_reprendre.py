"""Step 52, defect of the validator (t2 ergonomics): with two copies of rescue, « Reprendre » of the
second throws the first one, taken a moment before, for good.

Two copies left (un.pdf, deux.pdf). « Reprendre un.pdf »: the proposal stays open, modal, on
deux.pdf, so the user cannot save un.pdf first. « Reprendre deux.pdf » then asks « Le document
courant a des modifications non enregistrées. Les abandonner et fermer le document ? », a question
about « fermer » that names no document and says nothing of the copy of rescue; accepted, un.pdf is
closed, its copy of rescue removed, its changes lost. Recipe point 3: the launch proposes each copy
left and « Reprendre » opens it; the gesture of the proposal itself must not lose the other copy
taken. Expected: the changes of un.pdf survive (a copy in secours/, or the document still open),
or at the least the question names « un.pdf » before it is dropped.
"""

from __future__ import annotations

import json

from playwright.sync_api import expect

from test_e52_copie_de_secours import Served, _copies, _document, _open_and_change, _rescue, _wait_copy


def _names(prefs) -> list[str]:
    out = []
    for cid, files in _copies(prefs).items():
        if f"{cid}.json" in files and f"{cid}.pdf" in files:
            out.append(json.loads((_rescue(prefs) / f"{cid}.json").read_text(encoding="utf-8"))["name"])
    return sorted(out)


def test_taking_the_second_copy_never_loses_the_first_taken(tmp_path, make_page, _preferences_file):
    started = []
    try:
        for name in ("un.pdf", "deux.pdf"):
            s = Served(tmp_path / f"run{len(started)}", _preferences_file)
            started.append(s)
            _open_and_change(s, _document(tmp_path, name))
            _wait_copy(_preferences_file, len(started))
            s.kill()
        third = Served(tmp_path / "run9", _preferences_file)
        started.append(third)
        page = make_page(third)
        asked = []
        page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
        dialog = page.locator("#secours-dialog")
        expect(dialog.locator(".secours-copy")).to_have_count(2)
        assert _names(_preferences_file) == ["deux.pdf", "un.pdf"]

        dialog.get_by_role("button", name="Reprendre un.pdf").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#doc-name")).to_have_text("un.pdf")
        # precondition: un.pdf taken and modified, the proposal still open on deux.pdf
        info = third.http.get("/api/document").json()
        assert info["name"] == "un.pdf" and info["modified"]
        expect(dialog.locator(".secours-copy")).to_have_count(1)
        assert page.evaluate("document.getElementById('secours-dialog').open") is True

        dialog.get_by_role("button", name="Reprendre deux.pdf").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#doc-name")).to_have_text("deux.pdf")
        page.wait_for_timeout(500)

        doc = third.http.get("/api/document").json()
        survives = "un.pdf" in _names(_preferences_file) or doc.get("name") == "un.pdf"
        named = any("un.pdf" in message for message in asked)
        assert survives or named, (
            f"« Reprendre deux.pdf » dropped un.pdf, taken from its copy a moment before: copies left "
            f"{_names(_preferences_file)}, document {doc.get('name')}, questions asked {asked}")
    finally:
        for s in started:
            s.kill()
