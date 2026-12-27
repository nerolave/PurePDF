"""« Rendre le texte modifiable » read by an optional reader (2026-12-27): its lines are parted into
words, the conversion is one undo step, and nothing changes when the reader is missing, busy or
stopped. The readers are replaced: their lines are the true ones of the invented letter."""

from __future__ import annotations

import os
import threading
import time

import numpy as np
import pymupdf
import pytest

from app.engine import document, ia, ia_moteur, ia_pieces, ocr, scanedit
from app.engine.document import DocumentError
from fixtures import e05_pdfs, e35_pdfs


@pytest.fixture(autouse=True)
def languages(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    yield
    scanedit.cancel()
    scanedit.wait(60)
    document.close()


def page_lines(scan, change=None, least=0.99) -> list:
    """The lines of ``scan`` as ``ia_lecture.page_lines`` gives them, in the pixels of the picture."""
    k = 200 / 72
    font = pymupdf.Font(fontfile=os.path.join(e35_pdfs.FONTS, "cour.ttf"))
    out = []
    for text, (x, y) in scan.lines:
        w = font.text_length(text, 11)
        corners = [[x * k, (y - 9) * k], [(x + w) * k, (y - 9) * k], [(x + w) * k, (y + 3) * k], [x * k, (y + 3) * k]]
        out.append([corners, (change or {}).get(text, text), least, b"PNG" if least < ia.ASKED else None])
    return out


@pytest.fixture
def reader(monkeypatch):
    """``reader["lines"]``: what the small reader sees; ``["large"]``: the answers of the large one."""
    told = {"lines": [], "large": [], "hold": None, "installed": {"rapide", "poussee"}}

    def apart(reading, fn, *args):
        while told["hold"] is not None and not told["hold"].is_set():
            if reading.cancel.is_set():
                raise ia_moteur.Stopped()
            time.sleep(0.01)
        return [list(line) for line in told["lines"]]

    monkeypatch.setattr(ia_pieces, "reason", lambda: None)
    monkeypatch.setattr(ia_pieces, "installed", lambda mode: {"x": 1} if mode in told["installed"] else None)
    monkeypatch.setattr(ia_pieces, "check", lambda mode, names=None: {n: n for n in names or ()})
    monkeypatch.setattr(ia, "_apart", apart)
    monkeypatch.setattr(ia_moteur, "read", lambda *a: (told["large"].pop(0), True, True))
    monkeypatch.setattr(ia, "_now", None)
    monkeypatch.setattr(ocr, "ocr_lines_apart", lambda *a, **k: pytest.fail("the ordinary OCR was run"))
    return told


def opened(data: bytes) -> None:
    document.close()
    document.open_bytes(data, name="lettre.pdf")


def shown() -> list:
    with document.locked() as doc:
        return [w[4] for w in doc[0].get_text("words", sort=True)]


def test_the_lines_of_the_reader_become_text_and_one_undo_gives_the_scan_back(reader):
    scan = e35_pdfs.letter(200)
    reader["lines"] = page_lines(scan)
    opened(scan.data)
    job = scanedit.convert(scope="all", reader="rapide")
    assert job["state"] == "done", job
    assert job["reader"] == "rapide"
    right = sum(w in scan.words for w in shown())
    assert right >= 0.97 * len(scan.words), (right, len(scan.words), job)
    # each word at its place: the start of a line where the letter has it
    with document.locked() as doc:
        at = {w[4]: w[0] for w in doc[0].get_text("words")}
    text, (x, _y) = scan.lines[0]
    assert abs(at[text.split()[0]] - x) < 2
    assert not ia.busy()
    document.undo()
    assert shown() == []


def test_the_large_reader_is_asked_only_about_the_doubtful_lines_and_believed_near_the_small_one(reader):
    scan = e35_pdfs.letter(200)
    first, second = scan.lines[0][0], scan.lines[1][0]
    reader["lines"] = page_lines(scan)
    for n, (text, answer) in enumerate(((first.replace("Société", "Socíété"), first), (second, "A text made up of nothing"))):
        reader["lines"][n][1:] = [text, 0.7, b"PNG"]
        reader["large"].append(answer)
    opened(scan.data)
    job = scanedit.convert(scope="all", reader="poussee")
    assert job["state"] == "done", job
    words = shown()
    assert "Société" in words and "Socíété" not in words
    assert "made" not in words and "rue" in words
    assert reader["large"] == []


def test_a_layer_recognised_before_leaves_with_the_words_it_read(reader, monkeypatch):
    scan = e35_pdfs.letter(200)
    monkeypatch.undo()
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    opened(scan.data)
    ocr.recognise([0])
    for name, value in (("reason", lambda: None), ("installed", lambda mode: {"x": 1}),
                        ("check", lambda mode, names=None: {n: n for n in names or ()})):
        monkeypatch.setattr(ia_pieces, name, value)
    monkeypatch.setattr(ia, "_apart", lambda *a: page_lines(scan))
    job = scanedit.convert(scope="all", reader="rapide")
    assert job["state"] == "done", job
    words = shown()
    assert len(words) <= 1.03 * len(scan.words), "each word is read twice by the search"


@pytest.mark.parametrize("mode, code", [("rapide", "ia_not_installed"), ("autre", "ia_bad_request"), (3, "scanedit_bad_request")])
def test_refused_before_anything_starts(reader, mode, code):
    reader["installed"] = set()
    opened(e35_pdfs.letter(150).data)
    with pytest.raises(DocumentError) as e:
        scanedit.start(None, "all", mode)
    assert e.value.code == code
    assert not ia.busy()


def test_stopped_it_changes_nothing_and_frees_the_reader(reader):
    scan = e35_pdfs.letter(150)
    reader["hold"] = threading.Event()
    opened(scan.data)
    scanedit.start(None, "all", "rapide")
    assert ia.busy()   # no table is read and no file removed meanwhile
    with pytest.raises(DocumentError) as e:
        ia.remove("rapide")
    assert e.value.code == "ia_busy"
    scanedit.cancel()
    assert scanedit.wait(20)["state"] == "cancelled"
    assert not ia.busy()
    assert not document.info()["can_undo"] and shown() == []


def test_a_reader_that_breaks_says_so_and_changes_nothing(reader, monkeypatch):
    def broken(*_a):
        raise ia_moteur.EngineError("stopped")

    monkeypatch.setattr(ia, "_apart", broken)
    opened(e35_pdfs.letter(150).data)
    job = scanedit.convert(scope="all", reader="rapide")
    assert job["state"] == "failed" and job["error"]["error"] == "ia_engine_stopped"
    assert not ia.busy() and not document.info()["can_undo"]


def test_a_line_is_parted_at_its_blanks():
    ink = np.zeros(120, dtype=bool)
    for a, b in ((5, 12), (14, 30), (40, 62), (64, 75), (90, 115)):   # letters 2 apart, words 10 and 15 apart
        ink[a:b] = True
    assert scanedit._parted(ink, ["Total", "Prixxx", "Eura"]) == [(5, 30), (40, 75), (90, 115)]
    assert scanedit._parted(ink, ["Tout"]) == [(5, 115)]
    assert scanedit._parted(np.zeros(20, dtype=bool), ["a", "b"]) == []
    solid = np.ones(100, dtype=bool)   # no blank: shared by the width of the letters
    parts = scanedit._parted(solid, ["mmm", "iii"])
    assert len(parts) == 2 and parts[0][1] <= parts[1][0] and parts[0][1] > 50


@pytest.mark.parametrize("small, large, least, kept", [
    ("I'atelier ouvre le lundi", "l'atelier ouvre le lundi", 0.8, "l'atelier ouvre le lundi"),
    ("Lot (**)", "Lot {**}", 0.8, "Lot (**)"),
    ("OKDO", "The recycling logo", 0.3, "OKDO"),
])
def test_the_text_kept_of_two_readings(small, large, least, kept):
    assert ia.agreed(small, large, least)[0] == kept
