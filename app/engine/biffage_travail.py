"""Step 92: the work in progress of the window « Biffer le document ».

``search`` reads the pages in a child process and keeps in memory what was found; ``choose`` says
which index gives the replacements (or none, at random); ``rows`` is the list of the window;
``add`` and ``retype`` are the two things the user changes in it; ``make`` writes the copy, reads
it again and gives its bytes, or refuses. One work at a time, for one revision of the document:
``forget`` and any change of the document end it.

``rows()``: ``[{id, kind, genre, value, out, count}]``, by kind then by place in the document; a
picture has ``thumb`` (PNG in base64) and an empty ``out``: it is taken out, not replaced.

What reaches an error: the code, the genre, the row and the page. Never a value nor a replacement;
what the child says of a failure is dropped, for it may quote the page.
"""

from __future__ import annotations

import datetime
import os
import re
import secrets
import threading
from dataclasses import dataclass, field
from typing import Any

from app.engine import convert, document, index_biffage, ocr, pages, partage, secours, word
from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine.document import DocumentError

MAX_ADDED = 200
MAX_SUGGESTED = 30           # indexes tried on a document, the last used first
PREFIX = "biffage_"          # of the phases told to ``partage.progress``


@dataclass
class _Value:
    ident: str
    genre: str
    key: str
    value: str


@dataclass
class _Work:
    ident: str
    revision: int
    chosen: list[int]
    read: list
    pictures: list[dict]
    signed: bool
    texts: dict[int, b.PageText]
    found: list[_Value] = field(default_factory=list)
    added: list[_Value] = field(default_factory=list)
    known: list[_Value] = field(default_factory=list)    # values of the index found here too
    counts: dict[str, int] = field(default_factory=dict)
    index: index_biffage.Index | None = None
    book: b.Book | None = None
    seems: dict[str, dict] = field(default_factory=dict)  # name: what the recognition reads of its letters
    chance: b.Book | None = None                         # the book at random, one for the work
    number: int = 0
    typed: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)  # (genre, key): (value, replacement)

    def name(self) -> str:
        self.number += 1
        return f"v{self.number}"

    def values(self) -> list[_Value]:
        return self.found + self.added + self.known


_lock = threading.RLock()
_work: _Work | None = None


def _current(ident: Any) -> _Work:
    with document.locked():
        revision = document._s.revision
    if _work is None or _work.ident != ident:
        raise b.refuse("biffage_gone", "this work has ended")
    if _work.revision != revision:
        raise b.refuse("stale_revision", "the document changed since it was read")
    return _work


def forget() -> dict:
    global _work
    with _lock:
        _work = None
    return {}


def _run(work, args: tuple, first: str, total: int):
    def step(phase: str, done: int, all_: int) -> None:
        partage._step(done, all_, PREFIX + phase)

    try:
        return word.run(work, args, step, (first, 0, total))
    except DocumentError:
        raise
    except Exception:  # noqa: BLE001 - what it says may quote the page
        raise b.refuse("biffage_failed", "the pages could not be treated", 500) from None


def _source(revision: int, confirm: bool, chosen: list[int] | None = None) -> tuple[bytes, list[int], bool]:
    with document.locked() as doc:
        if revision != document._s.revision:
            raise b.refuse("stale_revision", "the document changed")
        selected = pages.check_pages(chosen, doc.page_count)
        convert._ask_unprotect(doc, confirm)
        part = document.copy_of(doc)
        try:
            return part.tobytes(), sorted(set(selected)), bool(document._s.signed)
        finally:
            part.close()


# ---- reading ----------------------------------------------------------------------------------

def _finder(work: _Work, page: int, items: list[b.Item], cache: dict) -> b.Finder:
    loose = work.read[page]["mode"] == "image"
    if loose not in cache:
        cache[loose] = b.Finder(items, loose=loose)
    return cache[loose]


def _item(work: _Work, v: _Value, book: b.Book) -> b.Item:
    """The item of a row; where a page was read in a picture, with what the recognition makes of the
    letters of another alphabet."""
    item = b.item_of(v.ident, v.genre, v.key, v.value, book)
    if b.family_of(v.genre) == "name" and b.foreign(v.value) and any(page and page["words"] for page in work.read):
        if v.value not in work.seems:
            work.seems[v.value] = copie.seems(v.value, ocr._tessdata())
        item.seems = work.seems[v.value]
    return item


def _count(work: _Work, values: list[_Value]) -> dict[str, int]:
    """How many times each value stands in the pages, the longest counted where two overlap."""
    book = b.Book()
    items = [_item(work, v, book) for v in values]
    counts: dict[str, int] = {v.ident: 0 for v in values}
    cache: dict = {}
    for n, text in work.texts.items():
        for hit, _pieces in b.page_hits(text, _finder(work, n, items, cache)):
            counts[hit.item.row] += 1
    return counts


