"""Structure of the open document (step 06): read what the panel shows, change the
metadata, apply or remove the pending redactions, set or remove a password.

* ``describe()``: metadata, dates, protection, pending redactions, bookmarks, fonts
  and objects of the document, with the ``revision`` they were read at.
* ``set_metadata(values, revision)``: the six Info fields, and the same values in
  the XMP stream when the document has one (that stream is edited, never removed
  nor created). Undoable (``document.apply``).
* ``apply_redactions(page, revision)`` and ``remove_redactions(page, revision)``:
  one page (0 based) or every page (``page`` None). Undoable.
* ``leftovers()`` and ``remove_leftovers(revision)``: what a redaction does not reach (metadata,
  bookmarks, attached files), told to the user, and its removal. Undoable.
* Step 51: ``marks()``, ``add_marks(items, revision, gesture)``, ``change_mark(page, xref,
  rect, revision, gesture)`` and ``delete_mark(page, xref, revision)``: the marks of
  redaction posed by the application (black Redact annotations), each call one undoable
  step; ``find(kinds, text)``: « Chercher et masquer », read only (see their section).
* ``protect(password, confirmation, path, overwrite, revision, current_owner_password)``
  and ``unprotect(path, overwrite, revision, current_owner_password)``: write the
  document to ``path`` with or without a password (AES 256, the password opening it
  and owning it), then open the written file in its place. They need a document
  without unsaved change, not signed, and, when it is protected, opened by its owner
  password and that password given again in ``current_owner_password``, checked as
  ``write_settings`` checks it (step 20, B12: no protection is removed or replaced
  without the owner password, even one set in the same session).
* ``write_settings(settings, path, overwrite, revision)`` (step 13, task
  « Protection », route ``POST /api/structure/write``): write the document to
  ``path`` with the settings of the task, then open the written file in its place.
  ``settings`` is ``{opening, permissions, owner, current_owner_password,
  watermark}``:

  - ``opening``: ``{mode: "none" | "keep" | "new", password, confirmation}``, the
    opening password of the file written: none, the current one (only when the
    application knows it, ``protection().user_password_known`` with an opening
    password), or a new one (1 to 40 printable ASCII characters, twice the same).
  - ``permissions``: ``{print, copy, modify, annotate}``, four booleans. An
    unchecked one takes its flags out of the permissions written (``PERMISSIONS``
    below); ``PDF_PERM_ACCESSIBILITY`` always stays.
  - ``owner``: ``{password, confirmation}``, the new owner password (« mot de passe
    des droits »), required as soon as one permission is false, distinct from the
    opening password; ignored when every permission is true (the file then has an
    owner password only when it has an opening one, the same, as ``protect`` does).
  - ``current_owner_password``: required whenever the document is protected (an
    opening password, or restrictions only), even when the application knows its
    owner password: the current owner password, or the single password when both
    are the same. Checked once, by ``authenticate`` of PyMuPDF, against the file
    the document was opened from (bit 4 of the answer): its bytes as read at the
    opening or written by the last save or write (``document.source()``), never the
    file now at its path, which may have been replaced on the disk since; missing
    (``structure_owner_password_required``) or wrong
    (``structure_wrong_owner_password``), nothing is written. Never tried twice,
    never guessed. A document without protection needs none.
  - ``watermark``: null, or ``{text, size, color, opacity, angle, pages}``: 1 to 60
    characters, 8 to 200 pt, ``"#rrggbb"``, 5 to 100 (%), -180 to 180 (degrees,
    counterclockwise as the page is shown), ``"all"`` or a list such as
    ``"1-3, 5"`` (pages numbered from 1). Drawn on the working copy written, never
    on the open document: real text in an embedded font (Arial, read back exactly
    through its ``ToUnicode`` table), centred on the page as shown, its opacity in
    an ``ExtGState``.

  After a write under two distinct passwords (or restrictions only), the open
  document declares them (``document.declare_encryption``): a later « Enregistrer »
  keeps both passwords and the permissions. ``protection()`` also gives
  ``permissions`` (the four booleans, read from the ``/P`` of the file),
  ``has_opening_password`` and ``owner_password_needed``.

Every write takes the ``revision`` read by the page and is refused with
``structure_stale`` when the document changed since. Errors are
``DocumentError`` with a ``structure_...`` code; no password ever appears in a
detail, a log or a reply.

Private state read (never written): ``document._s.encryption`` tells which
passwords opened the document; the base keeps it out of ``info()``. The bytes an
owner password is checked against come from ``document.source()``, and so do the
state of protection shown (passwords that differ, ``/P``) and the ``/P`` declared
after a write (the bytes ``_emit`` wrote): no state of protection is read from
the file at a path, which may have been replaced on the disk (B13).
"""

from __future__ import annotations

import bisect
import contextlib
import io
import math
import os
import re
import sys
import tempfile
import threading
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any

import pymupdf

from app.engine import document, fonts, textedit
from app.engine.document import DocumentError

FIELDS = ("title", "author", "subject", "keywords", "creator", "producer")
MAX_FIELD = 1000
# AES 256 takes 127 bytes, but Document.save of PyMuPDF refuses a password longer
# than 40 characters: a longer one would make every later save of the file fail.
MAX_PASSWORD = 40
# Refusal of /api/textedit/replace on a scan word (step 06, point 18); its French
# message lives in structure.js, owned by this step.
SCAN_WORD_REFUSAL = "textedit_scan_word"

_RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
_XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
_NS = {
    "dc": "http://purl.org/dc/elements/1.1/",
    "pdf": "http://ns.adobe.com/pdf/1.3/",
    "xmp": "http://ns.adobe.com/xap/1.0/",
}
# Info key -> (namespace, property, array kind or None for a simple text).
_XMP_PLACES = {
    "title": ("dc", "title", "Alt"),
    "author": ("dc", "creator", "Seq"),
    "subject": ("dc", "description", "Alt"),
    "keywords": ("pdf", "Keywords", None),
    "creator": ("xmp", "CreatorTool", None),
    "producer": ("pdf", "Producer", None),
}
_METHOD_NAMES = {
    pymupdf.PDF_ENCRYPT_AES_256: "AES 256 bits",
    pymupdf.PDF_ENCRYPT_AES_128: "AES 128 bits",
    pymupdf.PDF_ENCRYPT_RC4_128: "RC4 128 bits",
    pymupdf.PDF_ENCRYPT_RC4_40: "RC4 40 bits",
}
# The four boxes of the task « Protection » (step 13) and the flags each one carries.
PERMISSIONS = {
    "print": pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ,
    "copy": pymupdf.PDF_PERM_COPY,
    "modify": pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ASSEMBLE,
    "annotate": pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM,
}
ALL_PERMISSIONS = 4095  # every right, as ``protect`` writes it
# Bounds of the watermark (recipe 13, point 7).
WATERMARK_MAX_TEXT = 60
WATERMARK_SIZE = (8, 200)
WATERMARK_OPACITY = (5, 100)
WATERMARK_ANGLE = (-180, 180)
# An owner password of a file made elsewhere may be longer than ours (AES 256: 127 bytes).
MAX_GIVEN_PASSWORD = 127
_SUBSET = re.compile(r"^[A-Z]{6}\+")
_DATE = re.compile(r"^D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?([Zz+-])?(\d{2})?'?(\d{2})?")


def _refuse(code: str, detail: str, status: int = 400) -> DocumentError:
    return DocumentError(code, detail, status=status)


def _readable(value):
    """``value`` with every unpaired surrogate replaced by U+FFFD, in every string it holds.

    A UTF-16 string of the file may hold half a character (``<FEFFD800>``): PyMuPDF
    returns it as a surrogate code point, which no JSON reply can encode (B30 of step 23).
    """
    if isinstance(value, str):
        return value.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    if isinstance(value, dict):
        return {k: _readable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_readable(v) for v in value]
    return value


def _check_revision(revision) -> None:
    """Under the document lock: ``revision`` must be the current one."""
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise _refuse("structure_bad_request", "revision must be an integer")
    if revision != document.info()["revision"]:
        raise _refuse("structure_stale", "the document changed since it was read", status=409)


# ---- reading ------------------------------------------------------------------------

def method_name(text: str | None) -> str | None:
    """French name of an encryption description of MuPDF ("Standard V5 R6 256-bit AES")."""
    t = (text or "").upper()
    kind = "AES" if "AES" in t else "RC4" if "RC4" in t else None
    bits = re.search(r"(\d+)-BIT", t)
    if kind is None:
        return "inconnue" if t else None
    return f"{kind} {bits.group(1)} bits" if bits else kind


def _pdf_date(text: str | None) -> str | None:
    """ISO form (local time of the date, offset kept) of a PDF date, or None."""
    m = _DATE.match(text or "")
    if not m:
        return None
    y, mo, d, h, mi, s, sign, oh, om = m.groups()
    iso = f"{y}-{mo or '01'}-{d or '01'}T{h or '00'}:{mi or '00'}:{s or '00'}"
    if sign in ("Z", "z"):
        iso += "Z"
    elif sign:
        iso += f"{sign}{oh or '00'}:{om or '00'}"
    return iso


def _file_permissions(doc: pymupdf.Document, inf: dict, enc: dict | None) -> int:
    """The ``/P`` permissions of the file: declared, else read from the bytes the
    document comes from (``document.source()``, never the file now at its path; no
    password needed for that entry), else what the opening read."""
    if enc and enc.get("declared"):
        return enc["permissions"]
    with contextlib.suppress(Exception):
        source = document.source()
        if source:  # the bytes opened, sent or read from a path (B29 of step 23)
            return _read_permissions(source)
    if enc and enc["user_pw"] != enc["owner_pw"]:
        return enc["permissions"]  # opened by the opening password: the file's own
    return doc.permissions if inf["unknown_owner"] else -4


# The flag that decides each box when a file is read: a file printable in low quality only
# (PRINT without PRINT_HQ, as other tools write it) still lets the user print.
_MAIN_FLAG = {
    "print": pymupdf.PDF_PERM_PRINT,
    "copy": pymupdf.PDF_PERM_COPY,
    "modify": pymupdf.PDF_PERM_MODIFY,
    "annotate": pymupdf.PDF_PERM_ANNOTATE,
}


def _permission_boxes(perm: int | None) -> dict:
    return {key: perm is None or bool(perm & flag) for key, flag in _MAIN_FLAG.items()}


def _protection(doc: pymupdf.Document, inf: dict) -> dict:
    enc = document._s.encryption  # read only, see the head of this module
    if enc and enc.get("declared"):
        method = method_name((doc.metadata or {}).get("encryption")) \
            or _METHOD_NAMES.get(enc["method"], "inconnue")
        return {
            "protected": True,
            "method": method,
            "restrictions_only": enc["user_pw"] == "",
            "user_password_known": True,
            "owner_password_known": True,
            "owner_opened": True,
            "passwords_differ": enc["user_pw"] != enc["owner_pw"],
            "has_opening_password": enc["user_pw"] != "",
            "owner_password_needed": False,
            "permissions": _permission_boxes(enc["permissions"]),
        }
    restricted = bool(inf["unknown_owner"])
    owner_opened = bool(enc) and enc["user_pw"] == enc["owner_pw"]
    differ = False
    if owner_opened:
        differ = True  # unreadable source: taken as different (prudence)
        with contextlib.suppress(Exception):
            source = document.source()  # never the file now at the path (B13)
            if source:  # the bytes opened, sent or read from a path (B29 of step 23)
                with pymupdf.open(stream=source, filetype="pdf") as original:
                    differ = original.authenticate(enc["user_pw"]) == 4
    method = method_name((doc.metadata or {}).get("encryption"))
    if method is None and enc:
        method = _METHOD_NAMES.get(enc["method"], "inconnue")
    if method is None and restricted:
        method = "inconnue"
    return {
        "protected": bool(enc) or restricted,
        "method": method,
        "restrictions_only": restricted,
        # Opened by the owner password of a file whose passwords differ: the opening
        # password is not known. Restrictions only: there is no opening password.
        "user_password_known": bool(enc) and not differ,
        "owner_password_known": owner_opened,
        "owner_opened": owner_opened,
        "passwords_differ": differ,
        "has_opening_password": bool(enc),
        "owner_password_needed": (bool(enc) or restricted) and not owner_opened,
        "permissions": _permission_boxes(
            _file_permissions(doc, inf, enc) if (enc or restricted) else None),
    }


def protection() -> dict:
    with document.locked() as doc:
        inf = document.info()
        return {"revision": inf["revision"], **_protection(doc, inf)}


def _fonts(doc: pymupdf.Document) -> list[dict]:
    fonts: dict[int, dict] = {}
    for page in doc:
        for xref, ext, kind, basefont, _name, _enc, _ref in page.get_fonts(full=True):
            entry = fonts.get(xref)
            if entry is None:
                embedded = ext != "n/a"
                partial = embedded and bool(_SUBSET.match(basefont))
                entry = fonts[xref] = {
                    "xref": xref,
                    "name": _SUBSET.sub("", basefont),
                    "type": kind,
                    "embedding": "partial" if partial else "embedded" if embedded else "none",
                    "pages": [],
                }
            if page.number + 1 not in entry["pages"]:
                entry["pages"].append(page.number + 1)
    return list(fonts.values())


def _objects(doc: pymupdf.Document, inf: dict, protection_: dict) -> dict:
    images: set[int] = set()
    annots: dict[str, int] = {}
    widgets = 0
    for page in doc:
        images.update(i[0] for i in page.get_images(full=True))
        for annot in page.annots():
            annots[annot.type[1]] = annots.get(annot.type[1], 0) + 1
        widgets += sum(1 for _w in page.widgets())
    return {
        "version": (doc.metadata or {}).get("format"),
        "object_count": doc.xref_length() - 1,
        "page_count": doc.page_count,
        "image_count": len(images),
        "annotations": dict(sorted(annots.items())),
        "form_fields": widgets,
        "attachments": doc.embfile_names(),
        "encryption": protection_["method"],
        "signed": bool(inf["signed"]),
    }


def _redactions(doc: pymupdf.Document) -> list[dict]:
    pending = []
    for page in doc:
        rects = [list(a.rect) for a in page.annots(types=[pymupdf.PDF_ANNOT_REDACT])]
        if rects:
            pending.append({"page": page.number, "rects": rects})
    return pending


def _bookmarks(doc: pymupdf.Document) -> list[dict]:
    marks = []
    for level, title, page, *rest in doc.get_toc(simple=False):
        dest = rest[0] if rest else {}
        uri = dest.get("uri") if dest.get("kind") == pymupdf.LINK_URI else None
        marks.append({"level": level, "title": title,
                      "page": page if page >= 1 and not uri else None, "uri": uri})
    return marks


def describe() -> dict:
    """Everything the panel shows, read under the document lock."""
    with document.locked() as doc:
        inf = document.info()
        meta = doc.metadata or {}
        prot = _protection(doc, inf)
        return _readable({
            "revision": inf["revision"],
            "metadata": {k: meta.get(k) or "" for k in FIELDS},
            "dates": {"created": _pdf_date(meta.get("creationDate")),
                      "modified": _pdf_date(meta.get("modDate"))},
            "xmp": doc.xref_xml_metadata() > 0,
            "protection": prot,
            "redactions": _redactions(doc),
            "bookmarks": _bookmarks(doc),
            "fonts": _fonts(doc),
            "objects": _objects(doc, inf, prot),
        })


# ---- metadata -----------------------------------------------------------------------

def _check_shape(values) -> dict:
    if not isinstance(values, dict) or set(values) != set(FIELDS):
        raise _refuse("structure_bad_request", f"metadata must hold exactly {', '.join(FIELDS)}")
    for key in FIELDS:
        if not isinstance(values[key], str):
            raise _refuse("structure_bad_request", f"{key} must be a string")
    return {k: values[k] for k in FIELDS}


