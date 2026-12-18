"""Step 38: the links and the bookmarks of the document, read for the navigation.

Nothing here changes the document. Every reading is done on the raw PDF objects (the /Annots of
a page, the outline items, the catalog), parsed by ``_Parser``, so that the destination is the
one the PDF says (its kind of fit, its point, its zoom) and a link that names a missing page
never wakes MuPDF's own resolution (which prints an error).

Coordinates. Every rectangle and point given to the page is in the space of the displayed page:
points of the page as shown (turned and cropped), origin at its top left, the space of
``page.rect`` and of the page image at zoom 1. A point of the PDF space is taken there by
``page.transformation_matrix * page.rotation_matrix``.

What a target is (``kind``):

* ``page``: a page of this document, ``page`` (0 based), ``fit`` (``XYZ``, ``Fit``, ``FitH``,
  ``FitV`` or ``FitR``; FitB, FitBH and FitBV read as Fit, FitH and FitV), ``point`` [x, y]
  (either may be None: keep the current one), ``zoom`` (XYZ only; None keeps the current one),
  ``view`` (FitR only, the rectangle to show), and ``name`` when it came from a named destination;
* ``uri``: an address the browser of the user may open, ``uri`` (schemes http, https, mailto);
* ``file``: another PDF, ``file`` (as the PDF names it), ``path`` (absolute, or None when the
  document has no folder), ``page`` (0 based, or None), ``exists``;
* ``named``: a named action of navigation, ``action`` (NextPage, PrevPage, FirstPage, LastPage);
* ``missing``: a destination that leads nowhere (a page that does not exist, a name unknown),
  ``name`` when one was given;
* ``refused``: an action the editor never runs, ``reason``: ``launch`` (it starts a program),
  ``script`` (JavaScript), ``scheme`` (an address of another scheme, ``uri`` given),
  ``network`` (another PDF on a network path: reading it could hand the credentials of
  Windows to that computer), ``not_pdf`` (another file that is not a PDF), ``hidden`` (an
  address or a file name that carries a character the user cannot see, see ``_hidden``; neither
  is given), ``unsupported`` (any other action).

The address of a ``uri`` target is the very string ``open_uri`` hands to the system (every
character outside RFC 3986 percent-encoded): what the page shows of it is what opens.

``open_uri`` is the only function with an effect outside the editor: it hands an address of the
document (never one the page sends) to the browser of the user through ``_open_external``, which
the tests replace by a record.
"""

from __future__ import annotations

import ntpath
import os
import re
import subprocess
import sys
import time
import unicodedata
from urllib.parse import quote

import pymupdf

from app.engine import document
from app.engine.document import DocumentError

SCHEMES = ("http", "https", "mailto")
NAVIGATION = ("NextPage", "PrevPage", "FirstPage", "LastPage")
_FITS = {"XYZ": "XYZ", "Fit": "Fit", "FitB": "Fit", "FitH": "FitH", "FitBH": "FitH",
         "FitV": "FitV", "FitBV": "FitV", "FitR": "FitR"}
MAX_URI = 4096
_MAX_DEPTH = 32         # references followed inside one object
_MAX_TREE = 200_000     # nodes of the name tree visited at most
# A hostile PDF must not hold the document: every reading is bounded. MAX_LINKS entries of the
# /Annots of a page are read at most (a page of a real PDF holds a few hundred links), the array
# parsed no further than them; and one call parses PDF objects for _BUDGET_S seconds at most,
# past which every object not read yet reads as null (the links or bookmarks after it are left).
MAX_LINKS = 2000
MAX_MARKS = 20_000      # bookmarks read at most (doc.get_toc has no bound)
_MAX_LEVEL = 64         # levels of bookmarks followed at most
_BUDGET_S = 1.0         # seconds of parse of one call, the loading of its pages by MuPDF apart
_CHECK_EVERY = 512      # values parsed between two looks at the clock
_TREE_BUDGET_S = 0.5    # seconds of the one reading of the name tree of a revision
# ((revision, id of the document), names) of the last name tree read: one reading per revision
_kept_names: tuple[tuple[int, int], dict] | None = None
# the characters kept as they are in an address handed to the browser (RFC 3986: unreserved,
# reserved, and the percent of an escape already there); any other (space, quote, angle bracket,
# a control character) is percent-encoded, so that the address stays one argument
_URI_SAFE = "-._~:/?#[]@!$&'()*+,;=%"