def _same(values: list[_Value], genre: str, key: str) -> _Value | None:
    family = b.family_of(genre)
    return next((v for v in values if v.key == key and b.family_of(v.genre) == family), None)


def search(revision: int, chosen: list[int] | None = None, confirm_unprotect: bool = False) -> dict:
    """Read the pages and find the values: ``{work, suggested, pages, ...}``. ``suggested``: the
    index whose values are the most often in these pages, or None."""
    global _work
    tessdata = ocr._tessdata()
    data, selected, signed = _source(revision, confirm_unprotect, chosen)
    got = _run(copie.child_read, (data, tessdata, selected), "lecture", len(selected))
    texts = {n: b.PageText([b.Line(*line) for line in got["pages"][n]["lines"]]) for n in selected}
    work = _Work(secrets.token_hex(8), revision, selected, got["pages"], got["pictures"], signed, texts)
    for f in b.detect([texts[n] for n in selected])[:b.MAX_ROWS]:
        work.found.append(_Value(work.name(), f.genre, f.key, f.value))
        for genre, key in b.derived(f.genre, f.key):
            if not _same(work.found, genre, key):
                work.found.append(_Value(work.name(), genre, key, key))
    work.counts = _count(work, work.found)
    work.found = [v for v in work.found if work.counts[v.ident]]
    with _lock:
        if document._s.revision != revision:
            raise b.refuse("stale_revision", "the document changed during the reading")
        _work = work
    return {"work": work.ident, "suggested": _suggested(work), "pages": len(selected), "signed": signed,
            "unread": [n for n in selected if got["pages"][n]["unread"]]}


def _suggested(work: _Work) -> str | None:
    best, most = None, 0
    for row in index_biffage.listed()[:MAX_SUGGESTED]:
        if row["locked"] or not row["readable"]:
            continue
        try:
            index = index_biffage.read(row["id"])
        except DocumentError:
            continue
        same = sum(map(bool, _count(work, [_Value(str(k), v["genre"], v["key"], v["value"]) for k, v in
                                           enumerate(index.values) if v["genre"] in b.GENRES and v["key"]]).values()))
        if same > most:
            best, most = row["id"], same
    return best


# ---- the replacements -------------------------------------------------------------------------

def choose(ident: str, index: str | None = None, password: str | None = None) -> dict:
    """Take the replacements from an index (its id), or at random (None)."""
    with _lock:
        work = _current(ident)
        if index is None:
            if work.chance is None:
                work.chance = b.Book(orderly=False)
                work.chance.avoid_texts(view[0] for t in work.texts.values() for view in t.views)
            work.index, work.known, work.book = None, [], work.chance
        else:
            key = work.index.key if work.index and work.index.ident == index else None
            opened = index_biffage.read(index, password, key)
            _take(work, opened)
        return {"rows": rows(ident), "index": index, "left": _again(work)}


def _again(work: _Work) -> int:
    """The replacements typed so far follow into the book just taken; how many do not, because the
    index already has one for this value: its documents must stay alike."""
    left = 0
    held = [work.index is not None and b.held(g, k, b.Book(work.index.entries)) for g, k in work.typed]
    for taken, ((genre, key), (value, new)) in zip(held, work.typed.items()):
        if b.folded(b.shown(genre, value, work.book)) == b.folded(new):
            continue
        book = work.book.copy()
        try:
            if taken:
                raise b.refuse("biffage_replacement_taken", "the index has its own")
            b.typed(genre, key, value, new, book)
        except DocumentError:
            left += 1
            continue
        work.book = book
        if work.index is None:
            work.chance = book
    return left


def _take(work: _Work, opened: index_biffage.Index) -> None:
    known = []
    for v in opened.values:
        if v["genre"] in b.GENRES and v["key"] and not _same(work.found + work.added + known, v["genre"], v["key"]):
            known.append(_Value(work.name(), v["genre"], v["key"], v["value"]))
    counts = _count(work, work.found + work.added + known) if known else dict(work.counts)
    work.counts.update({v.ident: counts[v.ident] for v in known})
    work.known = [v for v in known if counts[v.ident]]
    book = b.Book(opened.entries, values=opened.values)
    book.avoid_texts(view[0] for t in work.texts.values() for view in t.views)
    work.index, work.book = opened, book


