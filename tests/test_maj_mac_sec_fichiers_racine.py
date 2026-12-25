"""An update stopped while the files of the root are exchanged is finished, or undone, at the next start."""

from __future__ import annotations

import pytest

from test_e37_kit import LAUNCH, needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import Waiting, faults


@needs_bash
@pytest.mark.parametrize("way, extra", [("poser", {}), ("revenir", {"STUB_EDITOR_FAILS": NEXT})])
def test_the_next_start_after_a_stop_leaves_every_file_of_one_version(tmp_path, way, extra):
    """Stopped at each step, then started and closed normally: the files of the root are those of the
    version in ``support``, none is lost. (A stop that leaves no command at all is another test.)"""
    waiting = Waiting(tmp_path)
    kit = waiting.copy("sans arret")
    code, out, _, _ = waiting.launch(kit, **extra)
    assert code == 0 and not faults(kit), f"precondition, no stop: {faults(kit)} {out}"

    def trial(kit, number, call):
        code, out, _, tools = waiting.launch(kit, STUB_AT=number, STUB_WHAT="kill", **extra)
        assert code != 0 and len(tools) == number, f"precondition, stopped at {number}: {code} {out}"
        if not (kit / LAUNCH).is_file():
            return "no command"
        code, out, short, _ = waiting.launch(kit)
        assert code == 0 and short, f"precondition, started again after {number}: {code} {out}"
        return (f"{number} ({call.split('/')[-1]})", faults(kit)) if faults(kit) else None

    ends = waiting.each_step(trial, **extra)
    assert len([end for end in ends if end != "no command"]) > 5
    mixed = [end for end in ends if end and end != "no command"]
    assert not mixed, f"{len(mixed)} stops leave a kit of two versions for good: {mixed}"
