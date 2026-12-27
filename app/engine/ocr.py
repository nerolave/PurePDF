"""Scanned pages: recognise their text (OCR), correct a word on the image (step 05).

No user interface here: nothing imports fastapi or webview. Reads go through
``document.locked()``; the OCR through ``document.apply("ocr", ...)`` and each
correction through ``document.apply("ocr_fix", ...)``, under the document lock
for the whole time.

Languages
---------
``status()`` says where the language files are looked for: the folder named by
the variable ``EDITEUR_PDF_TESSDATA`` when it is set (that folder only, read again
at each call), else ``<folder holding the package app>/tessdata`` (frozen by
PyInstaller: the folder of the executable, then ``tessdata``). A folder is valid
when it holds ``fra.traineddata`` and ``eng.traineddata``. The folder is always
given to MuPDF as ``tessdata=``; no ``tesseract.exe`` is looked for, nothing goes
on the network. Without a valid folder every OCR call raises ``ocr_unavailable``.

Recognise
---------
``recognise()`` reads, in French and English, every page (fix « OCR forcé » of
2026-12-11: a page of letters drawn as vector outlines, as « Microsoft Print to PDF »
writes a web page, has no image and no text and was left). A page without
extractable text (page content alone) gets every word read; a page with text gets
only the words read where no text lies yet (``_new_words``), written as the lenient
layer of step 35, the text already there kept as it was. A page with nothing new is
left, reason "text" (it has text) or "empty". The page is rendered as displayed
(rotation included) at 300 dpi (less for a page larger than an A2, ``dpi_for``) and read by ``get_textpage_ocr`` on a temporary
page of the same size: MuPDF 1.28.6 clips the OCR of a rotated page to the
displayed rectangle taken in unrotated coordinates, which loses the words beyond
it. Each word is then written, invisible (``3 Tr``), on the word of the image: Arial
(``fonts.replacement``), its character boxes on the rectangle the OCR gives
(size from the height, ``Tz`` for the width), in unrotated page coordinates
(``textedit.page_space``). The image is left as it is.

Correct
-------
``locate(page, point)`` gives the recognised word under ``point`` (unrotated page
coordinates, as ``Editor.onPageClick`` gives them) on a page that draws an image
under it. ``fix(page, point, text, revision)`` reads that word again under the lock
and, from a rendering of the page, finds the rectangle to erase (the ink of the word,
grown just enough to cover its edges, never touching a character of another word), the
colour of the paper around it and of the ink in it; it erases the rectangle with
``textedit.erase(images=PDF_REDACT_IMAGE_PIXELS, fill=<paper>)`` and writes
``text`` with ``textedit.write`` at the size and left edge of the old ink, in the
font of ``fonts.choose``, reduced (never under half) to fit up to the next word.
Before returning, the function given to ``apply`` checks the old word left the
text once, the new text reads once more, the other words kept their text and
rectangle and no pixel changed outside the corrected rectangle grown by 2 points;
otherwise it raises ``RuntimeError`` and the document is restored.

Errors are ``DocumentError`` with ``ocr_...`` codes.
"""

from __future__ import annotations

import contextlib
import math
import os
import sys
import threading
import time
import unicodedata
from array import array
from pathlib import Path

import pymupdf
from pymupdf import mupdf

from app.engine import document, fonts, overlay, textedit
from app.engine.document import DocumentError

ENV = "EDITEUR_PDF_TESSDATA"
LANGUAGE_FILES = ("fra.traineddata", "eng.traineddata")
LANGUAGE = "fra+eng"
DPI = 300
# The most pixels of a page drawn for the OCR, which takes about 26 bytes for each: an A0 at 300 dpi
# took 3.8 GB. An A2 at 300 dpi has 35 million. The same budget as the pictures of ``tableaux``.
PIXELS = 60_000_000
MIN_DPI = 72  # under it nothing is legible: the page is left, reason "layer"
LABEL_OCR = "Reconnaissance du texte"
LABEL_FIX = "Correction du scan"

# How far ``recognise`` is (fix ocr-progression, 2026-12-18): pages read out of the pages to
# read. Read by ``progress()`` without the document lock.
_progress = {"running": False, "done": 0, "total": 0}
_progress_lock = threading.Lock()
_waiting = 0  # readings asked that wait for their turn (``_reading``)


_jobs: list[dict] = []  # the readings asked and not ended, ``{"stop": bool}``; under _progress_lock


def cancel() -> dict:
    """Stop the reading under way, and those that wait: ``recognise`` raises ``ocr_cancelled`` and the
    document stays as it was. ``{stopped}``: false when no reading runs."""
    with _progress_lock:
        for job in _jobs:
            job["stop"] = True
        return {"stopped": bool(_jobs)}


def progress() -> dict:
    """``{running, done, total}`` of the recognition under way; ``running`` is false when none.
    ``total`` is 0 while the last one asked waits for the page of the one before (step 84, B02)."""
    with _progress_lock:
        return {"running": True, "done": 0, "total": 0} if _waiting else dict(_progress)


def _set_progress(**values) -> None:
    with _progress_lock:
        _progress.update(values)

MAX_TEXT = textedit.MAX_TEXT

_ZOOM = 4  # pixels per point of the renderings that find the ink
_INK = 48  # levels away from the paper that make ink
_HALO = 24  # levels away from the paper that still make the edge of a letter
_CHECK_ZOOM = 2  # rendering compared outside the corrected rectangle
_MARGIN = 2.0  # points around the corrected rectangle


def _refuse(code: str, detail: str, status: int = 422, **extra) -> DocumentError:
    return DocumentError(code, detail, status=status, **extra)


# ---- languages ----------------------------------------------------------------

def _default_folder() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "tessdata"
    return Path(__file__).resolve().parents[2] / "tessdata"


def status() -> dict:
    """``{available, folder, missing}``: where the languages are looked for, what lacks."""
    value = os.environ.get(ENV)
    folder = Path(value) if value else _default_folder()
    missing = [name for name in LANGUAGE_FILES if not (folder / name).is_file()]
    return {"available": not missing, "folder": str(folder), "missing": missing,
            "variable": ENV if value else None}


