"""Step 62: export the document shown as plain text, Markdown or HTML.

PyMuPDF only (no pymupdf4llm). The export reads a copy of the open document taken when it
starts (``document.copy_of``: unsaved changes included, as PDF to Word), in a thread off the
document lock, so the page keeps answering; ``progress()`` says how far it is and ``cancel()``
stops it before anything is written.

* Text: the text of each page in reading order (two columns read one after the other), a
  line ``--- Page N --- `` before each page, numbered as in the document.
* Markdown: headings ``#`` to ``###`` from the font size, bold and italic, bulleted and
  numbered lists, tables of ``page.find_tables()``, headers and footers identical on every
  page written once; images in a folder ``<name>_images`` beside the file, linked by a
  relative path (no folder without an image).
* HTML: one page, UTF-8, the same structure, images inline in base64, no script and no
  external link (a Content-Security-Policy forbids both).

A page without any text gets the line ``[Page N : aucun texte, page scannée]``; the export
never runs the OCR itself. Every file goes through a temporary file of the target folder
(``pages.write_atomic``); the folder of images is made apart, then moved in place, and
nothing is left after a failure or a cancel.
"""

from __future__ import annotations

import base64
import collections
import contextlib
import html
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.parse
from typing import Callable, Iterable

import pymupdf

from app.engine import document
from app.engine.convert import _ask_unprotect
from app.engine.document import DocumentError
from app.engine.pages import check_pages, check_target, write_atomic

FORMATS = {"txt": ".txt", "md": ".md", "html": ".html"}

# Ligatures given as their letters (fi, not U+FB01): what a reader of the file searches for.
_TEXT_FLAGS = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES & ~pymupdf.TEXT_PRESERVE_LIGATURES
_IMAGE_FLAGS = _TEXT_FLAGS | pymupdf.TEXT_PRESERVE_IMAGES
_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
              "ﬅ": "st", "ﬆ": "st"}
_LIGATURE_RE = re.compile("[ﬀ-ﬆ]")

_BULLET = re.compile(r"^\s*[•◦▪▫‣●○■□–—·*-]\s+")
_NUMBERED = re.compile(r"^\s*(\d{1,3})[.)]\s+")
_CUT = re.compile("\\w[-\\xad\\u2010\\u2011]\\s*$")  # MuPDF reads the hyphen of Arial as U+00AD
_WORD = re.compile("[^\\W_]+(?:[-\\xad\\u2010\\u2011'’][^\\W_]+)*")
# words that start no second half of a word cut at the end of a line
_LINKS = frozenset("et ou ni mais car de du des le la les un une en au aux à par pour sur sous dans avec sans "
                   "est sont a ont qui que and or nor but to of the in on for with is are as at by".split())
_TYPED = str.maketrans("\xad\u2010\u2011’", "---'")
_EDGE = 0.1          # top and bottom tenth of a page: where headers and footers live
_HEADING_RATIO = 1.2  # a size at least 20 % over the body text is a heading
_IMAGE_NAME = re.compile(r"^p\d{3,}_\d{2,}\.(png|jpe?g)$")

EMPTY_LINE = "[Page {n} : aucun texte, page scannée]"


def _refuse(code: str, detail: str, status: int = 422, **extra) -> DocumentError:
    return DocumentError(code, detail, status=status, **extra)


def _clean(text: str) -> str:
    return _LIGATURE_RE.sub(lambda m: _LIGATURES[m.group()], text)


def _norm(text: str) -> str:
    return " ".join(_clean(text).split())


# ---- reading a page ---------------------------------------------------------------------------

class _Span:
    __slots__ = ("text", "size", "bold", "italic")

    def __init__(self, span: dict):
        self.text = _clean(span["text"])
        self.size = round(span["size"] * 2) / 2
        font = span.get("font", "")
        flags = span.get("flags", 0)
        self.bold = bool(flags & 16) or "bold" in font.lower() or "black" in font.lower()
        self.italic = bool(flags & 2) or "italic" in font.lower() or "oblique" in font.lower()


