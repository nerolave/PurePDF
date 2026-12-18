"""Fonts of the text correction (step 04), also used by step 05 for scans.

No user interface here: nothing imports fastapi or webview.

Contract
--------
* ``describe(page, span)``: the font of a text span of ``page.get_text("rawdict")``
  as the page shows it: ``name`` without the subset prefix ``ABCDEF+``,
  ``partial`` (True for a subset font) and the ``page.get_fonts(full=True)``
  entry found for it (None when no entry matches, a Type 3 font for instance);
  ``readable``, the name shown to the user: the ``BaseFont`` of that entry without its
  prefix (the same for a font embedded whole and for its subset), else ``name``.
* ``choose(page, text, span=None, flags=0)`` returns a ``FontPlan``, the font that
  will write ``text``, without touching the page:

  1. the original font of ``span`` when it has every letter of ``text``: a
     non embedded Base 14 font is reused under its name (``helv``, ``tiro``,
     ``cour`` and their weights), an embedded ``Identity-H`` font or simple
     TrueType or Type 1 font (one byte codes, widths of ``/Widths``) of the page
     itself is reused as it is (same font object, its codes read from its
     ``ToUnicode`` table: a subset font only has the letters it kept), any other
     embedded font is embedded again from ``doc.extract_font(xref)``;
  2. otherwise a replacement font of the same family (serif, fixed pitch, bold,
     italic, from the flags of the span and its name): Arial, Times New Roman or
     Courier New of ``C:\\Windows\\Fonts``, or the Base 14 font of that family
     when the file is missing. ``substituted`` is then True and ``original``
     names the font it replaces: the caller must say so to the user.

  Every letter of ``text`` is checked (``Font.has_glyph``, or the ``ToUnicode``
  table of a reused font) before any width is measured: ``text_length`` would
  silently measure a fallback font. Knowing a letter is not drawing it (a subset
  keeps letters in its map whose glyphs it emptied, a ``CIDToGIDMap`` may send a
  code to glyph 0): every candidate font, of any format (TrueType, CFF, Type 1,
  whole or subset, Base 14), is then tried by ``_draws``, which lets MuPDF itself
  draw each letter through the same codes as ``write`` (resource, codes, encoding
  or ``CIDToGIDMap``, glyph): glyph 0 (``.notdef``), a letter read back as another
  one, or a glyph without ink (blanks aside) count as a missing letter. A text
  that no candidate font can draw raises ``DocumentError("textedit_glyph_missing")``.
* A font embedded by ``install`` gets a ``ToUnicode`` table that reads each glyph
  as the lowest code point of the font drawing it that is not a format, control
  or private character: MuPDF reads the hyphen of Arial as U+00AD (soft hyphen),
  which shares its glyph, so a text written with it would not be found again.
  ``FontPlan.read(text)`` is the text such a table reads back (U+202F of Arial,
  whose glyph is that of U+2009, reads U+2009): ``_draws`` and the final reading
  of ``textedit`` compare to it, so a letter is not refused because the font
  shares its glyph with other code points, as long as that reading is the letter
  or its compatibility equivalent (NFKC): U+2215 of Arial, read U+2044, makes the
  font unable to write the text (``_draws`` is False).
* ``FontPlan.width(text, size)`` is the advance width of ``text`` in points;
  ``install(page, plan)`` adds the font to the resources of ``page`` (inside
  ``document.apply``) and returns its resource name; ``plan.encode(text)`` gives
  the hexadecimal string of the codes to show with that resource.
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field

import pymupdf

from pymupdf import mupdf

from app.engine.document import DocumentError

FONTS_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")

_PREFIX = re.compile(r"^[A-Z]{6}\+")

# PostScript name of a Base 14 font -> PyMuPDF code (Symbol and ZapfDingbats are
# left out: their letters are not text letters).
BASE14 = {
    "helvetica": "helv", "helvetica-bold": "hebo", "helvetica-oblique": "heit",
    "helvetica-boldoblique": "hebi",
    "times-roman": "tiro", "times-bold": "tibo", "times-italic": "tiit",
    "times-bolditalic": "tibi",
    "courier": "cour", "courier-bold": "cobo", "courier-oblique": "coit",
    "courier-boldoblique": "cobi",
}
_BASE14_NAMES = {code: name for name, code in BASE14.items()}

# family -> (display name, files regular/bold/italic/bold italic, Base 14 codes)
FAMILIES = {
    "sans": ("Arial", ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
             ("helv", "hebo", "heit", "hebi")),
    "serif": ("Times New Roman", ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
              ("tiro", "tibo", "tiit", "tibi")),
    "mono": ("Courier New", ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
             ("cour", "cobo", "coit", "cobi")),
}
_STYLE_WORDS = ("", " gras", " italique", " gras italique")

# Step 37: the same families on a Mac, under the names macOS gives their files, looked for in
# these folders in turn (that of the system, then those where Office or the user installs fonts).
MAC_FONT_DIRS = ("/System/Library/Fonts/Supplemental", "/Library/Fonts",
                 os.path.join(os.path.expanduser("~"), "Library", "Fonts"))
MAC_FILES = {
    family: tuple(f"{shown}{style}.ttf" for style in ("", " Bold", " Italic", " Bold Italic"))
    for family, shown in (("sans", "Arial"), ("serif", "Times New Roman"), ("mono", "Courier New"))
}


def font_file(key: str, style: int) -> str | None:
    """The file of the replacement font of family ``key`` and ``style`` on this computer, or None."""
    if sys.platform == "darwin":
        name = MAC_FILES[key][style]
        return next((p for p in (os.path.join(d, name) for d in MAC_FONT_DIRS) if os.path.isfile(p)), None)
    path = os.path.join(FONTS_DIR, FAMILIES[key][1][style])
    return path if os.path.isfile(path) else None

# PDF span flags of MuPDF.
FLAG_ITALIC = 2
FLAG_SERIF = 4
FLAG_MONO = 8
FLAG_BOLD = 16

_SPACES = {" ": "\xa0", "\xa0": " "}


def strip_prefix(name: str) -> tuple[str, bool]:
    """Return the font name without its subset prefix, and whether it had one."""
    name = name or ""
    if _PREFIX.match(name):
        return name[7:], True
    return name, False


def _norm(name: str) -> str:
    n = re.sub(r"[^a-z0-9]", "", strip_prefix(name)[0].lower())
    for suffix in ("mt", "ps", "regular", "roman", "normal"):
        if n.endswith(suffix) and len(n) > len(suffix):
            n = n[: -len(suffix)]
    return n


def describe(page: pymupdf.Page, span: dict) -> dict:
    """Name (no prefix), partial flag and font entry of a span."""
    shown, partial = strip_prefix(span.get("font", ""))
    wanted = _norm(span.get("font", ""))
    matches = [f for f in page.get_fonts(full=True) if f[3] and _norm(f[3]) == wanted]
    # Several objects of the same name: prefer the one of the page itself.
    matches.sort(key=lambda f: f[6] != 0)
    entry = matches[0] if matches else None
    if entry is not None and _PREFIX.match(entry[3]):
        partial = True
    # what the user reads: the BaseFont of the font object, whole or subset alike (B30 of
    # step 25: the span of a whole font gives the PostScript name of its file instead)
    readable = strip_prefix(entry[3])[0] if entry is not None else shown
    return {"name": shown, "partial": partial, "entry": entry, "readable": readable or shown}


@dataclass
class FontPlan:
    """How a text will be written: which font, and how its codes are built."""

    kind: str  # "resource" (font object of the page), "base14", "buffer"
    name: str  # name of the font that writes, as shown to the user
    original: str  # name of the original font (without prefix), "" if none
    substituted: bool
    resource: str | None = None  # kind "resource": its name in the page resources
    xref: int = 0  # kind "resource": the font object
    code: str | None = None  # kind "base14": helv, tiro...
    buffer: bytes | None = None  # kind "buffer": font file
    font: pymupdf.Font | None = None  # metrics (base14, buffer)
    cids: dict = field(default_factory=dict)  # kind "resource": char -> CID
    widths: dict = field(default_factory=dict)  # kind "resource": CID -> width / 1000
    default_width: float = 1.0
    code_digits: int = 4  # kind "resource": 2 for a simple font (one byte codes)

    def width(self, text: str, size: float) -> float:
        if self.kind == "resource":
            return sum(self.widths.get(self.cids[c], self.default_width) for c in text) * size
        return self.font.text_length(text, fontsize=size)

    def encode(self, text: str) -> str:
        if self.kind == "resource":
            return "".join(f"{self.cids[c]:0{self.code_digits}x}" for c in text)
        if self.kind == "base14":
            return text.encode("cp1252").hex()
        return "".join(f"{self.font.has_glyph(ord(c)):04x}" for c in text)

    def read(self, text: str) -> str:
        """``text`` as the page reads it back: a glyph the embedded font shares with
        other code points reads as the one its ``ToUnicode`` names (U+202F of Arial
        reads U+2009, never a format character such as U+00AD)."""
        if self.kind != "buffer":
            return text
        reads = _glyph_reads(self.buffer)
        return "".join(chr(reads.get(self.font.has_glyph(ord(c)), ord(c))) for c in text)


def _resolve(doc: pymupdf.Document, xref: int, key: str) -> str | None:
    kind, value = doc.xref_get_key(xref, key)
    if kind == "null":
        return None
    if kind == "xref":
        try:
            return doc.xref_object(int(value.split()[0]), compressed=True)
        except Exception:  # noqa: BLE001 - a dangling reference reads as absent
            return None
    return value


_W_ENTRIES = 65536  # most widths of a /W array: one per two byte code


_W_TOKEN = re.compile(r"\d{1,10}\s+\d{1,10}\s+R|\[|\]|[^\s\[\]]+")


def _parse_widths(text: str | None, doc: pymupdf.Document | None = None) -> dict | None:
    """CID -> width / 1000 of a ``/W`` array, read in linear time; None when the array is out
    of the PDF grammar (``c [w1 w2 ...]`` or ``c1 c2 w``, codes whole and not negative): a
    malformed number (B70), a nested or unclosed bracket (B76), a range ``c1 c2 w`` with
    ``c2 < c1``, or more than ``_W_ENTRIES`` widths in all. The font is then not reused.
    A sub-array or a number may be an indirect reference of ``doc`` (B80), each object read
    once and one level deep: a reference to a reference, or to no object, is None. A string
    ``( ... )`` is out of the grammar (B82: its digits were read as a reference), and an object
    number of more than 10 digits is no reference."""
    if not text:
        return {}
    if "(" in text:
        return None
    tokens = _W_TOKEN.findall(text)
    if len(tokens) < 2 or tokens[0] != "[" or tokens[-1] != "]":
        return None
    objects: dict = {}

    def target(token: str) -> str | None:
        """The object an indirect reference names, read once; any other token as it is."""
        ref = _REF.fullmatch(token)
        if not ref:
            return token
        n = int(ref.group(1))
        if n not in objects:
            try:
                obj = doc.xref_object(n, compressed=True).strip() if doc is not None else ""
            except Exception:  # noqa: BLE001 - a dangling reference reads as no object
                obj = ""
            objects[n] = obj if obj and "(" not in obj and not _REF.fullmatch(obj) else None
        return objects[n]

    expanded: list = []
    for token in tokens[1:-1]:
        obj = target(token)
        if obj is None or len(expanded) > 4 * _W_ENTRIES:  # 4 tokens at most per width
            return None
        if obj is token or not obj.startswith("["):
            expanded.append(obj)
        else:  # a sub-array by reference: its own references are numbers, never spread again
            inner = [target(t) for t in _W_TOKEN.findall(obj)]
            if None in inner:
                return None
            expanded.extend(inner)
    tokens = expanded
    values = [None if t in ("[", "]") else _token_number(t) for t in tokens]

    def code(v) -> bool:
        return v is not None and v >= 0 and v == int(v)

    widths: dict = {}
    count, i = 0, 0
    while i < len(tokens):
        if not code(values[i]):
            return None
        first = int(values[i])
        if i + 1 < len(tokens) and tokens[i + 1] == "[":
            j = i + 2
            while j < len(tokens) and values[j] is not None and count + j - i - 2 < _W_ENTRIES:
                widths[first + j - i - 2] = values[j] / 1000
                j += 1
            count += j - i - 2
            if j == len(tokens) or tokens[j] != "]":
                return None  # unclosed, a bracket opened inside, or too many widths
            i = j + 1
        elif i + 2 < len(tokens) and code(values[i + 1]) and values[i + 2] is not None:
            last = int(values[i + 1])
            count += last - first + 1
            if last < first or count > _W_ENTRIES:
                return None
            w = values[i + 2] / 1000
            widths.update(dict.fromkeys(range(first, last + 1), w))
            i += 3
        else:
            return None
    return widths


def _utf16(hexdigits: str) -> str:
    try:
        return bytes.fromhex(hexdigits).decode("utf-16-be")
    except (ValueError, UnicodeDecodeError):
        return ""


_CODE_DIGITS = 8  # a character code has 4 bytes at most: a longer hex string is no code (B82)


def _parse_tounicode(data: bytes) -> dict:
    """char -> code of a ToUnicode CMap (single characters only)."""
    text = data.decode("latin-1")
    reverse: dict = {}

    def add(code: int, chars: str) -> None:
        if len(chars) == 1 and chars not in reverse:
            reverse[chars] = code

    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            if len(src) <= _CODE_DIGITS:
                add(int(src, 16), _utf16(dst))
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, rest in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", block):
            if len(lo) > _CODE_DIGITS or len(hi) > _CODE_DIGITS:
                continue
            lo_i, hi_i = int(lo, 16), int(hi, 16)
            if hi_i - lo_i > 65535:
                continue
            if rest.startswith("["):
                for k, dst in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", rest)):
                    add(lo_i + k, _utf16(dst))
            else:
                start = _utf16(rest[1:-1])
                if len(start) == 1:
                    for k in range(hi_i - lo_i + 1):
                        cp = ord(start) + k
                        if cp < 0x110000 and not 0xD800 <= cp <= 0xDFFF:
                            add(lo_i + k, chr(cp))
    return reverse


def _is_blank(c: str) -> bool:
    return c.isspace() or c in "\xa0  "


def _letter(chars: dict, c: str):
    """The key of ``chars`` that draws ``c`` (a space and a no break space share a glyph)."""
    if c in chars:
        return c
    if c in _SPACES and _SPACES[c] in chars:
        return _SPACES[c]
    return None


_PROBE_SIZE = 20.0
_PROBE_COLUMNS = 10


def _same_letter(read: str, c: str) -> bool:
    return read == c or (c in _SPACES and read == _SPACES[c])


def _equivalent(read: str, c: str) -> bool:
    """Whether ``read`` is ``c`` or its compatibility equivalent (NFKC): a search for
    the typed letter still finds what the page reads."""
    return _same_letter(read, c) or (unicodedata.normalize("NFKC", read)
                                     == unicodedata.normalize("NFKC", c))


def _draws(plan: "FontPlan", text: str, source: pymupdf.Document | None = None) -> bool:
    """Whether MuPDF draws every letter of ``text`` written by ``plan`` as ``write`` does.

    On a page of a throwaway document, the font of ``plan`` is installed (a font
    object of ``source`` for the kind "resource", copied with what it refers to)
    and each letter is shown alone, by its codes of ``plan.encode``. The text
    trace of MuPDF then gives the glyph each code reaches and the letter it reads
    back: glyph 0 (``.notdef``, a box) or another letter is a missing letter. The
    rendering gives the ink: a letter but blanks whose cell stays white is missing
    too (a subset that emptied the glyph). No outline is read by hand, so every
    font format is judged the same way.
    """
    letters = list(dict.fromkeys(text))
    if not letters:
        return True
    size, cell = _PROBE_SIZE, 3 * _PROBE_SIZE
    rows = math.ceil(len(letters) / _PROBE_COLUMNS)
    probe = pymupdf.open()
    try:
        page = probe.new_page(width=_PROBE_COLUMNS * cell, height=rows * cell)
        if plan.kind == "resource":
            src = pymupdf._as_pdf_document(source)
            copied = mupdf.pdf_graft_object(pymupdf._as_pdf_document(probe),
                                            mupdf.pdf_new_indirect(src, plan.xref, 0))
            _add_font_resource(page, plan.resource, mupdf.pdf_to_num(copied))
            resource = plan.resource
        else:
            resource = install(page, plan)
        cells, ops = [], []
        for i, c in enumerate(letters):
            x0, top = (i % _PROBE_COLUMNS) * cell, (i // _PROBE_COLUMNS) * cell
            cells.append(pymupdf.Rect(x0, top, x0 + cell, top + cell))
            ops.append(f"BT /{resource} {size} Tf 1 0 0 1 {x0 + size / 2} "
                       f"{rows * cell - top - 2 * size} Tm <{plan.encode(c)}> Tj ET")
        xref = probe.get_new_xref()
        probe.update_object(xref, "<<>>")
        probe.update_stream(xref, "\n".join(ops).encode("ascii"))
        probe.xref_set_key(page.xref, "Contents", f"{xref} 0 R")
        drawn = [ch for span in page.get_texttrace() for ch in span["chars"]]
        if len(drawn) != len(letters):
            return False
        for c, (ucs, gid, _origin, _bbox) in zip(letters, drawn):
            if not _equivalent(plan.read(c), c):
                return False  # the glyph reads as another letter (U+2215 of Arial: U+2044)
            if gid <= 0 or not _same_letter(chr(ucs) if ucs >= 0 else "", plan.read(c)):
                return False
        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False)
        samples, stride = pix.samples, pix.stride
        for c, r in zip(letters, cells):
            if _is_blank(c):
                continue
            if all(v == 255 for y in range(int(r.y0), int(r.y1))
                   for v in samples[y * stride + int(r.x0): y * stride + int(r.x1)]):
                return False
        return True
    except Exception:  # a font MuPDF cannot load or draw cannot write either
        return False
    finally:
        probe.close()


_NUMBER_LENGTH = 32  # no sane number of a font dictionary is longer
_REF = re.compile(r"(\d{1,10})\s+\d{1,10}\s+R")  # a longer object number is no reference (B82)
_REF_OR_TOKEN = re.compile(r"\d{1,10}\s+\d{1,10}\s+R|[^\s\[\]]+")


def _token_number(text: str) -> float | None:
    """A PDF number token (sign, digits, at most one point; no exponent, ``nan``, ``inf``,
    ``_`` nor space), read in linear time; None for anything else, or for a token longer
    than ``_NUMBER_LENGTH`` (B70: a backtracking pattern took seconds on a long digit run)."""
    body = text[1:] if text[:1] in ("+", "-") else text
    if (len(text) > _NUMBER_LENGTH or body in ("", ".") or body.count(".") > 1
            or any(c not in "0123456789." for c in body)):
        return None
    return float(text)


def _pdf_number(doc: pymupdf.Document, text: str | None) -> float | None:
    """A number of a PDF object, read through one indirect reference; None for anything else."""
    text = (text or "").strip()
    ref = _REF.fullmatch(text)
    if ref:
        try:
            text = doc.xref_object(int(ref.group(1)), compressed=True).strip()
        except Exception:  # noqa: BLE001 - a dangling reference is no number
            return None
    return _token_number(text)


def _simple_widths(doc: pymupdf.Document, xref: int, codes) -> dict | None:
    """Code -> width / 1000 of each code of ``codes`` in a simple font (``/Widths`` from
    ``/FirstChar`` to ``/LastChar``, each value read through its indirect reference), or
    None when one of them is missing, malformed, out of range or not positive: the font is
    then not reused, as a width measured wrong scatters or refuses the paragraph (B66, B67)."""
    first = _pdf_number(doc, _resolve(doc, xref, "FirstChar"))
    last = _pdf_number(doc, _resolve(doc, xref, "LastChar"))
    array = (_resolve(doc, xref, "Widths") or "").strip()
    if (first is None or last is None or first != int(first) or first < 0 or last < first
            or not (array.startswith("[") and array.endswith("]"))):
        return None
    items = _REF_OR_TOKEN.findall(array[1:-1])
    widths = {}
    for code in set(codes):
        i = code - int(first)
        width = _pdf_number(doc, items[i]) if 0 <= i < len(items) and code <= last else None
        if width is None or width <= 0:
            return None
        widths[code] = width / 1000
    return widths


def _resource_plan(doc: pymupdf.Document, entry: tuple, text: str, name: str):
    """The font object of the page itself, reused through its ``ToUnicode`` table: an
    ``Identity-H`` Type 0 font (two byte codes) or a simple TrueType or Type 1 font (one
    byte codes, as a subset font of ReportLab writes them: B60 of step 23)."""
    xref, ext, ftype, _base, res_name, encoding, referencer = entry
    simple = ftype in ("TrueType", "Type1", "MMType1")
    if referencer != 0 or not (simple or ftype == "Type0" and encoding == "Identity-H"):
        return None
    kind, value = doc.xref_get_key(xref, "ToUnicode")
    if kind != "xref":
        return None
    reverse = _parse_tounicode(doc.xref_stream(int(value.split()[0])) or b"")
    cids = {}
    for c in text:
        key = _letter(reverse, c)
        if key is None or simple and reverse[key] > 0xFF:
            return None
        cids[c] = reverse[key]
    if simple:
        widths, default = _simple_widths(doc, xref, cids.values()), 0.0
        if widths is None:
            return None
    else:
        desc = _resolve(doc, xref, "DescendantFonts") or ""
        found = re.search(r"(?<!\d)(\d{1,10})\s+0\s+R", desc) if "(" not in desc else None
        if not found:
            return None
        desc_xref = int(found.group(1))
        widths = _parse_widths(_resolve(doc, desc_xref, "W"), doc)
        if widths is None:
            return None
        dw = _token_number((_resolve(doc, desc_xref, "DW") or "").strip())
        default = dw / 1000 if dw is not None else 1.0
    plan = FontPlan("resource", name, name, False, resource=res_name, xref=xref, cids=cids,
                    widths=widths, default_width=default, code_digits=2 if simple else 4)
    return plan if _draws(plan, text, doc) else None


def _has_all(font: pymupdf.Font, text: str, base14: bool = False) -> bool:
    for c in text:
        if base14:
            try:
                c.encode("cp1252")
            except UnicodeEncodeError:
                return False
        if not font.has_glyph(ord(c)):
            return False
    return True


def _base14_plan(code: str, text: str, name: str, original: str, substituted: bool):
    font = pymupdf.Font(code)
    if not _has_all(font, text, base14=True):
        return None
    plan = FontPlan("base14", name, original, substituted, code=code, font=font)
    return plan if _draws(plan, text) else None


def _buffer_plan(buffer: bytes, text: str, name: str, original: str, substituted: bool):
    try:
        font = pymupdf.Font(fontbuffer=buffer)
    except Exception:
        return None
    if not _has_all(font, text):
        return None
    plan = FontPlan("buffer", name, original, substituted, buffer=buffer, font=font)
    return plan if _draws(plan, text) else None


def family(flags: int, name: str = "") -> tuple[str, int]:
    """Family key ("sans", "serif", "mono") and style index (0 regular .. 3 bold italic)."""
    low = (name or "").lower()
    mono = bool(flags & FLAG_MONO) or any(w in low for w in ("courier", "mono", "consolas"))
    serif = bool(flags & FLAG_SERIF) or any(w in low for w in ("times", "serif", "roman", "georgia", "garamond"))
    serif = serif and "sans" not in low
    bold = bool(flags & FLAG_BOLD) or any(w in low for w in ("bold", "black", "heavy", "gras"))
    italic = bool(flags & FLAG_ITALIC) or any(w in low for w in ("italic", "oblique"))
    key = "mono" if mono else "serif" if serif else "sans"
    return key, (1 if bold else 0) + (2 if italic else 0)


def replacement(text: str, flags: int = 0, original: str = "") -> FontPlan:
    """The replacement font of the family of ``flags`` and ``original`` for ``text``."""
    key, style = family(flags, original)
    shown, files, codes = FAMILIES[key]
    shown += _STYLE_WORDS[style]
    path = font_file(key, style)
    plan = None
    if path:
        with open(path, "rb") as fh:
            plan = _buffer_plan(fh.read(), text, shown, original, True)
    else:
        code = codes[style]
        plan = _base14_plan(code, text, _BASE14_NAMES[code].title(), original, True)
    if plan is None:
        raise DocumentError("textedit_glyph_missing",
                            f"no font can draw {text!r} (original font {original!r})", status=422)
    return plan


def choose(page: pymupdf.Page, text: str, span: dict | None = None, flags: int = 0) -> FontPlan:
    """The font that writes ``text``: the original one of ``span`` if it can, else a replacement."""
    if span is None:
        return replacement(text, flags)
    info = describe(page, span)
    name = info["name"]
    flags = span.get("flags", flags)
    entry = info["entry"]
    doc = page.parent
    if entry is not None:
        xref, ext, ftype, basefont = entry[0], entry[1], entry[2], entry[3]
        code = BASE14.get(strip_prefix(basefont)[0].lower())
        if ext == "n/a" and code and ftype in ("Type1", "MMType1"):
            plan = _base14_plan(code, text, name, name, False)
            if plan is not None:
                return plan
        elif ext != "n/a":
            plan = _resource_plan(doc, entry, text, name)
            if plan is not None:
                return plan
            try:
                buffer = doc.extract_font(xref)[3]
            except Exception:
                buffer = b""
            if buffer:
                plan = _buffer_plan(buffer, text, name, name, False)
                if plan is not None:
                    return plan
    return replacement(text, flags, name)


def install(page: pymupdf.Page, plan: FontPlan) -> str:
    """Make the font of ``plan`` available on ``page``; return its resource name."""
    if plan.kind == "resource":
        return plan.resource
    kept = _installed(page, plan)
    if kept is not None:
        return kept
    taken = {f[4] for f in page.get_fonts(full=True)}
    n = 0
    while f"E04F{n}" in taken:
        n += 1
    name = f"E04F{n}"
    if plan.kind == "base14":
        # A font object of our own under a name of our own: insert_font("helv")
        # would reuse a "helv" of a form XObject that the page resources lack.
        doc = page.parent
        xref = doc.get_new_xref()
        doc.update_object(xref, f"<< /Type /Font /Subtype /Type1 /BaseFont "
                                f"/{_BASE14_POSTSCRIPT[plan.code]} /Encoding /WinAnsiEncoding >>")
        _add_font_resource(page, name, xref)
        return name
    doc = page.parent
    known = doc.xref_length()
    xref = page.insert_font(fontname=name, fontbuffer=plan.buffer)
    if xref >= known:  # a font object of its own (MuPDF shares one per font file)
        kind, value = doc.xref_get_key(xref, "ToUnicode")
        if kind == "xref":
            data = _tounicode(plan.buffer)
            if data:
                doc.update_stream(int(value.split()[0]), data)
    return name


_INSTALLED = re.compile(r"E04F\d+")


def _installed(page: pymupdf.Page, plan: FontPlan) -> str | None:
    """The name of a font that ``install`` already put in the own resources of ``page`` for
    the same font as ``plan`` (B32 of step 25: each write added one more), else None.

    Only an ``E04F`` name is reused, and only when its object is the one ``install`` writes:
    for a Base 14 plan, the bare dictionary of that ``BaseFont`` in ``WinAnsiEncoding``; for
    a font file, an ``Identity-H`` font embedding that very file with the ``ToUnicode`` of
    ``_tounicode``."""
    doc = page.parent
    for xref, ext, ftype, basefont, name, encoding, referencer in page.get_fonts(full=True):
        if referencer != 0 or not _INSTALLED.fullmatch(name):
            continue
        if plan.kind == "base14":
            wanted = (f"<</Type/Font/Subtype/Type1/BaseFont/{_BASE14_POSTSCRIPT[plan.code]}"
                      f"/Encoding/WinAnsiEncoding>>")
            if ext == "n/a" and doc.xref_object(xref, compressed=True) == wanted:
                return name
        elif ftype == "Type0" and encoding == "Identity-H":
            kind, value = doc.xref_get_key(xref, "ToUnicode")
            try:
                same = (kind == "xref" and doc.extract_font(xref)[3] == plan.buffer
                        and doc.xref_stream(int(value.split()[0])) == _tounicode(plan.buffer))
            except Exception:  # noqa: BLE001 - a font MuPDF cannot read is not reused
                same = False
            if same:
                return name
    return None


_READS: dict = {}  # sha256 of a font file -> {glyph: code point its ToUnicode reads}


def _glyph_reads(buffer: bytes) -> dict:
    """Glyph -> the code point that the ``ToUnicode`` of ``install`` reads for it."""
    digest = hashlib.sha256(buffer).hexdigest()
    if digest not in _READS:
        if len(_READS) >= 8:
            _READS.clear()
        font = pymupdf.Font(fontbuffer=buffer)
        best: dict = {}
        for cp in font.valid_codepoints():
            gid = font.has_glyph(cp)
            if gid <= 0:
                continue
            # a format, control or private character reads worse than a plain one
            rank = (unicodedata.category(chr(cp)) in ("Cf", "Cc", "Co", "Cs"), cp)
            if gid not in best or rank < best[gid]:
                best[gid] = rank
        _READS[digest] = {gid: cp for gid, (_bad, cp) in best.items()}
    return _READS[digest]


def _tounicode(buffer: bytes) -> bytes:
    """``ToUnicode`` CMap of a font embedded by ``install`` (Identity-H, CID = glyph)."""
    reads = _glyph_reads(buffer)
    if not reads:
        return b""
    entries = [f"<{gid:04x}> <{chr(cp).encode('utf-16-be').hex()}>"
               for gid, cp in sorted(reads.items())]
    blocks = []
    for i in range(0, len(entries), 100):
        chunk = entries[i:i + 100]
        blocks.append(f"{len(chunk)} beginbfchar\n" + "\n".join(chunk) + "\nendbfchar")
    return ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo <</Registry(Adobe)/Ordering(UCS)/Supplement 0>> def\n"
            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
            + "\n".join(blocks)
            + "\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n").encode("ascii")


_BASE14_POSTSCRIPT = {
    "helv": "Helvetica", "hebo": "Helvetica-Bold", "heit": "Helvetica-Oblique",
    "hebi": "Helvetica-BoldOblique", "tiro": "Times-Roman", "tibo": "Times-Bold",
    "tiit": "Times-Italic", "tibi": "Times-BoldItalic", "cour": "Courier",
    "cobo": "Courier-Bold", "coit": "Courier-Oblique", "cobi": "Courier-BoldOblique",
}


def _add_font_resource(page: pymupdf.Page, name: str, font_xref: int) -> None:
    """Add ``/name font_xref 0 R`` to the /Font resources of ``page``."""
    doc = page.parent
    kind, value = doc.xref_get_key(page.xref, "Resources")
    if kind == "null":
        # Resources inherited from the page tree: let PyMuPDF give the page its own.
        page.insert_font(fontname="helv")
        kind, value = doc.xref_get_key(page.xref, "Resources")
    owner, prefix = (int(value.split()[0]), "") if kind == "xref" else (page.xref, "Resources/")
    fkind, fvalue = doc.xref_get_key(owner, prefix + "Font")
    if fkind == "xref":
        doc.xref_set_key(int(fvalue.split()[0]), name, f"{font_xref} 0 R")
    else:
        doc.xref_set_key(owner, f"{prefix}Font/{name}", f"{font_xref} 0 R")
