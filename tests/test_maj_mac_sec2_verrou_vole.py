"""One exchange at a time: two launches that take over the same lock, left by a stop, never both have it."""

from __future__ import annotations

import time

from test_e37_kit import needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import Waiting, faults, in_place

# The first launch, about to erase the lock of the stopped one, is slow: the second one takes the lock
# over, begins the exchange and is held at its move of « support » until the first one has ended.
RM = r"""#!/bin/bash
if [ "${STUB_WHO:-}" = first ] && [ ! -f "$STUB_KIT/../second" ]; then
    case "$*" in *"/.echange")
        : > "$STUB_KIT/../second"
        STUB_WHO=second /bin/bash "$STUB_KIT/PurePDF.command" > "$STUB_KIT/../second.txt" 2>&1 < /dev/null &
        for i in $(/usr/bin/seq 200); do [ -f "$STUB_KIT/../held" ] && break; /usr/bin/sleep 0.1; done ;;
    esac
fi
exec /usr/bin/rm "$@"
"""
MV = r"""#!/bin/bash
if [ "${STUB_WHO:-}" = second ] && [ ! -f "$STUB_KIT/../held" ]; then
    case "$*" in *"/support "*"/precedent")
        : > "$STUB_KIT/../held"
        for i in $(/usr/bin/seq 300); do [ -f "$STUB_KIT/../go" ] && break; /usr/bin/sleep 0.1; done ;;
    esac
fi
exec /usr/bin/mv "$@"
"""


@needs_bash
def test_two_launches_that_take_over_a_stopped_exchange_do_not_both_do_it(tmp_path):
    """The Mac was cut during an exchange: its lock is left. At the next start, two launches (a double
    click made twice) both read the number of the stopped one; the slower erases the lock of the faster."""
    waiting = Waiting(tmp_path)
    kit = waiting.copy("k")
    _, _, _, tools = waiting.launch(kit, STUB_AT=5, STUB_WHAT="kill")
    assert "/support " in tools[-1] and (kit / "journaux" / ".echange").is_file(), f"precondition, stopped: {tools}"
    alone = waiting.copy("seul")
    waiting.launch(alone, STUB_AT=5, STUB_WHAT="kill")
    code, out, _, _ = waiting.launch(alone)
    assert code == 0 and in_place(alone) == NEXT and not faults(alone), f"the control, one launch: {out}"

    (waiting.stubs / "rm").write_bytes(RM.encode())
    (waiting.stubs / "mv").write_bytes(MV.encode())
    # its new version runs; ended by force here, which leaves the folder as an open window has it
    code, out, short, _ = waiting.launch(
        kit, STUB_WHO="first", STUB_EDITOR_FAILS=NEXT, STUB_CODE=137,
        STUB_PS="/bin/bash /Users/x/PurePDF/PurePDF.command")   # what ps says of a launch still there
    assert (kit.parent / "second").is_file(), "precondition: the second launch started, the lock not yet erased"
    during = in_place(kit)
    (kit.parent / "go").write_bytes(b"")
    wait_for_the_second(kit)
    nested = [name for name in ("support", "precedent") if (kit / "support" / name).is_dir()]
    assert not nested and not faults(kit), \
        f"{during} was put in place while the other launch had the lock; then {in_place(kit)}: {nested} {faults(kit)}"


def wait_for_the_second(kit) -> None:
    """Until the second launch, not a child of this process, said its end (« fin (code ») or 60 s."""
    end = time.monotonic() + 60
    log = kit.parent / "second.txt"
    while time.monotonic() < end:
        said = (kit / "journaux" / "editeur.log").read_text(encoding="utf-8", errors="replace")
        if said.count("fin (code") >= 2 or "fin (code" in log.read_text(encoding="utf-8", errors="replace"):
            return
        time.sleep(0.2)
    raise AssertionError("the second launch did not end")