class _Item:
    """A block of text, a table or an image of a page, with its box."""

    def __init__(self, kind: str, bbox, **data):
        self.kind = kind
        self.bbox = pymupdf.Rect(bbox)
        self.__dict__.update(data)

    def plain(self) -> str:
        return _norm(" ".join("".join(s.text for s in line) for line in self.lines))


def _text_items(page_dict: dict) -> list:
    items = []
    for block in page_dict.get("blocks", []):
        if block.get("type") == 0:
            lines = [[_Span(s) for s in line["spans"]] for line in block.get("lines", [])]
            lines = [line for line in lines if "".join(s.text for s in line).strip()]
            if lines:
                items.append(_Item("text", block["bbox"], lines=lines))
        elif block.get("type") == 1 and block.get("image"):
            items.append(_Item("image", block["bbox"], image=block["image"], ext=block.get("ext", "png")))
    return items


def reading_order(items: list, width: float) -> list:
    """Items sorted as a reader goes: down the page, and in a band between two items that cross
    the middle of the page, the left column first, then the right one."""
    mid = width / 2
    tol = width * 0.02
    out, left, right = [], [], []

    def flush():
        out.extend(sorted(left, key=lambda i: (i.bbox.y0, i.bbox.x0)))
        out.extend(sorted(right, key=lambda i: (i.bbox.y0, i.bbox.x0)))
        left.clear()
        right.clear()

    for item in sorted(items, key=lambda i: (i.bbox.y0, i.bbox.x0)):
        r = item.bbox
        if r.x0 < mid - tol and r.x1 > mid + tol:
            flush()
            out.append(item)
        elif (r.x0 + r.x1) / 2 < mid:
            left.append(item)
        else:
            right.append(item)
    flush()
    return out


def _edge_keys(page_dict: dict) -> set:
    """Texts of the blocks in the top or bottom tenth of the page (headers and footers)."""
    height = page_dict.get("height") or 1
    keys = set()
    for item in _text_items(page_dict):
        if item.kind == "text" and (item.bbox.y1 < height * _EDGE or item.bbox.y0 > height * (1 - _EDGE)):
            key = item.plain()
            if key:
                keys.add(key)
    return keys


class _Survey:
    """What the whole export knows before writing: the size of the body text, the heading
    sizes, the headers and footers repeated on every page, and the words written whole (they
    tell a compound from a word cut at the end of a line)."""

    def __init__(self):
        self.words: set = set()
        self.sizes: collections.Counter = collections.Counter()
        self.edges: collections.Counter = collections.Counter()
        self.pages = 0
        self.text_pages = 0
        self.levels: dict = {}
        self.repeated: set = set()

    def add(self, page_dict: dict) -> None:
        self.pages += 1
        if any(span["text"].strip() for block in page_dict.get("blocks", [])
               for line in block.get("lines", []) for span in line.get("spans", [])):
            self.text_pages += 1
        for block in page_dict.get("blocks", []):
            for line in block.get("lines", []):
                text = _clean("".join(span["text"] for span in line.get("spans", [])))
                self.words.update(w.translate(_TYPED).lower() for w in _WORD.findall(text))
                for span in line.get("spans", []):
                    n = len(span["text"].strip())
                    if n:
                        self.sizes[round(span["size"] * 2) / 2] += n
        self.edges.update(_edge_keys(page_dict))

    def finish(self) -> None:
        if self.sizes:
            body = self.sizes.most_common(1)[0][0]
            bigger = sorted((s for s in self.sizes if s >= body * _HEADING_RATIO), reverse=True)
            self.levels = {s: min(k + 1, 3) for k, s in enumerate(bigger)}
        # on every page that has text (a scanned page between them has none), two at least
        if self.text_pages > 1:
            self.repeated = {k for k, n in self.edges.items() if n == self.text_pages}

    def level(self, item: _Item) -> int:
        sizes = [s.size for line in item.lines for s in line if s.text.strip()]
        if not sizes or len(item.lines) > 3:
            return 0
        return self.levels.get(min(sizes), 0)


# ---- the formats ------------------------------------------------------------------------------

