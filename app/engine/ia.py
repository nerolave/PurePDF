"""Reading a table of a page by the optional readers: the reading asked, its progress, its alarms.

What a reader receives is the picture of the page as displayed, never the file: a text hidden, covered
or masked is not in it. Nothing is written in the document, in a file nor in a log: the result is given
to the page, which shows it, and forgotten with the document.

``page_reader`` reads the lines of whole pages for « Rendre le texte modifiable » (``scanedit``).

One reading at a time (``start``), in a thread of its own. ``state()`` is what the page asks again and
again: ``{id, kind, mode, page, phase, share, error, result}``.

``result`` of a reading: ``rows`` (each cell ``{"text", "doubt"}``, or None under a merged one),
``places`` (where each cell lies on the page, for ``ia_ecrire.write``: its lines, four corners each),
``doubts`` (their number), ``unsure`` (why the whole table is to be read again, empty when it is not),
``reread`` (true for ``rapide``: the page must always tell to read the whole table again),
``quarters`` (turns given to a table lying on its side), ``card`` (whether the graphics card read it),
``rect``, ``page``, ``revision``. The alarms, measured on scans never seen before (tmp/banc-ia):

* ``poussee``: a word the second reader (PP-OCRv6 small) did not see is a doubt. The table is unsure
  when a fifth of the letters it saw are missing (``manque``), when two amounts are stuck in a cell
  (``colle``), when a third of its rows are nearly empty (``creux``), or when its end was cut
  (``coupe``). 1 % of the values are wrong without a doubt told.
* ``rapide``: a letter read with a probability under 0.8 is a doubt. The table is unsure when its two
  cuttings, by SLANet_plus and by the lines drawn, do not give the same rows, columns and nearly the
  same texts (``desaccord``), when ``WEAK`` of its lines are hardly read (``flou``: the picture is not
  sharp enough, half of the cells are wrong on average), or when ``WEAK`` of its cells are doubts
  (``doutes``). None of them is a guarantee: on pages never seen, a table without any alarm had two
  rows merged. So ``reread`` is always true, and the page never tells such a table sure.
"""

from __future__ import annotations

import atexit
import contextlib
import difflib
import math
import re
import threading
import unicodedata
from collections import Counter
from concurrent.futures.process import BrokenProcessPool

from app.engine import document, ia_ecrire, ia_lecture, ia_moteur, ia_pieces
from app.engine.document import DocumentError
from app.mise_a_jour import UpdateError

DPI = 200
SMALLEST = 5.0        # points of the shortest side of a table asked
LOOK_WAIT = 240.0     # seconds given to the small models
FORGET_WAIT = 10.0    # seconds given to the reading of a document closed to stop
SURE = 0.8            # least probability of a letter told sure (rapide)
ALIKE = 0.9           # share of texts in common of two cuttings alike (rapide)
WEAK = 0.3            # share of lines hardly read, or of cells doubted, that makes a table unsure (rapide)
MISSING = 0.2         # share of letters missing that makes a table unsure (poussee)
HOLLOW = 0.34         # share of rows nearly empty that makes it unsure (poussee)
_STUCK = re.compile(r"\d[.,]\d+ ?%\s*\d|[.,]\d{2}\d+[.,]\d")
_ALIKE = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "«": '"', "»": '"', "–": "-", "—": "-",
                        "−": "-", "→": ">", "•": "·", "…": "..."})


# ---- the answer of the large reader --------------------------------------------------------------

def table_of(answer: str) -> list[list]:
    """The rows of what PaddleOCR-VL answers: its marks (``<fcel>`` a text, ``<ecel>`` nothing, ``<lcel>``
    ``<ucel>`` ``<xcel>`` under a merged cell, ``<nl>`` the end of a row), or HTML."""
    if "<td" in answer:
        return ia_lecture.html_rows(answer)
    rows, count = [], 0
    for line in answer.split("<nl>"):
        parts = re.split(r"<(fcel|ecel|lcel|ucel|xcel|ched|rhed|srow)>", line)[1:]
        row = [None if k in ("lcel", "ucel", "xcel") else body.strip() for k, body in zip(parts[::2], parts[1::2])]
        if row and count < ia_lecture.MAX_CELLS:
            rows.append(row)
            count += len(row)
    return rows


