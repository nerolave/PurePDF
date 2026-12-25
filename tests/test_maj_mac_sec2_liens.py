"""Two links of the user with the same name, in two folders of ``support``, are both kept by an update."""

from __future__ import annotations

import os
import subprocess

import pytest

from test_e37_kit import BASH, _posix, needs_bash
from test_maj_mac import NEXT
from test_maj_mac_sec_outils import Waiting, in_place


def _bash(script: str, kit) -> str:
    env = {**os.environ, "MSYS": "winsymlinks:sys"}   # links that the bash of Git makes without any right
    out = subprocess.run([BASH, "-c", script, "_", _posix(kit)], env=env, capture_output=True, timeout=60)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return out.stdout.decode("utf-8", "replace")


@needs_bash
@pytest.mark.parametrize("second", ["autre.pdf", "contrat.pdf"], ids=["two names", "the same name"])
def test_each_link_of_the_user_is_kept(tmp_path, second):
    """Moved to « Fichiers gardés », a relative link leads nowhere: « -e » says the place is free, and the
    next one of the same name takes it."""
    waiting = Waiting(tmp_path)
    kit = waiting.copy("k")
    _bash('cd "$1" && echo A > A.pdf && echo B > B.pdf && mkdir support/un support/deux'
          f' && ln -s ../../A.pdf support/un/contrat.pdf && ln -s ../../B.pdf support/deux/{second}'
          f' && [ "$(cat support/un/contrat.pdf support/deux/{second} | tr -d "\\n")" = AB ]', kit)
    code, out, short, _ = waiting.launch(kit)
    assert code == 0 and in_place(kit) == NEXT, f"precondition, updated: {short} {out}"
    links = _bash('cd "$1" && find . -type l -exec readlink {} \\;', kit).split()
    assert sorted(links) == ["../../A.pdf", "../../B.pdf"], f"links left in the folder: {links}"
