"""Reading a table by the optional readers: what they receive, their alarms, the routes.

The models are replaced here (``ia._apart`` and ``ia_moteur.read``): they are not in the repository.
Their real readings were measured by hand on scans (tmp/banc-ia, tmp/ia-essai)."""

from __future__ import annotations

import http.client
import json
import threading
import time

import pymupdf
import pytest

from app.engine import document, ia, ia_lecture, ia_moteur, ia_pieces
from app.engine.document import DocumentError
from app.mise_a_jour import UpdateError

BOX = [50, 50, 400, 200]


def pdf(hidden: str = "", rotate: int = 0) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=500, height=400)
    page.insert_text((60, 100), "Total 12,50")
    if hidden:
        page.insert_text((60, 150), hidden, render_mode=3)
    page.set_rotation(rotate)
    return doc.tobytes()


class Models:
    def __init__(self) -> None:
        self.given, self.png = [], []
        self.seen = {"quarters": 0, "lines": [["Total", 0.99], ["12,50", 0.99]], "png": b"PNG",
                     "rows": [["Total", "12,50"]], "drawn": [["Total", "12,50"]]}
        self.answer = ("<fcel>Total<fcel>12,50<nl>", True, True)
        self.hold: threading.Event | None = None

    def apart(self, reading, fn, *args):
        self.given.append((fn, args))
        while self.hold is not None and not self.hold.is_set():
            if reading.cancel.is_set():
                raise ia_moteur.Stopped()
            time.sleep(0.01)
        if fn is ia_lecture.find:
            return [[100.0, 100.0, 300.0, 200.0]]
        boxes = [[10.0 + 60 * n, 10.0, 60.0 + 60 * n, 30.0] for n in range(len(self.seen["lines"]))]
        return {"boxes": boxes, "size": [400, 200], "home": [[1, 0, 100], [0, 1, 50], [0, 0, 1]], **self.seen}

    def read(self, folders, png, step, told, cancelled):
        self.png.append(png)
        step("lecture")
        told(self.answer[0])
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture()
def models(monkeypatch):
    one = Models()
    monkeypatch.setattr(ia_pieces, "reason", lambda: None)
    monkeypatch.setattr(ia_pieces, "installed", lambda mode: {"x": 1})
    monkeypatch.setattr(ia_pieces, "check", lambda mode, names=None: {n: n for n in names})
    monkeypatch.setattr(ia, "_apart", one.apart)
    monkeypatch.setattr(ia_moteur, "read", one.read)
    monkeypatch.setattr(ia, "_now", None)
    document.open_bytes(pdf(), name="a.pdf")
    yield one
    if one.hold is not None:
        one.hold.set()
    if ia._now is not None:
        ia._now.ended.wait(10)


def ended() -> dict:
    end = time.monotonic() + 10
    while ia.busy():
        assert time.monotonic() < end
        time.sleep(0.01)
    return ia.state()


def read(mode: str = "poussee", rect=BOX) -> dict:
    ia.start("lecture", mode, 1, rect, None)
    return ended()


def test_a_reading_and_its_result(models):
    got = read()
    assert (got["phase"], got["error"], got["share"]) == ("finie", None, 1.0)
    result = got["result"]
    assert result["rows"] == [[{"text": "Total", "doubt": False}, {"text": "12,50", "doubt": False}]]
    where = result["places"][0][1][0]   # the second line, from the picture (200 dpi) to the points of the page
    assert [round(v, 1) for v in where[:2]] == [round((100 + 70) * 72 / 200, 1), round((50 + 10) * 72 / 200, 1)]
    assert (result["unsure"], result["doubts"], result["card"], result["rect"], result["page"]) == ([], 0, True, BOX, 1)


def test_nothing_is_written_in_the_document(models):
    before = document._require().tobytes(no_new_id=True)
    revision, modified = document._s.revision, document.is_modified()
    read()
    read("rapide")
    assert (document._s.revision, document.is_modified()) == (revision, modified)
    assert document._require().tobytes(no_new_id=True) == before


