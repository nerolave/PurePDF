"""The current document: the single PDF open in the editor, with its undo history.

Extension contract, engine side (cadre_initial.md, "Le contrat d'extension"):

* ``apply(name, fn, label=None)``: takes a snapshot for undo, runs ``fn(doc)`` on
  the open ``pymupdf.Document`` under the document lock, marks the document
  modified and returns what ``fn`` returned. If ``fn`` raises, the snapshot is
  restored and an ``OperationFailed`` error (code ``operation_failed``) is raised:
  the document is left exactly as before. ``name`` is internal (logs, undo stack,
  ``undo_name``) and is never shown; ``label`` is the French wording given by the
  module, the only one the page shows (failure message, ``undo_label`` and
  ``redo_label`` of ``info()``); without it the page says a generic French message
  that names no operation. Example::

      from app.engine import document
      document.apply("rotate", lambda d: d[0].set_rotation(90), label="Rotation des pages")

* ``before_save(fn)``: registers ``fn(doc)``, called on a working copy of the
  document just before every write (``save``), for instance ``subset_fonts()`` of
  step 03. It never touches the open document nor its undo history. Returns a
  function that unregisters the hook.
* ``save(path=None, ...)``: writes nothing when the document is unmodified and the
  target is its own file (code ``nothing_to_save``). A signed document modified
  since opening is written to its original file only with
  ``confirm_invalidate_signature=True`` (else code ``would_invalidate_signature``,
  nothing written): no caller can invalidate a signature without that flag.
* Protection kept by ``save`` (step 16): a protected PDF is written with the
  ``/Encrypt`` dictionary it was opened with, as it is (method, permissions, both
  passwords), whichever password opened it (the opening one, the owner one, or
  none for restrictions only). No password is drawn at random nor put in place of
  the other. The temporary file is read back before it replaces the target: when
  its protection differs from the one read at the opening, nothing is replaced
  and the error code is ``protection_not_kept``. ``confirm_unprotect`` is kept
  for the route and has no effect: ``save`` never removes a protection (code
  ``would_remove_protection`` never raised by it); changing or removing one is
  the task « Protection » of step 13 (``declare_encryption``).
* ``declare_encryption(user_pw, owner_pw, permissions, method)`` (step 13): the
  passwords and permissions every later save writes, declared by a module that has
  just written or checked them against the file (see its docstring).
* The password given at the opening stays in memory only (to read the undo
  snapshots, encrypted like the file), forgotten by ``close`` and by the opening of
  another document; it never appears in ``info()``, an error nor a log.
* ``source()`` (step 13): the bytes of the file the open document comes from, as
  read at the opening or written by the last ``save`` (None for no document). A
  module checks a password of the file against them, never against whatever file
  sits at the path now (it may have been replaced on the disk since).
* ``revision`` of ``info()`` never repeats in a process, across documents too:
  page images are addressed by it.
* Step 42, the revision of a page: ``info()["page_revisions"]`` holds one per page, in
  the order of ``info()["pages"]`` (whose dicts keep their form of step 39), drawn from
  a counter of their own, ``_page_revisions`` (never repeated in the process either; the
  revision of the document keeps its draws, one per operation); it changes only when the
  image of that page
  may have changed (None while ``fn`` of ``apply`` runs: the pages then have no stable
  state). ``apply(..., pages=, order=)`` says which:

  * ``pages``: the numbers, in the document obtained, of the pages whose image may
    have changed; they get a new revision. ``None`` (the default, what a caller that
    says nothing gives): every page gets a new one, the behaviour before step 42.
  * ``order``: one entry per page of the document obtained, the number that page had
    before the operation, or None for a new page (a page that only changed its rank
    keeps its revision; the second copy of a page, a duplicate, gets a new one).
    ``None``: the pages kept their ranks, which needs the same page count.

  A declaration that does not fit the document obtained (count, a number out of it, a
  wrong type) gives every page a new revision, never an error. So does a failed
  ``fn``, an ``fn`` that replaced the document (``_reopen``), a settling of step 43 that
  is not known page by page, an opening, a save, a reopening that settles. Undo and
  redo give back the page revisions of the state found again, unless the reopening
  settled it (then all new), and save for a page MuPDF may draw inside a transparency
  group in one document and not in the other (``_transparent``: an /SMask, a blend mode
  other than Normal or a /Group in what the page reaches, its own /Group aside, or a
  doubt; never a page that carries its own transparency group), which gets a new one: MuPDF then renders it from the reopened bytes a level or
  two off the document object its kept image came from. ``render_png(..., page_revision=)`` renders the page
  that carries that revision now, whatever the rank asked (an address kept stays valid
  after a move), and refuses a revision no page carries any more (``stale_revision``).
* ``on_close(fn)`` (step 42): registers ``fn()``, called by every ``close`` (an
  opening of another document closes first), under the document lock, after the state
  is forgotten: a hook then sees no document, as a caller of ``close`` does once it
  returns, and the closing never waits on it. A hook that raises is logged and the
  others still run: the document is closed whatever a hook does. Returns a function
  that unregisters the hook.
* ``before_apply(fn)`` (step 69): registers ``fn(doc, name)``, called by every ``apply`` on
  the open document with the name of the operation, under the lock, before it runs (the JavaScript of MuPDF put off
  before pages of another file are drawn). A hook that raises refuses the operation. Returns a
  function that unregisters the hook.
* ``locked()``: context manager giving the open document for a read under the
  same lock (text extraction, rendering). PyMuPDF is not thread safe and FastAPI
  runs ``def`` routes in a thread pool: every read or write of the document goes
  through this lock.
* Never keep a ``pymupdf.Page`` (or the document itself) beyond one call: undo,
  redo and a failed operation replace the document object. Keep page numbers.
* Coordinates: ``page.get_text("words")`` and insertions use the unrotated page
  space; the page shows ``Editor.onPageClick`` coordinates in that same space.

Errors are ``DocumentError`` with a stable ``code`` that the page translates.
"""

from __future__ import annotations

import contextlib
import itertools
import logging
import math
import os
import re
import secrets
import struct
import sys
import tempfile
import threading
import zlib
from typing import Any, Callable

import pymupdf

# On Windows, ``mkstemp`` takes a folder that refuses the write for a name already taken and
# tries another one, two billion times: the save never came back (33/B17). A free name is
# found at the first try; the bound holds for the whole process, whatever module writes.
tempfile.TMP_MAX = 100

THUMB_MIN_ZOOM = 0.05
MAX_ZOOM = 8.0
# The most pixels of one page image (``render_png``): an A4 page at MAX_ZOOM holds 32
# million, an A3 one 64; beyond the budget the zoom used is lowered.
MAX_PIXELS = 100_000_000

# Step 40: the undo history of a document weighs at most HISTORY_CAP bytes (the sum of
# the snapshots of both stacks); the HISTORY_KEPT most recent undo steps are always kept.
# Read by name at each operation (``_trim``), so a test lowers them by monkeypatch.
# The cap counts each snapshot whole; what it takes in memory is less (``_Kept``).
HISTORY_CAP = 512 * 1024 * 1024
HISTORY_KEPT = 5

log = logging.getLogger(__name__)


class DocumentError(Exception):
    """An error the page shows to the user, identified by ``code``."""

    status = 400

    def __init__(self, code: str, detail: str = "", status: int | None = None, **extra: Any):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail or code
        self.extra = extra
        if status is not None:
            self.status = status


class OperationFailed(DocumentError):
    """Raised when the function given to ``apply`` failed; the document is unchanged."""

    def __init__(self, name: str, cause: BaseException, label: str | None = None):
        super().__init__(
            "operation_failed",
            f"operation {name!r} failed: {type(cause).__name__}: {cause}",
            status=422,
            operation=name,
            label=label,
        )


_lock = threading.RLock()
_hooks: list[Callable[[pymupdf.Document], None]] = []
_close_hooks: list[Callable[[], None]] = []
_apply_hooks: list[Callable[[pymupdf.Document, str], None]] = []  # step 69, see before_apply
# One counter for the whole process: a new document never reuses the revision of
# a previous one, so an image address never names two different renderings.
_revisions = itertools.count(1)
# Step 42: the revisions of the pages, a counter of their own (decision of the arbiter,
# 2026-11-28): the revision of the document still moves by one per operation, whatever
# the number of pages drawn anew, and a page revision never repeats in the process.
_page_revisions = itertools.count(1)


class _Kept:
    """The bytes of an undo step, cut at the end of each PDF object; a part that a step beside it
    (``near``) holds too is kept once for both.

    A snapshot is the whole file: five steps on a PDF of 200 MB held 1 GB, for a few KB that
    differ. ``len`` gives the size of the snapshot, ``bytes`` the snapshot itself. The parts of an
    encrypted file never match (AES draws new bytes at each write): its steps weigh as before."""

    __slots__ = ("parts", "size")
    _CUT = b"endobj"

    def __init__(self, data: bytes, near: "list[_Kept]"):
        known = {part: part for step in near for part in step.parts}
        self.size, self.parts, at = len(data), [], 0
        while at < len(data):
            end = data.find(self._CUT, at)
            end = len(data) if end < 0 else end + len(self._CUT)
            part = data[at:end]
            self.parts.append(known.setdefault(part, part))
            at = end

    def __len__(self) -> int:
        return self.size

    def __bytes__(self) -> bytes:
        return b"".join(self.parts)


class _State:
    def __init__(self) -> None:
        self.doc: pymupdf.Document | None = None
        self.name: str | None = None
        self.path: str | None = None
        # (name, label, snapshot, state_id) per undoable step.
        self.undo: list[tuple[str, str | None, _Kept, int]] = []
        self.redo: list[tuple[str, str | None, _Kept, int]] = []
        # Step 40: undo steps dropped by the cap since the opening (``undo_dropped``).
        self.dropped = 0
        self.state_id = 0
        self.saved_id = 0
        self.next_id = 1
        self.revision = 0
        # Step 42: the revision of each page of the current state, and those of the states
        # of both stacks by state_id (kept apart from the tuples of the stacks, which tests
        # of step 40 read; pruned with them by ``_prune``).
        self.page_revs: list[int] = []
        self.kept_revs: dict[int, tuple[int, ...]] = {}
        self.signed = False
        # File the document was opened from, and whether the user already accepted
        # to invalidate its signature by writing into it.
        self.origin: str | None = None
        self.signature_released = False
        # What the opening guessed of the protection (read by structure.py and by
        # the extract of pages.py), or what declare_encryption declared (written by
        # every save then). Without a declaration, save writes the /Encrypt of the
        # file as it is (step 16) and never these passwords.
        self.encryption: dict[str, Any] | None = None
        self.unknown_owner = False
        # The password that opened the document (None when none was needed): the
        # undo snapshots keep the encryption of the file and are read with it.
        self.password: str | None = None
        # The protection read at the opening (_protection_of plus the rights the
        # password gave), compared with every file written before it replaces
        # the target.
        self.guard: dict[str, Any] | None = None
        # Bytes of the file the document comes from (opening, then every save).
        self.source: bytes | None = None
        # Step 43: the states (``state_id``) whose document was settled, its flag
        # /NeedAppearances lowered in memory; copy_of raises it again on every copy of
        # such a state. Read by ``_flagged``; written at the opening, after an
        # operation (``_after``) and by a reopening that settles (``_reopen``).
        self.flags: dict[int, bool] = {}
        # Whether the last ``_reopen`` settled the document it opened.
        self.reopen_settled = False
        # What the widgets of the current settled state are, kept from the last
        # operation (``_Watch``, see ``_after``), or None.
        self.watch: Any = None


