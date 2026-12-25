"""Step 88, the engine: highlights, strike-outs and comments as standard annotations, read,
changed, removed, undone, kept by every task of the editor, and leaving no hidden copy."""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import annoter, assembler, document, pages, secours, selection, structure, textedit
from app.engine.document import DocumentError
from fixtures import e01_pdfs, e06_pdfs, e88_pdfs


def opened(data: bytes | None = None, **kwargs) -> None:
    document.open_bytes(data or e88_pdfs.lesson_pdf(), name="cours.pdf", discard=True, **kwargs)


def rev() -> int:
    return document.info()["revision"]


def boxes(*wanted: str, page: int = 0) -> list[dict]:
    """The part of the words ``wanted`` of a page, as the page sends it."""
    words = selection.layer(page)["words"]
    found = [next(w[:5] for w in words if w[5] == t) for t in wanted]
    return [{"page": page, "boxes": found}]


def items() -> list[dict]:
    return annoter.listing()["items"]


def refused(code: str, fn, *args, **kwargs) -> None:
    before = document.info()
    with pytest.raises(DocumentError) as e:
        fn(*args, **kwargs)
    assert e.value.code == code
    after = document.info()
    assert (before["revision"], before["can_undo"]) == (after["revision"], after["can_undo"])


# ---- recette 1 ------------------------------------------------------------------------------

@pytest.mark.parametrize("rotation,crop", [(0, False), (90, True), (180, False), (270, True)])
def test_the_marks_are_standard_and_lie_on_their_words(rotation, crop):
    opened(e88_pdfs.lesson_pdf(rotation=rotation, crop=crop))
    asked = boxes("ventricule", "gauche")
    ids = annoter.highlight(asked, "green", rev())
    annoter.strike(boxes("sang"), revision=rev())
    other = pymupdf.open("pdf", document._snapshot(document._s.doc))   # as another reader opens it
    kinds = [(a.type[1], a.info["id"]) for a in other[0].annots()]
    assert [k for k, _ in kinds] == ["Highlight", "StrikeOut"] and kinds[0][1] == ids[0]
    assert all(other.xref_get_key(a.xref, "AP/N")[0] == "xref" for a in other[0].annots())
    mark = next(it for it in items() if it["kind"] == "highlight")
    assert mark["excerpt"] == "ventricule gauche" and mark["tone"] == "green"
    assert len(mark["boxes"]) == 1, "two words that follow each other are marked in one piece"
    x, y, _w, _h, angle = mark["boxes"][0]
    first = asked[0]["boxes"][0]
    assert (x, y, angle % 360) == pytest.approx((first[0], first[1], first[4] % 360), abs=0.1)
    # the colour is drawn over the words, and nowhere else
    pix = pymupdf.Pixmap(document.render_png(0, 1))
    tint = tuple(int(annoter.TONES["green"][i:i + 2], 16) for i in (1, 3, 5))
    x0, y0, x1, y1 = (round(v) for v in mark["rect"])
    seen = {pix.pixel(i, j) for i in range(x0, x1) for j in range(y0, y1)}
    assert any(max(abs(a - b) for a, b in zip(p, tint)) <= 2 for p in seen)
    assert pix.pixel(3, 3) == (255, 255, 255)


def test_a_passage_over_two_pages_is_one_step():
    opened(e88_pdfs.lesson_pdf(3))
    ids = annoter.highlight(boxes("coeur.", page=2) + boxes("systole", page=1), "pink", rev())
    assert [(it["page"], it["id"]) for it in items()] == [(1, ids[0]), (2, ids[1])]
    assert document.info()["undo_label"] == "Surlignage"
    document.undo()
    assert items() == [] and not document.info()["modified"]


def test_a_colour_changes_an_annotation_goes_and_everything_is_undone():
    opened()
    (mark,) = annoter.highlight(boxes("systole"), "yellow", rev())
    annoter.change(mark, rev(), color="pink")
    assert items()[0]["tone"] == "pink"
    annoter.remove([mark], rev())
    assert items() == []
    document.undo()
    assert [(it["id"], it["tone"]) for it in items()] == [(mark, "pink")]
    document.undo()
    assert items()[0]["tone"] == "yellow"
    document.undo()
    document.redo()
    assert [(it["id"], it["tone"]) for it in items()] == [(mark, "yellow")]


