"""Page operations of step 02: rotate, delete, move, insert, merge, extract.

Every change of the open document goes through ``document.apply`` (undo, the
"modified" mark); a read goes through ``document.locked()``. No ``Page`` nor the
document itself is kept beyond one call: only page numbers.

``check_target`` and ``write_atomic`` are shared with ``convert.py``: every file
written apart from the document (extract, images, Word) follows the same rules.
"""

from __future__ import annotations

import contextlib
import os
import re
import tempfile
from typing import Callable, Iterable

import pymupdf

from app.engine import document
from app.engine.document import DocumentError
from app.engine.overlay import checked_source

ROTATIONS = (90, 180, 270, -90, -180, -270)


# ---- validation -------------------------------------------------------------

def check_pages(pages: Iterable | None, count: int) -> list[int]:
    """Validated page numbers (0 based), sorted; ``None`` means every page."""
    if pages is None:
        return list(range(count))
    if isinstance(pages, (str, bytes)):
        raise DocumentError("bad_pages", "pages must be a list of page numbers")
    try:
        items = list(pages)
    except TypeError:
        raise DocumentError("bad_pages", "pages must be a list of page numbers") from None
    if not items:
        raise DocumentError("bad_pages", "no page given")
    for n in items:
        if type(n) is not int or not 0 <= n < count:
            raise DocumentError("bad_pages", f"no page {n!r} in a document of {count} pages")
    if len(set(items)) != len(items):
        raise DocumentError("bad_pages", "a page is given twice")
    return sorted(items)


# Spaces (any Unicode space: ordinary, no-break, thin, tab) only at both ends of an item and
# around its dash, never between two digits (B06: « 1 5 » was read as page 15).
_RANGE_ITEM = re.compile(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*")
MAX_RANGE_TEXT = 1000


def parse_range(text, count: int) -> list[int]:
    """Pages (0 based, sorted, once each) of a range written as in a print dialog.

    Step 53, the one reading of a range for printing, PDF to Word and the stamps: page
    numbers from 1, items separated by commas, ``a-b`` for the pages a to b, spaces
    around the commas and dashes only, never between two digits (``"3"``, ``"2-5"``, ``"1, 4, 7-9"``). A page given twice counts
    once. Refused with ``bad_range`` and a ``reason`` the page words in French: ``empty``
    (no page written), ``unreadable`` (``part``: the item that is not a number nor a
    range), ``zero`` (pages start at 1), ``reversed`` (``part``: ``5-2``), ``beyond``
    (``page``, the first number over ``count``, and ``count``)."""
    if not isinstance(text, str) or len(text) > MAX_RANGE_TEXT:
        raise DocumentError("bad_range", "the range must be a text of at most "
                            f"{MAX_RANGE_TEXT} characters", reason="unreadable", part="")
    if not text.strip():
        raise DocumentError("bad_range", "no page written", reason="empty")
    pages: set[int] = set()
    for raw in text.split(","):
        item = raw.strip()
        m = _RANGE_ITEM.fullmatch(raw)
        if not m:
            raise DocumentError("bad_range", f"not a page nor a range: {item!r} (separate the "
                                "pages by a comma)", reason="unreadable", part=item)
        first = int(m.group(1))
        last = int(m.group(2)) if m.group(2) else first
        if first == 0 or last == 0:
            raise DocumentError("bad_range", "pages are numbered from 1", reason="zero")
        if last < first:
            raise DocumentError("bad_range", f"the range {item} goes backwards",
                                reason="reversed", part=item)
        if last > count:
            over = first if first > count else last
            raise DocumentError("bad_range", f"no page {over} in a document of {count} pages",
                                reason="beyond", page=over, count=count)
        pages.update(range(first - 1, last))
    return sorted(pages)


def read_range(text, revision=None) -> dict:
    """``parse_range`` on the open document (route ``POST /api/pages/range``): a read."""
    with document.locked() as d:
        _check_revision(revision)
        return {"pages": parse_range(text, d.page_count), "page_count": d.page_count}


def _check_revision(revision) -> None:
    """Under the document lock: ``revision``, when given, must be the current one.

    Optional: a request without it acts on the document as it is. The page sends the one it
    shows, so that a gesture made on an older view never acts on the pages that took the
    numbers since (same code as ``document.render_png`` and ``selection``)."""
    if revision is None:
        return
    if type(revision) is not int:
        raise DocumentError("bad_request", "revision must be an integer", status=422)
    if revision != document.info()["revision"]:
        raise DocumentError("stale_revision", f"revision {revision} is not the current one",
                            status=409)


# ---- files written apart -----------------------------------------------------

def _current_files() -> list[str]:
    # The file of the open document and the one it was opened from: never a target.
    state = document._s
    return [p for p in (state.path, state.origin) if p]


# Whether two paths name the same file: the one implementation, of document.py.
same_file = document.same_file


_FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f]')