_s = _State()


def _require() -> pymupdf.Document:
    if _s.doc is None:
        raise DocumentError("no_document", "no document is open", status=409)
    return _s.doc


def _snapshot(doc: pymupdf.Document) -> bytes:
    """The bytes of ``doc`` for the undo history, the encryption of its file kept.

    The default of ``tobytes`` (``PDF_ENCRYPT_NONE``) decrypts: a snapshot read back
    then would lose the protection and the rights read at the opening (step 16).
    ``no_new_id``: MuPDF renews the trailer /ID at every write by default, so a
    snapshot read back (refused operation, undo) would not be the document it copies.
    """
    return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_KEEP, no_new_id=True)


def _keep(snapshot: bytes) -> _Kept:
    """``snapshot`` as a step of the history, sharing its parts with the steps beside it. Under the lock."""
    return _Kept(snapshot, [stack[-1][2] for stack in (_s.undo, _s.redo) if stack])


def _load(data: bytes, password: str | None) -> pymupdf.Document:
    """Open bytes of the open document (a snapshot), read with the opening password.

    Only the password the user gave for this document is ever tried, once.
    """
    doc = pymupdf.open(stream=data, filetype="pdf")
    if doc.needs_pass and not (password and doc.authenticate(password)):
        doc.close()
        raise RuntimeError("the snapshot does not open with the password of the opening")
    return doc


def copy_of(doc: pymupdf.Document) -> pymupdf.Document:
    """A copy of the open document ``doc`` to work on, read with the opening password.

    The only way to copy it: ``doc.tobytes()`` with its default (``PDF_ENCRYPT_NONE``)
    strips the encryption of ``doc`` itself in memory, and every later save of the
    session would then be refused (``protection_not_kept``, B31 of step 20).

    Step 43: the copy of a settled state (opened, reopened or made by an operation with
    ``/NeedAppearances true``, ``_flagged``) carries the flag again (the open document
    has it lowered once settled), so every file written from it (save, extract,
    protection, watermark) carries it as before. A move, a deletion or an extract of pages
    keeps the /AcroForm, flag included (``pages.select_pages``).
    """
    copy = _load(_snapshot(doc), _s.password)
    if _flagged():
        try:
            _set_need_appearances(copy, True)
        except Exception:
            copy.close()
            raise
    return copy


def _reopen(data: bytes) -> bool:
    """Make ``data`` the open document, settled when it carries the flag (rule of
    step 43: every document that becomes the open one with the flag raised is settled).
    Whether it was settled is returned and kept in ``_s.reopen_settled`` (read by
    ``apply`` when its operation replaced the document through here)."""
    new, settled = _settling(_load(data, _s.password), data, _s.password)
    _s.watch = None  # its copies belong to the document closed here
    if _s.doc is not None:
        _s.doc.close()
    _s.doc = new
    _s.reopen_settled = settled
    _all_new()  # step 42: another document object; undo and redo give back theirs after
    return settled


# ---- appearances of a form that asks for them to be redrawn (step 43) -----------
#
# A form whose /AcroForm carries /NeedAppearances true makes MuPDF redraw every
# field of a page at each load of that page, in a temporary area: the cost grows
# along a session. Settling writes once, in the document held in memory, the
# appearance MuPDF redraws, then lowers the flag there: the page images stay those
# of the file as it is. ``copy_of`` raises the flag again on every copy. Two gaps,
# accepted by the pilot on 2026-11-27: ``Page.add_widget`` (« Préparer ») and
# ``Document.select`` (move, delete, extract pages) lose the flag on the file as it
# is, which goes back to its appearances of origin; the settled document keeps the
# drawing of MuPDF, the same before and after the gesture.

_mu = pymupdf.mupdf
_NEED_APPEARANCES = _mu.pdf_new_name("NeedAppearances")
_FT = _mu.pdf_new_name("FT")
_FF = _mu.pdf_new_name("Ff")
_BTN = _mu.pdf_new_name("Btn")
_OFF = _mu.pdf_new_name("Off")
_SUBTYPE = _mu.pdf_new_name("Subtype")
_WIDGET = _mu.pdf_new_name("Widget")
_ANNOTS = _mu.pdf_new_name("Annots")
_AP = _mu.pdf_new_name("AP")
_N = _mu.pdf_new_name("N")
_D = _mu.pdf_new_name("D")
_AS = _mu.pdf_new_name("AS")
_BTN_PUSH = 1 << 16


def _acro_form(doc: pymupdf.Document):
    """The /AcroForm dictionary of ``doc`` (a MuPDF object), or None."""
    form = _mu.pdf_dict_getp(_mu.pdf_trailer(pymupdf._as_pdf_document(doc)), "Root/AcroForm")
    return form if form.m_internal and _mu.pdf_is_dict(form) else None


def _needs_appearances(doc: pymupdf.Document) -> bool:
    """Whether ``doc`` carries /NeedAppearances true; a form that cannot be read, no."""
    try:
        form = _acro_form(doc)
        return form is not None and bool(_mu.pdf_to_bool(_mu.pdf_dict_get(form, _NEED_APPEARANCES)))
    except Exception:  # noqa: BLE001  a broken trailer: left as it is, as before step 43
        return False


def _set_need_appearances(doc: pymupdf.Document, value: bool) -> None:
    form = _acro_form(doc)
    if form is not None:
        _mu.pdf_dict_put_bool(form, _NEED_APPEARANCES, int(value))


def _inert(obj) -> bool:
    """A check box or a radio button without any on state in its normal appearance.

    The rule of ``overlay._button_kind`` and ``overlay._on_states`` (step 08, B16),
    written again here: this module is the base, overlay imports it. Such a widget is
    listed read only and refused any write; redrawing it would invent an on state, so
    a settled one keeps none (``_keep_states``).
    """
    if not _mu.pdf_name_eq(_mu.pdf_dict_get_inheritable(obj, _FT), _BTN):
        return False
    if _mu.pdf_to_int(_mu.pdf_dict_get_inheritable(obj, _FF)) & _BTN_PUSH:
        return False
    ap = _mu.pdf_dict_getp(obj, "AP/N")
    if not _mu.pdf_is_dict(ap) or _mu.pdf_is_stream(ap):
        return True
    for i in range(_mu.pdf_dict_len(ap)):
        key = _mu.pdf_dict_get_key(ap, i)
        if _mu.pdf_is_name(key) and not _mu.pdf_name_eq(key, _OFF):
            return False
    return True


def _freeze(doc: pymupdf.Document) -> None:
    """Settle the appearances of ``doc``: for each page, ask MuPDF to redraw each of its
    widgets but the inert buttons, then one update of the page (one update per widget
    costs twenty times more), then lower the flag. Never ``Widget.update()``: it draws
    other images than the ones MuPDF shows for the file as it is."""
    for i in range(doc.page_count):
        _settle_page(doc, i, None)
    _set_need_appearances(doc, False)


def _settle_page(doc: pymupdf.Document, page_no: int, only: set[int] | None) -> None:
    """Settle the widgets of one page (``only``: those of these xrefs), one update.

    A check box or a radio button without any appearance (no /AP /N) is left out: MuPDF
    draws it the same with or without the flag, and redrawing it would invent an on
    state (step 08, B16). Every other button is redrawn, then keeps its states
    (``_keep_states``)."""
    pdf_page = doc[page_no]._pdf_page(required=False)
    if not pdf_page.m_internal:
        return
    buttons = []
    annot = _mu.pdf_first_widget(pdf_page)
    while annot.m_internal:
        obj = _mu.pdf_annot_obj(annot)
        if only is None or _mu.pdf_to_num(obj) in only:
            if not _is_button(obj):
                _mu.pdf_annot_request_resynthesis(annot)
            else:
                states = _states_of(obj)
                if states is not None:
                    buttons.append((obj, states))
                    _mu.pdf_annot_request_resynthesis(annot)
        annot = _mu.pdf_next_widget(annot)
    _mu.pdf_update_page(pdf_page)
    if buttons:
        pdf = pymupdf._as_pdf_document(doc)
        for obj, states in buttons:
            _keep_states(pdf, obj, *states)


# A button once settled keeps what the editor reads of it (step 43, B06 and B07): the
# names of the states of its normal appearance, in their order (``overlay._on_states``
# lists them, the first is the export value written), /AS and /V (MuPDF changes
# neither), and its being inert or not. Only its drawing becomes the one MuPDF redraws:
# MuPDF writes /N anew as /Off and one on state named after /AS (else after the first
# state it finds), and drops /D. So each original state gets the stream MuPDF drew for
# its kind (off or on), no other state is added, and /D is put back. An inert button
# keeps no on state: its single stream becomes the one MuPDF shows. A state /AS names
# that /N does not hold stays absent: MuPDF draws it at each load, flag raised or not,
# the image of the file as it is (probe of tour 3, sonde_etat_absent.py).

def _is_button(obj) -> bool:
    """A check box or a radio button (never a push button)."""
    return bool(_mu.pdf_name_eq(_mu.pdf_dict_get_inheritable(obj, _FT), _BTN)
                and not _mu.pdf_to_int(_mu.pdf_dict_get_inheritable(obj, _FF)) & _BTN_PUSH)


def _states_of(obj):
    """(names of the states of /AP /N, or None for a single stream; /AP /D) of a
    button, read before it is redrawn; None for a button without any appearance."""
    normal = _mu.pdf_dict_getp(obj, "AP/N")
    if _mu.pdf_is_stream(normal):
        names = None
    elif _mu.pdf_is_dict(normal):
        names = [_mu.pdf_dict_get_key(normal, i) for i in range(_mu.pdf_dict_len(normal))]
        names = [k for k in names if _mu.pdf_is_name(k)]
    else:
        return None
    return names, _mu.pdf_dict_getp(obj, "AP/D")


def _absent(obj) -> bool:
    return not obj.m_internal or bool(_mu.pdf_is_null(obj))


def _on(names) -> list:
    return [k for k in names if not _mu.pdf_name_eq(k, _OFF)]


def _keep_states(pdf, obj, names, down) -> None:
    ap = _mu.pdf_dict_get(obj, _AP)
    if not _mu.pdf_is_dict(ap):
        return
    if not _absent(down) and _absent(_mu.pdf_dict_get(ap, _D)):
        _mu.pdf_dict_put(ap, _D, down)
    redrawn = _mu.pdf_dict_get(ap, _N)
    if not _mu.pdf_is_dict(redrawn) or _mu.pdf_is_stream(redrawn):
        return
    if (names is not None and _mu.pdf_dict_len(redrawn) == len(names)
            and all(_mu.pdf_is_stream(_mu.pdf_dict_get(redrawn, k)) for k in names)):
        # the same states (MuPDF keeps one on state at most, so their order too): the
        # common case, a box of /Off and one on state shown off or by its own name
        return
    drawn = [_mu.pdf_dict_get_key(redrawn, i) for i in range(_mu.pdf_dict_len(redrawn))]
    off = _mu.pdf_dict_get(redrawn, _OFF)
    on = next((_mu.pdf_dict_get(redrawn, k) for k in _on(drawn)), None)
    if names is None:  # a single stream, inert: a single stream again, the one shown
        shown_as = _mu.pdf_dict_get(obj, _AS)
        shown = _mu.pdf_dict_get(redrawn, shown_as) if _mu.pdf_is_name(shown_as) else None
        shown = shown if shown is not None and _mu.pdf_is_stream(shown) else None
        if shown is not None:
            _mu.pdf_dict_put(ap, _N, shown)
        else:  # nothing shown: no state on, nothing drawn, inert still
            single = _mu.pdf_new_dict(pdf, 1)
            if _mu.pdf_is_stream(off):
                _mu.pdf_dict_put(single, _OFF, off)
            _mu.pdf_dict_put(ap, _N, single)
        return
    kept = _mu.pdf_new_dict(pdf, len(names))
    for k in names:
        value = off if _mu.pdf_name_eq(k, _OFF) else on
        if value is not None and _mu.pdf_is_stream(value):
            _mu.pdf_dict_put(kept, k, value)
    _mu.pdf_dict_put(ap, _N, kept)


