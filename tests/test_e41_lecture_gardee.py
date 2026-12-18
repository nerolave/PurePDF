"""Step 41: the read of a scanned page is kept while the image of its page does not change.

The OCR is replaced by a function of the image only (``_fake_read``): the page received is
rendered as the child of the OCR renders it (``ocr.DPI``, grey, no annotations) and its words are
drawn from the digest of its pixels, its tables from its lines (``selection._scan_grids``), never
from the bytes of the PDF, which change from a revision to another. Every call is counted: that
count is the number of reads given to the process of the OCR (recette 41, points 1 to 7 and 9).
"""

from __future__ import annotations

import hashlib

import pymupdf
import pytest

from app.engine import document, ocr, pages, selection, structure
from fixtures import e41_pdfs as F

SMALL = (300, 424)  # pages smaller than A4: the fake OCR renders them at ocr.DPI


def _fake_read(data: bytes, tessdata: str) -> dict:
    with pymupdf.open("pdf", data) as doc:
        page = doc[0]
        rect = page.rect
        pix = page.get_pixmap(dpi=ocr.DPI, colorspace=pymupdf.csGRAY, alpha=False, annots=False)
    sx, sy = rect.width / pix.width, rect.height / pix.height
    grids, _ = selection._scan_grids(pix)
    digest = hashlib.sha1(pix.samples).hexdigest()
    words = [((20.0, 20.0, 120.0, 34.0), "w" + digest[:8]), ((20.0, 40.0, 120.0, 54.0), "v" + digest[8:16])]
    # a word in the first cell of each table, so that its rows carry text
    for g in grids:
        x0, y0 = g["xs"][0] * sx, g["ys"][0] * sy
        words.append(((x0 + 2, y0 + 2, x0 + 40, y0 + 12), "c" + digest[16:20]))
    return {"words": words,
            "grids": [{"xs": [x * sx for x in g["xs"]], "ys": [y * sy for y in g["ys"]]} for g in grids]}


@pytest.fixture
def reads(monkeypatch):
    """The list of the reads given to the (fake) OCR, the languages taken as there."""
    calls: list[str] = []

    def counted(data: bytes, tessdata: str) -> dict:
        got = _fake_read(data, tessdata)
        calls.append(got["words"][0][1])
        return got

    monkeypatch.setattr(selection, "_read_apart", counted)
    monkeypatch.setattr(ocr, "status", lambda: {"available": True, "folder": "fake", "missing": [],
                                                "variable": None})
    return calls


def _open(data: bytes, name: str = "scan.pdf") -> None:
    document.close()
    document.open_bytes(data, name=name)


def _read_all() -> None:
    for n in selection.scans()["pages"]:
        selection.read_scan(n)


def _words(n: int) -> list[str]:
    return [w[5] for w in selection.layer(n)["words"]]


def _state() -> list:
    """Everything the selection gives of every page: layer words, text of the document, tables."""
    with document.locked() as doc:
        count = doc.page_count
    out = [selection.document_text()["text"], selection.scans()["pages"]]
    for n in range(count):
        layer = selection.layer(n)
        out.append((n, layer["scan"], layer["words"], selection.tables(n)["tables"]))
    return out


def _reference() -> list:
    """The same state, from an engine whose kept reads are dropped: every page read again."""
    for read in selection._reads.values():
        read["doc"].close()
    selection._reads.clear()
    _read_all()
    return _state()


# ---- point 1 and 2: an operation that leaves an image reads nothing again ------------------

def _op_rotate_other():
    pages.rotate([4], 90)
    return [0, 1, 2, 3, None, 5]  # the page of each new number (None: an image changed)


def _op_delete_other():
    pages.delete([1])
    return [0, 2, 3, 4, 5]


def _op_move():
    pages.move([4, 5], 0)
    return [4, 5, 0, 1, 2, 3]


def _op_insert_blank():
    pages.insert([(F.blank_pdf(), "blank.pdf")], None, 2)
    return [0, 1, 2, "blank", 3, 4, 5]


def _op_save(tmp_path):
    document.save(str(tmp_path / "saved.pdf"), overwrite=True)
    return [0, 1, 2, 3, 4, 5]