def _check_changes(changes: dict) -> None:
    for key, value in changes.items():
        if len(value) > MAX_FIELD:
            raise _refuse("structure_field_too_long", f"{key} is longer than {MAX_FIELD} characters")
        if any(unicodedata.category(c) in ("Cc", "Cs") for c in value):
            raise _refuse("structure_control_char", f"{key} holds a control character")


_XML_ILLEGAL = re.compile("[^\t\n\r\x20-퟿-�\U00010000-\U0010ffff]")


_PREFIXES_LOCK = threading.Lock()


def _split_packet(xml: str) -> tuple[str, str, str]:
    """(text before the root element, the root element, text after it)."""
    start = re.search(r"<(?![?!])", xml)
    if not start:
        raise ValueError("no element")
    head, rest = xml[:start.start()], xml[start.start():]
    end = rest.rfind(">", 0, rest.find("<?xpacket end") if "<?xpacket end" in rest else len(rest))
    return head, rest[:end + 1], rest[end + 1:]


def _set_property(descriptions: list, key: str, value: str) -> None:
    prefix, local, array = _XMP_PLACES[key]
    tag = f"{{{_NS[prefix]}}}{local}"
    found = None
    for desc in descriptions:
        if tag in desc.attrib:
            if value and found is None and array is None:
                desc.set(tag, value)
                found = desc
            else:
                del desc.attrib[tag]
        for child in list(desc.findall(tag)):
            if value and found is None:
                found = child
            else:
                desc.remove(child)
    if not value:
        return
    if found is None:
        found = ET.SubElement(descriptions[0], tag)
    elif found.tag != tag:  # kept as an attribute of rdf:Description
        return
    tail = found.tail
    found.clear()
    found.tail = tail
    if array is None:
        found.text = value
        return
    container = ET.SubElement(found, f"{{{_RDF}}}{array}")
    item = ET.SubElement(container, f"{{{_RDF}}}li")
    if array == "Alt":
        item.set(_XML_LANG, "x-default")
    item.text = value


def _new_xmp(xml: str, values: dict) -> str:
    """``xml`` with the given values at their XMP place, everything else kept."""
    head, body, tail = _split_packet(xml)
    # The prefixes of the stream are kept on writing (ElementTree would say ns0):
    # the first prefix of each namespace, each prefix for one namespace only; rdf
    # and those of _NS always under their own name. They serve this stream only
    # (B42): a global ``ET.register_namespace`` let a stream change the next ones.
    prefixes: dict[str, str] = {}
    for _event, (prefix, uri) in ET.iterparse(io.StringIO(body), events=("start-ns",)):
        if prefix and uri not in prefixes and prefix not in prefixes.values() \
                and not re.fullmatch(r"ns\d+", prefix):
            prefixes[uri] = prefix
    for prefix, uri in {"rdf": _RDF, **_NS}.items():
        prefixes = {u: p for u, p in prefixes.items() if p != prefix}
        prefixes[uri] = prefix
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    root = ET.fromstring(body, parser=parser)
    descriptions = list(root.iter(f"{{{_RDF}}}Description"))
    if not descriptions:
        raise ValueError("no rdf:Description")
    for key, value in values.items():
        # B06: an Info value may hold characters XML 1.0 cannot carry (an untouched
        # one is never checked); only the XMP copy loses them, Info keeps them.
        _set_property(descriptions, key, _XML_ILLEGAL.sub("", value))
    with _PREFIXES_LOCK:
        # ElementTree reads its prefixes from one module dictionary only: lent the
        # prefixes of this stream for the writing, then given back as it was.
        registry = ET._namespace_map
        kept = dict(registry)
        registry.clear()
        registry.update({u: p for u, p in kept.items() if p not in prefixes.values()})
        registry.update(prefixes)
        try:
            written = ET.tostring(root, encoding="unicode")
        finally:
            registry.clear()
            registry.update(kept)
    return head + written + tail


def set_metadata(values, revision) -> dict:
    """Write the six fields; undoable. One rule for each of the six (B02, B05, B06, B07).

    The page sends the value of the document for a field the user did not touch, so
    a field is *changed* when its value differs from the one of the Info dictionary.

    * A changed field (emptying included) is checked and written in Info and in the
      XMP stream; an empty value removes its place from both.
    * An untouched field is never rewritten in Info (B02: a value a field of the page
      cannot hold as it is, a line break, stays exact). In XMP it takes the Info
      value only when that value is not empty (B05: a stream that disagreed with
      Info no longer keeps its old value); an empty Info value leaves the XMP place
      as it is (B07: never erase from XMP a value the page did not show).
    * Every value copied to XMP loses the characters XML 1.0 cannot hold (B06);
      an untouched value left empty by that filter leaves its XMP place as it is.

    Nothing to change in Info nor in XMP: no operation.
    """
    values = _check_shape(values)
    with document.locked() as doc:
        _check_revision(revision)
        current = doc.metadata or {}
        # compared with the value the panel shows: an untouched broken title stays (B02)
        changes = {k: v for k, v in values.items() if v != _readable(current.get(k) or "")}
        _check_changes(changes)
        xmp = None
        if doc.xref_xml_metadata() > 0:
            old_xmp = doc.get_xml_metadata()
            try:
                xmp = _new_xmp(old_xmp, {
                    k: v for k, v in values.items()
                    if k in changes or _XML_ILLEGAL.sub("", v)})
            except (ET.ParseError, ValueError) as exc:
                raise _refuse("structure_xmp_unreadable",
                              f"the XMP stream cannot be read: {type(exc).__name__}",
                              status=409) from None
            if xmp == old_xmp:
                xmp = None
        if not changes and xmp is None:
            return document.info()

        def run(d: pymupdf.Document) -> None:
            kind, ref = d.xref_get_key(-1, "Info")
            if kind == "xref":
                # Only the changed keys are written (B06): Document.set_metadata
                # rewrites every key and mangles the control characters of an
                # untouched value.
                info = int(ref.split()[0])
                for key, value in changes.items():
                    d.xref_set_key(info, key.capitalize(),
                                   pymupdf.get_pdf_str(value) if value else "null")
                d.init_doc()  # refreshes Document.metadata, as set_metadata does
            elif changes:  # no Info dictionary yet: no untouched value to keep
                meta = dict(d.metadata or {})
                meta.update(changes)
                d.set_metadata({k: v for k, v in meta.items() if k not in ("format", "encryption")})
            if xmp is not None:
                d.set_xml_metadata(xmp)

        document.apply("metadata", run, label="Modification des métadonnées")
        return document.info()


# ---- redactions ---------------------------------------------------------------------

def _redaction_pages(doc: pymupdf.Document, page) -> list[int]:
    if page is not None:
        if isinstance(page, bool) or not isinstance(page, int):
            raise _refuse("structure_bad_request", "page must be an integer or null")
        if not 0 <= page < doc.page_count:
            raise _refuse("structure_no_such_page", f"no page {page}", status=404)
    pages = [p["page"] for p in _redactions(doc) if page is None or p["page"] == page]
    if not pages:
        raise _refuse("structure_no_redaction", "no pending redaction there", status=409)
    return pages


_REF = re.compile(r"(\d+)\s+(\d+)\s+R")
# What an emptied object keeps: its kind and its place, nothing it shows or carries.
_KEPT_KEYS = ("Type", "Subtype", "Rect", "F")
_MAX_DEPTH = 32  # bound of a walk up /Parent, against a loop of a damaged file


def _indirect(doc: pymupdf.Document, value: str) -> str | None:
    """Source of the object a reference ``"12 0 R"`` points at, None if unreadable."""
    m = _REF.fullmatch(value.strip())
    if not m:
        return None
    try:
        return doc.xref_object(int(m.group(1)), compressed=True).strip()
    except Exception:  # a free or out of range entry
        return None


def _pdf_numbers(doc: pymupdf.Document, xref: int, key: str,
                 lenient: bool = False) -> list[float] | None:
    """The numbers of the array ``key`` of the PDF object ``xref``, None if not an array.

    Rule of ``apply_redactions``: a number is read through a reference, the array
    itself (``/Rect 12 0 R``) as each of its items (``[12 0 R 13 0 R ...]``).
    ``lenient``: an item that is not a number reads 0, as MuPDF reads it.
    """
    kind, value = doc.xref_get_key(xref, key)
    if kind == "xref":
        value = _indirect(doc, value) or ""
    elif kind != "array":
        return None
    if not value.startswith("["):
        return None
    tokens = value.strip("[]").split()
    numbers = []
    i = 0
    while i < len(tokens):
        if i + 2 < len(tokens) and tokens[i + 2] == "R":
            text = _indirect(doc, " ".join(tokens[i:i + 3])) or ""
            i += 3
        else:
            text = tokens[i]
            i += 1
        try:
            numbers.append(float(text))
        except ValueError:
            if not lenient:
                return None
            numbers.append(0.0)
    return numbers


def _touches(rect: pymupdf.Rect, zone: pymupdf.Rect) -> bool:
    """Whether ``rect`` touches ``zone``; a rectangle of null area (a point, a segment)
    touches it when it lies in it, borders included (``Rect.intersects`` says never)."""
    if zone.is_empty:
        return False
    if not rect.is_empty:
        return rect.intersects(zone)
    return zone.x0 <= rect.x1 and rect.x0 <= zone.x1 and zone.y0 <= rect.y1 and rect.y0 <= zone.y1


def _annot_rect(page: pymupdf.Page, xref: int) -> pymupdf.Rect | None:
    """The /Rect of the annotation ``xref`` as stored in the file (PDF user space).

    Read from the PDF object: ``page.get_links()`` is the list MuPDF loaded with the
    page (stale after a redaction) and gives rotated coordinates. Kept in the space
    of the file, never mapped: see the rule of ``apply_redactions``.
    The array is read as MuPDF reads it to place the annotation (B31 of step 23): its
    first four items, a missing or non numeric one as 0.
    """
    numbers = _pdf_numbers(page.parent, xref, "Rect", lenient=True)
    if numbers is None:
        return None
    return pymupdf.Rect((numbers + [0.0] * 4)[:4]).normalize()


def _zones(annot: pymupdf.Annot) -> list[tuple[pymupdf.Rect, pymupdf.Rect]]:
    """The marked areas of a Redact annotation, its quads, else its rectangle: each
    as a pair (space of ``Annot.rect``, for ``textedit.erase``; space of the file,
    for ``_remove_touching``), both taken from the same /QuadPoints or /Rect."""
    page = annot.get_parent()
    points = annot.vertices or []
    stored = _pdf_numbers(page.parent, annot.xref, "QuadPoints") or []
    if points and len(points) % 4 == 0 and len(stored) == 2 * len(points):
        pairs = [(stored[i], stored[i + 1]) for i in range(0, len(stored), 2)]
        return [(pymupdf.Quad(points[i:i + 4]).rect, pymupdf.Quad(pairs[i:i + 4]).rect)
                for i in range(0, len(points), 4)]
    stored_rect = _annot_rect(page, annot.xref)
    return [(pymupdf.Rect(annot.rect), stored_rect if stored_rect is not None else pymupdf.Rect())]


def _ref_of(doc: pymupdf.Document, xref: int, key: str) -> int | None:
    kind, value = doc.xref_get_key(xref, key)
    m = _REF.fullmatch(value.strip()) if kind == "xref" else None
    return int(m.group(1)) if m else None


def _key_text(doc: pymupdf.Document, xref: int, key: str) -> str:
    """The source of the value ``key`` of the object ``xref``, a reference followed as MuPDF
    follows it (ISO 32000 7.3.10: any value may be indirect; B22 of step 51); "" when the
    key is missing or the chain of references is broken or too long."""
    kind, value = doc.xref_get_key(xref, key)
    for _ in range(_MAX_DEPTH):
        if kind != "xref":
            return value if kind != "null" else ""
        value = _indirect(doc, value) or ""
        kind = "xref" if _REF.fullmatch(value) else "value"
    return ""


def _drop_refs(doc: pymupdf.Document, xref: int, key: str, removed: set[int]) -> bool:
    """Take the references to ``removed`` out of the array ``key`` of the object
    ``xref`` (the array direct or indirect). Returns whether the array is now empty
    or absent."""
    kind, value = doc.xref_get_key(xref, key)
    target = None
    if kind == "xref":
        target, value = _ref_of(doc, xref, key), _indirect(doc, value) or ""
    elif kind != "array":
        return kind == "null"
    if not value.startswith("["):
        return False
    kept = _REF.sub(lambda m: "" if int(m.group(1)) in removed else m.group(0), value)
    if kept != value:
        if target is not None:
            doc.update_object(target, kept)
        else:
            doc.xref_set_key(xref, key, kept)
    return not _REF.search(kept) and not kept.strip("[] \r\n\t")


def _cited_by(doc: pymupdf.Document, xrefs: set[int], page: pymupdf.Page) -> dict[int, list[int]]:
    """For each of ``xrefs`` cited by the /Annots of a page other than ``page``, the
    xrefs of those pages (the arrays read raw, direct or indirect)."""
    cited: dict[int, list[int]] = {}
    for n in range(doc.page_count):
        other = doc.page_xref(n)
        if other == page.xref:
            continue
        kind, value = doc.xref_get_key(other, "Annots")
        if kind == "xref":
            value = _indirect(doc, value) or ""
        for m in _REF.finditer(value if kind in ("array", "xref") else ""):
            if int(m.group(1)) in xrefs:
                cited.setdefault(int(m.group(1)), []).append(other)
    return cited


def _parents(doc: pymupdf.Document, xref: int) -> list[int]:
    """The /Parent chain of the field (or widget) ``xref``, nearest first."""
    chain: list[int] = []
    current = _ref_of(doc, xref, "Parent")
    while current is not None and current not in chain and current != xref \
            and len(chain) < _MAX_DEPTH:
        chain.append(current)
        current = _ref_of(doc, current, "Parent")
    return chain


def _satellites(page: pymupdf.Page, xref: int) -> set[int]:
    """The objects MuPDF removes with the annotation ``xref``: its Popup, its replies
    (/IRT) and their Popups."""
    doc = page.parent
    found = set()
    for x, _kind, _id in page.annot_xrefs():
        if x and (x == xref or _ref_of(doc, x, "IRT") == xref):   # 0: written in the list itself
            found.add(x)
            popup = _ref_of(doc, x, "Popup")
            if popup is not None:
                found.add(popup)
    found.discard(xref)
    return found


def _empty(doc: pymupdf.Document, xref: int) -> None:
    """Rule of ``apply_redactions``: rewrite the object ``xref`` with only its kind
    and place (``_KEPT_KEYS``): value, appearance, action, address, text, name,
    attached file and every other key go."""
    kept = []
    for key in _KEPT_KEYS:
        kind, value = doc.xref_get_key(xref, key)
        if kind != "null":
            kept.append(f"/{key} {value}")
    doc.update_object(xref, "<<" + " ".join(kept) + ">>")


