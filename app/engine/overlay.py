"""Step 03: write over a PDF without touching its content: free text, signature image, AcroForm.

Pure functions on an open ``pymupdf.Document`` and page numbers; the routes call
the ``check_*`` functions under ``document.locked()`` and the writers through
``document.apply(name, fn, label)``. No ``Page`` nor widget is kept beyond a call.

Coordinates are PDF points of the UNROTATED page (``Editor.onPageClick``); on a
rotated page the text and the image are inserted with ``rotate=page.rotation``,
so they read straight on the displayed (rotated) page.

Fonts: the three standard fonts of PDF and the TrueType or OpenType files of the
Windows font folder (``.ttc`` collections are left out: PyMuPDF embeds a single
face from a file, and the family of a collection is not reliable). A font of the
Windows folder is embedded under a resource name starting with ``FONT_PREFIX``,
and the ``before_save`` hook registered below subsets only those fonts: the fonts
already embedded in the original file keep every glyph (step 04 rewrites words in
them).
"""

from __future__ import annotations

import base64
import bisect
import datetime
import decimal
import hashlib
import logging
import math
import os
import posixpath
import re
import secrets
import sys
import threading
import unicodedata
import weakref
from collections import OrderedDict
from typing import Any

import pymupdf

from app.engine import document, textedit
from app.engine.document import DocumentError
from app.engine.structure import _readable

log = logging.getLogger(__name__)

FONT_PREFIX = "EPDF"
STANDARD_FONTS = {"helv": "Helvetica", "tiro": "Times", "cour": "Courier"}
MIN_SIZE, MAX_SIZE = 2.0, 144.0
MAX_TEXT = 10000
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_HELD_IMAGES = 4
PREVIEW_MAX = 1200
_COLOR = re.compile(r"\A#[0-9a-fA-F]{6}\Z")  # the whole string: $ would admit a final \n (B21)
_STYLE_WORDS = re.compile(r"(\s+(Regular|Normal|Bold|Italic|Oblique|Book))+$", re.IGNORECASE)

_fonts_lock = threading.Lock()
_fonts_cache: list[dict] | None = None
_images_lock = threading.Lock()
# id -> (open_id of the document it was loaded under, bytes): an id never crosses an opening.
_images: OrderedDict[str, tuple[str, bytes]] = OrderedDict()
_decode_lock = threading.Lock()  # the warnings of MuPDF are one buffer for the process


# ---- fonts -----------------------------------------------------------------

# Step 37: on a Mac, the folder of macOS that holds Arial, Times New Roman, Courier New and the
# other fonts it ships as single files (its .ttc collections are left out, as on Windows).
MAC_FONT_DIR = "/System/Library/Fonts/Supplemental"


def windows_font_dir() -> str:
    """The folder of the fonts offered: that of Windows, or ``MAC_FONT_DIR`` on a Mac."""
    if sys.platform == "darwin":
        return MAC_FONT_DIR
    return os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _scan_fonts() -> list[dict]:
    fonts = []
    for code, name in STANDARD_FONTS.items():
        font = pymupdf.Font(code)
        fonts.append({"id": code, "name": name, "family": name, "standard": True,
                      "bold": False, "italic": False,
                      "ascender": font.ascender, "descender": font.descender, "file": None})
    folder = windows_font_dir()
    try:
        entries = sorted(os.listdir(folder), key=str.lower)
    except OSError:
        entries = []
    seen: dict[str, int] = {}
    found = []
    for entry in entries:
        if not entry.lower().endswith((".ttf", ".otf")):
            continue
        path = os.path.join(folder, entry)
        try:
            font = pymupdf.Font(fontfile=path)
            if not font.has_glyph(ord("A")):
                continue  # symbol font: no letter of the Latin alphabet
        except Exception:
            continue
        name = font.name.strip() or os.path.splitext(entry)[0]
        found.append({"id": "win:" + entry.lower(), "name": name,
                      "family": _STYLE_WORDS.sub("", name) or name, "standard": False,
                      "bold": bool(font.is_bold), "italic": bool(font.is_italic),
                      "ascender": font.ascender, "descender": font.descender, "file": path})
        seen[name] = seen.get(name, 0) + 1
    for item in found:
        if seen[item["name"]] > 1:
            item["name"] = f"{item['name']} ({os.path.basename(item['file'])})"
    found.sort(key=lambda f: f["name"].lower())
    return fonts + found


def list_fonts() -> list[dict]:
    """Fonts offered to the page, scanned once per process (the folder holds hundreds)."""
    global _fonts_cache
    with _fonts_lock:
        if _fonts_cache is None:
            _fonts_cache = _scan_fonts()
        return _fonts_cache


def font_by_id(font_id: Any) -> dict:
    """The font of the list named by ``font_id``; never a path given by the caller."""
    if isinstance(font_id, str):
        for font in list_fonts():
            if font["id"] == font_id:
                return font
    raise DocumentError("unknown_font", f"unknown font: {font_id!r}")


_SUBSET_TAG = re.compile(r"^[A-Z]{6}\+")


def _resource_name(font: dict, page: pymupdf.Page) -> str:
    """The resource name under which ``page`` gets the whole font file.

    ``insert_text`` reuses a font the page already names so. A font embedded in
    this session is whole (the subset is made on the copy that is saved) and is
    reused; a font of that name read from the file is a subset (its base font
    carries the tag ``ABCDEF+``) that lacks the new letters: another name is taken.
    """
    base = FONT_PREFIX + hashlib.sha1(os.path.basename(font["file"]).lower().encode()).hexdigest()[:10]
    held = {f[4]: f[3] for f in page.get_fonts()}
    name, n = base, 0
    while name in held and _SUBSET_TAG.match(held[name]):
        n += 1
        name = f"{base}{n}"
    return name


def unsupported_chars(text: str, font: dict) -> str:
    """Characters of ``text`` (newlines aside) that ``font`` cannot write, in order, once each."""
    bad: list[str] = []
    probe = None if font["standard"] else pymupdf.Font(fontfile=font["file"])
    for ch in text:
        if ch == "\n" or ch in bad:
            continue
        code = ord(ch)
        if font["standard"]:
            # The standard fonts are written in the Latin encoding of PyMuPDF:
            # printable ASCII and Latin-1 letters and signs, the no-break space (25/B91),
            # nothing else.
            ok = 0x20 <= code <= 0x7E or (0xA0 <= code <= 0xFF and code != 0xAD)
        else:
            ok = code >= 0x20 and code != 0x7F and probe.has_glyph(code) != 0
        if not ok:
            bad.append(ch)
    return "".join(bad)


# ---- shared checks -----------------------------------------------------------

def _number(value: Any, what: str) -> float:
    try:
        # JSON integers have no bound: float() of one past 1e308 raises OverflowError.
        number = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
    except OverflowError:
        number = None
    if number is None or not math.isfinite(number):
        raise DocumentError("invalid_input", f"{what} must be a finite number")
    return number


def _page_no(doc: pymupdf.Document, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DocumentError("invalid_input", "page must be an integer")
    if not 0 <= value < doc.page_count:
        raise DocumentError("no_such_page", f"no page {value}", status=404)
    return value


def _unrotated_rect(page: pymupdf.Page) -> pymupdf.Rect:
    return pymupdf.Rect(page.rect) * page.derotation_matrix


def _color(value: Any) -> tuple[float, float, float]:
    if not isinstance(value, str) or not _COLOR.match(value):
        raise DocumentError("bad_color", f"color must be #rrggbb: {value!r}")
    return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))


# ---- free text ----------------------------------------------------------------

def check_text(doc: pymupdf.Document, page: Any, x: Any, y: Any, text: Any, font: Any,
               size: Any, color: Any) -> dict:
    """Validate a text insertion; return the normalized arguments of ``insert_text``."""
    page_no = _page_no(doc, page)
    x, y = _number(x, "x"), _number(y, "y")
    if not isinstance(text, str):
        raise DocumentError("invalid_input", "text must be a string")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        raise DocumentError("empty_text", "the text is empty")
    if len(text) > MAX_TEXT:
        raise DocumentError("text_too_long", f"the text exceeds {MAX_TEXT} characters")
    # an invisible mark (bidi mark, zero width, any format character) is refused as « Corriger
    # le texte » refuses it, newlines aside, and before right to left: U+200F has the bidi class
    # R but no visible letter (B80)
    for c in text:
        if c != "\n" and unicodedata.category(c) in textedit._REFUSED_CATEGORIES:
            # the page names the character by its code (B90)
            raise DocumentError("textedit_control_char", f"refused character U+{ord(c):04X}",
                                char=f"{ord(c):04X}")
    if textedit.right_to_left(text):
        # laid left to right and unshaped, it would read backwards (rule of B29, B73)
        raise DocumentError("right_to_left", "a right-to-left text cannot be written")
    chosen = font_by_id(font)
    size = _number(size, "size")
    if not MIN_SIZE <= size <= MAX_SIZE:
        raise DocumentError("size_out_of_range", f"size must be within {MIN_SIZE} and {MAX_SIZE}")
    rgb = _color(color)
    area = _unrotated_rect(doc[page_no])
    if not (area.x0 - 0.5 <= x <= area.x1 + 0.5 and area.y0 - 0.5 <= y <= area.y1 + 0.5):
        raise DocumentError("out_of_page", "the position is outside the page")
    if chosen["standard"]:
        # the thin no-break space of a French text pasted (before « ! ») as the plain one
        text = text.replace("\u202f", "\xa0")
    bad = unsupported_chars(text, chosen)
    if bad:
        raise DocumentError("unsupported_chars", f"the font cannot write: {bad!r}",
                            chars=bad, font=chosen["name"])
    return {"page": page_no, "x": x, "y": y, "text": text, "font": chosen["id"],
            "size": size, "color": rgb}


def insert_text(doc: pymupdf.Document, page: int, x: float, y: float, text: str, font: str,
                size: float, color: tuple[float, float, float]) -> None:
    """Write ``text`` so that the top left corner of its first line is at (x, y).

    (x, y) is a point of the unrotated page; it is the top left corner of the
    block as displayed, so the baseline is found below it in the displayed space.
    """
    chosen = font_by_id(font)
    pg = doc[page]
    shown = pymupdf.Point(x, y) * pg.rotation_matrix
    origin = (shown + (0, chosen["ascender"] * size)) * pg.derotation_matrix
    options: dict[str, Any] = {"fontsize": size, "color": color, "rotate": pg.rotation}
    if chosen["standard"]:
        options["fontname"] = chosen["id"]
    else:
        options.update(fontname=_resource_name(chosen, pg), fontfile=chosen["file"])
    pg.insert_text(origin, text, **options)


# ---- signature image ----------------------------------------------------------

def _sniff(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    return None


_JPEG_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _declared_size(data: bytes, kind: str) -> tuple[int, int]:
    """Width and height written in the header of the image, read without decoding it."""
    if kind == "png":
        if len(data) < 24 or data[12:16] != b"IHDR":
            raise ValueError("no IHDR chunk")
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise ValueError("bad JPEG marker")
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if marker in _JPEG_SOF and i + 9 <= len(data):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + length
    raise ValueError("no JPEG frame header")


_PROBE = bytes((37 * i + 11) % 255 for i in range(64))  # never 0xFF: never read as a marker


_SCAN_END = re.compile(rb"\xff[^\x00\xff\xd0-\xd7]")  # a marker other than RSTn, not a stuffed byte


def _probed_jpeg(data: bytes) -> bytes:
    """``data`` with probe bytes put at the end of the coded data of every scan.

    A scan cut short and closed by a marker is padded by the decoder with zero
    bits, without any warning: the probe bytes are then decoded as image data
    and change the pixels. After a complete scan the decoder skips them, so a
    whole image (or a progressive one stopped after a complete scan) decodes
    the same.
    """
    parts, last, i = [], 0, 2
    while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] != 0xD9:
        marker = data[i + 1]
        if marker == 0xFF or marker == 0x01 or 0xD0 <= marker <= 0xD7:
            i += 1 if marker == 0xFF else 2
            continue
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xDA:  # start of scan: its coded data ends at the next marker other than RSTn
            start = i
            end = _SCAN_END.search(data, i)  # searched in C: a second per photo before (25/B87)
            i = end.start() if end else max(i, len(data) - 1)
            # fill bytes 0xFF may precede that marker (ITU T.81, B.1.1.2): the probe goes before them
            while i > start and data[i - 1] == 0xFF:
                i -= 1
            parts += [data[last:i], _PROBE]
            last = i
    return b"".join(parts) + data[last:]