_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|])")


def _md_escape(text: str) -> str:
    return _MD_SPECIAL.sub(r"\\\1", text)


def _runs(spans: list) -> list:
    """Consecutive spans of the same style merged: [(text, bold, italic)]."""
    runs = []
    for s in spans:
        if runs and runs[-1][1] == s.bold and runs[-1][2] == s.italic:
            runs[-1][0] += s.text
        else:
            runs.append([s.text, s.bold, s.italic])
    return runs


def _md_inline(spans: list, plain_style: bool = False) -> str:
    out = []
    for text, bold, italic in _runs(spans):
        if not text.strip() or plain_style:
            out.append(_md_escape(text))
            continue
        lead = text[: len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()):]
        mark = ("**" if bold else "") + ("*" if italic else "")
        out.append(lead + mark + _md_escape(text.strip()) + mark[::-1] + tail)
    return "".join(out)


def _html_inline(spans: list, plain_style: bool = False) -> str:
    out = []
    for text, bold, italic in _runs(spans):
        if not text.strip() or plain_style:
            out.append(html.escape(text, quote=False))
            continue
        lead = text[: len(text) - len(text.lstrip())]
        tail = text[len(text.rstrip()):]
        piece = html.escape(text.strip(), quote=False)
        if italic:
            piece = "<em>" + piece + "</em>"
        if bold:
            piece = "<strong>" + piece + "</strong>"
        out.append(lead + piece + tail)
    return "".join(out)


def _strip_marker(spans: list, pattern: re.Pattern) -> list:
    """The spans of a list line without its bullet or number."""
    text = "".join(s.text for s in spans)
    cut = pattern.match(text).end()
    out = []
    for s in spans:
        if cut >= len(s.text):
            cut -= len(s.text)
            continue
        if cut:
            copy = _Span.__new__(_Span)
            copy.text, copy.size, copy.bold, copy.italic = s.text[cut:], s.size, s.bold, s.italic
            out.append(copy)
            cut = 0
        else:
            out.append(s)
    return out


def _plain_span(text: str, like: _Span | None = None) -> _Span:
    """A span made here, in the style of ``like``."""
    span = _Span.__new__(_Span)
    span.text = text
    span.size, span.bold, span.italic = (like.size, like.bold, like.italic) if like else (0, False, False)
    return span


def _joint(before: str, after: str, words: set) -> str:
    """What stands between two lines of a paragraph: a space; nothing when a hyphen cut a word at
    the end of the first (« infor- » then « mation », 62/B02); a hyphen when it is the one of a
    compound (« peut- » then « être »), by the rule of the summary sheet."""
    from app.engine.fiche import join_lines  # it imports this module

    if not _CUT.search(before) or not after.strip():
        return " "
    tail, head = before.split()[-1][:-1], after.split()[0]
    joined, whole = join_lines([tail + "-", head], words), join_lines([tail + head])
    if joined != whole:
        return " " if " " in joined else "-"
    # « micro- » then « et macro-entreprises », « BBB- » then « avec »: a hyphen that cut no word
    first = _WORD.match(head)
    alone = tail[-1:].isupper() or (first is not None and first.group().lower() in _LINKS)
    return " " if alone and whole.strip(".,;:!?()«»").lower() not in words else ""


def _joined(spans: list, line: list, words: set) -> list:
    """The spans of a paragraph and of its next line, a word cut between them made whole."""
    before = "".join(s.text for s in spans)
    joint = _joint(before, "".join(s.text for s in line), words)
    if joint == " ":
        return spans + [_plain_span(" ")] + line
    # the hyphen and the blanks after it go, whatever spans hold them
    spans, cut = list(spans), len(before) - len(before.rstrip()) + 1
    last = spans[-1]
    while cut:
        last = spans.pop()
        kept, cut = last.text[:-cut], max(0, cut - len(last.text))
        if kept:
            spans.append(_plain_span(kept, last))
    return spans + ([_plain_span("-", last)] if joint else []) + line