# ---- a reader of PDF objects ---------------------------------------------------------------------

class Name(str):
    """A PDF name (``/Fit``), told apart from a string."""


class Ref(int):
    """An indirect reference (``12 0 R``), by its object number."""


# white space (space, tab, CR, LF, form feed, NUL) and delimiters of PDF, as regular expressions,
# so that a token is scanned in C, not a byte at a time
_TOKEN_END = re.compile(rb"[ \t\r\n\f\x00()<>\[\]{}/%]")
_SPACE = re.compile(rb"(?:[ \t\r\n\f\x00]+|%[^\r\n]*)*")
_REF_TAIL = re.compile(rb"\s+(\d+)\s+R(?![^\s()<>\[\]{}/%])")


class _Parser:
    """Parse the text of one PDF object, as ``doc.xref_object`` gives it. Past ``deadline`` (a
    time of ``time.perf_counter``) the parse stops with a ValueError; ``limit`` keeps the first
    items of the outer array only, the rest of the text never parsed."""

    def __init__(self, text: str, deadline: float | None = None, limit: int | None = None):
        self.s = text.encode("latin-1", "replace")
        self.i = 0
        self.deadline = deadline
        self.limit = limit
        self.count = 0

    def _skip(self) -> None:
        """Past white space and comments."""
        self.i = _SPACE.match(self.s, self.i).end()

    def _token_end(self) -> None:
        """To the end of a name or a word: the next white space or delimiter."""
        m = _TOKEN_END.search(self.s, self.i)
        self.i = m.start() if m else len(self.s)

    def value(self, outer: bool = False):
        self.count += 1
        if self.deadline is not None and self.count % _CHECK_EVERY == 0 and time.perf_counter() > self.deadline:
            raise ValueError("time budget of the reading spent")
        self._skip()
        s = self.s
        if self.i >= len(s):
            raise ValueError("end of object")
        c = s[self.i:self.i + 1]
        if s.startswith(b"<<", self.i):
            self.i += 2
            out = {}
            while True:
                self._skip()
                if s.startswith(b">>", self.i):
                    self.i += 2
                    return out
                key = self.value()
                if not isinstance(key, Name):
                    raise ValueError("dictionary key is not a name")
                out[str(key)] = self.value()
        if c == b"[":
            self.i += 1
            out = []
            while True:
                self._skip()
                if s.startswith(b"]", self.i):
                    self.i += 1
                    return out
                if outer and self.limit is not None and len(out) >= self.limit:
                    return out
                out.append(self.value())
        if c == b"/":
            self.i += 1
            j = self.i
            self._token_end()
            raw = s[j:self.i]
            return Name(re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
                        .decode("utf-8", "replace"))
        if c == b"(":
            return _text(self._literal())
        if c == b"<":
            j = s.index(b">", self.i)
            hexa = re.sub(rb"[^0-9A-Fa-f]", b"", s[self.i + 1:j])
            self.i = j + 1
            if len(hexa) % 2:
                hexa += b"0"
            return _text(bytes.fromhex(hexa.decode()))
        # a number, a reference, true, false or null
        j = self.i
        self._token_end()
        word = s[j:self.i].decode("latin-1")
        if word in ("true", "false"):
            return word == "true"
        if word == "null":
            return None
        if word.isascii() and word.isdigit():
            m = _REF_TAIL.match(s, self.i)
            if m:
                self.i = m.end()
                return Ref(int(word))
            return int(word)
        try:
            return float(word)
        except ValueError:
            raise ValueError(f"unknown token {word!r}") from None

    def _literal(self) -> bytes:
        s = self.s
        self.i += 1
        depth, out = 1, bytearray()
        while self.i < len(s):
            c = s[self.i]
            self.i += 1
            if c == 0x5C:  # backslash
                if self.i >= len(s):
                    break
                e = s[self.i]
                self.i += 1
                simple = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12, 0x28: 0x28, 0x29: 0x29, 0x5C: 0x5C}
                if e in simple:
                    out.append(simple[e])
                elif 0x30 <= e <= 0x37:
                    digits = bytes([e])
                    while len(digits) < 3 and self.i < len(s) and 0x30 <= s[self.i] <= 0x37:
                        digits += s[self.i:self.i + 1]
                        self.i += 1
                    out.append(int(digits, 8) & 0xFF)
                elif e == 0x0D:
                    if self.i < len(s) and s[self.i] == 0x0A:
                        self.i += 1
                elif e != 0x0A:
                    out.append(e)
            elif c == 0x28:
                depth += 1
                out.append(c)
            elif c == 0x29:
                depth -= 1
                if depth == 0:
                    return bytes(out)
                out.append(c)
            else:
                out.append(c)
        return bytes(out)


