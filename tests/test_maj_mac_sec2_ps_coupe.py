"""The lock of an exchange that is still running is not taken away, however long the path of the kit."""

from __future__ import annotations

import subprocess

import pytest

from test_e37_kit import BASH, _posix, needs_bash
from test_maj_mac_sec_outils import OLD, Waiting, in_place

# ps of macOS (adv_cmds, ps.c and print.c): the last column is cut at the width of the window, 80 columns
# in Terminal and 79 without one; « -w » makes it 132, « -ww » leaves it whole.
# (Read by the command before its first line, by BASH_ENV; its waits are shorter.)
PS = r"""
sleep() { :; }
cat() { local l; while IFS= read -r l; do printf "%s\n" "$l"; done < "$1"; }
ps() {
    local line="/bin/bash $STUB_PATH/PurePDF.command"
    case " $* " in
        *" -p "*) case "$1" in -*ww*) echo "$line" ;; *) echo "${line:0:79}" ;; esac ;;
        *) echo "$line" ;;
    esac
}
"""


@needs_bash
@pytest.mark.parametrize("folder", ["/Users/x/PurePDF", "/Users/jean.dupont/Documents/Applications perso/PurePDF-Mac_v1.49"])
def test_a_second_launch_waits_for_the_first_one_whatever_the_folder(tmp_path, folder):
    """The first launch has the lock for more than ten seconds (a slow external disk: some thousands of files
    to erase). The second one asks ps whether the number is still a launch of PurePDF."""
    waiting = Waiting(tmp_path)
    kit = waiting.copy("k")
    (tmp_path / "ps.sh").write_bytes(PS.encode())
    (kit / "journaux").mkdir()
    first = subprocess.Popen([BASH, "-c", "echo $$; read -r _"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        number = first.stdout.readline()
        (kit / "journaux" / ".echange").write_bytes(number)
        code, out, short, _ = waiting.launch(kit, STUB_PATH=folder, BASH_ENV=_posix(tmp_path / "ps.sh"))
        assert first.poll() is None, "precondition: the first launch is still there"
    finally:
        first.communicate(b"\n", timeout=20)
    lock = kit / "journaux" / ".echange"
    assert lock.is_file() and lock.read_bytes() == number and in_place(kit) == OLD, \
        f"the lock of the first launch was taken away, and a second exchange made: {in_place(kit)} {short}"