def rows(ident: str) -> list[dict]:
    with _lock:
        work = _current(ident)
        if work.book is None:
            raise b.refuse("biffage_gone", "no replacement chosen")
        out = [{"id": v.ident, "kind": b.kind_of(v.genre), "genre": v.genre, "value": v.value,
                "out": b.shown(v.genre, v.value, work.book), "count": work.counts[v.ident]} for v in work.values()]
        out.sort(key=lambda r: b.KINDS.index(r["kind"]))
        return out + [{"id": p["id"], "kind": "image", "genre": "image", "what": p["what"], "value": "", "out": "",
                       "count": len(p["pages"]), "thumb": p["thumb"]} for p in work.pictures]


def _value(work: _Work, row: Any) -> _Value:
    value = next((v for v in work.values() if v.ident == row), None)
    if value is None:
        raise b.refuse("biffage_gone", "no such row", 404)
    return value


def retype(ident: str, row: str, new: str) -> dict:
    """The replacement typed by the user in a row. The words of a name are shared: other rows may
    change with it."""
    with _lock:
        work = _current(ident)
        v = _value(work, row)
        if not isinstance(new, str) or work.book is None:
            raise b.refuse("biffage_bad_replacement", "no replacement", 422)
        if new.strip() and not copie.writable(new):      # the one proposed stays, in Latin letters
            return {"rows": rows(ident), "latin": True}
        book = work.book.copy()
        b.typed(v.genre, v.key, v.value, new, book)
        work.book = book
        work.typed.pop((v.genre, v.key), None)           # the last one typed is the last one taken again
        work.typed[v.genre, v.key] = (v.value, new)
        if work.index is None:
            work.chance = book
        return {"rows": rows(ident)}


def add(ident: str, text: str) -> dict:
    """A value typed by hand, found in the pages: ``{rows, row}``."""
    with _lock:
        work = _current(ident)
        value = " ".join(text.split()) if isinstance(text, str) else ""
        if not value or len(value) > b.MAX_VALUE:
            raise b.refuse("biffage_bad_value", "an empty or too long value", 422)
        genre = b.genre_of(value)
        key = b.key_of(genre, value)
        if len(re.sub(r"\s", "", key)) < 2:
            raise b.refuse("biffage_bad_value", "a value too short", 422)
        old = _same(work.values(), genre, key)
        if old is None:
            if len(work.added) >= MAX_ADDED:
                raise b.refuse("biffage_bad_value", "too many values", 422)
            new = _Value(work.name(), genre, key, value)
            counts = _count(work, work.values() + [new])
            if not counts[new.ident]:
                inside = _count(work, [new])[new.ident]
                raise b.refuse("biffage_value_held" if inside else "biffage_value_absent",
                               "this value is not read in the pages, or another row holds it", 404,
                               alphabet=b.foreign(value) and any(page and page["words"] for page in work.read))
            work.added.append(new)
            work.counts = counts
            old = new
        return {"rows": rows(ident), "row": old.ident}


# ---- the copy ---------------------------------------------------------------------------------

def _ticked(work: _Work, ticked: Any) -> tuple[list[_Value], list[str]]:
    if not isinstance(ticked, list) or work.book is None:
        raise b.refuse("biffage_bad_value", "no list of rows", 422)
    asked = set(ticked)
    values = [v for v in work.values() if v.ident in asked]
    images = [p["id"] for p in work.pictures if p["id"] in asked]
    if len(values) + len(images) != len(asked):
        raise b.refuse("biffage_gone", "no such row", 404)
    if not asked:
        raise b.refuse("biffage_nothing", "nothing is ticked", 422)
    return values, images


def _items(work: _Work, values: list[_Value]) -> list[b.Item]:
    items = [_item(work, v, work.book) for v in values]
    finder = b.Finder(items)
    for v in values:                                     # an index may know a word that is a name here
        if finder.hits(b.shown(v.genre, v.value, work.book)):
            raise b.refuse("biffage_replacement_is_real", "a replacement is a real value of the document", 422,
                           row=v.ident)
    return items


def _file_name(work: _Work, items: list[b.Item]) -> str:
    """The name of the document with its values replaced; a plain one when a value may be left."""
    with document.locked():
        path = document._s.path
        stem = os.path.basename(path) if path else secours.suggested_name()
    stem = copie.replaced(re.sub(r"\.pdf$", "", stem, flags=re.I), b.Finder(items))
    flat = re.sub(r"[\W_]", "", b.fold(stem)[0])
    outs = {re.sub(r"[\W_]", "", b.fold(o)[0]) for i in items for o in [i.out, *i.words.values()]}
    for item in items:
        for key in (item.key.split() if b.family_of(item.genre) == "name" else [item.key.casefold()]):
            key = re.sub(r"[\W_]", "", key)
            keys = [key]
            if item.genre == "telephone":
                keys = [key[-9:]]                        # 33612345678
            elif b.family_of(item.genre) == "date":
                day = datetime.date.fromisoformat(item.key)
                keys = [f"{day:{f}}" for f in ("%d%m%Y", "%d%m%y", "%Y%m%d", "%y%m%d")]
            if any(len(k) >= 3 and k in flat and not any(k in o for o in outs) for k in keys):
                stem = partage.FALLBACK_NAME
    return partage.clean_name(stem) + " biffé"