def _text(raw: bytes) -> str:
    """A PDF string as text: UTF-16 with its mark, UTF-8 with its mark, else one byte a letter."""
    if raw.startswith(b"\xfe\xff"):
        return raw[2:].decode("utf-16-be", "replace")
    if raw.startswith(b"\xff\xfe"):
        return raw[2:].decode("utf-16-le", "replace")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", "replace")
    return raw.decode("latin-1")


class _Reader:
    """The objects of one document, parsed once each, references followed on demand."""

    def __init__(self, doc: pymupdf.Document):
        self.deadline = time.perf_counter() + _BUDGET_S
        self.doc = doc
        self.cache: dict[int, object] = {}
        # page_xref, not doc[i]: loading every page costs about 10 ms each
        self.pages = {doc.page_xref(i): i for i in range(doc.page_count)}
        self._loaded: dict[int, pymupdf.Page] = {}
        self._names: dict[str, object] | None = None

    def page(self, index: int) -> pymupdf.Page:
        """The page, loaded once by this reading. MuPDF loads its annotations with it, in a time
        of its own (0.8 s for a million of them): that time is not taken from the budget of the
        parse, so that the first links of the page are still read."""
        if index not in self._loaded:
            t = time.perf_counter()
            self._loaded[index] = self.doc[index]
            self.deadline += time.perf_counter() - t
        return self._loaded[index]

    def parse(self, text: str, limit: int | None = None):
        """The value of an object text, or None when it is not one or the time is spent."""
        try:
            return _Parser(text, self.deadline, limit).value(outer=True)
        except (ValueError, RuntimeError):
            return None

    def obj(self, xref: int):
        if xref in self.cache:
            return self.cache[xref]
        if time.perf_counter() > self.deadline:
            return None  # not kept: the time is spent, nothing more is read
        self.cache[xref] = None  # a cycle reads as null
        try:
            text = self.doc.xref_object(xref, compressed=True) if 0 < xref < self.doc.xref_length() else None
        except RuntimeError:
            text = None
        value = self.parse(text) if text is not None else None
        self.cache[xref] = value
        return value

    def annots(self, page: pymupdf.Page) -> list | None:
        """The first MAX_LINKS entries of the /Annots of the page, read through MuPDF so that a
        page object or an array of millions of entries is never parsed whole."""
        try:
            kind, text = self.doc.xref_get_key(page.xref, "Annots")
            if kind == "xref":
                xref = int(text.split()[0])
                text = self.doc.xref_object(xref, compressed=True) if 0 < xref < self.doc.xref_length() else ""
                kind = "array" if text.lstrip().startswith("[") else "null"
        except (RuntimeError, ValueError, IndexError):
            return None
        if kind != "array":
            return None
        value = self.parse(text, MAX_LINKS)
        return value if isinstance(value, list) else None

    def get(self, value, depth: int = 0):
        """``value`` with its references followed (a few at most)."""
        while isinstance(value, Ref) and depth < _MAX_DEPTH:
            value = self.obj(int(value))
            depth += 1
        return None if isinstance(value, Ref) else value

    def key(self, d, name: str):
        d = self.get(d)
        return self.get(d.get(name)) if isinstance(d, dict) else None

    def catalog(self) -> dict:
        cat = self.obj(self.doc.pdf_catalog())
        return cat if isinstance(cat, dict) else {}

    def named(self, name: str):
        """The destination of the name, or None: the name tree /Names /Dests first, then the old
        /Dests dictionary of the catalog. The names are read once per revision of the document
        (kept in ``_kept_names``), within _TREE_BUDGET_S seconds of their own: a deep tree read
        again by every call held the document seconds each time."""
        global _kept_names
        if self._names is None:
            key = (document._s.revision, id(self.doc))
            if _kept_names is not None and _kept_names[0] == key:
                self._names = _kept_names[1]
            else:
                saved = self.deadline
                self.deadline = time.perf_counter() + _TREE_BUDGET_S
                try:
                    self._names = self._read_names()
                finally:
                    self.deadline = saved
                _kept_names = (key, self._names)
        return self._names.get(name)

    def _read_names(self) -> dict[str, object]:
        found: dict[str, object] = {}
        old = self.key(self.catalog(), "Dests")
        if isinstance(old, dict):
            for k, v in old.items():
                found.setdefault(k, v)
        tree = self.key(self.key(self.catalog(), "Names"), "Dests")
        stack, seen, visited = [tree], set(), 0
        tree_names: dict[str, object] = {}
        while stack and visited < _MAX_TREE and time.perf_counter() <= self.deadline:
            node = stack.pop()
            if isinstance(node, Ref):
                if int(node) in seen:
                    continue
                seen.add(int(node))
            node = self.get(node)
            visited += 1
            if not isinstance(node, dict):
                continue
            pairs = self.get(node.get("Names"))
            if isinstance(pairs, list):
                for k in range(0, len(pairs) - 1, 2):
                    key = self.get(pairs[k])
                    if isinstance(key, str):
                        tree_names.setdefault(str(key), pairs[k + 1])
            kids = self.get(node.get("Kids"))
            if isinstance(kids, list):
                stack.extend(reversed(kids))
        found.update(tree_names)  # the name tree wins over the old dictionary
        return found


