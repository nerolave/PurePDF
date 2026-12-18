"""Step 77, defect found by the security pass (tour 1): two tabs lose the option of the update.

Each tab of the window is a child process with its own server (app/window.py, ``_Tabs``), and all of
them change the same ``mise_a_jour.json``. ``change_state`` reads, changes and writes it under a
lock of the process only (``_STATE_LOCK``, a ``threading.RLock``), and ``read_state`` reads a file it
cannot open as an empty state. While one tab writes the file (« Plus tard », here ``later()``,
called again and again by a second process), the box « Rechercher les mises à jour chaque jour »
switched by the other tab (``set_auto``, the route PUT /option) does not stay as written: the file
then holds the former value, or no ``auto`` at all, which reads as « on ».

Expected (recette point 1, « Une option la coupe : plus aucun appel automatique »): the value
written by ``set_auto`` is the one the file holds afterwards, whatever another tab writes at the
same time. The time is compressed (the second process writes without pause) so that the race shows
within seconds; the control without the second process proves the reading of the check.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from app import mise_a_jour

ROOT = Path(__file__).resolve().parents[1]

OTHER_TAB = (
    "import sys, time\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "from app import mise_a_jour\n"
    "end = time.monotonic() + float(sys.argv[2])\n"
    "n = 0\n"
    "while time.monotonic() < end:\n"
    "    mise_a_jour.later()\n"
    "    n += 1\n"
    "print('writes', n)\n"
)


def on_disk():
    """The value of ``auto`` in the file, read again until the file opens (another process may
    be replacing it); ``None`` when the key is missing."""
    for _ in range(400):
        try:
            return json.loads(mise_a_jour.state_path().read_text(encoding="utf-8")).get("auto")
        except (OSError, ValueError):
            time.sleep(0.005)
    raise AssertionError("the state file could not be read for 2 s")


def switch_and_read(rounds: int) -> list:
    lost = []
    for i in range(rounds):
        want = i % 2 == 0
        mise_a_jour.set_auto(want)
        time.sleep(0.04)
        got = on_disk()
        if got is not want:
            lost.append((i, want, got))
    return lost


def test_the_option_written_by_one_tab_survives_the_writes_of_another():
    assert os.environ.get("EDITEUR_PDF_PREFERENCES"), "precondition: the preferences of the tests"
    mise_a_jour.write_state({"auto": True})
    # control: one process alone, every value written is the one read back
    assert switch_and_read(10) == [], "the check itself reads a wrong value"

    other = subprocess.Popen([sys.executable, "-c", OTHER_TAB, str(ROOT), "5"], env=dict(os.environ),
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        time.sleep(0.5)
        lost = switch_and_read(40)
    finally:
        out, _ = other.communicate(timeout=60)
    assert other.returncode == 0 and out.startswith("writes "), out
    assert int(out.split()[1]) > 0, "precondition: the other tab wrote the state"
    missing = sum(1 for _, _, got in lost if got is None)
    assert lost == [], (f"{len(lost)} of 40 values of the option written by one tab were lost while "
                        f"another tab wrote the state ({missing} times the key auto was gone, read as "
                        f"« on »): {lost[:8]}")


def test_a_reading_that_fails_is_never_taken_for_an_empty_state(monkeypatch):
    """The file exists but cannot be opened (another tab replacing it, for longer than the wait):
    nothing is written, the option stays off, and no automatic reading is due."""
    mise_a_jour.write_state({"auto": False, "ignored": "99.1"})
    before = mise_a_jour.state_path().read_bytes()
    monkeypatch.setattr(mise_a_jour, "READ_WAIT", 0.1, raising=False)
    real = Path.read_text

    def refused(self, *args, **kwargs):
        if self == mise_a_jour.state_path():
            raise PermissionError(13, "held by another tab")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", refused)
    try:
        mise_a_jour.later()
    except OSError:
        pass
    assert not mise_a_jour.auto_enabled() and not mise_a_jour.auto_due()
    monkeypatch.setattr(Path, "read_text", real)
    assert mise_a_jour.state_path().read_bytes() == before, "a state read as empty was written"


def test_an_option_missing_or_unreadable_in_an_existing_file_reads_as_off():
    for raw in (b'{"ignored": "99.1"}', b'{"auto": "non"}', b'{"auto": tru', b"[]"):
        mise_a_jour.state_path().parent.mkdir(parents=True, exist_ok=True)
        mise_a_jour.state_path().write_bytes(raw)
        assert mise_a_jour.auto_enabled() is False, raw
        assert not mise_a_jour.auto_due(), raw
        mise_a_jour.later()
        assert json.loads(mise_a_jour.state_path().read_text(encoding="utf-8"))["auto"] is False, raw
    # no file at all (first launch): on by default, and written as such at the first change
    mise_a_jour.state_path().unlink()
    assert mise_a_jour.auto_enabled() is True
    mise_a_jour.later()
    assert json.loads(mise_a_jour.state_path().read_text(encoding="utf-8"))["auto"] is True