def _settling(doc: pymupdf.Document, data: bytes, password: str | None) -> tuple[pymupdf.Document, bool]:
    """``doc`` (read from ``data``) settled when it carries the flag, else as it is, and
    whether it was settled.

    A settling that fails never refuses a PDF that opens: ``doc``, maybe half settled,
    is dropped, and the bytes are read again as they are (flag raised), as before
    step 43.
    """
    try:
        if not _needs_appearances(doc):
            return doc, False
        _freeze(doc)
        return doc, True
    except Exception as exc:  # noqa: BLE001  any MuPDF failure on a broken form
        log.warning("form appearances left to redraw: %s: %s", type(exc).__name__, exc)
        doc.close()
        return _load(data, password), False


def _flagged() -> bool:
    """Whether the current state of the open document is settled (its copies carry the
    flag again, ``copy_of``). Under the lock."""
    return _s.flags.get(_s.state_id, False)


# The rule of an operation on a settled document (step 43, B05 and B08, then B10 to
# B12, then B15 and B16): on the file as it is the open document still carries the
# flag, and MuPDF redraws every widget at each load from what it reads of it at that
# moment. So after the operation, every widget it touched is redrawn by MuPDF, the way
# of the settling (all the requests of a page, then one update; ``_keep_states`` for the
# buttons), and only them. What a widget reaches is what MuPDF reads to redraw it: its
# dictionary, the fields above it (/Parent) and every object any of them refers to,
# followed through dictionaries and arrays (/MK, /BS, a /DA, /V or /Opt written as an
# object, an /AP dictionary, a /Kids array, the dictionary of a stream), each one
# resolved; never the page (/P, or any /Page, /Pages, /Catalog met), never the widgets
# below a field (the elements of /Kids), never the appearance streams (the settling
# itself writes them; which streams an /AP holds is part of the copy of the widget, or of
# its /AP dictionary when that one is an object, compared then but not followed). A widget is
# touched when one object it reaches differs from what it was before the operation,
# whatever wrote it (a module of a step, ``Widget.update``, ``xref_set_key``, an object
# replaced), so an object two widgets share has both redrawn; or when it is new on a
# page (pages of another form inserted or merged, a widget pasted or made). The common
# entries of /AcroForm (/DA, /DR, /Q, and what they reach) are read by every widget that
# inherits them: when they differ, every widget is touched. A rotation or a move of
# pages touches no widget and redraws nothing; a filling, a resize or a colour in
# « Préparer », a property changed (/MaxLen, /Ff...) redraw the widgets of the field.
#
# What a settled state was (``_Watch``: deep copies of each /Annots and of each object
# reached) is taken at the first operation on it, then kept along with the state it
# describes: after each operation only the widgets touched are walked again, so an
# operation pays one comparison per object watched (``pdf_objcmp``, in C), not one copy.
# Any other state (an undo, a redo, a refused operation, a reopening) drops it, and the
# next operation takes it again.
#
# The flag is taken out of /AcroForm while the operation runs (absent means false,
# nothing is redrawn meanwhile): an operation that writes it false lowers it on its
# own, as PyMuPDF ``Page.add_widget`` does for « Préparer » (family B03 of step 43, gap
# accepted by the pilot on 2026-11-27), and then nothing is redrawn, as on the file as it is,
# where the flag is lost; one that writes it true has brought a flagged form.

_TYPE = _mu.pdf_new_name("Type")
_NOT_FOLLOWED = frozenset(("Page", "Pages", "Catalog"))
_FORM_ENTRIES = ("DA", "DR", "Q")
# In the text of an object: an /AP written inside (three levels of dictionaries, the most
# an /AP holds; a deeper one is followed, which costs more but misses nothing), then the
# references: one under /P is left out (the page), one under /Kids or /AP is compared
# only, the elements of a /Kids array are left out, any other one is followed.
_LEFT_OUT = re.compile(r"/AP\s*<<(?:[^<>]|<<(?:[^<>]|<<[^<>]*>>)*>>)*>>"
                       r"|/P\s+\d+\s+\d+\s+R|/Kids\s*\[[^\]]*\]")
_REF_AT = re.compile(r"(\d+)\s+\d+\s+R")
_SKIP, _OBJECT, _STREAM, _LEAF = 0, 1, 2, 3  # kinds of an object watched


class _Watch:
    """What the widgets of one settled state were, to tell those an operation touched."""
    __slots__ = ("doc", "state", "pages", "members", "reach", "kinds", "children",
                 "objects", "users", "form", "form_objs")

    def __init__(self, doc: pymupdf.Document, state: int) -> None:
        self.doc = doc
        self.state = state
        self.pages: dict[int, Any] = {}  # page object number: copy of its /Annots
        self.members: dict[int, list[int]] = {}  # page object number: its widget xrefs
        self.reach: dict[int, frozenset[int]] = {}  # widget xref: object numbers it reaches
        self.kinds: dict[int, int] = {}  # object number: _SKIP, _OBJECT, _STREAM or _LEAF
        self.children: dict[int, tuple[int, ...]] = {}  # object number: those it refers to
        self.objects: dict[int, Any] = {}  # object number compared: its copy
        self.users: dict[int, set[int]] = {}  # object number: the widgets that reach it
        self.form: tuple[str, ...] | None = None  # text of /DA, /DR, /Q of /AcroForm
        self.form_objs: frozenset[int] = frozenset()  # object numbers they reach


def _copy(obj):
    """A deep copy of what ``obj`` refers to (null for nothing): direct values copied,
    indirect ones kept as references, so it compares by ``pdf_objcmp`` with the object
    of later."""
    return _mu.pdf_deep_copy_obj(_mu.pdf_resolve_indirect(obj))


def _refs(texts: list[str]) -> list[tuple[int, ...]]:
    """For the text of each object, the objects it refers to (negative: compared only):
    an /AP written as an object is compared only, an /AP written inside is left out (its
    streams are drawn by the settling; it is part of the copy of the object). All the
    texts are read at once: one search over them costs far less than one per object."""
    return _refs_in("\0".join(texts))


def _refs_of(objs: list) -> list[tuple[int, ...]]:
    """``_refs`` of the objects ``objs`` (resolved), printed by MuPDF into one buffer."""
    if not objs:
        return []
    buf = _mu.fz_new_buffer(1 << 16)
    out = _mu.FzOutput(buf)
    for obj in objs:
        _mu.pdf_print_obj(out, obj, 1, 1)
        _mu.fz_write_byte(out, 0)
    _mu.fz_close_output(out)
    return _refs_in(_mu.fz_buffer_extract(buf)[:-1].decode("latin-1"))


def _refs_in(joined: str) -> list[tuple[int, ...]]:
    """``_refs`` of texts joined by a NUL (never written raw in the text of an object)."""
    found: list[tuple[int, ...]] = []
    for text in _LEFT_OUT.sub(" ", joined).split("\0"):
        if " R" not in text:  # the common widget: only its page and its appearances
            found.append(())
            continue
        refs = []
        for ref in _REF_AT.finditer(text):
            before = text[max(0, ref.start() - 6):ref.start()].rstrip()
            leaf = before.endswith("/AP") or before.endswith("/Kids")
            refs.append(-int(ref.group(1)) if leaf else int(ref.group(1)))
        found.append(tuple(refs))
    return found


def _known(w: _Watch, num: int, obj, children: tuple[int, ...]) -> None:
    """``_node`` for a widget ``obj`` already resolved (a dictionary)."""
    w.kinds[num] = _OBJECT
    w.children[num] = children
    w.objects[num] = _mu.pdf_deep_copy_obj(obj)


def _node(doc: pymupdf.Document, pdf, w: _Watch, num: int, leaf: bool) -> None:
    """Watch the object ``num`` once: its kind, its copy, the objects it refers to."""
    if num in w.kinds:
        return
    children: tuple[int, ...] = ()
    if num >= _mu.pdf_xref_len(pdf):  # a reference to nothing (or a number in a string)
        w.kinds[num], w.children[num], w.objects[num] = _LEAF, children, None
        return
    ref = _mu.pdf_new_indirect(pdf, num, 0)
    obj = _mu.pdf_resolve_indirect(ref)
    if _absent(obj):
        w.kinds[num], w.children[num], w.objects[num] = _LEAF, children, None
        return
    if _mu.pdf_is_stream(ref):  # an icon of /MK, a font file of /DR: its dictionary
        kind = _STREAM
    elif _mu.pdf_is_dict(obj) and _mu.pdf_to_name(_mu.pdf_dict_get(obj, _TYPE)) in _NOT_FOLLOWED:
        kind = _SKIP
    elif leaf or not (_mu.pdf_is_dict(obj) or _mu.pdf_is_array(obj)):
        kind = _LEAF  # a /Kids array, a value, a free entry (null): compared only
    else:
        kind = _OBJECT
        children = _refs([doc.xref_object(num, compressed=True)])[0]
    w.kinds[num] = kind
    w.children[num] = children
    if kind != _SKIP:
        w.objects[num] = _mu.pdf_deep_copy_obj(obj)


def _walk(doc: pymupdf.Document, pdf, w: _Watch, starts: list[int]) -> frozenset[int]:
    """The objects compared that ``starts`` reach (a negative number: compared, not
    followed)."""
    found: set[int] = set()
    seen: set[int] = set()
    stack = list(starts)
    while stack:
        n = stack.pop()
        leaf = n < 0
        n = -n if leaf else n
        if n in seen or n <= 0:
            continue
        seen.add(n)
        _node(doc, pdf, w, n, leaf)
        if w.kinds[n] != _SKIP:
            found.add(n)
            stack.extend(w.children[n])
    return frozenset(found)


def _add(doc: pymupdf.Document, pdf, w: _Watch, widgets: list[tuple[int, Any]]) -> None:
    """Watch the widgets (xref, dictionary): what each one reaches, and that it reaches
    it."""
    new = [(num, obj) for num, obj in widgets if num not in w.kinds]
    texts = _refs_of([obj for _, obj in new])
    for (num, obj), children in zip(new, texts):
        _known(w, num, obj, children)
    for num, _ in widgets:
        if not w.children[num]:  # the common widget: it reaches itself only
            w.reach[num] = frozenset()
            continue
        reach = _walk(doc, pdf, w, [num]) - {num}
        w.reach[num] = reach
        for n in reach:
            w.users.setdefault(n, set()).add(num)


