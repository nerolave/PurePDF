"""Step 37, B25 (targeted ergonomics pass of tour 2): the test of B19 fails after B16 and B17.

Defect: the test of B19 let ``build_mac.pure_wheel`` download the sources of proxy-tools from
PyPI. Run after the tests of B16 and B17 (``sys.platform`` made that of a Mac while a first HTTPS
context was built), the download failed on CERTIFICATE_VERIFY_FAILED: the frozen proof could be red
by the order of its tests, and a test needed the network. Expected: the tests of B16, B17 and B19
pass together, in that order, and the test of B19 reaches no network.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def test_the_tests_of_b16_b17_and_b19_pass_together_without_network(tmp_path):
    files = [str(TESTS / n) for n in ("test_e37_b16_sur_mac_protection_refuse_tout_chemin.py",
                                      "test_e37_b17_sur_mac_enregistrer_l_image_et.py",
                                      "test_e37_b19_build_mac_py_execute_a_la.py")]
    # an outside address goes to a proxy that answers nothing: a test that downloads fails here,
    # whatever the order; the local server of the tests (127.0.0.1) is reached directly
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path), "HTTPS_PROXY": "http://127.0.0.1:9",
           "HTTP_PROXY": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost"}
    out = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *files],
                         cwd=TESTS.parent, env=env, capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stdout[-3000:]
