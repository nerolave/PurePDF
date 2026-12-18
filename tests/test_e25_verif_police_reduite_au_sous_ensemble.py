"""Step 25, check 5 of the closing passes: ``fonts._installed`` and a font reduced to a subset.

The review said that ``_installed`` (B32 of step 25: one font of each kind on a page, reused
by every later write) no longer reuses the font of a file once it is reduced to a subset.
What this test shows:

* the save never reduces a font ``install`` wrote (``E04F`` names): ``subset_added_fonts`` of
  ``overlay.py`` subsets the ``EPDF`` fonts only and writes every other font back whole, so
  after « Enregistrer » and a new opening the next write reuses the font (B32 holds);
* a font ``E04F`` that another program did reduce is not reused, on purpose: a subset only
  draws the letters it kept, so the next write embeds the whole font once more and its text
  reads back as written. That is the fallback wanted, not B32.
"""

from __future__ import annotations

import pymupdf

from app.engine import document, fonts, textedit
from fixtures import e04_pdfs


class PreconditionError(Exception):
    """The decor of the test is not the one it needs."""


def _ours(page) -> list:
    return [f for f in page.get_fonts(full=True) if f[4].startswith("E04F")]


def _write(text: str, y: float) -> None:
    def run(doc):
        textedit.write(doc[0], (72, y), text, 12, "#000000")
    document.apply("write", run)


def test_a_saved_and_opened_again_font_is_reused(tmp_path):
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    _write("Premier", 300)
    target = tmp_path / "saved.pdf"
    document.save(str(target))
    document.open_path(str(target), discard=True)
    with document.locked() as doc:
        before = _ours(doc[0])
        if len(before) != 1 or before[0][1] != "ttf" or "+" in before[0][3]:
            raise PreconditionError(f"not one whole embedded font after the save: {before}")
    _write("Second", 340)
    with document.locked() as doc:
        page = doc[0]
        assert _ours(page) == before, page.get_fonts(full=True)
        assert "Premier" in page.get_text() and "Second" in page.get_text()


def test_a_font_another_program_reduced_is_not_reused_and_the_text_reads(tmp_path):
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    _write("Premier", 300)
    target = tmp_path / "reduced.pdf"
    with document.locked() as doc:
        data = doc.tobytes()
    other = pymupdf.open(stream=data)
    other.subset_fonts()  # what another program may do to every font of the file
    other.save(str(target))
    other.close()
    document.open_path(str(target), discard=True)
    with document.locked() as doc:
        before = _ours(doc[0])
        plan = fonts.replacement("Second")
        if len(before) != 1 or doc.extract_font(before[0][0])[3] == plan.buffer:
            raise PreconditionError(f"the font of the file is not reduced: {before}")
    _write("Second", 340)
    with document.locked() as doc:
        page = doc[0]
        assert len(_ours(page)) == 2, page.get_fonts(full=True)
        assert "Premier" in page.get_text() and "Second" in page.get_text()