@pytest.mark.parametrize("mode", ["poussee", "rapide"])
def test_a_hidden_text_never_leaves(models, mode, caplog):
    """The readers get the pixels of the page: the same ones with and without the hidden text."""
    caplog.set_level(0)
    assert read(mode)["phase"] == "finie"
    document.open_bytes(pdf(hidden="CONFIDENTIEL-4471"), name="b.pdf", discard=True)
    assert "CONFIDENTIEL-4471" in document._require()[0].get_text()
    assert read(mode)["phase"] == "finie"
    (_, one), (_, other) = models.given
    assert one[1:] == other[1:]
    assert all(isinstance(a, (dict, tuple, bytes, list, bool)) for a in other)
    assert "CONFIDENTIEL" not in caplog.text and "12,50" not in caplog.text and "Total" not in caplog.text


def test_the_box_follows_the_page_as_displayed(models):
    document.open_bytes(pdf(rotate=90), name="b.pdf", discard=True)
    read(rect=[300, 480, 50, 20])
    _, (_, (high, wide), data, box, _) = models.given[0]
    assert len(data) == high * wide * 3 and high > wide
    scale = wide / 400
    assert box == pytest.approx([50 * scale, 20 * scale, 300 * scale, 480 * scale], rel=0.01)


def test_the_tables_of_a_page(models):
    ia.start("reperage", "poussee", 1, None, None)
    got = ended()["result"]
    assert got["tables"] == [[pytest.approx(v, abs=0.2) for v in (36, 36, 108, 72)]]


@pytest.mark.parametrize(("page", "rect", "revision", "code"), [
    (0, BOX, None, "no_such_page"), (2, BOX, None, "no_such_page"), (True, BOX, None, "ia_bad_request"),
    ("1", BOX, None, "ia_bad_request"), (1, None, None, "ia_bad_request"), (1, [1, 2, 3], None, "ia_bad_request"),
    (1, [0, 0, float("nan"), 10], None, "ia_bad_request"), (1, [600, 0, 900, 90], None, "ia_bad_request"),
    (1, [1, 1, 3, 90], None, "ia_bad_request"), (1, BOX, 99, "stale_revision"), (1, BOX, "1", "ia_bad_request"),
])
def test_a_wrong_request_starts_nothing(models, page, rect, revision, code):
    with pytest.raises(DocumentError) as told:
        ia.start("lecture", "poussee", page, rect, revision)
    assert told.value.code == code and models.given == [] and ia.state()["phase"] == "aucune"


def test_one_reading_at_a_time_and_its_cancel(models):
    models.hold = threading.Event()
    ia.start("lecture", "poussee", 1, BOX, None)
    with pytest.raises(DocumentError) as told:
        ia.start("lecture", "rapide", 1, BOX, None)
    assert told.value.code == "ia_busy"
    with pytest.raises(DocumentError) as told:
        ia.remove("poussee")
    assert told.value.code == "ia_busy"
    ia.cancel()
    got = ended()
    assert (got["phase"], got["result"], got["error"]) == ("annulee", None, None)


def test_a_document_closed_forgets_its_reading(models):
    read()
    document.close()
    assert ia.state() == {"id": 0, "phase": "aucune"}
    document.open_bytes(pdf(), name="a.pdf")
    models.hold = threading.Event()
    ia.start("lecture", "poussee", 1, BOX, None)
    kept = ia._now
    document.open_bytes(pdf(), name="b.pdf", discard=True)
    assert ia.state()["phase"] == "aucune"
    models.hold = None
    assert read("rapide")["phase"] == "finie", "the next document reads at once"
    assert kept.ended.is_set() and kept.result is None


def test_a_document_closed_just_after_its_picture_is_not_read(models, monkeypatch):
    """Closed between the picture and the start of the reading: nothing was there to stop, and the
    page of the document closed was read and given to the next one."""
    real = ia._picture

    def picture(*args):
        got = real(*args)
        document.open_bytes(pdf(), name="b.pdf", discard=True)
        return got
    monkeypatch.setattr(ia, "_picture", picture)
    with pytest.raises(DocumentError) as told:
        ia.start("lecture", "poussee", 1, BOX, None)
    assert told.value.code == "stale_revision"
    assert models.given == [] and ia.state()["phase"] == "aucune"


