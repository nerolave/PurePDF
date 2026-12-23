"""Step 86: the file given to another program by the menu « Partager ».

``prepare(...)`` writes a temporary copy of the open document, its changes in progress included,
and says where it is: the PDF (the pages chosen, as it is, lighter or protected by a password), a
Word file or an Excel workbook. The document, its file and its state « modified » never change;
nothing is sent from here (``app/partage_windows.py`` hands the file to Windows).

The folder of the copies
    ``<temporary folder>/PurePDF-partage/<parent process>-<random>/<n>/<file>``: a folder per
    process, and one per share that holds nothing but the file shared (Windows gives the folder
    itself to the share pane). The process keeps a file open in its folder (``LOCK``). A process
    of the application is ended without notice when its window closes, so the copies are erased by
    ``sweep()`` at the next start: every folder whose process has ended, except those of the
    window running now (a tab closed a moment ago may have a file still to be pasted). The last
    ``KEEP`` copies of a process stay, the others go at each new share.

The password of a protected copy is checked, given to MuPDF, and forgotten: the file is written
encrypted at once, and no error carries more than the type of what failed.
"""

from __future__ import annotations

import contextlib
import os
import re
import secrets
import shutil
import stat
import sys
import tempfile
import threading
import time
import unicodedata
from typing import Any

import pymupdf

from app.engine import convert, document, ocr, pages, secours, selection, structure, tableaux, word
from app.engine.document import DocumentError

FOLDER = "PurePDF-partage"
LOCK = "ouvert"
KEEP = 5
MAX_NAME = 120
FALLBACK_NAME = "document"

ACTIONS = ("application", "mail", "copier", "word", "excel", "dossier")
COPIES = ("telle", "allegee", "protegee")

# « Allégée »: the pictures become JPEG, and those drawn finer than LIGHT_OVER dots per inch are
# brought to LIGHT_DPI; that is sharp on a screen and readable on paper. Black and white scans are left as they are
# (their own compression is smaller, and a JPEG would blur the letters).
LIGHT_OVER = 200
LIGHT_DPI = 150
LIGHT_QUALITY = 75
LIGHT_TIMEOUT = 300.0

_guard = threading.Lock()          # one share at a time
_cancel = threading.Event()
_state = {"done": 0, "total": 0, "phase": ""}  # phase: of app/engine/word.py, else empty
_home: str | None = None           # the folder of this process, made at the first share
_held: Any = None                  # its lock file, open as long as the process lives
_number = 0


def _refuse(code: str, detail: str, status: int = 409, **extra) -> DocumentError:
    return DocumentError(code, detail, status=status, **extra)


# ---- the folder ------------------------------------------------------------------------------

def _base() -> str:
    return os.path.join(tempfile.gettempdir(), FOLDER)


def _is_link(path: str) -> bool:
    return os.path.islink(path) or os.path.isjunction(path)


def _erase(path: str) -> bool:
    """The folder and its content; what another program holds stays for the next start."""
    def writable(call, name, _error):
        with contextlib.suppress(OSError):
            os.chmod(name, stat.S_IWRITE | stat.S_IREAD)
            call(name)

    shutil.rmtree(path, onexc=writable)
    return not os.path.lexists(path)


def _ended(folder: str) -> bool:
    """The process that made the folder has ended: its lock file is held by no one."""
    lock = os.path.join(folder, LOCK)
    try:
        if sys.platform == "win32":
            os.remove(lock)                             # refused while a process has it open
        else:
            import fcntl

            with open(lock, "rb") as fh:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def sweep() -> int:
    """Erase the copies left by the windows closed; the number of folders erased."""
    base, mine, gone = _base(), f"{os.getppid()}-", 0
    if _is_link(base):
        return 0
    try:
        names = os.listdir(base)
    except OSError:
        return 0
    for name in names:
        folder = os.path.join(base, name)
        if name.startswith(mine) or not re.fullmatch(r"\d+-[0-9a-f]+", name) or _is_link(folder):
            continue
        if os.path.isdir(folder) and _ended(folder):
            gone += _erase(folder)
    return gone


