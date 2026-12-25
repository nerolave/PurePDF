"""No file of PurePDF goes to « Fichiers gardés », nor stays at the root of a version that has it not."""

from __future__ import annotations

import shutil

from app import mise_a_jour_mac
from test_e37_kit import needs_bash
from test_maj_mac import NEXT, kit_zip, listed
from test_maj_mac_sec_outils import OLD, Waiting, faults, files, in_place

LATER = "99.2"
NEWS = "Nouveautes.txt"


@needs_bash
def test_a_file_brought_by_a_refused_version_is_not_taken_for_one_of_the_user(tmp_path):
    """99.1 brings one more file at the root (as LICENSE.txt was brought), does not start, and 1.0 comes back:
    that file stays. The next update, 99.2, brings it too, and tells the user it « ne vient pas de PurePDF »."""
    waiting = Waiting(tmp_path, extra={NEWS: b"brought by 99.1\n"})
    kit = waiting.copy("k")
    code, out, short, _ = waiting.launch(kit, STUB_EDITOR_FAILS=NEXT)
    assert code == 0 and in_place(kit) == OLD and not faults(kit), f"precondition, 1.0 is back: {short} {out}"
    left = (kit / NEWS).is_file()

    kit_zip(tmp_path / "later.zip", LATER, listed({**files(LATER), NEWS: b"brought by 99.2\n"}))
    mise_a_jour_mac.stage(tmp_path / "later.zip", LATER, tmp_path / "apart")
    shutil.move(tmp_path / "apart" / "mise-a-jour", kit / "mise-a-jour")
    code, out, short, _ = waiting.launch(kit)
    assert code == 0 and in_place(kit) == LATER, f"precondition, updated: {short} {out}"
    kept = sorted(p.name for p in kit.glob("Fichiers gard*/*"))
    assert not kept, f"files of the kit given to the user as his own: {kept} (left at the root by 99.1: {left})"