def _remove_touching(page: pymupdf.Page, zone: pymupdf.Rect) -> set[int]:
    """Remove every link, form field and annotation (Redact and Popup aside) of
    ``page`` whose rectangle touches ``zone``, given in the space of the file, and
    empty each removed object (rule of ``apply_redactions``). Returns their xrefs.

    A Popup only shows the text of its parent, removed with it when the parent
    touches the zone; so are the replies (/IRT) MuPDF deletes with a note. A field
    left without any widget by the removal goes with it, up its /Parent chain.
    """
    doc = page.parent
    removed: set[int] = set()
    satellites: set[int] = set()
    parents: list[int] = []
    touched: set[int] = set()  # the widgets the zone touches
    for xref, kind, _id in page.annot_xrefs():
        if kind in (pymupdf.PDF_ANNOT_REDACT, pymupdf.PDF_ANNOT_POPUP):
            continue
        rect = _annot_rect(page, xref)  # file space, as ``zone``
        if rect is None or not _touches(rect, zone):
            continue
        removed.add(xref)
        satellites |= _satellites(page, xref)
        parents += [p for p in _parents(doc, xref) if p not in parents]
        if kind == pymupdf.PDF_ANNOT_WIDGET:
            touched.add(xref)
    if not removed:
        return removed
    from app.engine import overlay  # overlay imports this module

    # Rule 3 of step 25: the objects of the fields touched, the values they hold
    # and the copies the other fields that read them receive, all before anything
    # of the form goes (B100, B108 to B110)
    fields = overlay.redacted_objects(doc, touched) if touched else set()
    values = overlay.held_values(doc, fields)
    keep = overlay.keep_inherited(doc, fields) if fields else set()
    for xref, kind, _id in page.annot_xrefs():
        if xref not in removed or kind == pymupdf.PDF_ANNOT_LINK:
            continue
        if kind == pymupdf.PDF_ANNOT_WIDGET:
            widget = next((w for w in page.widgets() if w.xref == xref), None)
            if widget is not None:
                page.delete_widget(widget)
        else:
            page.delete_annot(page.load_annot(xref))
    left = {x for x, _k, _id in page.annot_xrefs()}
    removed |= satellites - left
    if left & removed:  # links, and any object the calls above did not take off
        refs = " ".join(f"{x} 0 R" for x, _k, _id in page.annot_xrefs() if x not in removed)
        doc.xref_set_key(page.xref, "Annots", f"[{refs}]")
    # Exception of rule 1 (B21): an object another page cites too. A link draws
    # nothing, so it is only detached from this page; any other object shows at the
    # same place on the other page what the zone covers here, so it is taken out of
    # the /Annots of every page and emptied anyway. Every shared link leaves
    # ``removed`` before any array is rewritten, whatever their order (B32 of step 23).
    cited = _cited_by(doc, removed, page)
    removed -= {x for x in cited if doc.xref_get_key(x, "Subtype")[1] == "/Link"}
    for xref, pages in cited.items():
        if xref in removed:
            for other in pages:
                _drop_refs(doc, other, "Annots", removed)
    # A field whose /Kids the removal emptied goes too, up the chain: walked again
    # until nothing changes, as two widgets may share an ancestor.
    changed = True
    while changed:
        changed = False
        for parent in parents:
            if parent not in removed and _drop_refs(doc, parent, "Kids", removed):
                removed.add(parent)
                changed = True
    catalog = doc.pdf_catalog()
    form = _ref_of(doc, catalog, "AcroForm")
    for key in ("Fields", "CO"):
        if form is not None:
            _drop_refs(doc, form, key, removed)
        elif doc.xref_get_key(catalog, "AcroForm")[0] == "dict":
            _drop_refs(doc, catalog, f"AcroForm/{key}", removed)
    for xref in removed:
        _empty(doc, xref)
    for xref in fields - removed:
        _forget_value(doc, xref)
    if fields:
        overlay.sweep_values(doc, values, keep)  # the final guarantee (B108 to B111)
        _drop_xfa(doc, catalog, form)
    return removed


def _drop_xfa(doc: pymupdf.Document, catalog: int, form: int | None) -> None:
    """Rule 3 of step 25 (B84): a hybrid form (AcroForm and XFA) holds each value
    in the ``datasets`` packet of /AcroForm/XFA too, which Acrobat reads back at the
    opening. Once a field loses its value, the XFA key goes and its streams are
    emptied: the form is AcroForm only, and the value is nowhere in the file."""
    owner, key = (form, "XFA") if form is not None else (catalog, "AcroForm/XFA")
    kind, value = doc.xref_get_key(owner, key)
    if kind == "null":
        return
    doc.xref_set_key(owner, key, "null")
    for match in re.finditer(r"(\d+) 0 R", value):
        xref = int(match.group(1))
        if 0 < xref < doc.xref_length() and doc.xref_is_stream(xref):
            doc.update_stream(xref, b"")


def _forget_value(doc: pymupdf.Document, xref: int) -> None:
    """Rule 3 of step 25 (B43): a field whose widget a zone covers loses its value on
    every widget left, on every page: /V, /RV, /I and /DV go from each object of the
    field, of its subtree and of its /Parent chain to the root (``redacted_objects``,
    B105, B106: a default value or a value above it would show it again); a box
    or a radio button shows Off; any other widget, a text one with an /AS too (B111),
    loses the appearance that drew the value (the save drops the stream). Another
    field that read one of these keys there keeps it as its own
    (``overlay.keep_inherited``, B100)."""
    for key in ("V", "RV", "I", "DV"):
        if doc.xref_get_key(xref, key)[0] != "null":
            doc.xref_set_key(xref, key, "null")
    if doc.xref_get_key(xref, "Subtype")[1] != "/Widget":
        return
    from app.engine import overlay  # overlay imports this module

    if overlay.button_kind(doc, xref) and doc.xref_get_key(xref, "AS")[0] != "null":
        doc.xref_set_key(xref, "AS", "/Off")
    elif doc.xref_get_key(xref, "AP")[0] != "null":
        doc.xref_set_key(xref, "AP", "null")


# Copies of a page, or of what it paints, that a PDF may hold beside its content: a
# thumbnail (/Thumb), the private data of the producer (/PieceInfo, Illustrator keeps the
# whole artwork there), the XMP of the object (its xmp:Thumbnails), the other versions of
# an image or a form (/Alternates, /OPI). None is redrawn by MuPDF when a zone is applied.
_COPIES = ("Thumb", "PieceInfo", "Metadata", "Alternates", "OPI")
_XMP_THUMBNAILS = re.compile(
    r"<((?:[\w.-]+:)?)Thumbnails\b[^>]*?(?:/>|>.*?</\1Thumbnails\s*>)"
    r"|<((?:[\w.-]+:)?)image\b[^>]*?(?:/>|>.*?</\2image\s*>)", re.DOTALL)


def _resources(doc: pymupdf.Document, xref: int, inherit: bool) -> tuple[int, str] | None:
    """Where the /Resources the object ``xref`` uses live: (holder, prefix of their keys), or
    None. ``inherit``: ``xref`` is a page, which reads them up its /Parent chain when it has
    none of its own (ISO 32000 7.7.3.4)."""
    current, depth = xref, 0
    while current is not None and depth < _MAX_DEPTH:
        kind, val = doc.xref_get_key(current, "Resources")
        if kind == "xref":
            return int(val.split()[0]), ""
        if kind == "dict":
            return current, "Resources/"
        if not inherit:
            return None
        current, depth = _ref_of(doc, current, "Parent"), depth + 1
    return None


def _resource_node(doc: pymupdf.Document, xref: int) -> int | None:
    """The object whose /Resources the page ``xref`` uses: itself, else the nearest /Pages
    node up its /Parent chain that holds some."""
    node, seen = xref, set()
    while node is not None and node not in seen and len(seen) < _MAX_DEPTH:
        seen.add(node)
        if doc.xref_get_key(node, "Resources")[0] in ("xref", "dict"):
            return node
        node = _ref_of(doc, node, "Parent")
    return None


def _resources_down_the_tree(doc: pymupdf.Document, pages: list[int]) -> None:
    """Rule of ``apply_redactions`` (B15 of step 51), before any zone is erased: no /Pages
    node above a redacted page (``pages``, their xrefs) keeps resources. MuPDF writes the
    filtered copy of a form or an image into resources of the page alone; resources of a
    node would still name the original, which the save keeps whole. So each page that reads
    the resources of such a node receives its own copy (``_own_resources``: it draws the same,
    the original legitimately kept for a page not redacted), then the node loses them."""
    nodes: list[int] = []
    for xref in pages:
        node, seen = _ref_of(doc, xref, "Parent"), {xref}
        while node is not None and node not in seen and len(seen) <= _MAX_DEPTH:
            seen.add(node)
            if node not in nodes and doc.xref_get_key(node, "Resources")[0] != "null":
                nodes.append(node)
            node = _ref_of(doc, node, "Parent")
    if not nodes:
        return
    for n in range(doc.page_count):
        leaf = doc.page_xref(n)
        if _resource_node(doc, leaf) in nodes:
            _copy_resources(doc, leaf)
    for node in nodes:
        doc.xref_set_key(node, "Resources", "null")


def _soft_mask_group(doc: pymupdf.Document, holder: int, prefix: str) -> int | None:
    """The /G group of the /SMask of the graphics state at ``prefix`` of ``holder``."""
    kind, val = doc.xref_get_key(holder, prefix + "SMask")
    if kind == "xref":
        return _ref_of(doc, int(val.split()[0]), "G")
    if kind == "dict":
        return _ref_of(doc, holder, prefix + "SMask/G")
    return None


def _painted(page: pymupdf.Page) -> list[tuple[int, str]]:
    """What ``page`` paints, down every level, each once: (xref, kind) of each Form XObject
    (``"form"``), tiling pattern cell (``"pattern"``), soft mask group of a graphics state
    (``"group"``) and image (``"image"``, with its /SMask and /Mask) that its content reaches
    through the resources, the page's own or inherited from the page tree, then those of each
    form, cell and group (rule of ``apply_redactions``, B14 and B16 of step 51).
    An object the page uses in several roles (a form that is also the /G group of a soft mask
    or the cell of a pattern) comes once per role, its resources walked once (B20)."""
    doc = page.parent
    found: dict[int, list[str]] = {}

    def add(xref: int | None, kind: str, depth: int) -> None:
        if xref is None or not 0 < xref < doc.xref_length() or not doc.xref_is_stream(xref):
            return
        if xref in found:
            if kind not in found[xref]:
                found[xref].append(kind)
            return
        found[xref] = [kind]
        if kind == "image":
            for key in ("SMask", "Mask"):
                add(_ref_of(doc, xref, key), "image", depth)
        else:
            visit(xref, False, depth + 1)

    def visit(owner: int, inherit: bool, depth: int) -> None:
        res = _resources(doc, owner, inherit)
        if res is None or depth > _MAX_DEPTH:
            return
        xobjects = _sub_dict(doc, res[0], res[1], "XObject")
        for value in xobjects[2].values() if xobjects else ():
            if value[0] == "ref" and 0 < value[1] < doc.xref_length():
                subtype = _key_text(doc, value[1], "Subtype")  # B22: the key may be indirect
                if subtype in ("/Form", "/Image"):
                    add(value[1], subtype[1:].lower(), depth)
        patterns = _sub_dict(doc, res[0], res[1], "Pattern")
        for value in patterns[2].values() if patterns else ():
            # anything but a shading pattern counts as a cell (B22: /PatternType may be indirect)
            if value[0] == "ref" and 0 < value[1] < doc.xref_length() \
                    and _key_text(doc, value[1], "PatternType") != "2":
                add(value[1], "pattern", depth)
        states = _sub_dict(doc, res[0], res[1], "ExtGState")
        for name, value in states[2].items() if states else ():
            if value[0] == "ref" and 0 < value[1] < doc.xref_length():
                add(_soft_mask_group(doc, value[1], ""), "group", depth)
            elif value[0] == "dict":
                add(_soft_mask_group(doc, states[0], states[1] + name + "/"), "group", depth)

    visit(page.xref, True, 0)
    return [(xref, kind) for xref, kinds in found.items() for kind in kinds]


def _drop_copies(page: pymupdf.Page) -> None:
    """Rule of ``apply_redactions`` (B07 and B16 of step 51): once a zone is applied on
    ``page``, no derived copy of what it erased stays. The page loses its ``_COPIES``, and so
    does everything it paints (``_painted``: forms, pattern cells, soft mask groups, images,
    at any depth); the XMP of the document loses its thumbnails (a picture of a page, mostly
    the first, none saying which). An object another page paints too loses them there too."""
    doc = page.parent
    for xref in [page.xref] + [x for x, _kind in _painted(page)]:
        for key in _COPIES:
            if doc.xref_get_key(xref, key)[0] != "null":
                doc.xref_set_key(xref, key, "null")
    if doc.xref_xml_metadata() > 0:
        xmp = doc.get_xml_metadata()
        kept = _XMP_THUMBNAILS.sub("", xmp)
        if kept != xmp:
            doc.set_xml_metadata(kept)


# The texts a structure element carries for what it tags: alternate description,
# replacement text, expansion of an abbreviation, title (B10 of step 51).
_STRUCT_TEXTS = ("Alt", "ActualText", "E", "T")
_PDF_SPACE = " \t\r\n\f\0"
_PDF_DELIMITERS = "()<>[]{}/%"


_INLINE_IMAGE_END = re.compile(r"[ \t\r\n\f\0]EI(?=[ \t\r\n\f\0/\[<(%]|$)")
_LINE_END = re.compile(r"[\r\n]")


def _pdf_tokens(src: str, content: bool = False) -> list[tuple[str, int, int]]:
    """The tokens of the PDF object source ``src``, each (text, start, end); a literal or
    hex string is the token ``"str"``, its span covering its delimiters. ``content``: ``src``
    is a content stream, the data of an inline image (``ID`` to ``EI``) is skipped."""
    tokens = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in _PDF_SPACE:
            i += 1
        elif c == "%":
            # a comment ends at CR as at LF (ISO 32000 7.2.4), as MuPDF reads it (B21)
            end = _LINE_END.search(src, i)
            i = n if end is None else end.start()
        elif src.startswith("<<", i) or src.startswith(">>", i):
            tokens.append((src[i:i + 2], i, i + 2))
            i += 2
        elif c in "[]{}":
            tokens.append((c, i, i + 1))
            i += 1
        elif c == "(":
            depth, j = 0, i
            while j < n:
                if src[j] == "\\":
                    j += 2
                    continue
                depth += {"(": 1, ")": -1}.get(src[j], 0)
                if depth == 0:
                    break
                j += 1
            tokens.append(("str", i, min(j + 1, n)))
            i = j + 1
        elif c == "<":
            j = src.find(">", i)
            j = n - 1 if j < 0 else j
            tokens.append(("str", i, j + 1))
            i = j + 1
        else:
            j = i + 1
            while j < n and src[j] not in _PDF_SPACE and src[j] not in _PDF_DELIMITERS:
                j += 1
            tokens.append((src[i:j], i, j))
            i = j
            if content and tokens[-1][0] == "ID":
                end = _INLINE_IMAGE_END.search(src, i)
                i = n if end is None else end.end()
    return tokens


def _pdf_value(tokens: list, k: int) -> tuple[tuple, int, int]:
    """The value starting at token ``k``: (value, index of the next token, end in the source).
    A value is ("dict", {key: (value, key start, value end)}), ("array", [values]),
    ("ref", xref), ("str",), ("name", "/N") or ("atom", text)."""
    text, _start, end = tokens[k]
    if text in ("<<", "["):
        close = ">>" if text == "<<" else "]"
        items: list = []
        entries: dict = {}
        k += 1
        while tokens[k][0] != close:
            if text == "<<":
                key, key_start = tokens[k][0], tokens[k][1]
                value, k, value_end = _pdf_value(tokens, k + 1)
                entries[key[1:]] = (value, key_start, value_end)
            else:
                value, k, _e = _pdf_value(tokens, k)
                items.append(value)
        return (("dict", entries) if text == "<<" else ("array", items)), k + 1, tokens[k][2]
    if text == "str":
        return ("str",), k + 1, end
    if text.startswith("/"):
        return ("name", text), k + 1, end
    if k + 2 < len(tokens) and tokens[k + 2][0] == "R" and text.isdigit() and tokens[k + 1][0].isdigit():
        return ("ref", int(text)), k + 3, tokens[k + 2][2]
    return ("atom", text), k + 1, end


