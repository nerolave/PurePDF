"""Defect B10 of step 04: the search of point 15 for the old word found nothing, even before.

PyMuPDF writes the strings of text operators in hexadecimal (``[<466f72...>]TJ``),
and for an Identity-H font in glyph codes: looking for the word in latin-1 or
UTF-16 in the decompressed streams found nothing in the original file either.

Here every string shown by ``Tj``, ``TJ``, ``'`` and ``"`` of every stream of the
file (literal and hexadecimal) is decoded with the font selected by ``Tf``: its
codes (two bytes for a Type0 font, one otherwise) are read through the font's
``ToUnicode`` table when it has one, else as WinAnsi. The test proves first that
this reading finds the old word in the original file, then that it no longer finds
it in the file saved after the correction and opened again, and finds the new one.
"""

from __future__ import annotations

import re

import pymupdf
import pytest

from app.engine import document, textedit
from fixtures import e04_pdfs

NEW = "Avoir"
CASES = ["base14", "arial_full", "arial_subset", "decorated", "xobject"]

_TOKEN = re.compile(rb"""
    (?P<lit>\()                                 # literal string, read apart
  | <(?P<hex>[0-9A-Fa-f\s]*)>                    # hexadecimal string
  | (?P<dict><<|>>)
  | (?P<name>/[^\s/\[\]()<>{}%]*)
  | (?P<arr>[\[\]])
  | (?P<num>[-+]?(?:\d+\.?\d*|\.\d+))
  | (?P<op>[A-Za-z'"*]+)
  | (?P<skip>%[^\r\n]*|\s+|.)
""", re.X | re.S)
_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def _literal(data: bytes, i: int) -> tuple[bytes, int]:
    """The bytes of the literal string opening at ``data[i - 1]``, and the index after it."""
    out, depth = bytearray(), 1
    while i < len(data):
        c = data[i:i + 1]
        if c == b"\\":
            nxt = data[i + 1:i + 2]
            octal = re.match(rb"[0-7]{1,3}", data[i + 1:i + 4])
            if octal:
                out.append(int(octal.group(), 8) & 0xFF)
                i += 1 + len(octal.group())
                continue
            if nxt in (b"\r", b"\n"):
                i += 2 + (data[i + 1:i + 3] == b"\r\n")
                continue
            out += _ESCAPES.get(nxt, nxt)
            i += 2
            continue
        if c == b"(":
            depth += 1
        elif c == b")":
            depth -= 1
            if depth == 0:
                return bytes(out), i + 1
        out += c
        i += 1
    return bytes(out), i


def shown_strings(data: bytes) -> list[tuple[str, bytes]]:
    """(font resource name, bytes) of each string a text operator of ``data`` shows."""
    out, font, operands, i = [], "", [], 0
    while i < len(data):
        m = _TOKEN.match(data, i)
        i = m.end()
        if m.group("lit") is not None:
            s, i = _literal(data, i)
            operands.append(s)
        elif m.group("hex") is not None:
            digits = re.sub(rb"\s", b"", m.group("hex"))
            operands.append(bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode()))
        elif m.group("name") is not None:
            operands.append(m.group("name")[1:].decode("latin-1"))
        elif m.group("op") is not None:
            op = m.group("op").decode()
            if op == "Tf":
                names = [o for o in operands if isinstance(o, str)]
                font = names[-1] if names else font
            elif op in ("Tj", "TJ", "'", '"'):
                out += [(font, o) for o in operands if isinstance(o, bytes)]
            operands = []
    return out


def _utf16(hexdigits: str) -> str:
    try:
        return bytes.fromhex(hexdigits).decode("utf-16-be")
    except ValueError:
        return ""