def _tessdata() -> str:
    s = status()
    if not s["available"]:
        raise _refuse("ocr_unavailable",
                      f"language files missing in {s['folder']}: {', '.join(s['missing'])}",
                      status=409, folder=s["folder"], missing=s["missing"])
    return s["folder"]


# ---- recognise ------------------------------------------------------------------

def dpi_for(rect) -> int:
    """The resolution a page of this size is read at: ``DPI``, less for a very large page."""
    pixels = rect.width * rect.height * (DPI / 72) ** 2
    return DPI if pixels <= PIXELS else max(1, int(DPI * math.sqrt(PIXELS / pixels)))


def _drawn(page: pymupdf.Page) -> pymupdf.Pixmap:
    """The rendering of ``page`` the OCR reads."""
    dpi = dpi_for(page.rect)
    if dpi < MIN_DPI:
        raise RuntimeError("the page is too large to be read")
    return page.get_pixmap(dpi=dpi, annots=False)


def ocr_lines(page: pymupdf.Page, tessdata: str, prepare=None) -> list:
    """(rectangle on the displayed page, word, (block, line)) of each word the OCR reads
    (step 35 groups the words of a line by the block and line numbers of the OCR, and
    gives ``prepare(pixmap) -> pixmap``, which cleans the rendering read)."""
    return _read_pixmap(_drawn(page), page.rect.width, page.rect.height,
                        tessdata, prepare)


def _read_pixmap(pix: pymupdf.Pixmap, width: float, height: float, tessdata: str, prepare=None) -> list:
    if prepare is not None:
        pix = prepare(pix)
    tmp = pymupdf.open()
    try:
        flat = tmp.new_page(width=width, height=height)
        flat.insert_image(flat.rect, pixmap=pix)
        tp = flat.get_textpage_ocr(language=LANGUAGE, dpi=dpi_for(flat.rect), full=True, tessdata=tessdata)
        words = flat.get_text("words", textpage=tp)
    finally:
        tmp.close()
    return [(pymupdf.Rect(w[:4]), w[4], (w[5], w[6])) for w in words]


# Step 84: the OCR of MuPDF holds the interpreter for the whole page (3 s and more): run in the
# server, no other request had an answer meanwhile, not even ``progress()``. The rendering of the
# page is taken here, under the document lock, and read in a child process, the document free.

class _Shot:
    """The rendering of a page as the OCR reads it, apart from its document."""

    def __init__(self, page: pymupdf.Page):
        self.number = page.number
        self.rect = pymupdf.Rect(page.rect)
        pix = _drawn(page)
        self.image = (pix.width, pix.height, pix.samples, pix.xres)


PAGE_TIMEOUT = 600  # s the child has for a page (a plan in A0 included); then the reading fails


def _child_picture(image: tuple) -> pymupdf.Pixmap:
    """In the child: the rendering to read, and the priority of a reading the user waits for."""
    if os.name == "nt":  # the user waits for this reading: under the server, not at idle (_child_start)
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL_PRIORITY_CLASS
    w, h, samples, dpi = image
    pix = pymupdf.Pixmap(pymupdf.csRGB, w, h, samples, False)
    pix.set_dpi(dpi, dpi)  # read by ``scanedit._without_rules``
    return pix


def _child_words(image: tuple, width: float, height: float, tessdata: str) -> list:
    """Run in the child: the words of a rendering, its tables with lines read cell by cell (fix of
    2026-12-24: read whole, the page lost the figures alone in their cells, and its tables with them)."""
    from app.engine import grille

    pix = _child_picture(image)
    found = grille.words_by_cells(pix, tessdata)
    if found is None:
        return [(tuple(r), word) for r, word, _line in _read_pixmap(pix, width, height, tessdata)]
    kx, ky = width / pix.width, height / pix.height
    return [((b[0] * kx, b[1] * ky, b[2] * kx, b[3] * ky), word) for b, word in found]


def _child_lines(image: tuple, width: float, height: float, tessdata: str, prepare) -> list:
    """Run in the child: ``ocr_lines`` of a rendering, the rectangles as plain numbers."""
    pix = _child_picture(image)
    return [(tuple(r), word, line) for r, word, line in _read_pixmap(pix, width, height, tessdata, prepare)]


def ocr_lines_apart(page, tessdata: str, prepare=None) -> list:
    """``ocr_lines`` in a child process; ``page`` is a page or a ``_Shot``."""
    from app.engine import selection  # it imports this module

    shot = page if isinstance(page, _Shot) else _Shot(page)
    found = selection._apart("ocr", _child_lines, shot.image, shot.rect.width, shot.rect.height,
                             tessdata, prepare, timeout=PAGE_TIMEOUT)
    return [(pymupdf.Rect(r), word, line) for r, word, line in found]


def _ocr_words(page, tessdata: str) -> list:
    """(rectangle on the displayed page, word) of each word the OCR reads; a ``_Shot`` is read apart,
    its tables cell by cell (``_child_words``)."""
    if not isinstance(page, _Shot):
        return [(r, w) for r, w, _line in ocr_lines(page, tessdata)]
    from app.engine import selection  # it imports this module

    found = selection._apart("ocr", _child_words, page.image, page.rect.width, page.rect.height, tessdata,
                             timeout=PAGE_TIMEOUT)
    return [(pymupdf.Rect(r), w) for r, w in found]


def _needs_ocr(page: pymupdf.Page) -> str | None:
    """None when the page is to recognise, else why it is left: "text" or "no_image"."""
    if textedit._text(page).strip():
        return "text"
    if not _draws_image(page):
        return "no_image"
    return None


def _draws_image(page: pymupdf.Page) -> bool:
    """Does the page draw an image (``bool(page.get_image_info())``), the document left untouched.

    Fix of 2026-11-27 (B05): ``get_image_info`` goes through ``Page.get_textpage``, which sets the
    rotation of a turned page to 0 and back, and so writes an inherited /Rotate into the page
    dictionary of the open document. The same device is run here (``fz_run_page``, images kept)
    on the page as it is: nothing is written."""
    fzpage = page.this if isinstance(page.this, mupdf.FzPage) else page.this.super()
    stext = mupdf.FzStextPage(mupdf.fz_bound_page(fzpage))
    dev = mupdf.fz_new_stext_device(stext, mupdf.FzStextOptions(pymupdf.TEXT_PRESERVE_IMAGES))
    mupdf.fz_run_page(fzpage, dev, mupdf.FzMatrix(), mupdf.FzCookie())
    mupdf.fz_close_device(dev)
    return bool(pymupdf.TextPage(stext).extractIMGINFO())


