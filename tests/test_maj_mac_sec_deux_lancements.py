"""Two launches at the same time while an update waits: one exchange, never two mixed ones."""

from __future__ import annotations

from test_e37_kit import needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import Waiting, faults, in_place


@needs_bash
def test_a_second_launch_during_the_exchange_does_not_mix_the_two_versions(tmp_path):
    """A second double click while the first launch moves the folders: at each step, the second one runs
    its first lines (the repair of a stopped exchange), then waits; the first one goes on to its end."""
    waiting = Waiting(tmp_path)

    def trial(kit, number, call):
        code, out, _, tools = waiting.launch(kit, STUB_AT=number, STUB_WHAT="beside")
        assert len(tools) >= number, f"precondition, the second launch at {number}: {out}"
        inside = sorted(p.name for p in (kit / "support").iterdir()) if (kit / "support").is_dir() else []
        (kit.parent / "outils.txt.go").write_bytes(b"")   # the second launch may end
        nested = [name for name in ("support", "precedent", "nouveau") if name in inside]
        bad = faults(kit) or nested or (in_place(kit) != NEXT)
        return (f"{number}: {call}", code, in_place(kit), faults(kit), nested) if bad else None

    mixed = [end for end in waiting.each_step(trial) if end]
    assert not mixed, f"a second launch at these steps mixes the versions: {mixed}"