def test_only_the_page_annotated_gets_a_new_image():
    opened(e88_pdfs.lesson_pdf(3))
    before = document.info()["page_revisions"]
    annoter.highlight(boxes("systole", page=1), "yellow", rev())
    after = document.info()["page_revisions"]
    assert [a == b for a, b in zip(before, after)] == [True, False, True]


@pytest.mark.parametrize("parts", [
    None, [], [{}], [{"page": 0}], [{"page": 0, "boxes": []}], [{"page": 0, "boxes": [[1, 2, 3, 4]]}],
    [{"page": 0, "boxes": [[1, 2, float("nan"), 4, 0]]}], [{"page": 0, "boxes": [[1, 2, 0, 4, 0]]}],
    [{"page": True, "boxes": [[1, 2, 3, 4, 0]]}], [{"page": 0, "boxes": [["1", 2, 3, 4, 0]]}]])
def test_a_wrong_passage_is_refused(parts):
    opened()
    refused("invalid_input", annoter.highlight, parts, "yellow", rev())


def test_a_wrong_page_colour_revision_or_name_is_refused():
    opened()
    good = boxes("systole")
    refused("no_such_page", annoter.highlight, [{"page": 7, "boxes": good[0]["boxes"]}])
    refused("invalid_input", annoter.highlight, good, "red;}")
    refused("stale_revision", annoter.highlight, good, "yellow", rev() - 1)
    refused("annoter_unknown", annoter.remove, ["purepdf-none"])
    refused("invalid_input", annoter.remove, "purepdf-none")


# ---- recette 2 ------------------------------------------------------------------------------

def test_the_annotations_of_another_software_are_listed():
    opened(e88_pdfs.foreign_pdf())
    got = items()
    assert [(it["page"], it["kind"], it["text"]) for it in got] == [
        (0, "note", "Note d'Alice"), (0, "note", "Reponse de Bob"),
        (0, "highlight", "Vu ailleurs"), (0, "other", "Un cadre commente"),
        (1, "underline", ""), (1, "highlight", "")]
    mark = got[2]
    assert mark["tone"] == "yellow" and mark["author"] == "Alice" and mark["made_as"] is None
    assert mark["created"] == "2024-03-05T10:15:00+01:00" and mark["excerpt"] == "ventricule gauche"
    assert got[1]["reply"] and got[5]["locked"]
    assert len({it["id"] for it in got}) == len(got), "names numbered per page never clash"
    refused("annoter_locked", annoter.remove, [got[5]["id"]])
    refused("annoter_locked", annoter.change, got[5]["id"], color="pink")


@pytest.mark.parametrize("color,tone", [("#ffd100", "yellow"), ("#ffff00", "yellow"), ("#00ff00", "green"),
                                        ("#ff80c0", "pink"), ("#66b3ff", "blue"), ("#ff0000", "other"),
                                        ("#cccccc", "other"), (None, "yellow")])
def test_the_colour_of_another_software_finds_its_family(color, tone):
    assert annoter.tone_of(color) == tone


def test_a_duplicated_page_gives_each_copy_its_own_name():
    opened()
    (mark,) = annoter.highlight(boxes("systole"), "yellow", rev())
    data = document._s.doc.tobytes()
    document.apply("twice", lambda d: d.insert_pdf(pymupdf.open("pdf", data)))
    first, second = items()
    assert first["id"] == mark and second["id"] != mark
    annoter.remove([second["id"]], rev())
    assert [(it["page"], it["id"]) for it in items()] == [(0, mark)]


# ---- recette 3 ------------------------------------------------------------------------------

def test_a_comment_on_a_passage_and_on_a_point():
    opened()
    (passage,) = annoter.comment("À relier\r\nau cours €", rev(), parts=boxes("systole"), author="  Léa \n M ")
    (point,) = annoter.comment("Ici", rev(), point={"page": 0, "x": 300, "y": 200})
    a, b = items()
    assert (a["id"], a["kind"], a["text"], a["author"]) == (passage, "highlight", "À relier\nau cours €", "Léa M")
    assert a["tone"] == "blue" and a["made_as"] == "comment" and a["created"] == a["modified"]
    assert (b["id"], b["kind"], b["text"], b["author"]) == (point, "note", "Ici", "")
    assert b["rect"] == [300, 200, 318, 218]
    other = pymupdf.open("pdf", document._s.doc.tobytes())
    page = other[0]
    note = next(x for x in page.annots(types=[pymupdf.PDF_ANNOT_TEXT]))
    assert note.info["content"] == "Ici" and not note.flags & pymupdf.PDF_ANNOT_IS_PRINT


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_a_note_stays_whole_on_the_page(rotation):
    opened(e88_pdfs.lesson_pdf(rotation=rotation, crop=True))
    annoter.comment("Coin", rev(), point={"page": 0, "x": 5000, "y": 5000})
    page = document.info()["pages"][0]
    assert items()[0]["rect"] == pytest.approx(
        [page["width"] - 18, page["height"] - 18, page["width"], page["height"]], abs=0.1)
    pix = pymupdf.Pixmap(document.render_png(0, 2))
    corner = [pix.pixel(x, y) for x in range(pix.width - 36, pix.width) for y in range(pix.height - 36, pix.height)]
    assert any(c != (255, 255, 255) for c in corner), "the icon shows where the list says it is"