_THIN = 0.01  # width (pt) of the space written after a word that reads glued to its neighbour


def _append_stream(page: pymupdf.Page, content: bytes) -> int:
    """Add ``content`` as a last content stream of ``page`` (as ``textedit.write``); its xref."""
    if not page.is_wrapped:
        page.wrap_contents()
    doc = page.parent
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, content)
    kind, value = doc.xref_get_key(page.xref, "Contents")
    inner = value.strip()[1:-1] if kind == "array" else value if kind == "xref" else ""
    doc.xref_set_key(page.xref, "Contents", f"[{inner} {xref} 0 R]")
    return xref


def _write_layer(page: pymupdf.Page, words: list, lenient: bool = False) -> list:
    """Write ``words`` (displayed rectangle, text) invisible on ``page``; return those written.

    A letter Arial cannot draw is left out of its word (a word left empty is
    dropped); the layer is then read back: each word must come out with the
    text written, its centre in the rectangle the OCR gave. ``lenient`` (step 35, the
    words a conversion leaves in the image, on a page that has other text): the words
    that read back so are returned, the others are left as written, nothing raises.

    Fix of 2026-11-27 (B06): MuPDF reads as one word two words a small part of their size apart
    (the OCR gives « i » 1 pt after « IL] »: read « IL]i »), and the whole page was refused for
    it. The layer is now repaired before the last check, which stays as it was: a word that does
    not read back is first written again followed by a space ``_THIN`` wide at its right edge
    (the words keep their place, the text reads « IL] i »); a word that still does not read back
    (boxes of the OCR one in the other) is taken out of the layer and of the list returned. A
    layer whose every word reads back at once is written as before, byte for byte.
    """
    arial = fonts.replacement("a").font
    kept = []
    for rect, word in words:
        word = "".join(c for c in unicodedata.normalize("NFC", word)
                       if not textedit._is_space(c) and arial.has_glyph(ord(c)))
        if word and rect.width > 0 and rect.height > 0:
            kept.append((pymupdf.Rect(rect), word))
    if not kept:
        return []
    plan = fonts.replacement("".join(w for _r, w in kept))
    resource = fonts.install(page, plan)
    space = textedit.page_space(page)
    to_pdf = space.derotation * ~space.to_page
    asc, desc = plan.font.ascender, plan.font.descender

    def content(items: list, spaced: frozenset = frozenset()) -> bytes:
        """The stream of the layer for ``items``; those of ``spaced`` (indices) end by a thin space."""
        ops = ["q BT 3 Tr 0 Tc 0 Tw 0 Ts 0 0 0 rg"]
        for i, (rect, word) in enumerate(items):
            size = rect.height / (asc - desc)
            base = rect.y1 + desc * size
            o = pymupdf.Point(rect.x0, base) * to_pdf
            e = pymupdf.Point(rect.x0 + 1, base) * to_pdf
            ux, uy = e.x - o.x, e.y - o.y
            length = math.hypot(ux, uy) or 1.0
            ux, uy = ux / length, uy / length
            scale = 100 * rect.width / plan.width(word, size)
            ops.append(f"/{resource} {size:.4f} Tf {scale:.4f} Tz "
                       f"{ux:.6f} {uy:.6f} {-uy:.6f} {ux:.6f} {o.x:.4f} {o.y:.4f} Tm "
                       f"<{plan.encode(word)}> Tj")
            if i in spaced:
                s = pymupdf.Point(rect.x1, base) * to_pdf
                ops.append(f"{100 * _THIN / plan.width(' ', size):.4f} Tz "
                           f"{ux:.6f} {uy:.6f} {-uy:.6f} {ux:.6f} {s.x:.4f} {s.y:.4f} Tm "
                           f"<{plan.encode(' ')}> Tj")
        ops.append("ET Q\n")
        return "\n".join(ops).encode("ascii")

    def words_read() -> list:
        return [(pymupdf.Rect(w[:4]), w[4]) for w in textedit._text(page, "words")]

    def unread(found: list, items: list, wanted: list) -> list:
        """Indices of the ``items`` that ``found`` (the words read) does not hold on their place."""
        seen = [(space.shown(r), t) for r, t in found]
        return [i for i, ((rect, _w), want) in enumerate(zip(items, wanted))
                if not any(t == want and (r.tl + r.br) / 2 in rect for r, t in seen)]

    xref = _append_stream(page, content(kept))
    # Read back: every word written, with its text, on its rectangle.
    read = words_read()
    # plan.read hashes the font file: once for the whole page (a space reads as a space)
    reads = plan.read(" ".join(w for _r, w in kept)).split(" ")
    if lenient:
        shown = [(space.shown(r), t) for r, t in read]
        return [(rect, word) for (rect, word), wanted in zip(kept, reads)
                if any(t == wanted and (r.tl + r.br) / 2 in rect for r, t in shown)]
    glued = unread(read, kept, reads)
    if glued:
        # first repair: a thin space after each word that reads glued, every word kept
        spaced = frozenset(glued)
        page.parent.update_stream(xref, content(kept, spaced))
        read = words_read()
        glued = unread(read, kept, reads)
        for _ in range(3):  # last repair: the words that still do not read back leave the layer
            if not glued:
                break
            out = set(glued)
            spaced = frozenset(n - sum(1 for g in out if g < n) for n in spaced - out)
            kept = [k for n, k in enumerate(kept) if n not in out]
            reads = [r for n, r in enumerate(reads) if n not in out]
            page.parent.update_stream(xref, content(kept, spaced))
            read = words_read()
            glued = unread(read, kept, reads)
    expected = sorted(reads)
    if sorted(t for _r, t in read) != expected:
        raise RuntimeError(f"the text layer reads {sorted(t for _r, t in read)!r}, not {expected!r}")
    shown = [(space.shown(r), t) for r, t in read]
    for (rect, word), wanted in zip(kept, reads):
        if not any(t == wanted and (r.tl + r.br) / 2 in rect for r, t in shown):
            raise RuntimeError(f"the word {word!r} is not written on its place")
    return kept


