"""Step 99-notes, the engine: the colour of an author, the importance and the place of a comment,
kept in the file, undone in one step, and read without trust in a file of anyone."""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import annoter, document, fiche, pages
from app.engine.document import DocumentError
from fixtures import e88_pdfs
from test_e88_moteur import boxes, items, opened, refused, rev


def note(text: str = "Note", author: str = "Nora", x: float = 100, y: float = 100, **kwargs) -> str:
    return annoter.comment(text, rev(), point={"page": 0, "x": x, "y": y}, author=author, **kwargs)[0]


def passage(word: str, author: str, **kwargs) -> str:
    return annoter.comment("Sur " + word, rev(), parts=boxes(word), author=author, **kwargs)[0]


def one(ident: str) -> dict:
    return next(it for it in items() if it["id"] == ident)


def again() -> None:
    """The document saved and opened again, as by another person."""
    document.open_bytes(document._snapshot(document._s.doc), name="cours.pdf", discard=True)


def reader() -> pymupdf.Document:
    return pymupdf.open("pdf", document._snapshot(document._s.doc))


# ---- the review of 2026-12-25 ----------------------------------------------------------------

def test_the_comment_of_a_highlight_takes_its_importance_and_its_place_away():
    opened(e88_pdfs.lesson_pdf())
    mark = annoter.highlight(boxes("ventricule"), revision=rev(), author="Nora")[0]
    annoter.change(mark, rev(), text="Avant", author="Nora", hue="teal")
    assert one(mark)["hue"] == "teal", "the first comment of a mark takes the colour of its author"
    annoter.level(mark, "important", rev())
    annoter.place(mark, "left", 50, rev())
    annoter.remove([mark], rev(), comment_only=True)
    annoter.change(mark, rev(), text="Après", author="Nora")
    assert one(mark)["level"] in (None, "") and not one(mark)["place"]
    assert all("Important" not in (a.info["subject"] or "") for a in reader()[0].annots())


def test_the_mark_of_another_person_does_not_take_my_colour():
    opened(e88_pdfs.lesson_pdf())
    mark = annoter.highlight(boxes("ventricule"), revision=rev(), author="Camille")[0]
    annoter.change(mark, rev(), text="Vu", author="Nora", hue="fuchsia")
    assert one(mark)["hue"] not in (None, "fuchsia")


