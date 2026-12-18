"""Step 75, security pass of round 1: the installer removes the shortcuts « Éditeur PDF » of the
desktop and of the Start menu by their name alone.

``[InstallDelete]`` of ``packaging/EditeurPDF.iss`` names ``{userdesktop}\\Éditeur PDF.lnk`` and
``{userprograms}\\Éditeur PDF.lnk`` with no condition, on a first install as on an upgrade: Inno Setup
deletes the file whatever program it starts. « Éditeur PDF » is an ordinary name in French: the
shortcut of the user to another program goes without a word, and PurePDF writes nothing in its
place. ``installer.ps1`` and ``desinstaller.ps1`` read the target first and leave such a shortcut.
Expected: the removal depends on a condition (``Check:``), or is done by the code of the installer.

This test reads the script; it runs no installer.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ISS = ROOT / "packaging" / "EditeurPDF.iss"
USER_FOLDERS = ("{userdesktop}", "{userprograms}")


def _entries(section: str) -> list[str]:
    text = ISS.read_text(encoding="utf-8-sig")
    body = re.search(rf"^\[{section}\]\s*$(.*?)(?=^\[\w+\]\s*$|\Z)", text, re.M | re.S)
    assert body, f"no section [{section}]"
    return [line.strip() for line in body.group(1).splitlines()
            if line.strip() and not line.lstrip().startswith(";")]


def test_the_installer_never_removes_a_shortcut_by_its_name_alone():
    deleted = _entries("InstallDelete")
    assert any("{app}" in line for line in deleted), "the section is read"  # precondition
    blind = [line for line in deleted
             if any(folder in line for folder in USER_FOLDERS) and not re.search(r";\s*Check\s*:", line)]
    assert not blind, f"removed whatever program they start: {blind}"