def _drop(w: _Watch, num: int) -> None:
    """Stop watching the widget ``num``; forget the objects no other widget reaches."""
    for n in w.reach.pop(num, ()):
        users = w.users.get(n)
        if users is not None:
            users.discard(num)
            if not users:
                del w.users[n]
                if n not in w.form_objs and n not in w.reach:
                    _forget(w, n)
    if num not in w.users and num not in w.form_objs:
        _forget(w, num)


def _forget(w: _Watch, n: int) -> None:
    w.kinds.pop(n, None)
    w.children.pop(n, None)
    w.objects.pop(n, None)


def _form_text(doc: pymupdf.Document) -> tuple[str, ...]:
    """The text of /DA, /DR and /Q of /AcroForm, as written (a reference stays one)."""
    cat = doc.pdf_catalog()
    return tuple("%s %s" % doc.xref_get_key(cat, "AcroForm/" + k) for k in _FORM_ENTRIES)


def _take_form(doc: pymupdf.Document, pdf, w: _Watch) -> None:
    text = _form_text(doc)
    old = w.form_objs
    w.form = text
    w.form_objs = frozenset()
    follow = [n for refs in _refs(list(text)) for n in refs]
    w.form_objs = _walk(doc, pdf, w, follow)
    for n in old - w.form_objs:
        if n not in w.users and n not in w.reach:
            _forget(w, n)


def _scan(doc: pymupdf.Document, pdf, w: _Watch, page) -> list[int]:
    """Watch the widgets of the page object ``page``; the xrefs of those it holds that
    ``w`` did not watch yet."""
    annots = _mu.pdf_dict_get(page, _ANNOTS)
    pnum = _mu.pdf_to_num(page)
    w.pages[pnum] = _copy(annots)
    members: list[int] = []
    fresh: list[int] = []
    found: list[tuple[int, Any]] = []
    for j in range(_mu.pdf_array_len(annots)):
        ref = _mu.pdf_array_get(annots, j)
        num = _mu.pdf_to_num(ref)
        if not num:  # a widget written inside /Annots: part of the copy of /Annots
            continue
        if num in w.reach:
            members.append(num)
            continue
        obj = _mu.pdf_resolve_indirect(ref)
        if _mu.pdf_is_dict(obj) and _mu.pdf_name_eq(_mu.pdf_dict_get(obj, _SUBTYPE), _WIDGET):
            members.append(num)
            fresh.append(num)
            found.append((num, obj))
    _add(doc, pdf, w, found)
    w.members[pnum] = members
    return fresh


def _watch(doc: pymupdf.Document) -> _Watch:
    """What the widgets of the open state are: the one kept from the last operation
    when it describes this very document and state, else taken now."""
    kept = _s.watch
    if kept is not None and kept.doc is doc and kept.state == _s.state_id:
        return kept
    _s.watch = None
    w = _Watch(doc, _s.state_id)
    pdf = pymupdf._as_pdf_document(doc)
    _take_form(doc, pdf, w)
    for i in range(doc.page_count):
        _scan(doc, pdf, w, _mu.pdf_lookup_page_obj(pdf, i))
    return w


def _arm(doc: pymupdf.Document) -> _Watch:
    """Before an operation on a settled state: what its widgets are, and the flag taken
    out of /AcroForm (put back by ``_after``, or with the snapshot)."""
    w = _watch(doc)
    form = _acro_form(doc)
    if form is not None:
        _mu.pdf_dict_del(form, _NEED_APPEARANCES)
    return w


def _armed(doc: pymupdf.Document) -> _Watch | None:
    """``_arm``, or None when the form cannot be read (nothing then settled after)."""
    try:
        return _arm(doc)
    except Exception as exc:  # noqa: BLE001  a broken trailer: left as it is
        log.warning("form appearances not watched: %s: %s", type(exc).__name__, exc)
        _s.watch = None
        return None


def _flag_entry(doc: pymupdf.Document) -> bool | None:
    """/NeedAppearances of ``doc`` as written: True, False, or None when absent."""
    form = _acro_form(doc)
    if form is None:
        return None
    value = _mu.pdf_dict_get(form, _NEED_APPEARANCES)
    if not value.m_internal or not _mu.pdf_is_bool(value):
        return None
    return bool(_mu.pdf_to_bool(value))


def _differs(pdf, w: _Watch, n: int) -> bool:
    """Whether the object ``n`` differs from its copy (a free entry gives null)."""
    if n >= _mu.pdf_xref_len(pdf):
        return w.objects[n] is not None
    now = _mu.pdf_resolve_indirect(_mu.pdf_new_indirect(pdf, n, 0))
    copy = w.objects[n]
    if copy is None or _absent(now):
        return (copy is None) != _absent(now)
    if w.kinds[n] == _STREAM:  # a stream compares only with a copy of its dictionary
        now = _mu.pdf_deep_copy_obj(now)
    return bool(_mu.pdf_objcmp(copy, now))


def _touched(doc: pymupdf.Document, w: _Watch) -> tuple[set[int], list[tuple[int, int]], set[int]]:
    """After an operation: the xrefs of the widgets it touched (see the rule above),
    (number, object number) of each page, and the objects that differ. ``w`` then
    watches the pages as they are; the widgets touched stay as they were (``_retake``)."""
    pdf = pymupdf._as_pdf_document(doc)
    load, cmp, kinds = _mu.pdf_load_object, _mu.pdf_objcmp, w.kinds
    # the common case in C: an object, its copy, and a free entry loaded as null
    changed = {n for n, copy in w.objects.items()
               if (_differs(pdf, w, n) if copy is None or kinds[n] == _STREAM
                   else cmp(copy, load(pdf, n)))}
    touched: set[int] = set()
    if w.form != _form_text(doc) or not w.form_objs.isdisjoint(changed):
        touched.update(w.reach)
        changed.update(w.form_objs)
    else:
        for n in changed:
            if n in w.reach:
                touched.add(n)
            touched.update(w.users.get(n, ()))
    pages = []
    for i in range(doc.page_count):
        page = _mu.pdf_lookup_page_obj(pdf, i)
        pnum = _mu.pdf_to_num(page)
        pages.append((i, pnum))
        kept = w.pages.get(pnum)
        if kept is None or _mu.pdf_objcmp(kept, _mu.pdf_resolve_indirect(
                _mu.pdf_dict_get(page, _ANNOTS))):
            touched.update(_scan(doc, pdf, w, page))
    return touched, pages, changed


def _retake(doc: pymupdf.Document, w: _Watch, touched: set[int], changed: set[int]) -> None:
    """Walk again, as they are now (redrawn), the widgets touched and what they reach,
    and the common entries of /AcroForm."""
    pdf = pymupdf._as_pdf_document(doc)
    again = changed | touched
    for num in touched:
        again.update(w.reach.get(num, ()))
    leaves = {n for n in again if w.kinds.get(n) == _LEAF}
    for num in touched:
        _drop(w, num)
    for n in again:
        _forget(w, n)
    _take_form(doc, pdf, w)
    widgets = []
    for num in touched:
        obj = _mu.pdf_resolve_indirect(_mu.pdf_new_indirect(pdf, num, 0))
        if obj.m_internal and _mu.pdf_is_dict(obj):
            widgets.append((num, obj))
    _add(doc, pdf, w, widgets)
    # an object a widget not touched shares with one touched: copied again as it is now
    for n in again:
        if n in w.users and n not in w.kinds:
            _walk(doc, pdf, w, [-n if n in leaves else n])


def _settle_touched(doc: pymupdf.Document, w: _Watch, redraw: bool) -> set[int]:
    """Redraw (``redraw``) the widgets the operation touched, page by page, then make
    ``w`` describe the document as it is now. Returns the numbers of the pages redrawn
    (step 42: their images may have changed)."""
    redrawn: set[int] = set()
    touched, pages, changed = _touched(doc, w)
    if not touched and not changed:
        return redrawn
    if redraw and touched:
        for i, pnum in pages:
            only = touched.intersection(w.members.get(pnum, ()))
            if only:
                redrawn.add(i)
                _settle_page(doc, i, only)
    _retake(doc, w, touched, changed)
    return redrawn


def _after(doc: pymupdf.Document, was: bool, armed: _Watch | None) -> bool:
    """After an operation done on ``doc`` from a state settled (``was``) or not: settle
    what it brought, and return whether the new state is settled. Under the lock.

    * The operation replaced the document (``_reopen``, the conversion of a scan): the
      replacement was settled there when it carried the flag.
    * From a state not settled: an operation that leaves the flag raised (a flagged form
      merged into a PDF without it) has MuPDF redraw every field on the file as it is,
      so the whole document is settled, as at an opening.
    * From a settled state: the widgets it touched (added, or whose dictionary or field
      changed) are settled again, the others were already; unless it lowered the flag
      itself (``Page.add_widget``), when nothing is redrawn. ``armed`` then describes
      the new state and is kept in ``_s.watch`` for the next operation.

    A settling that fails leaves the flag raised in the open document, so that MuPDF
    redraws every field as before step 43: never an operation lost.

    Step 42: ``_redrawn`` is left with the numbers of the pages this settling redrew, or
    None when it is not known page by page (a document replaced or settled whole, a
    failure): ``apply`` then gives every page a new revision.
    """
    global _redrawn
    _redrawn = None
    current = _s.doc
    _s.watch = None
    if current is not doc:
        return _s.reopen_settled
    if not was:
        if not _needs_appearances(current):
            _redrawn = set()
            return False
        try:
            _freeze(current)
            return True
        except Exception as exc:  # noqa: BLE001  any MuPDF failure on a broken form
            log.warning("form appearances left to redraw: %s: %s", type(exc).__name__, exc)
            _set_need_appearances(current, True)
            return False
    try:
        redrawn = set()
        if armed is not None:
            redrawn = _settle_touched(current, armed, _flag_entry(current) is not False)
        _set_need_appearances(current, False)
        _redrawn = redrawn if armed is not None else None  # not watched: not known
        _s.watch = armed
        return True
    except Exception as exc:  # noqa: BLE001  any MuPDF failure on a broken form
        log.warning("form appearances left to redraw: %s: %s", type(exc).__name__, exc)
        _s.watch = None
        _set_need_appearances(current, True)
        return False


# ---- the protection of a file, as written in its trailer (step 16) ---------------

# Entries of /Encrypt that make a protection the same (recipe 16, head).
_ENCRYPT_KEYS = ("Filter", "V", "R", "Length", "P", "O", "U", "OE", "UE", "Perms",
                 "EncryptMetadata", "CF", "StmF", "StrF")
# The bits of /P that give a right (print, modify, copy, annotate, fill, extract for
# accessibility, assemble, print in high quality); the others are reserved.
_PERMISSION_BITS = 0xF3C
_DELIMITERS = "()<>[]{}/%"
_REF = re.compile(r"(\d+)\s+(\d+)\s+R")


