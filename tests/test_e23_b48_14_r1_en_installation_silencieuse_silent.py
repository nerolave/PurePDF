"""Step 23, B48 (step 14, R1): in a silent installation (/SILENT), the refusal of a folder with
an accent (NextButtonClick of the folder page) does not play.

packaging/EditeurPDF.iss: the refusal lived in NextButtonClick of wpSelectDir only, a page a
silent install does not show.

Expected (recipe 23, point 14): the refusal plays in /SILENT too, or the document says it.
Both are held here: PrepareToInstall, which Inno Setup calls in every mode just before the
files are copied, refuses the folder with an accent, and docs/installation.md says what a
silent install does then. The installer is never run by this test: it would write the
registry and the shortcuts of this PC.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISS = ROOT / "packaging" / "EditeurPDF.iss"


def _function(text: str, name: str) -> str:
    found = re.findall(rf"\r?\n(?:function|procedure) {name}\b.*?\r?\nend;", text, flags=re.S)
    if len(found) > 1:
        raise RuntimeError(f"{name} defined {len(found)} times")
    return found[0] if found else ""


def test_prepare_to_install_refuses_a_folder_with_an_accent_in_every_mode():
    text = ISS.read_text(encoding="utf-8-sig")
    if "function HasNonAscii" not in text:
        raise RuntimeError("HasNonAscii is gone from the .iss")
    body = _function(text, "PrepareToInstall")
    print(body)
    assert body, "no PrepareToInstall: a silent install copies into a folder with an accent"
    assert re.search(r"function PrepareToInstall\(var NeedsRestart: Boolean\): String;", body), body
    assert "HasNonAscii(WizardDirValue)" in body, body
    assert "Result := '" in body and "accent" in body, body


def test_document_says_what_a_silent_install_does_with_a_folder_with_an_accent():
    text = re.sub(r"\s+", " ", (ROOT / "docs" / "installation.md").read_text(encoding="utf-8"))
    part = text.split("### Un dossier sans accent", 1)[1].split(" ### ", 1)[0]
    assert "/SILENT" in part and "/DIR=" in part, part
