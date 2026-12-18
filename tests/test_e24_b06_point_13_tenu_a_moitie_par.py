"""B06 of step 24, recipe points 13 and 14: a font copied on another page, held there in
the variant asked but reduced to a few letters (a subset font), is written only when it
draws every letter asked.

* a passage asking a letter the subset lacks is written by the replacement font of
  step 04, the substitution is reported (``result["substitutions"]``, the message of
  ``RichTextBar.warn``), never refused as ``richtext_unknown_font``;
* a passage whose letters the subset all draws keeps the font of the document;
* the page the font comes from is not changed.

Before this test only the branch "variant missing" of ``pinceau.plan`` was proved: the
fonts of ``e24_pdfs.build()`` are whole TrueType files of Windows that draw everything.
"""

from __future__ import annotations

from app.engine import document, richtext
from fixtures import e24_pdfs


def norm(s: str) -> str:
    return " ".join(s.replace("\xa0", " ").split())


def passage(text, font):
    return {"text": text, "font": font, "size": 11.0, "bold": False, "italic": False,
            "underline": False, "color": "#000000"}


def open_subset() -> tuple[str, str]:
    """Open the subset document; return the font ids of page 1 (Times) and page 2 (Arial)."""
    document.open_bytes(e24_pdfs.subset_document(), name="sous-ensemble.pdf")
    times = [f["id"] for f in richtext.analyze(0)["fonts"]]
    arial = [f["id"] for f in richtext.analyze(1)["fonts"]]
    if len(times) != 1 or "Times" not in times[0] or len(arial) != 1 or "Arial" not in arial[0]:
        raise RuntimeError(f"unexpected fonts of the subset document: {times} {arial}")
    # on its own page (step 04), the subset font draws "cible" but not "p" (emptied glyph)
    with document.locked() as doc:
        span = richtext._page_span(richtext._analysis(doc[0]), times[0][len("page:"):])
        draws = [not richtext._choose(doc[0], letters, span).substituted for letters in ("cible ", "p")]
    if draws != [True, False]:
        raise RuntimeError(f"the Times of page 1 is not a subset drawing 'cible' without 'p': {draws}")
    return times[0], arial[0]


def source_page_state() -> tuple:
    with document.locked() as doc:
        page = doc[0]
        return (page.read_contents(), doc.xref_object(page.xref), page.get_fonts(full=True),
                page.get_text("rawdict"))


def write_target(passages: list) -> dict:
    block = next(b for b in richtext.analyze(1)["blocks"] if b["text"].startswith("Le paragraphe cible"))
    return richtext.edit(1, [ln["rect"] for ln in block["lines"]], passages,
                         revision=document.info()["revision"])


def span_of(text: str) -> dict:
    found = [s for b in richtext.analyze(1)["blocks"] for ln in b["lines"] for s in ln["spans"]
             if text in norm(s["text"])]
    assert found, text
    return found[0]


REST = " de la page deux reçoit la mise en forme copiée sur la page un, mot par mot."


def test_letter_missing_from_the_subset_is_written_by_the_replacement_and_reported():
    times, arial = open_subset()
    before = source_page_state()
    original = times[len("page:"):]
    result = write_target([passage("Le ", arial), passage("paragraphe", times), passage(" cible" + REST, arial)])
    assert [s["original"] for s in result["substitutions"]] == [original]
    written = span_of("paragraphe")
    # written whole, by a font that is neither the subset nor the Arial of page 2
    assert written["font"] not in (original, arial[len("page:"):])
    assert result["substitutions"][0]["font"]
    assert source_page_state() == before


def test_letters_all_drawn_by_the_subset_keep_the_font_of_the_document():
    times, arial = open_subset()
    before = source_page_state()
    original = times[len("page:"):]
    result = write_target([passage("Le paragraphe ", arial), passage("cible", times), passage(REST, arial)])
    assert result["substitutions"] == []
    assert span_of("cible")["font"] == original
    assert source_page_state() == before
