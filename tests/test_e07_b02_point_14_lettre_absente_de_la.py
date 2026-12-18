"""B02, recipe point 14: a new text with a letter the subset font of the page does not
have (``ABCDEF+`` Arial of the fixture, which holds neither "z", "w" nor "k") is
written by a Windows font of the same family (sans serif: Arial), in the regular
variant asked, and the substitution names the original font and its replacement (the
page turns this list into ``Editor.notify("warning", ...)``, measured from the page by
``tests/e2e/test_e07_parcours.py::test_font_substitution_and_reduction_are_reported``).
"""

from __future__ import annotations

from test_e07_richtext import edit, open_case, plain, spans_with

NEW = "Kiwi zébré au wagon jaune"


def test_subset_font_lacks_the_letters():
    a = open_case("partielle")
    span = a["blocks"][0]["spans"][0]
    assert span["partial"] and span["font"] == "Arial Regular"
    assert not set("zwk") & set(a["blocks"][0]["text"].lower())


def test_missing_letter_written_by_windows_font_of_the_family_and_named():
    a = open_case("partielle")
    b = a["blocks"][0]
    r = edit(b, plain(b, NEW))
    assert r["substitutions"] == [{"original": "Arial Regular", "font": "Arial"}]
    s = spans_with("Kiwi")
    assert s and all("Arial" in sp["font"] and "+" not in sp["font"] for sp in s)
    assert all(not sp["flags"] & 16 and not sp["flags"] & 2 for sp in s)  # the regular variant
    with_letters = " ".join(sp["text"] for sp in spans_with("z")) + " ".join(sp["text"] for sp in s)
    assert "zébré" in with_letters and "wagon" in with_letters

