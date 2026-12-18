"""Step 37, B08 (ergonomics pass t1): ``support/version.txt`` of the kit.

Defect: written in text mode on Windows, the file ended in CRLF, and the launcher of the Mac
printed « PurePDF 1.17\\r » in its log and in the relevé. Expected: the version and one LF.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_file_of_the_kit_ends_with_lf(tmp_path):
    spec = importlib.util.spec_from_file_location("build_mac_b08", ROOT / "packaging" / "build_mac.py")
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    tessdata = tmp_path / "tessdata"
    tessdata.mkdir()
    for name in bm.build.LANGUAGE_FILES:
        (tessdata / name).write_bytes(b"x")
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    kit = tmp_path / "kit"
    bm.assemble(kit, wheels, [], tessdata)
    assert (kit / "support" / "version.txt").read_bytes() == (bm.names.app_version(ROOT) + "\n").encode()
