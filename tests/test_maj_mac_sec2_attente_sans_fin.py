"""The start of PurePDF never waits for ever for the lock of the exchange (``journaux/.echange``)."""

from __future__ import annotations

import subprocess

import pytest

from test_e37_kit import BASH, _posix, needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import OLD, Waiting, faults, in_place

# 300 waits of 0.2 s is the longest wait of the command itself (another launch that holds the lock).
MOST = 330
# Read by the command before its first line (BASH_ENV): « sleep » does not wait, each turn is counted.
COUNTED = r"""
tours=0
turn() {
    tours=$((tours + 1))
    if [ "$tours" -ge MOST ]; then echo "$tours" > "$STUB_TRACE.sans-fin"; kill -9 $$; fi
}
sleep() { turn; }
cat() { local l; while IFS= read -r l; do printf "%s\n" "$l"; done < "$1"; }
""".replace("MOST", str(MOST))
# A full disk: the file of the lock is made (an entry of its folder), its few bytes are not written.
FULL_DISK = 'echo() { if [ "${1:-}" = "$$" ]; then return 1; fi; builtin echo "$@"; }\n'
RM_FAILS = 'rm() { turn; echo "rm: Operation not permitted" >&2; return 1; }\n'


def _ended_process() -> str:
    return subprocess.run([BASH, "-c", "echo $$"], capture_output=True, text=True).stdout.strip()


@needs_bash
@pytest.mark.parametrize("cause", ["none", "the disk is full", "rm fails"])
def test_a_lock_that_cannot_be_had_does_not_keep_the_editor_from_starting(tmp_path, cause):
    """An update waits, unpacked. The lock cannot be written (disk full), or the one left by a stopped
    launch cannot be erased (rm fails each time): the version in place, whole, must still start."""
    waiting = Waiting(tmp_path)
    kit = waiting.copy("k")
    assert in_place(kit) == OLD and not faults(kit), "precondition: the version in place is whole"
    (kit / "journaux").mkdir()
    if cause == "rm fails":
        (kit / "journaux" / ".echange").write_text(_ended_process() + "\n", encoding="ascii")
    before = tmp_path / "avant.sh"
    before.write_bytes((COUNTED + {"the disk is full": FULL_DISK, "rm fails": RM_FAILS}.get(cause, "")).encode())
    code, out, short, _ = waiting.launch(kit, BASH_ENV=_posix(before))
    endless = (kit.parent / "outils.txt.sans-fin").is_file()
    if cause == "none":
        assert code == 0 and short == [f"{NEXT} lancer", f"{NEXT} poser"], f"the control: {short} {out}"
    assert not endless, f"after {MOST} turns for the lock, the editor has still not started: {short}"
    assert [call for call in short if call.endswith(" lancer")], f"the editor did not start: {code}"
