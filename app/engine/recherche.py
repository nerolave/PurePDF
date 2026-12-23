"""Step 49: find a word or a run of words in the whole document, without ever changing it.

``find(query, case, revision, start, search)`` reads the pages from ``start`` on and gives the
occurrences found, each with its rectangles on the displayed page (rotation included, in points,
the space of ``selection.layer``): one rectangle per line an occurrence runs over; and its
``text``, [before, found, after], as the page writes it, to show the passage in a list (step 86).

* Case and accents are ignored by default; ``case`` keeps the case (accents stay ignored). A
  ligature comes in letters (the flags of ``selection.FLAGS``), the typographic apostrophe is
  the plain one, any run of blanks is one blank.
* A word cut at the end of a line by a hyphen is found whole (« docu- » then « ment » is found
  by « document »): the hyphen at the end of a line followed by a line that starts with a small
  letter is left out of the text searched; a hyphen inside a line stays.
* A page without text of its own is searched in what the selection already read of it by the
  OCR (``selection._text_page``), nothing more: no OCR is ever started here. A page still
  without any text is given in ``textless``.
* The work is cut: the lock of the document is held for one page at a time, and a call stops
  after ``BUDGET`` seconds with ``next``, the page to go on from. A call without ``search``
  starts a new search and gets its number; a call that goes on names it. A new search, once
  accepted, abandons the one before: its next call, or the call running, answers ``abandoned``.
  A request not yet judged abandons nothing: the search running gives it the lock and waits
  for its judgement (within what is left of its ``BUDGET``), and a request refused, for any
  reason, leaves it running.

Nothing is written in the document: its revision and its state « modified » never change.
"""

from __future__ import annotations

import itertools
import re
import threading
import time
import unicodedata
from typing import Any

import pymupdf

from app.engine import document, selection
from app.engine.document import DocumentError

BUDGET = 0.25          # seconds of work per call at most (one page more at worst)
MAX_QUERY = 500        # characters of a query at most
BEFORE, AFTER = 20, 40  # characters shown around an occurrence at most, cut between two words
HYPHENS = "-­‐‑"

_BLANKS = re.compile(r"\s+")
_searches = itertools.count(1)
_latest = 0            # number of the last search started, refused ones given back
_accepted = 0          # number of the last search accepted: any other is abandoned
_pending: set[int] = set()   # numbers of the new searches not judged yet
_guard = threading.Lock()
_judged = threading.Condition(_guard)
_count = (0, 0)        # (revision, page count) read by the last search, judged without the lock
# revision -> {page: (chars, rects, lines)} of the pages that hold text, for the current revision
_cache: dict[int, dict[int, tuple]] = {}


def _fold(text: str, case: bool) -> str:
    """The form compared: accents taken out, case folded unless ``case``."""
    if not case:
        text = text.casefold()
    text = text.replace("’", "'").replace("ʼ", "'")
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def _chars(page: pymupdf.Page, m: pymupdf.Matrix) -> tuple[list[str], list[tuple], list[int]]:
    """Every character of the page in the order of its content, its rectangle on the displayed
    page and its line number; a blank stands between two lines, none after a cut hyphen."""
    chars, rects, lines = [], [], []
    n = -1
    for block in page.get_text("rawdict", flags=selection.FLAGS)["blocks"]:
        for line in block.get("lines", []):
            row = [ch for span in line["spans"] for ch in span["chars"] if ch["c"]]
            if not any(not ch["c"].isspace() for ch in row):
                continue
            n += 1
            first = next(ch["c"] for ch in row if not ch["c"].isspace())
            if chars:
                last = len(chars) - 1
                while last >= 0 and chars[last].isspace():
                    last -= 1
                cut = (last >= 1 and chars[last] in HYPHENS and chars[last - 1].isalpha()
                       and first.isalpha() and first.islower())
                if cut:
                    del chars[last:], rects[last:], lines[last:]
                else:
                    chars.append(" ")
                    rects.append(None)
                    lines.append(-1)
            for ch in row:
                r = pymupdf.Rect(ch["bbox"]) * m
                r.normalize()
                chars.append(ch["c"])
                rects.append((r.x0, r.y0, r.x1, r.y1))
                lines.append(n)
    return chars, rects, lines


def _folded(chars: list[str], case: bool) -> tuple[str, list[int]]:
    """The text compared and, for each of its characters, the index of the character it comes
    from (-1 for a blank between lines)."""
    out, where = [], []
    for i, c in enumerate(chars):
        if c.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                where.append(i)
            continue
        for f in _fold(c, case):
            out.append(f)
            where.append(i)
    return "".join(out), where


def _page_text(doc: pymupdf.Document, n: int) -> tuple | None:
    """(chars, rects, lines) of page n, None when it holds no text. Under the lock."""
    kept = _cache.setdefault(document._s.revision, {})
    if n in kept:
        return kept[n]
    m = doc[n].rotation_matrix
    found = _chars(doc[n], m)
    if not found[0]:
        page = selection._text_page(doc, n)   # the read of a scan by the selection, if any
        if page is not doc[n]:
            found = _chars(page, m)
            if found[0]:
                return found          # not kept: the read follows the selection
        return None                   # not kept either: the selection may read it later
    kept[n] = found
    return found


