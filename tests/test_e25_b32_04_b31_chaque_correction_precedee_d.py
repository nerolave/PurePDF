"""Defect B32 of step 25 (04/B31): each correction after a near word adds a Helvetica font.

``textedit.write`` installs the invisible Helvetica space (``fonts.install(page, _SPACE)``)
at every call, and ``fonts.install`` made a new font object under a new name each time
(E04F0, E04F1...), even when the page already held the very same font from an earlier
write; a font file embedded again got a new name for the same object. ``write`` is the
writer of the scan word correction (step 05) and of a correction that cannot be written
in place (step 04).

Expected: one font of each kind on the page, reused by every later write (one Helvetica
for the spaces and the Base 14 texts, one name for Arial), the texts read back as written.
"""

from __future__ import annotations

from app.engine import document, fonts, textedit
from fixtures import e04_pdfs


def _ours(page) -> list:
    return [f for f in page.get_fonts(full=True) if f[4].startswith("E04F")]


def test_writes_after_a_near_word_reuse_the_fonts_of_the_page():
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")

    def run(doc):
        page = doc[0]
        helv = fonts._base14_plan("helv", "AAABBC", "Helvetica", "Helvetica", False)
        x = 72
        for text in ("AAA", "BB", "C"):
            # a word written in Arial (the replacement font), then a text 2 pt after it:
            # each of these writes puts the Helvetica space between them
            textedit.write(page, (x, 300), "mot", 12, "#000000")
            end = x + fonts.replacement("mot").width("mot", 12)
            textedit.write(page, (end + 2, 300), text, 12, "#000000", font=helv)
            x = end + 60

    document.apply("writes", run)
    with document.locked() as doc:
        page = doc[0]
        ours = _ours(page)
        assert "mot AAA mot BB mot C" in " ".join(page.get_text().split())
    kinds = sorted((f[2], f[3]) for f in ours)
    assert kinds == [("Type0", "Arial Regular"), ("Type1", "Helvetica")], ours


def test_three_corrections_of_the_same_word_add_one_font_at_most():
    document.open_bytes(e04_pdfs.base14_pdf(), name="base14.pdf")
    old = "Facture"
    for new in ("AAA", "BBBBB", "CC"):
        with document.locked() as doc:
            w = next(w for w in doc[0].get_text("words") if w[4] == old)
        textedit.replace(0, [[(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]], new, document.info()["revision"])
        old = new
    with document.locked() as doc:
        page = doc[0]
        assert "Objet CC du mois" in " ".join(page.get_text().split())
        assert len(_ours(page)) <= 1, page.get_fonts(full=True)
