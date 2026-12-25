"""No file put by the user in the folder of PurePDF is lost by an update."""

from __future__ import annotations

import pytest

from test_e37_kit import needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import Waiting, in_place

MINE = b"%PDF-1.7 the only copy of the user"


@needs_bash
@pytest.mark.parametrize("place", ["mon contrat.pdf", "Nouveautes.txt", "support/mon contrat.pdf"])
def test_a_file_of_the_user_is_still_in_the_folder_after_the_update(tmp_path, place):
    """Beside the kit (a control, kept today), under a name that the new kit brings too, and in
    ``support``, the working folder of the editor."""
    waiting = Waiting(tmp_path, extra={"Nouveautes.txt": b"brought by the new kit\n"})
    kit = waiting.copy("k")
    (kit / place).write_bytes(MINE)
    code, out, short, _ = waiting.launch(kit)
    assert code == 0 and in_place(kit) == NEXT, f"precondition, updated: {short} {out}"
    kept = [p.relative_to(kit).as_posix() for p in kit.rglob("*") if p.is_file() and p.read_bytes() == MINE]
    assert kept, f"« {place} », put by the user, is nowhere in the folder any more"