def _value_end(text: str, i: int) -> int:
    """Index just after the PDF value that starts at ``text[i]`` (spaces skipped).

    ``text`` is an object as MuPDF prints it (``xref_get_key``, ``xref_object``):
    strings stay in PDF syntax there, hex or literal, so two values are equal
    exactly when their texts are. MuPDF's own string reader of the low level
    binding stops at the first zero byte, which an /O or /U may hold.
    """
    n = len(text)
    while i < n and text[i].isspace():
        i += 1
    if text.startswith("<<", i):
        i += 2
        while True:
            while i < n and text[i].isspace():
                i += 1
            if text.startswith(">>", i):
                return i + 2
            i = _value_end(text, _value_end(text, i))  # key, then its value
    c = text[i]
    if c == "<":
        return text.index(">", i) + 1
    if c == "(":
        depth = 0
        while True:
            ch = text[i]
            if ch == "\\":
                i += 2
                continue
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
    if c == "[":
        i += 1
        while True:
            while i < n and text[i].isspace():
                i += 1
            if text[i] == "]":
                return i + 1
            i = _value_end(text, i)
    ref = _REF.match(text, i)
    if ref:
        return ref.end()
    j = i + 1 if c == "/" else i
    while j < n and not text[j].isspace() and text[j] not in _DELIMITERS:
        j += 1
    if j == i:
        raise ValueError(f"unexpected character {c!r} in a printed PDF object")
    return j


def _entries(text: str) -> dict[str, str]:
    """The top level entries of a dictionary printed by MuPDF: {key: value text}."""
    text = text.strip()
    if not text.startswith("<<"):
        raise ValueError("not a dictionary")
    out: dict[str, str] = {}
    i, n = 2, len(text)
    while True:
        while i < n and text[i].isspace():
            i += 1
        if text.startswith(">>", i):
            return out
        if text[i] != "/":
            raise ValueError("a dictionary key must be a name")
        key_end = _value_end(text, i)
        end = _value_end(text, key_end)
        out[text[i + 1:key_end]] = text[key_end:end].strip()
        i = end


def _resolved(doc: pymupdf.Document, value: str) -> str:
    ref = _REF.fullmatch(value.strip())
    return doc.xref_object(int(ref.group(1)), compressed=True) if ref else value


def _protection_of(doc: pymupdf.Document) -> dict | None:
    """The /Encrypt entries and the first /ID of ``doc``, None when it has no /Encrypt.

    Read from the trailer, which needs no password. Raises on an unreadable entry.
    """
    kind, value = doc.xref_get_key(-1, "Encrypt")
    if kind == "null":
        return None
    entries = _entries(_resolved(doc, value))
    kept = {key: _resolved(doc, entries[key]) for key in _ENCRYPT_KEYS if key in entries}
    kind, value = doc.xref_get_key(-1, "ID")
    first = None
    if kind in ("array", "xref"):
        array = _resolved(doc, value).strip()
        if array.startswith("[") and array[1:].strip() != "]":
            first = _resolved(doc, array[1:_value_end(array, 1)].strip())
    return {"encrypt": kept, "id0": first}


def _guard_of(doc: pymupdf.Document, needs_pass: bool, rc: int | None) -> dict:
    """What a written file must give back: protection, need of a password, rights.

    ``needs_pass`` is read before ``authenticate``: reading ``Document.needs_pass``
    after it tries the empty password again, and MuPDF then loses the key of an
    AES 256 file (its streams no longer decrypt).
    """
    try:
        protection = _protection_of(doc)
    except Exception:
        # Never a refusal to open: the saves of this document are refused instead.
        return {"unreadable": True}
    return {"protection": protection, "needs_pass": bool(needs_pass), "rc": rc,
            "permissions": doc.permissions}


def _declared_kept(written: bytes, enc: dict) -> bool:
    """The file written under a declared protection (step 13) has it."""
    with pymupdf.open(stream=written, filetype="pdf") as copy:
        kind, value = copy.xref_get_key(-1, "Encrypt/P")
        if kind != "int" or (int(value) ^ int(enc["permissions"])) & _PERMISSION_BITS:
            return False
        if bool(copy.needs_pass) != bool(enc["user_pw"]):
            return False
        if not copy.authenticate(enc["owner_pw"]) & 4:
            return False
    if enc["user_pw"]:
        with pymupdf.open(stream=written, filetype="pdf") as copy:
            if not copy.authenticate(enc["user_pw"]) & 2:
                return False
    return True


def _kept(written: bytes) -> bool:
    """Whether the file ``written`` has the protection of the open document (step 16).

    Without a declaration: the same /Encrypt entries and first /ID as the file read
    at the opening, the same need of a password, and the password of the opening
    (the only one known; none for restrictions only) gives the same answer of
    ``authenticate`` and the same permissions. Any failure to read says no.
    """
    try:
        enc = _s.encryption
        if enc and enc.get("declared"):
            return _declared_kept(written, enc)
        guard = _s.guard
        if not guard or guard.get("unreadable"):
            return False
        with pymupdf.open(stream=written, filetype="pdf") as copy:
            if _protection_of(copy) != guard["protection"]:
                return False
            if bool(copy.needs_pass) != guard["needs_pass"]:
                return False
            if guard["needs_pass"] and copy.authenticate(_s.password or "") != guard["rc"]:
                return False
            return copy.permissions == guard["permissions"]
    except Exception:
        return False


def _encryption_method(text: str | None) -> int:
    """Map the encryption description of MuPDF to a method, never a weaker one."""
    t = (text or "").upper()
    if "AES" in t and "128" in t:
        return pymupdf.PDF_ENCRYPT_AES_128
    if "RC4" in t and "128" in t:
        return pymupdf.PDF_ENCRYPT_RC4_128
    if "RC4" in t and "40" in t:
        return pymupdf.PDF_ENCRYPT_RC4_40
    return pymupdf.PDF_ENCRYPT_AES_256


def close() -> None:
    """Close the current document and forget its history."""
    global _s
    with _lock:
        try:
            _s.watch = None  # its copies belong to the document closed here
            if _s.doc is not None:
                _s.doc.close()
            _s = _State()
        finally:
            for hook in list(_close_hooks):
                try:
                    hook()
                except Exception as exc:  # noqa: BLE001  a hook never keeps a document open
                    log.warning("close hook %r failed: %s: %s", hook, type(exc).__name__, exc)


def before_apply(fn: Callable[[pymupdf.Document, str], None]) -> Callable[[], None]:
    """Register ``fn(doc, name)``, called by every ``apply`` before the operation (see the head).
    Returns a function that unregisters it."""
    with _lock:
        _apply_hooks.append(fn)

    def unregister() -> None:
        with _lock:
            if fn in _apply_hooks:
                _apply_hooks.remove(fn)

    return unregister


def on_close(fn: Callable[[], None]) -> Callable[[], None]:
    """Register ``fn()``, called by every ``close`` (see the head). Returns a function
    that unregisters it."""
    with _lock:
        _close_hooks.append(fn)

    def unregister() -> None:
        with _lock:
            if fn in _close_hooks:
                _close_hooks.remove(fn)

    return unregister


def open_bytes(data: bytes, name: str | None = None, path: str | None = None,
               password: str | None = None, discard: bool = False) -> dict:
    """Open a PDF from its bytes. The current document stays open on any error.

    The file is read and checked whole before the refusal ``unsaved_changes``: a file that
    cannot be opened is refused without the question of dropping the changes (01/B05).
    """
    global _described
    with _lock:
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise DocumentError("not_pdf", f"not a readable PDF: {exc}") from None
        try:
            if not doc.is_pdf:
                raise DocumentError("not_pdf", "not a PDF")
            encryption = None
            unknown_owner = False
            rc = None
            opened_by = None
            needs_pass = bool(doc.needs_pass)  # never read after authenticate (_guard_of)
            if needs_pass:
                if not password:
                    raise DocumentError("password_required", "this PDF needs a password", status=401)
                rc = doc.authenticate(password)
                if not rc:
                    raise DocumentError("wrong_password", "wrong password", status=401)
                opened_by = password
                owner = bool(rc & 4)
                # The sense structure.py reads (user_pw == owner_pw: opened by the
                # owner password). Neither save() nor the extract of pages.py ever
                # writes these passwords (steps 16 and 20): they keep the /Encrypt
                # of the file as it is (working_copy).
                encryption = {
                    "method": _encryption_method(doc.metadata.get("encryption")),
                    "permissions": doc.permissions,
                    "user_pw": password,
                    "owner_pw": password if owner else secrets.token_urlsafe(24),
                }
            elif (doc.metadata or {}).get("encryption"):
                unknown_owner = True
            guard = _guard_of(doc, needs_pass, rc)
            if doc.page_count < 1:
                raise DocumentError("not_pdf", "the PDF has no page")
            signed = doc.get_sigflags() in (1, 3)
            pages = _pages(doc)  # what info() reads, so a broken page tree fails here
            if _s.doc is not None and is_modified() and not discard:
                raise DocumentError("unsaved_changes", "the current document has unsaved changes",
                                    status=409)
        except DocumentError:
            doc.close()
            raise
        except Exception as exc:
            # Any PyMuPDF failure while reading the file (page count, metadata,
            # signature flags) is the refusal of an unreadable PDF.
            doc.close()
            raise DocumentError("not_pdf", f"not a readable PDF: {exc}") from None
        except BaseException:
            doc.close()
            raise
        # step 43: settled before the first description of the pages is kept
        doc, settled = _settling(doc, data, opened_by)
        close()
        _s.flags[_s.state_id] = settled
        _s.doc = doc
        _s.name = name or (os.path.basename(path) if path else "document.pdf")
        _s.path = os.path.abspath(path) if path else None
        _s.origin = _s.path
        _s.signed = signed
        _s.repaired = bool(doc.is_repaired)  # step 52: rebuilt by MuPDF (a truncated file), info()
        _s.encryption = encryption
        _s.unknown_owner = unknown_owner
        _s.password = opened_by
        _s.guard = guard
        _s.source = bytes(data)
        _s.revision = next(_revisions)
        _all_new()
        _described = (_s.revision, doc, _frozen(pages))  # read once, kept (step 39)
        return info()


def open_path(path: str, password: str | None = None, discard: bool = False) -> dict:
    """Open a PDF file. It is read into memory, so the original file is never locked.

    The path may be local or on the network (a NAS, a shared folder: decision of the
    human of 2026-11-21); a device path is refused before any access, by the check of
    the images.
    """
    from app.engine.overlay import checked_source  # overlay imports this module

    if not isinstance(path, str) or not path or "\x00" in path:
        raise DocumentError("file_not_found", f"no such file: {path!r}", status=404)
    # the check reads the text given, before any access; the path kept is the one given
    checked_source(path)
    if not os.path.isfile(path):
        raise DocumentError("file_not_found", f"no such file: {path}", status=404)
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        # Removed or replaced by a folder between the check above and the read.
        raise DocumentError("file_not_found", f"no such file: {path}", status=404) from None
    except OSError as exc:
        # Any other refusal of the system (access denied, held without sharing by
        # another program, replaced at this very moment by a save).
        raise DocumentError("file_unreadable", f"cannot read {path}: {exc}", status=409) from None
    return open_bytes(data, path=path, password=password, discard=discard)