def _new_folder() -> str:
    """An empty folder for one share."""
    global _home, _held, _number
    base = _base()
    try:
        if _home is None or not os.path.isdir(_home) or os.path.dirname(_home) != base:
            os.makedirs(base, mode=0o700, exist_ok=True)
            if _is_link(base):
                raise _refuse("share_failed", "the folder of the copies is a link", 500)
            home = os.path.join(base, f"{os.getppid()}-{secrets.token_hex(6)}")
            os.mkdir(home, 0o700)
            held = open(os.path.join(home, LOCK), "wb")  # noqa: SIM115 (open until the process ends)
            if sys.platform != "win32":
                import fcntl

                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _home, _held = home, held
        _number += 1
        for name in os.listdir(_home):
            if name.isdigit() and int(name) <= _number - KEEP:
                _erase(os.path.join(_home, name))
        folder = os.path.join(_home, str(_number))
        os.mkdir(folder, 0o700)
        return folder
    except OSError as error:
        raise _refuse("share_failed", f"no temporary folder: {type(error).__name__}", 500) from error


def clean_name(name: Any) -> str:
    """The name of the document without its extension, as a file name Windows accepts and shows as
    it is (no control, no character that turns the reading round), MAX_NAME characters at most."""
    text = name if isinstance(name, str) else ""
    if text.lower().endswith(".pdf"):
        text = text[:-4]
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co", "Cn"))
    text = " ".join(re.sub(r'[<>:"/\\|?*]', " ", text).split())[:MAX_NAME].rstrip(" .")
    if not text.strip(" .") or text.split(".")[0].strip().upper() in secours._RESERVED:
        return FALLBACK_NAME
    return text


# ---- the PDF ---------------------------------------------------------------------------------

def _step(done: int, total: int, phase: str = "") -> None:
    if _cancel.is_set():
        raise _refuse("share_cancelled", "the share was stopped")
    _state.update(done=done, total=total, phase=phase)


def word_step(phase: str, done: int, total: int) -> None:
    """The progress of ``word.convert``, for ``progress`` and ``cancel``."""
    _step(done, total, phase)


def _owner_known() -> bool:
    enc = document._s.encryption
    return bool(enc) and bool(enc.get("declared") or enc.get("owner_pw") == enc.get("user_pw"))


def _as_it_is(target: str, selected: list[int] | None, confirm: bool) -> None:
    if selected is None:
        document.save(target, overwrite=True, copy=True)
    else:
        pages.extract(selected, target, overwrite=True, confirm_unprotect=confirm)


def _child_light(_say, data: bytes, password: str) -> bytes:
    """In a child process: the same PDF, its large pictures reduced, its protection kept."""
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass and not doc.authenticate(password):
            raise RuntimeError("the copy does not open")
        mu, options = pymupdf.mupdf, pymupdf.mupdf.PdfImageRewriterOptions()
        for kind in ("color_lossless", "color_lossy", "gray_lossless", "gray_lossy"):
            for name, value in (("recompress_method", mu.FZ_RECOMPRESS_JPEG),
                                ("recompress_quality", str(LIGHT_QUALITY)),
                                # to the resolution asked: the average only divides it by 2, 4, 8
                                ("subsample_method", mu.FZ_SUBSAMPLE_BICUBIC),
                                ("subsample_threshold", LIGHT_OVER), ("subsample_to", LIGHT_DPI)):
                setattr(options, f"{kind}_image_{name}", value)
        doc.rewrite_images(options=options)
        return doc.tobytes(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True,
                           use_objstms=1, encryption=pymupdf.PDF_ENCRYPT_KEEP)


def _lighten(target: str) -> dict:
    """Replace the copy at ``target`` by a lighter one; nothing changes when there is none."""
    with open(target, "rb") as fh:
        data = fh.read()
    with document.locked():
        enc = document._s.encryption or {}
        rev = document._s.revision
        password = (enc["user_pw"] if enc.get("declared") else document._s.password) or ""
    try:
        ends = time.monotonic() + LIGHT_TIMEOUT

        def step(*_told) -> None:
            _step(0, 0)
            if time.monotonic() > ends:
                raise TimeoutError("the copy is too long to lighten")

        lighter = word.run(_child_light, (data, password), step, ())
    except DocumentError:          # stopped by the user
        raise
    except Exception:              # a picture or an object MuPDF cannot rewrite: the copy as it is
        lighter = None
    _step(1, 1)
    if lighter is None or len(lighter) >= len(data):
        return {"lighter": False, "size_before": len(data)}
    if enc:
        with document.locked():
            if document._s.revision != rev:
                raise _refuse("stale_revision", "the document changed during the share")
            if not document.keeps_protection(lighter):
                return {"lighter": False, "size_before": len(data)}

    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(lighter)

    pages.write_atomic(target, write)
    return {"lighter": True, "size_before": len(data)}