def check_target(path: str, extension: str, overwrite: bool = False) -> str:
    """Absolute path of a file to write apart, or a ``DocumentError``."""
    if not isinstance(path, str) or not path.strip():
        raise DocumentError("bad_path", "no file name given")
    target = os.path.abspath(path.strip())
    name = os.path.basename(target)
    # A name Windows cannot create (a stream doc.pdf:x.pdf, a forbidden character, over 255
    # UTF-16 units) is refused here, never left to fail as a write error (02/B11).
    if _FORBIDDEN.search(name) or len(name.encode("utf-16-le")) // 2 > 255:
        raise DocumentError("bad_name", f"not a file name Windows accepts: {name!r}")
    if os.path.isdir(target):
        raise DocumentError("is_directory", f"is a folder: {target}")
    if not target.lower().endswith(extension):
        raise DocumentError("wrong_extension", f"the file name must end with {extension}: {target}",
                            extension=extension)
    if not document.is_folder(os.path.dirname(target)):
        raise DocumentError("folder_not_found", f"no such folder: {os.path.dirname(target)}")
    if any(same_file(target, current) for current in _current_files()):
        raise DocumentError("is_current_document", f"is the file of the open document: {target}")
    if os.path.exists(target) and not overwrite:
        raise DocumentError("file_exists", f"file exists: {target}", status=409, path=target)
    return target


def write_atomic(target: str, write: Callable[[str], None]) -> None:
    """``write(tmp)`` into a temporary file of the target folder, then replace the target.

    On any failure the temporary file is removed and the target is left untouched; a
    ``DocumentError`` raised by ``write`` reaches the caller as it is.
    """
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=".~", suffix=".tmp", dir=os.path.dirname(target))
        os.close(fd)
        write(tmp)
        document.replace_flushed(tmp, target)
    except DocumentError:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise
    except Exception as exc:
        if tmp is not None:
            with contextlib.suppress(OSError):
                os.remove(tmp)
        raise DocumentError("write_failed", f"write failed: {type(exc).__name__}: {exc}",
                            status=500) from exc


# ---- source PDF (insert, merge) ------------------------------------------------

def read_file(path: str) -> bytes:
    """Bytes of a file chosen by the user, or a ``DocumentError``.

    The path may be local or on the network; a device path is refused before any access,
    as ``document.open_path`` refuses it.
    """
    if isinstance(path, str) and path and "\x00" not in path:
        checked_source(path)
    if not isinstance(path, str) or not os.path.isfile(path):
        raise DocumentError("file_not_found", f"no such file: {path}", status=404)
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except OSError as exc:
        raise DocumentError("file_unreadable", f"cannot read {path}: {exc}", status=409) from None


def _open_source(data: bytes, name: str, index: int, password: str | None) -> pymupdf.Document:
    """Open one source PDF, authenticated; errors name the source by ``index`` and ``name``."""
    where = {"source": index, "name": name}
    try:
        src = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise DocumentError("not_pdf", f"not a readable PDF: {name}: {exc}", **where) from None
    try:
        if not src.is_pdf or src.page_count < 1:
            raise DocumentError("not_pdf", f"not a readable PDF: {name}", **where)
        # A file cut short (copy or download stopped) has no end of file marker in its last
        # 1024 bytes, where PDF readers look for it: MuPDF rebuilds it, its last pages empty,
        # in silence (02/B13). A damaged but whole file is still repaired. Blanks and NUL
        # bytes after the end (padding of a transfer), whatever their length, are not read.
        if b"%%EOF" not in data.rstrip(b" \t\r\n\f\x00")[-1024:]:
            raise DocumentError("pdf_truncated", f"the end of {name} is missing", **where)
        if src.needs_pass:
            if not password:
                raise DocumentError("password_required", f"{name} needs a password", status=401,
                                    **where)
            if not src.authenticate(password):
                raise DocumentError("wrong_password", f"wrong password for {name}", status=401,
                                    **where)
        for page in src:  # a broken page tree fails here, before the document changes
            page.rect
        return src
    except DocumentError:
        src.close()
        raise
    except Exception as exc:
        src.close()
        raise DocumentError("not_pdf", f"not a readable PDF: {name}: {exc}", **where) from None


