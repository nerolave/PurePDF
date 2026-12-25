"""A stop between two moves must never leave a kit without ``PurePDF.command``, its only way to start."""

from __future__ import annotations

import pytest

from test_e37_kit import LAUNCH, needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import OLD, Waiting, in_place


@needs_bash
@pytest.mark.parametrize("way, extra, end", [("poser", {}, NEXT), ("revenir", {"STUB_EDITOR_FAILS": NEXT}, OLD)])
def test_a_stop_at_any_step_leaves_the_command_that_starts_the_kit(tmp_path, way, extra, end):
    """The Mac is cut (or the Terminal closed) at each call of mv, rm, mkdir... of a launch that puts
    the update in place (« poser »), then of one that also puts the former version back (« revenir »)."""
    waiting = Waiting(tmp_path)
    kit = waiting.copy("sans arret")
    code, out, _, _ = waiting.launch(kit, **extra)
    assert code == 0 and in_place(kit) == end and (kit / LAUNCH).is_file(), f"precondition, no stop: {out}"

    def trial(kit, number, call):
        code, out, _, tools = waiting.launch(kit, STUB_AT=number, STUB_WHAT="kill", **extra)
        assert code != 0 and len(tools) == number, f"precondition, stopped at {number}: {code} {out}"
        return None if (kit / LAUNCH).is_file() else f"{number}: {call}"

    lost = [step for step in waiting.each_step(trial, **extra) if step]
    assert not lost, f"stopped just before these calls, the kit has no {LAUNCH} left: {lost}"
