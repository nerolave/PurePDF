"""Step 14, ergonomics pass of round 1: docs/guide.md contradicts docs/installation.md about this PC.

docs/installation.md (part "Construire l'installeur", written at step 14) records that on
17 November 2026 an unsigned build on this PC ended with exit code 0, Windows letting the exe
start (the real build of the step, build_reel.txt of the developer, printed "EditeurPDF.exe
started and was stopped: Windows lets it run" and exit=0). The part "L'exécutable, pour un
autre PC" of docs/guide.md, rewritten at the same step, still states as a present fact that on
this PC Windows blocks EditeurPDF.exe and that the build stops: a reader of both documents is
told two opposite things about the same build on the same PC.

Expected: the two documents agree (either the guide dates the block like installation.md does,
or installation.md no longer records the exit code 0). The test fails while installation.md
records the exit code 0 and the guide part states the block flatly.
"""

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"

# Flat present tense claims of the guide part that the build of 17 November contradicts.
FLAT_CLAIMS = (
    "sur ce pc, windows le bloque, la construction s'arrête",
    "sur ce pc, le contrôle intelligent des applications de windows bloque editeurpdf.exe",
)


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("`", "")).lower()


def test_guide_does_not_contradict_the_exit_code_0_recorded_in_installation_md():
    guide = (DOCS / "guide.md").read_text(encoding="utf-8")
    assert "## L'exécutable, pour un autre PC" in guide
    part = _flat(guide.split("## L'exécutable, pour un autre PC", 1)[1].split("\n## ", 1)[0])
    assert len(part) > 500  # the part is read, not an empty split

    installation = _flat((DOCS / "installation.md").read_text(encoding="utf-8"))
    records_exit_0 = bool(re.search(r"17 novembre 2026, une construction non signée sur ce pc "
                                    r"a fini avec le code 0", installation))
    claims = [claim for claim in FLAT_CLAIMS if claim in part]
    print("installation.md records exit code 0 on this PC:", records_exit_0)
    print("flat claims of the guide part:", claims)
    assert not (records_exit_0 and claims), (
        "docs/installation.md says an unsigned build on this PC ended with code 0 on "
        f"17 November 2026, while docs/guide.md still states: {claims}")