def _drop_structure_texts(doc: pymupdf.Document, pages: set[int], removed: set[int]) -> None:
    """Rule of ``apply_redactions`` (B10 of step 51): a structure element whose content is on
    a redacted page loses its ``_STRUCT_TEXTS``, and so does each of its ancestors.

    ``pages``: the xrefs of the redacted pages; ``removed``: the annotations emptied. The
    content of an element is what its /K holds, down the nested elements: an MCID or a /MCR
    on the page of the item (its /Pg, else the one of the element, else the one inherited
    from the parent), an /OBJR of a removed annotation or on such a page. What a marked
    sequence covers on the page is not measured, so the whole page counts, and a content
    whose page cannot be told counts too. The tree and its tags stay; only the texts go
    (each removed with its key, a text held in its own object emptied too).
    An element no walk from /StructTreeRoot reaches (cited only by the /ParentTree) is
    read as well, its page inherited up its /P chain.
    """
    root = _ref_of(doc, doc.pdf_catalog(), "StructTreeRoot")
    if root is None:
        return
    sources: dict[int, tuple[str | None, tuple | None]] = {}
    cuts: dict[int, list[tuple[int, int]]] = {}
    emptied: set[int] = set()
    seen: dict[int, bool] = {}

    def load(xref: int) -> tuple | None:
        if xref not in sources:
            try:
                src = doc.xref_object(xref, compressed=True)
                sources[xref] = (src, _pdf_value(_pdf_tokens(src), 0)[0])
            except Exception:  # free entry, damaged source, nesting beyond the recursion limit
                sources[xref] = (None, None)
        return sources[xref][1]

    def on_page(page_xref: int | None) -> bool:
        return page_xref is None or page_xref in pages

    def content(node: tuple, owner: int, page_xref: int | None) -> bool:
        kind = node[0]
        if kind == "atom":
            return node[1].isdigit() and on_page(page_xref)  # an MCID
        if kind == "array":
            return any([content(item, owner, page_xref) for item in node[1]])  # visit every item
        if kind == "ref":
            xref = node[1]
            if xref in seen:
                return seen[xref]
            seen[xref] = False
            value = load(xref)
            seen[xref] = value is not None and value[0] == "dict" and content(value, xref, page_xref)
            return seen[xref]
        if kind != "dict":
            return False
        entries = node[1]
        own = entries.get("Pg")
        if own and own[0][0] == "ref":
            page_xref = own[0][1]
        type_ = entries.get("Type", (("",),))[0]
        if type_ == ("name", "/MCR"):
            return on_page(page_xref)
        if type_ == ("name", "/OBJR"):
            obj = entries.get("Obj", (("",),))[0]
            return (obj[0] == "ref" and obj[1] in removed) or on_page(page_xref)
        kids = entries.get("K")
        hit = kids is not None and content(kids[0], owner, page_xref)
        if hit:
            for key in _STRUCT_TEXTS:
                if key in entries:
                    value, start, end = entries[key]
                    cuts.setdefault(owner, []).append((start, end))
                    if value[0] == "ref":
                        emptied.add(value[1])
        return hit

    content(("ref", root), root, None)
    for xref in range(1, doc.xref_length()):
        if xref in seen or doc.xref_get_key(xref, "Type") != ("name", "/StructElem"):
            continue
        page_xref, current, depth = None, xref, 0
        while current is not None and depth < _MAX_DEPTH and page_xref is None:
            page_xref = _ref_of(doc, current, "Pg")
            current, depth = _ref_of(doc, current, "P"), depth + 1
        content(("ref", xref), xref, page_xref)
    for xref in [x for x, (src, value) in sources.items() if src is not None and value is None]:
        if doc.xref_get_key(xref, "Type") == ("name", "/StructElem"):  # unreadable: top keys go
            for key in _STRUCT_TEXTS:
                if doc.xref_get_key(xref, key)[0] != "null":
                    doc.xref_set_key(xref, key, "null")
    for xref, spans in cuts.items():
        src = sources[xref][0]
        for start, end in sorted(set(spans), reverse=True):
            src = src[:start] + " " + src[end:]
        doc.update_object(xref, src)
    for xref in emptied - set(cuts):
        if not doc.xref_is_stream(xref):
            doc.update_object(xref, "()")


def _sub_dict(doc: pymupdf.Document, holder: int, prefix: str, key: str):
    """Where the dictionary at ``prefix + key`` of the object ``holder`` lives, and its
    entries: (holder, prefix of its keys, {name: value}), or None if it is no dictionary."""
    kind, val = doc.xref_get_key(holder, prefix + key)
    if kind == "xref":
        holder, prefix = int(val.split()[0]), ""
        val = doc.xref_object(holder, compressed=True)
    elif kind == "dict":
        prefix = prefix + key + "/"
    else:
        return None
    try:
        value = _pdf_value(_pdf_tokens(val), 0)[0]
    except Exception:  # damaged source, nesting beyond the recursion limit
        return None
    if value[0] != "dict":
        return None
    return holder, prefix, {name: entry[0] for name, entry in value[1].items()}


def _drop_keys(doc: pymupdf.Document, holder: int, prefix: str) -> None:
    """Remove the ``_STRUCT_TEXTS`` of the dictionary at ``prefix`` of ``holder``; a text held
    in its own object is emptied too."""
    for key in _STRUCT_TEXTS:
        kind, val = doc.xref_get_key(holder, prefix + key)
        if kind == "null":
            continue
        if kind == "xref":
            ref = int(val.split()[0])
            if not doc.xref_is_stream(ref):
                doc.update_object(ref, "()")
        doc.xref_set_key(holder, prefix + key, "null")


def _drop_inline_texts(doc: pymupdf.Document, xref: int) -> None:
    """Remove the ``_STRUCT_TEXTS`` of every inline property list (``<< ... >> BDC`` or
    ``DP``) of the content stream ``xref``."""
    src = doc.xref_stream(xref).decode("latin-1")
    tokens = _pdf_tokens(src, content=True)
    cuts: list[tuple[int, int]] = []
    k = 0
    while k < len(tokens):
        if tokens[k][0] != "<<":
            k += 1
            continue
        try:
            value, after, _end = _pdf_value(tokens, k)
        except Exception:  # an unclosed dictionary, nesting beyond the recursion limit
            k += 1
            continue
        if after < len(tokens) and tokens[after][0] in ("BDC", "DP"):
            cuts += [value[1][key][1:] for key in _STRUCT_TEXTS if key in value[1]]
        k = after
    for start, end in sorted(cuts, reverse=True):
        src = src[:start] + " " + src[end:]
    if cuts:
        doc.update_stream(xref, src.encode("latin-1"))


def _drop_marked_texts(page: pymupdf.Page) -> None:
    """Rule of ``apply_redactions`` (B13 of step 51): on a redacted page, the marked content
    loses its replacement and description texts (``_STRUCT_TEXTS``), as the structure tree
    does (B10): in the inline property lists of each BDC and DP of the page content, in the
    named ones of its /Resources /Properties (inherited from the page tree too), and the same
    in each Form XObject, tiling pattern cell and soft mask group it paints (``_painted``),
    down their own resources. Which sequence the zone covers is not measured, so the whole
    page counts; the marking itself (BDC, EMC, /MCID) stays. An object shared with another
    page loses its texts there too."""
    doc = page.parent
    owners = [(page.xref, page.get_contents(), True)]
    owners += [(x, [x], False) for x, kind in _painted(page) if kind != "image"]
    for owner, streams, inherit in owners:
        for xref in streams:
            _drop_inline_texts(doc, xref)
        res = _resources(doc, owner, inherit)
        props = _sub_dict(doc, res[0], res[1], "Properties") if res is not None else None
        if props is not None:
            holder, prefix, entries = props
            for name, value in entries.items():
                if value[0] == "ref":
                    _drop_keys(doc, value[1], "")
                elif value[0] == "dict":
                    _drop_keys(doc, holder, prefix + name + "/")


# Rule of MuPDF 1.28 for a character under a redaction, measured (step 51, B14): its box
# (the one ``get_text("rawdict")`` gives) shrunk by a tenth of its width and of its height on
# each side must overlap the zone; a box that only grazes the zone keeps its character.
_GLYPH_SHRINK = 0.1
_OVERLAP = 1e-3  # points: an overlap thinner than this is a graze (rounding of the two reads)


def _covered(box: pymupdf.Rect, zone: pymupdf.Rect) -> bool:
    """Whether ``apply_redactions`` takes the character of ``box`` under ``zone``
    (``_GLYPH_SHRINK``); a box of null area counts when it lies in the zone (``_touches``)."""
    dx, dy = box.width * _GLYPH_SHRINK, box.height * _GLYPH_SHRINK
    core = pymupdf.Rect(box.x0 + dx, box.y0 + dy, box.x1 - dx, box.y1 - dy)
    if core.is_empty:
        return _touches(core, zone)
    return min(core.x1, zone.x1) - max(core.x0, zone.x0) > _OVERLAP \
        and min(core.y1, zone.y1) - max(core.y0, zone.y0) > _OVERLAP


def _still_readable(page: pymupdf.Page, zones: list[pymupdf.Rect]) -> bool:
    """Rule of ``apply_redactions`` (B14 of step 51): whether a readable character that the
    zones cover (``_covered``) is still on ``page`` once they are applied. The page content
    is read again as ``textedit`` reads it (``rawdict``, unrotated page, the space of the
    zones): text MuPDF does not filter (a tiling pattern cell, a soft mask group) shows here."""
    blocks = textedit._text(page, "rawdict")["blocks"]
    for block in blocks:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    c = ch["c"]
                    if textedit._is_space(c) or not textedit._readable(c):
                        continue
                    box = pymupdf.Rect(ch["bbox"])
                    if any(_covered(box, zone) for zone in zones):
                        return True
    return False


# Rule of B19 of step 51, turned into a list of what is allowed (B21, B22, B23): the containers
# MuPDF does not filter are read by a reader of their own, closed to whatever it does not know.
# The operators a container may hold: paths, clipping, colour and graphics state, shadings, and
# the glyph metrics of a Type3 procedure; ``Do`` of a form is judged apart.
_DRAWING_OPERATORS = frozenset((
    "m", "l", "c", "v", "y", "h", "re", "S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n",
    "W", "W*", "q", "Q", "cm", "w", "J", "j", "M", "d", "ri", "i", "gs", "CS", "cs", "SC",
    "SCN", "sc", "scn", "G", "g", "RG", "rg", "K", "k", "sh", "d0", "d1"))
_PDF_NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)")
_NAME_ESCAPE = re.compile(r"#([0-9A-Fa-f]{2})")
# Font subtypes MuPDF never reads as a Type3 (any other one, or none, counts as a Type3).
_NOT_TYPE3 = frozenset(("/Type0", "/Type1", "/MMType1", "/TrueType"))
# Keys that make a /Subtype /Form XObject painted otherwise than by its content (B25):
# /Subtype2 (MuPDF paints /Subtype2 /Image as an image), a PostScript /PS, an /OPI proxy, the
# /Ref of a reference form. A form holding one refuses.
_NOT_PLAIN_FORM = ("Subtype2", "PS", "OPI", "Ref")


class _Refused(Exception):
    """A container of the page cannot be proven to paint paths only (rule of B19)."""


class _ShadingRefused(_Refused):
    """A shading of the page cannot be proven to hold no data (B30 of step 51)."""


def _decoded_name(text: str) -> str:
    """The name ``/N`` with its ``#xx`` escapes decoded, as MuPDF compares names."""
    return _NAME_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)


def _plain(value: tuple) -> tuple:
    """A value of ``_pdf_value`` with names and keys decoded and dictionaries reduced to
    {key: value}."""
    if value[0] == "dict":
        return "dict", {_decoded_name("/" + key)[1:]: _plain(entry[0]) for key, entry in value[1].items()}
    if value[0] == "array":
        return "array", [_plain(item) for item in value[1]]
    if value[0] == "name":
        return "name", _decoded_name(value[1])
    return value


def _drawing_tokens(src: str) -> list[tuple[str, str]]:
    """The tokens of the content stream ``src`` of a container MuPDF does not filter, each
    (kind, text): ``"num"``, ``"name"`` (decoded), ``"op"`` (one of ``_DRAWING_OPERATORS``, or
    ``Do``), or a delimiter of an array or dictionary. Anything else refuses (``_Refused``):
    a comment, a string, a procedure, an operator out of the list (text, image, marked
    content, compatibility), a token this reader does not know."""
    tokens: list[tuple[str, str]] = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in _PDF_SPACE:
            i += 1
        elif src.startswith("<<", i) or src.startswith(">>", i):
            tokens.append((src[i:i + 2], src[i:i + 2]))
            i += 2
        elif c in "[]":
            tokens.append((c, c))
            i += 1
        elif c in _PDF_DELIMITERS and c != "/":
            raise _Refused(f"delimiter {c!r}")  # %, a string, a procedure
        else:
            j = i + 1
            while j < n and src[j] not in _PDF_SPACE and src[j] not in _PDF_DELIMITERS:
                j += 1
            text = src[i:j]
            if c == "/":
                tokens.append(("name", _decoded_name(text)))
            elif _PDF_NUMBER.fullmatch(text):
                tokens.append(("num", text))
            elif text in _DRAWING_OPERATORS or text == "Do":
                tokens.append(("op", text))
            else:
                raise _Refused("operator out of the list")
            i = j
    return tokens


# The operands each operator of ``_drawing_tokens`` takes, by kinds: "n" a number, "i" an
# integer, "/" a name, "a" an array of numbers; "*" the numbers of a colour (any count), then
# at most one name for "scn" and "SCN" (B24 of step 51).
_OPERANDS = {
    "Do": "/", "gs": "/", "sh": "/", "cs": "/", "CS": "/", "ri": "/",
    "cm": "nnnnnn", "re": "nnnn", "m": "nn", "l": "nn", "c": "nnnnnn", "v": "nnnn", "y": "nnnn",
    "w": "n", "M": "n", "i": "n", "g": "n", "G": "n", "J": "i", "j": "i", "d": "an",
    "rg": "nnn", "RG": "nnn", "k": "nnnn", "K": "nnnn", "d0": "nn", "d1": "nnnnnn",
    "sc": "*", "SC": "*", "scn": "*/", "SCN": "*/",
    **{op: "" for op in ("h", "S", "s", "f", "F", "f*", "B", "B*", "b", "b*", "n", "W", "W*", "q", "Q")},
}


def _operations(tokens: list[tuple[str, str]]) -> list[tuple[str, list[tuple[str, str]]]]:
    """Each operator of ``tokens`` with the whole stack of operands set since the previous one,
    each operand ("num" | "int" | "name" | "array", text). A stack of another shape than
    ``_OPERANDS`` gives, a dictionary, a nested array, or operands left at the end refuse: MuPDF
    reads the first name of a stack, so no operand may sit beside the one judged (B24)."""
    result: list[tuple[str, list[tuple[str, str]]]] = []
    stack: list[tuple[str, str]] = []
    array: list[str] | None = None
    for kind, text in tokens:
        if array is not None:
            if kind == "]":
                stack.append(("array", " ".join(array)))
                array = None
            elif kind == "num":
                array.append(text)
            else:
                raise _Refused("an array that holds anything but numbers")
        elif kind == "[":
            array = []
        elif kind == "num":
            stack.append(("int" if re.fullmatch(r"[+-]?\d+", text) else "num", text))
        elif kind == "name":
            stack.append(("name", text))
        elif kind == "op":
            shape = _OPERANDS[text]
            kinds = [k for k, _t in stack]
            if shape.startswith("*"):
                numbers = kinds[:-1] if shape == "*/" and kinds and kinds[-1] == "name" else kinds
                ok = all(k in ("num", "int") for k in numbers)
            else:
                want = {"n": ("num", "int"), "i": ("int",), "/": ("name",), "a": ("array",)}
                ok = len(kinds) == len(shape) and all(k in want[s] for k, s in zip(kinds, shape))
            if not ok:
                raise _Refused(f"operands of an unexpected shape for {text}")
            result.append((text, stack))
            stack = []
        else:
            raise _Refused("a dictionary or a stray delimiter among the operands")
    if stack or array is not None:
        raise _Refused("operands left at the end of the stream")
    return result