def _around(chars: list[str], first: int, last: int) -> list[str]:
    """The occurrence chars[first..last] and what stands around it, each run of blanks one blank;
    a side cut short starts or ends on a whole word, with « … »."""
    before = _BLANKS.sub(" ", "".join(chars[max(0, first - 4 * BEFORE):first]))
    after = _BLANKS.sub(" ", "".join(chars[last + 1:last + 1 + 4 * AFTER]))
    if len(before) > BEFORE:
        cut = before.find(" ", len(before) - BEFORE)
        before = "…" + (before[cut + 1:] if 0 <= cut < len(before) - 1 else before[-BEFORE:])
    if len(after) > AFTER:
        cut = after.rfind(" ", 1, AFTER)
        after = (after[:cut] if cut > 0 else after[:AFTER]) + "…"
    return [before.lstrip(), _BLANKS.sub(" ", "".join(chars[first:last + 1])), after.rstrip()]


def _hits(text: tuple, needle: str, case: bool) -> list[tuple[list[list[float]], list[str]]]:
    chars, rects, lines = text
    hay, where = _folded(chars, case)
    out = []
    at = hay.find(needle)
    while at >= 0:
        boxes: dict[int, list[float]] = {}
        for k in range(at, at + len(needle)):
            i = where[k]
            if rects[i] is None:
                continue
            x0, y0, x1, y1 = rects[i]
            b = boxes.get(lines[i])
            if b is None:
                boxes[lines[i]] = [x0, y0, x1, y1]
            else:
                b[0], b[1], b[2], b[3] = min(b[0], x0), min(b[1], y0), max(b[2], x1), max(b[3], y1)
        if boxes:
            out.append(([[round(v, 2) for v in b] for b in boxes.values()],
                        _around(chars, where[at], where[at + len(needle) - 1])))
        at = hay.find(needle, at + len(needle))
    return out


def _int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DocumentError("invalid_input", f"{name} must be an integer")
    return value


def find(query: Any, case: bool = False, revision: Any = None, start: Any = 0,
         search: Any = None) -> dict:
    """The occurrences of ``query`` from page ``start`` on, for ``BUDGET`` seconds at most."""
    global _latest, _accepted, _count
    if not isinstance(query, str) or len(query) > MAX_QUERY:
        raise DocumentError("invalid_input", f"the query must be a string of {MAX_QUERY} characters at most")
    start = _int(start, "start")
    if search is not None:
        search = _int(search, "search")
    # A new search takes its number before it waits for the lock, so that the search running
    # gives the lock up at its next page; that search is abandoned only once the new one is
    # accepted, never by a request refused (B06 of step 49, B02 and B03 of step 55). What can
    # be judged without the lock is judged first, so that a request plainly refused never makes
    # the search running wait.
    current = document._s.revision
    if revision is not None and revision != current:
        raise DocumentError("stale_revision", f"revision {revision} is not the current one", status=409)
    known = _count[1] if _count[0] == current else None
    if start < 0 or (known is not None and start > known):
        raise DocumentError("no_such_page", f"no page {start}", status=404)
    new = search is None
    if new:
        with _guard:
            search = next(_searches)
            _pending.add(search)
            _latest = search
    accepted = False
    needle = " ".join(_fold(query, case).split())
    began = time.monotonic()
    hits, textless = [], []
    try:
        with document.locked() as doc:
            if revision is not None and revision != document._s.revision:
                raise DocumentError("stale_revision", f"revision {revision} is not the current one", status=409)
            rev, count = document._s.revision, doc.page_count
            _count = (rev, count)
            for old in [r for r in _cache if r != rev]:
                del _cache[old]
        if start > count:
            raise DocumentError("no_such_page", f"no page {start}", status=404)
        accepted = True
    finally:
        if new:
            with _judged:
                _pending.discard(search)
                if accepted:
                    _accepted = max(_accepted, search)
                _latest = max(_pending | {_accepted})
                _judged.notify_all()
    n = start
    while n < count:
        with _judged:
            if _accepted == search and any(p > search for p in _pending):
                _judged.wait_for(lambda: _accepted != search or not any(p > search for p in _pending),
                                 max(0.0, BUDGET - (time.monotonic() - began)))
            if _accepted != search:
                return {"search": search, "revision": rev, "abandoned": True}
        with document.locked() as doc:
            if document._s.revision != rev:
                raise DocumentError("stale_revision", "the document changed during the search", status=409)
            text = _page_text(doc, n)
        if text is None:
            textless.append(n)
        elif needle:
            for rects, around in _hits(text, needle, case):
                hits.append({"page": n, "rects": rects, "text": around})
        n += 1
        if time.monotonic() - began >= BUDGET:
            break
    return {"search": search, "revision": rev, "page_count": count, "start": start,
            "next": n if n < count else None, "hits": hits, "textless": textless, "abandoned": False}