def _parts(item: _Item, words: set) -> list:
    """The paragraphs and list items of a block of text: [(kind, spans, number)], kind "p",
    "ul" or "ol"; a line that does not start an item continues the one before."""
    parts = []
    for line in item.lines:
        text = "".join(s.text for s in line)
        if _BULLET.match(text):
            parts.append(["ul", _strip_marker(line, _BULLET), None])
        elif _NUMBERED.match(text):
            parts.append(["ol", _strip_marker(line, _NUMBERED), _NUMBERED.match(text).group(1)])
        elif parts:
            parts[-1][1] = _joined(parts[-1][1], line, words)
        else:
            parts.append(["p", list(line), None])
    return parts


def _cell(value) -> str:
    return _norm(value or "")


class _Writer:
    """Builds the text of one format page by page; ``images`` holds (name, bytes) for Markdown."""

    def __init__(self, fmt: str, images_dir: str, title: str):
        self.fmt = fmt
        self.images_dir = images_dir
        self.title = title
        self.chunks: list = []
        self.images: list = []
        self.empty: list = []
        self.seen_edges: set = set()

    # Text ----------------------------------------------------------------------------------

    def page_text(self, number: int, items: list) -> None:
        self.chunks.append(f"--- Page {number} ---\n\n")
        texts = ["\n".join(_clean("".join(s.text for s in line)).rstrip() for line in item.lines)
                 for item in items if item.kind == "text"]
        if not texts:
            self.empty.append(number)
            self.chunks.append(EMPTY_LINE.format(n=number) + "\n\n")
            return
        for text in texts:
            self.chunks.append(text + "\n\n")

    # Markdown and HTML -----------------------------------------------------------------------

    def _image(self, number: int, item: _Item) -> tuple:
        ext = item.ext.lower()
        data = item.image
        if ext not in ("png", "jpeg", "jpg"):
            pix = pymupdf.Pixmap(data)
            if pix.alpha or pix.colorspace is None or pix.colorspace.n not in (1, 3):
                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
            data, ext = pix.tobytes("png"), "png"
        return data, ext

    def page_rich(self, number: int, items: list, tables: list, survey: _Survey) -> None:
        md = self.fmt == "md"
        out = [f"<!-- Page {number} -->\n\n" if md else
               f'<section class="page" id="page-{number}">\n<p class="page-mark">Page {number}</p>\n']
        written = 0
        list_open = None
        k = 0

        def close_list():
            nonlocal list_open
            if list_open and not md:
                out.append(f"</{list_open}>\n")
            if list_open and md:
                out.append("\n")
            list_open = None

        for item in items:
            if item.kind == "text":
                key = item.plain()
                if key in survey.repeated:
                    if key in self.seen_edges:
                        continue
                    self.seen_edges.add(key)
                level = survey.level(item)
                if level:
                    close_list()
                    plain = []
                    for line in item.lines:
                        text = [_plain_span("".join(s.text for s in line).strip())]
                        plain = _joined(plain, text, survey.words) if plain else text
                    plain = [_plain_span("".join(s.text for s in plain))]
                    if md:
                        out.append("#" * level + " " + _md_inline(plain, True) + "\n\n")
                    else:
                        out.append(f"<h{level}>{_html_inline(plain, True)}</h{level}>\n")
                    written += 1
                    continue
                for kind, spans, number_of in _parts(item, survey.words):
                    if kind != list_open:
                        close_list()
                    if kind == "p":
                        out.append(_md_inline(spans).strip() + "\n\n" if md else
                                   "<p>" + _html_inline(spans).strip() + "</p>\n")
                    else:
                        if list_open is None:
                            if not md:
                                out.append(f"<{kind}>\n")
                            next_number = 1
                        list_open = kind
                        marker = "- " if kind == "ul" else number_of + ". "
                        # an item whose number is not the one a browser would give keeps it
                        li = "<li>"
                        if kind == "ol":
                            if int(number_of) != next_number:
                                li = f'<li value="{int(number_of)}">'
                            next_number = int(number_of) + 1
                        out.append(marker + _md_inline(spans).strip() + "\n" if md else
                                   li + _html_inline(spans).strip() + "</li>\n")
                    written += 1
            elif item.kind == "table":
                close_list()
                rows = [[_cell(c) for c in row] for row in item.rows if row]
                if not rows:
                    continue
                width = max(len(r) for r in rows)
                rows = [r + [""] * (width - len(r)) for r in rows]
                if md:
                    out.append("| " + " | ".join(_md_escape(c) for c in rows[0]) + " |\n")
                    out.append("|" + " --- |" * width + "\n")
                    for r in rows[1:]:
                        out.append("| " + " | ".join(_md_escape(c) for c in r) + " |\n")
                    out.append("\n")
                else:
                    out.append("<table>\n<thead><tr>" +
                               "".join(f"<th>{html.escape(c, quote=False)}</th>" for c in rows[0]) +
                               "</tr></thead>\n<tbody>\n")
                    for r in rows[1:]:
                        out.append("<tr>" + "".join(f"<td>{html.escape(c, quote=False)}</td>" for c in r) +
                                   "</tr>\n")
                    out.append("</tbody>\n</table>\n")
                written += 1
            elif item.kind == "image":
                close_list()
                try:
                    data, ext = self._image(number, item)
                except Exception:  # noqa: BLE001: an image MuPDF cannot convert is left out
                    continue
                k += 1
                if md:
                    name = f"p{number:03d}_{k:02d}.{ext}"
                    self.images.append((name, data))
                    link = urllib.parse.quote(self.images_dir + "/" + name)
                    out.append(f"![Image {k} de la page {number}]({link})\n\n")
                else:
                    mime = "image/png" if ext == "png" else "image/jpeg"
                    out.append(f'<p><img alt="Image {k} de la page {number}" src="data:{mime};base64,'
                               f'{base64.b64encode(data).decode("ascii")}"></p>\n')
        close_list()
        has_text = any(i.kind in ("text", "table") for i in items)
        if not has_text:
            self.empty.append(number)
            line = EMPTY_LINE.format(n=number)
            out.append(line + "\n\n" if md else f"<p>{html.escape(line, quote=False)}</p>\n")
        if not md:
            out.append("</section>\n")
        self.chunks.append("".join(out))

    def result(self) -> str:
        body = "".join(self.chunks)
        if self.fmt != "html":
            return body.rstrip("\n") + "\n"
        return (
            "<!DOCTYPE html>\n<html>\n<head>\n<meta charset=\"utf-8\">\n"
            "<meta http-equiv=\"Content-Security-Policy\" "
            "content=\"default-src 'none'; img-src data:; style-src 'unsafe-inline'\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape(self.title)}</title>\n"
            "<style>\n"
            "body { font-family: Segoe UI, Arial, sans-serif; max-width: 52em; margin: 2em auto;"
            " padding: 0 1em; line-height: 1.5; color: #1b1b1b; }\n"
            ".page { border-top: 1px solid #ccc; margin-top: 2em; }\n"
            ".page-mark { color: #777; font-size: .85em; }\n"
            "table { border-collapse: collapse; margin: 1em 0; }\n"
            "th, td { border: 1px solid #bbb; padding: .3em .6em; text-align: left; }\n"
            "img { max-width: 100%; height: auto; }\n"
            "</style>\n</head>\n<body>\n" + body + "</body>\n</html>\n")


