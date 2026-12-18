"""Step 23, B40 (step 14, B03): the "WebView2 missing" message says « installez-le » without
saying from where, on a target PC announced offline, and « L'installation continue » while it
is over.

packaging/EditeurPDF.iss, [Code] CurStepChanged (ssPostInstall), and docs/installation.md part
"WebView2 sur le PC cible".

Expected: both name the offline source (the standalone installer of the WebView2 Runtime of
Microsoft, to copy with the installer); the message no longer says the installation goes on.
Recipe 6 of step 14 holds: said in French, the install is not blocked (checked by
tests/test_e14_installeur.py).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ISS = ROOT / "packaging" / "EditeurPDF.iss"
DOCS = ROOT / "docs"


def _message() -> str:
    text = ISS.read_text(encoding="utf-8-sig")
    found = re.findall(r"procedure CurStepChanged\(.*?\r?\nend;", text, flags=re.S)
    if len(found) != 1:
        raise RuntimeError(f"one procedure CurStepChanged expected, found {len(found)}")
    if "ssPostInstall" not in found[0] or "HasWebView2" not in found[0]:
        raise RuntimeError(found[0])
    # The Pascal strings joined: 'a' + 'b' and doubled quotes.
    parts = re.findall(r"'((?:[^']|'')*)'", found[0])
    return "".join(parts).replace("''", "'")


def _doc_part() -> str:
    text = (DOCS / "installation.md").read_text(encoding="utf-8")
    heading = "### WebView2 sur le PC cible"
    if text.count(heading) != 1:
        raise RuntimeError(heading)
    return re.sub(r"\s+", " ", re.split(r"\r?\n#{2,3} ", text.split(heading, 1)[1], maxsplit=1)[0])


def test_message_names_the_offline_source_and_no_longer_says_the_install_goes_on():
    message = _message()
    print(message)
    assert "L'installation continue" not in message
    assert "programme d'installation autonome" in message, message
    assert "WebView2 Runtime" in message


def test_document_names_the_offline_source_to_copy_with_the_installer():
    part = _doc_part()
    assert "programme d'installation autonome" in part, part
    assert "avec l'installeur" in part, part