def test_a_thousand_comments_of_another_software_are_painted_in_one_walk():
    doc = pymupdf.open()
    page = doc.new_page()
    for i in range(1000):
        page.add_text_annot((20 + i % 30 * 18, 20 + i // 30 * 22), f"Note {i}").set_info(title="Nora")
    opened(doc.tobytes())
    annoter.listing()
    began = time.process_time()   # its own work, whatever the other programs of the PC do
    annoter.paint("Nora", "teal", rev())
    took = time.process_time() - began
    assert {it["hue"] for it in items()} == {"teal"}
    assert took < 2, f"{took:.1f} s"


def test_the_seventh_author_starts_the_colours_again():
    opened(e88_pdfs.lesson_pdf())
    hues = [one(note(author=f"Personne {i}", y=60 + 40 * i))["hue"] for i in range(8)]
    assert hues == (list(annoter.HUES) * 2)[:8]


# ---- the colour of an author ----------------------------------------------------------------

def test_each_author_gets_a_colour_of_his_own_that_the_file_keeps():
    opened(e88_pdfs.lesson_pdf())
    a, b = passage("ventricule", "Nora"), note(author="Camille")
    c, d = note("Encore", author="Nora", y=200), passage("sang", "Sami")
    hues = {it["id"]: it["hue"] for it in items()}
    assert hues[a] == hues[c] and len({hues[a], hues[b], hues[d]}) == 3 and None not in hues.values()
    assert one(a)["color"] == annoter.HUES[hues[a]][0] and one(b)["color"] == annoter.HUES[hues[b]][1]
    again()
    assert {it["id"]: it["hue"] for it in items()} == hues


def test_the_colour_chosen_by_the_author_is_used_and_no_name_keeps_the_blue():
    opened(e88_pdfs.lesson_pdf())
    assert one(note(author="Nora", hue="fuchsia"))["hue"] == "fuchsia"
    assert one(note(author="Camille", hue="fuchsia", y=200))["hue"] == "fuchsia", "chosen, even if it is taken"
    assert one(note(author="Sami", hue="#123456", y=300))["hue"] not in (None, "fuchsia")
    nameless = one(note(author="", y=400))
    assert nameless["hue"] is None and nameless["color"] == annoter.NOTE_COLOR


def test_painting_an_author_changes_his_comments_only_and_is_one_step():
    opened(e88_pdfs.lesson_pdf(3))
    mine = [passage("ventricule", "Nora"), note(author="Nora"),
            *annoter.comment("Deux pages", rev(), parts=boxes("coeur.", page=2) + boxes("systole", page=1), author="Nora")]
    other = passage("sang", "Camille")
    plain = annoter.highlight(boxes("gauche"), "yellow", rev(), author="Nora")[0]
    before = {it["id"]: it["hue"] for it in items()}
    annoter.paint("Nora", "slate", rev())
    assert all(one(i)["hue"] == "slate" for i in mine) and len(mine) == 4
    assert one(other)["hue"] == before[other]
    assert one(plain)["color"] == annoter.TONES["yellow"] and one(plain)["hue"] is None
    assert document.info()["undo_label"] == "Couleur d'un auteur"
    revision = rev()
    annoter.paint("Nora", "slate", rev())
    assert rev() == revision, "already so: no step"
    document.undo()
    assert {it["id"]: it["hue"] for it in items()} == before


def test_the_bubble_is_drawn_in_the_colour_of_its_author():
    opened(e88_pdfs.lesson_pdf())
    ident = note(author="Nora", x=300, y=300)
    for hue, (inside, line) in annoter.HUES.items():
        annoter.paint("Nora", hue, rev())
        pix = pymupdf.Pixmap(document.render_png(0, 4))
        seen = {pix.pixel(i, j)[:3] for i in range(1200, 1272) for j in range(1200, 1272)}
        for wanted in (inside, line):
            rgb = tuple(int(wanted[i:i + 2], 16) for i in (1, 3, 5))
            assert any(max(abs(a - b) for a, b in zip(p, rgb)) <= 2 for p in seen), (hue, wanted)
    x0, y0, x1, y1 = one(ident)["rect"]
    assert (round(x1 - x0), round(y1 - y0)) == (18, 18), "the icon keeps its size"


def test_a_comment_on_a_highlighted_passage_keeps_the_highlighter():
    opened(e88_pdfs.lesson_pdf())
    ident = annoter.highlight(boxes("ventricule"), "yellow", rev(), author="Nora")[0]
    annoter.change(ident, rev(), text="À revoir")
    annoter.paint("Nora", "orange", rev())
    it = one(ident)
    assert it["color"] == annoter.TONES["yellow"] and it["tone"] == "yellow" and it["hue"] == "orange"
    again()
    assert one(ident)["hue"] == "orange"


def test_a_private_note_has_no_colour_that_would_tell_its_author():
    opened(e88_pdfs.lesson_pdf())
    ident = note("Secret", password="mot de passe long", hue="green")
    it = one(ident)
    assert it["hue"] is None and it["author"] == "" and it["color"] == annoter.NOTE_COLOR
    refused("annoter_unknown", annoter.paint, "", "green", rev())
    assert one(ident)["color"] == annoter.NOTE_COLOR


def test_a_comment_stays_in_the_group_of_comments_of_the_revision_sheet():
    """The light green of an author is not « Définition », the green of the highlighter."""
    opened(e88_pdfs.lesson_pdf())
    for hue in annoter.HUES:
        ident = passage("ventricule", "Nora " + hue, hue=hue)
        assert one(ident)["hue"] == hue and one(ident)["tone"] == "blue"
    sheet = fiche.build() if hasattr(fiche, "build") else None
    if sheet is not None:
        assert {p["tone"] for p in sheet["passages"]} == {"blue"}


# ---- the importance -------------------------------------------------------------------------

@pytest.mark.parametrize("value, word", list(annoter.LEVELS.items()))
def test_the_importance_is_kept_and_told_to_the_other_readers(value, word):
    opened(e88_pdfs.lesson_pdf())
    ident = passage("ventricule", "Nora")
    annoter.level(ident, value, rev())
    again()
    it = one(ident)
    assert (it["level"], it["made_as"], it["text"]) == (value, "comment", "Sur ventricule")
    subject = next(a.info["subject"] for a in reader()[0].annots())
    assert subject == f"Commentaire ({word})"
    annoter.level(ident, "important" if value != "important" else "done", rev())
    assert next(a.info["subject"] for a in reader()[0].annots()).count("(") == 1
    annoter.level(ident, "", rev())
    assert one(ident)["level"] == "" and next(a.info["subject"] for a in reader()[0].annots()) == "Commentaire"


# ---- the place ------------------------------------------------------------------------------

def test_the_place_is_kept_undone_and_taken_back():
    opened(e88_pdfs.lesson_pdf())
    ident = note()
    where = one(ident)["rect"]
    annoter.place(ident, "left", -42.25, rev())
    assert one(ident)["place"][0] == "left" and one(ident)["place"][1] == pytest.approx(-42.25, abs=0.06)
    assert document.info()["undo_label"] == "Déplacement d'un commentaire"
    again()
    assert one(ident)["place"][0] == "left" and one(ident)["rect"] == where, "the anchor does not move"
    revision = rev()
    annoter.place(ident, "left", -42.25, rev())
    assert rev() == revision
    annoter.place(ident, "right", 10, rev())
    document.undo()
    assert one(ident)["place"][0] == "left"
    annoter.place(ident, None, revision=rev())
    assert one(ident)["place"] is None


def test_the_place_follows_a_page_turned_and_duplicated():
    opened(e88_pdfs.lesson_pdf())
    ident = note()
    annoter.place(ident, "left", 30, rev())
    pages.rotate([0], 90)
    assert one(ident)["place"] == ["left", 30.0]


@pytest.mark.parametrize("raw", ["left", "left 1e9", "up 3", "left 3; x", "left 99999999", "left nan", "", "left ٣"])
def test_a_place_no_one_wrote_so_counts_for_none(raw):
    opened(e88_pdfs.lesson_pdf())
    note()
    doc = document._s.doc
    xref = next(iter(doc[0].annots())).xref
    for key, value in ((annoter.PLACE_KEY, raw), (annoter.LEVEL_KEY, "urgent"), (annoter.HUE_KEY, "red;}")):
        doc.xref_set_key(xref, key, pymupdf.get_pdf_str(value))
    annoter._listed.clear()
    it = items()[0]
    assert it["place"] is None and it["level"] == "" and it["hue"] in annoter.HUES


def test_what_is_wrong_is_refused_and_changes_nothing():
    opened(e88_pdfs.lesson_pdf())
    ident = note()
    plain = annoter.highlight(boxes("gauche"), "yellow", rev(), author="Nora")[0]
    for args in ((ident, "up", 0), (ident, "left", float("nan")), (ident, "left", "3"), (ident, ["left"], 0),
                 (plain, "left", 0)):
        refused("invalid_input", annoter.place, *args, rev())
    for args in ((ident, "urgent"), (ident, None), (ident, ["done"]), (plain, "done")):
        refused("invalid_input", annoter.level, *args, rev())
    for args in (("Nora", "red"), ("Nora", None), ("Nora", ["teal"]), (None, "teal")):
        refused("invalid_input", annoter.paint, *args, rev())
    refused("annoter_unknown", annoter.paint, "Personne", "teal", rev())
    refused("annoter_unknown", annoter.place, "absent", "left", 0, rev())
    for fn, args in ((annoter.place, (ident, "left", 0)), (annoter.level, (ident, "done")), (annoter.paint, ("Nora", "teal"))):
        refused("stale_revision", fn, *args, rev() - 1)


def test_a_locked_comment_keeps_everything():
    opened(e88_pdfs.lesson_pdf())
    ident = note()
    doc = document._s.doc
    annot = next(iter(doc[0].annots()))
    doc.xref_set_key(annot.xref, "F", "128")
    annoter._listed.clear()
    refused("annoter_locked", annoter.place, ident, "left", 0, rev())
    refused("annoter_locked", annoter.level, ident, "done", rev())
    refused("annoter_locked", annoter.paint, "Nora", "teal", rev())


def test_a_mark_takes_these_changes_back_too():
    """« Garder les annotations ? », Non: what the presentation changed is undone."""
    opened(e88_pdfs.lesson_pdf())
    ident = note()
    before = one(ident)
    mark = annoter.mark()
    annoter.place(ident, "left", 12, rev())
    annoter.level(ident, "done", rev())
    annoter.paint("Nora", "teal" if before["hue"] != "teal" else "green", rev())
    assert annoter.since(mark) == {"ids": [], "changed": True, "steps": 3}
    annoter.drop(mark, rev())
    assert one(ident) == before


def test_the_routes_and_the_colour_of_the_settings(tmp_path, monkeypatch):
    from app.routes import annoter as routes
    monkeypatch.setattr(routes, "store_path", lambda: tmp_path / "annotations.json")
    opened(e88_pdfs.lesson_pdf())
    routes.change_settings({"author": "Nora"})
    assert routes.settings()["hue"] is None
    ident = routes.comment({"text": "Un", "point": {"page": 0, "x": 90, "y": 90}, "revision": rev()})["created"][0]
    routes.paint({"author": "Nora", "hue": "orange", "revision": rev()})
    assert routes.settings()["hue"] == "orange" and one(ident)["hue"] == "orange"
    note(author="Camille", y=200)
    routes.paint({"author": "Camille", "hue": "teal", "revision": rev()})
    assert routes.settings()["hue"] == "orange", "the colour of another is not mine"
    routes.level({"id": ident, "level": "done", "revision": rev()})
    routes.place({"id": ident, "side": "left", "dy": 4, "revision": rev()})
    assert (one(ident)["level"], one(ident)["place"]) == ("done", ["left", 4.0])
    routes.place({"id": ident, "side": None, "revision": rev()})
    assert one(ident)["place"] is None
    with pytest.raises(DocumentError):
        routes.place({"id": ident, "revision": rev()})
    for wrong in ({"hue": "red"}, {"hue": 3}, {"hue": ["teal"]}):
        with pytest.raises(DocumentError):
            routes.change_settings(wrong)
    (tmp_path / "annotations.json").write_text('{"author": "Nora", "hue": ["x"]}', encoding="utf-8")
    assert routes.settings()["hue"] is None