def _unfiltered_picture(page: pymupdf.Page) -> str | None:
    """Rule of ``apply_redactions`` (B19, B21, B22, B23 of step 51): whether ``page`` may paint,
    through what MuPDF does not filter, anything but paths; None when it may not, else the cause,
    ``"unfiltered_shading"`` for a shading (rule 3) and ``"unfiltered_content"`` otherwise.
    MuPDF filters the page content and
    its Form XObjects, never the cell of a tiling pattern, the /G group of a soft mask, nor the
    glyph procedures of a Type3 font (measured: a glyph drawn by ``d0`` paints out of its box,
    and the procedure of a glyph taken stays in the font the other glyphs keep). Where such a
    container paints is not bounded, so the rule reads the whole page, and it reads by a list
    of what is allowed, never by a list of what is forbidden: in doubt, it refuses.

    1. The containers are found without trusting a key: from the resources of the page and
       of every form they reach, each entry of /Pattern is a cell when its /PatternType,
       followed through references, is exactly the integer 1, a shading pattern when it is
       exactly the integer 2, and refuses otherwise (B31: MuPDF rounds a real 1.6 to 2); each font of /Font, and of the /Font of an
       /ExtGState, is a Type3 unless its /Subtype is a known other kind (``_NOT_TYPE3``); each
       /ExtGState whose /SMask is not /None holds a group. A form is a form only when its
       /Subtype, followed the same way, is /Form and it holds none of the keys that make it
       painted otherwise (``_NOT_PLAIN_FORM``: MuPDF paints /Subtype2 /Image as an image, B25);
       an XObject of any other kind than such a form or an image refuses.
    2. Each container passes only if every token of its content, and of the forms it paints
       at any depth, is a drawing operator of ``_DRAWING_OPERATORS`` or one of its operands
       (``_drawing_tokens``), each operator holding exactly the stack of operands ``_OPERANDS``
       gives (``_operations``, B24), and if every resource it names is allowed: a form read the same
       way, a cell read the same way, an /ExtGState without /Font, without /Shading and
       without an active /SMask. A name its resources do not hold, a value of an unexpected
       type, a broken reference, an undecodable stream, a loop or nesting beyond
       ``_MAX_DEPTH`` refuse.
    3. MuPDF's redaction removes no shading, wherever it is painted, even an ordinary one (B30,
       B32: a word drawn by dots of plain radial shadings stays whole): no shading is allowed.
       An entry of /Shading of the resources of the page and of the forms it reaches, a shading
       pattern, an /ExtGState holding /Shading, and ``sh`` in a container each refuse.

    A container without resources of its own is read against those of its painter and of
    the page, each holding the name having to allow it."""
    doc = page.parent
    loaded: dict[int, tuple | None] = {}

    def load(xref: int) -> tuple | None:
        if xref not in loaded:
            loaded[xref] = None
            if 0 < xref < doc.xref_length():
                try:
                    src = doc.xref_object(xref, compressed=True)
                    loaded[xref] = _plain(_pdf_value(_pdf_tokens(src), 0)[0])
                except Exception:  # a free entry, a damaged source, nesting too deep
                    loaded[xref] = None
        return loaded[xref]

    def resolve(value: tuple | None) -> tuple[int | None, tuple | None]:
        """(xref of the last object reached, its value) of ``value``, references followed."""
        xref = None
        for _ in range(_MAX_DEPTH):
            if value is None or value[0] != "ref":
                return xref, value
            xref, value = value[1], load(value[1])
        return None, None

    def entry(holder: tuple | None, key: str) -> tuple | None:
        """The value ``key`` of the dictionary ``holder``, followed; None when missing."""
        if holder is None or holder[0] != "dict" or key not in holder[1]:
            return None
        value = resolve(holder[1][key])[1]
        if value is None or value == ("atom", "null"):
            return None
        return value

    def stream(value: tuple | None) -> tuple[int, tuple]:
        """The xref and dictionary of the stream ``value`` refers to, or refuse."""
        xref, target = resolve(value)
        if xref is None or target is None or target[0] != "dict" or not doc.xref_is_stream(xref):
            raise _Refused("a container is no stream")
        return xref, target

    def dictionary(value: tuple | None) -> dict:
        if value is None or value[0] != "dict":
            raise _Refused("a value of an unexpected type")
        return value[1]

    def own_resources(head: tuple) -> tuple | None:
        res = entry(head, "Resources")
        if res is not None and res[0] != "dict":
            raise _Refused("resources of an unexpected type")
        return res

    def names(candidates: list[tuple], category: str, name: str) -> list[tuple]:
        """What the resources ``candidates`` hold under ``category`` and ``name``; none refuses."""
        found = []
        for res in candidates:
            group = entry(res, category)
            held = dictionary(group) if group is not None else {}
            if name[1:] in held:
                found.append(held[name[1:]])
        if not found:
            raise _Refused("a name the resources do not hold")
        return found

    def plain_state(value: tuple | None) -> None:
        """An /ExtGState a container sets: allowed without /Font and without an active /SMask."""
        held = dictionary(resolve(value)[1])
        if "Shading" in held:
            raise _ShadingRefused("a graphics state that holds a shading")
        if "Font" in held or entry(("dict", held), "SMask") not in (None, ("name", "/None")):
            raise _Refused("a graphics state that sets a font or a soft mask")

    def plain_form(head: tuple) -> bool:
        """Whether the XObject ``head`` is a form without ambiguity (B25)."""
        return entry(head, "Subtype") == ("name", "/Form") \
            and not any(key in head[1] for key in _NOT_PLAIN_FORM)

    checked: dict[tuple, bool] = {}
    reading: set[int] = set()

    def read(value: tuple, candidates: list[tuple], depth: int) -> None:
        """Rule 2: the container ``value`` (a reference to a stream) paints paths only."""
        xref, head = stream(value)
        own = own_resources(head)
        context = [own] if own is not None else candidates
        key = (xref, tuple(id(res) for res in context))
        if key in checked:
            return
        if depth > _MAX_DEPTH or xref in reading:
            raise _Refused("a loop, or nesting too deep")
        reading.add(xref)
        try:
            data = doc.xref_stream(xref)
        except Exception:  # an undecodable filter
            data = None
        if data is None:
            raise _Refused("an unreadable stream")
        for text, stack in _operations(_drawing_tokens(data.decode("latin-1"))):
            if text not in ("gs", "scn", "SCN", "Do", "sh"):
                continue
            operand = stack[-1] if stack else ("", "")
            if operand[0] != "name":
                continue  # a colour of scn or SCN given by numbers; the others hold a name
            if text == "sh":
                raise _ShadingRefused("a shading painted by sh")
            elif text == "gs":
                for held in names(context, "ExtGState", operand[1]):
                    plain_state(held)
            elif text == "Do":
                for target in names(context, "XObject", operand[1]):
                    _x, form = stream(target)
                    if not plain_form(form):
                        raise _Refused("an XObject that is no form")
                    read(target, context, depth + 1)
            else:
                for target in names(context, "Pattern", operand[1]):
                    pattern(target, context, depth + 1)
        reading.discard(xref)
        checked[key] = True

    def pattern(value: tuple, candidates: list[tuple], depth: int) -> None:
        """Rule 1: an entry of /Pattern is a cell to read when its /PatternType is exactly 1,
        a shading pattern (rule 3) when it is exactly 2; any other type refuses (B31)."""
        kind = entry(("dict", dictionary(resolve(value)[1])), "PatternType")
        if kind == ("atom", "2"):
            raise _ShadingRefused("a shading pattern")
        if kind != ("atom", "1"):
            raise _Refused("a pattern of an unexpected type")
        read(value, candidates, depth)

    def font(value: tuple, candidates: list[tuple], depth: int) -> None:
        """Rule 1: a font is a Type3 to read unless its subtype is a known other kind."""
        head = dictionary(resolve(value)[1])
        if entry(("dict", head), "Subtype") in [("name", kind) for kind in _NOT_TYPE3]:
            return
        own = own_resources(("dict", head))
        context = [own] if own is not None else candidates
        procs = entry(("dict", head), "CharProcs")
        for proc in dictionary(procs).values():
            read(proc, context, depth + 1)

    def state(value: tuple, candidates: list[tuple], depth: int) -> None:
        """Rule 1: the /Font and the /SMask group of a graphics state of a filtered scope."""
        head = ("dict", dictionary(resolve(value)[1]))
        if "Shading" in head[1]:
            raise _ShadingRefused("a graphics state that holds a shading")
        if "Font" in head[1]:
            pair = entry(head, "Font")
            if pair is None or pair[0] != "array" or len(pair[1]) != 2:
                raise _Refused("a /Font of a graphics state of an unexpected type")
            font(pair[1][0], candidates, depth)
        mask = entry(head, "SMask")
        if mask is None or mask == ("name", "/None"):
            return
        if "G" not in dictionary(mask):
            raise _Refused("a soft mask without its group")
        read(mask[1]["G"], candidates, depth + 1)

    scopes: set[int] = set()

    def scope(res: tuple | None, page_res: list[tuple], depth: int) -> None:
        """Rule 1, in resources MuPDF filters (the page's, a form's): find each container."""
        if res is None:
            return
        if depth > _MAX_DEPTH:
            raise _Refused("nesting too deep")
        candidates = [res] + [r for r in page_res if r is not res]
        xobjects = entry(res, "XObject")
        for value in dictionary(xobjects).values() if xobjects is not None else ():
            xref, head = stream(value)
            kind = entry(head, "Subtype")
            if plain_form(head):
                if xref not in scopes:
                    scopes.add(xref)
                    scope(own_resources(head), page_res, depth + 1)
            elif kind != ("name", "/Image"):
                raise _Refused("an XObject of an unknown kind")
        shadings = entry(res, "Shading")
        if shadings is not None and dictionary(shadings):
            raise _ShadingRefused("resources that hold a shading")
        patterns = entry(res, "Pattern")
        for value in dictionary(patterns).values() if patterns is not None else ():
            pattern(value, candidates, depth)
        fonts = entry(res, "Font")
        for value in dictionary(fonts).values() if fonts is not None else ():
            font(value, candidates, depth)
        states = entry(res, "ExtGState")
        for value in dictionary(states).values() if states is not None else ():
            state(value, candidates, depth)

    try:
        where = _resources(doc, page.xref, True)
        if where is None:
            return False
        holder, prefix = where
        page_res = load(holder)
        if prefix:
            page_res = entry(page_res, "Resources")
        if page_res is None or page_res[0] != "dict":
            raise _Refused("resources of the page of an unexpected type")
        scope(page_res, [page_res], 0)
    except _ShadingRefused:
        return "unfiltered_shading"
    except _Refused:
        return "unfiltered_content"
    except RecursionError:
        return "unfiltered_content"
    return None


def apply_redactions(page, revision) -> dict:
    """Erase what lies under the pending redactions of ``page`` (None: every page).

    Rule: once a zone is applied, nothing that touches it stays on the page. Links,
    form fields (widgets) and annotations (the Redact ones being applied aside)
    whose rectangle cuts the zone are removed, since their content (address,
    value, text) may carry what is erased; what does not touch the zone stays.

    Rule: the zone and the rectangles of the objects are compared in one space, the
    one their /Rect (and /QuadPoints) are stored in within the file, whatever the
    rotation or the crop of the page. No page matrix comes between them:
    ``page.transformation_matrix`` ignores the CropBox offset on a turned page (B15).

    Rule: a removed object is emptied, not only detached (B16, B17). Any reference
    left elsewhere (structure tree /OBJR, /AcroForm /CO, another page, a parent
    field) keeps an object alive through the garbage collection of the save, so the
    object is taken out of the arrays that list it (/Annots of the page, /Fields,
    /Kids of its parent, /CO) and its dictionary is rewritten with only /Type,
    /Subtype, /Rect and /F. The same for what goes with it: its Popup, its replies,
    and a parent field left without any widget. The structure tree keeps its /OBJR
    entries, now pointing at empty objects. Exception (B21): a link that the /Annots
    of another page cites too is only detached from the redacted page, the other
    page keeping it (a link draws nothing; a zone over it on that page removes it
    there in turn). A shared field or annotation is emptied anyway and taken out of
    the /Annots of every page: it shows the same content at the same place on both
    pages, so keeping it would leave the content of the zone visible there.

    Rule (rule 3 of step 25, B43): a field one of whose widgets the zone covers
    loses its value everywhere, on its other widgets and pages too
    (``_forget_value``): the value of the zone is nowhere in the saved file.

    Rule: a number is read through a reference (B18, B19): /Rect and /QuadPoints, of
    the zone as of the objects, may be indirect, as each of their items. A rectangle
    of null area (a point, a segment) that lies in the zone touches it (B20).

    Rule (B07 of step 51): nothing a zone covers stays in a derived copy of the page either
    (``_drop_copies``): thumbnail, private data of the producer, XMP thumbnails, other
    versions of its images go, whoever posed the marks, from the page and from everything it
    paints at any depth (B16): forms, pattern cells, soft mask groups, images. Nor in an
    original the page tree keeps (B15): the resources of the /Pages nodes above a redacted
    page go down to each page that reads them (``_resources_down_the_tree``), so the
    filtered copy MuPDF writes for the page is the only one it names.

    Rule (B10 of step 51): nor in the structure tree of a tagged PDF: an element whose
    content is on a redacted page, and its ancestors, lose /Alt, /ActualText, /E and /T
    (``_drop_structure_texts``); the tree and its tags stay. Nor in the marked content of
    the page (B13): the property lists of its BDC and DP, inline or named, in the page and
    the forms it paints, lose the same texts (``_drop_marked_texts``); the marking stays.

    Each zone goes through ``textedit.erase`` of step 04 (its contract for step
    05), which puts back the rest of a line MuPDF moves when a word in its middle is
    removed: text touching the zone is removed, the pixels of images under it are
    blanked (the rest of each image kept), drawings entirely covered are removed and
    those reaching out of the zone kept, the fill colour of the annotation is
    painted. ``erase`` also puts back the links under the zone (what "Corriger le
    texte" needs); the rule above then removes them. Nothing beside a zone changes,
    and ``document.apply`` makes it all undoable until the document is saved.

    Rule (B14 of step 51): an application that leaves a readable character under a zone
    applies nothing. Once each page is done, its text is read again (``_still_readable``,
    with the rule MuPDF uses to take a character, ``_covered``); a character still covered
    (painted by a tiling pattern cell or a soft mask group, which MuPDF does not filter, or
    by anything else it misses) raises ``RuntimeError``: ``document.apply`` restores the
    document, the zones stay pending, and the page says nothing was applied (B12).

    Rule (B19, B21, B22, B23 of step 51): nor does an application whose page, once done,
    may still paint anything but paths through what MuPDF does not filter
    (``_unfiltered_picture``: a tiling pattern cell, a soft mask group, a Type3 glyph
    procedure, and the forms they paint, found without trusting a key and read by a list of
    the drawing operators allowed, any other token, value or resource refusing). Where such a
    container paints is not bounded, so one found anywhere on the redacted page fails the
    whole application the same way, even far from the zones: a refusal too many rather than
    pixels or a word kept whole in the file under a black rectangle. The same for a shading
    that may hold data (B30): MuPDF removes no shading, so only an axial or radial one of
    plain functions is allowed on a redacted page, the refusal saying its own cause.
    """
    with document.locked() as doc:
        _check_revision(revision)
        pages = _redaction_pages(doc, page)

        def run(d: pymupdf.Document) -> None:
            redacted: set[int] = set()
            removed: set[int] = set()
            _resources_down_the_tree(d, [d.page_xref(n) for n in pages])
            for n in pages:
                p = d[n]
                marks = []
                for xref in [a.xref for a in p.annots(types=[pymupdf.PDF_ANNOT_REDACT])]:
                    annot = p.load_annot(xref)
                    fill = annot.colors.get("fill")
                    marks.append((_zones(annot), tuple(fill) if fill else False))
                    p.delete_annot(annot)
                for zones, fill in marks:
                    for zone, pdf_zone in zones:
                        textedit.erase(p, zone, images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                                       graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                                       fill=fill)
                        removed |= _remove_touching(p, pdf_zone)
                if marks:
                    _drop_copies(p)
                    _drop_marked_texts(p)
                    redacted.add(p.xref)
                    if _still_readable(p, [zone for zones, _f in marks for zone, _z in zones]):
                        # no word nor value here: the message reaches the page (B12)
                        raise RuntimeError("text under a redaction zone is still readable after it")
                    cause = _unfiltered_picture(p)
                    if cause:
                        # no word nor value here either (B12); the page and the cause reach the page (B27, B30)
                        raise _UnfilteredPage(n, cause)
            if redacted:
                _drop_structure_texts(d, redacted, removed)

        label = "Application des caviardages" if page is None else "Application des caviardages de la page"
        try:
            document.apply("redactions-apply", run, label=label)
        except document.OperationFailed as exc:
            # B27: the refusal by the rule of B19 says its own cause, the others keep the answer of B12
            if isinstance(exc.__cause__, _UnfilteredPage):
                exc.extra["cause"] = exc.__cause__.cause
                exc.extra["page"] = exc.__cause__.page + 1
            raise
        return document.info()