# ---- destinations and actions --------------------------------------------------------------------

def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _display(page: pymupdf.Page, x, y) -> list:
    """The point (x, y) of the PDF space on the displayed page; a None stays None."""
    m = page.transformation_matrix * page.rotation_matrix
    p = pymupdf.Point(x or 0.0, y or 0.0) * m
    out = [round(p.x, 3), round(p.y, 3)]
    # which displayed axis each PDF axis lands on (a turn by 90 or 270 swaps them)
    swap = abs(m.a) < 1e-9
    nx, ny = (1, 0) if swap else (0, 1)
    if x is None:
        out[nx] = None
    if y is None:
        out[ny] = None
    return out


def _explicit(r: _Reader, dest: list, name: str | None) -> dict:
    """An explicit destination [page /Kind args...] of this document."""
    missing = {"kind": "missing", **({"name": name} if name else {})}
    if not dest:
        return missing
    target = dest[0]
    if isinstance(target, Ref):
        index = r.pages.get(int(target))
    elif isinstance(target, int) and not isinstance(target, bool):
        index = target if 0 <= target < r.doc.page_count else None
    else:
        index = None
    if index is None:
        return missing
    page = r.page(index)
    kind = r.get(dest[1]) if len(dest) > 1 else None
    args = [_num(r.get(v)) for v in dest[2:]]
    args += [None] * (4 - len(args))
    fit = _FITS.get(str(kind), "XYZ") if isinstance(kind, Name) else "XYZ"
    out: dict = {"kind": "page", "page": index, "fit": fit}
    if fit == "XYZ":
        out["point"] = _display(page, args[0], args[1]) if str(kind) == "XYZ" else [None, None]
        z = args[2] if str(kind) == "XYZ" else None
        out["zoom"] = z if z and z > 0 else None
    elif fit == "FitH":
        out["point"] = _display(page, None, args[0])
    elif fit == "FitV":
        out["point"] = _display(page, args[0], None)
    elif fit == "FitR":
        if None in args[:4]:
            out["fit"] = "Fit"
        else:
            a = _display(page, args[0], args[1])
            b = _display(page, args[2], args[3])
            out["view"] = [min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])]
    if name:
        out["name"] = name
    return out


def _destination(r: _Reader, dest) -> dict:
    """A destination of this document: an explicit array, or a name to resolve."""
    dest = r.get(dest)
    if isinstance(dest, str):  # a name or a string: a named destination
        name = str(dest)
        found = r.get(r.named(name))
        if isinstance(found, dict):
            found = r.get(found.get("D"))
        if isinstance(found, list):
            return _explicit(r, [r.get(v) if i else v for i, v in enumerate(found)], name)
        return {"kind": "missing", "name": name}
    if isinstance(dest, list):
        return _explicit(r, [r.get(v) if i else v for i, v in enumerate(dest)], None)
    return {"kind": "missing"}