@pytest.mark.parametrize(("error", "code"), [
    (ia_moteur.EngineError("stopped"), "ia_engine_stopped"), (ia_moteur.EngineError("frozen"), "ia_engine_frozen"),
    (ia_moteur.EngineError("refused"), "ia_engine_refused"), (UpdateError("checksum", "x"), "ia_damaged"),
    (ValueError("Total 12,50"), "ia_failed"),
])
def test_a_failure_is_a_code_and_the_editor_goes_on(models, monkeypatch, error, code):
    def fail(*args):
        raise error
    monkeypatch.setattr(ia_moteur, "read", fail)
    got = read()
    assert (got["phase"], got["error"], got["result"]) == ("erreur", code, None)
    assert "Total" not in json.dumps(got)
    assert read("rapide")["phase"] == "finie"


def test_no_table_there(models):
    models.answer = ("I see nothing", True, True)
    assert read()["error"] == "ia_no_table"


# ---- alarms --------------------------------------------------------------------------------------

def deep(rows, lines, whole=True):
    cells, unsure = ia.judged_deep(rows, lines, whole)
    return [[c and c["doubt"] for c in row] for row in cells], unsure


def test_a_word_the_second_reader_did_not_see_is_a_doubt():
    rows = [["Lot", "Prix"], ["Bois", "1 250,00"], ["Fer", None]]
    assert deep(rows, ["Lot Prix", "Bois", "1 250,00", "Fer"]) == ([[False] * 2, [False] * 2, [False, None]], [])
    assert deep(rows, ["Lot Prix", "Bois", "1 260,00", "Fer"])[0] == [[False] * 2, [False, True], [False, None]]


def test_a_table_that_lost_a_part_of_the_page():
    assert "manque" in deep([["Lot"]], ["Lot", "Bois massif", "Fer forge"])[1]


@pytest.mark.parametrize(("cell", "stuck"), [("12,50 % 13,00 %", True), ("1 250,00980,50", True), ("1 250,00", False),
                                             ("12,5 %", False), ("01.02.2026", False)])
def test_two_amounts_stuck_in_a_cell(cell, stuck):
    assert ("colle" in deep([[cell]], [cell])[1]) is stuck


def test_a_grid_badly_cut():
    assert "creux" in deep([["a1", "", "", ""], ["b1", "", "", ""], ["c1", "c2", "c3", "c4"]], ["a1b1c1c2c3c4"])[1]


def test_an_answer_cut_before_its_end():
    assert deep([["a1"]], ["a1"], whole=False)[1] == ["coupe"]


def fast(rows, drawn, lines=(("Lot", 0.99),)):
    return ia.judged_fast(rows, drawn, [list(x) for x in lines])


def test_the_fast_mode_trusts_two_cuttings_alike_only():
    rows = [["Lot", "Prix"], ["Bois", "12"], ["Fer", "15"]]
    assert fast(rows, [*rows, ["", ""]])[1] == [], "an empty row is no difference"
    assert fast(rows, rows[:2])[1] == ["desaccord"]
    assert fast(rows, [["Lot", "Prix"], ["Bois", "13"], ["Fer", "16"]])[1] == ["desaccord"]
    assert fast(rows, [[a, b, "x"] for a, b in rows])[1] == ["desaccord"]
    assert fast(rows, [])[1] == ["desaccord"]


def test_the_fast_mode_doubts_a_letter_hardly_read():
    rows, _ = fast([["Bois", "12,50"]], [["Bois", "12,50"]], [("Bois", 0.99), ("12,50", 0.41)])
    assert [c["doubt"] for c in rows[0]] == [False, True]


def test_the_fast_mode_tells_a_picture_too_blurred_and_a_table_full_of_doubts():
    """Page 71 of Guebwiller: 157 cells of 214 were doubts, two rows were merged, and nothing was told."""
    rows = [[f"mot{n}", f"{n},00"] for n in range(10, 20)]
    sharp = [(c, 0.99) for row in rows for c in row]
    assert fast(rows, rows, sharp)[1] == []
    assert fast(rows, rows, [(t, 0.5 if n < 5 else s) for n, (t, s) in enumerate(sharp)])[1] == []
    assert fast(rows, rows, [(t, 0.5 if n < 6 else s) for n, (t, s) in enumerate(sharp)])[1] == ["flou", "doutes"]
    one = [("0", 0.5), *[(c, 0.99) for c in ("a1", "b2", "c3", "d4", "e5")]]
    assert fast(rows, rows, one)[1] == ["doutes"], "one line hardly read, found in many cells"


