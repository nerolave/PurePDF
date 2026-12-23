"""Step 90: the revision sheet, « Fiche »: the highlighted passages of a PDF, clean, under the
titles of the document or by the meaning of their colour, copied or written as Markdown, Word
or PDF. Nothing is written in the document and nothing leaves the PC.

* ``read(revision, names)``: what the pane shows::

      {"revision", "allowed": the document may be annotated,
       "complete": False while pages are left to read (call again: what was read is kept),
       "titles": "bookmarks" | "sizes" | None,   # None: no title found, one section per page
       "textless": no page has a text (that of a scan read by the OCR not counted),
       "passages": [{"id", "page", "rect", "tone", "color", "text", "comments": [...],
                     "where": "page 1, à retenir",
                     "section", "section_title", "tone_title"}]}

  in the order of the document. ``names`` are those of the colours (app/routes/annoter.py).
* ``compose(by, order, names, revision)``: the same passages as ``Sheet``, grouped ``by``
  "title" or "color", in the order of the ids ``order``; a passage left out of it is set aside.
* ``to_text``, ``to_html``, ``to_markdown``, ``to_word``, ``to_pdf``: a sheet in each format.
* ``export(path, fmt, by, order, names, ...)``: writes one, by ``pages.check_target`` and
  ``pages.write_atomic``.

The marks come from ``annoter.listing``, which gives excerpts of 300 characters: the whole text
of a passage is read here, line by line, to join the words cut at the end of a line.

A PDF comes from anyone. Its texts are only ever text: escaped in HTML and in Markdown, without
control nor direction characters. One call reads pages for ``CALL_SECONDS`` at most, one page
per lock, and keeps what it read by the revision of each page (step 42).
"""

from __future__ import annotations

import contextlib
import html
import io
import math
import os
import re
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import pymupdf

from app.engine import annoter, document, exporter, liens, selection
from app.engine.convert import _ask_unprotect
from app.engine.document import DocumentError
from app.engine.pages import check_target, write_atomic

FORMATS = {"md": ".md", "docx": ".docx", "pdf": ".pdf"}
TONES = {"yellow": "Jaune", "green": "Vert", "pink": "Rose", "blue": "Bleu", "other": "Autre couleur"}
NAMES = {"yellow": "À retenir", "green": "Définition", "pink": "À revoir"}
NO_TEXT = "(passage sans texte reconnu)"
BEFORE = "Avant le premier titre"

CALL_SECONDS = 3.0        # reading of one call
SHEET_SECONDS = 60.0      # of a copy or an export, which wait for the end
MAX_PASSAGE = 5_000       # characters of a passage
MAX_SHEET = 1_000_000     # characters of a sheet: beyond, a passage is cut at SHORT
SHORT = 300
MAX_COMMENT = annoter.MAX_TEXT
MAX_TITLE = 200
MAX_LINES = 1_000         # lines of a page kept to look for titles
MAX_ON_A_MARK = 50        # notes of a page looked for on its marks

_SENTENCE_END = tuple(".!?…:;")


# ---- clean text -----------------------------------------------------------------------------

_DIRECTION = dict.fromkeys([*range(0x202A, 0x202F), *range(0x2066, 0x206A), 0x200B, 0x200E, 0x200F,
                            0x2060, 0xFEFF, 0xFFFE, 0xFFFF])
_HYPHENS = "-\u2010\u2011"
# « peut-être », « lui-même », « après-midi »: compounds whose hyphen stays at the end of a line
_FIRST = frozenset("après avant demi mi semi non sous ex quasi contre vice au ci là par peut lui elle eux "
                   "elles nous vous moi toi soi c'est est a t dit dix vingt trente quarante cinquante "
                   "soixante quatre cent vis chef grand tout celui celle ceux celles entre micro extra intra "
                   "anti auto pseudo post pré co".split())
_SECOND = frozenset("même mêmes là ci être à delà dessus dessous dehors dedans devant il ils elle "
                    "elles on je tu nous vous moi toi lui leur le la les t en y midi vis deux trois quatre "
                    "cinq six sept huit neuf dix".split())
# prefixes above that are also the start of plain words: joined unless the page writes the compound
_WEAK = frozenset("au par est a t dit cent grand tout entre micro extra intra anti auto pseudo post pré co "
                  "mi sous ex contre vice avant".split())


def _characters(text: str) -> str:
    """The text without what a page must not bring: control and direction characters."""
    text = unicodedata.normalize("NFC", selection._writable(text)).translate(_DIRECTION)
    return "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in text)


def _one_line(text: str) -> str:
    return " ".join(_characters(text).replace("\xad", "").split())