def _tables(page: pymupdf.Page) -> list:
    try:
        # find_tables (strategy "lines") needs ruled lines: a page without any vector drawing
        # has no table, and skipping it saves about 0.1 s a page (30 s on 300 pages)
        if not page.get_cdrawings():
            return []
        found = page.find_tables()
    except Exception:  # noqa: BLE001: a page MuPDF cannot read as tables keeps its text
        return []
    out = []
    for table in found.tables:
        try:
            # each cell read by MuPDF in its box (Table.extract drops some spaces: « Thévert »)
            rows = [[_norm(page.get_textbox(pymupdf.Rect(c))) if c else "" for c in row.cells]
                    for row in table.rows]
        except Exception:  # noqa: BLE001
            continue
        if rows and len(rows) > 1 and max(len(r) for r in rows) > 1:
            out.append(_Item("table", table.bbox, rows=rows))
    return out


def render(doc: pymupdf.Document, pages: list, fmt: str, images_dir: str = "", title: str = "",
           cancelled: Callable[[], bool] = lambda: False,
           step: Callable[[int, int], None] = lambda done, page: None) -> _Writer | None:
    """The content of the export of ``pages`` (0 based) of ``doc``; None when cancelled."""
    writer = _Writer(fmt, images_dir, title)
    survey = _Survey()
    if fmt != "txt":
        for n in pages:
            if cancelled():
                return None
            survey.add(doc[n].get_text("dict", flags=_TEXT_FLAGS))
        survey.finish()
    for done, n in enumerate(pages):
        if cancelled():
            return None
        step(done, n)
        page = doc[n]
        if fmt == "txt":
            data = page.get_text("dict", flags=_TEXT_FLAGS)
            writer.page_text(n + 1, reading_order(_text_items(data), data.get("width") or page.rect.width))
            continue
        data = page.get_text("dict", flags=_IMAGE_FLAGS)
        items = _text_items(data)
        tables = _tables(page)
        if tables:
            items = [i for i in items if i.kind != "text" or
                     not any(t.bbox.contains(pymupdf.Point((i.bbox.x0 + i.bbox.x1) / 2,
                                                           (i.bbox.y0 + i.bbox.y1) / 2)) for t in tables)]
        items = reading_order(items + tables, data.get("width") or page.rect.width)
        writer.page_rich(n + 1, items, tables, survey)
    return writer