_OVERLAP = 0.3  # part of a word read by the OCR lying on a word already there that makes it known


def _new_words(page: pymupdf.Page, words: list) -> list:
    """The ``words`` (displayed rectangle, text) the OCR read where the page has no text yet:
    a word whose rectangle lies for ``_OVERLAP`` or more of its area on a word of the page
    is the text already there, read again, and is left."""
    space = textedit.page_space(page)
    there = [space.shown(pymupdf.Rect(w[:4])) for w in textedit._text(page, "words")]
    out = []
    for rect, word in words:
        area = abs(rect)
        if area <= 0:
            continue
        if any(abs(rect & r) >= _OVERLAP * area for r in there):
            continue
        out.append((rect, word))
    return out


_reading = threading.Lock()  # one reading at a time, the document lock being free meanwhile


def recognise(pages=None) -> dict:
    """Recognise every page (or those of ``pages``, 0 based: step 35 reads the page where
    « Corriger le scan » was chosen), as one undoable operation.

    The OCR, the slow part, runs once per page before the operation; a page with no word to
    add is left (reason "text" or "empty") and nothing is written when no page has one. A page
    without text whose layer does not read back is left out, reason "layer" in ``skipped``, and
    the others are kept: the page keeps nothing of the layer tried (``_Work``).

    Step 84: the document lock is free while a page is read, so the document keeps answering.
    A document changed, closed or replaced meanwhile gets nothing: ``ocr_changed`` (a save
    changes nothing of it, and the reading goes on).

    ``progress()`` says meanwhile how many of the pages to read are read. ``cancel()`` stops it, the
    page being read included: ``ocr_cancelled``, nothing written."""
    from app.engine import selection  # it imports this module

    global _waiting
    tessdata = _tessdata()
    job = {"stop": False}

    def step() -> None:
        if job["stop"]:
            raise _refuse("ocr_cancelled", "the reading was stopped", status=409)

    with _progress_lock:
        _waiting += 1
        _jobs.append(job)
    try:
        with _reading:
            with _progress_lock:
                _waiting -= 1
                _progress.update(running=True, done=0, total=0)
            try:
                with selection.stepping(step):  # called while a page is read in the child
                    return _recognise(pages, tessdata, step)
            finally:
                _set_progress(running=False)
    finally:
        with _progress_lock:
            _jobs.remove(job)


def _state() -> tuple:
    """What the document holds, whatever its revision (a save gives a new one). Under the lock."""
    return document._s, document._s.state_id


@contextlib.contextmanager
def _unchanged(state: tuple):
    """The open document under its lock, refused when it is no longer the one of ``state``."""
    with document._lock:
        now = _state()
        if document._s.doc is None or now[0] is not state[0] or now[1] != state[1]:
            raise _refuse("ocr_changed", "the document changed during the reading", status=409)
        yield document._s.doc


class _Work:
    """The copy of the document the layers are written on, page after page, the document free (100
    dense pages take half a minute to write); the copy takes the place of the document at the end."""

    def __init__(self, state: tuple):
        self.state = state
        self.doc: pymupdf.Document | None = None
        self.read: dict = {}  # page -> (words, has it a text of its own?), in the order written
        self.counts: dict = {}

    def _write(self, n: int) -> None:
        found, has_text = self.read[n]
        # the words that lie beside other text: step 35's lenient layer
        self.counts[n] = len(_write_layer(self.doc[n], found, lenient=has_text))

    def _start(self) -> None:
        self.close()
        with _unchanged(self.state) as doc:
            self.doc = document.copy_of(doc)

    def add(self, n: int, found: list, has_text: bool) -> bool:
        """Write the layer of the page ``n``; False when it does not read back: the page keeps
        nothing of it (the copy is made again, with the layers of the pages before)."""
        if self.doc is None:
            self._start()
        self.read[n] = (found, has_text)
        try:
            self._write(n)
        except RuntimeError:
            if has_text:
                raise
            del self.read[n]
            self._start()
            for before in self.read:
                self._write(before)
            return False
        return True

    def close(self) -> None:
        if self.doc is not None:
            self.doc.close()
            self.doc = None


def _recognise(pages, tessdata: str, step) -> dict:
    with document.locked() as doc:
        if pages is not None:
            if not isinstance(pages, list) or not all(
                    isinstance(n, int) and not isinstance(n, bool) and 0 <= n < doc.page_count for n in pages):
                raise _refuse("ocr_bad_request", "pages must be a list of page numbers")
        wanted = [n for n in range(doc.page_count) if pages is None or n in pages]
        state = _state()
        _set_progress(running=True, done=0, total=len(wanted))
    skipped = []
    work = _Work(state)
    try:
        for done, n in enumerate(wanted, 1):
            step()
            with _unchanged(state) as doc:
                has_text = bool(textedit._text(doc[n]).strip())
                try:
                    shot = _Shot(doc[n])
                except Exception:  # a page too large to be drawn: the others keep their text
                    shot = None
            if shot is None:
                skipped.append({"page": n, "reason": "layer"})
                _set_progress(done=done)
                continue
            found = _ocr_words(shot, tessdata)
            if has_text:
                with _unchanged(state) as doc:
                    found = _new_words(doc[n], found)
            if not found:
                skipped.append({"page": n, "reason": "text" if has_text else "empty"})
            elif not work.add(n, found, has_text):
                skipped.append({"page": n, "reason": "layer"})
            _set_progress(done=done)
        step()
        data = document._snapshot(work.doc) if work.read else None
    except DocumentError:
        raise
    except Exception as exc:  # a failure of the OCR itself stays a failed operation
        raise document.OperationFailed("ocr", exc, label=LABEL_OCR) from exc
    finally:
        work.close()

    def swap(old) -> None:
        token = overlay.doc_token(old)
        document._reopen(data)
        # the same document with the same xrefs and more text: a value being typed in a panel
        # of the form is still for it (an undo makes another object, hence another token)
        with document.locked() as new:
            new._e03_token = token

    with _unchanged(state):
        if data is not None:
            document.apply("ocr", swap, label=LABEL_OCR)
        return {"info": document.info(), "recognised": list(work.read), "skipped": skipped,
                "words": sum(work.counts[n] for n in work.read)}