def test_a_comment_is_changed_and_its_removal_keeps_a_highlight_made_for_itself():
    opened()
    (mark,) = annoter.highlight(boxes("systole"), "green", rev())
    annoter.change(mark, rev(), text="Définition à revoir")
    (made,) = annoter.comment("Un", rev(), parts=boxes("mitrale"))
    annoter.change(made, rev(), text="Deux")
    assert [it["text"] for it in items()] == ["Définition à revoir", "Deux"]
    annoter.remove([mark], rev(), comment_only=True)
    annoter.remove([made], rev(), comment_only=True)
    (left,) = items()
    assert left["id"] == mark and left["tone"] == "green" and not left["comment"]


@pytest.mark.parametrize("text,code", [("", "annoter_empty_text"), (" \n\t", "annoter_empty_text"),
                                       ("a" * 10_001, "annoter_text_too_long"), (None, "invalid_input"),
                                       ("\ud800", "invalid_input")])
def test_a_wrong_comment_is_refused(text, code):
    opened()
    refused(code, annoter.comment, text, rev(), point={"page": 0, "x": 1, "y": 1})


def test_changing_or_removing_a_comment_leaves_no_copy_of_its_text():
    opened(e88_pdfs.foreign_pdf())
    alice = next(it for it in items() if it["text"] == "Vu ailleurs")
    annoter.change(alice["id"], rev(), text="Autre chose")
    data = document._s.doc.tobytes()   # no garbage collection: even an unreferenced object counts
    assert not e06_pdfs.file_holders(data, "Vu ailleurs") and e06_pdfs.file_holders(data, "Autre chose")
    note = next(it for it in items() if it["text"] == "Note d'Alice")
    annoter.remove([note["id"]], rev())   # its answer goes with it
    data = document._s.doc.tobytes()
    assert not e06_pdfs.file_holders(data, "Note d'Alice") and not e06_pdfs.file_holders(data, "Reponse de Bob")


# ---- recette 6 ------------------------------------------------------------------------------

def test_every_task_keeps_the_annotations(tmp_path):
    opened(e88_pdfs.lesson_pdf(3))
    (mark,) = annoter.highlight(boxes("systole", page=1), "green", rev())
    (note,) = annoter.comment("Point", rev(), point={"page": 1, "x": 200, "y": 200})
    (private,) = annoter.comment("Secret", rev(), point={"page": 1, "x": 230, "y": 200}, password="motdepasse")

    def check(where: int):
        got = items()
        assert {(it["id"], it["page"]) for it in got} == {(i, where) for i in (mark, note, private)}
        assert next(it for it in got if it["id"] == mark)["excerpt"] == "systole"
        assert annoter.open_private("motdepasse")["texts"] == {private: "Secret"}

    pages.move([1], 0, rev())
    check(0)
    pages.rotate([0], 90, rev())
    check(0)
    pages.delete([1], rev())
    check(0)
    target = tmp_path / "copie.pdf"
    document.save(str(target))
    check(0)
    part = tmp_path / "extrait.pdf"
    pages.extract([0], str(part))
    document.open_path(str(target), discard=True)
    check(0)
    document.open_path(str(part), discard=True)
    check(0)
    document.close()
    assembler.assemble([str(target), str(part)])
    got = items()
    assert len(got) == 6 and len({it["id"] for it in got}) == 6
    assert list(annoter.open_private("motdepasse")["texts"].values()) == ["Secret", "Secret"]