def _protect(doc: pymupdf.Document, target: str, selected: list[int] | None, password: str) -> None:
    """The copy written encrypted at once (AES 256), the same password to open and to change."""
    if (document._s.unknown_owner or document._s.encryption) and not _owner_known():
        raise _refuse("share_already_protected", "the document has a protection of its own")
    part = document.copy_of(doc)

    def write(tmp: str) -> None:
        try:
            if selected is not None:
                pages.select_pages(part, selected, whole=False)
            part.save(tmp, garbage=3, deflate=True, encryption=pymupdf.PDF_ENCRYPT_AES_256,
                      permissions=structure.ALL_PERMISSIONS, user_pw=password, owner_pw=password)
            with pymupdf.open(tmp, filetype="pdf") as written:
                kept = bool(written.needs_pass) and bool(written.authenticate(password))
        except Exception as error:                      # its message could quote what it was given
            raise _refuse("share_failed", f"protection failed: {type(error).__name__}", 500) from None
        if not kept:
            raise _refuse("share_failed", "the copy written is not protected", 500)

    try:
        pages.write_atomic(target, write)
    finally:
        part.close()


# ---- Excel -----------------------------------------------------------------------------------

def _workbook(target: str, selected: list[int], rev: int) -> dict:
    """Every table of the pages, a sheet each; a table that goes on over several pages is one."""
    chosen, used = set(selected), set()
    sheets, unread, failed, empty, illegible = [], 0, 0, 0, 0
    for done, page in enumerate(selected):
        _step(done, len(selected))
        with document.locked() as doc:
            if document._s.revision != rev:
                raise _refuse("stale_revision", "the document changed during the share")
            pending = selection._scan_state(doc, page) == "pending"
            blind = not pending and not ocr.status()["available"] and selection._own_keys(doc, page) is not None
        if blind:
            unread += 1
            continue
        if pending:  # step 91: a scan is read here, its tables go with the others
            try:
                selection.read_scan(page, rev)
            except DocumentError:
                raise
            except Exception:  # the child ended late, or could not read it: told with the others
                failed += 1
                continue
        found = tableaux.read_pictures(page, rev)
        failed += bool(found.get("failed"))
        for table in found["tables"]:
            if (page, table["index"]) in used:
                continue
            rows, pieces = table["rows"], [(page, table["index"])]
            try:
                whole = tableaux.whole(page, table["index"], rev)
                parts = [(p["page"], p["index"]) for p in whole["pieces"]]
                # a table that begins or ends out of the pages chosen: the piece of this page only
                if all(p in chosen and (p, k) not in used for p, k in parts):
                    rows, pieces = whole["rows"], parts
            except DocumentError as error:
                if error.code in ("stale_revision", "share_cancelled"):
                    raise
            used.update(pieces)
            if not tableaux.is_table(rows):  # step 91: a header or a frame alone, said to the user
                empty += tableaux.is_header(rows)
                continue
            cells = [c for row in rows for c in row if c]
            if not any(c["text"] for c in cells):  # written by hand: its cells, and nothing in them
                empty += 1
                continue
            illegible += sum(1 for c in cells if c.get("unread"))
            sheets.append((f"Tableau {len(sheets) + 1} (page {page + 1})", rows))
    _step(len(selected), len(selected))
    if not sheets:
        raise _refuse("share_no_table", "no table in these pages", unread=unread, failed=failed, empty=empty)
    data = tableaux.workbook(sheets)

    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(data)

    pages.write_atomic(target, write)
    return {"tables": len(sheets), "unread": unread, "failed": failed, "empty": empty, "illegible": illegible}


# ---- the share -------------------------------------------------------------------------------

def progress() -> dict:
    return dict(_state)