def _file_name(r: _Reader, spec) -> str | None:
    spec = r.get(spec)
    if isinstance(spec, str):
        return str(spec)
    if isinstance(spec, dict):
        for k in ("UF", "F", "DOS", "Unix"):
            v = r.get(spec.get(k))
            if isinstance(v, str) and v:
                return str(v)
    return None


_UNC = re.compile(r"^(\\\\|//)")


def _file_path(name: str, base: str | None) -> tuple[str | None, str | None]:
    """(absolute path, refusal reason) of a file named by a link. The PDF form of an absolute path
    (/C/dossier/fichier.pdf) is read as C:\\dossier\\fichier.pdf. A network path the link names
    itself is refused before any access to it: reading it would hand the credentials of Windows to
    that computer. A relative name stays on the share of a document the user opened there.

    Only two forms are looked for: an absolute path with its drive (C:\\dossier\\x.pdf), and a
    relative name (no colon, no leading separator) in the folder of the document. Any other one
    (relative to a drive or to the root, a device path, a URL, a stream) is refused, reason
    ``unplaced``, before any access: the editor cannot tell where that file is."""
    raw = name.strip()
    m = re.match(r"^/([A-Za-z])/(.*)$", raw)
    if m:
        raw = m.group(1) + ":\\" + m.group(2)
    raw = raw.replace("/", "\\")
    if _UNC.match(raw) or re.match(r"^\\\?\?\\UNC\\", raw, re.IGNORECASE):
        return None, "network"
    if re.match(r"^[A-Za-z]:\\", raw) and ":" not in raw[2:]:
        return ntpath.normpath(raw), None
    if ":" in raw or raw.startswith("\\"):
        return None, "unplaced"
    if not base:
        return None, None
    folder = ntpath.dirname(base.replace("/", "\\"))
    path = ntpath.normpath(ntpath.join(folder, raw))
    if _UNC.match(path) and ntpath.splitdrive(path)[0].lower() != ntpath.splitdrive(folder)[0].lower():
        return None, "network"
    return path, None


def _remote_page(r: _Reader, dest) -> int | None:
    dest = r.get(dest)
    if isinstance(dest, list) and dest:
        first = r.get(dest[0])
        if isinstance(first, int) and not isinstance(first, bool) and first >= 0:
            return first
    return None


# the categories of the characters a text the user must judge never carries: control (Cc),
# format (Cf: the bidirectional marks and isolates, the characters of zero width, the byte order
# mark, the tags), line and paragraph separators (Zl, Zp). Each may hide or reorder what is shown.
_HIDDEN = ("Cc", "Cf", "Zl", "Zp")


def _hidden(text: str) -> bool:
    """True when ``text`` carries a character that is invisible or lays out the text."""
    return any(unicodedata.category(c) in _HIDDEN for c in text)


def _uri_target(uri: str) -> dict:
    uri = uri.strip()
    if _hidden(uri):
        return {"kind": "refused", "reason": "hidden"}
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):", uri)
    scheme = m.group(1).lower() if m else ""
    sent = _safe_uri(uri)
    if scheme not in SCHEMES or len(sent) > MAX_URI:
        return {"kind": "refused", "reason": "scheme", "uri": uri[:MAX_URI]}
    return {"kind": "uri", "uri": sent}