def load_image(data: bytes) -> dict:
    """Check that ``data`` is a readable PNG or JPEG and hold it for one insertion.

    The size declared in the header is bounded before any decoding (a few
    kilobytes can declare billions of pixels), and the image must then decode
    whole: MuPDF pads a truncated or damaged image in silence and only says so
    in its warnings.
    """
    if len(data) > MAX_IMAGE_BYTES:
        raise DocumentError("image_too_large", f"the image exceeds {MAX_IMAGE_BYTES} bytes")
    kind = _sniff(data)
    if kind is None:
        raise DocumentError("not_image", "not a PNG or JPEG image")
    try:
        width, height = _declared_size(data, kind)
    except ValueError as exc:
        raise DocumentError("not_image", f"not a readable image: {exc}") from None
    if width * height > MAX_IMAGE_PIXELS:
        raise DocumentError("image_too_many_pixels",
                            f"the image declares {width} x {height} pixels, over {MAX_IMAGE_PIXELS}")
    try:
        with _decode_lock:
            pymupdf.TOOLS.mupdf_warnings(reset=True)
            pix = pymupdf.Pixmap(data)
            warnings = pymupdf.TOOLS.mupdf_warnings(reset=True)
        if warnings:
            raise ValueError(warnings.splitlines()[0])
        if pix.width < 1 or pix.height < 1:
            raise ValueError("empty image")
        if kind == "jpeg":
            with _decode_lock:
                probed = pymupdf.Pixmap(_probed_jpeg(data))
                pymupdf.TOOLS.mupdf_warnings(reset=True)
            if probed.digest != pix.digest:
                raise ValueError("a scan of the JPEG stops before its end")
        width, height = pix.width, pix.height
        if pix.colorspace is not None and pix.colorspace.n not in (1, 3):
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        while max(pix.width, pix.height) > PREVIEW_MAX:
            pix.shrink(1)
        preview = pix.tobytes("png")
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError("not_image", f"not a readable image: {exc}") from None
    image_id = secrets.token_hex(8)
    with _images_lock:
        _images[image_id] = (open_id(None), data)
        while len(_images) > MAX_HELD_IMAGES:
            _images.popitem(last=False)
    return {"id": image_id, "width": width, "height": height,
            "preview": "data:image/png;base64," + base64.b64encode(preview).decode("ascii")}


# The long form of a path: \\?\C:\... names C:\..., \\?\UNC\srv\share\... names \\srv\share\...
_LONG_DRIVE = re.compile(r"^\\\\\?\\(?=[A-Za-z]:\\)")
_LONG_UNC = "\\\\?\\UNC\\"
# A UNC path to a file: \\server\share\name, with a server and a share.
_UNC = re.compile(r"^\\\\[^\\?.][^\\]*\\[^\\]+\\.")


def checked_path(path: str) -> str:
    """The absolute path of a file chosen by the user, on this PC or on the network.

    Decision of the human of 2026-11-21: a PDF on a NAS or a shared folder opens
    where it is. A path on a drive letter (local or mapped to a share) and a UNC
    path (``\\\\server\\share\\...``) are both accepted; Windows reaches the share
    with the session of the user, as the Explorer does. The long forms ``\\\\?\\C:\\``
    and ``\\\\?\\UNC\\`` are read as their short spelling. Only the device namespace
    stays refused (``\\\\.\\``, ``\\??\\``, any other ``\\\\?\\`` form): it names
    devices and pipes, not files.

    On a Mac (step 37), a path is absolute when it starts with ``/``; a share mounted by
    the Finder is a folder of ``/Volumes`` and is read as any local path. Only ``/dev``
    stays refused, the devices of macOS.
    """
    if sys.platform != "win32":
        return _checked_posix(path)
    text = path.replace("/", "\\")
    if text.startswith(_LONG_UNC):
        text = "\\\\" + text[len(_LONG_UNC):]
    else:
        text = _LONG_DRIVE.sub("", text)
    if text.startswith("\\\\"):
        if not _UNC.match(text):
            raise DocumentError("invalid_input", f"not a path to a file: {path}")
        return os.path.normpath(text)
    if not re.match(r"^[A-Za-z]:\\", text):
        raise DocumentError("invalid_input", "path must be absolute, on a drive letter or a share")
    return os.path.normpath(text)


def _checked_posix(path: str) -> str:
    """``checked_path`` on macOS: an absolute path without a zero byte, never a device of ``/dev``
    (a ``..`` is resolved first, as ``os.path.normpath`` does on Windows, so it cannot reach it)."""
    if "\x00" in path:
        raise DocumentError("invalid_input", "path holds a zero byte")
    if not path.startswith("/"):
        raise DocumentError("invalid_input", "path must be absolute")
    norm = posixpath.normpath(path)
    if norm.startswith("//"):  # POSIX keeps two leading slashes: one is enough
        norm = "/" + norm.lstrip("/")
    # the disk of a Mac ignores the case by default: /DEV is /dev (B12); a link leads there too, as
    # /Volumes/Macintosh HD, the link of macOS to its startup disk, or a link of the user (B18)
    try:
        real = posixpath.realpath(norm)
    except (OSError, ValueError):
        real = norm
    for seen in (norm, real):
        low = seen.lower()
        if low == "/dev" or low.startswith("/dev/"):
            raise DocumentError("invalid_input", f"not a path to a file: {path}")
    return norm


def checked_source(path: str) -> str:
    """``checked_path`` for a file opened or read by path (open, insert, merge, images
    to PDF), where a relative path is allowed: a path that starts with a separator is
    read as given, since ``os.path.abspath`` would spell a UNC or device path as one on
    the current drive (B83 of step 25)."""
    if sys.platform != "win32":
        return checked_path(path if path.startswith("/") else os.path.abspath(path))
    if path.replace("/", "\\").startswith("\\"):
        return checked_path(path)
    return checked_path(os.path.abspath(path))


def load_image_path(path: Any) -> dict:
    """Read a PNG or JPEG file chosen in the native dialog (content checked, size bounded)."""
    if not isinstance(path, str) or not path or "\x00" in path:
        raise DocumentError("invalid_input", "path must be a string")
    path = checked_path(path)
    if not os.path.isfile(path):
        raise DocumentError("file_not_found", f"no such file: {path}", status=404)
    try:
        if os.path.getsize(path) > MAX_IMAGE_BYTES:
            raise DocumentError("image_too_large", f"the image exceeds {MAX_IMAGE_BYTES} bytes")
        with open(path, "rb") as fh:
            head = fh.read(8)
            if _sniff(head) is None:
                raise DocumentError("not_image", "not a PNG or JPEG image")
            data = head + fh.read(MAX_IMAGE_BYTES + 1 - len(head))
    except DocumentError:
        raise
    except OSError as exc:
        raise DocumentError("file_unreadable", f"cannot read {path}: {exc}", status=409) from None
    return load_image(data)


def held_image(image_id: Any) -> bytes:
    with _images_lock:
        held = _images.get(image_id) if isinstance(image_id, str) else None
    data = held[1] if held and held[0] == open_id(None) else None
    if data is None:
        raise DocumentError("unknown_image", "no image is loaded under this id")
    return data


def _image_rect(doc: pymupdf.Document, page_no: int, rect: Any) -> pymupdf.Rect:
    """The rectangle of an image or a drawing: x0 <= x1 and y0 <= y1 as the page sends
    it (an inverted one is refused, never turned round, B22), at least 1 point, on the page."""
    if not isinstance(rect, (list, tuple)) or len(rect) != 4:
        raise DocumentError("invalid_input", "rect must be [x0, y0, x1, y1]")
    r = pymupdf.Rect(*(_number(v, "rect") for v in rect))
    if r.x0 > r.x1 or r.y0 > r.y1:
        raise DocumentError("invalid_input", "the image rectangle is inverted")
    if r.width < 1 or r.height < 1:
        raise DocumentError("invalid_input", "the image rectangle is empty")
    area = _unrotated_rect(doc[page_no])
    if not pymupdf.Rect(area.x0 - 0.5, area.y0 - 0.5, area.x1 + 0.5, area.y1 + 0.5).contains(r):
        raise DocumentError("out_of_page", "the image rectangle is outside the page")
    return r


def check_image(doc: pymupdf.Document, page: Any, rect: Any, image: Any) -> dict:
    page_no = _page_no(doc, page)
    r = _image_rect(doc, page_no, rect)
    held_image(image)
    return {"page": page_no, "rect": (r.x0, r.y0, r.x1, r.y1), "image": image}


def insert_image(doc: pymupdf.Document, page: int, rect: tuple, image: str) -> None:
    """Place the held image exactly in ``rect`` (unrotated page), straight on screen."""
    pg = doc[page]
    pg.insert_image(pymupdf.Rect(rect), stream=held_image(image), rotate=pg.rotation,
                    keep_proportion=False)


def release_image(image_id: Any) -> None:
    with _images_lock:
        if isinstance(image_id, str):
            _images.pop(image_id, None)


# ---- step 08: drawn and typed signatures ----------------------------------------

# Handwriting families known to Windows and Office; only those whose file is in
# the Windows font folder are offered (one face per family, the upright regular
# one when there are several).
HANDWRITING_FAMILIES = ("Segoe Script", "Segoe Print", "Ink Free", "Lucida Handwriting",
                        "Freestyle Script", "Bradley Hand ITC", "Kristen ITC", "Mistral",
                        "French Script MT", "Gabriola")
MAX_NAME = 120
MAX_DRAWING_BYTES = 4 * 1024 * 1024
_DATA_URL = "data:image/png;base64,"


def handwriting_fonts() -> list[dict]:
    """The handwriting fonts of ``HANDWRITING_FAMILIES`` whose file exists, in that order."""
    by_family: dict[str, dict] = {}
    for font in list_fonts():
        if font["standard"] or not font["file"] or not os.path.isfile(font["file"]):
            continue
        family = font["family"].lower()
        held = by_family.get(family)
        if held is None or (held["bold"] and not font["bold"]):
            by_family[family] = font
    return [by_family[f.lower()] for f in HANDWRITING_FAMILIES if f.lower() in by_family]


def check_signature_text(doc: pymupdf.Document, page: Any, x: Any, y: Any, text: Any, font: Any,
                         size: Any, color: Any) -> dict:
    """Validate a typed signature: one line, a handwriting font of the list, then as free text."""
    if not isinstance(font, str) or font not in [f["id"] for f in handwriting_fonts()]:
        raise DocumentError("unknown_font", f"not a handwriting font of the list: {font!r}")
    if not isinstance(text, str):
        raise DocumentError("invalid_input", "text must be a string")
    text = text.strip()
    if not text:
        raise DocumentError("empty_name", "the name is empty")
    if len(text) > MAX_NAME:
        raise DocumentError("name_too_long", f"the name exceeds {MAX_NAME} characters")
    if any(ch in "\r\n\t" for ch in text):
        raise DocumentError("invalid_input", "the name is one line")
    return check_text(doc, page, x, y, text, font, size, color)