def test_a_corrected_word_leaves_no_copy_under_its_highlight():
    opened()
    (mark,) = annoter.highlight(boxes("systole"), "yellow", rev())
    word = next(w for w in document._s.doc[0].get_text("words") if w[4] == "systole")
    textedit.replace(0, [[(word[0] + word[2]) / 2, (word[1] + word[3]) / 2]], "pause", rev())
    (it,) = items()
    assert it["id"] == mark and it["excerpt"].startswith("pause")
    assert not e06_pdfs.file_holders(document._s.doc.tobytes(garbage=1), "systole")


def test_a_redaction_takes_the_annotations_it_covers_with_their_text():
    opened()
    annoter.comment("Un secret sur systole", rev(), parts=boxes("systole"))
    annoter.highlight(boxes("mitrale"), "pink", rev())
    x, y, w, h, _ = boxes("systole")[0]["boxes"][0]
    structure.add_marks([{"page": 0, "rects": [[x, y, x + w, y + h]]}], rev(), "draw")
    structure.apply_redactions(None, rev())
    assert [it["excerpt"] for it in items()] == ["mitrale"]
    assert not e06_pdfs.file_holders(document._s.doc.tobytes(), "Un secret")
    assert not e06_pdfs.file_holders(document._s.doc.tobytes(garbage=1), "systole"), "as a save writes it"


def test_the_selection_and_the_text_of_the_page_do_not_change():
    opened()
    before = [w[5] for w in selection.layer(0)["words"]]
    annoter.highlight(boxes("systole"), "yellow", rev())
    annoter.comment("Un mot de plus", rev(), point={"page": 0, "x": 100, "y": 90})
    assert [w[5] for w in selection.layer(0)["words"]] == before


# ---- recette 7 ------------------------------------------------------------------------------

def test_a_document_that_forbids_annotations_is_refused_but_read():
    data = pymupdf.open("pdf", e88_pdfs.foreign_pdf()).tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="proprietaire", user_pw="",
        permissions=pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_COPY)
    opened(data)
    got = annoter.listing()
    assert got["allowed"] is False and len(got["items"]) == 6
    first = got["items"][0]["id"]
    where = boxes("systole")
    refused("annoter_forbidden", annoter.highlight, where)
    refused("annoter_forbidden", annoter.strike, where)
    refused("annoter_forbidden", annoter.comment, "Non", parts=where)
    refused("annoter_forbidden", annoter.change, first, text="Non")
    refused("annoter_forbidden", annoter.remove, [first])


def test_a_signed_document_asks_before_its_signature_is_lost(tmp_path):
    path = tmp_path / "signe.pdf"
    path.write_bytes(e01_pdfs.signed_pdf())
    document.open_path(str(path))
    annoter.comment("Vu", rev(), point={"page": 0, "x": 50, "y": 50})
    refused("would_invalidate_signature", document.save)


# ---- the mark of the presentation -----------------------------------------------------------

def test_what_was_made_since_a_mark_goes_at_once():
    opened()
    (kept,) = annoter.highlight(boxes("systole"), "yellow", rev())
    state = document.info()
    m = annoter.mark()
    assert annoter.since(m) == {"ids": [], "changed": False, "steps": 0}
    made = annoter.highlight(boxes("mitrale"), "pink", rev()) + annoter.strike(boxes("sang"), revision=rev())
    annoter.change(kept, rev(), color="blue")
    got = annoter.since(m)
    assert set(got["ids"]) == set(made) and got["changed"]
    annoter.drop(m, rev())
    assert [(it["id"], it["tone"]) for it in items()] == [(kept, "yellow")]
    assert document.info()["undo_label"] == state["undo_label"]
    assert annoter.since(m) == {"ids": [], "changed": False, "steps": 0}


def test_a_document_left_as_it_was_opened_is_not_modified_after_the_drop():
    opened()
    m = annoter.mark()
    annoter.highlight(boxes("mitrale"), "pink", rev())
    annoter.drop(m, rev())
    assert items() == [] and not document.info()["modified"]


def test_the_drop_keeps_another_change_made_meanwhile():
    opened(e88_pdfs.lesson_pdf(2))
    m = annoter.mark()
    annoter.highlight(boxes("mitrale"), "pink", rev())
    pages.rotate([1], 90, rev())
    annoter.drop(m, rev())
    assert items() == [] and document.info()["pages"][1]["rotation"] == 90
    document.undo()
    assert len(items()) == 1


def test_a_mark_belongs_to_its_document():
    opened()
    m = annoter.mark()
    opened()
    for wrong in (m, -1, True, "0"):
        with pytest.raises(DocumentError) as e:
            annoter.since(wrong)
        assert e.value.code == "annoter_unknown_mark"