# ---- the proposal at the opening (step 84) -----------------------------------------

_DRAWN_SIZES = 5  # filled shapes of as many sizes at least: letters drawn as shapes, not a ruled page
_BETWEEN = 0.002  # s between two pages: the calls that wait for the document lock take it


def _draws_letters(page: pymupdf.Page) -> bool:
    """Does the page fill shapes of many sizes, as a text written as outlines does? A blank page,
    a ruled one or a grid does not. The page is run as it is (see ``_draws_image``)."""
    fzpage = page.this if isinstance(page.this, mupdf.FzPage) else page.this.super()
    drawn: list = []
    dev = pymupdf.JM_new_bbox_device(drawn, False)
    mupdf.fz_run_page(fzpage, dev, mupdf.FzMatrix(), mupdf.FzCookie())
    mupdf.fz_close_device(dev)
    sizes = {(round(r[2] - r[0], 1), round(r[3] - r[1], 1)) for kind, r in drawn if kind == "fill-path"}
    return len(sizes) >= _DRAWN_SIZES


def opening() -> dict:
    """``{propose, scan, revision}``: is the reading worth proposing for the document just opened? No
    page has a text, and one at least shows an image or letters drawn as shapes; ``scan``: one at
    least is a scanned page, that « Rendre le texte modifiable » converts. One page per lock, so
    that the page images of the opening come first; a document replaced meanwhile proposes nothing."""
    from app.engine import scanedit  # it imports this module

    with document.locked() as doc:
        state, count, revision = _state(), doc.page_count, document._s.revision
    seen = scan = False
    try:
        for n in range(count):
            with _unchanged(state) as doc:
                try:
                    if textedit._text(doc[n]).strip():
                        return {"propose": False, "scan": False, "revision": revision}
                    seen = seen or _draws_image(doc[n]) or _draws_letters(doc[n])
                    # scanedit.is_scanned of a page without text, its letters not read again
                    scan = scan or scanedit._coverage(doc[n]) >= scanedit.COVERAGE
                except DocumentError:
                    raise
                except Exception:  # noqa: BLE001  a broken page says nothing, the others are read
                    pass
            time.sleep(_BETWEEN)
    except DocumentError:
        seen = scan = False
    return {"propose": seen, "scan": seen and scan, "revision": revision}


# ---- input checks ----------------------------------------------------------------

def _translated(fn, *args):
    """``fn(*args)``, a ``textedit_...`` refusal given again as ``ocr_...``."""
    try:
        return fn(*args)
    except DocumentError as exc:
        if exc.code.startswith("textedit_"):
            raise DocumentError("ocr_" + exc.code[len("textedit_"):], exc.detail,
                                status=exc.status, **exc.extra) from exc
        if exc.code == "no_such_page":
            raise DocumentError("ocr_no_such_page", exc.detail, status=exc.status) from exc
        raise


def _point(point) -> tuple:
    if not isinstance(point, list) or len(point) != 2:
        raise _refuse("ocr_bad_request", "point must be [x, y]")
    return _translated(textedit.check_points, [point])[0]


def _page(doc: pymupdf.Document, page_no) -> pymupdf.Page:
    return doc[_translated(textedit.check_page, doc, page_no)]


# ---- the word under a point ------------------------------------------------------

class _Word:
    """The scan word under a point, read under the lock, in displayed coordinates."""

    def __init__(self, page: pymupdf.Page, point: tuple):
        words = textedit.page_words(page)
        if not words:
            if page.get_image_info():
                raise _refuse("ocr_not_recognised", "the page has no recognised text", status=404)
            raise _refuse("ocr_no_word", "no word on this page", status=404)
        sel = _translated(textedit._select, page, [point])
        space = textedit.page_space(page)
        d = pymupdf.Point(sel.dir) * space.to_shown - pymupdf.Point(0, 0) * space.to_shown
        if abs(d.x - 1) > 1e-3 or abs(d.y) > 1e-3:
            raise _refuse("ocr_direction", f"the word does not run left to right on the page: {sel.dir}")
        if not any(pymupdf.Rect(i["bbox"]).intersects(sel.rect) for i in page.get_image_info()):
            raise _refuse("ocr_not_scan", "no image under this word")
        self.page = page
        self.sel = sel
        self.space = space
        self.text = sel.text
        self.rect = pymupdf.Rect(sel.rect)
        self.shown = space.shown(sel.rect)
        own = {id(ch) for ch in sel.chars()}
        self.others = [space.shown(ch["bbox"]) for w in sel.all_words for ch in w.chars
                       if id(ch) not in own]
        # Spaces are no neighbours: the extraction makes up most of them from the gaps;
        # one written by textedit.write that a correction removed would show in
        # the checks of ``fix`` (words read glued), which restore the document.
        self.words = [(w.text, space.shown(w.rect)) for i, w in enumerate(sel.all_words)
                      if i not in set(sel.indices)]

    def describe(self) -> dict:
        return {"page": self.page.number, "text": self.text, "rect": list(self.rect),
                "display_rect": list(self.shown)}


def locate(page_no, point) -> dict:
    """The recognised word under ``point``."""
    pt = _point(point)
    _tessdata()
    with document.locked() as doc:
        return _Word(_page(doc, page_no), pt).describe()


_TEXT_ENTRIES = ("fill-text", "stroke-text", "clip-text", "clip-stroke-text", "ignore-text")
_IMAGE_ENTRIES = ("fill-image", "fill-imgmask")


def f32(x: float) -> float:
    """``x`` as MuPDF compares it: its points and rectangles hold single precision numbers."""
    return array("f", (x,))[0]


def rect32(r) -> tuple:
    """The four numbers of the rectangle ``r`` as MuPDF holds them (``f32``)."""
    return array("f", (r[0], r[1], r[2], r[3])).tolist()