def load_drawing(data_url: Any) -> bytes:
    """The PNG drawn by the page, sent as a data URL: PNG only, bounded, with transparency."""
    if not isinstance(data_url, str):
        raise DocumentError("invalid_input", "png must be a string")
    if not data_url.startswith(_DATA_URL):
        raise DocumentError("not_png", "the drawing must be a PNG image")
    if len(data_url) > len(_DATA_URL) + (MAX_DRAWING_BYTES * 4) // 3 + 4:
        raise DocumentError("image_too_large", f"the drawing exceeds {MAX_DRAWING_BYTES} bytes")
    try:
        data = base64.b64decode(data_url[len(_DATA_URL):], validate=True)
    except (ValueError, TypeError):
        raise DocumentError("not_png", "the drawing is not valid base64") from None
    if _sniff(data) != "png":
        raise DocumentError("not_png", "the drawing must be a PNG image")
    if len(data) > MAX_DRAWING_BYTES:
        raise DocumentError("image_too_large", f"the drawing exceeds {MAX_DRAWING_BYTES} bytes")
    release_image(load_image(data)["id"])  # header size bounded, whole decoding checked
    with _decode_lock:
        pix = pymupdf.Pixmap(data)
    # an alpha channel opaque everywhere has no transparent background either (B54)
    if not pix.alpha or pix.samples[pix.n - 1::pix.n].count(255) == pix.width * pix.height:
        raise DocumentError("not_transparent", "the drawing has no transparent background")
    return data


def check_drawing(doc: pymupdf.Document, page: Any, rect: Any, png: Any) -> dict:
    """Validate a drawn signature; return the arguments of ``insert_drawing``."""
    page_no = _page_no(doc, page)
    r = _image_rect(doc, page_no, rect)
    data = load_drawing(png)
    return {"page": page_no, "rect": (r.x0, r.y0, r.x1, r.y1), "data": data}


def insert_drawing(doc: pymupdf.Document, page: int, rect: tuple, data: bytes) -> None:
    """Place the drawn PNG exactly in ``rect`` (unrotated page); its alpha becomes an /SMask."""
    pg = doc[page]
    pg.insert_image(pymupdf.Rect(rect), stream=data, rotate=pg.rotation, keep_proportion=False)


# ---- AcroForm -----------------------------------------------------------------

_KINDS = {
    pymupdf.PDF_WIDGET_TYPE_TEXT: "text",
    pymupdf.PDF_WIDGET_TYPE_CHECKBOX: "checkbox",
    pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON: "radio",
    pymupdf.PDF_WIDGET_TYPE_COMBOBOX: "combobox",
    pymupdf.PDF_WIDGET_TYPE_LISTBOX: "listbox",
}


def has_xfa(doc: pymupdf.Document) -> bool:
    """Whether the AcroForm dictionary of the catalog carries an XFA key."""
    kind, value = doc.xref_get_key(doc.pdf_catalog(), "AcroForm")
    if kind == "xref":
        kind, _ = doc.xref_get_key(int(value.split()[0]), "XFA")
    elif kind == "dict":
        kind, _ = doc.xref_get_key(doc.pdf_catalog(), "AcroForm/XFA")
    else:
        return False
    return kind != "null"


def _options(widget: pymupdf.Widget) -> list[dict]:
    options = []
    for item in widget.choice_values or []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            options.append({"value": str(item[0]), "label": str(item[1])})
        else:
            options.append({"value": str(item), "label": str(item)})
    return options


# ---- step 08: the form filled on the page ----------------------------------------

_mu = pymupdf.mupdf
_V = _mu.pdf_new_name("V")
_I = _mu.pdf_new_name("I")
_T = _mu.pdf_new_name("T")
_PARENT = _mu.pdf_new_name("Parent")
MAX_CHOICES = 500


_NAME_ESCAPE = re.compile(r"(?:#[0-9A-Fa-f]{2})+")


def _decode_name(name: str) -> str:
    """The text of a PDF name whose bytes are written #XX (UTF-8, else Latin-1)."""
    def one(match: re.Match) -> str:
        data = bytes.fromhex(match.group(0).replace("#", ""))
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("latin-1")
    return _NAME_ESCAPE.sub(one, name)


def _choice_values(widget: pymupdf.Widget) -> list[str]:
    """Every value of a choice field: /V is a string, or an array of strings for a
    multiple choice list (``widget.field_value`` reads nothing then)."""
    obj = _mu.pdf_annot_obj(widget._annot.this)
    value = _mu.pdf_dict_get_inheritable(obj, _V)
    if _mu.pdf_is_array(value):
        items = [_mu.pdf_array_get(value, i) for i in range(_mu.pdf_array_len(value))]
        return [_mu.pdf_to_text_string(v) for v in items if _mu.pdf_is_string(v)]
    if _mu.pdf_is_string(value):
        return [_mu.pdf_to_text_string(value)]
    return []


def _field_dict(widget: pymupdf.Widget):
    """The field dictionary of a widget (see ``_field_of``)."""
    return _field_of(_mu.pdf_annot_obj(widget._annot.this))


def _named(obj) -> bool:
    """Whether ``obj`` carries a partial field name: a /T that is a non empty string."""
    title = _mu.pdf_dict_get(obj, _T)
    return bool(_mu.pdf_is_string(title) and _mu.pdf_to_text_string(title))


def _field_of(obj):
    """The field of the widget object ``obj``: the first object of its /Parent chain,
    itself included, that carries a non empty /T (an empty one adds nothing to the
    full name). When none does, the top of the chain: the anonymous parent whose
    kids are one field (point 22 of step 08), ``obj`` itself without /Parent. Two
    widgets are one field when they have one field object (B85, B94, B95 of step
    25). A chain that loops, or is deeper than 32, leaves ``obj`` a field alone (B62)."""
    node, seen = obj, set()
    for _ in range(32):
        if _named(node):
            return node
        seen.add(_mu.pdf_to_num(node))
        parent = _mu.pdf_dict_get(node, _PARENT)
        if not _mu.pdf_is_dict(parent):
            return node
        if _mu.pdf_to_num(parent) in seen - {0}:
            return obj
        node = parent
    return obj


def _write_choices(widget: pymupdf.Widget, values: list[str]) -> None:
    """Write the values of a multiple choice list: /V an array of text strings, /I the indexes."""
    field = _field_dict(widget)
    pdfdoc = _mu.pdf_get_bound_document(field)
    options = [o["value"] for o in _options(widget)]
    array = _mu.pdf_new_array(pdfdoc, max(len(values), 1))
    indexes = _mu.pdf_new_array(pdfdoc, max(len(values), 1))
    for value in values:
        _mu.pdf_array_push(array, _mu.pdf_new_text_string(value))
    for i in sorted(options.index(v) for v in values):
        _mu.pdf_array_push(indexes, _mu.pdf_new_int(i))
    _mu.pdf_dict_put(field, _V, array)
    _mu.pdf_dict_put(field, _I, indexes)


LIST_FONT_SIZE = 12.0
LIST_LINE = LIST_FONT_SIZE * 1.116  # the line step MuPDF uses for a list box


def _pdf_string(text: str) -> bytes:
    """A literal string for the Helvetica of the appearance (WinAnsi; other characters as ?)."""
    data = text.encode("cp1252", errors="replace")
    return b"(" + data.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)") + b")"


def _mark_list_selection(doc: pymupdf.Document, widget: pymupdf.Widget, values: list[str]) -> None:
    """Write the appearance of a list box: every option, the chosen ones on a light blue band.

    MuPDF writes an empty appearance for a list box once it has a value, so the
    page would show nothing. The stream is written here, in the font resource
    /Helv that MuPDF put in the appearance; a list box without it is left as is.
    """
    kind, ap = doc.xref_get_key(widget.xref, "AP/N")
    if kind != "xref":
        return
    ap_xref = int(ap.split()[0])
    if doc.xref_get_key(ap_xref, "Resources/Font/Helv")[0] == "null":
        return
    height, width = widget.rect.height, widget.rect.width
    options = _options(widget)
    out = [b"/Tx BMC", b"q", b"0 0 %.3f %.3f re W n" % (width, height)]
    bands = [b"0 %.3f %.3f %.3f re f" % (height - LIST_LINE * (i + 1) - LIST_LINE * 0.25, width, LIST_LINE)
             for i, o in enumerate(options) if o["value"] in values]
    if bands:
        out += [b"0.6 0.75 0.95 rg"] + bands
    out += [b"BT", b"0 0 0 rg", b"/Helv %.1f Tf" % LIST_FONT_SIZE, b"2 %.3f Td" % height]
    for o in options:
        out += [b"0 %.3f Td" % -LIST_LINE, _pdf_string(o["label"]) + b" Tj"]
    out += [b"ET", b"Q", b"EMC"]
    doc.update_stream(ap_xref, b"\n".join(out) + b"\n")


def _tab_order(doc: pymupdf.Document, page: pymupdf.Page, entries: list[dict]) -> None:
    """Number the fields of one page in their order of tabulation (key ``tab``).

    /Tabs /R: rows, top to bottom then left to right; /C: columns, left to right
    then top to bottom; any other value, or none: the order of the annotations
    of the page, as viewers do. Rows and columns are those of the displayed page.
    """
    kind, tabs = doc.xref_get_key(page.xref, "Tabs")
    order = list(range(len(entries)))
    if kind == "name" and tabs in ("/R", "/C"):
        m = page.rotation_matrix

        def shown(i: int) -> tuple:
            r = pymupdf.Rect(entries[i]["rect"]) * m
            return (round(r.y0), round(r.x0)) if tabs == "/R" else (round(r.x0), round(r.y0))
        order.sort(key=shown)
    for n, i in enumerate(order):
        entries[i]["tab"] = n


_AS = _mu.pdf_new_name("AS")
_KIDS = _mu.pdf_new_name("Kids")
_OFF = _mu.pdf_new_name("Off")


def _name_bytes(name) -> bytes:
    """The bytes of a PDF name object (SWIG hands them as UTF-8 with surrogate escapes)."""
    return _mu.pdf_to_name(name).encode("utf-8", "surrogateescape")


def _name_text(name) -> str:
    """The text of a PDF name object: its bytes in UTF-8, else Latin-1."""
    data = _name_bytes(name)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _state_text(obj) -> str | None:
    """The text of a state value: /V or /AS, a name, or a string as some writers put it."""
    if _mu.pdf_is_name(obj):
        return _name_text(obj)
    if _mu.pdf_is_string(obj):
        return _mu.pdf_to_text_string(obj)
    return None


def _on_states(obj) -> list:
    """The name objects of the states other than Off of the normal appearance of one widget.

    The objects themselves are kept, so that a state is written back byte for
    byte whatever its bytes (Latin-1, #20, #2F, control characters...). A widget
    without /AP, without /N, or whose /N is a stream or has only Off has none.
    """
    ap = _mu.pdf_dict_getp(obj, "AP/N")
    if not _mu.pdf_is_dict(ap) or _mu.pdf_is_stream(ap):
        return []
    keys = [_mu.pdf_dict_get_key(ap, i) for i in range(_mu.pdf_dict_len(ap))]
    return [k for k in keys if _mu.pdf_is_name(k) and not _mu.pdf_name_eq(k, _OFF)]


def _describe_safely(widget: pymupdf.Widget, page_no: int) -> dict | None:
    """One malformed widget is left out of the list, never the whole form."""
    try:
        return _describe(widget, page_no)
    except Exception as exc:  # noqa: BLE001  any PyMuPDF failure on a broken widget
        # a planned gap, not a failure: one line, no traceback (B62 of step 25)
        log.warning("form widget %s on page %s left out: %s: %s", widget.xref, page_no,
                    type(exc).__name__, exc)
        return None


