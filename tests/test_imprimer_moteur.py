"""The window « Imprimer », engine side: the layout of the sheets, the preview, what the printer
receives (tests/fixtures/imprimantes.py: no real printer), and the DEVMODE given to Windows."""

from __future__ import annotations

import base64
import os
import threading

import pymupdf
import pytest

from app import imprimante_windows
from app.engine import annoter, document, imprimer
from app.engine.document import DocumentError
from fixtures import imprimantes as im

SHEET = {"id": 9, "size": im.A4, "margins": [12, 12, 12, 12]}


@pytest.fixture
def printers(monkeypatch):
    return im.install(monkeypatch)


def plan(count, size=(595, 842), **choices):
    s = imprimer.settings({"printer": "x", **choices})
    s["pages"] = list(range(count))
    return imprimer.layout(s, [list(size)] * count, lambda n: SHEET, "doc")


def pages(sides):
    return [[p["page"] for p in side["places"]] for side in sides]


def pdf(*sizes, marked=True) -> bytes:
    doc = pymupdf.open()
    for i, (w, h) in enumerate(sizes):
        page = doc.new_page(width=w, height=h)
        page.insert_text((60, 120), f"P{i + 1}", fontsize=60)
        if marked:   # a red mark at the top left corner, inside what every printer reaches
            page.draw_rect((30, 30, 60, 60), fill=(1, 0, 0), color=None)
    return doc.tobytes()


def opened(*sizes, **options):
    document.open_bytes(pdf(*sizes, **options), "essai.pdf")


def printed(printers, output=None, **choices):
    imprimer.start({"printer": im.LASER, **choices}, output)
    imprimer._job.thread.join(60)
    return imprimer.progress(), printers.jobs[-1] if printers.jobs else None


def shown(index=0, **choices):
    got = imprimer.preview({"printer": im.LASER, **choices}, index)
    return got, pymupdf.Pixmap(base64.b64decode(got["image"].split(",")[1]))


def corner(pix):
    """Where the red mark is: the corner of the picture (« tl », « bl »…)."""
    w, h = pix.width, pix.height
    red = [(x, y) for y in range(0, h, 4) for x in range(0, w, 4)
           if pix.pixel(x, y)[0] > 200 and pix.pixel(x, y)[1] < 60]
    assert red, "no red mark on the sheet"
    x, y = sum(p[0] for p in red) / len(red), sum(p[1] for p in red) / len(red)
    return ("t" if y < h / 2 else "b") + ("l" if x < w / 2 else "r")


# ---- the layout ------------------------------------------------------------------------------

@pytest.mark.parametrize(("fit", "scale"), [("shrink", 571.2 / 595), ("fit", 571.2 / 595), ("actual", 1), ("custom", 0.5)])
def test_a_page_of_the_size_of_the_sheet(fit, scale):
    side, = plan(1, fit=fit, scale=50)
    place = side["places"][0]
    assert place["scale"] == pytest.approx(scale, abs=0.001)
    cx, cy = (place["rect"][0] + place["rect"][2]) / 2, (place["rect"][1] + place["rect"][3]) / 2
    assert (cx, cy) == (pytest.approx(im.A4[0] / 2), pytest.approx(im.A4[1] / 2))


def test_a_small_page_grows_only_when_asked():
    assert plan(1, (300, 300), fit="shrink")[0]["places"][0]["scale"] == 1
    assert plan(1, (300, 300), fit="fit")[0]["places"][0]["scale"] > 1.8


def test_a_landscape_page_lays_the_sheet_down():
    side, = plan(1, (842, 595))
    assert side["landscape"] and side["size"] == im.A4[::-1]
    assert not plan(1, (842, 595), orientation="portrait")[0]["landscape"]