def save_copy(path: str, copy: str, revision: int | None = None, password: str | None = None,
              confirmation: str | None = None, overwrite: bool = False,
              confirm_unprotect: bool = False) -> dict:
    """The lighter or the protected copy of the document written where the user chose (2026-12-23):
    the same copy as in a share. Nothing is written there before the copy is ready."""
    if copy not in ("allegee", "protegee"):
        raise _refuse("share_bad_request", "unknown copy", 422)
    target = pages.check_target(path, ".pdf", overwrite)
    made = prepare("copier", None, revision, copy, password, confirmation, confirm_unprotect)
    try:
        pages.write_atomic(target, lambda tmp: shutil.copyfile(made["path"], tmp) and None)
    finally:
        _erase(os.path.dirname(made["path"]))
    return {**{k: v for k, v in made.items() if k not in ("own", "kind")}, "path": target,
            "name": os.path.basename(target)}


def cancel() -> dict:
    _cancel.set()
    return {}


@contextlib.contextmanager
def alone():
    """One share at a time, from the copy to its hand-over."""
    if not _guard.acquire(blocking=False):
        raise _refuse("share_busy", "a share is already running")
    try:
        _cancel.clear()
        _state.update(done=0, total=0, phase="")
        yield
    finally:
        _cancel.clear()
        _guard.release()


def prepare(action: str, chosen: list[int] | None = None, revision: int | None = None,
            copy: str = "telle", password: str | None = None, confirmation: str | None = None,
            confirm_unprotect: bool = False) -> dict:
    """The file to hand over: ``{path, name, kind, size, own, signature_lost, ...}``.

    ``own``: « Afficher dans le dossier » of a document saved, taken whole and as it is, shows its
    own file and writes no copy. Word and Excel take the pages chosen and no choice of copy."""
    if action not in ACTIONS or copy not in COPIES:
        raise _refuse("share_bad_request", "unknown action or copy", 422)
    secret = structure._check_password(password, confirmation) if copy == "protegee" else ""
    with document.locked() as doc:
        rev = document._s.revision
        if revision is not None and revision != rev:
            raise _refuse("stale_revision", f"revision {revision} is not the current one")
        selected = pages.check_pages(chosen, doc.page_count)
        part = selected if len(selected) < doc.page_count else None
        path, modified, signed = document._s.path, document.is_modified(), bool(document._s.signed)
        if action == "dossier" and part is None and copy == "telle" and path and not modified \
                and os.path.isfile(path):
            return {"path": path, "name": os.path.basename(path), "kind": "pdf", "own": True,
                    "size": os.path.getsize(path), "signature_lost": False}
        stem = clean_name(os.path.basename(path) if path else secours.suggested_name())
        if action == "excel":
            convert._ask_unprotect(doc, confirm_unprotect)
    kind = {"word": "docx", "excel": "xlsx"}.get(action, "pdf")
    folder = _new_folder()
    target = os.path.join(folder, f"{stem}.{kind}")
    out: dict[str, Any] = {}
    try:
        _step(0, 0)
        if kind == "docx":
            convert.pdf_to_word(target, overwrite=True, confirm_unprotect=confirm_unprotect,
                                pages=part, revision=rev,
                                step=word_step)
        elif kind == "xlsx":
            with selection.stepping(lambda: _step(_state["done"], _state["total"])):
                out = _workbook(target, selected, rev)
        else:
            with document.locked() as doc:
                if document._s.revision != rev:
                    raise _refuse("stale_revision", "the document changed during the share")
                if copy == "protegee":
                    _protect(doc, target, part, secret)
                else:
                    _as_it_is(target, part, confirm_unprotect)
            if copy == "allegee":
                out = _lighten(target)
        _step(1, 1)
        if kind != "pdf":
            # the program opens it as a file to save elsewhere: a change kept in this temporary
            # folder would be lost at the next start
            os.chmod(target, stat.S_IREAD)
        size = os.path.getsize(target)
    except OSError as error:
        _erase(folder)
        raise _refuse("share_failed", f"the copy was not written: {type(error).__name__}", 500) from error
    except BaseException:
        _erase(folder)
        raise
    touched = part is not None or modified or copy == "protegee" or bool(out.get("lighter"))
    return {"path": target, "name": os.path.basename(target), "kind": kind, "own": False, "size": size,
            "signature_lost": signed and touched and kind == "pdf", **out}
