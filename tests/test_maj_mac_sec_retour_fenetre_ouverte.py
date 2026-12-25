"""Nothing is exchanged while another window of the kit is open: going back is an exchange too."""

from __future__ import annotations

from test_e37_kit import _seen_by_bash, needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import OLD, Waiting, in_place


@needs_bash
def test_a_second_window_that_stops_at_once_changes_nothing_under_the_first(tmp_path):
    """The new version runs in a first window (not closed yet, so the former one is still kept). A second
    window stops on an error at once: the files of the first one, in use, must stay in place."""
    waiting = Waiting(tmp_path)

    def updated(name):   # the new version in place, started once, the former one still kept
        kit = waiting.copy(name)
        code, out, short, _ = waiting.launch(kit, STUB_EDITOR_FAILS=NEXT, STUB_CODE=137)
        assert code == 137 and in_place(kit) == NEXT and (kit / "mise-a-jour" / "precedent").is_dir(), out
        return kit

    alone = updated("seule")
    code, out, short, _ = waiting.launch(alone, STUB_EDITOR_FAILS=NEXT, STUB_CODE=3)
    assert in_place(alone) == OLD, f"precondition: with no other window, the former version comes back: {out}"

    kit = updated("deux")
    first = f"/x/python3 -s {_seen_by_bash(kit)}/support/lancer.py"
    code, out, short, _ = waiting.launch(kit, STUB_EDITOR_FAILS=NEXT, STUB_CODE=3, STUB_PS=first)
    assert f"{NEXT} lancer" in short, f"precondition: the second window started: {short} {out}"
    assert in_place(kit) == NEXT, f"the version {in_place(kit)} was put under the window still open: {short}"