# ---- what a redaction does not reach --------------------------------------------------
#
# A zone erases what a page shows. The same words may stand in the title, in a bookmark or in an
# attached file: the page tells the user, who chooses to remove them or not.

_INFO_OF_PROGRAMS = {"Producer", "Creator", "CreationDate", "ModDate", "Trapped"}
_XMP_WORDS = {f"{{{_NS['dc']}}}{name}" for name in ("title", "creator", "description", "subject")} \
    | {f"{{{_NS['pdf']}}}Keywords"}


def _describes_itself(doc: pymupdf.Document) -> bool:
    """Whether the metadata hold more than the program and the dates (a title, an author...)."""
    kind, ref = doc.xref_get_key(-1, "Info")
    if kind == "xref":
        info = int(ref.split()[0])
        for key in set(doc.xref_get_keys(info)) - _INFO_OF_PROGRAMS:
            if doc.xref_get_key(info, key)[1].strip():
                return True
    elif any((doc.metadata or {}).get(k) for k in ("title", "author", "subject", "keywords")):
        return True
    xml = doc.get_xml_metadata() if doc.xref_xml_metadata() > 0 else ""
    if not xml.strip():  # MuPDF cites the emptied packet again in memory once the document is written
        return False
    try:
        root = ET.fromstring(_split_packet(xml)[1])
    except (ET.ParseError, ValueError):
        return True  # it cannot be read: it may hold anything
    return any((el.tag in _XMP_WORDS and "".join(el.itertext()).strip())
               or any(name in _XMP_WORDS and value.strip() for name, value in el.attrib.items())
               for el in root.iter())


def _leftovers(doc: pymupdf.Document) -> dict:
    return {"metadata": _describes_itself(doc), "bookmarks": len(doc.get_toc(simple=True)),
            "attachments": doc.embfile_count()}


def leftovers() -> dict:
    """``{revision, pending, metadata, bookmarks, attachments}``: the zones not applied yet, then what
    the document holds outside its pages, where the words of a redaction may still be read."""
    with document.locked() as doc:
        return {"revision": document.info()["revision"],
                "pending": sum(len(p["rects"]) for p in _redactions(doc)), **_leftovers(doc)}


def _remove_attachments(doc: pymupdf.Document) -> None:
    """Remove the attached files of the document, their content emptied (an object may be cited
    elsewhere, /AF of an electronic invoice). A file attached by a note of a page stays: it shows."""
    shown: set[int] = set()

    def files_of(spec: int) -> set[int]:
        found = set()
        for key in ("EF/F", "EF/UF", "EF/DOS", "EF/Mac", "EF/Unix"):
            kind, ref = doc.xref_get_key(spec, key)
            if kind == "xref":
                found.add(int(ref.split()[0]))
        return found

    for page in doc:
        for xref in [a.xref for a in page.annots(types=[pymupdf.PDF_ANNOT_FILE_ATTACHMENT])]:
            kind, ref = doc.xref_get_key(xref, "FS")
            if kind == "xref":
                spec = int(ref.split()[0])
                shown |= {spec} | files_of(spec)
            else:
                shown |= {int(r[0]) for r in _REF.findall(doc.xref_get_key(xref, "FS/EF")[1])}
    for _ in range(doc.embfile_count()):
        doc.embfile_del(0)
    specs, files = [], set()
    for xref in range(1, doc.xref_length()):
        try:
            keys = doc.xref_get_keys(xref)
        except Exception:  # a free entry
            continue
        if xref in shown:
            continue
        if "EF" in keys:
            specs.append(xref)
            files |= files_of(xref)
        elif "Type" in keys and doc.xref_get_key(xref, "Type")[1] == "/EmbeddedFile":
            files.add(xref)
    for xref in files - shown:
        if doc.xref_is_stream(xref):
            doc.update_stream(xref, b" ", compress=False)
            for key in ("Params", "Subtype", "Desc"):
                doc.xref_set_key(xref, key, "null")
    for xref in specs:
        doc.update_object(xref, "<</Type/Filespec>>")
    if doc.xref_get_key(doc.pdf_catalog(), "AF")[0] != "null":
        doc.xref_set_key(doc.pdf_catalog(), "AF", "null")


def remove_leftovers(revision) -> dict:
    """Remove the metadata, the bookmarks and the attached files, as one undoable operation."""
    with document.locked() as doc:
        _check_revision(revision)
        if not any(_leftovers(doc).values()):
            return document.info()

        def run(d: pymupdf.Document) -> None:
            _remove_attachments(d)
            d.set_toc([])
            kind, ref = d.xref_get_key(-1, "Info")
            if kind == "xref":
                d.update_object(int(ref.split()[0]), "<<>>")
            d.set_metadata({})
            xmp = d.xref_xml_metadata()
            if xmp > 0:
                d.update_stream(xmp, b" ", compress=False)
                d.del_xml_metadata()
            left = [name for name, value in _leftovers(d).items() if value]
            if left:
                raise RuntimeError(f"still there after the removal: {', '.join(left)}")

        document.apply("leftovers-remove", run, label="Retrait des métadonnées, signets et pièces jointes")
        return document.info()


class _UnfilteredPage(RuntimeError):
    """Refusal of ``apply_redactions`` by the rule of B19: ``page`` (0 based) paints through
    what MuPDF does not filter, for ``cause`` (``_unfiltered_picture``). The message names no
    word nor value of the document."""

    def __init__(self, page: int, cause: str):
        super().__init__("a redacted page paints a shading the redaction cannot filter"
                         if cause == "unfiltered_shading" else
                         "a redacted page paints an image or text the redaction cannot filter")
        self.page = page
        self.cause = cause


def remove_redactions(page, revision) -> dict:
    """Remove the pending redactions of ``page`` (None: every page), content untouched."""
    with document.locked() as doc:
        _check_revision(revision)
        pages = _redaction_pages(doc, page)

        def run(d: pymupdf.Document) -> None:
            for n in pages:
                p = d[n]
                for xref in [a.xref for a in p.annots(types=[pymupdf.PDF_ANNOT_REDACT])]:
                    p.delete_annot(p.load_annot(xref))

        label = "Retrait des caviardages" if page is None else "Retrait des caviardages de la page"
        document.apply("redactions-remove", run, label=label)
        return document.info()


# ---- marks drawn by the application (step 51) ---------------------------------------
#
# A mark is a Redact annotation, the same object ``apply_redactions`` applies; the ones
# posed here are black (the rectangle left once applied). Rectangles travel in the space
# of the UNROTATED page (``Annot.rect``, ``get_text("words")``), whatever the rotation or
# the CropBox: PyMuPDF maps them to the space of the file (``/Rect``). A mark of one
# rectangle is ``editable`` (moved, resized); a mark of several zones (an occurrence cut
# by a line break, or a mark with /QuadPoints made elsewhere) can only be deleted.

MARK_FILL = (0, 0, 0)
MAX_MARKS = 2000         # marks posed by one call
MAX_FIND_TEXT = 200
# Zones of one mark (an occurrence over several lines). Rule (B08): no limit cuts what
# « Chercher et masquer » found. An occurrence gets one zone per line, a line per word at
# most; the longest one has a word per token of the free text (``MAX_FIND_TEXT``
# characters, one letter and one space each), an IBAN 34 characters.
MAX_ZONES = max(MAX_FIND_TEXT // 2 + 1, 34)
MIN_SIDE = 1.0           # points: a mark smaller than this is no mark
MARK_LABELS = {
    "draw": "Pose d'une zone à masquer",
    "selection": "Marquage de la sélection",
    "move": "Déplacement d'une zone à masquer",
    "resize": "Redimensionnement d'une zone à masquer",
    "delete": "Suppression d'une zone à masquer",
}


def _page_of(doc: pymupdf.Document, page) -> pymupdf.Page:
    if isinstance(page, bool) or not isinstance(page, int):
        raise _refuse("structure_bad_request", "page must be an integer")
    if not 0 <= page < doc.page_count:
        raise _refuse("structure_no_such_page", f"no page {page}", status=404)
    return doc[page]


def _zone(page: pymupdf.Page, value) -> pymupdf.Rect:
    """A rectangle ``[x0, y0, x1, y1]`` of the unrotated page, clipped to the page.

    Rule (B01): the clip is the page in the same space as the zone, the UNROTATED page
    (the CropBox brought to 0 0), never ``page.rect``, which is the page turned: on a page
    turned by 90 or 270 degrees, it would refuse or cut a mark over a word that « Appliquer »
    would then leave, whole or in part."""
    if not isinstance(value, (list, tuple)) or len(value) != 4 or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
            for v in value):
        raise _refuse("structure_bad_zone", "a zone is four finite numbers")
    unrotated = pymupdf.Rect(0, 0, page.cropbox.width, page.cropbox.height)
    rect = pymupdf.Rect(value).normalize() & unrotated
    if rect.is_empty or rect.width < MIN_SIDE or rect.height < MIN_SIDE:
        raise _refuse("structure_bad_zone", "the zone is empty or outside the page")
    return rect


def _file_rect(page: pymupdf.Page, rect: pymupdf.Rect) -> list[float]:
    """``rect`` (unrotated page) in the space of the file, as MuPDF stores a /Rect:
    ``page.transformation_matrix`` ignores the CropBox offset of a turned page (B15),
    so a scratch annotation is posed, read and taken off again."""
    scratch = page.add_redact_annot(rect)
    numbers = _pdf_numbers(page.parent, scratch.xref, "Rect") or [0.0] * 4
    page.delete_annot(scratch)
    return numbers


def _pose(page: pymupdf.Page, rects: list[pymupdf.Rect]) -> None:
    """One black mark over ``rects``: its /Rect their union, and /QuadPoints one quad per
    rectangle when there are several (``_zones`` erases each one alone).

    Rule (B02): what a mark shows covered is what « Appliquer » erases. MuPDF draws the
    appearance of a Redact annotation (a frame and a cross) over its /Rect, the union of
    the zones, which would show covered the words between them, in this page and in any
    other reader; a mark of several zones gets an appearance drawn zone by zone."""
    union = pymupdf.Rect(rects[0])
    for r in rects[1:]:
        union |= r
    quads = [_file_rect(page, r) for r in rects] if len(rects) > 1 else []
    annot = page.add_redact_annot(union, fill=MARK_FILL)
    if quads:
        doc = page.parent
        points = []
        for x0, y0, x1, y1 in quads:
            points += [x0, y1, x1, y1, x0, y0, x1, y0]
        doc.xref_set_key(annot.xref, "QuadPoints", "[" + " ".join(f"{v:g}" for v in points) + "]")
        _zone_appearance(doc, annot.xref, quads)


def _zone_appearance(doc: pymupdf.Document, xref: int, quads: list[list[float]]) -> None:
    """Give the Redact annotation ``xref`` a normal appearance that draws, as MuPDF does
    for one rectangle (red frame and cross), each of ``quads`` (space of the file) alone."""
    kind, value = doc.xref_get_key(xref, "AP/N")
    m = _REF.fullmatch(value.strip()) if kind == "xref" else None
    if m is None:  # no appearance stream to rewrite: make one
        stream = doc.get_new_xref()
        doc.update_object(stream, "<< /Type /XObject /Subtype /Form >>")
        doc.update_stream(stream, b" ")
        doc.xref_set_key(xref, "AP", f"<< /N {stream} 0 R >>")
    else:
        stream = int(m.group(1))
    ops = ["1 0 0 RG", "1 w"]
    for x0, y0, x1, y1 in quads:
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        a, b = min(1.0, (x1 - x0) / 4), min(1.0, (y1 - y0) / 4)  # inside the zone, as MuPDF
        x0, y0, x1, y1 = x0 + a, y0 + b, x1 - a, y1 - b
        ops += [f"{x0:g} {y0:g} {x1 - x0:g} {y1 - y0:g} re S",
                f"{x0:g} {y0:g} m {x1:g} {y1:g} l S", f"{x0:g} {y1:g} m {x1:g} {y0:g} l S"]
    xs = [v for q in quads for v in (q[0], q[2])]
    ys = [v for q in quads for v in (q[1], q[3])]
    doc.xref_set_key(stream, "BBox", f"[{min(xs):g} {min(ys):g} {max(xs):g} {max(ys):g}]")
    doc.xref_set_key(stream, "Matrix", "[1 0 0 1 0 0]")
    doc.update_stream(stream, "\n".join(ops).encode())


def _mark(page: pymupdf.Page, xref) -> pymupdf.Annot:
    if isinstance(xref, bool) or not isinstance(xref, int):
        raise _refuse("structure_bad_request", "xref must be an integer")
    for annot in page.annots(types=[pymupdf.PDF_ANNOT_REDACT]):
        if annot.xref == xref:
            return annot
    raise _refuse("structure_no_such_mark", "no pending mark there", status=404)


def marks() -> dict:
    """The pending marks (Redact annotations) of every page: ``{revision, marks: [{page,
    xref, rect, zones, editable}]}``, rectangles in the space of the unrotated page."""
    with document.locked() as doc:
        out = []
        for page in doc:
            for annot in page.annots(types=[pymupdf.PDF_ANNOT_REDACT]):
                zones = [list(z) for z, _f in _zones(annot)]
                out.append({"page": page.number, "xref": annot.xref, "rect": list(annot.rect),
                            "zones": zones, "editable": not annot.vertices})
        return {"revision": document.info()["revision"], "marks": out}


def add_marks(items, revision, gesture="draw") -> dict:
    """Pose one mark per item ``{page, rects: [[x0, y0, x1, y1], ...]}``, nothing applied.

    One undoable operation for the whole call: a zone drawn (``gesture`` "draw") or the
    occurrences checked in « Chercher et masquer » (``gesture`` "selection")."""
    if gesture not in ("draw", "selection"):
        raise _refuse("structure_bad_request", "unknown gesture")
    if not isinstance(items, list) or not items or len(items) > MAX_MARKS:
        raise _refuse("structure_bad_request", f"marks must be a list of 1 to {MAX_MARKS} items")
    with document.locked() as doc:
        _check_revision(revision)
        plan: list[tuple[int, list[pymupdf.Rect]]] = []
        for item in items:
            if not isinstance(item, dict):
                raise _refuse("structure_bad_request", "a mark is an object")
            page = _page_of(doc, item.get("page"))
            rects = item.get("rects")
            if not isinstance(rects, list) or not 1 <= len(rects) <= MAX_ZONES:
                raise _refuse("structure_bad_zone", f"a mark has 1 to {MAX_ZONES} zones")
            plan.append((page.number, [_zone(page, r) for r in rects]))

        def run(d: pymupdf.Document) -> None:
            for number, rects in plan:
                _pose(d[number], rects)

        document.apply("marks-add", run, label=MARK_LABELS[gesture],
                       pages=sorted({n for n, _r in plan}))
        return document.info()