def _open_sources(sources: list[tuple[bytes, str]], passwords: list | None) -> list[pymupdf.Document]:
    if not sources:
        raise DocumentError("no_source", "no file given")
    passwords = list(passwords or [])
    opened: list[pymupdf.Document] = []
    try:
        for i, (data, name) in enumerate(sources):
            password = passwords[i] if i < len(passwords) else None
            opened.append(_open_source(data, name, i, password))
    except BaseException:
        for src in opened:
            src.close()
        raise
    return opened


_REF = re.compile(r"(\d+)\s+\d+\s+R")


def _field_names(doc: pymupdf.Document) -> dict[int, str]:
    """The names (/T) of the top fields of ``doc`` (/AcroForm /Fields), by xref."""
    kind, value = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/Fields")
    if kind == "xref":
        value = doc.xref_object(int(value.split()[0]), compressed=True)
    elif kind != "array":
        return {}
    names = {}
    for ref in _REF.findall(value):
        kind, name = doc.xref_get_key(int(ref), "T")
        if kind == "string":
            names[int(ref)] = name
    return names


def _rename_doubles(doc: pymupdf.Document, src: pymupdf.Document) -> None:
    """Rename in ``src``, before it is inserted into ``doc``, each top field whose name ``doc``
    has already: « <name>_2 », « <name>_3 », the first number free in both (step 65, 64 B19,
    rule of the human of 2026-12-02). Left to ``insert_pdf``, the field would be named
    « <name> [<xref>] », after a number of an object of ``doc``."""
    if not src.is_form_pdf:
        return
    mine = _field_names(src)
    theirs = set(_field_names(doc).values())
    taken = theirs | set(mine.values())
    for xref, name in mine.items():
        if name not in theirs:
            continue
        k = 2
        while f"{name}_{k}" in taken:
            k += 1
        taken.add(f"{name}_{k}")
        src.xref_set_key(xref, "T", pymupdf.get_pdf_str(f"{name}_{k}"))


def _add_sources(sources, passwords, start_at: Callable[[pymupdf.Document], int], name: str,
                 label: str, revision=None) -> dict:
    opened = _open_sources(sources, passwords)
    try:
        def add(doc: pymupdf.Document) -> int:
            at = start_at(doc)
            added = 0
            for src in opened:
                _rename_doubles(doc, src)
                doc.insert_pdf(src, start_at=at + added)
                added += src.page_count
            return added

        with document.locked() as d:  # step 42: the declaration read under the lock of apply
            _check_revision(revision)
            count, at = d.page_count, start_at(d)  # start_at validates the place, under this hold
            total = sum(src.page_count for src in opened)
            form = document.carries_form(d) or any(document.carries_form(src) for src in opened)
            added = document.apply(name, add, label=label, pages=None if form else [],
                                   order=list(range(at)) + [None] * total + list(range(at, count)))
    finally:
        for src in opened:
            src.close()
    return {**document.info(), "added": added}


# ---- the pages kept, and the document around them ------------------------------------------
#
# ``Document.select`` (MuPDF ``pdf_rearrange_pages``) writes the catalogue again with the pages,
# the outline, the layers and the structure only: the whole /AcroForm goes, so every field stops
# being one in another reader and its calculations are lost, and so do the attached files, the
# scripts of the document, the language and the display preferences. ``select_pages`` puts them
# back. Left out, as before: /OpenAction and /PageLabels (they name a page or its rank), and /XFA
# (its own copy of the form, which would still show and hold the pages removed).

_mu = pymupdf.mupdf
_KEPT_ENTRIES = ("Lang", "ViewerPreferences", "PageLayout", "PageMode", "MarkInfo", "Metadata",
                 "OutputIntents")
_KEPT_NAMES = ("JavaScript", "EmbeddedFiles")
_MAX_FIELD_DEPTH = 64


def _root(doc: pymupdf.Document):
    return _mu.pdf_dict_gets(_mu.pdf_trailer(pymupdf._as_pdf_document(doc)), "Root")


