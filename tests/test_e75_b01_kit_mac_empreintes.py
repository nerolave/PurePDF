"""Step 75, B01 (review of the diff): the build of the Mac kit wrote SHA256SUMS.txt again without
the kits of the former name that stay in ``versions/mac``.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))
import build_mac  # noqa: E402


def test_b01_the_sums_of_the_mac_kits_keep_those_of_the_former_name(tmp_path):
    kits = ["EditeurPDF-Mac_v1.30.zip", "PurePDF-Mac_v1.42.zip"]
    for name in kits:
        (tmp_path / name).write_bytes(name.encode())
    lines = build_mac.write_sums(tmp_path).read_text(encoding="utf-8").splitlines()
    assert lines == [f"{hashlib.sha256(n.encode()).hexdigest()}  {n}" for n in kits]