# ---- writing ----------------------------------------------------------------------------------

def _write_text(target: str, text: str) -> None:
    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(text.encode("utf-8"))

    write_atomic(target, write)


def images_folder(target: str) -> str:
    return os.path.splitext(target)[0] + "_images"


def _check_images_folder(folder: str) -> None:
    """A folder of that name is replaced only when it holds images of a former export."""
    if os.path.isfile(folder):
        raise _refuse("export_images_taken", f"is a file: {folder}", status=409, folder=folder)
    if os.path.isdir(folder):
        names = os.listdir(folder)
        if any(not _IMAGE_NAME.match(name) or not os.path.isfile(os.path.join(folder, name))
               for name in names):
            raise _refuse("export_images_taken", f"folder holds other files: {folder}", status=409,
                          folder=folder)


def _write_markdown(target: str, text: str, images: list) -> None:
    if not images:
        _write_text(target, text)
        return
    folder = images_folder(target)
    parent = os.path.dirname(target)
    _check_images_folder(folder)
    fresh = old = None
    placed = False
    try:
        fresh = tempfile.mkdtemp(prefix=".~", dir=parent)
        for name, data in images:
            with open(os.path.join(fresh, name), "wb") as fh:
                fh.write(data)
        if os.path.isdir(folder):
            old = tempfile.mkdtemp(prefix=".~old-", dir=parent)
            os.rmdir(old)
            os.rename(folder, old)
        os.rename(fresh, folder)
        fresh = None
        placed = True
        _write_text(target, text)
    except BaseException as exc:
        if placed:
            shutil.rmtree(folder, ignore_errors=True)
        if old is not None and not os.path.exists(folder):
            with contextlib.suppress(OSError):
                os.rename(old, folder)
                old = None
        if fresh is not None:
            shutil.rmtree(fresh, ignore_errors=True)
        if isinstance(exc, DocumentError) or not isinstance(exc, Exception):
            raise
        raise DocumentError("write_failed", f"write failed: {type(exc).__name__}: {exc}",
                            status=500) from exc
    finally:
        if old is not None and placed and os.path.isdir(old):
            shutil.rmtree(old, ignore_errors=True)


def write(target: str, fmt: str, writer: _Writer) -> dict:
    text = writer.result()
    if fmt == "md":
        _write_markdown(target, text, writer.images)
    else:
        _write_text(target, text)
    out = {"path": target, "format": fmt, "empty_pages": list(writer.empty),
           "images": len(writer.images) if fmt == "md" else 0}
    if fmt == "md" and writer.images:
        out["images_folder"] = images_folder(target)
    return out