def _widget_numbers(doc: pymupdf.Document) -> set[int]:
    """The object numbers of the annotations of every page (the widgets are among them)."""
    pdf = pymupdf._as_pdf_document(doc)
    found = set()
    for n in range(doc.page_count):
        annots = _mu.pdf_dict_gets(_mu.pdf_lookup_page_obj(pdf, n), "Annots")
        for i in range(_mu.pdf_array_len(annots)):
            found.add(_mu.pdf_to_num(_mu.pdf_array_get(annots, i)))
    found.discard(0)
    return found


def _prune(fields, gone: set[int], dropped: set[int], depth: int = 0) -> None:
    """Take out of the array ``fields`` (/Fields or /Kids) each field whose widgets were all on a
    page removed: its value must not stay in the file. A field that had no widget stays."""
    for i in reversed(range(_mu.pdf_array_len(fields))):
        field = _mu.pdf_array_get(fields, i)
        num = _mu.pdf_to_num(field)
        out = num in gone
        kids = _mu.pdf_dict_gets(field, "Kids")
        if not out and depth < _MAX_FIELD_DEPTH and _mu.pdf_array_len(kids):
            _prune(kids, gone, dropped, depth + 1)
            out = not _mu.pdf_array_len(kids)
        if out:
            if num:
                dropped.add(num)
            _mu.pdf_array_delete(fields, i)


def select_pages(doc: pymupdf.Document, order: list[int], whole: bool = True) -> None:
    """``doc.select(order)`` which keeps the form and what the catalogue says of the document.

    ``whole`` false (an extract): the attached files and the scripts of the document stay out,
    they belong to the whole document and not to the pages taken."""
    root = _root(doc)
    kept = {k: _mu.pdf_dict_gets(root, k) for k in _KEPT_ENTRIES + ("AcroForm",)}
    names = _mu.pdf_dict_gets(root, "Names")
    trees = {k: _mu.pdf_dict_gets(names, k) for k in _KEPT_NAMES} if whole else {}
    before = _widget_numbers(doc)
    doc.select(order)
    root = _root(doc)
    for key, value in kept.items():
        if value.m_internal:
            _mu.pdf_dict_puts(root, key, value)
    trees = {k: v for k, v in trees.items() if v.m_internal}
    if trees:
        names = _mu.pdf_dict_gets(root, "Names")
        if not _mu.pdf_is_dict(names):
            names = _mu.pdf_new_dict(pymupdf._as_pdf_document(doc), 2)
            _mu.pdf_dict_puts(root, "Names", names)
        for key, value in trees.items():
            _mu.pdf_dict_puts(names, key, value)
    form = kept["AcroForm"]
    if not _mu.pdf_is_dict(form):
        return
    _mu.pdf_dict_dels(form, "XFA")
    gone = before - _widget_numbers(doc)
    if not gone:
        return
    dropped: set[int] = set()
    _prune(_mu.pdf_dict_gets(form, "Fields"), gone, dropped)
    order_of_calculation = _mu.pdf_dict_gets(form, "CO")
    for i in reversed(range(_mu.pdf_array_len(order_of_calculation))):
        if _mu.pdf_to_num(_mu.pdf_array_get(order_of_calculation, i)) in gone | dropped:
            _mu.pdf_array_delete(order_of_calculation, i)


# ---- operations ---------------------------------------------------------------

def rotate(pages: Iterable | None, delta: int, revision=None) -> dict:
    """Add ``delta`` degrees to the rotation of ``pages`` (``None``: every page).

    ``revision`` (optional, here and in ``delete``, ``move`` and ``insert``): the one the request
    was built on; another one is refused (``stale_revision``). It is checked, and the pages
    validated, under the hold of the lock that applies."""
    if type(delta) is not int or delta not in ROTATIONS:
        raise DocumentError("bad_rotation", f"rotation must be a multiple of 90 degrees: {delta!r}")

    with document.locked() as d:  # step 42: only the pages turned (a page shared: every page)
        _check_revision(revision)
        selected = check_pages(pages, d.page_count)

        def turn(doc: pymupdf.Document) -> None:
            for n in selected:
                page = doc[n]
                page.set_rotation((page.rotation + delta) % 360)

        document.apply("rotate", turn, label="Rotation des pages", pages=document.own_pages(d, selected))
        return document.info()