def declare_encryption(user_pw: str, owner_pw: str, permissions: int,
                       method: int = pymupdf.PDF_ENCRYPT_AES_256) -> None:
    """Declare the protection of the file the open document comes from (step 13).

    For a module that has just written the open file under these passwords, or has
    just checked ``owner_pw`` against that file by ``Document.authenticate`` (bit 4
    of its answer): every later ``save`` writes ``method``, ``permissions`` (the
    ``/P`` value of the file), ``user_pw`` (the opening password, "" for none: a PDF
    with restrictions only) and ``owner_pw``, instead of the /Encrypt of the file
    kept as it is (step 16), and the file written is checked against them before it
    replaces the target (code ``protection_not_kept``). The declaration also clears
    ``unknown_owner``: the owner password is now known. ``_s.encryption`` then holds
    ``declared: True``. Nothing is checked here: the caller vouches for the
    passwords. They are kept in memory only, never returned, logged nor shown;
    opening another document forgets them. A module that never calls it sees no
    change of behaviour.
    """
    if not isinstance(user_pw, str) or not isinstance(owner_pw, str) or not owner_pw:
        raise ValueError("user_pw must be a string and owner_pw a non empty string")
    with _lock:
        _require()
        _s.encryption = {"method": method, "permissions": int(permissions),
                         "user_pw": user_pw, "owner_pw": owner_pw, "declared": True}
        _s.unknown_owner = False


def source() -> bytes | None:
    """Bytes of the file the open document comes from (see the head)."""
    with _lock:
        return _s.source


def is_modified() -> bool:
    with _lock:
        return _s.doc is not None and _s.state_id != _s.saved_id


# The closing of the window (2026-12-23): how many readings that never change the document hold the
# lock (the thread that holds it may nest them). Written under the lock.
_reading = 0


@contextlib.contextmanager
def reading():
    """The document lock for a reading that may be long (a page drawn, its text, its scan): what is
    under it changes nothing, so ``unsaved`` may answer meanwhile."""
    global _reading
    with _lock:
        _reading += 1
        try:
            yield
        finally:
            _reading -= 1


def unsaved() -> bool | None:
    """Whether the document has changes not saved, said at once, even during a ``reading``; None
    when another computation holds the document: it may be a change. The caller has no change of
    its own on the way (Editor.askClose)."""
    if _lock.acquire(blocking=False):
        try:
            return is_modified()
        finally:
            _lock.release()
    state = _s
    if _reading and not _applying:
        changed = state.doc is not None and state.state_id != state.saved_id
        if _reading and not _applying and state is _s:
            return changed
    return None


def _pages(doc: pymupdf.Document) -> list[dict]:
    pages = []
    for page in doc:
        m = page.derotation_matrix
        pages.append({
            "width": page.rect.width,
            "height": page.rect.height,
            "rotation": page.rotation,
            "derotation": [m.a, m.b, m.c, m.d, m.e, m.f],
        })
    return pages


# Step 39: the description of the pages, kept with the revision and the very document
# object it was computed for, as (revision, doc, pages). Any path that changes the
# document changes one of the two (an opening, an operation done or refused, an undo,
# a redo and a save draw a new revision; _reopen and close give a new object), so a
# kept description is never read for another state. While ``fn`` of ``apply`` runs the
# document changes under the same revision: ``_applying`` counts those calls, and
# info() then computes the pages afresh and keeps nothing.
_described: tuple[int, pymupdf.Document, tuple[tuple, ...]] | None = None
_applying = 0
# Step 42: the pages the settling of the last operation redrew (``_after``), None: unknown.
_redrawn: set[int] | None = None


def _frozen(pages: list[dict]) -> tuple[tuple, ...]:
    return tuple((p["width"], p["height"], p["rotation"], tuple(p["derotation"])) for p in pages)


def _thawed(frozen: tuple[tuple, ...]) -> list[dict]:
    # a new list of new dicts at each call: the caller may change what it gets
    return [{"width": w, "height": h, "rotation": r, "derotation": list(d)}
            for w, h, r, d in frozen]


def _current_pages() -> list[dict]:
    """The pages of the open document, described once per revision. Under the lock."""
    global _described
    doc = _s.doc
    if _applying:
        return _pages(doc)
    kept = _described
    if kept is not None and kept[0] == _s.revision and kept[1] is doc:
        return _thawed(kept[2])
    frozen = _frozen(_pages(doc))
    _described = (_s.revision, doc, frozen)
    return _thawed(frozen)


def info() -> dict:
    """Describe the current document for the page."""
    with _lock:
        if _s.doc is None:
            return {"open": False}
        pages = _current_pages()
        # step 42: read from the state itself, never from a kept description; None while
        # fn of apply runs or if the count ever differs (no revision then names an image)
        if not _applying and len(_s.page_revs) == len(pages):
            page_revisions = list(_s.page_revs)
        else:
            page_revisions = [None] * len(pages)
        return {
            "open": True,
            "name": _s.name,
            "path": _s.path,
            "page_count": _s.doc.page_count,
            "pages": pages,
            "page_revisions": page_revisions,
            "modified": is_modified(),
            "revision": _s.revision,
            "can_undo": bool(_s.undo),
            "can_redo": bool(_s.redo),
            "undo_name": _s.undo[-1][0] if _s.undo else None,
            "redo_name": _s.redo[-1][0] if _s.redo else None,
            "undo_label": _s.undo[-1][1] if _s.undo else None,
            "redo_label": _s.redo[-1][1] if _s.redo else None,
            "undo_dropped": _s.dropped,
            "signed": _s.signed,
            "encrypted": _s.encryption is not None,
            "unknown_owner": _s.unknown_owner,
            "repaired": getattr(_s, "repaired", False),
        }


@contextlib.contextmanager
def locked():
    """Yield the open document under the document lock, for reading."""
    with _lock:
        yield _require()


def apply(name: str, fn: Callable[[pymupdf.Document], Any], label: str | None = None,
          pages: Any = None, order: Any = None) -> Any:
    """Run ``fn(doc)`` as one undoable operation: ``name`` internal, ``label`` shown;
    ``pages`` and ``order``: the pages whose image may change (step 42, see the head)."""
    global _applying
    with _lock:
        doc = _require()
        for hook in list(_apply_hooks):  # step 69: before anything of the operation
            hook(doc, name)
        snapshot = _snapshot(doc)
        was = _flagged()
        armed = _armed(doc) if was else None  # step 43, see _after
        before = list(_s.page_revs) if len(_s.page_revs) == doc.page_count else None
        _applying += 1
        try:
            result = fn(doc)
        except Exception as exc:
            if _reopen(snapshot):
                _s.flags[_s.state_id] = True
            _s.revision = next(_revisions)
            _all_new()
            raise OperationFailed(name, exc, label) from exc
        finally:
            _applying -= 1
        settled = _after(doc, was, armed)
        _s.kept_revs[_s.state_id] = tuple(_s.page_revs)
        _s.undo.append((name, label, _keep(snapshot), _s.state_id))
        _s.redo.clear()
        _s.state_id = _s.next_id
        _s.next_id += 1
        _s.flags[_s.state_id] = settled
        if _s.watch is not None:  # what the widgets are, now for the new state
            _s.watch.state = _s.state_id
        _s.revision = next(_revisions)
        if _s.doc is not doc or _redrawn is None or before is None:
            _all_new()  # replaced, settled whole, or no revisions known before
        else:
            _s.page_revs = _declared(name, before, _s.doc.page_count, pages, order, _redrawn)
        _trim()
        _prune()
        return result


def _all_new() -> None:
    """A new revision for every page of the open document (step 42). Under the lock."""
    _s.page_revs = [next(_page_revisions) for _ in range(_s.doc.page_count)] if _s.doc else []


def _numbers(value: Any, bound: int) -> list[int] | None:
    """``value`` as a list of page numbers from 0 to ``bound`` excluded, or None when it
    is not one (another type, a bool, a number out of the document)."""
    if not isinstance(value, (list, tuple, set, frozenset, range)):
        return None
    out = []
    for v in value:
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v < bound:
            return None
        out.append(v)
    return out


def _declared(name: str, before: list[int], count: int, pages: Any, order: Any,
              redrawn: set[int]) -> list[int]:
    """The page revisions after an operation that declared ``pages`` and ``order`` (see
    the head): kept for a page that only moved, new for any other; all new for a
    declaration that does not fit the document obtained (``count`` pages)."""
    fresh = None
    if pages is not None:
        changed = _numbers(pages, count)
        if order is None:
            source = list(range(count)) if count == len(before) else None
        elif isinstance(order, (list, tuple)) and len(order) == count:
            known = _numbers([v for v in order if v is not None], len(before))
            source = list(order) if known is not None else None
        else:
            source = None
        if changed is not None and source is not None:
            fresh = set(changed) | redrawn
    if fresh is None:
        if pages is not None or order is not None:
            log.warning("operation %r: pages %r and order %r do not fit %d pages; all redrawn",
                        name, pages, order, count)
        return [next(_page_revisions) for _ in range(count)]
    out, seen = [], set()
    for i, src in enumerate(source):
        if src is None or src in seen or i in fresh:
            out.append(next(_page_revisions))
        else:
            out.append(before[src])
            seen.add(src)
    return out


# ---- step 42: helpers of the callers that declare their pages ----------------------------------
#
# Each gives the declaration to pass to ``apply`` (``pages=`` or ``order=``), or None (every page
# new) when the operation may change another page or when the document cannot be read: an image
# rendered again is better than a stale one. Called under the lock, before ``apply``.

_REF = re.compile(r"(\d+)\s+\d+\s+R\b")
# keys whose objects are read and written by the operations of one page (its content, its
# annotations and their appearances): a page that shares one with another page is not alone
_PART_KEYS = ("Contents", "Annots")
_AP_KEYS = ("AP/N", "AP/D")


def _parts(doc: pymupdf.Document, page_no: int) -> set[int]:
    """The objects page ``page_no`` writes into when an operation of its own changes it."""
    px = doc.page_xref(page_no)
    out: set[int] = {px}  # a page object named twice by the page tree is two ranks of one page
    annots: list[int] = []
    for key in _PART_KEYS:
        kind, value = doc.xref_get_key(px, key)
        refs: list[int] = []
        if kind == "xref":
            x = int(value.split()[0])
            out.add(x)
            if not doc.xref_is_stream(x):
                refs = [int(r) for r in _REF.findall(doc.xref_object(x, compressed=True))]
        elif kind == "array":
            refs = [int(r) for r in _REF.findall(value)]
        out.update(refs)
        if key == "Annots":
            annots = refs
    for a in annots:
        for key in _AP_KEYS:
            kind, value = doc.xref_get_key(a, key)
            if kind in ("xref", "dict"):
                out.update(int(r) for r in _REF.findall(value))
    return out


def carries_form(doc: pymupdf.Document) -> bool:
    """True when ``doc`` has an /AcroForm, or when that cannot be read: a page operation
    (delete, move, insert, merge) on a form declares every page (``select`` and
    ``insert_pdf`` rewrite /AcroForm, whose /DA and /DR every field without appearance reads)."""
    try:
        return doc.xref_get_key(doc.pdf_catalog(), "AcroForm")[0] != "null"
    except Exception:  # noqa: BLE001  unreadable: as if it had one
        return True


def own_pages(doc: pymupdf.Document, numbers: Any) -> list[int] | None:
    """``numbers`` (sorted, once each) when no other page shares with them an object an
    operation of theirs writes into (``_parts``: the page object, a /Contents array or stream, the /Annots
    array, an annotation, its appearance; a shallow page copy by qpdf, or ``garbage=4``,
    shares them); else None. None too when a number is not a page or the file cannot be read."""
    try:
        want = sorted({int(n) for n in numbers})
        if any(not 0 <= n < doc.page_count for n in want):
            return None
        mine: set[int] = set()
        for n in want:
            mine |= _parts(doc, n)
        for n in range(doc.page_count):
            if n not in want and _parts(doc, n) & mine:
                return None
        return want
    except Exception:  # noqa: BLE001  any doubt: every page
        return None


