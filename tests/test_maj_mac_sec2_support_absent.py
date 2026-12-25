"""While ``support`` is away in ``mise-a-jour/precedent``, a start that cannot bring it back spoils nothing."""

from __future__ import annotations

import subprocess

import pytest

from test_e37_kit import BASH, _posix, needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import OLD, Waiting, faults, in_place

MINE = b"%PDF-1.7 the only copy of the user"
# mv works until the folder « support » went to « precedent », then fails each time (one launch).
MV_FAILS = r"""#!/bin/bash
[ -z "${STUB_MV_FAILS:-}" ] || [ ! -d "$STUB_KIT/mise-a-jour/precedent" ] || { echo "mv: failed" >&2; exit 1; }
exec /usr/bin/mv "$@"
"""
QUICK = r"""
sleep() { :; }
cat() { local l; while IFS= read -r l; do printf "%s\n" "$l"; done < "$1"; }
ps() { echo "/bin/bash /Users/x/Autre/PurePDF.command"; }
"""


def _away(waiting: Waiting, kit, cause: str) -> None:
    """One launch that leaves the former version, whole, in ``precedent`` and could not put it back."""
    if cause == "mv fails":
        (waiting.stubs / "mv").write_bytes(MV_FAILS.encode())
        waiting.launch(kit, STUB_MV_FAILS=1)
        return
    # stopped between the two moves; then the number in the lock is the one of a window of another kit
    _, _, _, tools = waiting.launch(kit, STUB_AT=6, STUB_WHAT="kill")
    assert tools[-1].startswith("mv ") and "/nouveau/support" in tools[-1], f"precondition: {tools[-1]}"
    assert not (kit / "support").exists() and (kit / "journaux" / ".echange").is_file(), "precondition"
    quick = waiting.base / "vite.sh"   # read before the first line of the command: the waiting is shorter
    quick.write_bytes(QUICK.encode())
    other = subprocess.Popen([BASH, "-c", "echo $$; read -r _"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        (kit / "journaux" / ".echange").write_bytes(other.stdout.readline())
        waiting.launch(kit, BASH_ENV=_posix(quick))
    finally:
        other.communicate(b"\n", timeout=20)


@needs_bash
@pytest.mark.parametrize("cause", ["mv fails", "number taken by another PurePDF"])
def test_the_former_version_and_the_files_of_the_user_outlive_a_start_without_support(tmp_path, cause):
    """The launch that finds no ``support`` goes on, makes ``support/runtime`` itself, then stops. At the
    next start, all being well again, ``precedent`` (the only whole former version, with the files of
    the user) is erased, and the empty ``support`` is what « revenir » would put back."""
    waiting = Waiting(tmp_path)

    def ready(name):
        kit = waiting.copy(name)
        (kit / "support" / "mon contrat.pdf").write_bytes(MINE)
        return kit

    kit = ready("temoin")
    code, out, _, _ = waiting.launch(kit)
    kept = [p for p in kit.rglob("*") if p.is_file() and p.read_bytes() == MINE]
    assert code == 0 and in_place(kit) == NEXT and kept, f"the control, nothing failed: {out}"

    kit = ready("k")
    _away(waiting, kit, cause)
    before = kit / "mise-a-jour" / "precedent"
    whole = before if before.is_dir() else kit / "support"
    assert (whole / "version.txt").read_text().strip() == OLD, "precondition: the former version is still there"
    assert (whole / "mon contrat.pdf").read_bytes() == MINE, "precondition: and the file of the user"

    # everything works again; the new version cannot start: the former one must come back
    code, out, short, _ = waiting.launch(kit, STUB_EDITOR_FAILS=NEXT)
    kept = [p.relative_to(kit).as_posix() for p in kit.rglob("*") if p.is_file() and p.read_bytes() == MINE]
    left = faults(kit, root=False)
    assert kept and not left, f"file of the user kept: {bool(kept)}; what lacks to the version left: {left} {short}"
