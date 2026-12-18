"""Step 18, defect B03: where the ``.cer`` goes on the target PC.

Defect: ``docs/installation.md`` exports the public part to ``C:\\Users\\Public\\EditeurPDF.cer``
on this PC, says « Copiez-le sur le PC cible » without saying where, then gives on the target PC
``Import-Certificate -FilePath C:\\Users\\Public\\EditeurPDF.cer``. A reader who copies the file
elsewhere on the target PC (USB key, Desktop) runs the command as written and gets a file not found.

Expected: when the import command names a fixed path, the prose tells the reader to put the ``.cer``
at that path on the target PC, or to replace the path by the one where he copied it.
"""

from __future__ import annotations

import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "installation.md"


def test_the_document_says_where_the_cer_is_on_the_target_pc():
    text = DOC.read_text(encoding="utf-8")
    paths = re.findall(r"Import-Certificate -FilePath (\S+)", text)
    assert paths, "no Import-Certificate command in the document"
    path = paths[0]
    if "<" in path or "chemin" in path.lower():
        return  # a placeholder: the reader writes his own path
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    sentences = re.split(r"(?<=[.:])\s", prose)
    told = [s for s in sentences if path in s and "cible" in s]
    adapt = re.search(r"(remplacez|adaptez|changez)[^.]*chemin", prose, re.I)
    assert told or adapt, (path, "the prose never says where the .cer goes on the target PC")