def _describe(widget: pymupdf.Widget, page_no: int) -> dict | None:
    kind = _KINDS.get(widget.field_type)
    if kind is None:
        return None
    flags = widget.field_flags or 0
    r = widget.rect  # points of the unrotated page, the space of Editor.onPageClick
    entry = {"page": page_no, "xref": widget.xref, "name": widget.field_name or "",
             "kind": kind,
             "readonly": bool(flags & pymupdf.PDF_FIELD_IS_READ_ONLY),
             "rect": [r.x0, r.y0, r.x1, r.y1]}
    if kind in ("checkbox", "radio"):
        # Read from the PDF objects, not Widget.on_state(): it fails on a widget
        # without /AP/N, and its text of a name cannot be written back.
        obj = _mu.pdf_annot_obj(widget._annot.this)
        on = _on_states(obj)
        entry["on_state"] = _name_text(on[0]) if on else "Yes"
        if not on:
            # Nothing to show ticked: the box is shown inert and a write refused.
            entry["readonly"] = True
            entry["no_appearance"] = True
        current = _mu.pdf_dict_get_inheritable(obj, _V)
        if not current.m_internal:
            # No value written: the widget's own /AS tells what the page shows.
            current = _mu.pdf_dict_get(obj, _AS)
        current = _state_text(current)
        entry["value"] = bool(on) and current == entry["on_state"]
        if entry["value"] and kind == "radio" and not flags & _BTN_IN_UNISON:
            # /V names a state, not a button: of two buttons of that state, the one
            # shown on is the one chosen (B58)
            shown = _mu.pdf_dict_get(obj, _AS)
            entry["value"] = not _mu.pdf_is_name(shown) or _state_text(shown) == entry["on_state"]
        return entry
    value = widget.field_value
    if kind == "text":
        entry["value"] = "" if value is None else str(value)
        entry["multiline"] = bool(flags & pymupdf.PDF_TX_FIELD_IS_MULTILINE)
        entry["maxlen"] = int(widget.text_maxlen or 0)
        fmt = shown_format(widget_format(_mu.pdf_annot_obj(widget._annot.this)))
        if fmt is not None:
            entry["format"] = fmt  # applied by check_field (step 30)
    else:
        values = _choice_values(widget)
        entry["value"] = values[0] if values else ""
        entry["values"] = values
        entry["options"] = _options(widget)
        entry["editable"] = kind == "combobox" and bool(flags & pymupdf.PDF_CH_FIELD_IS_EDIT)
        entry["multiselect"] = kind == "listbox" and bool(flags & pymupdf.PDF_CH_FIELD_IS_MULTI_SELECT)
    return entry


def _widgets(page: pymupdf.Page):
    """The widgets of ``page`` in order, each reached from the one before: ``Page.widgets``
    looks every widget up from the first one, a cost of widgets x widgets per page (B68).

    Built as ``Page.first_widget`` and ``Widget.next`` build them, so that a widget
    PyMuPDF cannot read (a /Parent that loops, B62 of step 25) is left out alone:
    with ``next``, the widgets after it were lost and the whole form failed."""
    pdf_page = page._pdf_page(required=False)
    annot = _mu.pdf_first_widget(pdf_page) if pdf_page.m_internal else None
    while annot is not None and annot.m_internal:
        held = pymupdf.Annot(annot)
        held.thisown = True
        held.parent = weakref.proxy(page)
        page._annot_refs[id(held)] = held
        widget = pymupdf.Widget()
        try:
            pymupdf.TOOLS._fill_widget(held, widget)
        except Exception as exc:  # noqa: BLE001  any PyMuPDF failure on a broken widget
            log.warning("form widget %s on page %s left out: %s: %s", held.xref, page.number,
                        type(exc).__name__, exc)
        else:
            yield widget
        annot = _mu.pdf_next_widget(annot)


def list_fields(doc: pymupdf.Document) -> dict:
    fields = []
    for page_no in range(doc.page_count):
        page = doc[page_no]
        entries = [e for e in (_describe_safely(w, page_no) for w in _widgets(page)) if e is not None]
        _tab_order(doc, page, entries)
        fields.extend(entries)
    # a name, value or option may hold half a UTF-16 character: no JSON reply encodes it (B53)
    return _readable({"xfa": has_xfa(doc), "fields": fields})


_OTHER_KINDS = {
    pymupdf.PDF_WIDGET_TYPE_SIGNATURE: "signature",
    pymupdf.PDF_WIDGET_TYPE_BUTTON: "button",
}


_HANDWRITING_KEYS = tuple(f.replace(" ", "").lower() for f in HANDWRITING_FAMILIES)


_GRID_CELLS = 256  # most cells per axis of the grid of a page's boxes
_GRID_SPREAD = 4  # most cells per axis of an indexed box; a larger box is kept apart
_GRID_DEPTH = 16  # most grids of boxes kept apart, each over the larger boxes of the one before


def _touch(a: tuple, b: tuple) -> bool:
    """Two boxes (x0, y0, x1, y1) share some area."""
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _index(boxes: list, depth: int = 0) -> tuple:
    """The boxes (x0, y0, x1, y1, ...) of a page indexed once per page (B71) on a grid of
    about one cell per box: each box sits in the band of the grid row where it starts, sorted
    by its start on x; a box larger than ``_GRID_SPREAD`` cells on an axis is kept apart, so
    no single box widens the search of a field (``_near``) to the rest of the page. The boxes
    kept apart are indexed the same way on their own grid, while that keeps fewer apart (and
    for at most ``_GRID_DEPTH`` grids)."""
    # a nan coordinate touches nothing; an infinite one is kept apart, out of the grid
    large = [b for b in boxes if not all(math.isfinite(v) for v in b[:4]) and all(v == v for v in b[:4])]
    norm = [(min(b[0], b[2]), min(b[1], b[3]), abs(b[2] - b[0]), abs(b[3] - b[1]), b) for b in boxes
            if all(math.isfinite(v) for v in b[:4])]
    if not norm:
        return None, (0.0, 1.0, 1, 0.0), [], {}, large
    x0, y0 = min(c[0] for c in norm), min(c[1] for c in norm)
    x1, y1 = max(c[0] + c[2] for c in norm), max(c[1] + c[3] for c in norm)
    n = max(1, min(_GRID_CELLS, math.isqrt(len(norm))))
    cw, ch = (x1 - x0) / n or 1.0, (y1 - y0) / n or 1.0
    bands: dict = {}  # row -> [(start on x, box)]
    height = 0.0
    for bx, by, w, h, b in norm:
        if not (w <= _GRID_SPREAD * cw and h <= _GRID_SPREAD * ch):
            large.append(b)
            continue
        height = max(height, h)
        bands.setdefault(_cell((by - y0) / ch, n), []).append((bx, b))
    for j, band in bands.items():
        band.sort(key=lambda e: e[0])
        bands[j] = ([e[0] for e in band], [e[1] for e in band], max(abs(e[1][2] - e[1][0]) for e in band))
    apart = _index(large, depth + 1) if large and len(large) < len(boxes) and depth < _GRID_DEPTH else large
    return (x0, y0, x1, y1), (y0, ch, n, height), sorted(bands), bands, apart


def _cell(v: float, n: int) -> int:
    """The row of a grid of ``n`` rows at ``v`` rows from its top: monotone, clamped (nan too)."""
    return 0 if not v >= 0 else n - 1 if v >= n else int(v)


def _near(index: tuple, zone: tuple) -> list:
    """The boxes of ``index`` (``_index``) that may touch ``zone``, each once: in each band
    that may hold one (from the zone's top less the tallest box to its bottom), those that
    start on x between the zone's start less the widest box of the band and its end, found
    by bisection; then those of the boxes kept apart."""
    bounds, (y0, ch, n, height), rows, bands, apart = index
    found = _near(apart, zone) if isinstance(apart, tuple) else list(apart)
    if bounds is None or not _touch(zone, bounds):
        return found
    first, last = _cell((zone[1] - height - y0) / ch, n), _cell((zone[3] - y0) / ch, n)
    for j in rows[bisect.bisect_left(rows, first):bisect.bisect_right(rows, last)]:
        starts, boxes, width = bands[j]
        found.extend(boxes[bisect.bisect_left(starts, zone[0] - width):bisect.bisect_left(starts, zone[2])])
    return found


def _handwriting(page: pymupdf.Page) -> tuple:
    """The letters of the page in a handwriting font, read once per page (B52) and indexed
    once per page (B68, B71): the grid of their boxes (x0, y0, x1, y1, span) (``_index``), then
    the box of all the letters of each span. A field then reaches the letters it may touch
    through the grid, never by walking the page."""
    letters = []
    spans = (s for b in page.get_text("rawdict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"])
    for n, span in enumerate(spans):
        if span["font"].split("+")[-1].replace(" ", "").lower().startswith(_HANDWRITING_KEYS):
            letters.extend((*c["bbox"], n) for c in span["chars"] if c["c"].strip())
    whole: dict = {}  # span -> box of all its letters
    for c in letters:
        b = whole.get(c[4], c)
        whole[c[4]] = (min(b[0], c[0]), min(b[1], c[1]), max(b[2], c[2]), max(b[3], c[3]))
    return _index(letters), whole


def _uses_handwriting(page: pymupdf.Page, widgets: list) -> bool:
    """Whether the page must be read for handwriting: a font of its list is a handwriting one
    (B78), or it holds an annotation that is not a signature field (Stamp, FreeText, Ink, a text
    field, a check box or any other), whose appearance ``get_text`` reads too and which is not
    looked into (B83, B84, B85, B86); ``widgets`` are those of ``_widgets(page)``. A page without
    either costs no read; an annotation list that cannot be read says read the page."""
    if any((f[3] or "").split("+")[-1].replace(" ", "").lower().startswith(_HANDWRITING_KEYS)
           for f in page.get_fonts(full=True)):
        return True
    try:
        return any(kind != pymupdf.PDF_ANNOT_WIDGET for _xref, kind, _id in page.annot_xrefs()) \
            or any(w.field_type != pymupdf.PDF_WIDGET_TYPE_SIGNATURE for w in widgets)
    except Exception:  # noqa: BLE001 - reading the page is the safe answer
        return True


# Work budget of the list (B75, B79): the boxes (letter or image) compared with signature
# fields, counted over all the fields of the document, pages sharing one content included.
# Each index of B52, B68, B71 kept the common case fast but each left a layout (one band, one
# column) where every field reaches every letter; the budget bounds the cost whatever the
# layout (2 million comparisons: about 0.3 s here). Once it is spent, the fields not yet
# judged follow the rule that reads no text, as before B08: signed if and only if they hold a
# digital signature (/V), and their pages are read no more. The fallback can only show
# "Signer ici" again over handwriting, never call empty a field signed by /V.
# Decision of the arbiter (step 23, round 7): the cost of this list on a PDF forged for it is a
# family closed at this round (budget per list, B79; no text read without a handwriting font,
# B78). What is left, a forged PDF using a handwriting font for hundreds of thousands of
# letters, goes to the finishing step, not to another round: it is not bounded otherwise here.
# Round 9: a page holding an annotation that is not a field is read whatever its fonts, so a
# forged PDF with one such annotation per page costs the text read of every page; same family.
# A widget that is not a signature field counts as such an annotation too (B86).
_SIGNED_BUDGET = 2_000_000


