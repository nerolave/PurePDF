"""Step 23, ergonomics pass of round 2: the head of docs/installation.md still says « un seul fichier ».

Defect: the fix of B50 (step 23) now tells, in « Exporter vers un autre PC », that the following
parts say when to join another file to the installer, and, in « Un installeur non signé », to join
`PurePDF-Python_v<version>.zip` to the installer. But the first paragraph of the same document
still says « L'éditeur s'exporte vers un autre PC Windows par un seul fichier, l'installeur », and
its last sentence already names a second one (the `.cer` file). The human who reads the head of
the document sends the installer alone, the very case B50 was about.

Expected: the head of docs/installation.md does not announce a single file while the document
asks to join the Python kit (and the certificate, WebView2) to the installer.
"""

from __future__ import annotations

from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "installation.md"


def test_the_head_does_not_announce_a_single_file_when_the_kit_is_joined():
    text = DOC.read_text(encoding="utf-8")
    head = text.split("\n## ", 1)[0]
    unsigned = text.split("### Un installeur non signé", 1)
    if len(unsigned) != 2 or "joignez-y `PurePDF-Python_v<version>.zip`" not in unsigned[1].split("\n## ", 1)[0]:
        raise RuntimeError("precondition: the part « Un installeur non signé » no longer joins the Python kit")
    assert "un seul fichier" not in head, (
        "the head of docs/installation.md says the editor goes to another PC « par un seul fichier », "
        "while « Un installeur non signé » asks to join PurePDF-Python_v<version>.zip: "
        + head.splitlines()[2][:160])


GUIDE = DOC.parent / "guide.md"


def test_the_guide_does_not_say_the_installer_alone_goes_to_the_other_pc():
    """The same rule in docs/guide.md: the export paragraph does not say that a single file is
    copied to the other PC, since the Python kit is joined to the installer."""
    guide = GUIDE.read_text(encoding="utf-8")
    if "PurePDF-Setup_v<version>.exe" not in guide:
        raise RuntimeError("precondition: docs/guide.md no longer names the installer")
    flat = " ".join(guide.split())
    assert "seul fichier" not in flat, (
        "docs/guide.md says a single file goes to the other PC: "
        + flat[max(0, flat.find("seul fichier") - 120):flat.find("seul fichier") + 60])
