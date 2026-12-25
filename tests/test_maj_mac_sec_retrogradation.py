"""An update left waiting never replaces a version more recent than it."""

from __future__ import annotations

from test_e37_kit import needs_bash
from test_maj_mac_sec_outils import OLD, Waiting, in_place


@needs_bash
def test_an_update_left_waiting_does_not_bring_an_older_version_back(tmp_path):
    """« 0.9 » was unpacked while another window was open; since then 1.0 was put in the folder by
    hand (the folder ``support`` of a kit downloaded). The next start must not put 0.9 in place."""
    waiting = Waiting(tmp_path, new="0.9")
    kit = waiting.copy("k")
    assert in_place(kit) == OLD and (kit / "mise-a-jour" / "pret").read_text().strip() == "0.9", "precondition"
    code, out, short, _ = waiting.launch(kit)
    assert code == 0 and short, f"precondition, started: {out}"
    assert in_place(kit) == OLD, f"the version {in_place(kit)} replaced the version {OLD}: {short}"