def to_unicode(data: bytes) -> dict:
    """code -> text of a ToUnicode CMap."""
    text, table = data.decode("latin-1"), {}
    for block in re.findall(r"beginbfchar(.*?)endbfchar", text, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            table[int(src, 16)] = _utf16(dst)
    for block in re.findall(r"beginbfrange(.*?)endbfrange", text, re.S):
        for lo, hi, rest in re.findall(
                r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", block):
            lo, hi = int(lo, 16), int(hi, 16)
            if rest.startswith("["):
                for k, dst in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", rest)):
                    table[lo + k] = _utf16(dst)
            else:
                start = _utf16(rest[1:-1])
                for k in range(min(hi - lo, 65535) + 1):
                    table[lo + k] = start[:-1] + chr(ord(start[-1]) + k) if start else ""
    return table


def _font_reader(doc: pymupdf.Document, xref: int):
    """Function bytes -> text for the font object ``xref``."""
    two = doc.xref_get_key(xref, "Subtype")[1] == "/Type0"
    kind, value = doc.xref_get_key(xref, "ToUnicode")
    table = to_unicode(doc.xref_stream(int(value.split()[0]))) if kind == "xref" else None

    def read(raw: bytes) -> str:
        if two:
            codes = [int.from_bytes(raw[k:k + 2], "big") for k in range(0, len(raw) - 1, 2)]
        else:
            codes = list(raw)
        if table is not None:
            return "".join(table.get(c, "�") for c in codes)
        return bytes(codes).decode("cp1252", errors="replace") if not two else "�" * len(codes)
    return read


def _fonts_of(doc: pymupdf.Document, owner: int) -> dict:
    """Resource name -> font xref of the /Resources of the object ``owner``."""
    kind, value = doc.xref_get_key(owner, "Resources/Font")
    if kind == "xref":
        value = doc.xref_object(int(value.split()[0]), compressed=True)
    elif kind != "dict":
        return {}
    return {name: int(x) for name, x in re.findall(r"/([^\s/\[\]()<>]+)\s+(\d+)\s+0\s+R", value)}


def decoded_streams(doc: pymupdf.Document) -> dict:
    """xref -> text shown by the text operators of each stream of the file.

    A page content stream reads its fonts in the page resources, a form XObject in
    its own; any other stream in the fonts of every page and XObject (by name).
    """
    owners = {}
    for page in doc:
        for x in page.get_contents():
            owners[x] = page.xref
    for x in range(1, doc.xref_length()):
        if doc.xref_get_key(x, "Subtype")[1] == "/Form":
            owners[x] = x
    every = {}
    for owner in set(owners.values()):
        every.update(_fonts_of(doc, owner))
    out = {}
    for x in range(1, doc.xref_length()):
        if not doc.xref_is_stream(x):
            continue
        fonts = _fonts_of(doc, owners[x]) if x in owners else every
        readers = {}
        text = []
        for name, raw in shown_strings(doc.xref_stream(x) or b""):
            if name not in fonts:
                text.append(raw.decode("cp1252", errors="replace"))
                continue
            if name not in readers:
                readers[name] = _font_reader(doc, fonts[name])
            text.append(readers[name](raw))
        out[x] = "".join(text)
    return out


def holding(doc: pymupdf.Document, word: str) -> list:
    return [x for x, text in decoded_streams(doc).items() if word in text]


def _center(word: str) -> list:
    with document.locked() as doc:
        r = pymupdf.Rect([w for w in doc[0].get_text("words") if w[4] == word][0][:4])
    return [(r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2]


@pytest.mark.parametrize("name", CASES)
def test_point15_saved_streams_no_longer_show_the_old_word(name, tmp_path):
    build, word, _page = e04_pdfs.CASES[name]
    data = build()
    original = pymupdf.open("pdf", data)
    # The reading must first find the old word where it is written.
    assert holding(original, word), decoded_streams(original)
    assert not holding(original, NEW)

    document.open_bytes(data, name=f"{name}.pdf")
    textedit.replace(0, [_center(word)], NEW, document.info()["revision"])
    target = tmp_path / "out.pdf"
    document.save(str(target))
    saved = pymupdf.open(str(target))
    assert not holding(saved, word), [decoded_streams(saved)[x] for x in holding(saved, word)]
    assert holding(saved, NEW), decoded_streams(saved)
    text = saved[0].get_text()
    assert word not in text and NEW in " ".join(text.split())