# names that say a value written in a field may change another field or run a script: a
# calculation order, a script, an action run on an event, an action at the opening, XFA
_FORM_SCRIPTS = re.compile(r"/(?:JS|JavaScript|AA|CO|OpenAction|XFA)(?![A-Za-z0-9#._-])")


def _full_name(doc: pymupdf.Document, xref: int) -> str | None:
    """The full name of the field of widget ``xref`` (the /T up its /Parent chain, an empty
    one adding nothing), or None for a chain that loops or is deeper than 32."""
    names, seen, node = [], set(), xref
    for _ in range(33):
        if node in seen:
            return None
        seen.add(node)
        kind, value = doc.xref_get_key(node, "T")
        if kind == "string" and value:
            names.append(value)
        kind, value = doc.xref_get_key(node, "Parent")
        if kind != "xref":
            return ".".join(reversed(names))
        node = int(value.split()[0])
    return None


def field_pages(doc: pymupdf.Document, xref: int) -> list[int] | None:
    """Step 42, filling a field: the pages that carry a widget of the field of widget ``xref``
    (same full name, an ancestor or a descendant name too: linked copies, a whole radio
    group), when nothing else may change with it; else None (every page new).

    Nothing else may change when no object of the file names a calculation order (/CO), a
    script (/JS, /JavaScript), an action on an event (/AA), an action at the opening
    (/OpenAction) or XFA, and when those pages share nothing with another page
    (``own_pages``). Every object is read, so any doubt gives None."""
    try:
        for x in range(1, doc.xref_length()):
            try:
                text = doc.xref_object(x, compressed=True)
            except Exception:  # noqa: BLE001  an object MuPDF cannot read: a doubt
                return None
            if _FORM_SCRIPTS.search(text):
                return None
        target = _full_name(doc, xref)
        if not target:  # a chain that loops, or a field without a name: no field to bound
            return None
        found: set[int] = set()
        on_page = False
        for n in range(doc.page_count):
            kind, value = doc.xref_get_key(doc.page_xref(n), "Annots")
            if kind == "xref":
                value = doc.xref_object(int(value.split()[0]), compressed=True)
            elif kind != "array":
                continue
            for a in (int(r) for r in _REF.findall(value)):
                if doc.xref_get_key(a, "Subtype") != ("name", "/Widget"):
                    continue
                name = _full_name(doc, a)
                if name is None:
                    return None
                if a == xref:
                    on_page = True
                if (name == target or name.startswith(target + ".")
                        or target.startswith(name + ".")):
                    found.add(n)
        return own_pages(doc, found) if on_page else None
    except Exception:  # noqa: BLE001  any doubt: every page
        return None


# Step 42, B03 and B04: what may make MuPDF render a page of the document reopened from its
# bytes a level or two off the live document its kept image came from. MuPDF draws a page
# inside a transparency group when its flag ``transparency`` is set, which moves the samples of
# any content; it sets the flag at the loading of the page, from the /Group of the page itself,
# else from what its resources and annotations reach: an image with an /SMask, a blend mode
# other than Normal, a form XObject with a /Group. The live document may keep the answer it
# had before an operation added one of those (``Page.insert_image`` of an image with alpha,
# ``show_pdf_page`` of a page that holds one); the reopened one computes it anew.
#   So these three names count, wherever the page reaches them. What the probes of B04 showed
# never to part the two documents does not: the /Group of the page itself (read at each
# loading, never kept), an opacity /ca or /CA (not read for the flag), /BM /Normal and
# /SMask /None (the defaults). A /Group anywhere else than on the page itself still counts.
#   A page that carries its own /Group of /S /Transparency never counts, whatever it reaches:
# MuPDF sets its flag from that group at each loading, so the live document and the reopened
# one both draw it inside a group (probes: an image with alpha, a stamp, a drawn signature
# added to such a page render byte for byte the same after undo and redo).
_TRANSPARENCY = re.compile(r"/SMask(?![A-Za-z0-9#._-])(?!\s*/None(?![A-Za-z0-9#._-]))"
                           r"|/BM(?![A-Za-z0-9#._-])(?!\s*/Normal(?![A-Za-z0-9#._-]))"
                           r"|/Group(?![A-Za-z0-9#._-])")
_PARENT = re.compile(r"/Parent\s+\d+\s+\d+\s+R\b")
_PAGE_TYPE = re.compile(r"/Type\s*/Pages?(?![A-Za-z0-9#._-])")


def _without_own_group(doc: pymupdf.Document, px: int, text: str) -> str:
    """``text`` (the page object ``px``) without the /Group of the page itself, so that
    neither its name nor the group dictionary counts or is followed; ``text`` as it is when
    that entry is not found written as MuPDF gives it (a doubt: the page then counts)."""
    kind, value = doc.xref_get_key(px, "Group")
    if kind == "null":
        return text
    for entry in ("/Group" + value, "/Group " + value):
        if text.count(entry) == 1:
            return text.replace(entry, "")
    return text


def _own_transparency_group(doc: pymupdf.Document, px: int) -> bool:
    """True when the page object ``px`` carries itself a /Group whose /S is /Transparency,
    written on the page or behind one reference. MuPDF then sets the flag of the page at
    each loading, in the live document as in the reopened one, whatever its resources reach.
    Anything else (no group, another /S, an /S behind a reference) is False: a doubt."""
    kind, value = doc.xref_get_key(px, "Group")
    if kind == "xref":
        return doc.xref_get_key(int(value.split()[0]), "S") == ("name", "/Transparency")
    if kind == "dict":
        return doc.xref_get_key(px, "Group/S") == ("name", "/Transparency")
    return False


def _transparent(doc: pymupdf.Document, page_no: int) -> bool:
    """True when page ``page_no`` may render otherwise once the document is reopened (see
    ``_TRANSPARENCY``), or when that cannot be read. False for a page that carries its own
    transparency group (``_own_transparency_group``: both documents draw it inside a group).
    Else True when some object it reaches (the page, its inherited /Resources, fonts, images,
    form XObjects at any depth, annotations and their appearances) names one of
    ``_TRANSPARENCY``, the /Group of the page itself aside.
    Another page or the page tree is not followed (/Parent, /Type /Page)."""
    try:
        px = doc.page_xref(page_no)
        if _own_transparency_group(doc, px):
            return False
        starts = [px]
        node = px
        for _ in range(64):  # /Resources inherited from the page tree
            kind, value = doc.xref_get_key(node, "Resources")
            if kind != "null":
                if _TRANSPARENCY.search(value):
                    return True
                starts.extend(int(r) for r in _REF.findall(value))
                break
            kind, value = doc.xref_get_key(node, "Parent")
            if kind != "xref":
                break
            node = int(value.split()[0])
        seen: set[int] = set()
        todo = list(starts)
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            text = doc.xref_object(x, compressed=True)
            if x == px:
                text = _without_own_group(doc, px, text)
            if _TRANSPARENCY.search(text):
                return True
            if x != px and _PAGE_TYPE.search(text):
                continue  # another page, or the page tree: not part of this rendering
            todo.extend(int(r) for r in _REF.findall(_PARENT.sub("", text)))
        return False
    except Exception:  # noqa: BLE001  any doubt: as if it had some
        return True


def _prune() -> None:
    """Forget the page revisions of the states no stack holds any more (step 42: dropped
    by ``_trim`` or by a new operation that cleared the redo stack). Under the lock."""
    held = {step[3] for step in _s.undo} | {step[3] for step in _s.redo}
    for state_id in [k for k in _s.kept_revs if k not in held]:
        del _s.kept_revs[state_id]


def _trim() -> None:
    """Drop the oldest undo steps while the history weighs more than the cap (step 40).

    Called under the lock at the end of a successful ``apply`` only. The HISTORY_KEPT
    most recent undo steps stay, whatever they weigh. The state ids being unique, a
    dropped saved state never comes back, so ``is_modified`` stays right.
    """
    weight = sum(len(step[2]) for step in _s.undo) + sum(len(step[2]) for step in _s.redo)
    while weight > HISTORY_CAP and len(_s.undo) > HISTORY_KEPT:
        weight -= len(_s.undo.pop(0)[2])
        _s.dropped += 1


def _step(what: str, other: str) -> dict:
    # The stacks are read under the lock: close() replaces _s, so a stack read
    # before waiting for the lock may belong to a document closed meanwhile.
    with _lock:
        doc = _require()
        source, target = getattr(_s, what), getattr(_s, other)
        if not source:
            raise DocumentError(f"nothing_to_{what}", f"nothing to {what}", status=409)
        name, label, data, state_id = source[-1]
        current = _keep(_snapshot(doc))
        current_revs = tuple(_s.page_revs)  # read before _reopen draws new ones
        settled = _reopen(bytes(data))  # raises before any change of the stacks
        source.pop()
        target.append((name, label, current, _s.state_id))
        _s.kept_revs[_s.state_id] = current_revs
        _s.state_id = state_id
        if settled:  # a snapshot that carried the flag (step 43)
            _s.flags[state_id] = True
        _s.revision = next(_revisions)
        # step 42: the page revisions of the state found again, unless the reopening
        # settled it (its images may differ from those rendered then): all new. A page whose
        # rendering involves transparency gets a new one too (B03): its kept image may have
        # been rendered by another document object, which MuPDF renders a few levels off.
        kept = _s.kept_revs.get(state_id)
        if settled or kept is None or len(kept) != _s.doc.page_count:
            _all_new()
        else:
            _s.page_revs = [next(_page_revisions) if _transparent(_s.doc, n) else rev
                            for n, rev in enumerate(kept)]
        _prune()
        return info()


def undo() -> dict:
    return _step("undo", "redo")


def redo() -> dict:
    return _step("redo", "undo")


def before_save(fn: Callable[[pymupdf.Document], None]) -> Callable[[], None]:
    """Register a hook run on a working copy just before each write."""
    _hooks.append(fn)

    def unregister() -> None:
        if fn in _hooks:
            _hooks.remove(fn)

    return unregister