def _action(r: _Reader, action, base: str | None) -> dict:
    action = r.get(action)
    if not isinstance(action, dict):
        return {"kind": "missing"}
    s = str(r.get(action.get("S")) or "")
    if s == "GoTo":
        return _destination(r, action.get("D"))
    if s == "URI":
        uri = r.get(action.get("URI"))
        return _uri_target(str(uri)) if isinstance(uri, str) and uri.strip() else {"kind": "missing"}
    if s == "GoToR":
        name = _file_name(r, action.get("F"))
        if not name:
            return {"kind": "missing"}
        if _hidden(name):
            return {"kind": "refused", "reason": "hidden"}
        if not name.lower().endswith(".pdf"):
            return {"kind": "refused", "reason": "not_pdf", "file": name}
        path, refusal = _file_path(name, base)
        if refusal:
            return {"kind": "refused", "reason": refusal, "file": name}
        exists = bool(path) and os.path.isfile(path)
        out = {"kind": "file", "file": name, "path": path, "page": _remote_page(r, action.get("D")),
               "exists": exists}
        dest = r.get(action.get("D"))
        if isinstance(dest, str) and dest:
            out["name"] = str(dest)  # a named destination of that PDF, resolved once it is open
        return out
    if s == "Launch":
        return {"kind": "refused", "reason": "launch"}
    if s in ("JavaScript", "Rendition"):
        return {"kind": "refused", "reason": "script"}
    if s == "Named":
        n = str(r.get(action.get("N")) or "")
        if n in NAVIGATION:
            return {"kind": "named", "action": n}
    return {"kind": "refused", "reason": "unsupported"}


def _target(r: _Reader, item: dict, base: str | None) -> dict:
    """The target of a link annotation or an outline item: its action /A, else its /Dest."""
    if item.get("A") is not None:
        return _action(r, item.get("A"), base)
    if item.get("Dest") is not None:
        return _destination(r, item.get("Dest"))
    return {"kind": "missing"}


# ---- what the routes call ---------------------------------------------------------------------

def _check_revision(revision) -> dict:
    """The revision and the path of the open document, read under its lock from the private state
    of app.engine.document (read only, as structure.py reads its encryption): document.info()
    loads every page, about 10 ms each."""
    inf = {"revision": document._s.revision, "path": document._s.path}
    if revision is not None and revision != inf["revision"]:
        raise DocumentError("liens_stale", "the document changed since the links were read", status=409)
    return inf


def _page_index(doc: pymupdf.Document, page) -> int:
    if not isinstance(page, int) or isinstance(page, bool) or not 0 <= page < doc.page_count:
        raise DocumentError("liens_no_such_page", "this page does not exist", status=404)
    return page


def _links_of(r: _Reader, index: int, base: str | None) -> list[dict]:
    page = r.page(index)
    annots = r.annots(page)
    out = []
    if not isinstance(annots, list):
        return out
    m = page.transformation_matrix * page.rotation_matrix
    for n, ref in enumerate(annots):
        if time.perf_counter() > r.deadline:
            break  # the time of the reading is spent: the links read so far are given
        item = r.get(ref)
        if not isinstance(item, dict) or str(r.get(item.get("Subtype")) or "") != "Link":
            continue
        rect = r.get(item.get("Rect"))
        if not isinstance(rect, list) or len(rect) != 4 or any(_num(r.get(v)) is None for v in rect):
            continue
        box = pymupdf.Rect(*[_num(r.get(v)) for v in rect]) * m
        box.normalize()
        if box.is_empty:
            continue
        link = {"id": n, "rect": [round(v, 3) for v in box]}
        link.update(_target(r, item, base))
        out.append(link)
    return out


def page_links(page, revision=None) -> dict:
    """The links of one page: ``{revision, page, links: [{id, rect, kind, ...}]}``; ``id`` is the
    place of the annotation in the /Annots of the page."""
    with document.locked() as doc:
        inf = _check_revision(revision)
        index = _page_index(doc, page)
        return {"revision": inf["revision"], "page": index,
                "links": _links_of(_Reader(doc), index, inf.get("path"))}


def named_destination(name, revision=None) -> dict:
    """The target of a named destination of the open document: ``{revision, target}``, a ``page``
    target as an internal link gives it, or ``missing``. A link to another PDF names its place
    there (``name`` of a ``file`` target): the page asks it once that PDF is open."""
    if not isinstance(name, str) or not name or len(name) > MAX_URI:
        raise DocumentError("liens_bad_request", "the name of the destination is missing", status=422)
    with document.locked() as doc:
        inf = _check_revision(revision)
        return {"revision": inf["revision"], "target": _destination(_Reader(doc), name)}