def inside(x: float, y: float, r) -> bool:
    """``pymupdf.Point(x, y) in pymupdf.Rect(r)`` for ``x``, ``y`` and ``r`` already in single
    precision (``f32``, ``rect32``): the test of ``fz_is_point_inside_rect``, whose right and
    bottom edges are outside. Step 39: compared as plain numbers, no PyMuPDF object built."""
    return r[0] <= x < r[2] and r[1] <= y < r[3]


_NEAR = 0.05  # greatest distance (pt) between the origin of a letter and one drawn by the content


def _inkless(page: pymupdf.Page):
    """``inkless(char, centre)``: is this letter of the page content without ink of
    its own (see ``scan_word``)? ``char`` is a rawdict character, ``centre`` the
    middle of its box, both in the unturned space of ``get_text``.

    Step 39: each letter is judged once (its answer kept for the life of the function), the
    origins drawn are found through a grid of ``_NEAR`` cells, and the rectangles are compared as
    single precision numbers (``inside``): the same answers as before, without the PyMuPDF
    rectangle built for each comparison."""
    trace = page.get_texttrace()
    hidden = [rect32(s["bbox"]) for s in trace if s["type"] == 3 or s["opacity"] == 0]
    origins: dict = {}
    for s in trace:
        for c in s["chars"]:
            o = c[2]
            origins.setdefault((math.floor(o[0] / _NEAR), math.floor(o[1] / _NEAR)), []).append(o)
    log = page.get_bboxlog()
    # fix of 2026-11-25: an image with a mask (a soft mask, as Word writes a pale picture over its text) lets the
    # text under it show: it covers nothing
    masked = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info() if i.get("has-mask")]

    def drawn(origin) -> bool:
        # a cell is _NEAR wide: an origin within _NEAR lies at most two cells away (rounding included)
        bx, by = math.floor(origin[0] / _NEAR), math.floor(origin[1] / _NEAR)
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                for o in origins.get((bx + dx, by + dy), ()):
                    if abs(o[0] - origin[0]) <= _NEAR and abs(o[1] - origin[1]) <= _NEAR:
                        return True
        return False

    def see_through(r) -> bool:
        r = pymupdf.Rect(r)
        return any(abs(m.x0 - r.x0) < 1 and abs(m.y0 - r.y0) < 1 and abs(m.x1 - r.x1) < 1 and abs(m.y1 - r.y1) < 1
                   for m in masked)

    texts = [(n, rect32(r)) for n, (kind, r) in enumerate(log) if kind in _TEXT_ENTRIES]
    images = [(n, rect32(r)) for n, (kind, r) in enumerate(log)
              if kind in _IMAGE_ENTRIES and not see_through(r)]

    def covered(x: float, y: float) -> bool:
        last_text = -1
        for n, r in texts:
            if inside(x, y, r):
                last_text = n
        return any(n > last_text and inside(x, y, r) for n, r in images)

    judged: dict = {}

    def inkless(char, centre) -> bool:
        if char["c"].isspace():
            # fix of 2026-11-25: a space leaves no ink, so no text entry of the log draws it and any image drawn
            # later would "cover" it: a space never makes a scan
            return False
        key = (char["origin"], char["c"], centre[0], centre[1])
        hit = judged.get(key)
        if hit is None:
            x, y = f32(centre[0]), f32(centre[1])
            hit = judged[key] = (any(inside(x, y, h) for h in hidden) or not drawn(char["origin"])
                                 or covered(x, y))
        return hit
    return inkless


def scan_word(page_no, points) -> dict:
    """``{scan, words}``: does the text ``textedit.locate(page_no, points)`` selects
    have its ink in an image, and how many words it holds.

    Such a word is a text layer drawn invisible over a scan (this OCR's or another
    program's): ``textedit.replace`` would write the new word over the image and
    leave the old one in its pixels, so the page sends it to ``fix``. Visible text
    over an image (a correction already made, a program's text on a picture) has
    its own ink and stays with step 04. A refusal of the selection gives
    ``scan`` False: the step 04 tool then says why itself.

    A letter has no ink of its own (``_inkless``) when it is drawn invisible (render
    mode 3 or opacity 0), when it is drawn as a clip only (mode 7, which leaves no
    trace in ``get_texttrace``), or when an image drawn after it covers it.
    """
    try:
        pts = textedit.check_points(points)
        with document.locked() as doc:
            page = doc[textedit.check_page(doc, page_no)]
            sel = textedit._select(page, pts)
            images = [pymupdf.Rect(i["bbox"]) for i in page.get_image_info()]
            inkless = _inkless(page)
            scan = any(any(c in i for i in images) and inkless(ch, c)
                       for ch, c in ((ch, (pymupdf.Rect(ch["bbox"]).tl + pymupdf.Rect(ch["bbox"]).br) / 2)
                                     for ch in sel.chars()))
            return {"scan": scan, "words": len(sel.words)}
    except DocumentError:
        return {"scan": False, "words": 0}


def scan_description(page_no, points) -> dict | None:
    """``{font, size, color}`` the correction of a scan word (``fix``) writes, for the
    panel of step 04, which describes the selection by its invisible text layer (the
    size of the layer is not that of the ink). None when the selection is no single
    scan word (``scan_word``) or when ``fix`` would refuse the word anyway."""
    found = scan_word(page_no, points)
    if not (found["scan"] and found["words"] == 1):
        return None
    try:
        pt = tuple(textedit.check_points(points)[0])
        with document.locked() as doc:
            word = _Word(_page(doc, page_no), pt)
            plan = _Plan(word, "")
            font = _translated(fonts.choose, word.page, word.text) if word.text else None
    except DocumentError:
        return None
    return {"font": font.name if font else None,
            "size": round(float(plan.original_size), 2),
            "color": "#%02x%02x%02x" % tuple(round(c * 255) for c in plan.ink)}


# ---- pixels -----------------------------------------------------------------------