def _signed(page: pymupdf.Page, widget: pymupdf.Widget, images: list, hand: tuple, budget: list) -> bool:
    """A signature field holds a signature (08/B07): a digital one (its value /V), or one
    posed by this editor inside its rectangle, an image (drawn, or picked) or a text in a
    handwriting font (typed). A line or a printed caption of the form is neither.
    ``images`` (``_index`` of the image boxes) and ``hand`` (``_handwriting``) are read once
    per page; ``budget`` ([comparisons left]) is shared by all the fields of the list."""
    try:
        if widget.is_signed:
            return True
    except Exception:  # noqa: BLE001 - a malformed /V reads as not signed
        pass
    field = widget.rect
    if field.is_empty or budget[0] <= 0:
        return False

    # the boxes of get_image_info and get_text are, as the rectangle of the widget, in the
    # unrotated page
    zone = tuple(field)

    def inside(b) -> bool:  # plain arithmetic: a Rect per letter box cost most of the list (B68)
        w, h = b[2] - b[0], b[3] - b[1]
        iw, ih = min(b[2], zone[2]) - max(b[0], zone[0]), min(b[3], zone[3]) - max(b[1], zone[1])
        return w > 0 and h > 0 and iw > 0 and ih > 0 and iw * ih >= 0.5 * w * h

    near_images, near_letters = _near(images, zone), _near(hand[0], zone)
    budget[0] -= len(near_images) + len(near_letters)
    if budget[0] < 0:
        return False
    if any(inside(b) for b in near_images):
        return True
    # per span, the part a clip on the field would keep: its letters touching the field
    kept: dict = {}
    for c in near_letters:
        if _touch(c, zone):
            whole = hand[1][c[4]]
            if whole[0] >= zone[0] and whole[1] >= zone[1] and whole[2] <= zone[2] and whole[3] <= zone[3] \
                    and inside(whole):
                return True  # the whole span is kept: no need to walk the rest of a large field
            b = kept.get(c[4], c)
            kept[c[4]] = (min(b[0], c[0]), min(b[1], c[1]), max(b[2], c[2]), max(b[3], c[3]))
    return any(inside(b) for b in kept.values())


def other_widgets(doc: pymupdf.Document) -> list[dict]:
    """The widgets the page shows but does not fill (lot D2 of step 08): signature
    fields and push buttons, rectangle in points of the unrotated page; a signature
    field says whether it is signed (``signed``, see ``_signed``)."""
    found = []
    budget = [_SIGNED_BUDGET]  # one budget for the whole list (B79)
    for page_no in range(doc.page_count):
        page = doc[page_no]
        images = None
        widgets = list(_widgets(page))
        for widget in widgets:
            kind = _OTHER_KINDS.get(widget.field_type)
            if kind is None:
                continue
            r = widget.rect
            entry = {"page": page_no, "xref": widget.xref, "name": widget.field_name or "",
                     "kind": kind, "rect": [r.x0, r.y0, r.x1, r.y1]}
            if kind == "button":
                entry["caption"] = str(widget.button_caption or "")
            else:
                if images is None:  # a spent budget compares nothing more: no read either
                    live = budget[0] > 0
                    images = _index([tuple(i["bbox"]) for i in page.get_image_info()] if live else [])
                    hand = _handwriting(page) if live and _uses_handwriting(page, widgets) else (_index([]), {})
                entry["signed"] = _signed(page, widget, images, hand, budget)
            found.append(entry)
    return _readable(found)


# Any JavaScript of the file: an action /S /JavaScript or a key /JS, in the
# catalog (OpenAction, AA, Names/JavaScript), a page (AA) or a field (A, AA:
# keystroke, format, validate, calculate). MuPDF runs none of it (no JavaScript
# engine enabled), and the page tells the user once per opened document.
_JS = re.compile(r"/(?:JS|JavaScript)(?![A-Za-z0-9#._-])")


def _js_dicts(obj, out: list, depth: int = 0) -> None:
    """Every direct dictionary of ``obj`` (indirect references not followed) that
    names JavaScript: a key /JS or /JavaScript, or /S /JavaScript."""
    if depth > 64:
        out.append(None)  # too deep to read: counted as an unknown script
        return
    if _mu.pdf_is_indirect(obj):
        return
    if _mu.pdf_is_dict(obj):
        keys = [_mu.pdf_to_name(_mu.pdf_dict_get_key(obj, i)) for i in range(_mu.pdf_dict_len(obj))]
        if "JS" in keys or "JavaScript" in keys or _mu.pdf_to_name(_mu.pdf_dict_get(obj, _S)) == "JavaScript":
            out.append(obj)
        for i in range(_mu.pdf_dict_len(obj)):
            _js_dicts(_mu.pdf_dict_get_val(obj, i), out, depth + 1)
    elif _mu.pdf_is_array(obj):
        for i in range(_mu.pdf_array_len(obj)):
            _js_dicts(_mu.pdf_array_get(obj, i), out, depth + 1)


def _only_standard_formats(doc: pymupdf.Document, xref: int, text: str) -> bool:
    """True when every JavaScript the object ``xref`` names is a standard format or
    keystroke action the Editor applies itself (step 30, recette point 10), each
    alone in its action ``<</S/JavaScript/JS (...)>>``: no script is then left
    unrun. Each such action names JavaScript twice (/S /JavaScript and /JS), so any
    other mention of it in the object keeps the notice."""
    found: list = []
    _js_dicts(_mu.pdf_load_object(pymupdf._as_pdf_document(doc), xref), found)
    if not found or any(d is None or not standard_action(d) for d in found):
        return False
    return len(_JS.findall(text)) == 2 * len(found)


def has_javascript(doc: pymupdf.Document) -> bool:
    """True when the file holds a script the Editor does not run; the standard
    formats it applies itself (step 30) are no such script."""
    found = getattr(doc, "_e08_js", None)
    if found is None:
        found = False
        for xref in range(1, doc.xref_length()):
            try:
                text = doc.xref_object(xref, compressed=True)
            except Exception:
                continue  # a broken object holds no action MuPDF could read
            if _JS.search(text):
                try:
                    standard = _only_standard_formats(doc, xref, text)
                except Exception:  # noqa: BLE001  an action that cannot be read stays a script
                    standard = False
                if not standard:
                    found = True
                    break
        doc._e08_js = found
    return found


def open_id(doc: pymupdf.Document) -> str:
    """A random name of the opening: kept by a write, an undo or a redo, new at each opening.

    ``document.close()``, called by every opening, replaces the state object of
    the document module: the name lives on it.
    """
    state = document._s
    name = getattr(state, "_e08_open_id", None)
    if name is None:
        name = state._e08_open_id = secrets.token_hex(8)
    return name


def _field(doc: pymupdf.Document, page_no: int, xref: Any) -> dict:
    if isinstance(xref, bool) or not isinstance(xref, int):
        raise DocumentError("invalid_input", "xref must be an integer")
    for widget in _widgets(doc[page_no]):
        if widget.xref == xref:
            entry = _describe(widget, page_no)
            if entry is not None:
                return entry
    raise DocumentError("unknown_field", f"no form field {xref} on page {page_no}")


def check_field(doc: pymupdf.Document, page: Any, xref: Any, value: Any) -> dict:
    """Validate the new value of one field; return it in the form ``set_field`` writes."""
    page_no = _page_no(doc, page)
    field = _field(doc, page_no, xref)
    if field.get("no_appearance"):
        raise DocumentError("field_no_appearance",
                            f"field {field['name']!r} has no appearance to show it ticked", status=409)
    if field["readonly"]:
        raise DocumentError("field_readonly", f"field {field['name']!r} is read only", status=409)
    kind = field["kind"]
    if kind in ("checkbox", "radio"):
        # A write sets every widget of the field: a read only one among them refuses it (B64).
        page_ = doc[page_no]  # kept: a widget holds its page by a weak reference
        widget = next(w for w in _widgets(page_) if w.xref == field["xref"])
        if any(_flags(kid) & _FIELD_READ_ONLY for kid, _f in _group(doc, widget)):
            raise DocumentError("field_readonly", f"field {field['name']!r} is read only", status=409)
    if kind == "checkbox":
        if not isinstance(value, bool):
            raise DocumentError("invalid_value", "a check box takes true or false")
    elif kind == "radio":
        # true chooses this button; false (Ctrl+click, step 11) leaves the whole group Off
        if not isinstance(value, bool):
            raise DocumentError("invalid_value", "a radio button takes true or false")
    elif kind == "text":
        if not isinstance(value, str):
            raise DocumentError("invalid_value", "a text field takes a string")
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        if any(ord(ch) < 0x20 and ch != "\n" or ch == "\x7f" for ch in value):
            # MuPDF cuts the value at a NUL and writes no other control character.
            raise DocumentError("invalid_value", "a text field takes no control character")
        if not field["multiline"]:
            value = value.replace("\n", " ")
        if "format" in field:
            page_ = doc[page_no]  # kept: a widget holds its page by a weak reference
            widget = next(w for w in _widgets(page_) if w.xref == field["xref"])
            value = apply_format(value, widget_format(_mu.pdf_annot_obj(widget._annot.this)))
        limit = field["maxlen"] or MAX_TEXT
        if len(value) > limit:
            raise DocumentError("invalid_value", f"the text exceeds {limit} characters")
    else:
        options = [o["value"] for o in field["options"]]
        if field["multiselect"]:
            # A multiple choice list takes the list of the chosen options (one
            # option alone may come as a string), each once; an empty list clears it.
            if isinstance(value, str):
                value = [value]
            if (not isinstance(value, list) or len(value) > min(len(options), MAX_CHOICES)
                    or any(not isinstance(v, str) or v not in options for v in value)
                    or len(set(value)) != len(value)):
                raise DocumentError("invalid_value", f"not a list of options of field {field['name']!r}")
        elif field["editable"]:
            # An editable combo box takes one of its options or a free text of one line.
            if not isinstance(value, str):
                raise DocumentError("invalid_value", "a combo box takes a string")
            if any(ord(ch) < 0x20 or ch == "\x7f" for ch in value):
                raise DocumentError("invalid_value", "a combo box takes no control character")
            if len(value) > MAX_TEXT:
                raise DocumentError("invalid_value", f"the text exceeds {MAX_TEXT} characters")
        elif not isinstance(value, str) or value not in options:
            raise DocumentError("invalid_value", f"not an option of field {field['name']!r}")
    return {"page": page_no, "xref": field["xref"], "value": value}


def doc_token(doc: pymupdf.Document) -> str:
    """A random name of the open document object, given to the form panel.

    Opening a document, undo, redo and a failed operation each replace the
    document object (``document._reopen``): the token then changes, and never
    repeats. A write, a save or a change of page keep the object, and the token.
    ``revision`` would not do: a save changes it while the fields stay the same.
    """
    token = getattr(doc, "_e03_token", None)
    if token is None:
        token = doc._e03_token = secrets.token_hex(8)
    return token


def check_token(doc: pymupdf.Document, value: Any) -> None:
    """Refuse a field write typed in another document, or before an undo or a redo."""
    if not isinstance(value, str):
        raise DocumentError("invalid_input", "doc_token must be a string")
    if value != doc_token(doc):
        raise DocumentError("stale_document", "the document changed since this value was typed",
                            status=409)


def _write_empty(widget: pymupdf.Widget) -> None:
    """Write the empty value of a text or choice field and its appearance.

    ``Widget.update`` writes no value at all for an empty text, so the former
    value stayed: the empty string is written here by MuPDF itself, which also
    regenerates the appearance (no text left in the rectangle).
    """
    annot = widget._annot.this
    obj = _mu.pdf_annot_obj(annot)
    _mu.pdf_set_field_value(_mu.pdf_get_bound_document(obj), obj, "", 1)
    _mu.pdf_dict_del(_field_dict(widget), _I)
    _mu.pdf_update_annot(annot)


_FT = _mu.pdf_new_name("FT")
_FF = _mu.pdf_new_name("Ff")
_BTN = _mu.pdf_new_name("Btn")
_SUBTYPE = _mu.pdf_new_name("Subtype")
_WIDGET = _mu.pdf_new_name("Widget")
_ANNOTS = _mu.pdf_new_name("Annots")
_FIELD_READ_ONLY = 1
_BTN_RADIO = 1 << 15
_BTN_PUSH = 1 << 16
_BTN_IN_UNISON = 1 << 25


def _items(array) -> list:
    """The items of a PDF array, none for anything else."""
    if not _mu.pdf_is_array(array):
        return []
    return [_mu.pdf_array_get(array, i) for i in range(_mu.pdf_array_len(array))]


def _flags(obj) -> int:
    return _mu.pdf_to_int(_mu.pdf_dict_get_inheritable(obj, _FF))


