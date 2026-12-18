"""Step 27, B09: the family of a document font, as the painter reads it to find the font of the
list of a case (pinceau.js, family), for the fourteen standard fonts and their faces and the
usual names of Windows, subset prefix included, without mixing two families.

Rule: the subset prefix « ABCDEF+ » goes; a face is a whole suffix after « - » or « , » made only
of the words Bold, Italic, Oblique, Regular, Roman, Book (then MT or PS), and goes; a final PSMT,
PS or MT goes; spaces, hyphens and underscores go; the case is ignored. « Roman » inside a name
stays: Times and Times New Roman stay two families, as the list holds both.
"""

from __future__ import annotations

from test_e27_pinceau_texte import open_doc

SAME = {
    "times": ["Times", "Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic", "ABCDEF+Times-Roman",
              "Times,Bold"],
    "helvetica": ["Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique",
                  "QWERTY+Helvetica-Oblique"],
    "courier": ["Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique"],
    "arial": ["Arial", "ArialMT", "Arial-BoldMT", "Arial-ItalicMT", "Arial-BoldItalicMT", "ABCDEF+ArialMT",
              "Arial,Bold"],
    "timesnewroman": ["Times New Roman", "TimesNewRomanPSMT", "TimesNewRomanPS-BoldMT",
                      "TimesNewRomanPS-BoldItalicMT", "ABCDEF+TimesNewRomanPS-ItalicMT", "TimesNewRoman,Bold"],
    "couriernew": ["Courier New", "CourierNewPSMT", "CourierNewPS-BoldMT"],
}


def test_the_family_of_a_font_name_is_read_for_the_standard_and_windows_names(page, ui):
    open_doc(page, ui)
    names = [n for group in SAME.values() for n in group]
    got = dict(zip(names, page.evaluate("(names) => names.map((n) => window.PinceauFamily(n))", names)))
    wrong = {n: got[n] for fam, group in SAME.items() for n in group if got[n] != fam}
    assert not wrong, wrong
    # two families never meet: a face word is a whole suffix, never a prefix of a longer word
    other = page.evaluate("(names) => names.map((n) => window.PinceauFamily(n))",
                          ["Times-Romantic", "Helvetica-Narrow", "Arial-Black", "Symbol", "ZapfDingbats"])
    assert other == ["timesromantic", "helveticanarrow", "arialblack", "symbol", "zapfdingbats"], other