# ---- the job ----------------------------------------------------------------------------------

class _Job:
    def __init__(self, target: str, fmt: str, pages: list):
        self.target = target
        self.fmt = fmt
        self.pages = pages
        self.state = "running"  # running, done, cancelled, failed
        self.done = 0
        self.page = pages[0] if pages else None
        self.result: dict | None = None
        self.error: dict | None = None
        self.cancel = threading.Event()
        self.thread: threading.Thread | None = None
        self.started = time.monotonic()

    def describe(self) -> dict:
        out = {"state": self.state, "total": len(self.pages), "done": self.done, "page": self.page,
               "path": self.target, "format": self.fmt}
        if self.result is not None:
            out["result"] = self.result
        if self.error:
            out["error"] = self.error
        return out


_job: _Job | None = None
_job_lock = threading.Lock()


def _run(job: _Job, work: pymupdf.Document, title: str) -> None:
    def step(done: int, page: int) -> None:
        job.done, job.page = done, page

    try:
        writer = render(work, job.pages, job.fmt, os.path.basename(images_folder(job.target)), title,
                        cancelled=job.cancel.is_set, step=step)
        if writer is None or job.cancel.is_set():
            job.state = "cancelled"
            return
        job.done = len(job.pages)
        job.result = write(job.target, job.fmt, writer)
        job.state = "done"
    except DocumentError as exc:
        job.error = {"error": exc.code, "detail": exc.detail, **exc.extra}
        job.state = "failed"
    except Exception as exc:  # noqa: BLE001: any failure leaves no file
        job.error = {"error": "export_failed", "detail": f"{type(exc).__name__}: {exc}"}
        job.state = "failed"
    finally:
        work.close()


def start(path, fmt, pages: Iterable | None = None, overwrite: bool = False,
          confirm_unprotect: bool = False) -> dict:
    """Start the export of ``pages`` (0 based; None: every page) to ``path`` in ``fmt``."""
    global _job
    if not isinstance(fmt, str) or fmt not in FORMATS:
        raise _refuse("export_bad_format", f"format must be one of {sorted(FORMATS)}: {fmt!r}")
    with _job_lock:
        if _job is not None and _job.state == "running":
            raise _refuse("export_busy", "an export is already running", status=409)
        target = check_target(path, FORMATS[fmt], overwrite)
        if fmt == "md":
            _check_images_folder(images_folder(target))
        with document.locked() as doc:
            selected = check_pages(pages, doc.page_count)
            _ask_unprotect(doc, confirm_unprotect)
            work = document.copy_of(doc)
            title = document.info().get("name") or ""
        title = re.sub(r"\.pdf$", "", title, flags=re.IGNORECASE)
        job = _Job(target, fmt, selected)
        job.thread = threading.Thread(target=_run, args=(job, work, title), name="exporter", daemon=True)
        _job = job
        job.thread.start()
        return job.describe()


def progress() -> dict:
    job = _job
    return job.describe() if job is not None else {"state": "none"}


def cancel() -> dict:
    job = _job
    if job is not None and job.state == "running":
        job.cancel.set()
    return progress()


def wait(timeout: float | None = None) -> dict:
    job = _job
    if job is not None and job.thread is not None:
        job.thread.join(timeout)
    return progress()


def export(path, fmt, pages: Iterable | None = None, overwrite: bool = False,
           confirm_unprotect: bool = False) -> dict:
    """``start`` then ``wait``: the export in one call (tests and scripts); refuses as start
    does, and a failure of the job is raised as its ``DocumentError``."""
    start(path, fmt, pages, overwrite, confirm_unprotect)
    out = wait()
    if out["state"] == "failed":
        err = dict(out["error"])
        code, detail = err.pop("error"), err.pop("detail", "")
        raise DocumentError(code, detail, status=500 if code in ("write_failed", "export_failed") else 409,
                            **err)
    return out
