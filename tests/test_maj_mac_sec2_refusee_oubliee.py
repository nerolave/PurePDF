"""The files of the user in a version that goes are kept, also when the going back was stopped at its end."""

from __future__ import annotations

import pytest

from app import mise_a_jour_mac
from test_e37_kit import needs_bash
from test_maj_mac import NEXT, kit_zip, listed
from test_maj_mac_sec_outils import OLD, Waiting, faults, files, in_place

MINE = b"%PDF-1.7 the only copy of the user"
LATER = "99.2"


@needs_bash
@pytest.mark.parametrize("stopped", [False, True], ids=["not stopped", "stopped before the refused version goes"])
def test_a_file_put_in_the_refused_version_outlives_the_next_update(tmp_path, stopped):
    """The new version froze and was stopped by force; meanwhile a file was saved in ``support``, its working
    folder. The user chooses « Revenir »; the Mac is cut once the former version is back, before
    ``mise-a-jour`` is put aside. Nothing takes that up again: the next update erases the folder."""
    waiting = Waiting(tmp_path)

    def frozen(name):
        kit = waiting.copy(name)
        code, out, _, _ = waiting.launch(kit, STUB_EDITOR_FAILS=NEXT, STUB_CODE=137)
        assert code == 137 and in_place(kit) == NEXT, f"precondition, the new version was stopped: {out}"
        (kit / "support" / "mon contrat.pdf").write_bytes(MINE)
        return kit

    kit = frozen("k")
    if stopped:
        _, _, _, calls = waiting.launch(frozen("temoin"), STUB_ANSWER="Revenir", STUB_AT=9999, STUB_WHAT="kill")
        last = next(n for n, call in enumerate(calls, 1) if call.startswith("mv ") and call.endswith(".finie"))
        waiting.launch(kit, STUB_ANSWER="Revenir", STUB_AT=last, STUB_WHAT="kill")
    code, out, short, _ = waiting.launch(kit, STUB_ANSWER="Revenir")
    assert code == 0 and in_place(kit) == OLD and not faults(kit), f"precondition, the former version: {short} {out}"
    held = [p for p in kit.rglob("*") if p.is_file() and p.read_bytes() == MINE]
    assert held, "precondition: the file is still in the folder"

    kit_zip(tmp_path / "later.zip", LATER, listed(files(LATER)))
    mise_a_jour_mac.stage(tmp_path / "later.zip", LATER, kit)   # the next update, asked by the user
    kept = [p for p in kit.rglob("*") if p.is_file() and p.read_bytes() == MINE]
    assert kept, f"the file of the user, in {held[0].relative_to(kit).as_posix()}, was erased"
