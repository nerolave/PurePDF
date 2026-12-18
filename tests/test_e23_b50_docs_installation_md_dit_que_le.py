"""Step 23, ergonomics pass of tour 1: docs/installation.md sends the recipient to a file he
was told he does not have.

The part « Un installeur non signé » (written for B39, 14/B02) ends on « Le destinataire ne
reçoit que l'installeur : donnez-lui ces deux consignes avec le fichier. » Its second
instruction, for a PC where Smart App Control blocks, says « Utilisez alors l'installation par
Python, `PurePDF-Python_v<version>.zip` »: a file the same part says the recipient does not
receive. The same document also says, at its top, that the target PC holds the installer and the
`.cer` file, and, under WebView2, the offline installer of WebView2: « ne reçoit que
l'installeur » contradicts both. A recipient blocked by Smart App Control, reading the two
instructions given with the file, is told to use a zip he has no way to find.

Expected: the part does not tell the recipient he receives only the installer while its own
instruction needs another file; it says that the zip of the Python install is to be sent too
(or asked from the sender), or it drops « ne reçoit que l'installeur ».
"""

from __future__ import annotations

import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "installation.md"


def _part(text: str, title: str) -> str:
    match = re.search(r"^### " + re.escape(title) + r"\n(.*?)(?=^#)", text, re.S | re.M)
    if not match:
        raise LookupError(f"precondition: the part « {title} » is not in {DOC}")
    return match.group(1)


def test_the_unsigned_installer_part_does_not_send_to_a_file_the_recipient_lacks():
    part = _part(DOC.read_text(encoding="utf-8"), "Un installeur non signé")
    if "PurePDF-Python_v" not in part:
        raise LookupError("precondition: the part no longer sends to the Python install")
    only = re.search(r"ne reçoit que l'installeur", part)
    told_to_send = re.search(r"(envoyez|joignez|copiez|donnez)[^.]*PurePDF-Python_v", part, re.I)
    assert not only or told_to_send, (
        "the part says the recipient receives only the installer, then tells him to use "
        "PurePDF-Python_v<version>.zip, which he does not have: " + only.group(0))