@pytest.mark.parametrize("operation", ["rotate_other", "delete_other", "move", "insert_blank", "save"])
def test_an_operation_that_leaves_the_images_reads_nothing_again(reads, tmp_path, operation):
    _open(F.scan_pdf(6, size=SMALL))
    _read_all()
    assert len(reads) == 6
    before = [_words(n) for n in range(6)]
    assert len({tuple(w) for w in before}) == 6  # six distinct images, six distinct reads
    fn = {"rotate_other": _op_rotate_other, "delete_other": _op_delete_other, "move": _op_move,
          "insert_blank": _op_insert_blank, "save": lambda: _op_save(tmp_path)}[operation]
    order = fn()
    changed = [n for n, old in enumerate(order) if old is None]
    assert selection.scans()["pages"] == changed
    for n, old in enumerate(order):
        if isinstance(old, int):
            assert selection.layer(n)["scan"] == "read"
            assert _words(n) == before[old]  # the read follows its page under its new number
        elif old == "blank":
            assert selection.layer(n)["scan"] is None and _words(n) == []
    assert len(reads) == 6  # no OCR for a page whose image is unchanged
    _read_all()
    assert len(reads) == 6 + len(changed)


# ---- point 3: an operation that changes an image reads that page again, and it alone -------

def _paint_over(n: int) -> None:
    """What a correction of a scanned word does to the page: its image painted over (no text)."""
    def paint(doc):
        page = doc[n]
        page.draw_rect(pymupdf.Rect(20, 20, 80, 34), color=(1, 1, 1), fill=(1, 1, 1))
    document.apply("fix", paint, label="Correction du scan")


def _redact(n: int) -> None:
    document.apply("mark", lambda doc: doc[n].add_redact_annot(pymupdf.Rect(20, 20, 120, 60)))
    structure.apply_redactions(n, document.info()["revision"])


@pytest.mark.parametrize("change", ["rotate", "paint", "redact"])
def test_changing_the_image_of_a_page_reads_that_page_again_and_it_alone(reads, change):
    _open(F.scan_pdf(6, size=SMALL))
    _read_all()
    before = [_words(n) for n in range(6)]
    {"rotate": lambda: pages.rotate([2], 90), "paint": lambda: _paint_over(2), "redact": lambda: _redact(2)}[change]()
    assert selection.scans()["pages"] == [2]
    assert selection.layer(2)["scan"] == "pending" and _words(2) == []
    _read_all()
    assert len(reads) == 7
    assert _words(2) != before[2]  # read from its new image
    assert [_words(n) for n in (0, 1, 3, 4, 5)] == [before[n] for n in (0, 1, 3, 4, 5)]


# ---- point 4: undo and redo find the reads again ------------------------------------------

def test_undo_and_redo_of_a_rotation_read_nothing_again(reads):
    _open(F.scan_pdf(6, size=SMALL))
    _read_all()
    before = [_words(n) for n in range(6)]
    pages.rotate([1], 90)
    _read_all()
    assert len(reads) == 7
    turned = _words(1)
    document.undo()
    assert selection.scans()["pages"] == []
    assert [_words(n) for n in range(6)] == before
    document.redo()
    assert selection.scans()["pages"] == []
    assert _words(1) == turned
    assert len(reads) == 7


# ---- point 5: a read is never served for another image ------------------------------------

def test_two_pages_one_word_apart_keep_two_reads(reads):
    _open(F.one_word_apart_pdf())
    selection.read_scan(0)
    assert selection.scans()["pages"] == [1]
    assert selection.layer(1)["words"] == []
    selection.read_scan(1)
    assert _words(0) != _words(1)
    assert reads == [_words(0)[0], _words(1)[0]]


def test_two_pages_of_one_image_keep_two_reads(reads):
    data = F.scan_pdf(lines=[["Une page en double"], ["Une page en double"]], size=SMALL)
    _open(data)
    selection.read_scan(0)
    assert selection.scans()["pages"] == [1]  # a page never read stays to read


def test_a_page_whose_word_is_corrected_is_not_served_its_old_read(reads):
    _open(F.scan_pdf(6, size=SMALL))
    _read_all()
    old = _words(3)
    _paint_over(3)
    assert selection.layer(3)["scan"] == "pending" and _words(3) == []
    selection.read_scan(3)
    assert _words(3) != old


def test_another_document_is_not_served_the_reads_of_the_first(reads):
    _open(F.scan_pdf(lines=[["Premier document ouvert"], ["Page commune"]], size=SMALL))
    _read_all()
    _open(F.scan_pdf(lines=[["Second document ouvert"], ["Page commune"]], size=SMALL))
    assert selection.scans()["pages"] == [0, 1]
    assert selection.layer(0)["words"] == []
    assert selection._reads == {}