def _button_kind(obj) -> str | None:
    """« checkbox » or « radio » for a button widget object, as PyMuPDF names its kind."""
    if not _mu.pdf_name_eq(_mu.pdf_dict_get_inheritable(obj, _FT), _BTN) or _flags(obj) & _BTN_PUSH:
        return None
    return "radio" if _flags(obj) & _BTN_RADIO else "checkbox"


def _is_widget(obj) -> bool:
    return _mu.pdf_is_dict(obj) and _mu.pdf_name_eq(_mu.pdf_dict_get(obj, _SUBTYPE), _WIDGET)


def _field_nodes(field) -> list:
    """The objects of the field dictionary ``field``, itself first: every object
    below it through /Kids, middle nodes and widgets, in or out of the /Annots of a
    page. A kid with its own non empty /T is another field and is left out; a kid
    of empty or absent /T belongs to the field above it (``_field_of``). Each object
    is read once, so a /Kids that loops back ends there (B59 to B62) and the walk
    never reads more objects than the file holds.

    Rule of storage (B97 to B99 of step 25): the value of a field (/V, and /I of a
    list) lives on ``field`` only, none of the other objects carries one; this walk
    serves every read, write and erasure of a value (``_lift_value``,
    ``_write_checkbox``, ``field_xrefs``)."""
    found, seen, nodes = [], set(), [field]
    for node in nodes:  # grows while walked: breadth first
        num = _mu.pdf_to_num(node)
        if num:
            if num in seen:
                continue
            seen.add(num)
        found.append(node)
        nodes += [k for k in _items(_mu.pdf_dict_get(node, _KIDS))
                  if _mu.pdf_is_dict(k) and not _named(k)]
    return found


def _tree_widgets(field) -> list:
    """The widget objects of the field dictionary ``field`` (``_field_nodes``)."""
    return [node for node in _field_nodes(field) if _is_widget(node)]


def _lift_value(field, drop: bool = False) -> None:
    """Rule of storage of ``_field_nodes``: a value below the field object moves up
    to it, or with ``drop`` is only removed (the former value, before a write).
    MuPDF writes a value on the first object up the chain of the widget that has a
    /T key, an empty one too, and PyMuPDF on the widget itself: once moved, every
    widget of the field inherits the value written."""
    for node in _field_nodes(field)[1:]:
        for key in (_V, _I):
            value = _mu.pdf_dict_get(node, key)
            if value.m_internal:
                if not drop:
                    _mu.pdf_dict_put(field, key, value)
                _mu.pdf_dict_del(node, key)


_HELD = {"V": _V, "DV": _mu.pdf_new_name("DV"), "RV": _mu.pdf_new_name("RV")}


def _chain(field) -> list:
    """The objects above ``field``, up its /Parent chain to the root of its tree.
    Rule (B100, B105, B106 of step 25): a redaction erases /V, /DV and /RV from all
    of them, as from the subtree of the field (``_field_nodes``): an erased value
    never lets an older one come through from above. Each object is read once, so
    a chain that loops ends there, and no depth cap leaves an object above it."""
    found, seen = [], {_mu.pdf_to_num(field)}
    node = _mu.pdf_dict_get(field, _PARENT)
    while _mu.pdf_is_dict(node) and _mu.pdf_to_num(node) not in seen:
        seen.add(_mu.pdf_to_num(node))
        found.append(node)
        node = _mu.pdf_dict_get(node, _PARENT)
    return found


def _form_starts(doc: pymupdf.Document) -> list:
    """The objects a PDF reader starts from, each once: the entries of
    /AcroForm/Fields and the widgets of the /Annots of every page."""
    pdf = pymupdf._as_pdf_document(doc)
    starts = _items(_mu.pdf_dict_getp(_mu.pdf_trailer(pdf), "Root/AcroForm/Fields"))
    for n in range(doc.page_count):
        starts += [a for a in _items(_mu.pdf_dict_get(_mu.pdf_lookup_page_obj(pdf, n), _ANNOTS))
                   if _is_widget(a)]
    found, seen = [], set()
    for obj in starts:
        if _mu.pdf_is_dict(obj) and _mu.pdf_to_num(obj) not in seen:
            seen.add(_mu.pdf_to_num(obj))
            found.append(obj)
    return found


def _reader_paths(doc: pymupdf.Document) -> list:
    """(field object, path) for every start of ``_form_starts``: ``path`` the
    objects from the start up its /Parent chain to its field (``_field_of``),
    the field excluded, each once. Rule (B108 to B110 of step 25): who reads what
    is computed up /Parent, as a PDF reader does, never down /Kids, which may skip
    a node or be shared with another tree."""
    out = []
    for start in _form_starts(doc):
        field = _field_of(start)
        path, node, seen = [], start, {_mu.pdf_to_num(field)}
        while _mu.pdf_is_dict(node) and _mu.pdf_to_num(node) not in seen:
            seen.add(_mu.pdf_to_num(node))
            path.append(node)
            node = _mu.pdf_dict_get(node, _PARENT)
        out.append((field, path))
    return out


def redacted_objects(doc: pymupdf.Document, xrefs: set[int]) -> set[int]:
    """The objects a redaction of the widgets ``xrefs`` clears (rule 3 of step 25):
    for each, its field (``_members``), the subtree of the field (``_field_nodes``),
    its /Parent chain to the root (``_chain``), and every widget or node whose
    /Parent chain reaches the field, listed in its /Kids or not (B109, B110). A
    widget MuPDF cannot read is cleared alone."""
    out, paths = set(xrefs), None
    for xref in xrefs:
        try:
            members = _members(doc, _mu.pdf_new_indirect(pymupdf._as_pdf_document(doc), xref, 0))
            fields = {_mu.pdf_to_num(field): field for _kid, field in members}
            nodes = [n for field in fields.values() for n in _field_nodes(field) + _chain(field)]
            paths = _reader_paths(doc) if paths is None else paths
            nodes += [n for field, path in paths if _mu.pdf_to_num(field) in fields for n in path]
            out |= {_mu.pdf_to_num(o) for o in nodes + [kid for kid, _field in members]}
        except Exception:  # noqa: BLE001  a widget MuPDF cannot read: the widget alone goes
            continue
    return out - {0}


def _texts(value) -> list[str]:
    """The text strings of a value: itself, or the items of an array (a list)."""
    return [_mu.pdf_to_text_string(v) for v in (_items(value) if _mu.pdf_is_array(value) else [value])
            if _mu.pdf_is_string(v)]


def held_values(doc: pymupdf.Document, cleared: set[int]) -> set[str]:
    """The non empty texts the objects ``cleared`` hold in /V, /DV or /RV: the
    values a redaction erases (``sweep_values``)."""
    pdf = pymupdf._as_pdf_document(doc)
    found = set()
    for xref in cleared:
        obj = _mu.pdf_new_indirect(pdf, xref, 0)
        for name in _HELD.values():
            found.update(_texts(_mu.pdf_dict_get(obj, name)))
    return found - {""}


def keep_inherited(doc: pymupdf.Document, cleared: set[int]) -> set[int]:
    """Before a redaction erases /V, /DV and /RV from the objects ``cleared``
    (``redacted_objects``): every other field that read one of these keys on one
    of them, up its own /Parent chain (``_reader_paths``, B108), without carrying
    it itself, receives a copy as its own on its field object (/I of a list with
    /V), so a redaction takes nothing from a field it does not cover (B100, B103,
    B105). Returns the objects of those fields (the field and the path of each of
    its widgets): they keep that value (``sweep_values``)."""
    paths = _reader_paths(doc)
    done, receivers = set(cleared), set()
    for field, _path in paths:
        if _mu.pdf_to_num(field) in done:
            continue
        done.add(_mu.pdf_to_num(field))
        for key, name in _HELD.items():
            if _mu.pdf_dict_get(field, name).m_internal:
                continue
            source = next((o for o in _chain(field) if _mu.pdf_dict_get(o, name).m_internal), None)
            if source is None or _mu.pdf_to_num(source) not in cleared:
                continue
            _mu.pdf_dict_put(field, name, _mu.pdf_deep_copy_obj(_mu.pdf_dict_get(source, name)))
            index = _mu.pdf_dict_get(source, _I)
            if key == "V" and index.m_internal and not _mu.pdf_dict_get(field, _I).m_internal:
                _mu.pdf_dict_put(field, _I, _mu.pdf_deep_copy_obj(index))
            receivers.add(_mu.pdf_to_num(field))
    return receivers | {_mu.pdf_to_num(o) for field, path in paths
                        if _mu.pdf_to_num(field) in receivers for o in path}


_AP = _mu.pdf_new_name("AP")
def sweep_values(doc: pymupdf.Document, values: set[str], keep: set[int]) -> None:
    """Rule 3 of step 25, the final guarantee whatever the structure (B108 to
    B111): once a redaction cleared the objects of a field, no object of the form
    of the whole document (from /AcroForm/Fields down /Kids, and every widget of
    the /Annots of the pages up its /Parent chain) keeps one of the ``values``
    erased. A /V (with its /I), /DV or /RV that is one of them, or a list holding
    one, goes. Then every widget that read a /V so erased, up its /Parent chain,
    loses its appearance as a widget redacted does (/AS Off for a button, else its
    /AP, regenerated from its value by a reader that needs it), whatever the form
    of its stream: lines, comb (B113, B114). No appearance stream is searched for
    the text: a widget that read no erased value keeps its appearance, a box
    drawing « 3 » in ZapfDingbats as « Dupont-Martin » when « Dupont » is
    redacted (B115, B116). The /RV, the rich text form of the /V an object reads,
    goes, whatever its content (an XHTML body never equals the value), from every
    object that read a /V so erased up its /Parent chain: the field and its
    widgets, where Acrobat may write it (B117). A field
    that held the same value by chance loses it too: on purpose, the value stays
    nowhere. Only the objects ``keep``, those of the fields that read it on the
    objects cleared and received a copy of it (``keep_inherited``), keep it. Each
    object is read once."""
    if not values:
        return
    seen, nodes, widgets, erased, walked = set(), _form_starts(doc), [], set(), []
    for node in nodes:  # grows while walked
        num = _mu.pdf_to_num(node)
        if not _mu.pdf_is_dict(node) or num in seen:
            continue
        if num:
            seen.add(num)
        nodes += _items(_mu.pdf_dict_get(node, _KIDS)) + [_mu.pdf_dict_get(node, _PARENT)]
        if num in keep:
            continue
        walked.append(node)
        for name in _HELD.values():
            if any(text in values for text in _texts(_mu.pdf_dict_get(node, name))):
                _mu.pdf_dict_del(node, name)
                if name is _V:
                    _mu.pdf_dict_del(node, _I)
                    erased |= {num} - {0}
        if _is_widget(node):
            widgets.append(node)
    for node in walked:  # the rich form of a /V erased goes with it (B117)
        if _read_erased(node, erased):
            _mu.pdf_dict_del(node, _HELD["RV"])
    for widget in widgets:  # once every value is swept, so what it reads is final
        if _read_erased(widget, erased):
            # it showed a /V the sweep erased: its appearance goes, whatever the form
            # of its stream (lines, comb), as for a widget redacted (B113, B114)
            if _button_kind(widget) and _mu.pdf_dict_get(widget, _AS).m_internal:
                _mu.pdf_dict_put(widget, _AS, _OFF)
            else:
                _mu.pdf_dict_del(widget, _AP)


def _read_erased(widget, erased: set[int]) -> bool:
    """Whether the /V ``widget`` read, the nearest up its /Parent chain, was on an
    object of ``erased``: the first object of the chain that is in ``erased`` or
    still carries a /V is one of ``erased``."""
    node = next((o for o in [widget] + _chain(widget)
                 if _mu.pdf_to_num(o) in erased or _mu.pdf_dict_get(o, _V).m_internal), None)
    return node is not None and _mu.pdf_to_num(node) in erased


def button_kind(doc: pymupdf.Document, xref: int) -> str | None:
    """« checkbox » or « radio » for the widget ``xref`` of a button field, else None."""
    return _button_kind(_mu.pdf_new_indirect(pymupdf._as_pdf_document(doc), xref, 0))