def join_lines(lines: list[str], page_words: frozenset | set = frozenset()) -> str:
    """The lines of a passage as one text, the words cut by a hyphen at the end of a line joined.
    The hyphen of a compound stays: known ones, a capital or a digit after it, or a compound that
    ``page_words`` holds in one piece."""
    out = ""
    for line in lines:
        soft = line.rstrip().endswith("\xad")
        line = _one_line(line)
        if not line:
            continue
        if not out:
            out = line
        elif soft_end:
            out += line
        elif out[-1] in _HYPHENS and len(out) > 1 and out[-2].isalnum() and line[0].isalnum():
            first = re.search(r"[^\W\d_]*(?:['’][^\W\d_]+)?$", out[:-1]).group().replace("’", "'").lower()
            second = re.match(r"[^\W_]*", line).group().lower()
            whole, compound = first + second, first + "-" + second
            keeps = (not line[0].islower() or out[-2].isdigit() or compound in page_words
                     or (whole not in page_words
                         and (second in _SECOND or (first in _FIRST and first not in _WEAK)
                              or (first == "contre" and second[:1] in "aeéiou")
                              or (first == "sous" and not second.startswith(("cri", "tra")))
                              or re.search(r"[-‐‑](?:t|à|là|en|de|du|la|le)$", out[:-1]))))
            out = out + line if keeps else out[:-1] + line
        else:
            out += " " + line
        soft_end = soft
        if len(lines) == 1:
            break
    return out


def _tidy(text: str) -> str:
    """A passage as a sentence of the sheet: no bullet nor lost punctuation around it, its first
    letter a capital (« pH », « mRNA » and « x = 2 » stay as they are)."""
    text = re.sub(r"^(?:[•◦▪▫‣●○■□–—·*-]\s+|[,;:.!?)\]»]+\s+)+", "", text.strip())
    text = re.sub(r"[\s,;:(\[«]+$", "", text)
    start = re.match(r"([\"'“«‘(\[\s\u00a0]*)([^\W\d_]+)(.?)(.?)", text)
    if not start:
        return text
    before, word, after, next_ = start.groups()
    symbol = len(word) == 1 and after == " " and not next_.isalpha()
    if word[0].islower() and word[1:].lower() == word[1:] and ord(word[0]) < 0x250 \
            and len(word[0].upper()) == 1 and not symbol:
        i = len(before)
        text = text[:i] + text[i].upper() + text[i + 1:]
    return text