# ---- point 6: a read that ends after an operation is kept for the image it read ------------

def test_a_read_that_ends_after_a_rotation_is_kept_for_the_image_it_read(reads, monkeypatch):
    _open(F.scan_pdf(6, size=SMALL))
    counted = selection._read_apart

    def late(data, tessdata):
        got = counted(data, tessdata)
        pages.rotate([0], 90)  # the operation lands while the OCR reads
        return got

    monkeypatch.setattr(selection, "_read_apart", late)
    selection.read_scan(0)
    monkeypatch.setattr(selection, "_read_apart", counted)
    assert selection.layer(0)["scan"] == "pending"  # the turned image was never read
    assert selection.scans()["pages"] == [0, 1, 2, 3, 4, 5]
    selection.read_scan(0)
    turned = _words(0)
    document.undo()  # the image that was read: its read is there
    assert selection.layer(0)["scan"] == "read"
    assert _words(0)[0] == reads[0] and _words(0) != turned
    assert len(reads) == 2


# ---- point 9: the reads kept apart are bounded ------------------------------------------

def test_the_reads_kept_apart_are_bounded_and_their_copies_closed(reads, monkeypatch):
    monkeypatch.setattr(selection, "KEPT_APART", 2, raising=False)
    _open(F.scan_pdf(6, size=SMALL))
    _read_all()
    first = dict(selection._reads)
    assert len(first) == 6
    pages.rotate(None, 90)  # every image changes: six reads apart
    assert selection.scans()["pages"] == [0, 1, 2, 3, 4, 5]
    assert len(selection._reads) == 2
    dropped = [r for k, r in first.items() if k not in selection._reads]
    assert len(dropped) == 4 and all(r["doc"].is_closed for r in dropped)
    _read_all()
    assert len(selection._reads) == 8  # six of the current state, two apart
    kept = list(selection._reads.values())
    document.close()
    document.open_bytes(F.scan_pdf(6, size=SMALL), name="other.pdf")
    selection.scans()
    assert selection._reads == {} and all(r["doc"].is_closed for r in kept)


def test_closing_the_document_drops_every_read(reads):
    _open(F.scan_pdf(2, size=SMALL))
    _read_all()
    kept = list(selection._reads.values())
    document.close()
    document.open_bytes(F.scan_pdf(2, size=SMALL), name="scan.pdf")  # the same file again
    assert selection.scans()["pages"] == [0, 1]
    assert all(r["doc"].is_closed for r in kept)


# ---- point 7: the same answers as an engine without kept reads ----------------------------

def _annotate(n: int) -> None:
    document.apply("annot", lambda doc: doc[n].add_freetext_annot(pymupdf.Rect(150, 300, 290, 330),
                                                                   "Note ajoutée", fontsize=11))


def test_an_annotation_on_a_read_scan_is_in_its_text_without_a_new_ocr(reads):
    _open(F.scan_pdf(6, size=SMALL))
    _read_all()
    old = _words(2)
    _annotate(2)
    with document.locked() as doc:
        assert selection._is_scan(doc[2])  # still a scan: its read is kept
    kept = _state()
    assert len(reads) == 6  # the copy is made again from the words kept, no OCR
    assert old[0] in _words(2) and "ajoutée" in " ".join(_words(2))
    assert kept == _reference()


def test_every_state_of_a_scenario_answers_as_the_reference(reads, tmp_path):
    _open(F.scan_pdf(6, size=SMALL))
    steps = [
        lambda: pages.rotate([4], 90),
        lambda: pages.delete([1]),
        lambda: pages.move([3, 4], 0),
        lambda: pages.insert([(F.blank_pdf(), "blank.pdf")], None, 1),
        lambda: document.save(str(tmp_path / "s.pdf"), overwrite=True),
        lambda: _paint_over(0),
        lambda: _annotate(3),  # page 2 is the blank page here
        lambda: document.undo(),
        lambda: document.undo(),
        lambda: document.redo(),
        lambda: _redact(5),
        lambda: pages.rotate([2], 270),
    ]
    _read_all()
    for n, step in enumerate(steps):
        step()
        _read_all()
        kept = _state()
        assert kept == _reference(), f"after step {n}"