def _sibling_candidates(doc: pymupdf.Document, own, parent) -> list:
    """Where ``_flat_siblings`` looks for the siblings of ``own``: the /Kids of its
    parent, or at the top /AcroForm/Fields then the /Annots of every page."""
    if parent.m_internal:
        return _items(_mu.pdf_dict_get(parent, _KIDS))
    pdf = _mu.pdf_get_bound_document(own)
    candidates = _items(_mu.pdf_dict_getp(_mu.pdf_trailer(pdf), "Root/AcroForm/Fields"))
    for n in range(doc.page_count):
        candidates += _items(_mu.pdf_dict_get(_mu.pdf_lookup_page_obj(pdf, n), _ANNOTS))
    return candidates


class SiblingIndex:
    """The candidates of ``_flat_siblings`` grouped by /T text and /Parent number,
    read once for a reading of the whole document that asks the siblings of every
    widget (``formprep.list_fields``). Without it, each top widget walks every field
    and every /Annots again: a cost in the square of the widgets (a form of 1 776
    widgets took 36 s to list, and the page lists it again after each gesture,
    2026-11-24). The groups keep the order of the candidates, so the siblings found
    are those of the walk without index. Valid only while the document is not
    changed: built and dropped within one reading under the document lock."""

    def __init__(self, doc: pymupdf.Document):
        self.doc = doc
        self._groups: dict = {}  # parent number (0: the top) -> {(name, parent number): [widgets]}

    @staticmethod
    def _grouped(candidates: list) -> dict:
        groups: dict = {}
        for other in candidates:
            if not _is_widget(other) or not _named(other):
                continue
            key = (_mu.pdf_to_text_string(_mu.pdf_dict_get(other, _T)),
                   _mu.pdf_to_num(_mu.pdf_dict_get(other, _PARENT)))
            groups.setdefault(key, []).append(other)
        return groups

    def candidates(self, own, parent, name: str) -> list:
        number = _mu.pdf_to_num(parent)
        if parent.m_internal and not number:
            # a direct /Parent has no number to key it by: its /Kids read as without index
            return _sibling_candidates(self.doc, own, parent)
        if number not in self._groups:
            self._groups[number] = self._grouped(_sibling_candidates(self.doc, own, parent))
        return self._groups[number].get((name, number), [])


def _flat_siblings(doc: pymupdf.Document, own, index: SiblingIndex | None = None) -> list:
    """The sibling widgets of ``own``, a widget that is its own field, of the same
    /T and kind under the same parent (or at the top, in /AcroForm/Fields or in the
    /Annots of a page): a « flat » group (see ``Page.repair_flat_rbgs`` of
    PyMuPDF), one field as Adobe treats it. The /T is compared before anything is
    inherited, so a widget elsewhere whose /Parent loops is never walked up.

    Only widgets that are their own field object (``_field_of``: a non empty /T)
    form such a group: a widget of empty (or absent) /T is the sibling of none by
    its name, it belongs to the named field above it or is a field alone (point 22
    of step 08, B85 and B94 of step 25). ``index`` (``SiblingIndex``) gives the
    candidates already sorted by name, for a reading of every widget."""
    if not _named(own) or _mu.pdf_to_num(_field_of(own)) != _mu.pdf_to_num(own):
        return []
    name = _mu.pdf_to_text_string(_mu.pdf_dict_get(own, _T))
    parent = _mu.pdf_dict_get(own, _PARENT)
    if index is None:
        candidates = _sibling_candidates(doc, own, parent)
    else:
        candidates = index.candidates(own, parent, name)
    kind = _button_kind(own)
    found, seen = [], {_mu.pdf_to_num(own)}
    for other in candidates:
        if not _is_widget(other) or _mu.pdf_to_num(other) in seen:
            continue
        if not _named(other) or _mu.pdf_to_text_string(_mu.pdf_dict_get(other, _T)) != name or \
                _mu.pdf_to_num(_mu.pdf_dict_get(other, _PARENT)) != _mu.pdf_to_num(parent):
            continue
        seen.add(_mu.pdf_to_num(other))
        if _button_kind(other) == kind:
            found.append(other)
    return found


def _group(doc: pymupdf.Document, widget: pymupdf.Widget) -> list:
    """(widget object, its field dictionary) for every widget of the field of
    ``widget``, a check box or radio button, itself first.

    Rule (B59 to B64 of step 25): a field is its field dictionary and the widgets
    of its tree, whatever kind each one says (``_tree_widgets``); two field
    dictionaries of one full name are two fields. Widgets of one name are one
    field only when each is its own field dictionary, siblings under one parent
    (``_flat_siblings``). Nothing else of the document is read: the cost of a
    click does not grow with the pages, and a broken widget of another field
    never stops the write."""
    return _members(doc, _mu.pdf_annot_obj(widget._annot.this))


def field_xrefs(doc: pymupdf.Document, xref: int) -> set[int]:
    """The xrefs a redaction of the widget ``xref`` clears (``redacted_objects``)."""
    return redacted_objects(doc, {xref})


def _members(doc: pymupdf.Document, own, index: SiblingIndex | None = None) -> list:
    field = _field_of(own)
    members = [(own, field)]
    numbers = {_mu.pdf_to_num(own)}
    for kid in _tree_widgets(field):
        if _mu.pdf_to_num(kid) not in numbers:
            numbers.add(_mu.pdf_to_num(kid))
            members.append((kid, field))
    members += [(other, other) for other in _flat_siblings(doc, own, index)]
    return members


def _ticked(widget: pymupdf.Widget) -> bool:
    entry = _describe(widget, 0)
    return bool(entry and entry["value"])


def _write_checkbox(doc: pymupdf.Document, widget: pymupdf.Widget, ticked: bool) -> None:
    """One value for the whole check box or radio field, as Adobe treats it.

    The widgets of one field (same full name, see ``_group``) share a single
    value, a PDF name: /V of the field dictionary, or of each sibling widget when
    they have no common parent. Ticking one widget sets /V to its export value;
    each widget then shows /AS on if its own on state is that value, /Off
    otherwise (a field whose widgets have different export values thus has one
    box ticked). The name objects read in the appearance are written back as
    they are, so the bytes of an export value never change (PyMuPDF writes /V on
    the widget only, as a string on the parent, and cannot write a Latin-1 name).
    """
    obj = _mu.pdf_annot_obj(widget._annot.this)
    on = _on_states(obj)
    if not on:
        raise RuntimeError("check box widget without appearance")  # refused by check_field
    if not ticked and _button_kind(obj) == "checkbox" and not _ticked(widget):
        # unticking a box not ticked changes nothing of its field (B57); a false on
        # any radio button still leaves its whole group Off (rule of step 11)
        return
    value = on[0] if ticked else _OFF
    # Radio buttons of one state go together only with RadiosInUnison: else the
    # button clicked is the only one shown on (B58).
    alone = _button_kind(obj) == "radio" and not _flags(obj) & _BTN_IN_UNISON
    members = _group(doc, widget)
    for kid, field in members:
        if _mu.pdf_to_num(kid) != _mu.pdf_to_num(field):
            _mu.pdf_dict_del(kid, _V)
    for field in {_mu.pdf_to_num(field): field for _kid, field in members}.values():
        _lift_value(field, drop=True)  # a middle node keeps no former choice (B99)
        _mu.pdf_dict_put(field, _V, value)
    for kid, _field in members:
        own = [n for n in _on_states(kid) if _mu.pdf_name_eq(n, value)]
        if alone and _mu.pdf_to_num(kid) != _mu.pdf_to_num(obj):
            own = []
        _mu.pdf_dict_put(kid, _AS, own[0] if own else _OFF)


def _update_named(widget: pymupdf.Widget) -> None:
    """``widget.update()``, which refuses a field without a name: one is lent for the write, then
    the /T of the widget (empty or missing) is put back as it was (25/B101)."""
    if widget.field_name:
        widget.update()
        return
    obj = _mu.pdf_annot_obj(widget._annot.this)
    empty = bool(_mu.pdf_is_string(_mu.pdf_dict_get(obj, _T)))
    widget.field_name = "field"
    try:
        widget.update()
    finally:
        widget.field_name = ""
        if empty:
            _mu.pdf_dict_put_text_string(obj, _T, "")
        else:
            _mu.pdf_dict_del(obj, _T)


def set_field(doc: pymupdf.Document, page: int, xref: int, value: Any) -> None:
    for widget in _widgets(doc[page]):
        if widget.xref != xref:
            continue
        kind = _KINDS[widget.field_type]
        if kind in ("checkbox", "radio"):
            # The export value of this very field ("Oui", "On", "Mari#E9"...), not always "Yes".
            _write_checkbox(doc, widget, bool(value))
            return
        # A text or choice value lives on the field dictionary: the /V a widget or a
        # middle node of the field carries would hide the value written (B56, B98).
        field = _field_dict(widget)
        _lift_value(field, drop=True)
        if isinstance(value, list):
            # Multiple choice list: PyMuPDF writes one string only. The appearance
            # is regenerated, then /V and /I are written whole and the chosen
            # lines painted.
            widget.field_value = value[0] if value else ""
            _update_named(widget)
            _lift_value(field)
            _write_choices(widget, value)
            _mark_list_selection(doc, widget, value)
        else:
            widget.field_value = value
            _update_named(widget)
            if value == "":
                _write_empty(widget)
            _lift_value(field)
            if kind == "listbox":
                _mark_list_selection(doc, widget, [value])
        return
    raise RuntimeError(f"widget {xref} vanished")


# ---- subset before save --------------------------------------------------------

def _tree(doc: pymupdf.Document, xref: int, out: dict, skip: set) -> None:
    """Record the definition and raw stream of ``xref`` and of every object it references."""
    if xref in out or xref in skip or not 0 < xref < doc.xref_length():
        return
    definition = doc.xref_object(xref, compressed=True)
    out[xref] = (definition, doc.xref_stream_raw(xref) if doc.xref_is_stream(xref) else None)
    for match in re.finditer(r"(\d+) 0 R", definition):
        _tree(doc, int(match.group(1)), out, skip)


def subset_added_fonts(doc: pymupdf.Document) -> None:
    """Subset the fonts this step embedded; leave every other font exactly as it was.

    ``subset_fonts`` of MuPDF reduces every embedded font, in place. The objects
    of the other fonts are recorded before and written back after, so a font of
    the original file keeps all its glyphs. Nothing happens when the step added
    no font.
    """
    roots = {f[0] for page in doc for f in page.get_fonts() if f[4].startswith(FONT_PREFIX)}
    if not roots:
        return
    ours: dict = {}
    for xref in roots:
        _tree(doc, xref, ours, set())
    # An object shared by a font of ours and a font of the file is kept whole:
    # MuPDF embeds the file of a font only once, so a Windows font that the PDF
    # already embeds (Times New Roman in a Word file) points to the same stream.
    kept: dict = {}
    for xref in range(1, doc.xref_length()):
        if xref not in ours and doc.xref_get_key(xref, "Type") == ("name", "/Font"):
            _tree(doc, xref, kept, set())
    doc.subset_fonts()
    for xref, (definition, raw) in kept.items():
        if raw is not None and doc.xref_stream_raw(xref) != raw:
            doc.update_stream(xref, raw, compress=False)
        if doc.xref_object(xref, compressed=True) != definition:
            doc.update_object(xref, definition)


document.before_save(subset_added_fonts)


# ---- standard formats of a text field (step 30, recette 30 point 10) --------------
#
# A text field may carry the format and keystroke actions every form reader knows:
# ``AFNumber_Format``, ``AFDate_FormatEx`` and ``AFSpecial_Format(0)`` (the code
# postal of five digits). The Editor runs no JavaScript: it recognizes these calls,
# and only these, by their text, and applies them itself to a value typed in
# « Remplir ». Any other script stays ignored, as before.

