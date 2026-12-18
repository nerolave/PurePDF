"""Step 23, B43 (step 14, B06): same ProgId EditeurPDF.Document and same shortcut « PurePDF »
as packaging/installer.ps1: on this PC, the Inno uninstaller would erase the "Open with" of the
Python launcher.

packaging/EditeurPDF.iss [Registry] removes the key EditeurPDF.Document at the uninstall
(uninsdeletekey), the very key packaging/installer.ps1 writes ($ProgId); both write the desktop
shortcut « PurePDF ».

Expected (smallest safe change, chosen at step 23): the documents warn not to install the
installer on the PC that uses the launcher, the exe starting there since 17 November, and say
how to get the launcher back. The test also checks the shared key is still the fact described,
so that a later split of the keys tells to update the warning.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PROGID = "EditeurPDF.Document"


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def _shared_key() -> bool:
    iss = (ROOT / "packaging" / "EditeurPDF.iss").read_text(encoding="utf-8-sig")
    ps1 = (ROOT / "packaging" / "installer.ps1").read_text(encoding="utf-8-sig")
    return (f'Subkey: "Software\\Classes\\{PROGID}"' in iss and "uninsdeletekey" in iss
            and f"$ProgId = '{PROGID}'" in ps1)


def test_installation_document_warns_not_to_mix_the_installer_and_the_launcher_on_one_pc():
    if not _shared_key():
        raise RuntimeError("the installer and installer.ps1 no longer share the key: update this test")
    text = _flat((DOCS / "installation.md").read_text(encoding="utf-8"))
    assert "installer.ps1" in text, "installation.md does not name the launcher of this PC"
    found = re.search(r"[^.]*n'installez pas l'installeur[^.]*\.", text)
    assert found, "no warning against installing the installer on the PC of the launcher"
    print(found.group(0))
    assert PROGID in text and "désinstall" in text


def test_guide_warns_too_where_it_describes_the_launcher():
    if not _shared_key():
        raise RuntimeError("the installer and installer.ps1 no longer share the key: update this test")
    guide = (DOCS / "guide.md").read_text(encoding="utf-8")
    heading = "### Poser le raccourci et « Ouvrir avec »"
    if guide.count(heading) != 1:
        raise RuntimeError(heading)
    part = _flat(re.split(r"\r?\n#{2,3} ", guide.split(heading, 1)[1], maxsplit=1)[0])
    assert "n'installez pas l'installeur" in part, part
    assert "installer.ps1" in part