def test_the_fast_mode_always_asks_to_read_again(models):
    assert read("rapide")["result"]["reread"] is True
    assert read("poussee")["result"]["reread"] is False


@pytest.mark.parametrize("text", ["12,50**", "$12$", "A&amp;B", "<b>12", "a\u200b1", r"C:\#1"])
def test_the_fast_mode_keeps_what_was_read_and_its_doubt(models, text):
    """The marks of the large reader are taken out of its own answers only: taken out of the fast
    ones, a call of note was lost and its line, no longer found in its cell, was doubted no more."""
    models.seen.update(lines=[["Total", 0.99], [text, 0.3]], rows=[["Total", text]], drawn=[["Total", text]])
    cell = read("rapide")["result"]["rows"][0][1]
    assert cell == {"text": text.replace("\u200b", ""), "doubt": True}


def test_the_progress_of_a_short_answer_and_of_a_second_start(models, monkeypatch):
    shares = []

    def twice(folders, png, step, told, cancelled):
        for text in ("<fcel>Total", "<fcel>Total<fcel>12,50<nl>", "<fcel>To"):   # the card failed, then the processor
            told(text)
            shares.append(ia._now.share)
        return models.answer
    monkeypatch.setattr(ia_moteur, "read", twice)
    read()
    assert 0 < shares[0] < shares[1] and 0 < shares[2] < shares[0], shares


def test_the_progress_reads_a_long_answer_a_bounded_number_of_times(models, monkeypatch):
    looks, real = [], ia._norm

    def long(folders, png, step, told, cancelled):
        monkeypatch.setattr(ia, "_norm", lambda text: looks.append(len(text or "")) or real(text))
        for n in range(1, 5001):
            told("<fcel>x" * n)
        monkeypatch.setattr(ia, "_norm", real)
        return models.answer
    monkeypatch.setattr(ia_moteur, "read", long)
    read()
    assert 20 < len(looks) < 300


def test_a_document_closes_during_a_removal(models, monkeypatch):
    """The removal waits for programs and files: it holds neither the document nor the state."""
    began, hold = threading.Event(), threading.Event()
    monkeypatch.setattr(ia, "release", lambda: None)
    monkeypatch.setattr(ia_pieces, "remove", lambda mode: (began.set(), hold.wait(20)))
    removal = threading.Thread(target=ia.remove, args=("poussee",))
    removal.start()
    try:
        assert began.wait(5)
        closing = threading.Thread(target=ia.forget)
        closing.start()
        closing.join(3)
        assert not closing.is_alive(), "the document waits for the removal"
        for what in (lambda: ia.start("lecture", "poussee", 1, BOX, None), lambda: ia.remove("rapide")):
            with pytest.raises(DocumentError) as told:
                what()
            assert told.value.code == "ia_busy"
    finally:
        hold.set()
        removal.join(10)
    assert read()["phase"] == "finie"


def test_a_long_run_of_dots_does_not_hold_the_server():
    start = time.perf_counter()
    assert ia._norm("." * 20_000 + "a") == "." * 20_000 + "a" and ia._norm("Total" + "." * 20_000) == "Total"
    assert time.perf_counter() - start < 0.5


# ---- answers of the models -----------------------------------------------------------------------

def test_the_marks_of_the_large_reader():
    assert ia.table_of("<fcel>A<lcel><nl><fcel>B<ecel><nl><ucel><fcel>C<nl>") == [["A", None], ["B", ""], [None, "C"]]
    assert ia.table_of('<table><tr><td colspan="2">A</td></tr><tr><td>B</td><td>C</td></tr></table>') == [["A", None], ["B", "C"]]


def test_an_answer_that_loops_stays_bounded():
    assert sum(map(len, ia.table_of("<fcel>x<nl>" * 60_000))) <= ia_lecture.MAX_CELLS
    huge = "<table>" + '<tr><td rowspan="999" colspan="999">x</td></tr>' * 500
    assert sum(map(len, ia_lecture.html_rows(huge))) <= 10 * ia_lecture.MAX_CELLS


