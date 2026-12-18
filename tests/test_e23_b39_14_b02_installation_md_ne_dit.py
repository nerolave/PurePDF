"""Step 23, B39 (step 14, B02): docs/installation.md does not say what to do when SmartScreen
warns, nor when the Smart App Control blocks without offering to go on.

Part "Un installeur non signé" only said « Passer outre est votre geste, sur le PC cible, s'il
vous est proposé »: no button named, no way out when the block offers no option.

Expected: for a user without know-how, the path of the gesture (SmartScreen: « Informations
complémentaires » then « Exécuter quand même ») and what is left to do when the block offers no
option (the installation by Python, PurePDF-Python_v<version>.zip, made for such a PC).
"""

from __future__ import annotations

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
HEADING = "### Un installeur non signé"


def _part(text: str, heading: str) -> str:
    if text.count(heading) != 1:
        raise RuntimeError(f"one heading {heading!r} expected in installation.md")
    part = text.split(heading, 1)[1]
    return re.split(r"\r?\n#{2,3} ", part, maxsplit=1)[0]


def test_unsigned_installer_part_names_the_smartscreen_buttons_and_the_way_out_of_a_block():
    part = _part((DOCS / "installation.md").read_text(encoding="utf-8"), HEADING)
    flat = re.sub(r"\s+", " ", part)
    assert "SmartScreen" in flat and "Contrôle intelligent des applications" in flat
    assert "« Informations complémentaires »" in flat, flat
    assert "« Exécuter quand même »" in flat, flat
    # A block without option: the installation by Python, the documented way for such a PC.
    assert "PurePDF-Python_v<version>.zip" in flat, flat
