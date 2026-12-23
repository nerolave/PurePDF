"""The conversion to Word in a process of its own (app/engine/word.py, 2026-12-23).

A form of 27 pages took more than four minutes to open in Word, said nothing, could not be stopped
and kept the editor from closing. The conversion is now quicker with the very same file, tells its
phases, and stops at once.
"""

import io
import os
import subprocess
import sys
import threading
import time
import zipfile

import pymupdf
import pytest

from app.engine import convert, document, partage, word
from app.engine.document import DocumentError


def _form(pages: int = 2, rows: int = 14) -> bytes:
    """Tables with colours, text and pictures: what the quick comparisons read."""
    doc = pymupdf.open()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 30), False)
    pix.set_rect(pix.irect, (200, 60, 20))
    for number in range(pages):
        page = doc.new_page()
        page.insert_text((60, 50), f"Recueil d'informations, page {number + 1}", fontsize=14)
        for row in range(rows):
            y = 80 + 34 * row
            for col, x in enumerate((60, 200, 340)):
                cell = pymupdf.Rect(x, y, x + 140, y + 34)
                page.draw_rect(cell, color=(0, 0, 0), fill=(0.9, 0.95, 1) if row % 2 else None, width=0.7)
                page.insert_text((x + 5, y + 14), f"case {row}.{col}", fontsize=9)
                page.insert_text((x + 5, y + 27), "une valeur", fontsize=8)
        page.insert_image(pymupdf.Rect(400, 20, 460, 60), pixmap=pix)
        page.insert_image(pymupdf.Rect(480, 20, 540, 60), pixmap=pix)
    return doc.tobytes()


def _parts(docx: bytes) -> dict:
    with zipfile.ZipFile(io.BytesIO(docx)) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def _plain(data: bytes, folder) -> bytes:
    """The conversion of pdf2docx as it is, in another process: nothing quickened."""
    (folder / "in.pdf").write_bytes(data)
    subprocess.run([sys.executable, "-W", "ignore", "-c",
                    "import sys; from pdf2docx import Converter; c = Converter(sys.argv[1]); c.convert(sys.argv[2])",
                    str(folder / "in.pdf"), str(folder / "out.docx")], check=True, capture_output=True)
    return (folder / "out.docx").read_bytes()


def test_the_quick_conversion_writes_the_very_same_file(tmp_path):
    data = _form()
    assert _parts(word.convert(data, lambda *_: None)) == _parts(_plain(data, tmp_path))


GROUPS = """
import random, sys
import pymupdf
from pdf2docx.common.Collection import Collection
from pdf2docx.common import constants
from pdf2docx.common.Element import Element
from pdf2docx.shape import Shapes
from pdf2docx.common.share import IText, TextDirection
from app.engine import word

class Box(Element, IText):
    text_direction = TextDirection.LEFT_RIGHT

draw = random.Random(7)
def some(n):
    out = []
    for _ in range(n):
        x, y = draw.choice((0, 0, draw.uniform(0, 500))), draw.uniform(0, 700)
        w, h = draw.choice((0, 3, draw.uniform(0, 200))), draw.choice((0, draw.uniform(0, 40)))
        line = Box({"bbox": (x, y, x + w, y + h)})
        line.text_direction = draw.choice((TextDirection.LEFT_RIGHT, TextDirection.BOTTOM_TOP))
        line.color = draw.choice((1, 2))
        out.append(line)
    return out

sets = [some(n) for n in (0, 1, 2, 25, 60, 90)]
def read():
    said = []
    for lines in sets:
        name = {id(e): i for i, e in enumerate(lines)}
        told = lambda groups: said.append([[name[id(e)] for e in g] for g in groups])
        for factor in (0.0, 0.1, 0.5):
            for direction in (False, True):
                told(Collection(lines).group_by_columns(factor, True, direction))
                told(Collection(lines).group_by_rows(factor, False, direction))
        told(Collection(lines).group_by_physical_rows())
        told(Collection(lines).group(lambda a, b: a.get_main_bbox(b, threshold=0.5)))
        touch = lambda a, b: a.color == b.color and a.bbox.intersects(b.get_expand_bbox(constants.TINY_DIST))
        told(Shapes.Collection(lines).group(touch))
    return said
before = read()
word._quick_groups()
assert Shapes.Collection is not Collection
assert read() == before
print(sum(len(g) for g in before))
"""


def test_the_quick_groups_are_the_groups_of_pdf2docx():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", GROUPS], cwd=root, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[-2000:]
    assert int(done.stdout.split()[-1]) > 200


def test_the_four_phases_are_told_page_by_page():
    told = []
    word.convert(_form(3, 6), lambda *said: told.append(said))
    assert [phase for phase in word.PHASES if any(s[0] == phase for s in told)] == list(word.PHASES)
    order = [word.PHASES.index(phase) for phase, _done, _total in told]
    assert order == sorted(order)
    assert all(0 <= done < total or (done, total) == (0, 0) for _phase, done, total in told)


def test_giving_up_ends_the_child_at_once():
    class Enough(Exception):
        pass

    def step(phase, done, total):
        if total:
            raise Enough

    import multiprocessing
    with pytest.raises(Enough):
        word.convert(_form(12, 18), step)
    assert not [child for child in multiprocessing.active_children() if child.name == "share"]


def test_a_share_with_word_stops_within_a_second_and_leaves_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(partage, "_base", lambda: str(tmp_path / "PurePDF-partage"))
    monkeypatch.setattr(partage, "_home", None)
    document.open_bytes(_form(25, 18), "long.pdf")
    got = {}

    def share():
        try:
            with partage.alone():
                partage.prepare("word")
        except DocumentError as error:
            got["code"], got["at"] = error.code, time.monotonic()

    work = threading.Thread(target=share)
    work.start()
    while not partage.progress()["total"] and work.is_alive():
        time.sleep(0.02)
    assert partage.progress()["phase"] in word.PHASES
    asked = time.monotonic()
    # the document answers meanwhile: it can be read, saved and closed
    with document.locked() as doc:
        assert doc.page_count == 25
    assert time.monotonic() - asked < 1
    partage.cancel()
    work.join(10)
    if partage._held:
        partage._held.close()
    assert got["code"] == "share_cancelled" and got["at"] - asked < 2
    assert not [p for p in tmp_path.rglob("*.docx")]


def test_a_failure_of_the_child_is_told(tmp_path, monkeypatch):
    document.open_bytes(_form(1, 2), "a.pdf")
    monkeypatch.setattr(convert.word, "convert", lambda data, step: word.run(_broken, (), step, ("lecture", 0, 0)))
    with pytest.raises(DocumentError) as err:
        convert.pdf_to_word(str(tmp_path / "a.docx"))
    assert err.value.code == "write_failed" and "no way" in str(err.value)
    assert os.listdir(tmp_path) == []


def _broken(_say):
    raise ValueError("no way")