def test_several_pages_on_a_sheet_and_their_order():
    two = plan(5, mode="multiple", cols=2, rows=1, swap=True)
    assert pages(two) == [[0, 1], [2, 3], [4]] and two[0]["landscape"]
    # two landscape pages go one above the other, on a sheet held upright
    lying = plan(2, (842, 595), mode="multiple", cols=2, rows=1, swap=True)[0]
    assert not lying["landscape"] and lying["places"][0]["rect"][1] < lying["places"][1]["rect"][1]

    def ranks(order):
        side, = plan(4, mode="multiple", cols=2, rows=2, order=order)
        mid = side["size"][0] / 2, side["size"][1] / 2
        return ["tb"[p["rect"][1] > mid[1] - 9] + "lr"[p["rect"][0] > mid[0] - 9] for p in side["places"]]
    assert ranks("horizontal") == ["tl", "tr", "bl", "br"]
    assert ranks("horizontal_reversed") == ["tr", "tl", "br", "bl"]
    assert ranks("vertical") == ["tl", "bl", "tr", "br"]
    assert ranks("vertical_reversed") == ["tr", "br", "tl", "bl"]


@pytest.mark.parametrize("count", [1, 4, 5, 8, 13])
def test_a_booklet_reads_in_order_once_folded(count):
    sides = plan(count, mode="booklet", duplex="short")
    assert len(sides) == 2 * -(-count // 4)
    left, right = [], []
    for i in range(0, len(sides), 2):
        for face, side in (("front", sides[i]), ("back", sides[i + 1])):
            fold = side["size"][0] / 2
            on = {"left" if p["rect"][2] <= fold + 0.01 else "right": p["page"] for p in side["places"]}
            for hand in ("left", "right"):
                assert hand not in on or any(abs(e - fold) < 0.01 for p in side["places"] for e in p["rect"][::2])
            # reading from the cover: the right half of the front, then the left half of its back
            if face == "front":
                left.append(on.get("right"))
                right.append(on.get("left"))
            else:
                left.append(on.get("left"))
                right.append(on.get("right"))
    read = left + right[::-1]
    assert [n for n in read if n is not None] == list(range(count))


def test_the_faces_and_the_binding_of_a_booklet():
    both = pages(plan(8, mode="booklet", duplex="short"))
    assert both == [[7, 0], [1, 6], [5, 2], [3, 4]]
    assert pages(plan(8, mode="booklet", faces="front")) == [both[0], both[2]]
    assert pages(plan(8, mode="booklet", faces="back")) == [both[1], both[3]]
    assert pages(plan(8, mode="booklet", duplex="short", binding="right")) == [p[::-1] for p in both]


@pytest.mark.parametrize("overlap", [0, 5, 20])
def test_the_tiles_of_a_poster_cover_the_whole_page(overlap):
    sides = plan(1, mode="poster", poster_scale=200, overlap=overlap)
    seen = []
    for side in sides:
        p = side["places"][0]
        x0, y0, s = p["rect"][0], p["rect"][1], p["scale"]
        c = [max(p["clip"][0], p["rect"][0]), max(p["clip"][1], p["rect"][1]),
             min(p["clip"][2], p["rect"][2]), min(p["clip"][3], p["rect"][3])]
        assert p["clip"][0] >= side["area"][0] and p["clip"][3] <= side["area"][3]
        seen.append([(c[0] - x0) / s, (c[1] - y0) / s, (c[2] - x0) / s, (c[3] - y0) / s])
    for x in range(5, 595, 45):
        for y in range(5, 842, 45):
            assert any(a <= x <= c and b <= y <= d for a, b, c, d in seen), (x, y)


def test_the_last_sheet_first_keeps_the_two_faces_of_a_sheet_together():
    assert pages(plan(3, reverse=True)) == [[2], [1], [0]]
    assert pages(plan(3, reverse=True, duplex="long")) == [[2], [], [0], [1]]


def test_another_paper_starts_another_sheet():
    s = imprimer.settings({"printer": "x", "duplex": "long"})
    s["pages"] = [0, 1, 2]
    a3 = {"id": 8, "size": im.A3, "margins": [12] * 4}
    sides = imprimer.layout(s, [[595, 842], [842, 1190], [595, 842]], lambda n: a3 if n == 1 else SHEET)
    assert [(x["paper"], len(x["places"])) for x in sides] == [(9, 1), (9, 0), (8, 1), (8, 0), (9, 1)]


def test_the_paper_of_a_page():
    papers = [{"id": 9, "size": im.A4}, {"id": 8, "size": im.A3}, {"id": 1, "size": [612, 792]}]
    mm = 72 / 25.4
    assert imprimer.nearest_paper([209.5 * mm, 296.7 * mm], papers) == 9
    assert imprimer.nearest_paper([297 * mm, 210 * mm], papers) == 9
    assert imprimer.nearest_paper([300, 300], papers) is None


@pytest.mark.parametrize("bad", [
    {"copies": 0}, {"copies": 1.5}, {"copies": True}, {"scale": float("nan")}, {"scale": "100"}, {"cols": 11},
    {"mode": "other"}, {"border": 1}, {"unknown": 1}, {"pages": [1.0]}, {"paper": "A4"}, {"overlap": -1}])
def test_settings_out_of_bounds_are_refused(bad):
    with pytest.raises(DocumentError):
        imprimer.settings({"printer": "x", **bad})


# ---- the preview and the sheets ----------------------------------------------------------------

@pytest.mark.parametrize("choices", [
    {}, {"fit": "actual"}, {"mode": "multiple", "cols": 2, "rows": 2, "border": True}, {"mode": "booklet", "duplex": "long"},
    {"mode": "poster", "poster_scale": 150}, {"gray": True, "light": True}, {"quality": "normal"}])
def test_the_preview_is_what_comes_out(printers, choices):
    opened((595, 842), (842, 595), (595, 842))
    for page in document._s.doc:      # a large mark, in one corner: a sheet turned wrong is far off
        page.draw_rect((47, 47, 337, 337), fill=(0.8, 0, 0), color=None)
    state, job = printed(printers, **choices)
    assert state["state"] == "done" and job.state == "done" and state["done"] == len(job.pages) == state["total"]
    for i, sheet in enumerate(job.pages[:3]):
        got, seen = shown(i, **choices)
        lying = got["ratio"] > 1
        w, h = sheet.width, sheet.height
        far = 0
        for a in range(5, 100, 6):
            for b in range(5, 100, 6):
                x, y = seen.width * a // 100, seen.height * b // 100
                px, py = (w * b // 100, h - 1 - h * a // 100) if lying else (w * a // 100, h * b // 100)
                far += max(abs(p - q) for p, q in zip(seen.pixel(x, y), sheet.pixel(px, py), strict=False)) > 90
        assert far <= 5, f"side {i}: {far} points of 256 differ"


def test_a_landscape_page_is_turned_on_paper_and_upright_in_a_file(printers, tmp_path):
    opened((842, 595))
    _, job = printed(printers)
    assert job.pages[0].width < job.pages[0].height and corner(job.pages[0]) == "bl"
    _, job = printed(printers, str(tmp_path / "a.pdf"), printer=im.FILE)
    assert job.pages[0].width > job.pages[0].height and corner(job.pages[0]) == "tl"


def test_a_rotated_page_prints_as_it_is_shown(printers):
    doc = pymupdf.open("pdf", pdf((595, 842)))
    doc[0].set_rotation(180)
    document.open_bytes(doc.tobytes(), "essai.pdf")
    _, job = printed(printers)
    assert corner(job.pages[0]) == "br"


def test_a_page_whose_box_starts_elsewhere(printers):
    doc = pymupdf.open("pdf", pdf((900, 1200)))
    doc[0].draw_rect((330, 330, 380, 380), fill=(1, 0, 0), color=None)
    doc[0].set_cropbox(pymupdf.Rect(300, 300, 700, 900))
    document.open_bytes(doc.tobytes(), "essai.pdf")
    _, job = printed(printers)
    assert corner(job.pages[0]) == "tl"


def test_only_lost_ink_is_worth_a_word(printers):
    opened((595, 842))
    assert shown(fit="actual")[0]["cut"] is False      # the edge of the page is white
    assert shown(mode="multiple")[0]["cut"] is False
    doc = pymupdf.open("pdf", pdf((595, 842)))
    doc[0].draw_rect((0, 0, 595, 40), fill=(0, 0, 1), color=None)
    document.open_bytes(doc.tobytes(), "essai.pdf")
    assert shown(fit="actual")[0]["cut"] is True
    assert shown()[0]["cut"] is False
    opened((1200, 1700))                                # what is off the sheet counts too
    document._s.doc[0].insert_text((1000, 1600), "loin", fontsize=60)
    assert shown(fit="actual")[0]["cut"] is True


def test_copies_by_the_printer_or_by_the_application(printers):
    opened((595, 842), (595, 842))
    _, job = printed(printers, copies=3)
    assert len(job.pages) == 2 and (job.want["copies"], job.want["collate"]) == (3, True)
    for collate, order in ((True, [0, 1] * 3), (False, [0, 0, 0, 1, 1, 1])):
        opened((595, 842), (842, 595))
        _, job = printed(printers, printer=im.SIMPLE, copies=3, collate=collate)
        assert job.want["copies"] == 1
        assert [0 if corner(p) == "tl" else 1 for p in job.pages] == order


def test_the_choices_given_to_the_driver(printers):
    opened((595, 842))
    _, job = printed(printers, duplex="short", gray=True, bin=1, paper=8)
    assert {k: job.want[k] for k in ("duplex", "color", "bin", "paper")} == {"duplex": "short", "color": False, "bin": 1, "paper": 8}
    assert job.title == "essai.pdf"
    _, job = printed(printers, mode="booklet", duplex="long")
    assert job.want["duplex"] == "short"    # a booklet turns on its short edge
    with pytest.raises(DocumentError) as no:
        printed(printers, printer=im.SIMPLE, duplex="long")
    assert no.value.code == "print_no_duplex"


def test_the_paper_follows_the_page(printers):
    opened((595, 842), (842, 1190), (300, 300))
    _, job = printed(printers, paper="page")
    assert job.papers == [9, 8, 9]


def test_parity_and_pages(printers):
    opened(*[(595, 842)] * 5)
    assert shown(subset="even")[0]["sides"] == 2
    assert shown(pages=[4, 0])[0]["pages"] == [0]
    for bad, code in (({"pages": [0], "subset": "even"}, "print_no_page"), ({"pages": [5]}, "bad_pages"), ({"pages": []}, "bad_pages"),
                      ({"revision": 99}, "stale_revision"), ({"printer": "absent"}, "printer_unknown")):
        with pytest.raises(DocumentError) as no:
            shown(**bad)
        assert no.value.code == code


def test_the_comments(printers):
    opened((595, 842), (595, 842), marked=False)
    annoter.comment("Un <b> & deux\nlignes", point={"page": 1, "x": 300, "y": 400})
    plain, without = shown(1)
    assert plain["sides"] == 2
    got, numbered = shown(1, comments="numbered")
    assert got["sides"] == 3 and got["printed"] == 2
    assert numbered.samples != without.samples, "the number of the comment is on its page"
    last, texts = shown(2, comments="numbered")
    assert last["pages"] == [2] and last["count"] == 2 and min(texts.samples) < 100
    with pymupdf.open("pdf", imprimer._notes_kept["notes"]["list"]) as sheets:
        said = sheets[0].get_text()
    assert "Un <b> & deux" in said and "Page 2" in said


def test_highlights_go_with_the_page_alone_or_not(printers):
    opened((595, 842), marked=False)
    document._s.doc[0].add_highlight_annot((50, 60, 200, 130))
    assert shown()[1].samples != shown(comments="none")[1].samples


def test_a_protected_document_prints_and_stays_protected(printers):
    data = pymupdf.open("pdf", pdf((595, 842))).tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="ouvre", owner_pw="maitre")
    document.open_bytes(data, "essai.pdf", password="ouvre")
    state, job = printed(printers)
    assert state["state"] == "done" and corner(job.pages[0]) == "tl"
    assert document._s.doc.metadata["encryption"]


def test_a_printing_changes_nothing_in_the_document(printers):
    opened((595, 842))
    before = document.info()
    printed(printers, comments="numbered", mode="poster")
    assert document.info() == before


# ---- refusals, cancelling, files ------------------------------------------------------------

def test_a_refusal_of_the_printer_is_said(printers):
    opened((595, 842))
    printers.refuse = "printer_refused"
    state, _ = printed(printers)
    assert state["state"] == "failed" and state["error"]["error"] == "printer_refused"
    printers.refuse = "print_given_up"      # « Annuler » in a window of the driver
    assert printed(printers)[0]["state"] == "cancelled"


def test_cancel_stops_between_two_sheets_and_gives_the_job_up(printers):
    opened(*[(595, 842)] * 30)
    printers.slow = 0.05
    imprimer.start({"printer": im.LASER})
    with pytest.raises(DocumentError) as no:
        imprimer.start({"printer": im.LASER})
    assert no.value.code == "print_busy"
    imprimer.cancel()
    imprimer._job.thread.join(30)
    assert imprimer.progress()["state"] == "cancelled"
    assert printers.jobs[-1].state == "aborted" and len(printers.jobs[-1].pages) < 30


def test_a_file_is_replaced_once_the_new_one_is_whole_and_never_before(printers, tmp_path):
    opened((595, 842))
    target = tmp_path / "contrat.pdf"
    target.write_bytes(b"the only copy")

    def ended():
        imprimer.start({"printer": im.FILE}, str(target), True)
        imprimer._job.thread.join(30)
        assert [p.name for p in tmp_path.iterdir()] == ["contrat.pdf"], "a file written apart stays behind"
        return imprimer.progress()

    printers.refuse = "printer_refused"
    assert ended()["state"] == "failed" and target.read_bytes() == b"the only copy"
    printers.refuse = None
    with open(target, "rb"):      # held by another program
        assert ended()["error"]["error"] == "print_no_write"
    assert target.read_bytes() == b"the only copy"
    printers.cut = True           # the job was removed from the queue of Windows
    assert ended()["error"]["error"] == "print_failed" and target.read_bytes() == b"the only copy"
    printers.cut = False
    assert ended()["state"] == "done" and target.read_bytes().startswith(b"%PDF")


def _slowly(seconds):
    imprimer.time.sleep(seconds)


def test_a_silent_printer_does_not_silence_the_one_chosen_after_it(monkeypatch):
    # a true child: the reading of the second printer waits behind the first, ended for its silence
    imprimer._end_pool()
    monkeypatch.setattr(imprimante_windows, "describe", abs)     # what crosses to the child is the function
    said = {}

    def ask(name, fn, value, wait):
        try:
            said[name] = imprimer._call(fn, value, wait=wait)
        except DocumentError as error:
            said[name] = error.code

    try:
        assert imprimer._call(abs, -1) == 1                      # the child is up
        first = threading.Thread(target=ask, args=("silent", _slowly, 60, 2))
        first.start()
        imprimer.time.sleep(0.5)
        others = [threading.Thread(target=ask, args=(n, fn, -5, 20)) for n, fn in (("read", abs), ("sheet sent", int))]
        for t in others:
            t.start()
        for t in (first, *others):
            t.join(30)
        assert said == {"silent": "printer_silent", "read": 5, "sheet sent": "printer_silent"}
    finally:
        imprimer._end_pool()


def test_a_page_that_holds_in_wide_margins_is_moved_into_what_is_reached():
    sheet = {"id": 9, "size": [595, 842], "margins": [12, 12, 12, 60]}
    s = imprimer.settings({"printer": "x"})
    side = imprimer._whole_pages(s, [0], [[500, 765]], lambda n: sheet)[0]
    place = side["places"][0]
    assert place["scale"] == 1 and place["rect"][1] >= 12 and place["rect"][3] <= 842 - 60 + 1e-6


def test_the_file_of_a_printer_that_writes_one(printers, tmp_path):
    source = tmp_path / "source.pdf"
    source.write_bytes(pdf((595, 842)))
    document.open_path(str(source))
    target = tmp_path / "sortie.pdf"
    state, job = printed(printers, str(target), printer=im.FILE)
    assert state["state"] == "done" and target.exists()
    # written beside, then put in its place
    assert os.path.dirname(job.output) == str(tmp_path) and job.output != str(target) and not os.path.exists(job.output)
    for output, printer, code in ((None, im.FILE, "print_file_needed"), (str(target), im.LASER, "bad_request"),
                                  (str(target), im.FILE, "file_exists"), (str(source), im.FILE, "is_current_document"),
                                  (str(tmp_path / "a.txt"), im.FILE, "wrong_extension")):
        with pytest.raises(DocumentError) as no:
            imprimer.start({"printer": printer}, output)
        assert no.value.code == code
    assert source.read_bytes().startswith(b"%PDF")


# ---- Windows ----------------------------------------------------------------------------------

def test_no_printer_is_reached_by_the_tests():
    assert os.environ["EDITEUR_PDF_IMPRIMANTES"] == "aucune"
    assert imprimer.printers() == {"direct": False, "printers": [], "default": None}


def test_a_refusal_crosses_from_the_child_to_the_server():
    import pickle

    error = pickle.loads(pickle.dumps(imprimante_windows.PrinterError("printer_gone", "OpenPrinter: 5")))
    assert (error.code, str(error)) == ("printer_gone", "OpenPrinter: 5")


@pytest.mark.skipif(not imprimante_windows.WINDOWS, reason="the printers of Windows")
def test_the_public_part_of_the_settings_of_a_driver():
    f = imprimante_windows._DevMode()
    f.fields = imprimante_windows._FORM | imprimante_windows._PAPER
    f.paper = 9
    imprimante_windows._changer({"paper": 9})(f)
    assert f.fields & imprimante_windows._FORM, "the paper of now is left as the driver wrote it"
    imprimante_windows._changer({"paper": 8, "duplex": "short", "color": False, "copies": 2, "collate": True, "bin": 258})(f)
    assert (f.paper, f.duplex, f.color, f.copies, f.collate, f.bin, f.orientation) == (8, 3, 1, 2, 1, 258, 1)
    assert not f.fields & imprimante_windows._FORM


@pytest.mark.skipif(os.environ.get("EDITEUR_PDF_ESSAI_IMPRESSION") != "1",
                    reason="prints for real to « Microsoft Print to PDF », which then becomes the printer by default")
def test_the_whole_chain_to_a_real_file(monkeypatch, tmp_path):
    name = "Microsoft Print to PDF"
    monkeypatch.setenv("EDITEUR_PDF_IMPRIMANTES", name)
    opened((595, 842), (842, 595))
    target = tmp_path / "réel.pdf"
    target.write_bytes(b"the one before")
    imprimer.start({"printer": name, "copies": 2}, str(target), True)
    imprimer._job.thread.join(60)
    assert imprimer.progress()["state"] == "done"      # said once the file is whole, never before
    assert [p.name for p in tmp_path.iterdir()] == ["réel.pdf"]
    with pymupdf.open(target) as doc:
        assert [p.rect.width > p.rect.height for p in doc] == [False, True, False, True]
        assert all(corner(p.get_pixmap(dpi=60)) == "tl" for p in doc)