def change_mark(page, xref, rect, revision, gesture="move") -> dict:
    """Give the mark ``xref`` of ``page`` the rectangle ``rect``: moved or resized."""
    if gesture not in ("move", "resize"):
        raise _refuse("structure_bad_request", "unknown gesture")
    with document.locked() as doc:
        _check_revision(revision)
        p = _page_of(doc, page)
        if _mark(p, xref).vertices:
            raise _refuse("structure_mark_not_editable", "a mark of several zones is not moved")
        zone = _zone(p, rect)

        def run(d: pymupdf.Document) -> None:
            pg = d[p.number]  # held: an annotation only keeps a weak reference to its page
            annot = _mark(pg, xref)
            annot.set_rect(zone)
            annot.update()

        document.apply("marks-change", run, label=MARK_LABELS[gesture], pages=[p.number])
        return document.info()


def delete_mark(page, xref, revision) -> dict:
    """Take the mark ``xref`` off ``page``, the content under it untouched."""
    with document.locked() as doc:
        _check_revision(revision)
        p = _page_of(doc, page)
        _mark(p, xref)

        def run(d: pymupdf.Document) -> None:
            pg = d[p.number]
            pg.delete_annot(_mark(pg, xref))

        document.apply("marks-delete", run, label=MARK_LABELS["delete"], pages=[p.number])
        return document.info()


# ---- « Chercher et masquer » (step 51) -----------------------------------------------
#
# The words of each page (``get_text("words")``, an invisible OCR layer included) are
# joined, one space between two words and between two lines, so a number cut by spaces
# or by a line break reads as one. A match gives back the rectangles of the words it
# touches, one per line. No value found nor the text asked ever goes to a log, an error
# or its detail: refusals name the field only.

PATTERNS = ("iban", "nir", "email", "phone")
MAX_OCCURRENCES = 1000
EXCERPT_CONTEXT = 24
# Length of the IBAN of the countries met most often (ISO 13616 registry); another
# country takes the longest run whose key is right.
_IBAN_LENGTHS = {"FR": 27, "MC": 27, "BE": 16, "LU": 20, "DE": 22, "CH": 21, "IT": 27,
                 "ES": 24, "PT": 25, "NL": 18, "GB": 22, "IE": 22, "AT": 20, "LI": 21}
_IBAN_START = re.compile(r"(?<![A-Za-z0-9])[A-Z]{2}[0-9]{2}")
_NIR = re.compile(r"(?<![0-9A-Za-z])([1-478](?: ?[0-9]){4} ?(?:[0-9] ?[0-9]|2 ?[AB])(?: ?[0-9]){6})"
                  r" ?([0-9]) ?([0-9])(?![0-9A-Za-z])")
_EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
_PHONE = re.compile(r"(?<![0-9+])(?:0|\+33[ .-]?(?:\(0\)[ .-]?)?)[1-9](?:[ .-]?[0-9]{2}){4}(?![0-9])")


def iban_valid(text: str) -> bool:
    """ISO 13616: the four first characters moved to the end, letters as 10 to 35, the
    number modulo 97 is 1."""
    code = text.replace(" ", "").upper()
    if not 15 <= len(code) <= 34 or not code.isalnum() or not code.isascii():
        return False
    if _IBAN_LENGTHS.get(code[:2], len(code)) != len(code):
        return False
    digits = "".join(str(int(c, 36)) for c in code[4:] + code[:4])
    return int(digits) % 97 == 1


def nir_valid(text: str) -> bool:
    """French social security number: 13 characters and a key of 2 digits, the key being
    97 minus the number modulo 97, the departments 2A and 2B read 19 and 18."""
    code = text.replace(" ", "").upper()
    if len(code) != 15:
        return False
    body, key = code[:13], code[13:]
    body = body[:5] + body[5:7].replace("2A", "19").replace("2B", "18") + body[7:]
    if not body.isdigit() or not key.isdigit():
        return False
    return 97 - int(body) % 97 == int(key)


def _iban_spans(text: str) -> list[tuple[int, int]]:
    spans = []
    for m in _IBAN_START.finditer(text):
        start, i, count, best = m.start(), m.start(), 0, None
        while i < len(text) and count < 34:
            c = text[i]
            if c == " ":
                if i + 1 >= len(text) or text[i + 1] == " ":
                    break
                i += 1
                continue
            if not (c.isascii() and (c.isdigit() or c.isupper())):
                break
            count += 1
            i += 1
            boundary = i >= len(text) or not text[i].isalnum()
            if boundary and count >= 15 and iban_valid(text[start:i]):
                best = i
        if best is not None and (not spans or start >= spans[-1][1]):
            spans.append((start, best))
    return spans


def _spans(kind: str, text: str, pattern) -> list[tuple[int, int]]:
    if kind == "iban":
        return _iban_spans(text)
    if kind == "nir":
        return [m.span() for m in _NIR.finditer(text) if nir_valid(m.group(1) + m.group(2) + m.group(3))]
    if kind == "email":
        return [m.span() for m in _EMAIL.finditer(text)]
    if kind == "phone":
        return [m.span() for m in _PHONE.finditer(text)]
    return [m.span() for m in pattern.finditer(text)]


def _check_find(kinds, text) -> tuple[list[str], str]:
    if not isinstance(kinds, list) or any(k not in PATTERNS for k in kinds):
        raise _refuse("structure_bad_request", "kinds must be a list of known patterns")
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise _refuse("structure_bad_request", "text must be a string")
    text = " ".join(text.split())
    if len(text) > MAX_FIND_TEXT:
        raise _refuse("structure_find_text_too_long", f"the text holds more than {MAX_FIND_TEXT} characters")
    if not kinds and not text:
        raise _refuse("structure_nothing_to_find", "no pattern and no text")
    return list(dict.fromkeys(kinds)), text


def _scan_not_read(page: pymupdf.Page) -> bool:
    """Rule (B09): a page is read only when its visible content is. A page whose images
    cover the share of a scan (``scanedit.COVERAGE``, the rule of step 35) and that holds no
    invisible text layer (the OCR that makes a scan searchable) shows content no word
    reads, whatever text a program added over it (a page number, a stamp)."""
    from app.engine import scanedit

    if scanedit._coverage(page) < scanedit.COVERAGE:
        return False
    _visible, hidden = scanedit._letters(page)
    return hidden == 0


def _page_chars(page: pymupdf.Page) -> list[pymupdf.Rect]:
    """The boxes of the readable characters of ``page``, read as ``_still_readable`` reads
    them (content alone, unrotated page)."""
    boxes = []
    for block in textedit._text(page, "rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for ch in span["chars"]:
                    c = ch["c"]
                    if not textedit._is_space(c) and textedit._readable(c):
                        boxes.append(pymupdf.Rect(ch["bbox"]))
    return boxes


# points: gap left between a trimmed zone and the shrunk box of a character it must not
# take, well above the rounding of a /Rect written in the file (5 decimals, float32)
_TRIM_GAP = 0.01


def _core(box: pymupdf.Rect) -> pymupdf.Rect:
    dx, dy = box.width * _GLYPH_SHRINK, box.height * _GLYPH_SHRINK
    return pymupdf.Rect(box.x0 + dx, box.y0 + dy, box.x1 - dx, box.y1 - dy)


class _CharIndex:
    """The character boxes of a page sorted by their top edge (B18 of step 51), so that
    ``near`` gives, in page order, only the boxes that can touch a rectangle: ``_trimmed``
    only ever shrinks its zone, so a box apart from the starting rectangle is neither one of
    its own characters nor one it can cover."""

    def __init__(self, chars: list[pymupdf.Rect]):
        self.chars = chars
        order = sorted(range(len(chars)), key=lambda i: min(chars[i].y0, chars[i].y1))
        self.order = order
        self.tops = [min(chars[i].y0, chars[i].y1) for i in order]
        self.tallest = max((abs(b.y1 - b.y0) for b in chars), default=0.0)

    def near(self, rect: pymupdf.Rect) -> list[pymupdf.Rect]:
        lo = bisect.bisect_left(self.tops, rect.y0 - self.tallest)
        hi = bisect.bisect_right(self.tops, rect.y1)
        hits = []
        for i in self.order[lo:hi]:
            b = self.chars[i]
            if min(b.y0, b.y1) <= rect.y1 and max(b.y0, b.y1) >= rect.y0 \
                    and min(b.x0, b.x1) <= rect.x1 and max(b.x0, b.x1) >= rect.x0:
                hits.append(i)
        hits.sort()  # page order: the trimming depends on the order of the characters
        return [self.chars[i] for i in hits]


def _trimmed(rect: pymupdf.Rect, chars: list[pymupdf.Rect]) -> pymupdf.Rect:
    """Rule (B17): a zone computed from the text covers (``_covered``) no character that is
    not its own, and keeps covering each of its own. ``rect`` is the union of the full
    glyph boxes of the words of one line, which reach into the boxes of the lines above
    and below: its own characters are those whose centre lies in it; each other character
    it covers pushes the side it comes from back to the edge of that character's shrunk
    box, never past the shrunk boxes of its own characters (where lines overlap that much,
    the occurrence still goes whole: no secret stays)."""
    zone = pymupdf.Rect(rect)
    own = [b for b in chars if zone.contains(pymupdf.Point((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2))]
    if not own:
        return zone  # nothing of its own read here (words of another reading): left whole
    cores = [_core(b) for b in own]
    margin = 4 * _OVERLAP
    need = pymupdf.Rect(min(c.x0 for c in cores) - margin, min(c.y0 for c in cores) - margin,
                        max(c.x1 for c in cores) + margin, max(c.y1 for c in cores) + margin)
    own_ids = {id(b) for b in own}
    for box in chars:
        if id(box) in own_ids or not _covered(box, zone):
            continue
        core = _core(box)
        cx, cy = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
        if cy >= zone.y1 or cy <= zone.y0:
            if cy > (zone.y0 + zone.y1) / 2:
                zone.y1 = max(core.y0 - _TRIM_GAP, need.y1)
            else:
                zone.y0 = min(core.y1 + _TRIM_GAP, need.y0)
        elif cx > (zone.x0 + zone.x1) / 2:
            zone.x1 = max(core.x0 - _TRIM_GAP, need.x1)
        else:
            zone.x0 = min(core.x1 + _TRIM_GAP, need.x0)
    return zone


def find(kinds, text=None) -> dict:
    """The occurrences of the patterns ``kinds`` and of the free ``text`` (case ignored),
    page by page: ``{revision, occurrences: [{page, kind, excerpt, rects}], unread,
    unread_pages, truncated}``. ``unread`` is the number of pages not read, listed in
    ``unread_pages`` (0 based): without any text, or a scan not made searchable
    (``_scan_not_read``); the words a program added on such a scan are still searched."""
    kinds, text = _check_find(kinds, text)
    free = re.compile(r"\s+".join(re.escape(t) for t in text.split()), re.IGNORECASE) if text else None
    wanted = kinds + (["text"] if free else [])
    with document.locked() as doc:
        found: list[dict] = []
        unread: list[int] = []
        truncated = False
        for page in doc:
            words = page.get_text("words")
            if not words or _scan_not_read(page):
                unread.append(page.number)
                if not words:
                    continue
            parts, places = [], []
            at = 0
            for w in words:
                parts.append(w[4])
                places.append((at, at + len(w[4])))
                at += len(w[4]) + 1
            joined = " ".join(parts)
            chars: _CharIndex | None = None
            seen: set[tuple[int, int]] = set()
            for kind in wanted:
                for start, end in _spans(kind, joined, free):
                    # a span inside one found already (a phone inside an IBAN) is that one
                    if any(a <= start and end <= b for a, b in seen):
                        continue
                    seen.add((start, end))
                    if len(found) >= MAX_OCCURRENCES:
                        truncated = True
                        break
                    lines: dict[tuple[int, int], pymupdf.Rect] = {}
                    for (a, b), w in zip(places, words):
                        if a < end and b > start:
                            key = (w[5], w[6])
                            r = pymupdf.Rect(w[:4])
                            lines[key] = lines[key] | r if key in lines else r
                    lo, hi = max(0, start - EXCERPT_CONTEXT), min(len(joined), end + EXCERPT_CONTEXT)
                    if chars is None:
                        chars = _CharIndex(_page_chars(page))
                    found.append({
                        "page": page.number, "kind": kind,
                        "excerpt": {"before": ("…" if lo else "") + joined[lo:start],
                                    "match": joined[start:end],
                                    "after": joined[end:hi] + ("…" if hi < len(joined) else "")},
                        # every line, never cut (B08): ``MAX_ZONES`` holds the longest one;
                        # each one trimmed off the characters of the other lines (B17)
                        # (B18: against the characters near the line only)
                        "rects": [list(_trimmed(r, chars.near(r))) for r in lines.values()],
                    })
        found.sort(key=lambda o: (o["page"], o["rects"][0][1], o["rects"][0][0]))
        return _readable({"revision": document.info()["revision"], "occurrences": found,
                          "unread": len(unread), "unread_pages": unread, "truncated": truncated})


# ---- protection ---------------------------------------------------------------------

def _check_password(password, confirmation) -> str:
    if not isinstance(password, str) or not isinstance(confirmation, str):
        raise _refuse("structure_bad_request", "password and confirmation must be strings")
    if not 1 <= len(password) <= MAX_PASSWORD or any(not 0x20 <= ord(c) <= 0x7E for c in password):
        raise _refuse("structure_bad_password",
                      f"the password must hold 1 to {MAX_PASSWORD} printable ASCII characters")
    if password != confirmation:
        raise _refuse("structure_password_mismatch", "the two passwords differ")
    return password


def _target(path, overwrite, current: str | None) -> str:
    if not isinstance(path, str) or not path.strip():
        raise _refuse("structure_bad_request", "path must be a file name")
    if not isinstance(overwrite, bool):
        raise _refuse("structure_bad_request", "overwrite must be true or false")
    if sys.platform != "win32":
        # step 37, B16: on a Mac the one rule of paths of overlay.checked_path (absolute, no zero
        # byte, never /dev); overlay imports this module, hence the import here
        from app.engine.overlay import checked_path

        if not path.startswith("/"):
            raise _refuse("structure_relative_path", "the path must be a full path")
        path = checked_path(path)
    else:
        drive, rest = os.path.splitdrive(path)
        if not drive or not rest.startswith(("\\", "/")):
            # the window gives full paths: a relative one would land in the current folder (B41)
            raise _refuse("structure_relative_path", "the path must be a full path, drive included")
    target = os.path.abspath(path)
    if os.path.isdir(target):
        raise _refuse("structure_is_directory", "the target is a folder")
    if not target.lower().endswith(".pdf"):
        raise _refuse("structure_not_pdf_path", "the file name must end with .pdf")
    if not document.is_folder(os.path.dirname(target)):
        raise _refuse("structure_folder_not_found", "the target folder does not exist")
    same = document.same_file(target, current)
    if os.path.exists(target) and not overwrite and not same:
        raise _refuse("structure_file_exists", "the target file exists", status=409)
    return target


def _writable(inf: dict) -> None:
    """Refusals common to every write of a protection: unsaved changes, a signature."""
    if inf["modified"]:
        raise _refuse("structure_unsaved_changes", "save the document first", status=409)
    if inf["signed"]:
        raise _refuse("structure_signed", "the document carries a digital signature",
                      status=409)


def _emit(doc: pymupdf.Document, target: str, options: dict, watermark: dict | None = None) -> bytes:
    """Write a working copy of ``doc`` (with ``watermark`` drawn on it) to ``target``:
    a temporary file of its folder, then ``os.replace``. On any failure the
    temporary file goes and the target is left as it was. Returns the bytes written,
    read before the replacement: the document is reopened from them, never from
    whatever sits at ``target`` afterwards."""
    work = None
    tmp = None
    try:
        work = document.copy_of(doc)
        if watermark is not None:
            _draw_watermark(work, watermark)
        fd, tmp = tempfile.mkstemp(prefix=".~", suffix=".tmp", dir=os.path.dirname(target))
        os.close(fd)
        work.save(tmp, **options)
        work.close()
        with open(tmp, "rb") as fh:
            written = fh.read()
        document.replace_flushed(tmp, target)
        return written
    except Exception as exc:
        if tmp is not None:
            with contextlib.suppress(OSError):
                os.remove(tmp)
        # The type only: a message of the library could quote its arguments.
        raise _refuse("structure_write_failed", f"write failed: {type(exc).__name__}",
                      status=500) from None
    finally:
        if work is not None and not work.is_closed:
            work.close()


def _write(password: str | None, path, overwrite, revision, current_owner_password=None) -> dict:
    with document.locked() as doc:
        _check_revision(revision)
        inf = document.info()
        prot = _protection(doc, inf)
        _writable(inf)
        if prot["restrictions_only"] and not prot["owner_password_known"]:
            # restrictions declared in this session: their owner password is asked below (B36)
            raise _refuse("structure_restricted", "the owner password of this PDF is unknown",
                          status=409)
        if prot["protected"] and not prot["owner_opened"]:
            raise _refuse("structure_not_owner", "the document was not opened by its owner password",
                          status=409)
        if password is None and not prot["protected"]:
            raise _refuse("structure_not_protected", "the document has no password", status=409)
        target = _target(path, overwrite, inf["path"])
        if prot["protected"]:
            _verify_owner(current_owner_password)
        options: dict[str, Any] = {"garbage": 1, "deflate": True}
        if password is None:
            options["encryption"] = pymupdf.PDF_ENCRYPT_NONE
        else:
            options.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, permissions=ALL_PERMISSIONS,
                           user_pw=password, owner_pw=password)
        written = _emit(doc, target, options)
        return document.open_bytes(written, path=target, password=password, discard=True)


def protect(password, confirmation, path, overwrite, revision, current_owner_password=None) -> dict:
    """Write the document to ``path`` under ``password`` (AES 256, every right), open it."""
    return _write(_check_password(password, confirmation), path, overwrite, revision,
                  current_owner_password)


def unprotect(path, overwrite, revision, current_owner_password=None) -> dict:
    """Write the document to ``path`` without encryption, open it."""
    return _write(None, path, overwrite, revision, current_owner_password)


# ---- the task « Protection » (step 13) ------------------------------------------------

def _number(value, low: float, high: float, code: str, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value \
            or not low <= value <= high:
        raise _refuse(code, f"{what} must be a number from {low:g} to {high:g}")
    return float(value)


_PAGE_ITEM = re.compile(r"^\s*(\d{1,6})\s*(?:-\s*(\d{1,6})\s*)?$")


def parse_pages(spec, page_count: int) -> list[int]:
    """Pages (0 based, sorted, once each) of a list such as ``"1-3, 5"`` (from 1)."""
    if not isinstance(spec, str) or not spec.strip() or len(spec) > 1000:
        raise _refuse("structure_watermark_pages", "the list of pages is empty or too long")
    pages: set[int] = set()
    for item in spec.split(","):
        m = _PAGE_ITEM.match(item)
        if not m:
            raise _refuse("structure_watermark_pages", "the list of pages cannot be read")
        first = int(m.group(1))
        last = int(m.group(2)) if m.group(2) else first
        if not 1 <= first <= last <= page_count:
            raise _refuse("structure_watermark_pages", f"pages go from 1 to {page_count}")
        pages.update(range(first - 1, last))
    return sorted(pages)


def _check_watermark(value, page_count: int) -> dict | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise _refuse("structure_bad_request", "watermark must be an object or null")
    text = value.get("text")
    if not isinstance(text, str) or not 1 <= len(text) <= WATERMARK_MAX_TEXT or not text.strip() \
            or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") for c in text):
        raise _refuse("structure_watermark_text",
                      f"the text must hold 1 to {WATERMARK_MAX_TEXT} printable characters")
    size = _number(value.get("size"), *WATERMARK_SIZE, "structure_watermark_size", "size")
    color = value.get("color")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise _refuse("structure_watermark_color", "color must be #rrggbb")
    opacity = _number(value.get("opacity"), *WATERMARK_OPACITY, "structure_watermark_opacity",
                      "opacity")
    angle = _number(value.get("angle"), *WATERMARK_ANGLE, "structure_watermark_angle", "angle")
    spec = value.get("pages", "all")
    pages = list(range(page_count)) if spec in (None, "all") else parse_pages(spec, page_count)
    try:
        plan = fonts.replacement(text)
    except DocumentError:
        plan = None
    if plan is None or plan.read(text) != text:
        raise _refuse("structure_watermark_glyph", "a character of the text cannot be written",
                      status=422)
    return {"text": text, "size": size, "rgb": tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)),
            "opacity": opacity / 100, "angle": angle, "pages": pages, "plan": plan}