def delete(pages: Iterable, revision=None) -> dict:
    """Remove ``pages``; removing every page is refused, the document unchanged."""
    if pages is None:
        raise DocumentError("bad_pages", "no page given")
    with document.locked() as d:  # step 42: the pages kept only change rank, unless a form
        _check_revision(revision)
        count = d.page_count
        selected = set(check_pages(pages, count))
        if len(selected) == count:
            raise DocumentError("cannot_delete_all", "a document keeps at least one page")
        keep = [n for n in range(count) if n not in selected]
        document.apply("delete", lambda doc: select_pages(doc, keep), label="Suppression des pages",
                       pages=None if document.carries_form(d) else [], order=keep)
        return document.info()


def new_order(count: int, moved: list[int], before: int) -> list[int]:
    """Order of the pages once ``moved`` (sorted) is put before page ``before`` (``count``: at the end)."""
    rest = [n for n in range(count) if n not in set(moved)]
    at = sum(1 for n in rest if n < before)
    return rest[:at] + moved + rest[at:]


def move(pages: Iterable, before: int, revision=None) -> dict:
    """Move ``pages``, keeping their order, before page ``before`` of the current order."""
    if pages is None:
        raise DocumentError("bad_pages", "no page given")
    with document.locked() as d:  # step 42: the pages only change rank, unless a form
        _check_revision(revision)
        count = d.page_count
        moved = check_pages(pages, count)
        if type(before) is not int or not 0 <= before <= count:
            raise DocumentError("bad_pages", f"no place {before!r} in a document of {count} pages")
        order = new_order(count, moved, before)
        if order == list(range(count)):
            return {**document.info(), "moved": False}
        document.apply("move", lambda doc: select_pages(doc, order), label="Déplacement des pages",
                       pages=None if document.carries_form(d) else [], order=order)
        return {**document.info(), "moved": True}


def insert(sources: list[tuple[bytes, str]], passwords: list | None, after: int,
           revision=None) -> dict:
    """Insert every page of the source PDF files, in the order given, after page ``after``."""
    def place(doc: pymupdf.Document) -> int:
        if type(after) is not int or not 0 <= after < doc.page_count:
            raise DocumentError("bad_pages",
                                f"no page {after!r} in a document of {doc.page_count} pages")
        return after + 1

    # Refused before any source is read, as before; checked again under the hold that applies.
    with document.locked() as d:
        _check_revision(revision)
        place(d)
    return _add_sources(sources, passwords, place, "insert", "Insertion d'un PDF", revision)


def merge(sources: list[tuple[bytes, str]], passwords: list | None) -> dict:
    """Append the pages of the source PDF files, in the order given."""
    return _add_sources(sources, passwords, lambda doc: doc.page_count, "merge", "Fusion de PDF")


def extract(pages: Iterable, path: str, overwrite: bool = False,
            confirm_unprotect: bool = False) -> dict:
    """Write ``pages``, in the order of the document, to a new PDF file; the document is unchanged.

    Nothing is written without ``confirm_unprotect`` when the document has restrictions
    whose owner password is unknown: the extract would lose them. The extract of a PDF
    opened by a password keeps the protection of the file as "Enregistrer" does
    (``document.working_copy``, step 20): both passwords of the original, as they are,
    whichever opened it; a file written without it is refused (``protection_not_kept``).
    """
    if pages is None:
        raise DocumentError("bad_pages", "no page given")
    target = check_target(path, ".pdf", overwrite)
    with document.locked() as doc:
        selected = check_pages(pages, doc.page_count)
        if document._s.unknown_owner and not confirm_unprotect:
            raise DocumentError("would_remove_protection",
                                "the extract would remove the restrictions of this PDF", status=409)
        protected = document._s.encryption is not None
        if protected:
            part, options = document.working_copy(doc)
        else:
            part, options = document.copy_of(doc), {}
        options.update(garbage=3, deflate=True)

        def write(tmp: str) -> None:
            select_pages(part, selected, whole=False)
            part.save(tmp, **options)
            part.close()
            if protected:
                with open(tmp, "rb") as fh:
                    if not document.keeps_protection(fh.read()):
                        raise DocumentError("protection_not_kept",
                                            "the extract did not keep the protection of the"
                                            " document; nothing was written", status=409)

        try:
            write_atomic(target, write)
        finally:
            if not part.is_closed:
                part.close()
    return {"path": target, "page_count": len(selected)}