def _outline_items(r: _Reader) -> list[tuple[int, int, dict]]:
    """(level, xref, raw item) of the bookmarks, in the order of ``doc.get_toc`` (an item, its
    children, then the next one), walked on the raw objects: MAX_MARKS items at most, within the
    time of the reading, each item once (a cycle ends there). ``doc.get_toc`` has no bound: an
    outline of 100 000 items held the document about 50 s."""
    root = r.key(r.catalog(), "Outlines")
    first = root.get("First") if isinstance(root, dict) else None
    out: list[tuple[int, int, dict]] = []
    seen: set[int] = set()
    stack = [(first, 1)]
    while stack and len(out) < MAX_MARKS:
        ref, level = stack.pop()
        if not isinstance(ref, Ref) or int(ref) in seen or level > _MAX_LEVEL:
            continue
        seen.add(int(ref))
        item = r.obj(int(ref))
        if not isinstance(item, dict):
            continue
        out.append((level, int(ref), item))
        stack.append((item.get("Next"), level))
        stack.append((item.get("First"), level + 1))
    return out


def _title(doc: pymupdf.Document, xref: int) -> str:
    """The title of a bookmark as MuPDF decodes it (as ``doc.get_toc`` gives it)."""
    try:
        kind, text = doc.xref_get_key(xref, "Title")
    except RuntimeError:
        return " "
    return text if kind == "string" and text else " "


def outline(revision=None) -> dict:
    """The bookmarks, in the order of the outline: ``{revision, items: [{id, level, title, open,
    target}]}``; ``id`` is the place of the item in that order, ``open`` False for an item whose
    children are folded."""
    with document.locked() as doc:
        inf = _check_revision(revision)
        r = _Reader(doc)
        items = []
        for n, (level, xref, raw) in enumerate(_outline_items(r)):
            count = _num(r.get(raw.get("Count")))
            items.append({"id": n, "level": level, "title": _title(doc, xref),
                          "open": not (count is not None and count < 0),
                          "target": _target(r, raw, inf.get("path"))})
        return {"revision": inf["revision"], "items": items}


def _safe_uri(uri: str) -> str:
    """The address as one argument: every character outside RFC 3986 percent-encoded."""
    return quote(uri, safe=_URI_SAFE)


def _open_external(uri: str) -> None:
    """Hand the address to the default browser (or mail program) of the user."""
    if sys.platform == "win32":
        os.startfile(uri)  # noqa: S606 - an address of an allowed scheme, checked by open_uri
    elif sys.platform == "darwin":
        subprocess.Popen(["open", uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        import webbrowser

        webbrowser.open(uri)


def open_uri(source: dict, revision) -> dict:
    """Open in the browser of the user the address of a link (``{page, link}``) or of a bookmark
    (``{bookmark}``) of the document, after the page asked the user. The address is read here from
    the document, never taken from the page: only an address of an allowed scheme opens.
    ``revision`` is required, that of the reading whose address the question showed: a document
    changed since opens nothing (``liens_stale``), so that what opens is what was shown."""
    if not isinstance(source, dict):
        raise DocumentError("liens_bad_request", "the source of the address is missing", status=422)
    if not isinstance(revision, int) or isinstance(revision, bool):
        raise DocumentError("liens_bad_request", "the revision of the reading shown is required", status=422)
    with document.locked() as doc:
        inf = _check_revision(revision)
        r = _Reader(doc)
        target = None
        if "bookmark" in source:
            n = source.get("bookmark")
            marks = _outline_items(r)
            if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < len(marks):
                raise DocumentError("liens_no_such_link", "this bookmark does not exist", status=404)
            target = _target(r, marks[n][2], inf.get("path"))
        else:
            index = _page_index(doc, source.get("page"))
            n = source.get("link")
            target = next((l for l in _links_of(r, index, inf.get("path")) if l["id"] == n), None)
            if target is None:
                raise DocumentError("liens_no_such_link", "this link does not exist", status=404)
    if not target or target.get("kind") != "uri":
        reason = target.get("reason") if target and target.get("kind") == "refused" else None
        code = {"scheme": "liens_refused_scheme", "hidden": "liens_refused_hidden"}.get(reason, "liens_not_uri")
        raise DocumentError(code, "this link is not an address that may open", status=422)
    uri = target["uri"]  # already the string handed to the system, the one the page showed
    try:
        _open_external(uri)
    except OSError as exc:
        raise DocumentError("liens_open_failed", f"the address could not be opened: {type(exc).__name__}",
                            status=500) from None
    return {"opened": uri}