def proposed_name(ident: str, ticked: list[str]) -> dict:
    with _lock:
        work = _current(ident)
        values, _images = _ticked(work, ticked)
        return {"name": _file_name(work, _items(work, values)) + ".pdf"}


def make(ident: str, ticked: list[str], confirm_unprotect: bool = False) -> tuple[bytes, dict]:
    """The bytes of the copy, read again, and its report. The index is written before the copy is
    given: a copy whose replacements would be known nowhere is never delivered."""
    with _lock:
        work = _current(ident)
        values, images = _ticked(work, ticked)
        items = _items(work, values)
        name, index, book = _file_name(work, items), work.index, work.book
        shown = {v.ident: b.shown(v.genre, v.value, book) for v in values}
    tessdata = ocr._tessdata()
    data, _all, signed = _source(work.revision, confirm_unprotect)
    got = _run(copie.child_make, (data, tessdata, items, images, work.chosen, work.read), "ecriture", len(work.chosen))
    if "leak" in got:
        leak = got["leak"]
        genre = next((v.genre for v in values if v.ident == leak["row"]), "")
        raise b.refuse("biffage_leak", f"a value is still in the copy ({leak['where']})", 409,
                       row=leak["row"], genre=genre, page=leak["page"], where=leak["where"])
    if index is not None:
        _keep(index, book, values, shown)
    return got["data"], {**got["report"], "name": name + ".pdf", "signature_lost": signed}


def _keep(index: index_biffage.Index, book: b.Book, values: list[_Value], shown: dict[str, str]) -> None:
    """Add to the index what this copy used, and nothing of what was only proposed."""
    used = {("entry", e["family"], e["key"]) for e in index.entries}
    for v in values:
        family = b.family_of(v.genre)
        if family == "name":
            used |= {("entry", "whole", v.key)} | {("entry", "word", w) for w in v.key.split()}
        else:
            used.add(("entry", family, v.key))
            used |= {("entry", "code", key) for _genre, key in b.derived(v.genre, v.key)}
    entries = [dict(e) for (family, key), e in book.entries.items() if ("entry", family, key) in used]
    rows = [x for x in index.values if x["genre"] in b.GENRES]
    old = {(b.family_of(x["genre"]), x["key"]): x for x in rows if x["key"]}
    new = {**old, **{(b.family_of(v.genre), v.key): {"genre": v.genre, "key": v.key, "value": v.value, "out": shown[v.ident]}
                     for v in values}}
    # what is replaced otherwise from now on: the copies already given hold the former replacement
    now = {(e["family"], e["key"]): e["out"] for e in entries}
    gone = [e for e in index.entries if b._flat_key(now.get((e["family"], e["key"]), "")) != b._flat_key(e["out"])]
    gone += [x for place, x in old.items() if b._flat_key(new[place]["out"]) != b._flat_key(x["out"])]
    former = {(x["genre"], x["value"], x["out"]): {"genre": x["genre"], "key": "", "value": x["value"], "out": x["out"]}
              for x in [*(x for x in rows if not x["key"]), *gone]}
    before = index.entries, index.values
    index.entries, index.values = entries, [*new.values(), *former.values()]
    try:
        index_biffage.save(index)
    except DocumentError:
        index.entries, index.values = before
        raise


def save(ident: str, ticked: list[str], path: str, overwrite: bool = False, confirm_unprotect: bool = False) -> dict:
    """The copy written where the user chose; nothing is written there before it is ready."""
    target = pages.check_target(path, ".pdf", overwrite)
    data, report = make(ident, ticked, confirm_unprotect)

    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(data)

    pages.write_atomic(target, write)
    return {**report, "path": target, "name": os.path.basename(target), "size": len(data)}


def share(ident: str, ticked: list[str], confirm_unprotect: bool = False) -> dict:
    """The copy in the folder of the shares, for ``app/routes/biffage.py`` to hand over."""
    data, report = make(ident, ticked, confirm_unprotect)
    folder = partage._new_folder()
    target = os.path.join(folder, report["name"])
    try:
        with open(target, "wb") as fh:
            fh.write(data)
    except OSError as error:
        partage._erase(folder)
        raise b.refuse("share_failed", f"the copy was not written: {type(error).__name__}", 500) from None
    return {**report, "path": target, "kind": "pdf", "own": False, "size": len(data)}