def _comment(text: str) -> str:
    """A comment: its lines kept, cleaned."""
    import numpy as np  # not at the start of the program (test_e32_demarrage.py)

    lines = [_one_line(line) for line in text[:MAX_COMMENT].split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# ---- the lines of a page --------------------------------------------------------------------

@dataclass
class _Line:
    text: str
    size: float
    x: float            # on the page shown
    y: float
    block: int
    chars: int          # place of its first character in the arrays of the page, content order
    rank: int = 0       # in the order of reading


@dataclass
class _Page:
    lines: list[_Line]                    # in the order of the content
    words: list[tuple[int, str]]          # (line, word)
    cx: np.ndarray                        # centre of each character, on the page shown
    cy: np.ndarray
    word_of: np.ndarray                   # its word
    height: float


def _size_of(line: dict) -> float:
    sizes = Counter()
    for s in line["spans"]:
        sizes[round(s["size"] * 2) / 2] += len(s.get("text", "").strip()) or len(s.get("chars", ()))
    return sizes.most_common(1)[0][0] if sizes else 0.0


def _read_page(page: pymupdf.Page, m: pymupdf.Matrix, with_chars: bool) -> _Page:
    """The lines of a page; with ``with_chars``, the place of each character too. A hyphen seen on
    the page may be read as U+00AD: MuPDF gives that one for the hyphen of Arial (app/engine/fonts.py)."""
    import numpy as np  # not at the start of the program (test_e32_demarrage.py)

    data = page.get_text("rawdict" if with_chars else "dict", flags=selection.FLAGS)
    lines: list[_Line] = []
    words: list[tuple[int, str]] = []
    xs, ys, of = [], [], []
    blocks = []
    for b, block in enumerate(data["blocks"]):
        mine = []
        for line in block.get("lines", []):
            first = len(xs)
            if with_chars:
                texts = []
                for chars in selection._words_of_line(line):
                    text = "".join("-" if c["c"] == "\xad" and c["bbox"][2] - c["bbox"][0] > .5 else c["c"]
                                   for c, _span in chars)
                    for c, _span in chars:
                        x0, y0, x1, y1 = c["bbox"]
                        xs.append((x0 + x1) / 2)
                        ys.append((y0 + y1) / 2)
                        of.append(len(words))
                    words.append((len(lines), text))
                    texts.append(text)
                text = " ".join(texts)
            else:
                text = "".join(s["text"] for s in line["spans"]).replace("\xad", "-")
            if not text.strip():
                continue
            box = pymupdf.Rect(line["bbox"]) * m
            box.normalize()
            lines.append(_Line(text, _size_of(line), box.x0, box.y0, b, first))
            mine.append(lines[-1])
        if mine:
            blocks.append(exporter._Item("text", block["bbox"], mine=mine))
    rank = 0
    for item in exporter.reading_order(blocks, data.get("width") or page.rect.width):
        for line in item.mine:
            line.rank = rank
            rank += 1
    x, y = np.array(xs, dtype=float), np.array(ys, dtype=float)
    shown = page.rect if m == pymupdf.Matrix(1, 1) else page.rect * m
    return _Page(lines, words, x * m.a + y * m.c + m.e, x * m.b + y * m.d + m.f,
                 np.array(of, dtype=int), abs(shown.height))


# What is kept of the pages read, by their revision: a page that does not change is read once.
_titles: dict[int, dict] = {}                   # what the search of the titles needs
_marks: dict[int, dict[tuple, dict]] = {}       # boxes of a mark -> its text and its place
_listed: list[dict] = []                        # the last list of the annotations


def _forget() -> None:
    _titles.clear()
    _marks.clear()
    _listed.clear()


document.on_close(_forget)


def _survey(read: _Page) -> dict:
    """What a page says of its titles: the size of its letters, its lines, its edges."""
    sizes: Counter = Counter()
    edges = set()
    lines = []
    for line in sorted(read.lines, key=lambda it: it.rank):
        text = _one_line(line.text)
        sizes[line.size] += len(text)
        if line.y < read.height * exporter._EDGE or line.y > read.height * (1 - exporter._EDGE):
            edges.add(text)
        if len(lines) < MAX_LINES:
            lines.append((line.rank, line.size, line.block, text[:MAX_TITLE + 1], round(line.x, 1), round(line.y, 1)))
    return {"sizes": sizes, "edges": edges, "lines": lines}


def _passage(read: _Page, boxes: list, top: float) -> dict:
    """The text of the page under the boxes of one mark: {text, rank, end: nothing but the edge of
    the page follows it, start: nothing but the edge comes before it}."""
    import numpy as np  # not at the start of the program (test_e32_demarrage.py)

    inside = np.zeros(len(read.cx), dtype=bool)
    for x, y, w, h, angle in boxes:
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        dx, dy = read.cx - x, read.cy - y
        along, across = dx * c + dy * s, dy * c - dx * s
        inside |= (along >= 0) & (along <= w) & (across >= 0) & (across <= h)
    found = np.flatnonzero(inside)
    if not len(found):
        above = [line.rank for line in read.lines if line.y < top]
        return {"text": "", "rank": max(above) if above else 0, "start": False, "end": False}
    lines: dict[int, list[str]] = {}
    size, last_word, first_char = 0, -1, {}
    for i in found:
        w = int(read.word_of[i])
        if w != last_word:
            n, text = read.words[w]
            if size > MAX_PASSAGE:
                break
            first = int(np.searchsorted(read.word_of, w))
            kept = "".join(text_of for text_of, on in zip(_pieces(read, w, text), inside[first:]) if on)
            lines.setdefault(n, []).append(kept)
            size += len(kept) + 1
            last_word = w
            first_char.setdefault(n, int(i))
    # two columns read one after the other, whatever the order the file writes them in
    texts = [" ".join(lines[n]) for n in sorted(lines, key=lambda n: read.lines[n].rank)]
    known = frozenset()
    if any(t.rstrip()[-1:] in _HYPHENS for t in texts[:-1]):
        known = {w.strip(".,;:()«»").replace("’", "'").lower() for _n, w in read.words}
    ranks = [read.lines[n].rank for n in lines]
    low, high = min(ranks), max(ranks)
    ends = {line.rank: line for line in read.lines if line.rank in (low, high)}

    def edge(line: _Line, bottom: bool) -> bool:
        far = line.y > read.height * (1 - exporter._EDGE) if bottom else line.y < read.height * exporter._EDGE
        return far or not re.search(r"[^\W\d_]{2}", line.text)

    first_line, last_line = ends[low], ends[high]
    begin = first_line.chars
    after = [line.chars for line in read.lines if line.chars > last_line.chars]
    stop = (min(after) if after else len(read.cx)) - 1
    return {"text": join_lines(texts, known), "rank": low, "cut": size > MAX_PASSAGE,
            "start": bool(inside[begin]) and all(edge(line, False) for line in read.lines if line.rank < low),
            "end": bool(inside[stop]) and all(edge(line, True) for line in read.lines if line.rank > high)}


def _pieces(read: _Page, word: int, text: str) -> list[str]:
    """The text of a word character by character of the page (one may stand for several letters)."""
    import numpy as np  # not at the start of the program (test_e32_demarrage.py)

    count = int(np.searchsorted(read.word_of, word, side="right") - np.searchsorted(read.word_of, word))
    return list(text) if len(text) == count else [text] + [""] * (count - 1)


# ---- reading the document -------------------------------------------------------------------

def _stale() -> DocumentError:
    return DocumentError("stale_revision", "the document changed since it was read", status=409)


def _listing(revision: Any) -> dict:
    """``annoter.listing``, once per state of the document: thousands of marks take it seconds."""
    with document.locked():
        current = document._s.revision
        found = next((d for d in _listed if d["revision"] == current), None)
    if revision is not None and revision != current:
        raise _stale()
    if found is None:
        found = annoter.listing(current)
        _listed[:] = [found]
    return {**found, "items": [dict(it) for it in found["items"]]}


def _page_of(doc: pymupdf.Document, n: int) -> tuple[pymupdf.Page, int | None]:
    """The page whose text is read and the revision its reading is kept by: none for a scan, whose
    text comes once the OCR has read it."""
    page = selection._text_page(doc, n)
    return page, selection._page_rev(doc, n) if page.parent is doc else None


def _read_marks(revision: int, by_page: dict[int, list[dict]], until: float) -> bool:
    """Give each mark its ``read`` (see ``_passage``); False when time ran out before the end."""
    done = 0
    for n, marks in by_page.items():
        with document.locked() as doc:
            if document._s.revision != revision:
                raise _stale()
            page, rev = _page_of(doc, n)
            kept = _marks.setdefault(rev, {}) if rev is not None else {}
            todo = []
            for it in marks:
                it["read"] = kept.get(tuple(map(tuple, it["boxes"])))
                if it["read"] is None:
                    todo.append(it)
            if not todo:
                continue
            if done and time.monotonic() > until:
                return False
            read = None
            with contextlib.suppress(RuntimeError, ValueError):   # a page MuPDF cannot read
                read = _read_page(page, doc[n].rotation_matrix, True)
                if rev is not None and rev not in _titles:
                    _titles[rev] = _survey(read)
        for it in todo:
            # one call goes on by some marks at least, whatever the time the page took
            if done > 50 and time.monotonic() > until:
                return False
            done += 1
            it["read"] = _passage(read, it["boxes"], it["rect"][1]) if read else \
                {"text": "", "rank": 0, "start": False, "end": False}
            kept[tuple(map(tuple, it["boxes"]))] = it["read"]
    return True


def _read_titles(revision: int, count: int, until: float, whole: bool) -> list[dict] | None:
    """What each page says of its titles, None when time ran out before the end. Not ``whole``:
    until the first page that has a text."""
    out = []
    done = 0
    for n in range(count):
        with document.locked() as doc:
            if document._s.revision != revision:
                raise _stale()
            rev = selection._page_rev(doc, n)
            found = _titles.get(rev) if rev is not None else None
            if found is None:
                if done and time.monotonic() > until:
                    return None
                done += 1
                found = {"sizes": Counter(), "edges": set(), "lines": []}
                with contextlib.suppress(RuntimeError, ValueError):
                    found = _survey(_read_page(doc[n], doc[n].rotation_matrix, False))
                if rev is not None:
                    _titles[rev] = found
        out.append(found)
        if found["sizes"] and not whole:
            break
    return out


def _by_size(surveys: list[dict]) -> list[dict]:
    """The titles told by the size of their letters, as the export to Markdown tells them."""
    whole = exporter._Survey()
    for found in surveys:
        whole.sizes.update(found["sizes"])
        whole.edges.update(found["edges"])
        whole.text_pages += bool(found["sizes"])
    whole.finish()
    titles = []
    for n, found in enumerate(surveys):
        run: list[tuple] = []
        for line in [*found["lines"], None]:
            if line and run and line[1] == run[-1][1] and line[2] == run[-1][2]:
                run.append(line)
                continue
            level = whole.levels.get(run[0][1], 0) if run else 0
            text = join_lines([r[3] for r in run]) if level and len(run) <= 3 else ""
            # a drop cap and a large page number are no titles
            if level and len(re.findall(r"[^\W\d_]", text)) >= 2 and len(text) <= MAX_TITLE \
                    and not any(r[3] in whole.repeated for r in run):
                titles.append({"page": n, "rank": run[0][0], "level": level, "title": text})
            run = [line] if line else []
    return titles


def _by_bookmarks(revision: int, needed: set[int]) -> list[dict]:
    """The bookmarks that lead to a page of the document, at the place of their title in the pages
    ``needed`` (those of the marks), at the top of the others."""
    titles = []
    for item in liens.outline(revision)["items"]:
        target = item["target"]
        text = _one_line(item["title"])[:MAX_TITLE]
        if target.get("kind") != "page" or not text:
            continue
        titles.append({"page": target["page"], "rank": 0, "level": item["level"], "title": text,
                       "point": target.get("point") or (target.get("view") or [None, None])[:2]})
    pages: dict[int, list] = {}
    with document.locked() as doc:
        if document._s.revision != revision:
            raise _stale()
        for n in needed:
            found = _titles.get(selection._page_rev(doc, n))
            pages[n] = found["lines"] if found else []
    for title in titles:
        x, y = title.pop("point")
        lines = pages.get(title["page"])
        if not lines:
            continue
        wanted = title["title"].casefold()
        named = [li for li in lines if li[3] and (wanted == li[3].casefold() or (
            len(li[3]) >= 5 and (wanted.startswith(li[3].casefold()) or li[3].casefold().endswith(wanted))))]
        if named:
            title["rank"] = min(named, key=lambda li: (abs(li[5] - (y or 0)), li[0]))[0]
        elif y is not None:
            below = [li for li in lines if li[5] >= y - 3]
            # x tells the column, when a line begins there
            below = [li for li in below if x and li[4] >= x - 10] or below
            title["rank"] = min(li[0] for li in below) if below else lines[-1][0] + 1
    return [t for _i, t in sorted(enumerate(titles), key=lambda e: (e[1]["page"], e[1]["rank"], e[0]))]


# ---- the passages ---------------------------------------------------------------------------

@dataclass
class _Mark:
    item: dict
    text: str
    comments: list[str] = field(default_factory=list)
    last: dict | None = None     # the last annotation of a passage over several pages


def _said(item: dict) -> str:
    """The public comment of an annotation, "" for none and for a private note."""
    if item["private"] or item["text"].strip() == annoter.PRIVATE_TEXT:
        return ""
    return _comment(item["text"])


def _one_after(a: _Mark, b: _Mark, ends: dict[int, _Mark], starts: dict[int, _Mark]) -> bool:
    """Is ``b`` the end, on the next page, of the passage ``a``?"""
    one, two = a.last or a.item, b.item
    if two["page"] != one["page"] + 1 or one["color"] != two["color"]:
        return False
    if two["id"].startswith(a.item["id"] + "+"):    # a comment of PurePDF over several pages
        return True
    if ends.get(one["page"]) is not a or starts.get(two["page"]) is not b:
        return False
    if one["made_as"] and one["made_as"] == two["made_as"] and one["created"] and one["created"] == two["created"]:
        return True                                 # made by one gesture
    # two gestures, or another software: only a sentence that goes on, never two items of a list
    return one["read"]["end"] and two["read"]["start"] and not a.text.endswith(_SENTENCE_END) \
        and b.text[:1].islower()


def _gather(items: list[dict]) -> list[_Mark]:
    """The passages, in the order of the document: the pieces of one passage together, the comment
    laid on a passage already highlighted under it, the notes set on a passage too."""
    marks = sorted((it for it in items if it["kind"] == "highlight"), key=lambda it: (it["page"], it["read"]["rank"], it["rect"][1], it["rect"][0]))
    by_page: dict[int, list[_Mark]] = {}
    out: list[_Mark] = []
    for it in marks:
        text = it["read"]["text"] + ("…" if it["read"].get("cut") or len(it["boxes"]) >= annoter.MAX_READ_BOXES else "")
        mark = _Mark(it, text, [_said(it)])
        twin = next((o for o in reversed(by_page.get(it["page"], [])[-20:])
                     if text and o.text == text and o.item["read"]["rank"] == it["read"]["rank"]
                     and "comment" in (o.item["made_as"], it["made_as"])), None)
        if twin:
            twin.comments += mark.comments
            if twin.item["made_as"] == "comment":    # the colour is the one of the highlighter
                twin.item = {**it, "boxes": it["boxes"]}
            continue
        by_page.setdefault(it["page"], []).append(mark)
        out.append(mark)
    notes: dict[int, list[dict]] = {}
    for it in items:
        if it["kind"] == "note" and not it["reply"] and it["page"] in by_page and _said(it):
            notes.setdefault(it["page"], []).append(it)
    for n, found in notes.items():
        for note in found[:MAX_ON_A_MARK]:
            x, y = (note["rect"][0] + note["rect"][2]) / 2, (note["rect"][1] + note["rect"][3]) / 2
            under = next((m for m in by_page[n] if _covers(m.item["boxes"], x, y)), None)
            if under:
                under.comments.append(_said(note))
    ends = {n: found[-1] for n, found in by_page.items()}
    starts = {n: found[0] for n, found in by_page.items()}
    whole: list[_Mark] = []
    for mark in out:
        # the pieces before it: the last one of the page before, or the first piece of a comment
        near = [m for m in whole[-200:] if (m.last or m.item)["page"] == mark.item["page"] - 1]
        before = next((m for m in reversed(near) if _one_after(m, mark, ends, starts)), None)
        if before is None:
            whole.append(mark)
            continue
        before.text = join_lines([before.text, mark.text])
        before.comments += mark.comments
        before.last = mark.item
        if ends.get(mark.item["page"]) is mark:
            ends[mark.item["page"]] = before
    for mark in whole:
        bare = _one_line(mark.text).casefold()
        # other software writes the passage itself as its comment: said once
        mark.comments = [c for c in dict.fromkeys(mark.comments) if c and _one_line(c).casefold() != bare]
    return whole


def _covers(boxes: list, px: float, py: float) -> bool:
    for x, y, w, h, angle in boxes:
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        dx, dy = px - x, py - y
        if 0 <= dx * c + dy * s <= w and 0 <= dy * c - dx * s <= h:
            return True
    return False


def _pages_said(first: int, last: int) -> str:
    if first == last:
        return f"page {first + 1}"
    return f"pages {first + 1} {'et' if last == first + 1 else 'à'} {last + 1}"


def _tone_words(tone: str, names: dict) -> tuple[str, str]:
    """(title of the colour, its meaning inside a sentence)."""
    title = names.get(tone) or TONES.get(tone, TONES["other"])
    ours = title in (NAMES.get(tone), TONES.get(tone))
    return title, title[0].lower() + title[1:] if ours else title   # a name chosen stays as typed


def _sections(marks: list[_Mark], titles: list[dict]) -> list[tuple[str, str]]:
    """(key, title) of the section of each passage."""
    if not titles:
        return [(f"p{m.item['page']}", f"Page {m.item['page'] + 1}") for m in marks]
    parents: list[int | None] = []
    path: list[int] = []
    for i, t in enumerate(titles):
        while path and titles[path[-1]]["level"] >= t["level"]:
            path.pop()
        parents.append(path[-1] if path else None)
        path.append(i)
    places = [(t["page"], t["rank"]) for t in titles]
    out, i = [], -1
    for m in marks:
        here = (m.item["page"], m.item["read"]["rank"])
        while i + 1 < len(places) and places[i + 1] <= here:
            i += 1
        out.append(i)
    same = Counter(titles[i]["title"] for i in set(out) if i >= 0)

    def said(i: int) -> str:
        if i < 0:
            return BEFORE
        up = parents[i]
        # « Introduction » of two chapters: the chapter is said too
        return titles[up]["title"] + " › " + titles[i]["title"] if same[titles[i]["title"]] > 1 and up is not None \
            else titles[i]["title"]

    return [(f"t{i}", said(i)) for i in out]


@selection._utf8_out
def read(revision: Any = None, names: dict | None = None, seconds: float = CALL_SECONDS) -> dict:
    """The passages highlighted in the document (see the head)."""
    listed = _listing(revision)
    until = time.monotonic() + seconds
    revision = listed["revision"]
    names = NAMES if names is None else names
    items = listed["items"]
    marks = [it for it in items if it["kind"] == "highlight"]
    by_page: dict[int, list[dict]] = {}
    for it in marks:
        by_page.setdefault(it["page"], []).append(it)
    with document.locked() as doc:
        if document._s.revision != revision:
            raise _stale()
        count = doc.page_count
        held = set(document._s.page_revs)
        for store in (_titles, _marks):
            for old in [k for k in store if k not in held]:
                del store[old]
    out = {"revision": revision, "allowed": listed["allowed"], "complete": True, "titles": None,
           "textless": False, "passages": []}
    if marks and not _read_marks(revision, by_page, until):
        return {**out, "complete": False}
    titles: list[dict] = _by_bookmarks(revision, set(by_page)) if marks else []
    read_text = any(it["read"]["text"] for it in marks)
    out["textless"] = False
    if titles:
        out["titles"] = "bookmarks"
    if not (titles and read_text):
        # the titles told by their size need every page; to know if there is a text, one is enough
        by_size = bool(marks) and not titles
        surveys = _read_titles(revision, count, until, by_size)
        if surveys is None:
            return {**out, "complete": False}
        out["textless"] = not read_text and not any(found["sizes"] for found in surveys)
        if by_size:
            titles = _by_size(surveys)
            out["titles"] = "sizes" if titles else None
    whole = _gather(items)
    total = 0
    for mark, (key, title) in zip(whole, _sections(whole, titles)):
        text = _tidy(mark.text)
        limit = MAX_PASSAGE if total < MAX_SHEET else SHORT
        if len(text) > limit:
            text = text[:limit].rstrip(" …") + "…"
        comments = mark.comments if total < MAX_SHEET else [c[:SHORT] for c in mark.comments[:3]]
        total += len(text) + sum(map(len, comments))
        it, tone = mark.item, mark.item["tone"] or "other"
        tone_title, meaning = _tone_words(tone, names)
        out["passages"].append({
            "id": it["id"], "page": it["page"], "rect": it["rect"], "tone": tone, "color": it["color"],
            "text": text, "comments": comments,
            "where": f"{_pages_said(it['page'], (mark.last or it)['page'])}, {meaning}",
            "section": key, "section_title": title, "tone_title": tone_title})
    return out


# ---- the sheet, as it is copied and written ---------------------------------------------------

@dataclass
class Sheet:
    title: str
    groups: list[tuple[str, list[dict]]]


def compose(by: Any, order: Any, names: dict | None = None, revision: Any = None) -> Sheet:
    """The sheet the page shows: ``order`` holds the ids of its passages, in its order."""
    if by not in ("title", "color") or not isinstance(order, list) or len(order) > annoter.MAX_ITEMS \
            or not all(isinstance(i, str) for i in order) or len(set(order)) != len(order):
        raise DocumentError("invalid_input", "by is title or color, order a list of distinct ids")
    until = time.monotonic() + SHEET_SECONDS
    while True:
        found = read(revision, names)
        revision = found["revision"]
        if found["complete"]:
            break
        if time.monotonic() > until:
            raise DocumentError("fiche_too_long", "the document takes too long to read", status=422)
    known = {p["id"]: p for p in found["passages"]}
    if any(i not in known for i in order):
        raise _stale()
    if not order:
        raise DocumentError("fiche_empty", "the sheet holds no passage", status=422)
    key = "section" if by == "title" else "tone"
    groups: dict[str, tuple[str, list[dict]]] = {}
    natural = found["passages"] if by == "title" else sorted(found["passages"], key=lambda p: list(TONES).index(p["tone"]))
    for p in natural:   # the groups in their own order, whatever the first id asked
        groups.setdefault(p[key], (p["section_title"] if by == "title" else p["tone_title"], []))
    for i in order:
        groups[known[i][key]][1].append(known[i])
    return Sheet("Fiche de révision\u00a0: " + (_one_line(selection._base_name()) or "document"),
                 [g for g in groups.values() if g[1]])


def _comment_lines(text: str) -> list[str]:
    lines = text.split("\n")
    return ["Commentaire\u00a0: " + lines[0], *lines[1:]]


def to_text(sheet: Sheet) -> str:
    out = [sheet.title]
    for title, passages in sheet.groups:
        out += ["", title]
        for p in passages:
            out.append(f"• {p['text'] or NO_TEXT} ({p['where']})")
            out += ["  " + line for c in p["comments"] for line in _comment_lines(c)]
    return "\n".join(out) + "\n"


def _html(sheet: Sheet) -> str:
    esc = html.escape
    out = [f"<h1>{esc(sheet.title)}</h1>"]
    for title, passages in sheet.groups:
        out.append(f"<h2>{esc(title)}</h2><ul>")
        for p in passages:
            said = "".join("<br><i>" + "<br>".join(map(esc, _comment_lines(c))) + "</i>" for c in p["comments"])
            out.append(f"<li>{esc(p['text'] or NO_TEXT)} <small>({esc(p['where'])})</small>{said}</li>")
        out.append("</ul>")
    return "".join(out)


def to_html(sheet: Sheet) -> str:
    """The formatted text of the clipboard: titles, bullets and pages, nothing but text in them."""
    return _html(sheet)


_MD = re.compile(r"[\\`*_\[\]<>|~#$&]")
_MD_START = re.compile(r"^(\s*)([-+=]|\d{1,9}(?=[.)]))")


def _md(text: str) -> str:
    """The text as Markdown shows it as is: no title, link, tag, formula nor comment of its own."""
    text = _MD.sub(lambda m: "\\" + m.group(), text)
    text = re.sub(r"(==|%%|:\/\/)", lambda m: "\\" + m.group()[0] + "\\" + m.group()[1] + m.group()[2:], text)
    start = _MD_START.match(text)
    if start and start.group(2).isdigit():
        return text[:start.end()] + "\\" + text[start.end():]
    return text[:start.start(2)] + "\\" + text[start.start(2):] if start else text


def to_markdown(sheet: Sheet) -> str:
    out = ["# " + _md(sheet.title), ""]
    for title, passages in sheet.groups:
        out += ["## " + _md(title), ""]
        for p in passages:
            lines = [f"{_md(p['text'] or NO_TEXT)} *({_md(p['where'])})*"]
            lines += [_md(line) for c in p["comments"] for line in _comment_lines(c) if line]
            out.append("- " + "\\\n  ".join(lines))
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"


def to_word(sheet: Sheet) -> bytes:
    from docx import Document   # with pdf2docx: loaded by an export only, never at the start
    from docx.oxml.ns import qn
    from docx.shared import Pt

    doc = Document()
    doc.core_properties.title = sheet.title[:255]
    doc.core_properties.author = doc.core_properties.comments = ""
    for lang in doc.styles.element.iter(qn("w:lang")):
        lang.set(qn("w:val"), "fr-FR")
    doc.add_heading(sheet.title, 1)
    for title, passages in sheet.groups:
        doc.add_heading(title, 2)
        for p in passages:
            line = doc.add_paragraph(p["text"] or NO_TEXT, style="List Bullet")
            line.add_run(f" ({p['where']})").font.size = Pt(9)
            for c in p["comments"]:
                for said in _comment_lines(c):
                    run = line.add_run()
                    run.add_break()
                    run.add_text(said)
                    run.italic = True
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


_PDF_CSS = """
body { font-family: sans-serif; font-size: 10.5pt; line-height: 1.4; overflow-wrap: break-word; }
h1 { font-size: 17pt; margin: 0 0 10pt 0; }
h2 { font-size: 12.5pt; margin: 14pt 0 5pt 0; }
ul { margin: 0; padding-left: 14pt; }
li { margin-bottom: 5pt; }
small { font-size: 8.5pt; }
"""


def to_pdf(sheet: Sheet) -> bytes:
    out = io.BytesIO()
    writer = pymupdf.DocumentWriter(out)
    paper = pymupdf.paper_rect("a4")
    story = pymupdf.Story(_html(sheet), user_css=_PDF_CSS)
    more = True
    while more:
        device = writer.begin_page(paper)
        more, _filled = story.place(paper + (56, 56, -56, -56))
        story.draw(device)
        writer.end_page()
    writer.close()
    with pymupdf.open("pdf", out.getvalue()) as doc:
        doc.set_metadata({"title": sheet.title, "producer": "PurePDF"})
        doc.subset_fonts()   # a word of Chinese brings a font of 2 MB
        return doc.tobytes(garbage=3, deflate=True)


_WRITERS = {"md": lambda sheet: to_markdown(sheet).encode("utf-8"), "docx": to_word, "pdf": to_pdf}


def export(path: Any, fmt: Any, by: Any, order: Any, names: dict | None = None, revision: Any = None,
           overwrite: bool = False, confirm_unprotect: bool = False) -> dict:
    """Write the sheet to ``path``. The questions come before the reading: a file that exists
    (``file_exists``), a PDF whose copy is forbidden (``would_remove_protection``)."""
    if not isinstance(fmt, str) or fmt not in FORMATS:
        raise DocumentError("invalid_input", f"format must be one of {sorted(FORMATS)}")
    with document.locked() as doc:
        _ask_unprotect(doc, confirm_unprotect)
    target = check_target(path, FORMATS[fmt], overwrite)
    sheet = compose(by, order, names, revision)
    try:
        data = _WRITERS[fmt](sheet)
    except Exception as exc:  # noqa: BLE001  nothing was written
        raise DocumentError("write_failed", f"write failed: {type(exc).__name__}: {exc}", status=500) from exc

    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(data)

    write_atomic(target, write)
    return {"path": target, "name": os.path.basename(target), "passages": sum(len(g[1]) for g in sheet.groups)}