def _box(doc: pymupdf.Document, page_xref: int, key: str) -> list[float] | None:
    """The box ``key`` of a page, inherited from the page tree when the page lacks it."""
    node, seen = page_xref, set()
    while node is not None and node not in seen and len(seen) < _MAX_DEPTH:
        seen.add(node)
        numbers = _pdf_numbers(doc, node, key)
        if numbers is not None and len(numbers) == 4:
            return numbers
        node = _ref_of(doc, node, "Parent")
    return None


def _shown_centre(page: pymupdf.Page) -> tuple[float, float]:
    """Centre, in the PDF space of the page (y up), of the area the page shows: its
    CropBox within its MediaBox. The rotation turns the page around it."""
    doc = page.parent
    media = pymupdf.Rect(_box(doc, page.xref, "MediaBox") or (0, 0, 612, 792)).normalize()
    crop = _box(doc, page.xref, "CropBox")
    area = pymupdf.Rect(crop).normalize() & media if crop else media
    if area.is_empty:
        area = media
    return (area.x0 + area.x1) / 2, (area.y0 + area.y1) / 2


def _copy_object(doc: pymupdf.Document, text: str) -> int:
    xref = doc.get_new_xref()
    doc.update_object(xref, text)
    return xref


def _own_resources(page: pymupdf.Page) -> None:
    """Give ``page`` a resource dictionary of its own, a copy of the one it uses.

    The resources of a page may be inherited from the page tree or shared with
    other pages; a watermark adds a font and an ExtGState to them. Drawing into a
    fresh dictionary of the page alone would hide the inherited fonts, and adding
    to a shared one would change the other pages. So the dictionary the page uses
    (its own, or the nearest one up the tree) is copied into a new object, and so
    is each of its sub dictionaries held by reference; the entries they hold
    (fonts, images, states) stay shared, untouched.
    """
    _copy_resources(page.parent, page.xref)


def _copy_resources(doc: pymupdf.Document, xref: int) -> None:
    """``_own_resources`` of the page object ``xref``."""
    text, node, seen = None, xref, set()
    while node is not None and node not in seen and len(seen) < _MAX_DEPTH:
        seen.add(node)
        kind, value = doc.xref_get_key(node, "Resources")
        if kind == "xref":
            text = doc.xref_object(int(value.split()[0]), compressed=True)
            break
        if kind == "dict":
            text = value
            break
        node = _ref_of(doc, node, "Parent")
    own = _copy_object(doc, text or "<<>>")
    for key in doc.xref_get_keys(own):
        kind, value = doc.xref_get_key(own, key)
        if kind == "xref":
            sub = int(value.split()[0])
            if not doc.xref_is_stream(sub) and doc.xref_object(sub, compressed=True).startswith("<<"):
                doc.xref_set_key(own, key, f"{_copy_object(doc, doc.xref_object(sub, compressed=True))} 0 R")
    doc.xref_set_key(xref, "Resources", f"{own} 0 R")


def own_contents(page: pymupdf.Page) -> None:
    """Give ``page`` a /Contents of its own: a direct array of the same streams.

    PyMuPDF (``wrap_contents``, ``show_pdf_page``) pushes its new streams into the
    array the page holds, which may be one object shared with other pages: they
    would draw them too (step 20, B11 for the watermark, B33 for the text tool).
    """
    page.parent.xref_set_key(page.xref, "Contents",
                             "[" + " ".join(f"{x} 0 R" for x in page.get_contents()) + "]")


def own_page_objects(page: pymupdf.Page) -> None:
    """Give ``page`` its own /Contents and resources before anything is drawn on it:
    a gesture on one page never changes another page (recipe 20, points 11 and 14)."""
    _own_resources(page)
    own_contents(page)


def _add_resource(page: pymupdf.Page, kind: str, prefix: str, xref: int) -> str:
    """Add ``/<name> xref 0 R`` to the ``kind`` resources of ``page`` (made its own by
    ``_own_resources``); return the name."""
    doc = page.parent
    rkind, rvalue = doc.xref_get_key(page.xref, "Resources")
    owner, path = (int(rvalue.split()[0]), "") if rkind == "xref" else (page.xref, "Resources/")
    dkind, dvalue = doc.xref_get_key(owner, path + kind)
    text = doc.xref_object(int(dvalue.split()[0]), compressed=True) if dkind == "xref" else dvalue
    n = 0
    while f"/{prefix}{n}" in (text or ""):
        n += 1
    name = f"{prefix}{n}"
    if dkind == "xref":
        doc.xref_set_key(int(dvalue.split()[0]), name, f"{xref} 0 R")
    elif dkind == "dict":
        doc.xref_set_key(owner, f"{path}{kind}/{name}", f"{xref} 0 R")
    else:
        doc.xref_set_key(owner, path + kind, f"<</{name} {xref} 0 R>>")
    return name


def _draw_watermark(work: pymupdf.Document, wm: dict) -> None:
    """Draw the watermark on the pages of ``wm`` of the working copy ``work``.

    One content stream added after the page's own (wrapped in q/Q first, so that a
    state the page leaves open does not move it): the opacity in an ExtGState of
    its own, the fill colour, a matrix that turns the text around the centre of the
    shown area by the angle chosen plus the rotation of the page (the page turns
    clockwise when shown), the text centred on its advance width and on the middle
    of its ascender and descender.
    """
    plan = wm["plan"]
    size = wm["size"]
    width = plan.width(wm["text"], size)
    ascender, descender = plan.font.ascender, plan.font.descender
    code = plan.encode(wm["text"])
    for n in wm["pages"]:
        page = work[n]
        _own_resources(page)
        font_name = fonts.install(page, plan)
        gs = work.get_new_xref()
        work.update_object(gs, f"<</Type/ExtGState/ca {wm['opacity']:.4f}/CA {wm['opacity']:.4f}>>")
        gs_name = _add_resource(page, "ExtGState", "E13G", gs)
        cx, cy = _shown_centre(page)
        alpha = math.radians(wm["angle"] + page.rotation)
        c, s = math.cos(alpha), math.sin(alpha)
        r, g, b = wm["rgb"]
        stream = (f"q /{gs_name} gs {r:.4f} {g:.4f} {b:.4f} rg "
                  f"{c:.6f} {s:.6f} {-s:.6f} {c:.6f} {cx:.4f} {cy:.4f} cm "
                  f"BT /{font_name} {size:.4f} Tf {-width / 2:.4f} "
                  f"{-(ascender + descender) / 2 * size:.4f} Td <{code}> Tj ET Q\n")
        own_contents(page)
        page.wrap_contents()
        contents = page.get_contents()
        added = work.get_new_xref()
        work.update_object(added, "<<>>")
        work.update_stream(added, stream.encode("ascii"))
        work.xref_set_key(page.xref, "Contents",
                          "[" + " ".join(f"{x} 0 R" for x in [*contents, added]) + "]")


def _verify_owner(given) -> None:
    """One ``authenticate`` of ``given`` against the bytes of the file the document
    comes from (``document.source()``), never against the file now at its path."""
    if not isinstance(given, str) or not given:
        raise _refuse("structure_owner_password_required",
                      "the current owner password of this PDF is needed", status=409)
    source = document.source()
    if not source:
        raise _refuse("structure_owner_unverifiable",
                      "the file of the document is not known", status=409)
    rc = 0
    if len(given) <= MAX_GIVEN_PASSWORD:
        try:
            with pymupdf.open(stream=source, filetype="pdf") as original:
                rc = original.authenticate(given)
        except Exception:
            raise _refuse("structure_owner_unverifiable", "the file of the document cannot be read",
                          status=409) from None
    if not rc & 4:
        raise _refuse("structure_wrong_owner_password", "wrong owner password", status=403)


def _opening(value, prot: dict) -> str | None:
    """The opening password of the file to write, None for none."""
    if not isinstance(value, dict) or value.get("mode") not in ("none", "keep", "new"):
        raise _refuse("structure_bad_request", "opening.mode must be none, keep or new")
    if value["mode"] == "none":
        return None
    if value["mode"] == "keep":
        enc = document._s.encryption
        if not (prot["user_password_known"] and prot["has_opening_password"] and enc):
            raise _refuse("structure_opening_unknown",
                          "the current opening password is not known", status=409)
        return enc["user_pw"]
    return _check_password(value.get("password"), value.get("confirmation"))


def _permissions(value) -> int:
    if not isinstance(value, dict) or set(value) != set(PERMISSIONS) \
            or not all(isinstance(v, bool) for v in value.values()):
        raise _refuse("structure_bad_request",
                      "permissions must hold the booleans " + ", ".join(PERMISSIONS))
    perm = ALL_PERMISSIONS
    for key, flags in PERMISSIONS.items():
        if not value[key]:
            perm &= ~flags
    return perm | pymupdf.PDF_PERM_ACCESSIBILITY


def _read_permissions(data: bytes) -> int:
    """The ``/P`` entry of the PDF in ``data`` (bytes, never a path on the disk)."""
    with pymupdf.open(stream=data, filetype="pdf") as written:
        kind, value = written.xref_get_key(-1, "Encrypt/P")
    if kind != "int":
        raise ValueError("no /P in the file written")
    return int(value)


def write_settings(settings, path, overwrite, revision) -> dict:
    """Write the document to ``path`` with the settings of the task, open it (see the head)."""
    if not isinstance(settings, dict):
        raise _refuse("structure_bad_request", "settings must be an object")
    with document.locked() as doc:
        _check_revision(revision)
        inf = document.info()
        prot = _protection(doc, inf)
        _writable(inf)
        user_pw = _opening(settings.get("opening"), prot)
        perm = _permissions(settings.get("permissions"))
        restricted = perm != ALL_PERMISSIONS
        owner_pw = None
        if restricted:
            owner = settings.get("owner")
            if not isinstance(owner, dict):
                raise _refuse("structure_owner_password_missing",
                              "an owner password is needed to restrict actions")
            owner_pw = _check_password(owner.get("password"), owner.get("confirmation"))
            if owner_pw == user_pw:
                raise _refuse("structure_owner_same",
                              "the owner password must differ from the opening one")
        watermark = _check_watermark(settings.get("watermark"), doc.page_count)
        target = _target(path, overwrite, inf["path"])
        if prot["protected"]:
            _verify_owner(settings.get("current_owner_password"))
        options: dict[str, Any] = {"garbage": 1, "deflate": True}
        if restricted:
            options.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, permissions=perm,
                           user_pw=user_pw or "", owner_pw=owner_pw)
        elif user_pw:
            options.update(encryption=pymupdf.PDF_ENCRYPT_AES_256, permissions=ALL_PERMISSIONS,
                           user_pw=user_pw, owner_pw=user_pw)
        else:
            options["encryption"] = pymupdf.PDF_ENCRYPT_NONE
        written = _emit(doc, target, options, watermark)
        info = document.open_bytes(written, path=target, password=user_pw, discard=True)
        if restricted:
            try:
                declared = _read_permissions(written)  # the bytes _emit wrote (B13)
            except Exception:
                declared = perm
            document.declare_encryption(user_pw or "", owner_pw, declared)
            info = document.info()
        return info