@pytest.mark.parametrize(("raw", "text"), [
    (r"\(12\%\)", "12%"), (r"$\rightarrow$ suite", "→ suite"), ("5 $ et 6 $", "5 $ et 6 $"), ("a<br>b", "a b"),
    ("<b>Total</b>", "Total"), ("m\u200b²", "m²"), ("R\\&amp;D", "R&D"), ("a\nb", "a b"), ("x < 3", "x < 3"),
    ("**Total** HT", "Total HT"), ("12,50**", "12,50**"),
])
def test_a_text_without_marks(raw, text):
    assert ia.clean(raw) == text


# ---- routes --------------------------------------------------------------------------------------

def ask(live, method, path, body=None, headers=None):
    link = http.client.HTTPConnection("127.0.0.1", live.port, timeout=20)
    try:
        raw = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        link.request(method, path, raw, {**(live.headers() if headers is None else headers), "Content-Type": "application/json"})
        answer = link.getresponse()
        return answer.status, (json.loads(got) if (got := answer.read()).startswith((b"{", b"[")) else None)
    finally:
        link.close()


def test_the_routes_read_a_table(models, make_server):
    live = make_server()
    status, body = ask(live, "POST", "/api/ia/lire", {"mode": "poussee", "page": 1, "rect": BOX, "revision": None})
    assert status == 200 and body["id"]
    ended()
    status, body = ask(live, "GET", "/api/ia/lecture")
    assert status == 200 and body["result"]["rows"][0][1]["text"] == "12,50"
    assert ask(live, "POST", "/api/ia/reperer", {"page": 1, "revision": None})[0] == 200
    ended()
    assert ask(live, "POST", "/api/ia/arreter")[0] == 200


@pytest.mark.parametrize(("path", "body"), [
    ("/lire", {"mode": "poussee", "page": 1}), ("/lire", {"mode": "autre", "page": 1, "rect": BOX, "revision": None}),
    ("/lire", b"["), ("/installer", {"mode": "poussee", "url": "https://example.org"}), ("/installer", {"mode": ["rapide"]}),
    ("/desinstaller", {}), ("/arreter", {"x": 1}), pytest.param("/reperer", b"[" * 100_000, id="deep"),
])
def test_a_wrong_body_is_refused(models, make_server, path, body):
    status, told = ask(make_server(), "POST", "/api/ia" + path, body)
    assert status == 422 and told["error"] == "ia_bad_request"


def test_every_route_asks_the_token(models, make_server):
    live = make_server()
    for method, path in (("GET", ""), ("GET", "/lecture"), ("POST", "/installer"), ("POST", "/desinstaller"), ("POST", "/lire"),
                         ("POST", "/reperer"), ("POST", "/arreter"), ("POST", "/annuler-installation")):
        assert ask(live, method, "/api/ia" + path, headers={})[0] in (401, 403), path


def test_outside_windows_the_module_says_unavailable(models, make_server, monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(ia_pieces, "reason", lambda: "systeme")
    document.open_bytes(pdf(), name="a.pdf", discard=True)
    live = make_server()
    assert ask(live, "GET", "/api/ia")[1]["available"] is False
    for path, body in (("/installer", {"mode": "rapide"}), ("/lire", {"mode": "rapide", "page": 1, "rect": BOX, "revision": None})):
        status, told = ask(live, "POST", "/api/ia" + path, body)
        assert (status, told["error"]) == (409, "ia_unavailable")


def test_without_its_files_the_module_says_so(make_server):
    document.open_bytes(pdf(), name="a.pdf", discard=True)
    live = make_server()
    if ia_pieces.reason() is not None:
        pytest.skip("not on this system")
    state = ask(live, "GET", "/api/ia")[1]
    assert not any(m["installed"] for m in state["modes"].values())
    status, told = ask(live, "POST", "/api/ia/lire", {"mode": "rapide", "page": 1, "rect": BOX, "revision": None})
    assert (status, told["error"]) == (409, "ia_not_installed")