def render_png(page_no: int, zoom: float, revision: int | None = None,
               page_revision: int | None = None) -> bytes:
    """Render one page (as displayed, rotation included) to PNG at ``zoom``.

    ``revision`` (the ``rev`` of the address of the page): the state the image is asked of;
    any other state, a previous document's included, is refused, so an address never gives
    two renditions (01/B28). ``page_revision`` (step 42, ``page_rev``): the revision of the
    page asked; the page that carries it now is rendered, ``page_no`` aside, and it is
    refused the same way when no page carries it any more. Both checked under the lock
    of the rendering.
    """
    zoom = float(zoom)
    # NaN goes through min and max untouched and renders an empty pixmap (32/B03): refused
    # as a zoom that is not a number at all; an infinite zoom is bounded like any other
    if zoom != zoom:
        raise DocumentError("bad_request", "zoom is not a number", status=422)
    zoom = min(max(zoom, THUMB_MIN_ZOOM), MAX_ZOOM)
    with reading():
        doc = _require()
        if revision is not None and revision != _s.revision:
            raise DocumentError("stale_revision", f"revision {revision} is not the current one",
                                status=409)
        if page_revision is not None:
            # the page that carries this revision now, whatever its rank in the address:
            # a kept address stays valid after a move (recette 42, point 4); two pages that
            # share a revision (a duplicate) have the same content, either one does
            if (_applying or len(_s.page_revs) != doc.page_count
                    or page_revision not in _s.page_revs):
                raise DocumentError("stale_revision",
                                    f"no page carries the revision {page_revision}", status=409)
            page_no = _s.page_revs.index(page_revision)
        if not 0 <= page_no < doc.page_count:
            raise DocumentError("no_such_page", f"no page {page_no}", status=404)
        page = doc[page_no]
        # The pixel budget: a page too large for the zoom asked (a plan in A0 at 800 %) is
        # rendered at the zoom that fits, never refused; a zoom under the budget is used
        # as it is, untouched.
        area = abs(page.rect.width * page.rect.height)
        if area * zoom * zoom > MAX_PIXELS:
            zoom = max(math.sqrt(MAX_PIXELS / area), THUMB_MIN_ZOOM)
            while (math.ceil(page.rect.width * zoom) * math.ceil(page.rect.height * zoom)
                   > MAX_PIXELS and zoom > THUMB_MIN_ZOOM):
                zoom *= 0.999
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    # Step 32: the pixmap owns its pixels, so the PNG is written off the lock (the other
    # requests and the operations go on meanwhile), and by zlib, which also lets go of
    # the GIL: the encoder of MuPDF held both and took 5 to 10 times the rendering.
    return png_bytes(pix)


# colour type of PNG by (components, alpha) of a pixmap: grey and RGB without alpha.
# With alpha the samples of MuPDF are premultiplied, and its encoder divides them back.
_PNG_COLOUR = {(1, 0): 0, (3, 0): 2}


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + kind + data
            + struct.pack(">I", zlib.crc32(data, zlib.crc32(kind))))


def png_bytes(pix: pymupdf.Pixmap) -> bytes:
    """``pix`` as a PNG of 8 bits per sample: filter 0 on each row, zlib level 1.

    Grey and RGB (``render_png`` renders RGB without alpha); any other pixmap (alpha,
    CMYK, a separation) is left to the encoder of MuPDF. The rows are read from the
    samples by ``stride``. A pixmap of zero width or height is refused by a coded error,
    never written as a PNG that announces an image and holds none (32/B03)."""
    if pix.width <= 0 or pix.height <= 0:
        raise DocumentError("empty_image", f"empty image ({pix.width} x {pix.height})", status=500)
    colour = _PNG_COLOUR.get((pix.n - pix.alpha, pix.alpha))
    if colour is None:
        return pix.tobytes("png")
    width, height, stride = pix.width, pix.height, pix.stride
    row = width * pix.n
    samples = pix.samples_mv
    raw = bytearray((row + 1) * height)
    for y in range(height):
        start = y * (row + 1) + 1  # the byte before is the filter of the row, 0 (none)
        raw[start:start + row] = samples[y * stride:y * stride + row]
    header = struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", header)
            + _png_chunk(b"IDAT", zlib.compress(raw, 1)) + _png_chunk(b"IEND", b""))


def replace_flushed(tmp: str, target: Any) -> None:
    """Put the temporary file ``tmp`` in place of ``target``, its bytes flushed to the disk
    first (``os.fsync``): after a power cut the name never leads to a file whose content
    was still in the cache of the system. The end of every atomic write (``save``,
    pages.py, structure.py, convert.py, the preferences). The flush is tried, never required:
    a volume that refuses it (some network shares) must not make a save fail that succeeded
    before this flush existed, so its ``OSError`` is dropped. An ``OSError`` of the replacement
    reaches the caller, which removes ``tmp``; the target is untouched.
    """
    try:
        fd = os.open(tmp, os.O_RDWR | getattr(os, "O_BINARY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass
    os.replace(tmp, target)


def _plain_path(path: str) -> str:
    """Spelling of ``path`` without the ``\\\\?\\`` prefix, resolved, case folded."""
    text = path
    if text.startswith("\\\\?\\UNC\\"):
        text = "\\\\" + text[len("\\\\?\\UNC\\"):]
    elif text.startswith(("\\\\?\\", "\\\\.\\")):
        text = text[4:]
    return os.path.normcase(os.path.realpath(text))


def same_file(a: str, b: str | None) -> bool:
    """Whether ``a`` and ``b`` name the same file, whatever their spelling.

    The one answer of the engine (``save``, pages.py, structure.py). An existing file is
    compared by its identity (volume and file index), so a ``\\\\?\\`` prefix, a UNC share,
    a short 8.3 name, a different case, a hard or symbolic link all name the file they
    lead to; otherwise by the resolved name.
    """
    if not b:
        return False
    try:
        if os.path.exists(a) and os.path.exists(b):
            return os.path.samefile(a, b)
    except OSError:
        pass
    return _plain_path(a) == _plain_path(b)


class _NotKept(Exception):
    """The temporary file written does not have the protection of the document."""


def _write(work: pymupdf.Document, tmp: str, options: dict[str, Any]) -> None:
    """Write the working copy to the temporary file (one place, which a test replaces
    by a writer that loses the encryption to force the refusal of step 16)."""
    work.save(tmp, **options)


def working_copy(doc: pymupdf.Document) -> tuple[pymupdf.Document, dict[str, Any]]:
    """A working copy of ``doc`` and the save options that give the file written the
    protection of the document (step 16), for ``save`` and the extract of pages.py:
    the protection declared by ``declare_encryption`` (step 13), else the ``/Encrypt``
    of the file as it is (``PDF_ENCRYPT_KEEP``, the copy read with the opening
    password), whichever password opened it. Never a password drawn at random nor
    put in place of the other. The bytes written are checked by ``keeps_protection``
    before they replace a target. Call under the document lock."""
    options: dict[str, Any] = {"garbage": 1, "deflate": True}
    if _s.encryption and _s.encryption.get("declared"):
        options.update(encryption=_s.encryption["method"],
                       permissions=_s.encryption["permissions"],
                       user_pw=_s.encryption["user_pw"], owner_pw=_s.encryption["owner_pw"])
        return copy_of(doc), options
    options["encryption"] = pymupdf.PDF_ENCRYPT_KEEP
    return copy_of(doc), options


def keeps_protection(written: bytes) -> bool:
    """Whether the bytes ``written`` have the protection of the open document (``_kept``)."""
    return _kept(written)


# The namespace of the devices of Windows; the long forms of a drive or a share are paths of files.
_DEVICES = re.compile(r"\\\\(?:\.\\|\?\\(?![A-Za-z]:\\|UNC\\))", re.IGNORECASE)


def is_folder(path: str) -> bool:
    """Whether ``path`` is a folder where a file can be written. Windows says so of the folder of
    the named pipes too: the namespace of the devices holds no file (33/B19)."""
    if sys.platform == "win32" and _DEVICES.match(path.replace("/", "\\").rstrip("\\") + "\\"):
        return False
    return os.path.isdir(path)


def save(path: str | None = None, overwrite: bool = False, confirm_unprotect: bool = False,
         confirm_invalidate_signature: bool = False, copy: bool = False) -> dict:
    """Write the document to ``path`` (default: its own file), atomically.

    ``copy`` (step 52, « Enregistrer une copie »): written the same way to ``path``, never to the
    file of the document itself (``copy_is_document``), and nothing of the state changes.

    The bytes go to a temporary file of the target folder, then replace the
    target; on any failure the temporary file is removed and the target is left
    untouched. Nothing is written for an unmodified document to its own file, nor
    to the original file of a signed document without
    ``confirm_invalidate_signature`` (asked once per opened document). An unmodified
    document written to another file is the bytes of its file as they are (no hook, no
    rewrite: a signature of the copy stays valid), unless a protection was declared since.

    The protection is kept as it is (step 16): a protected PDF is written with
    the ``/Encrypt`` of its file (``PDF_ENCRYPT_KEEP``), whichever password opened
    it, or with the protection declared by ``declare_encryption``. The temporary
    file is read back first: when it does not have that protection (``_kept``),
    it is removed, the target keeps its bytes and ``DocumentError`` has the code
    ``protection_not_kept``. ``confirm_unprotect`` has no effect (kept for the
    route): no save removes restrictions.
    """
    with _lock:
        doc = _require()
        if path is None:
            if _s.path is None:
                raise DocumentError("needs_path", "the document has no file yet, use save as",
                                    status=409)
            target = _s.path
        else:
            target = os.path.abspath(path)
            if os.path.isdir(target):
                raise DocumentError("is_directory", f"is a folder: {target}")
            if not target.lower().endswith(".pdf"):
                raise DocumentError("not_pdf_path", f"the file name must end with .pdf: {target}")
            if not is_folder(os.path.dirname(target)):
                raise DocumentError("folder_not_found", f"no such folder: {os.path.dirname(target)}")
            if os.path.exists(target) and not overwrite and not same_file(target,_s.path):
                raise DocumentError("file_exists", f"file exists: {target}", status=409)
        if copy and (path is None or same_file(target, _s.path)):
            raise DocumentError("copy_is_document", "a copy is never written to the file of the document")
        if not is_modified() and same_file(target,_s.path):
            raise DocumentError("nothing_to_save", "the document has no change to save",
                                status=409)
        to_origin = same_file(target,_s.origin)
        if (_s.signed and to_origin and not _s.signature_released
                and not confirm_invalidate_signature):
            raise DocumentError("would_invalidate_signature",
                                "writing into the signed original file invalidates its signature",
                                status=409)
        del confirm_unprotect  # no effect since step 16: the protection is kept

        # A document without any change since its file was read or written, and without a
        # protection declared since, is copied as the bytes of that file: a rewrite would
        # break the digital signature of the copy (review of 2026-11-29, finding 4).
        as_it_is = (not is_modified() and _s.source is not None
                    and not (_s.encryption and _s.encryption.get("declared")))
        work = None
        tmp = None
        try:
            if as_it_is:
                written = _s.source
                fd, tmp = tempfile.mkstemp(prefix=".~", suffix=".tmp", dir=os.path.dirname(target))
                with os.fdopen(fd, "wb") as fh:
                    fh.write(written)
            else:
                work, options = working_copy(doc)
                fd, tmp = tempfile.mkstemp(prefix=".~", suffix=".tmp", dir=os.path.dirname(target))
                os.close(fd)
                for hook in list(_hooks):
                    hook(work)
                _write(work, tmp, options)
                work.close()
                with open(tmp, "rb") as fh:
                    written = fh.read()
            if not _kept(written):
                raise _NotKept()
            replace_flushed(tmp, target)
        except _NotKept:
            with contextlib.suppress(OSError):
                os.remove(tmp)
            raise DocumentError("protection_not_kept",
                                "the file written did not keep the protection of the document;"
                                " nothing was replaced", status=409) from None
        except Exception as exc:
            if tmp is not None:
                with contextlib.suppress(OSError):
                    os.remove(tmp)
            raise DocumentError("save_failed", f"save failed: {type(exc).__name__}: {exc}",
                                status=500) from exc
        finally:
            if work is not None and not work.is_closed:
                work.close()
        if copy:
            return info()
        _s.path = target
        _s.name = os.path.basename(target)
        _s.saved_id = _s.state_id
        _s.source = written
        _s.signature_released = _s.signature_released or (_s.signed and to_origin)
        _s.revision = next(_revisions)
        _all_new()  # step 42: no proof that a save leaves every image as it was
        return info()