_AA = _mu.pdf_new_name("AA")
_S = _mu.pdf_new_name("S")
_JS_KEY = _mu.pdf_new_name("JS")
_AF_NUMBER = re.compile(r'\s*AFNumber_Format\(\s*(\d+)\s*,\s*(\d+)\s*,\s*\d+\s*,\s*\d+\s*,'
                        r'\s*"((?:[^"\\]|\\.)*)"\s*,\s*(true|false)\s*\)\s*;?\s*')
_AF_DATE = re.compile(r'\s*AFDate_FormatEx\(\s*"([^"]*)"\s*\)\s*;?\s*')
_AF_ZIP = re.compile(r"\s*AFSpecial_Format\(\s*0\s*\)\s*;?\s*")
_DATE_TOKENS = re.compile(r"d{1,2}|m{1,2}|yyyy|yy|[/.\- ]")
MAX_DECIMALS = 10


def _script(action) -> str | None:
    """The text of a JavaScript action dictionary, or None."""
    if not _mu.pdf_is_dict(action) or _mu.pdf_to_name(_mu.pdf_dict_get(action, _S)) != "JavaScript":
        return None
    js = _mu.pdf_dict_get(action, _JS_KEY)
    if _mu.pdf_is_string(js):
        return _mu.pdf_to_text_string(js)
    if _mu.pdf_is_stream(js):
        return pymupdf.JM_BinFromBuffer(_mu.pdf_load_stream(js)).decode("latin-1", "replace")
    return None


def field_script(obj, key: str) -> str | None:
    """The script of the additional action ``key`` (``F`` format, ``K`` keystroke) of
    the widget object ``obj``: its own, else the one of the nodes above it up to its
    field, where most forms write it (PyMuPDF reads the widget's only)."""
    name = _mu.pdf_new_name(key)
    node, seen = obj, set()
    for _ in range(32):
        aa = _mu.pdf_dict_get(node, _AA)
        if _mu.pdf_is_dict(aa) and _mu.pdf_dict_get(aa, name).m_internal:
            return _script(_mu.pdf_dict_get(aa, name))
        if _named(node):
            return None
        seen.add(_mu.pdf_to_num(node))
        node = _mu.pdf_dict_get(node, _PARENT)
        if not _mu.pdf_is_dict(node) or _mu.pdf_to_num(node) in seen - {0}:
            return None
    return None


def _date_pattern(pattern: str) -> bool:
    tokens = _DATE_TOKENS.findall(pattern)
    if "".join(tokens) != pattern:
        return False
    kinds = [t[0] for t in tokens if t[0] in "dmy"]
    return sorted(kinds) == ["d", "m", "y"]


def parse_format(script: str | None) -> dict | None:
    """The standard format a script of format names: ``{"type": "number", "decimals",
    "style", "currency", "prepend"}``, ``{"type": "date", "pattern"}`` or
    ``{"type": "zip"}``; None for any other script."""
    if not script:
        return None
    m = _AF_NUMBER.fullmatch(script)
    if m:
        decimals, style = int(m.group(1)), int(m.group(2))
        if decimals > MAX_DECIMALS or style > 4:
            return None
        return {"type": "number", "decimals": decimals, "style": style,
                "currency": m.group(3).replace('\\"', '"'), "prepend": m.group(4) == "true"}
    m = _AF_DATE.fullmatch(script)
    if m and _date_pattern(m.group(1)):
        return {"type": "date", "pattern": m.group(1)}
    if _AF_ZIP.fullmatch(script):
        return {"type": "zip"}
    return None


_AF_NUMBER_KEY = re.compile(r'\s*AFNumber_Keystroke\(\s*(\d+)\s*,\s*(\d+)\s*,\s*\d+\s*,\s*\d+\s*,'
                            r'\s*"((?:[^"\\]|\\.)*)"\s*,\s*(true|false)\s*\)\s*;?\s*')
_AF_DATE_KEY = re.compile(r'\s*AFDate_KeystrokeEx\(\s*"([^"]*)"\s*\)\s*;?\s*')
_AF_ZIP_KEY = re.compile(r"\s*AFSpecial_Keystroke\(\s*0\s*\)\s*;?\s*")


def parse_keystroke(script: str | None) -> bool:
    """True when ``script`` is only a keystroke action the Editor applies itself:
    the twin of a format :func:`parse_format` recognizes."""
    if not script:
        return False
    m = _AF_NUMBER_KEY.fullmatch(script)
    if m:
        return int(m.group(1)) <= MAX_DECIMALS and int(m.group(2)) <= 4
    m = _AF_DATE_KEY.fullmatch(script)
    if m:
        return _date_pattern(m.group(1))
    return bool(_AF_ZIP_KEY.fullmatch(script))


def standard_action(action) -> bool:
    """True when the action dictionary ``action`` is a JavaScript action whose whole
    script is one standard format or keystroke, with no chained /Next action."""
    keys = {_mu.pdf_to_name(_mu.pdf_dict_get_key(action, i)) for i in range(_mu.pdf_dict_len(action))}
    if keys - {"S", "JS", "Type"}:
        return False
    script = _script(action)
    return parse_format(script) is not None or parse_keystroke(script)


def widget_format(obj) -> dict | None:
    """The standard format of the text widget object ``obj`` (its /AA /F), or None."""
    try:
        return parse_format(field_script(obj, "F"))
    except Exception as exc:  # noqa: BLE001  a malformed action is no format, never a lost field
        log.warning("format action of widget %s left out: %s: %s", _mu.pdf_to_num(obj), type(exc).__name__, exc)
        return None


def shown_format(fmt: dict | None) -> dict | None:
    """The ``format`` key of a field of ``GET /api/overlay/fields``."""
    if fmt is None:
        return None
    return {"type": fmt["type"], "decimals": fmt.get("decimals"), "pattern": fmt.get("pattern")}


_GROUPS = {0: (",", "."), 1: ("", "."), 2: (" ", ","), 3: ("", ","), 4: ("'", ".")}
_SPACES = " \u00a0\u202f"
# The thousands mark each style of AFNumber_Format declares (style 2 is shown with a
# space, the mark it declares is the point).
_DECLARED = {0: ",", 1: "", 2: ".", 3: "", 4: "'"}


def _number_regex(style: int) -> re.Pattern:
    """What a number typed in a field of ``style`` may look like: the whole part bare
    or in groups of three split by one mark, the thousands mark the field shows
    (``_GROUPS``) or a space; then the decimal mark of the style, or the other of
    ``,`` and ``.`` when the style never splits thousands by it (``1234,5`` in a field
    of the form ``1234.50``). Where the field shows it, the mark is read as the style
    says and never guessed: in the style ``1,234.50`` the value ``1,500`` is one
    thousand five hundred and ``1,5`` is refused, its form shown.

    A thousands mark the style declares but the field never shows (the point of style
    2, shown ``1 234,50``) splits thousands only where nothing else can be meant: with
    the decimal mark of the style in the same value (``1.234,56``) or in several
    groups (``1.234.567``). Alone it is the decimal mark (``0.125``, ``1.250``: the
    decimal key of a French numeric keypad types a point; decision of the arbiter,
    step 30, B13)."""
    sep, point = _GROUPS[style]
    hidden = _DECLARED[style] if _DECLARED[style] not in (sep, "") else ""
    marks = [re.escape(c) for c in dict.fromkeys(sep + _SPACES) if c]
    wholes = [r"\d{1,3}(?:" + m + r"\d{3})+" for m in marks]
    if hidden:
        h, p = re.escape(hidden), re.escape(point)
        # several groups, then the decimal mark of the style or the end; one group, then that mark
        wholes += [r"\d{1,3}(?:" + h + r"\d{3}){2,}(?=" + p + r"|\s*$)", r"\d{1,3}" + h + r"\d{3}(?=" + p + ")"]
    other = "," if point == "." else "."
    decimal_marks = re.escape(point) + (re.escape(other) if other != sep else "")
    return re.compile(r"\s*(-)?\s*(\d+|" + "|".join(wholes) + r")(?:[" + decimal_marks + r"](\d*))?\s*")


_NUMBERS = {style: _number_regex(style) for style in _GROUPS}


def number_example(fmt: dict) -> str:
    """One thousand two hundred thirty-four and a half in the form of ``fmt``: the
    example of the refusal of a value."""
    return _number_text("1234" + _GROUPS[fmt["style"]][1] + "5", dict(fmt, currency=""))


def _number_text(value: str, fmt: dict) -> str | None:
    """``value`` read in the style of the number format ``fmt`` and written in its
    form, or None when it is not a number of that style. Style 2 is written with a
    space between thousands (decision of the arbiter, step 30: the recette asks for
    ``1 234,50``)."""
    m = _NUMBERS[fmt["style"]].fullmatch(value)
    if not m:
        return None
    digits = re.sub(r"\D", "", m.group(2)) + "." + (m.group(3) or "0")
    places = fmt["decimals"]
    try:
        number = decimal.Decimal(digits).quantize(decimal.Decimal(1).scaleb(-places),
                                                  rounding=decimal.ROUND_HALF_UP)
    except decimal.InvalidOperation:
        return None
    whole, _dot, frac = f"{number:f}".partition(".")
    sep, point = _GROUPS[fmt["style"]]
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    text = sep.join(groups) + (point + frac if places else "")
    negative = bool(m.group(1)) and number != 0
    text = ("-" if negative else "") + text
    if fmt["currency"]:
        text = fmt["currency"] + text if fmt["prepend"] else text + fmt["currency"]
    return text


def _date_text(value: str, pattern: str) -> str | None:
    """``value`` read with ``pattern`` (``dd/mm/yyyy``…) and written in it, or None
    when it is not a date of the calendar."""


    tokens = _DATE_TOKENS.findall(pattern)
    regex = "".join(r"(\d{1,2})" if t[0] in "dm" and len(t) <= 2 else r"(\d{4})" if t == "yyyy"
                    else r"(\d{2})" if t == "yy" else r"\s*" + re.escape(t) + r"\s*" for t in tokens)
    m = re.fullmatch(r"\s*" + regex + r"\s*", value)
    if not m:
        return None
    parts = iter(m.groups())
    found = {}
    for t in tokens:
        if t[0] in "dmy":
            found[t[0]] = int(next(parts))
    year = found["y"] + (2000 if found["y"] < 50 else 1900) if len([t for t in tokens if t[0] == "y"][0]) == 2 \
        else found["y"]
    try:
        day = datetime.date(year, found["m"], found["d"])
    except ValueError:
        return None
    out = []
    for t in tokens:
        if t == "dd":
            out.append(f"{day.day:02d}")
        elif t == "d":
            out.append(str(day.day))
        elif t == "mm":
            out.append(f"{day.month:02d}")
        elif t == "m":
            out.append(str(day.month))
        elif t == "yyyy":
            out.append(f"{day.year:04d}")
        elif t == "yy":
            out.append(f"{day.year % 100:02d}")
        else:
            out.append(t)
    return "".join(out)


def apply_format(value: str, fmt: dict | None) -> str:
    """The value a text field of format ``fmt`` holds once ``value`` is typed, or
    ``field_format`` (with ``format``, ``decimals``, ``pattern``) when it does not
    follow the format. An empty value is always permitted."""
    if fmt is None or value.strip() == "":
        return value
    if fmt["type"] == "number":
        text = _number_text(value, fmt)
    elif fmt["type"] == "date":
        text = _date_text(value, fmt["pattern"])
    else:
        text = value.strip() if re.fullmatch(r"\s*\d{5}\s*", value) else None
    if text is None:
        number = fmt["type"] == "number"
        raise DocumentError("field_format", f"the value does not follow the {fmt['type']} format",
                            format=fmt["type"], decimals=fmt.get("decimals"), pattern=fmt.get("pattern"),
                            example=number_example(fmt) if number else None,
                            point=_GROUPS[fmt["style"]][1] if number else None)
    return text