_TEX = {r"\rightarrow": "→", r"\to": "→", r"\leftarrow": "←", r"\times": "×", r"\leq": "≤", r"\geq": "≥", r"\pm": "±",
        r"\square": "☐", r"\checkmark": "✓"}


def plain(text: str) -> str:
    """A text on one line, without the characters that are not seen."""
    text = "".join(" " if c in "\t\r\n" else c for c in text if c in "\t\r\n" or unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp"))
    return re.sub(r" {2,}", " ", text).strip()


def clean(text: str) -> str:
    """A text of the large reader as a person would type it: without the marks of a formula nor of a
    style. Two stars alone are a call of note. PP-OCR writes no mark: what it read goes by ``plain``."""
    import html

    text = html.unescape(text)
    text = re.sub(r"</?(?:b|i|u|sup|sub|br|strong|em)\s*/?>", " " if "<br" in text else "", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    if "\\" in text or "$" in text:
        text = re.sub(r"\\[()\[\]]", "", text)
        for mark, sign in _TEX.items():
            text = re.sub(re.escape(mark) + r"(?![A-Za-z])", sign, text)
        text = re.sub(r"\\(?=[%&#_$])", "", text)
        text = re.sub(r"\^\{([^{}]*)\}", r"\1", text)
        text = re.sub(r"\$(?! )([^$]*)(?<! )\$", r"\1", text)   # a formula, not two prices in dollars
    return plain(text)


# ---- the alarms ----------------------------------------------------------------------------------

def _norm(text: str) -> str:
    """A text for comparing: neither spaces, accents of capitals, boxes to tick nor leaders."""
    text = unicodedata.normalize("NFKC", (text or "").translate(_ALIKE)).translate(_ALIKE)
    text = "".join(unicodedata.normalize("NFD", c)[0] if c.isupper() else c for c in text)
    text = re.sub(r"[□☐☑☒■▢✓✔]", "", re.sub(r"\s+", "", text))
    text = re.sub(r"(?<=[^\W\d_])-(?=[a-zà-ÿ])", "", text)
    return text.rstrip("-\"·.:")   # an expression here takes seconds on a long run of dots


class _Seen:
    """What the second reader saw of the table."""

    def __init__(self, lines: list[str]) -> None:
        self.lines = [_norm(t) for t in lines]
        self.text, self.joined = "\n".join(self.lines), "".join(self.lines)

    def _word(self, word: str) -> bool:
        return word in self.text if len(word) > 3 else any(word in line for line in self.lines)

    def holds(self, text: str) -> bool:
        whole = _norm(text)
        return (len(whole) > 3 and whole in self.joined) or self._word(whole) or all(
            self._word(_norm(w)) for w in text.split() if _norm(w))


def _missing(lines: list[str], rows: list[list]) -> float:
    """The share of the letters of the second reader that the table does not hold."""
    mine = _norm(" ".join(c for row in rows for c in row if c)).lower()
    words = [w for w in (_norm(p) for t in lines for p in t.split()) if len(w) > 1]
    return sum(len(w) for w in words if w.lower() not in mine) / max(1, sum(map(len, words)))


def _hollow(rows: list[list]) -> float:
    full = [row for row in rows if any(row)]
    return sum(len(row) >= 4 and sum(bool(c) for c in row) <= 1 for row in full) / max(1, len(full))


def _bare(rows: list[list]) -> list[list]:
    """The table without its empty rows and columns, every row as long."""
    rows = [row for row in rows if any(c and c.strip() for c in row)]
    wide = max(map(len, rows), default=0)
    rows = [[*row, *[""] * (wide - len(row))] for row in rows]
    kept = [k for k in range(wide) if any(row[k] and row[k].strip() for row in rows)]
    return [[row[k] for k in kept] for row in rows]


def alike(one: list[list], other: list[list]) -> bool:
    """Whether two cuttings of a table give the same rows and columns, and nearly the same texts."""
    one, other = _bare(one), _bare(other)
    if not one or len(one) != len(other) or len(one[0]) != len(other[0]):
        return False
    a, b = (Counter(_norm(c) for row in rows for c in row if c and _norm(c)) for rows in (one, other))
    return sum((a & b).values()) >= ALIKE * max(1, sum(a.values()), sum(b.values()))


def judged_deep(rows: list[list], lines: list[str], whole: bool) -> tuple[list[list], list[str]]:
    seen, unsure = _Seen(lines), []
    if _missing(lines, rows) >= MISSING:
        unsure.append("manque")
    if any(_STUCK.search(c) for row in rows for c in row if c):
        unsure.append("colle")
    if _hollow(rows) > HOLLOW:
        unsure.append("creux")
    if not whole:
        unsure.append("coupe")
    return [[None if c is None else {"text": c, "doubt": bool(_norm(c)) and not seen.holds(c)} for c in row]
            for row in rows], unsure


def judged_fast(rows: list[list], drawn: list[list], lines: list[list]) -> tuple[list[list], list[str]]:
    read = [(_norm(plain(text)), least) for text, least in lines if _norm(plain(text))]
    weak = [text for text, least in read if least < SURE]
    cells = [[None if c is None else {"text": c, "doubt": any(w in _norm(c) for w in weak)} for c in row] for row in rows]
    full = [c for row in cells for c in row if c and c["text"]]
    unsure = [] if alike(rows, drawn) else ["desaccord"]
    if len(weak) >= WEAK * max(1, len(read)):
        unsure.append("flou")
    if sum(c["doubt"] for c in full) >= WEAK * max(1, len(full)):
        unsure.append("doutes")
    return cells, unsure


# ---- the picture of the page ---------------------------------------------------------------------

def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _picture(page_no, rect, revision) -> dict:
    """The page as displayed, in pixels, and the box asked in them. ``page_no`` counts from 1."""
    import pymupdf

    from app.engine import grille

    if isinstance(page_no, bool) or not isinstance(page_no, int):
        raise DocumentError("ia_bad_request", "page", status=422)
    if revision is not None and (isinstance(revision, bool) or not isinstance(revision, int)):
        raise DocumentError("ia_bad_request", "revision", status=422)
    if rect is not None and not (isinstance(rect, list) and len(rect) == 4 and all(map(_number, rect))):
        raise DocumentError("ia_bad_request", "rect", status=422)
    with document.reading():
        doc = document._require()
        if revision is not None and revision != document._s.revision:
            raise DocumentError("stale_revision", f"revision {revision} is not the current one", status=409)
        if not 1 <= page_no <= doc.page_count:
            raise DocumentError("no_such_page", f"no page {page_no}", status=404)
        page = doc[page_no - 1]
        size, box = page.rect, None
        if rect is not None:
            x0, y0, x1, y1 = rect
            box = [max(0.0, min(x0, x1)), max(0.0, min(y0, y1)), min(size.width, max(x0, x1)), min(size.height, max(y0, y1))]
            if box[2] - box[0] < SMALLEST or box[3] - box[1] < SMALLEST:
                raise DocumentError("ia_bad_request", "the box is empty or outside the page", status=422)
        pix = page.get_pixmap(dpi=grille.dpi_of(size, DPI), colorspace=pymupdf.csRGB, alpha=False)
        out = {"revision": document._s.revision, "page": page_no, "rect": box, "shape": (pix.height, pix.width),
               "data": bytes(pix.samples), "scale": (pix.width / size.width, pix.height / size.height)}
    if box is not None:
        sx, sy = out["scale"]
        out["box"] = [box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy]
    return out


# ---- the reading ---------------------------------------------------------------------------------

class _Reading:
    def __init__(self, number: int, kind: str, mode: str, page: int) -> None:
        self.number, self.kind, self.mode, self.page = number, kind, mode, page
        self.phase, self.share = "preparation", 0.0
        self.error: str | None = None
        self.result: dict | None = None
        self.cancel = threading.Event()
        self.ended = threading.Event()   # its thread holds nothing more
        self.forgotten = False           # its document is closed: its state is told no more

    def told(self) -> dict:
        return {"id": self.number, "kind": self.kind, "mode": self.mode, "page": self.page, "phase": self.phase,
                "share": round(self.share, 3), "error": self.error, "result": self.result}


_guard = threading.Lock()
_now: _Reading | None = None
_count = 0
_closings = 0   # documents closed since the start
_removing = False
_RUNNING = ("preparation", "demarrage", "lecture")


def _apart(reading: _Reading, fn, *args):
    from app.engine import selection

    def step() -> None:
        if reading.cancel.is_set():
            raise DocumentError("ia_cancelled", "the reading is stopped", status=409)

    try:
        with selection.stepping(step):
            return selection._apart("ia", fn, *args, timeout=LOOK_WAIT)
    except DocumentError:
        raise ia_moteur.Stopped() from None
    except (BrokenProcessPool, TimeoutError):
        raise ia_moteur.EngineError("stopped") from None


def _find(reading: _Reading, picture: dict) -> dict:
    folders = ia_pieces.check("poussee", ("calcul", "reperage"))
    reading.phase = "lecture"
    sx, sy = picture["scale"]
    boxes = _apart(reading, ia_lecture.find, folders, picture["shape"], picture["data"])
    return {"page": picture["page"], "revision": picture["revision"],
            "tables": [[round(b[0] / sx, 2), round(b[1] / sy, 2), round(b[2] / sx, 2), round(b[3] / sy, 2)] for b in boxes]}


def _read(reading: _Reading, picture: dict) -> dict:
    deep = reading.mode == "poussee"
    names = ("calcul", "mots", "reperage") if deep else ("calcul", "mots", "grille")
    folders = ia_pieces.check(reading.mode, names)
    if not deep:
        reading.phase = "lecture"
    seen = _apart(reading, ia_lecture.look, folders, picture["shape"], picture["data"], picture["box"], deep)
    picture["data"] = b""
    lines, card = [text for text, _ in seen["lines"]], None
    if deep:
        letters = max(1, sum(len(_norm(t)) for t in lines))

        def step(name: str) -> None:
            reading.phase = name

        said = [0]

        def told(text: str) -> None:   # the marks of the cells aside, against the letters already seen
            if said[0] <= len(text) < said[0] * 1.05 + 1:
                return   # the whole text is read again each time; a shorter one is a second start
            said[0] = len(text)
            reading.share = min(0.99, len(_norm(re.sub(r"<[^<>]*>", "", text))) / letters)

        answer, whole, card = ia_moteur.read(lambda: ia_pieces.check("poussee", ("moteur", "lecteur")),
                                             seen["png"], step, told, reading.cancel.is_set)
        rows = [[None if c is None else clean(c) for c in row] for row in table_of(answer)]
        rows, unsure = judged_deep(rows, lines, whole)
    else:
        rows = seen["rows"] or seen["drawn"]
        rows = [[None if c is None else plain(c) for c in row] for row in rows]
        drawn = [[None if c is None else plain(c) for c in row] for row in seen["drawn"]]
        rows, unsure = judged_fast(rows, drawn, seen["lines"])
    wide = max(map(len, rows), default=0)
    rows = [[*row, *({"text": "", "doubt": False} for _ in range(wide - len(row)))] for row in rows]
    if not any(c and c["text"] for row in rows for c in row):
        raise DocumentError("ia_no_table", "no table read there", status=422)
    places = ia_ecrire.placed([[c and c["text"] for c in row] for row in rows], [t for t, _ in seen["lines"]],
                              seen["boxes"], seen["size"])
    return {"rows": rows, "places": ia_ecrire.quads(places, seen["home"], picture["scale"]), "doubts": sum(bool(c and c["doubt"]) for row in rows for c in row), "unsure": unsure,
            "reread": not deep, "quarters": seen["quarters"], "card": card, "rect": picture["rect"], "page": picture["page"],
            "revision": picture["revision"]}


def _run(reading: _Reading, picture: dict) -> None:
    result = error = None
    try:
        result = (_find if reading.kind == "reperage" else _read)(reading, picture)
    except ia_moteur.Stopped:
        pass
    except ia_moteur.EngineError as e:
        error = {"stopped": "ia_engine_stopped", "frozen": "ia_engine_frozen", "refused": "ia_engine_refused"}[e.code]
    except UpdateError as e:
        error = "ia_not_installed" if e.code == "absent" else "ia_damaged"
    except DocumentError as e:
        error = e.code
    except Exception:  # noqa: BLE001 - never the text of an error: it may hold what was read
        error = "ia_failed"
    with _guard:
        picture.clear()
        if reading.cancel.is_set():
            reading.phase = "annulee"
        elif error is not None:
            reading.phase, reading.error = "erreur", error
        else:
            reading.phase, reading.share, reading.result = "finie", 1.0, result
        if reading.forgotten:
            reading.result = None
        reading.ended.set()


def busy() -> bool:
    return _removing or (_now is not None and _now.phase in _RUNNING)


def _settled() -> None:
    """Refused during a reading; the one of a document closed is given the time to stop."""
    reading = _now
    if reading is not None and reading.forgotten:
        reading.ended.wait(FORGET_WAIT)
    if busy():
        raise DocumentError("ia_busy", "a reading is going on", status=409)


def start(kind: str, mode: str, page_no, rect, revision) -> dict:
    """A reading (``lecture``) or the search of the tables of a page (``reperage``), in its own thread."""
    global _now, _count
    if kind == "lecture" and rect is None:
        raise DocumentError("ia_bad_request", "rect", status=422)
    if ia_pieces.installed(mode) is None:
        raise DocumentError("ia_not_installed", mode, status=409)
    _settled()
    closings = _closings
    picture = _picture(page_no, rect, revision)
    with _guard:
        if closings != _closings:   # closed since its picture: ``forget`` had no reading to stop
            raise DocumentError("stale_revision", "the document was closed", status=409)
        if busy():
            raise DocumentError("ia_busy", "a reading is going on", status=409)
        _count += 1
        reading = _now = _Reading(_count, kind, mode, page_no)
    threading.Thread(target=_run, args=(reading, picture), daemon=True, name="ia-reading").start()
    return state()


# ---- the lines of a whole page, for « Rendre le texte modifiable » -------------------------------

ASKED = 0.9    # least probability of a line under which the large reader reads it again
SAME = 0.8     # share of letters in common of the two readings: beyond, the large one is believed


def _letters(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", text) if c.isalnum())


def agreed(small: str, large: str, least: float) -> tuple[str, float]:
    """The text kept of a line read twice, and how sure it is. The large reader may invent a text
    where there is none: it is believed only near what the small one saw."""
    one, two = _letters(small), _letters(large)
    if one == two:
        return small, 1.0   # its signs are those of the small reader, the large one changes some
    if difflib.SequenceMatcher(None, one, two, autojunk=False).ratio() >= SAME:
        return large, max(least, ASKED)
    return small, least


@contextlib.contextmanager
def page_reader(mode: str, cancel: threading.Event):
    """``read(shape, data, told)`` for the pages of one conversion: ``[corners, text, least]`` of each line,
    in the pixels of the picture; ``told(share)`` how far it is. The reader is held until the end
    of the ``with``: no other reading starts and no file of it is removed meanwhile. ``cancel`` stops it."""
    global _now, _count
    if mode not in ia_pieces.MODES:
        raise DocumentError("ia_bad_request", "mode", status=422)
    if ia_pieces.reason() is not None:
        raise DocumentError("ia_unavailable", "not on this system", status=409)
    if ia_pieces.installed(mode) is None:
        raise DocumentError("ia_not_installed", mode, status=409)
    _settled()
    with _guard:
        if busy():
            raise DocumentError("ia_busy", "a reading is going on", status=409)
        _count += 1
        reading = _now = _Reading(_count, "page", mode, 0)
        reading.cancel = cancel
        reading.phase = "lecture"
    deep = mode == "poussee"

    def read(shape, data: bytes, told) -> list[list]:
        try:
            folders = ia_pieces.check(mode, ("calcul", "mots"))
            lines = _apart(reading, ia_lecture.page_lines, folders, shape, data, ASKED if deep else None)
            asked = [line for line in lines if line[3] is not None]
            for n, line in enumerate(asked):
                told(n / len(asked))
                answer, whole, _card = ia_moteur.read(lambda: ia_pieces.check("poussee", ("moteur", "lecteur")), line[3],
                                                      lambda name: None, lambda text: None, cancel.is_set, ia_moteur.LINE)
                if whole:
                    line[1], line[2] = agreed(line[1], clean(answer), line[2])
            return [line[:3] for line in lines]
        except ia_moteur.Stopped:
            raise DocumentError("ia_cancelled", "the reading is stopped", status=409) from None
        except ia_moteur.EngineError as e:
            raise DocumentError({"frozen": "ia_engine_frozen", "refused": "ia_engine_refused"}.get(e.code, "ia_engine_stopped"),
                                e.code, status=422) from None
        except UpdateError as e:
            raise DocumentError("ia_not_installed" if e.code == "absent" else "ia_damaged", e.code, status=409) from None

    try:
        yield read
    finally:
        with _guard:
            reading.phase = "annulee" if cancel.is_set() else "finie"
            reading.ended.set()


def state() -> dict:
    with _guard:
        return _now.told() if _now is not None and not _now.forgotten else {"id": 0, "phase": "aucune"}


def cancel() -> None:
    reading = _now
    if reading is not None and reading.phase in _RUNNING and not reading.cancel.is_set():
        reading.cancel.set()
        ia_moteur.hush()


def forget() -> None:
    """The document closes: the reading going on stops, what was read is forgotten. Called with the
    document held: the end of the program is not waited for here."""
    global _closings
    with _guard:
        _closings += 1
        reading = _now
        if reading is None:
            return
        reading.forgotten, reading.result = True, None
        reading.cancel.set()
        going = reading.phase in _RUNNING
    if going:
        threading.Thread(target=ia_moteur.hush, daemon=True, name="ia-hush").start()


def release() -> None:
    """Every program that holds a file of the pieces is ended, before they are removed."""
    from app.engine import selection

    ia_moteur.stop()
    with selection._pool_guard:
        pool = selection._pools.pop("ia", None)
        timer = selection._timers.pop("ia", None)
    if timer is not None:
        timer.cancel()
    if pool is not None:
        pool.shutdown(wait=True)


def remove(mode: str) -> None:
    """« Désinstaller ». Refused during a reading, and no reading starts before its end. ``_guard`` is
    not kept meanwhile: a document that closes asks for it, and would wait for the files."""
    global _removing
    _settled()
    with _guard:
        if busy():
            raise DocumentError("ia_busy", "a reading is going on", status=409)
        _removing = True
    try:
        release()
        ia_pieces.remove(mode)
    except UpdateError as error:
        raise DocumentError("ia_in_use", error.code, status=409) from None
    finally:
        _removing = False


document.on_close(forget)
atexit.register(ia_moteur.stop)
