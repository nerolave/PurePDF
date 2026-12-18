"""Step 62, defect found by the validator (tour 1): in HTML, a numbered list that does not start
at 1 is renumbered from 1.

A document whose numbered steps go on over a page break (« 1. » and « 2. » on page 1, « 3. » and
« 4. » on page 2) is exported. The Markdown keeps « 3. » and « 4. » (a Markdown reader starts the
list at 3), but the HTML writes a bare ``<ol>``, which a browser numbers 1 and 2: the steps of page 2
read « 1. » and « 2. », the numbers of the document are falsified. Expected (recipe, point 10):
the same lists as the Markdown, so the numbers of the document, by ``start`` or ``value``.
"""

from __future__ import annotations

import re

import pymupdf
import pytest

from app.engine import document, exporter
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def _steps_pdf() -> bytes:
    doc = pymupdf.open()
    for lines in (["Mise en route", "1. Brancher l'appareil", "2. Appuyer sur le bouton"],
                  ["Suite", "3. Attendre le voyant vert", "4. Lancer le programme"]):
        page = doc.new_page()
        for k, line in enumerate(lines):
            page.insert_text((72, 90 + 16 * k), line, fontsize=10, fontname="helv")
    return doc.tobytes()


def test_a_numbered_list_starting_at_3_keeps_its_numbers_in_html(tmp_path):
    document.open_bytes(_steps_pdf(), name="procedure.pdf")
    md = tmp_path / "procedure.md"
    exporter.export(str(md), "md")
    md_text = md.read_text(encoding="utf-8")
    # precondition: both lists are recognised, and the Markdown keeps the numbers 3 and 4
    assert "1. Brancher l'appareil" in md_text and "3. Attendre le voyant vert" in md_text

    out = tmp_path / "procedure.html"
    exporter.export(str(out), "html")
    html = out.read_text(encoding="utf-8")
    page2 = html[html.index('id="page-2"'):]
    assert "<li>Attendre le voyant vert</li>" in page2 or re.search(r"<li[^>]*>Attendre", page2)
    opening = re.search(r"<ol[^>]*>(?=\s*<li[^>]*>Attendre)", page2)
    first_li = re.search(r"<li[^>]*>Attendre", page2).group(0)
    numbered_3 = (opening and re.search(r'start="3"', opening.group(0))) or 'value="3"' in first_li
    assert numbered_3, ("the list of page 2 opens without start nor value: a browser numbers "
                        "« Attendre le voyant vert » 1 instead of 3: " + page2[:200])
