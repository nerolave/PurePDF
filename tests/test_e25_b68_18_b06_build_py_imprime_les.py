"""Step 25, B68 (18/B06): build.py prints the signature lines in English with a French note
in the same line.

Defect: ``_sign`` of ``packaging/build.py`` printed « signature read back: UnknownError, chain
UntrustedRoot : la chaîne finit sur une racine non approuvée ... », two languages in one line.

Expected: one language per line. The facts stay in English (convention 1, logs in English),
the note to the human goes on a line of its own, in French. Nothing is built nor signed here:
``sign.sign`` is replaced by the answer it gives on this PC.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FRENCH = re.compile(r"[àâçéèêëîïôûùüÿœ]|\b(la|le|les|une|sur|ce|est|pas|n'y)\b", re.IGNORECASE)


def _build():
    spec = importlib.util.spec_from_file_location("e25_build", ROOT / "packaging" / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("chain", ["UntrustedRoot", "", "Revoked"])
def test_every_line_of_the_signature_is_in_one_language(tmp_path, monkeypatch, capsys, chain):
    build = _build()
    exe = tmp_path / "EditeurPDF.exe"
    exe.write_bytes(b"MZ")
    found = {"subject": "CN=Editeur PDF", "signer": "ABC123", "status": "UnknownError" if chain else "Valid",
             "chain": chain}
    monkeypatch.setattr(build.sign, "sign", lambda path, thumbprint: found)
    build._sign(exe, "ABC123")
    lines = [line for line in capsys.readouterr().out.splitlines() if line]
    read_back = [line for line in lines if line.startswith("signature read back: ")]
    assert len(read_back) == 1, lines
    assert not FRENCH.search(read_back[0]), f"French in an English line: {read_back[0]!r}"
    english = ("signed by: ", "sha256 of ", "signature read back: ")
    for line in lines:
        if line.startswith(english):
            assert not FRENCH.search(line), f"French in an English line: {line!r}"
        else:
            assert FRENCH.search(line) and not re.search(r"\b(chain|signed|read back|of)\b", line), \
                f"a line that is neither English nor French alone: {line!r}"
    notes = [line for line in lines if not line.startswith(english)]
    if chain == "UntrustedRoot":
        assert len(notes) == 1 and "racine non approuvée" in notes[0], lines
    else:
        assert notes == [], lines