def _pixels(page: pymupdf.Page, clip: pymupdf.Rect, zoom: float = _ZOOM):
    """RGB rendering of ``clip`` (displayed coordinates), annotations left out:
    (array height x width x 3 of int16, irect of the pixmap)."""
    import numpy as np  # on demand: the child no longer pays it at start (step 32)

    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip,
                          colorspace=pymupdf.csRGB, alpha=False, annots=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)
    arr = arr[:, :pix.width * 3].reshape(pix.height, pix.width, 3).astype(np.int16)
    return arr, pymupdf.IRect(pix.irect)


def _cells(rect: pymupdf.Rect, irect, zoom: float = _ZOOM) -> tuple:
    """Pixel bounds (i0, i1, j0, j1) of ``rect`` (displayed points) in a rendering."""
    j0 = max(int(math.floor(rect.x0 * zoom)) - irect.x0, 0)
    j1 = min(int(math.ceil(rect.x1 * zoom)) - irect.x0, irect.width)
    i0 = max(int(math.floor(rect.y0 * zoom)) - irect.y0, 0)
    i1 = min(int(math.ceil(rect.y1 * zoom)) - irect.y0, irect.height)
    return i0, i1, j0, j1


def _ink_extent(text: str, plan: fonts.FontPlan) -> tuple:
    """(left, top, bottom) of the ink of ``text`` written at size 1 in the font of
    ``plan`` with its origin at 0: left of the first letter, height above and depth
    under the baseline (both positive when inked there)."""
    import numpy as np

    size, ox, oy = 100.0, 20.0, 150.0
    tmp = pymupdf.open()
    try:
        page = tmp.new_page(width=40 + plan.width(text, size), height=220)
        if plan.kind == "buffer":
            page.insert_font(fontname="F0", fontbuffer=plan.buffer)
            name = "F0"
        else:
            name = plan.code or "helv"
        page.insert_text((ox, oy), text, fontsize=size, fontname=name)
        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width]
    finally:
        tmp.close()
    rows = np.nonzero((arr < 128).any(axis=1))[0]
    cols = np.nonzero((arr < 128).any(axis=0))[0]
    if not len(rows):
        return 0.0, 0.7, 0.0
    return ((cols[0] - ox) / size, (oy - rows[0]) / size, max(rows[-1] + 1 - oy, 0) / size)


class _Plan:
    """What a correction will do, all in displayed coordinates."""

    def __init__(self, word: _Word, text: str):
        import numpy as np

        page = word.page
        w = word.shown
        if any(r.intersects(w) for r in word.others):
            raise _refuse("ocr_crowded", "the word touches another word")
        reach = 0.5 * w.height
        clip = pymupdf.Rect(w.x0 - reach, w.y0 - reach, w.x1 + reach, w.y1 + reach) & page.rect
        arr, irect = _pixels(page, clip)
        paper = np.median(arr.reshape(-1, 3), axis=0)
        diff = np.abs(arr - paper).max(axis=2)
        halo = diff > _HALO
        # ink: what of the word is darker than the paper
        inside = np.zeros(diff.shape, dtype=bool)
        i0, i1, j0, j1 = _cells(w, irect)
        inside[i0:i1, j0:j1] = True
        ink = inside & (diff > _INK)
        if not ink.any():
            raise _refuse("ocr_no_ink", "no ink found under the word")
        rows = np.nonzero(ink.any(axis=1))[0]
        cols = np.nonzero(ink.any(axis=0))[0]
        left = (irect.x0 + cols[0]) / _ZOOM
        top = (irect.y0 + rows[0]) / _ZOOM
        bottom = (irect.y0 + rows[-1] + 1) / _ZOOM
        right = (irect.x0 + cols[-1] + 1) / _ZOOM
        # the rectangle to erase starts on the ink, not on the box of the text layer,
        # which goes down to the descenders of a word that has none (B28 of step 23)
        erase = self._grown(pymupdf.Rect(left, top, right, bottom) & w, clip, halo, irect, word.others)
        # paper: around the rectangle to erase, ink left out
        i0, i1, j0, j1 = _cells(erase, irect)
        ring = np.zeros(diff.shape, dtype=bool)
        r0, r1, c0, c1 = _cells(erase + (-_MARGIN, -_MARGIN, _MARGIN, _MARGIN), irect)
        ring[r0:r1, c0:c1] = True
        ring[i0:i1, j0:j1] = False
        ring &= ~halo
        self.paper = tuple(float(v) / 255 for v in
                           (np.median(arr[ring], axis=0) if ring.any() else paper))
        # ink: the darkest quarter of the ink of the word
        strong = ink & (diff >= np.percentile(diff[ink], 75))
        self.ink = tuple(float(v) / 255 for v in arr[strong].mean(axis=0))
        old = fonts.replacement(word.text) if word.text else None
        _l, above, below = _ink_extent(word.text, old)
        size = (bottom - top) / max(above + below, 0.1)
        self.baseline = bottom - below * size
        self.size = self.original_size = size
        self.erase = erase
        self.text = text
        self.plan = _translated(fonts.choose, page, text) if text else None
        self.left = left
        self.origin = (left, self.baseline)
        if text:
            lsb = _ink_extent(text, self.plan)[0]
            room = self._room(word, left, size)
            width = self.plan.width(text, size) + lsb * size
            if width > room + 0.05:
                self.size = math.floor(size * room / width * 100) / 100
                if self.size < size / 2:
                    raise _refuse("ocr_too_long",
                                  f"text does not fit even at half size ({width:.1f} > {room:.1f})",
                                  size=round(float(size), 2), min_size=round(float(size) / 2, 2))
            self.origin = (left - lsb * self.size, self.baseline)

    @staticmethod
    def _grown(w: pymupdf.Rect, clip: pymupdf.Rect, halo, irect, others: list) -> pymupdf.Rect:
        """``w`` grown a pixel at a time while ink touches its edge, within ``clip``,
        never touching ``others``."""
        step = 1 / _ZOOM
        r = pymupdf.Rect(w)
        grown = True
        while grown:
            grown = False
            for side in range(4):
                cand = pymupdf.Rect(r)
                if side == 0:
                    cand.x0 -= step
                elif side == 1:
                    cand.x1 += step
                elif side == 2:
                    cand.y0 -= step
                else:
                    cand.y1 += step
                if not clip.contains(cand) or any(o.intersects(cand) for o in others):
                    continue
                i0, i1, j0, j1 = _cells(r, irect)
                if side == 0:
                    strip = halo[i0:i1, max(j0 - 1, 0):j0]
                elif side == 1:
                    strip = halo[i0:i1, j1:j1 + 1]
                elif side == 2:
                    strip = halo[max(i0 - 1, 0):i0, j0:j1]
                else:
                    strip = halo[i1:i1 + 1, j0:j1]
                if strip.size and strip.any():
                    r = cand
                    grown = True
        return r

    @staticmethod
    def _room(word: _Word, left: float, size: float) -> float:
        """From ``left`` to the next word of the line (keeping a word gap), or the page edge."""
        w = word.shown
        nexts = [r.x0 for _t, r in word.words
                 if r.x0 >= w.x1 - 0.01 and min(r.y1, w.y1) - max(r.y0, w.y0) > 0.5 * min(r.height, w.height)]
        if nexts:
            nxt = min(nexts)
            gap = min(max(nxt - w.x1, 0.0), textedit._WORD_GAP * size)
            return nxt - gap - left
        return word.page.rect.x1 - left


