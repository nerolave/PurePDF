"""Step 97, security pass: a hyphen at the end of a line that cuts no word is lost by the export, and the
two words are glued (« micro- » then « et macro-entreprises » comes out « microet macro-entreprises »).
On main the hyphen and the space were kept."""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import exporter


def _text(lines: list[str], fmt: str) -> str:
    doc = pymupdf.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((72, 80 + i * 13.2), line, fontsize=11)
    return "".join(exporter.render(doc, [0], fmt).chunks).replace("\\-", "-")


@pytest.mark.parametrize("fmt", ["md", "html"])
@pytest.mark.parametrize("lines, wanted, glued", [
    (["Cette aide vise les micro-", "et macro-entreprises du pays."], "micro- et macro", "microet"),
    (["Un plan sur le court-", "ou moyen-terme est requis."], "court- ou moyen", "courtou"),
    (["This covers the pre-", "and post-war years."], "pre- and post", "preand"),
    (["Cette obligation est de rang BBB-", "avec une perspective stable."], "BBB- avec", "BBBavec"),
    (["Dans cette eau les ions Cl-", "sont dissous."], "Cl- sont", "Clsont"),
])
def test_a_hyphen_that_cuts_no_word_stays(fmt, lines, wanted, glued):
    out = _text(lines, fmt)
    assert glued not in out
    assert wanted in out
