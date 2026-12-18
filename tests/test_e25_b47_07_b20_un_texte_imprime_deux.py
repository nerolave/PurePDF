"""Defect B47 of step 25 (07/B20): a text printed twice at the same place (fake bold) is
read with doubled letters in the zone of the tool Texte.

« Contrat de location signe » printed twice on the same baseline, the second print 0,
0.3 or 0.6 pt to the right (the fake bold of some programs), was analysed as
« CCoonnttrraatt ddee llooccaattiioonn ssiiggnnee »: ``_lines`` merged the two prints
letter by letter. Validating the zone without retyping wrote the doubled text.

Expected: the two prints of one letter at the same place read as one letter, so the
zone shows the text once, and validating it as it is writes it once, both prints gone.
A real doubled letter (« ll », « ss ») stays doubled.
"""

from __future__ import annotations

import pytest

from app.engine import document, richtext
from fixtures import e25_m1_pdfs
from test_e07_richtext import norm

TEXT = "Contrat de location signe"


def _line(analysis: dict, start: str):
    for b in analysis["blocks"]:
        for ln in b["lines"]:
            if norm(ln["text"]).startswith(start):
                return b, ln
    raise AssertionError([ln["text"] for b in analysis["blocks"] for ln in b["lines"]])


def _letters_on_baseline(y: float) -> str:
    with document.locked() as doc:
        raw = doc[0].get_text("rawdict")
    return "".join(ch["c"] for blk in raw["blocks"] for ln in blk.get("lines", [])
                   for sp in ln["spans"] for ch in sp["chars"]
                   if abs(ch["origin"][1] - y) < 2 and not ch["c"].isspace())


@pytest.mark.parametrize("shift", [0.0, 0.3, 0.6])
def test_a_fake_bold_line_reads_once_and_is_written_once(shift):
    document.open_bytes(e25_m1_pdfs.fake_bold_pdf(TEXT, shift), name="gras.pdf")
    analysis = richtext.analyze(0)
    b, ln = _line(analysis, "C")
    assert norm(ln["text"]) == TEXT, ln["text"]
    span = next(s for s in b["spans"] if s["text"].strip())
    passage = {"text": TEXT, "size": span["size"], "bold": span["bold"], "italic": span["italic"],
               "color": span["color"], "font": span["font_id"]}
    richtext.edit(0, [ln["rect"]], [passage], revision=analysis["revision"], mode="ligne")
    assert _letters_on_baseline(ln["baseline"]) == TEXT.replace(" ", "")
    _b, after = _line(richtext.analyze(0), "C")
    assert norm(after["text"]) == TEXT


def test_real_doubled_letters_stay_doubled():
    document.open_bytes(e25_m1_pdfs.fake_bold_pdf("Elle passe allee", 0.3), name="gras.pdf")
    _b, ln = _line(richtext.analyze(0), "E")
    assert norm(ln["text"]) == "Elle passe allee", ln["text"]