# ---- the correction ----------------------------------------------------------------

def _count_word(page: pymupdf.Page, word: str) -> int:
    return sum(1 for w in textedit._text(page, "words") if w[4] == word)


def _count_text(page: pymupdf.Page, text: str) -> int:
    return textedit._norm_text(textedit._text(page)).count(textedit._norm_text(text))


def fix(page_no, point, text, revision=None) -> dict:
    """Replace the recognised word under ``point`` by ``text`` as one undoable operation."""
    import numpy as np

    pt = _point(point)
    text = " ".join(_translated(textedit.check_text, text).split())
    _tessdata()
    with document.locked() as doc:
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise _refuse("ocr_bad_request", "revision must be an integer")
        if revision != document.info()["revision"]:
            raise _refuse("ocr_stale", "the document changed since the word was chosen", status=409)
        page = _page(doc, page_no)
        if any(True for _a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])):
            raise _refuse("ocr_pending_redaction",
                          "the page has a redaction annotation not applied yet", status=409)
        word = _Word(page, pt)
        plan = _Plan(word, text)
        space = word.space
        to_page = space.derotation
        erase_u = plan.erase * to_page
        erase_u.normalize()
        origin_u = pymupdf.Point(plan.origin) * to_page
        direction = pymupdf.Point(1, 0) * to_page - pymupdf.Point(0, 0) * to_page
        old = word.text
        old_count = _count_word(page, old)
        # the new text is read once more than before, but for the times the old word held it
        read_new = textedit._norm_text(plan.plan.read(text)) if text else ""
        new_count = (_count_text(page, read_new) - old.count(read_new)) if text else 0
        expected_old = old_count - 1 + text.split().count(old)
        neighbours = [(w.text, pymupdf.Rect(w.rect)) for i, w in enumerate(word.sel.all_words)
                      if i not in set(word.sel.indices)]
        result = {}

        def run(d: pymupdf.Document) -> None:
            p = d[page_no]
            objects = textedit._page_objects(p)
            before, irect = _pixels(p, p.rect, _CHECK_ZOOM)
            chars_before = {(ch["c"], tuple(round(v, 3) for v in ch["bbox"]))
                            for ch, _d, _s in textedit._flat_chars(p)}
            textedit.erase(p, erase_u, images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                           graphics=pymupdf.PDF_REDACT_LINE_ART_NONE, fill=plan.paper)
            if textedit._text(p, clip=erase_u).strip():
                raise RuntimeError("the old text is still in the erased rectangle")
            corrected = pymupdf.Rect(plan.erase)
            if text:
                textedit.write(p, origin_u, text, plan.size, plan.ink, (direction.x, direction.y),
                               plan.plan)
                for ch, _d, _s in textedit._flat_chars(p):
                    key = (ch["c"], tuple(round(v, 3) for v in ch["bbox"]))
                    if key not in chars_before and not textedit._is_space(ch["c"]):
                        corrected |= space.shown(ch["bbox"])
            if _count_word(p, old) != expected_old:
                raise RuntimeError(f"the old word {old!r} is still read")
            if text and _count_text(p, read_new) != new_count + 1:
                raise RuntimeError("the new text is not read back once")
            if textedit._page_objects(p) != objects:
                raise RuntimeError("an annotation, a link or a form field changed")
            after_words = [(w.text, w.rect) for w in textedit.page_words(p)]
            for t, r in neighbours:
                if not any(t == t2 and all(abs(a - b) <= 0.1 for a, b in zip(r, r2))
                           for t2, r2 in after_words):
                    raise RuntimeError(f"neighbour word {t!r} changed")
            after, irect2 = _pixels(p, p.rect, _CHECK_ZOOM)
            if irect2 != irect:
                raise RuntimeError("the page size changed")
            keep = np.ones(after.shape[:2], dtype=bool)
            i0, i1, j0, j1 = _cells(corrected + (-_MARGIN, -_MARGIN, _MARGIN, _MARGIN), irect, _CHECK_ZOOM)
            keep[i0:i1, j0:j1] = False
            if (before[keep] != after[keep]).any():
                raise RuntimeError("pixels changed outside the corrected rectangle")
            result["corrected"] = corrected

        document.apply("ocr_fix", run, label=LABEL_FIX)
        corrected = result["corrected"]
        corrected_u = corrected * to_page
        corrected_u.normalize()
        return {
            "info": document.info(),
            "old": word.describe(),
            "text": text,
            "size": round(float(plan.size), 2),
            "original_size": round(float(plan.original_size), 2),
            "reduced": bool(plan.size < plan.original_size),
            "font": plan.plan.name if plan.plan else None,
            "paper": "#%02x%02x%02x" % tuple(round(c * 255) for c in plan.paper),
            "ink": "#%02x%02x%02x" % tuple(round(c * 255) for c in plan.ink),
            "erased": list(erase_u),
            "rect": list(corrected_u),
            "display_rect": list(corrected),
        }