# ---- recette 5 ------------------------------------------------------------------------------

@pytest.mark.parametrize("rotation,crop", [(0, False), (90, True)])
def test_the_printed_page_has_its_highlights_and_no_note(rotation, crop):
    opened(e88_pdfs.lesson_pdf(rotation=rotation, crop=crop))
    annoter.highlight(boxes("systole"), "green", rev())
    without = document.render_png(0, 1.5)
    annoter.comment("Ici", rev(), point={"page": 0, "x": 100, "y": 100})
    annoter.comment("Secret", rev(), point={"page": 0, "x": 130, "y": 100}, password="motdepasse")
    before = document._snapshot(document._s.doc)
    assert document.render_png(0, 1.5) != without
    assert annoter.print_png(0, 1.5, rev()) == without, "the same pixels as a page without a note"
    assert document._snapshot(document._s.doc) == before, "printing changes nothing"
    with pytest.raises(DocumentError):
        annoter.print_png(0, 1.5, rev() - 1)


def test_the_copy_of_rescue_holds_the_annotations(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    monkeypatch.setenv("EDITEUR_PDF_SECOURS_DELAI", "1")
    opened()
    annoter.comment("Vu", rev(), point={"page": 0, "x": 50, "y": 50})
    secours.tick(0.0)
    secours.tick(1e9)
    copies = list((tmp_path / "secours").glob("*.pdf"))
    assert len(copies) == 1
    with pymupdf.open(copies[0]) as copy:
        assert [a.info["content"] for a in copy[0].annots()] == ["Vu"]


# ---- a file of anyone, a very long passage --------------------------------------------------

def test_a_small_file_of_thousands_of_boxes_does_not_hold_the_document():
    doc = pymupdf.open()
    page = doc.new_page()
    for i in range(70):
        page.insert_text((20, 20 + 11 * i), "abcdefghi " * 10, fontsize=8)
    for _ in range(3):
        annot = page.add_highlight_annot(pymupdf.Rect(20, 10, 580, 800).quad)
        doc.xref_set_key(annot.xref, "QuadPoints", "[" + "20 832 580 832 20 40 580 40 " * 10_000 + "]")
    opened(doc.tobytes(deflate=True))
    start = time.monotonic()
    found = items()
    assert time.monotonic() - start < 5
    assert len(found) == 3 and all(len(it["boxes"]) <= annoter.MAX_READ_BOXES for it in found)


def test_the_excerpts_stop_at_their_time(monkeypatch):
    opened()
    annoter.highlight(boxes("systole"), revision=rev())
    monkeypatch.setattr(annoter, "READ_SECONDS", -1)   # 0 would hang on the tick of the clock
    assert [(it["kind"], it["excerpt"]) for it in items()] == [("highlight", "")]


def test_a_passage_of_thousands_of_words_is_marked():
    opened()
    row = [[20 + 0.05 * i, 100, 0.04, 1, 0] for i in range(6_000)]
    annoter.highlight([{"page": 0, "boxes": row}], revision=rev())
    assert len(items()[0]["boxes"]) == 1
    apart = [[10, 0.1 * i, 5, 0.05, 0] for i in range(annoter.MAX_BOXES + 1)]
    refused("annoter_too_long", annoter.highlight, [{"page": 0, "boxes": apart}], revision=rev())


def test_the_text_drawn_by_another_software_is_not_changed_behind_its_page():
    doc = pymupdf.open("pdf", e88_pdfs.lesson_pdf())
    doc[0].add_freetext_annot(pymupdf.Rect(50, 200, 200, 230), "ANCIEN")
    opened(doc.tobytes())
    (it,) = items()
    assert it["fixed"] and it["text"] == "ANCIEN"
    refused("annoter_fixed_text", annoter.change, it["id"], rev(), text="NOUVEAU")
    annoter.remove([it["id"]], rev(), comment_only=True)
    assert items() == []


def test_a_comment_over_two_pages_leaves_both():
    opened(e88_pdfs.lesson_pdf(2))
    ids = annoter.comment("Revoir", rev(), boxes("systole") + boxes("systole", page=1))
    annoter.highlight(boxes("valve", page=1), revision=rev())
    annoter.remove([ids[0]], rev(), comment_only=True)
    assert [it["excerpt"] for it in items()] == ["valve"]
    document.undo()
    assert len(items()) == 3
