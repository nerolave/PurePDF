"""Step 29: prepare a form, create, move, resize, change and delete AcroForm fields.

Pure functions on an open ``pymupdf.Document``, as ``overlay.py``: the routes call
a ``check_*`` function under ``document.locked()`` (every refusal is raised there,
before anything is written), then the matching writer through ``document.apply``.

Coordinates are points of the UNROTATED page, origin top left, as ``rect`` of
``overlay.list_fields``. A field created on a turned page carries ``/MK /R`` equal
to the rotation of the page, so its appearance reads straight on the page shown.

A property is a property of the whole field, written on its field dictionary (and
for /MK and /BS on each of its widgets), except the rectangle, which is the one
widget's, and the export value and « on by default » of a radio button, which are
the one button's (decision of the arbiter, step 29). Reading reuses what
``overlay.py`` knows of malformed forms (``_widgets``, ``_field_of``, ``_members``,
``_on_states``), imported, never copied.
"""

from __future__ import annotations

import math
import re
from typing import Any

import pymupdf

from app.engine import formdetect, overlay
from app.engine.document import DocumentError
from app.engine.structure import _readable

_mu = overlay._mu

KINDS = {
    pymupdf.PDF_WIDGET_TYPE_TEXT: "text",
    pymupdf.PDF_WIDGET_TYPE_CHECKBOX: "checkbox",
    pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON: "radio",
    pymupdf.PDF_WIDGET_TYPE_COMBOBOX: "combobox",
    pymupdf.PDF_WIDGET_TYPE_LISTBOX: "listbox",
    pymupdf.PDF_WIDGET_TYPE_SIGNATURE: "signature",
    pymupdf.PDF_WIDGET_TYPE_BUTTON: "button",
}
_CREATE_TYPES = {
    "text": pymupdf.PDF_WIDGET_TYPE_TEXT,
    "checkbox": pymupdf.PDF_WIDGET_TYPE_CHECKBOX,
    "radio": pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON,
    "combobox": pymupdf.PDF_WIDGET_TYPE_COMBOBOX,
    "listbox": pymupdf.PDF_WIDGET_TYPE_LISTBOX,
}
PREFIXES = {"text": "Texte", "checkbox": "Case", "radio": "Radio", "combobox": "Deroulante",
            "listbox": "Liste", "date": "Date", "signature": "Signature"}
# A push button, and a signature field signed, only move, resize or go (step 30: an
# empty signature field takes its tooltip, border and fill).
LIMITED = ("signature", "button")
# The three fonts of the panel and the resource name each one is written under in /DA.
FONTS = {"Helvetica": "Helv", "Times": "TiRo", "Courier": "Cour"}
_FONT_OF_RESOURCE = {"helv": "Helvetica", "helvetica": "Helvetica", "tiro": "Times",
                     "times": "Times", "times-roman": "Times", "cour": "Courier", "courier": "Courier"}
_BASE_FONTS = {"Helv": "Helvetica", "TiRo": "Times-Roman", "Cour": "Courier", "ZaDb": "ZapfDingbats"}

MIN_SIDE = 6.0  # points: a side shorter than this is refused (formprep_too_small)
MIN_FONT, MAX_FONT = 2.0, 144.0  # a size of 0 is « Automatique »
MAX_BORDER = 12.0
MAX_TOOLTIP = 1000
MAX_CHOICE = 500  # characters of one choice
MAX_NAME = overlay.MAX_NAME

_FF_READONLY = 1
_FF_REQUIRED = 2
_FF_MULTILINE = 1 << 12
_FF_NO_TOGGLE_OFF = 1 << 14
_FF_RADIO = 1 << 15
_FF_COMBO = 1 << 17
_FF_EDIT = 1 << 18

_N = {k: _mu.pdf_new_name(k) for k in (
    "T", "TU", "FT", "Ff", "V", "DV", "DA", "Opt", "MaxLen", "Kids", "Parent", "AS", "AP", "MK",
    "BS", "BC", "BG", "W", "R", "Rect", "Off", "Btn", "N", "D", "I")}
# Keys a widget inherits from its field: written on the field, dropped below it.
_FIELD_KEYS = ("T", "FT", "Ff", "V", "DV", "TU", "DA", "Opt", "MaxLen", "I")

COMMON_PROPS = ("tooltip", "required", "readonly", "font", "size", "color", "border_color",
                "border_width", "fill_color")
PROPS = {
    "text": COMMON_PROPS + ("multiline", "maxlen", "default", "format"),
    "signature": ("tooltip", "border_color", "border_width", "fill_color"),
    "checkbox": COMMON_PROPS + ("export", "default_on"),
    "radio": COMMON_PROPS + ("export", "default_on"),
    "combobox": COMMON_PROPS + ("choices", "default", "editable"),
    "listbox": COMMON_PROPS + ("choices", "default"),
}
# Properties whose change redraws the appearance of the widgets of the field.
_DRAWN = {"font", "size", "color", "border_color", "border_width", "fill_color", "multiline",
          "choices"}

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_CHOICE_NAME = re.compile(r"\AChoix(\d+)\Z")


# ---- small readers ------------------------------------------------------------------

def _pdf(doc: pymupdf.Document):
    return pymupdf._as_pdf_document(doc)


def _num(obj) -> int:
    return _mu.pdf_to_num(obj)


def _text(obj, key: str) -> str | None:
    value = _mu.pdf_dict_get(obj, _N[key])
    return _mu.pdf_to_text_string(value) if _mu.pdf_is_string(value) else None


def _inherited_text(obj, key: str) -> str | None:
    value = _mu.pdf_dict_get_inheritable(obj, _N[key])
    return _mu.pdf_to_text_string(value) if _mu.pdf_is_string(value) else None


def _hex(color) -> str | None:
    if not color:
        return None
    c = [float(v) for v in color]
    if len(c) == 1:
        c = c * 3
    elif len(c) == 4:  # CMYK
        c = [(1 - c[i]) * (1 - c[3]) for i in range(3)]
    elif len(c) != 3:
        return None
    return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in c)


def _rgb(text: str) -> tuple:
    return tuple(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _widget_obj(widget: pymupdf.Widget):
    return _mu.pdf_annot_obj(widget._annot.this)


def _fields_of(members: list) -> list:
    """The distinct field dictionaries of ``members`` (``overlay._members``)."""
    return list({_num(field): field for _kid, field in members}.values())


def _state_name(obj) -> str:
    """The export value (the on state) of a button widget, or « » without appearance."""
    on = overlay._on_states(obj)
    return overlay._name_text(on[0]) if on else ""


def _value_state(obj) -> str | None:
    """The state the /V of a button field names (inherited), or None."""
    return overlay._state_text(_mu.pdf_dict_get_inheritable(obj, _N["V"]))


# ---- reading the fields -------------------------------------------------------------

def editable_reason(doc: pymupdf.Document) -> str | None:
    """Why the form of ``doc`` cannot be prepared: an XFA form, or a protection
    whose permissions forbid to fill or change the form (the « annotate » and
    « form » bits, as ``structure.PERMISSIONS`` groups them), else None."""
    if overlay.has_xfa(doc):
        return "formprep_xfa"
    needed = pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM
    if doc.permissions & needed != needed:
        return "formprep_protected"
    return None


def _font_name(resource: str | None) -> str:
    resource = resource or "Helv"
    return _FONT_OF_RESOURCE.get(resource.lower(), resource)


def _choices(widget: pymupdf.Widget) -> list[dict]:
    return [{"label": o["label"], "export": o["value"]} for o in overlay._options(widget)]


def _props(widget: pymupdf.Widget, obj, field, kind: str) -> dict:
    flags = overlay._flags(obj)
    bs = _mu.pdf_dict_get(obj, _N["BS"])
    width = _mu.pdf_dict_get(bs, _N["W"]) if _mu.pdf_is_dict(bs) else None
    props = {
        "tooltip": _inherited_text(obj, "TU") or "",
        "required": bool(flags & _FF_REQUIRED),
        "readonly": bool(flags & _FF_READONLY),
        "font": _font_name(widget.text_font),
        "size": float(widget.text_fontsize or 0),
        "color": _hex(widget.text_color) or "#000000",
        "border_color": _hex(widget.border_color),
        "border_width": float(_mu.pdf_to_real(width)) if width is not None and width.m_internal else 1.0,
        "fill_color": _hex(widget.fill_color),
    }
    if kind == "signature":
        return {key: props[key] for key in PROPS["signature"]}
    if kind == "text":
        props["multiline"] = bool(flags & _FF_MULTILINE)
        props["maxlen"] = int(_mu.pdf_to_int(_mu.pdf_dict_get_inheritable(obj, _N["MaxLen"])))
        props["default"] = _inherited_text(obj, "DV") or ""
        props["format"] = prep_format(overlay.widget_format(obj))
    elif kind in ("checkbox", "radio"):
        props["export"] = _state_name(obj)
        dv = overlay._state_text(_mu.pdf_dict_get_inheritable(obj, _N["DV"]))
        props["default_on"] = bool(props["export"]) and dv == props["export"]
    else:
        props["choices"] = _choices(widget)
        dv = _mu.pdf_dict_get_inheritable(obj, _N["DV"])
        texts = overlay._texts(dv)
        props["default"] = texts[0] if texts else ""
        if kind == "combobox":
            props["editable"] = bool(flags & _FF_EDIT)
    return props


def _limited_props(widget: pymupdf.Widget, kind: str, obj, field, signed=None) -> tuple[bool, dict]:
    """(``limited``, ``props``) of the Field of ``widget``, of kind ``kind``."""
    if kind == "signature":
        limited = (signed or _signed_check(widget.parent))(widget)
    else:
        limited = kind in LIMITED
    return limited, {} if limited else _props(widget, obj, field, kind)


def _entry(doc: pymupdf.Document, page_no: int, widget: pymupdf.Widget, signed=None,
           siblings: overlay.SiblingIndex | None = None) -> dict | None:
    """The Field of ``widget``; ``signed(widget)`` tells whether a signature field is
    signed (``_signed_check``), built once per page by the caller; ``siblings``, the
    index of the flat groups of the document (``overlay.SiblingIndex``)."""
    kind = KINDS.get(widget.field_type)
    if kind is None:
        return None
    obj = _widget_obj(widget)
    field = overlay._field_of(obj)
    name = widget.field_name or ""
    partial = (_text(field, "T") or "") if overlay._named(field) else name
    parent = name[:-len(partial) - 1] if partial and name.endswith("." + partial) else ""
    r = widget.rect
    limited, props = _limited_props(widget, kind, obj, field, signed)
    return {
        "page": page_no, "xref": widget.xref, "name": name, "partial": partial or name,
        "parent": parent, "kind": kind, "rect": [r.x0, r.y0, r.x1, r.y1],
        "widgets": len(overlay._members(doc, obj, siblings)),
        "group": name if kind == "radio" else None,
        "limited": limited,
        "props": props,
    }


def _entry_safely(doc, page_no, widget, signed=None, siblings=None) -> dict | None:
    try:
        return _entry(doc, page_no, widget, signed, siblings)
    except Exception as exc:  # noqa: BLE001  one broken widget never hides the whole form
        overlay.log.warning("form widget %s on page %s left out: %s: %s", widget.xref, page_no,
                            type(exc).__name__, exc)
        return None


def _signed_check(page: pymupdf.Page):
    """A function telling whether a signature widget of ``page`` is signed: a value
    /V (a digital signature), or a signature this editor placed in it (an image or a
    handwritten text, ``overlay._signed``). The page is read once, at the first call."""
    held: dict = {}

    def signed(widget: pymupdf.Widget) -> bool:
        if _mu.pdf_dict_get_inheritable(_widget_obj(widget), _N["V"]).m_internal:
            return True
        if not held:
            held["images"] = overlay._index([tuple(i["bbox"]) for i in page.get_image_info()])
            widgets = list(overlay._widgets(page))
            held["hand"] = overlay._handwriting(page) if overlay._uses_handwriting(page, widgets) \
                else (overlay._index([]), {})
        return overlay._signed(page, widget, held["images"], held["hand"], [overlay._SIGNED_BUDGET])
    return signed


def _page_entries(doc: pymupdf.Document, page_no: int, page: pymupdf.Page,
                  siblings: overlay.SiblingIndex | None = None) -> list[dict]:
    """The Fields of one page in the order of its widgets, each with its ``tab``."""
    signed = _signed_check(page)
    siblings = siblings or overlay.SiblingIndex(doc)
    entries = [e for e in (_entry_safely(doc, page_no, w, signed, siblings)
                           for w in overlay._widgets(page)) if e]
    overlay._tab_order(doc, page, entries)
    return entries


def list_fields(doc: pymupdf.Document) -> dict:
    """``GET /api/formprep/fields`` without the token: one Field per widget, in the
    order of the pages then of the widgets; ``tab`` is its rank in the order of
    tabulation of its page, as « Remplir » numbers it (``overlay._tab_order``)."""
    fields = []
    siblings = overlay.SiblingIndex(doc)  # one walk of the fields for the whole document
    for page_no in range(doc.page_count):
        page = doc[page_no]  # kept alive: a widget holds its page by a weak reference
        fields += _page_entries(doc, page_no, page, siblings)
    reason = editable_reason(doc)
    return _readable({"xfa": overlay.has_xfa(doc), "editable": reason is None, "reason": reason,
                      "fields": fields})


def describe(doc: pymupdf.Document, page_no: int, xref: int) -> dict | None:
    """The Field of widget ``xref`` of page ``page_no``, or None."""
    page = doc[page_no]
    for entry in _page_entries(doc, page_no, page):
        if entry["xref"] == xref:
            return _readable(entry)
    return None


def describe_many(doc: pymupdf.Document, page_no: int, xrefs: list[int]) -> list[dict | None]:
    """``describe`` of each widget of ``xrefs``, in their order: the Fields of the page
    are built once, not once per widget asked (the reply of a write of many fields)."""
    found: dict = {}
    for entry in _page_entries(doc, page_no, doc[page_no]):
        found.setdefault(entry["xref"], entry)
    return [_readable(found[x]) if x in found else None for x in xrefs]


def _page_widget(page: pymupdf.Page, xref: int) -> pymupdf.Widget | None:
    """The widget ``xref`` of ``page``, or None: the annotations of the page are stepped
    through without a ``Widget`` built for each one, as ``overlay._widgets`` must to
    list them. For a widget whose page is known, in a write of many fields."""
    try:
        return page.load_widget(xref)
    except Exception:  # noqa: BLE001  not a widget of this page, or one PyMuPDF cannot read
        return None


def _kind_props(doc: pymupdf.Document, page_no: int, xref: int) -> tuple[str, dict]:
    """(``kind``, ``props``) of the Field ``describe`` gives for the widget ``xref``,
    read from this one widget."""
    page = doc[page_no]  # kept alive: a widget holds its page by a weak reference
    widget = _page_widget(page, xref)
    kind = KINDS[widget.field_type]
    obj = _widget_obj(widget)
    _limited, props = _limited_props(widget, kind, obj, overlay._field_of(obj), _signed_check(page))
    return kind, _readable(props)


# ---- shared checks ------------------------------------------------------------------

def _refuse_if_locked(doc: pymupdf.Document) -> None:
    reason = editable_reason(doc)
    if reason == "formprep_xfa":
        raise DocumentError(reason, "an XFA form cannot be prepared here", status=409)
    if reason:
        raise DocumentError(reason, "the protection of this PDF forbids to change its form", status=409)


def _find(doc: pymupdf.Document, page: Any, xref: Any) -> tuple[int, dict]:
    """(page number, Field) of the widget ``xref`` of ``page``, else formprep_no_field."""
    page_no = overlay._page_no(doc, page)
    if isinstance(xref, bool) or not isinstance(xref, int):
        raise DocumentError("invalid_input", "xref must be an integer")
    entry = describe(doc, page_no, xref)
    if entry is None:
        raise DocumentError("formprep_no_field", f"no field widget {xref} on page {page_no}", status=404)
    return page_no, entry


def _rect(doc: pymupdf.Document, page_no: int, value: Any) -> pymupdf.Rect:
    """A rectangle of points of the unrotated page: normalized, at least ``MIN_SIDE``
    on each side, moved into the page, and shrunk to it when larger."""
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise DocumentError("invalid_input", "rect must be [x0, y0, x1, y1]")
    x0, y0, x1, y1 = (overlay._number(v, "rect") for v in value)
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    if x1 - x0 < MIN_SIDE or y1 - y0 < MIN_SIDE:
        raise DocumentError("formprep_too_small", f"a field is at least {MIN_SIDE:g} points on each side")
    box = overlay._unrotated_rect(doc[page_no])
    w, h = min(x1 - x0, box.width), min(y1 - y0, box.height)
    x0 = min(max(x0, box.x0), box.x1 - w)
    y0 = min(max(y0, box.y0), box.y1 - h)
    return pymupdf.Rect(x0, y0, x0 + w, y0 + h)


def _all_names(doc: pymupdf.Document, skip: set[int] = frozenset()) -> set[str]:
    """Every full name of the document, and every name of a node above one (``a``
    of ``a.b``), leaving out the widgets ``skip``."""
    names = set()
    for page_no in range(doc.page_count):
        page = doc[page_no]
        for widget in overlay._widgets(page):
            if widget.xref in skip or not widget.field_name:
                continue
            names.update(_name_nodes(widget.field_name))
    return names


def _name_nodes(full: str) -> list[str]:
    """The full name ``full`` and the name of every node above it."""
    parts = full.split(".")
    return [".".join(parts[:i]) for i in range(1, len(parts) + 1)]


def free_name(doc: pymupdf.Document, kind: str, names: set[str] | None = None) -> str:
    """``names``: what ``_all_names`` gives for the document as it is now, when the
    caller holds it (a write of many fields reads it once)."""
    if names is None:
        names = _all_names(doc)
    n = 1
    while f"{PREFIXES[kind]}{n}" in names:
        n += 1
    return f"{PREFIXES[kind]}{n}"


def _free_choice(exports: set[str]) -> str:
    n = 1
    while f"Choix{n}" in exports:
        n += 1
    return f"Choix{n}"


def _radio_widgets(doc: pymupdf.Document, xref: int):
    """(page number, Widget) of the radio button ``xref``, wherever it is, or None."""
    for page_no in range(doc.page_count):
        page = doc[page_no]
        for widget in overlay._widgets(page):
            if widget.xref == xref:
                return (page_no, widget, page) if KINDS.get(widget.field_type) == "radio" else None
    return None


def _group_exports(doc: pymupdf.Document, obj, skip: int = 0) -> set[str]:
    return {_state_name(kid) for kid, _f in overlay._members(doc, obj) if _num(kid) != skip} - {""}


def _plain(value: Any, what: str, limit: int, newline: bool = False) -> str:
    if not isinstance(value, str):
        raise DocumentError("invalid_input", f"{what} must be a string")
    if newline:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
    if _CONTROL.search(value.replace("\n", "") if newline else value):
        raise DocumentError("invalid_input", f"{what} takes no control character")
    if len(value) > limit:
        raise DocumentError("invalid_input", f"{what} exceeds {limit} characters")
    return value


def _bool(value: Any, what: str) -> bool:
    if not isinstance(value, bool):
        raise DocumentError("invalid_input", f"{what} must be true or false")
    return value


def _bounded(value: Any, what: str, low: float, high: float, zero: bool = False,
             prop: str | None = None) -> float:
    """A number from ``low`` to ``high`` (or 0 when ``zero``); one out of these bounds is
    refused by formprep_bounds, which carries the bounds the panel tells (B06);
    a value that is no number stays invalid_input."""
    number = overlay._number(value, what)
    if not (low <= number <= high or zero and number == 0):
        raise DocumentError("formprep_bounds", f"{what} out of bounds", prop=prop or what,
                            low=low, high=high, zero=zero)
    return number


def _bounded_int(value: Any, what: str, low: int, high: int, zero: bool = False,
                 prop: str | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DocumentError("invalid_input", f"{what} must be an integer")
    return int(_bounded(value, what, low, high, zero, prop))


# ---- writing primitives -------------------------------------------------------------

def _fields_array(doc: pymupdf.Document):
    root = _mu.pdf_dict_get(_mu.pdf_trailer(_pdf(doc)), _mu.pdf_new_name("Root"))
    form = _mu.pdf_dict_get(root, _mu.pdf_new_name("AcroForm"))
    if not _mu.pdf_is_dict(form):
        form = _mu.pdf_dict_put_dict(root, _mu.pdf_new_name("AcroForm"), 2)
    fields = _mu.pdf_dict_get(form, _mu.pdf_new_name("Fields"))
    if not _mu.pdf_is_array(fields):
        fields = _mu.pdf_dict_put_array(form, _mu.pdf_new_name("Fields"), 1)
    return form, fields


def _ensure_font(doc: pymupdf.Document, resource: str) -> None:
    """A font of the panel is in /AcroForm /DR, where a reader takes it to redraw a value."""
    if resource not in _BASE_FONTS:
        return
    form, _fields = _fields_array(doc)
    dr = _mu.pdf_dict_get(form, _mu.pdf_new_name("DR"))
    if not _mu.pdf_is_dict(dr):
        dr = _mu.pdf_dict_put_dict(form, _mu.pdf_new_name("DR"), 1)
    fonts = _mu.pdf_dict_get(dr, _mu.pdf_new_name("Font"))
    if not _mu.pdf_is_dict(fonts):
        fonts = _mu.pdf_dict_put_dict(dr, _mu.pdf_new_name("Font"), 4)
    if _mu.pdf_dict_get(fonts, _mu.pdf_new_name(resource)).m_internal:
        return
    font = _mu.pdf_new_dict(_pdf(doc), 4)
    _mu.pdf_dict_put(font, _mu.pdf_new_name("Type"), _mu.pdf_new_name("Font"))
    _mu.pdf_dict_put(font, _mu.pdf_new_name("Subtype"), _mu.pdf_new_name("Type1"))
    _mu.pdf_dict_put(font, _mu.pdf_new_name("BaseFont"), _mu.pdf_new_name(_BASE_FONTS[resource]))
    if resource != "ZaDb":
        _mu.pdf_dict_put(font, _mu.pdf_new_name("Encoding"), _mu.pdf_new_name("WinAnsiEncoding"))
    _mu.pdf_dict_put(fonts, _mu.pdf_new_name(resource), _mu.pdf_add_object(_pdf(doc), font))


def _remove_ref(array, obj) -> None:
    for i in reversed(range(_mu.pdf_array_len(array) if _mu.pdf_is_array(array) else 0)):
        if _num(_mu.pdf_array_get(array, i)) == _num(obj):
            _mu.pdf_array_delete(array, i)


def _container(doc: pymupdf.Document, node):
    parent = _mu.pdf_dict_get(node, _N["Parent"])
    if _mu.pdf_is_dict(parent):
        return _mu.pdf_dict_get(parent, _N["Kids"])
    return _fields_array(doc)[1]


def _prune(doc: pymupdf.Document, node) -> None:
    """A node of the field tree left without kids, and not a widget, goes, and so on up."""
    for _ in range(32):
        if not _mu.pdf_is_dict(node) or overlay._is_widget(node):
            return
        if overlay._items(_mu.pdf_dict_get(node, _N["Kids"])):
            return
        parent = _mu.pdf_dict_get(node, _N["Parent"])
        _remove_ref(_container(doc, node), node)
        node = parent


def _put_on_field(members: list, key: str, value) -> None:
    """Write ``key`` on each field of ``members``, and drop it from every object
    below each one, so that every widget of the field reads the value written."""
    for field in _fields_of(members):
        for node in overlay._field_nodes(field)[1:]:
            _mu.pdf_dict_del(node, _N[key])
        if value is None:
            _mu.pdf_dict_del(field, _N[key])
        else:
            _mu.pdf_dict_put(field, _N[key], value)


def _dict_of(obj, key: str):
    sub = _mu.pdf_dict_get(obj, _N[key])
    if not _mu.pdf_is_dict(sub):
        sub = _mu.pdf_dict_put_dict(obj, _N[key], 2)
    return sub


def _color_array(doc, color: str):
    array = _mu.pdf_new_array(_pdf(doc), 3)
    for v in _rgb(color):
        _mu.pdf_array_push_real(array, v)
    return array


def _pdf_rect(doc: pymupdf.Document, page: pymupdf.Page, rect: pymupdf.Rect):
    r = pymupdf.Rect(rect) * ~page.transformation_matrix
    array = _mu.pdf_new_array(_pdf(doc), 4)
    for v in (r.x0, r.y0, r.x1, r.y1):
        _mu.pdf_array_push_real(array, round(v, 3))
    return array


def _widget_map(doc: pymupdf.Document) -> tuple[dict, list]:
    """xref -> (page number, Widget) for every widget; the pages kept alive in the list."""
    found, pages = {}, []
    for page_no in range(doc.page_count):
        page = doc[page_no]
        pages.append(page)
        for widget in overlay._widgets(page):
            found[widget.xref] = (page_no, widget)
    return found, pages


def _redraw(doc: pymupdf.Document, xrefs, page_no: int | None = None) -> None:
    """MuPDF draws the appearance of each widget ``xrefs`` again from its dictionaries.
    ``page_no``: the page that holds them all, when the caller knows it; without it
    every widget of the document is read to find them."""
    if page_no is None:
        found, _pages = _widget_map(doc)
    else:
        page = doc[page_no]  # kept alive: a widget holds its page by a weak reference
        found = {x: (page_no, w) for x in xrefs if (w := _page_widget(page, x)) is not None}
    for xref in xrefs:
        if xref not in found:
            continue
        widget = found[xref][1]
        if KINDS.get(widget.field_type) == "signature":
            # MuPDF draws an empty signature field as a « SIGN » tab: ours is its frame
            _signature_appearance(doc, _widget_obj(widget))
            continue
        annot = widget._annot.this
        _mu.pdf_annot_request_resynthesis(annot)
        _mu.pdf_update_annot(annot)
        if KINDS.get(widget.field_type) == "listbox":
            # MuPDF draws an empty list box once it has a value (step 08)
            overlay._mark_list_selection(doc, widget, overlay._choice_values(widget))


def _rename_state(obj, old: str, new: str) -> None:
    """Rename the on state ``old`` of the button widget ``obj`` to ``new``: in /AP /N
    and /D, and in /AS when it shows it."""
    new_name = _mu.pdf_new_name(new)
    for key in ("N", "D"):
        states = _mu.pdf_dict_get(_mu.pdf_dict_get(obj, _N["AP"]), _N[key])
        if not _mu.pdf_is_dict(states) or _mu.pdf_is_stream(states):
            continue
        for i in range(_mu.pdf_dict_len(states)):
            k = _mu.pdf_dict_get_key(states, i)
            if _mu.pdf_is_name(k) and overlay._name_text(k) == old:
                stream = _mu.pdf_dict_get_val(states, i)
                _mu.pdf_dict_del(states, k)
                _mu.pdf_dict_put(states, new_name, stream)
                break
    if overlay._state_text(_mu.pdf_dict_get(obj, _N["AS"])) == old:
        _mu.pdf_dict_put(obj, _N["AS"], new_name)


def _detach(doc: pymupdf.Document, obj) -> None:
    """Take the widget ``obj`` out of its field: it is then a widget of no field."""
    field = overlay._field_of(obj)
    if _num(field) == _num(obj):
        _remove_ref(_container(doc, obj), obj)
        for key in _FIELD_KEYS:
            if key not in ("DA",):
                _mu.pdf_dict_del(obj, _N[key])
        parent = _mu.pdf_dict_get(obj, _N["Parent"])
        _mu.pdf_dict_del(obj, _N["Parent"])
        _prune(doc, parent)
        return
    parent = _mu.pdf_dict_get(obj, _N["Parent"])
    _remove_ref(_mu.pdf_dict_get(parent, _N["Kids"]), obj)
    _mu.pdf_dict_del(obj, _N["Parent"])
    _prune(doc, parent)


def _attach(obj, field) -> None:
    """Make the widget ``obj`` (of no field) a kid of the field dictionary ``field``."""
    for key in _FIELD_KEYS:
        if key != "DA":
            _mu.pdf_dict_del(obj, _N[key])
    _mu.pdf_dict_put(obj, _N["Parent"], field)
    kids = _mu.pdf_dict_get(field, _N["Kids"])
    if not _mu.pdf_is_array(kids):
        kids = _mu.pdf_dict_put_array(field, _N["Kids"], 1)
    _mu.pdf_array_push(kids, obj)


def _as_parent(doc: pymupdf.Document, obj):
    """The field dictionary of the radio button ``obj``, made a node above its
    widgets when the field is a widget itself (one button, or a « flat » group of
    sibling widgets of one name): so that another button can become its kid."""
    field = overlay._field_of(obj)
    if not overlay._is_widget(field):
        return field
    members = [kid for kid, f in overlay._members(doc, obj) if _num(kid) == _num(f)]
    node = _mu.pdf_new_dict(_pdf(doc), 8)
    for key in _FIELD_KEYS:
        value = _mu.pdf_dict_get(field, _N[key])
        if value.m_internal:
            _mu.pdf_dict_put(node, _N[key], value)
    parent = _mu.pdf_dict_get(field, _N["Parent"])
    node = _mu.pdf_add_object(_pdf(doc), node)
    if _mu.pdf_is_dict(parent):
        _mu.pdf_dict_put(node, _N["Parent"], parent)
    container = _container(doc, field)
    for kid in members:
        _remove_ref(container, kid)
        if _mu.pdf_is_dict(parent):
            _mu.pdf_dict_del(kid, _N["Parent"])
        _attach(kid, node)
    _mu.pdf_array_push(container, node)
    return node


def _new_radio_field(doc: pymupdf.Document, name: str, da) -> Any:
    node = _mu.pdf_new_dict(_pdf(doc), 6)
    _mu.pdf_dict_put(node, _N["FT"], _N["Btn"])
    _mu.pdf_dict_put_int(node, _N["Ff"], _FF_RADIO | _FF_NO_TOGGLE_OFF)
    _mu.pdf_dict_put(node, _N["T"], _mu.pdf_new_text_string(name))
    _mu.pdf_dict_put(node, _N["V"], _N["Off"])
    if da is not None and _mu.pdf_is_string(da):
        _mu.pdf_dict_put(node, _N["DA"], _mu.pdf_new_text_string(_mu.pdf_to_text_string(da)))
    node = _mu.pdf_add_object(_pdf(doc), node)
    _mu.pdf_array_push(_fields_array(doc)[1], node)
    return node


def _move_radio(doc: pymupdf.Document, obj, target) -> None:
    """Move the radio button ``obj`` into the group field ``target`` (a node)."""
    da = _mu.pdf_dict_get_inheritable(obj, _N["DA"])
    da = _mu.pdf_new_text_string(_mu.pdf_to_text_string(da)) if _mu.pdf_is_string(da) else None
    state = _state_name(obj)
    was_on = overlay._state_text(_mu.pdf_dict_get(obj, _N["AS"])) == state and bool(state)
    old_field = overlay._field_of(obj)
    others = [k for k, _f in overlay._members(doc, obj) if _num(k) != _num(obj)]
    _detach(doc, obj)
    if was_on and not any(overlay._state_text(_mu.pdf_dict_get(k, _N["AS"])) == state for k in others):
        if _mu.pdf_is_dict(old_field) and _num(old_field) != _num(obj):
            _mu.pdf_dict_put(old_field, _N["V"], _N["Off"])
    if da is not None and not _mu.pdf_dict_get(obj, _N["DA"]).m_internal:
        _mu.pdf_dict_put(obj, _N["DA"], da)
    exports = {_state_name(k) for k in overlay._tree_widgets(target)} - {""}
    if state in exports or not state:
        new = _free_choice(exports)
        _rename_state(obj, state, new)
        state = new
    target_on = overlay._state_text(_mu.pdf_dict_get(target, _N["V"]))
    _attach(obj, target)
    if was_on:
        if target_on in (None, "Off"):
            _mu.pdf_dict_put(target, _N["V"], _mu.pdf_new_name(state))
        else:  # one button on at a time in a group
            _mu.pdf_dict_put(obj, _N["AS"], _N["Off"])


# ---- create -------------------------------------------------------------------------

def check_create(doc: pymupdf.Document, page: Any, kind: Any, rect: Any, group: Any = None,
                 name: Any = None, multiline: Any = None) -> dict:
    """``name``: a base name (a label the detection read), cleaned as point 3 of
    recette 30 says, numbered when taken; ``multiline``: a text field of several lines."""
    _refuse_if_locked(doc)
    page_no = overlay._page_no(doc, page)
    if kind not in _CREATE_TYPES and kind not in ("date", "signature"):
        raise DocumentError("invalid_input",
                            "kind must be text, checkbox, radio, combobox, listbox, date or signature")
    box = _rect(doc, page_no, rect)
    join = None
    if group is not None:
        if kind != "radio":
            raise DocumentError("invalid_input", "only a radio button joins a group")
        if isinstance(group, bool) or not isinstance(group, int) or _radio_widgets(doc, group) is None:
            raise DocumentError("formprep_no_group", f"no radio button {group!r} to join")
        join = group
    if name is not None:
        name = _plain(name, "name", 1000)
        # 50 B05: empty or spaces give the default name; a name only of invisible characters
        # is refused, never a field whose name reads empty
        if name.strip() and not formdetect.visible(name):
            raise DocumentError("formprep_name_empty", "a field name needs a visible character")
        name = formdetect.clean_name(name) or None
    if multiline is not None:
        multiline = _bool(multiline, "multiline")
        if kind != "text":
            raise DocumentError("invalid_input", "only a text field takes multiline")
    return {"page": page_no, "kind": kind, "rect": tuple(box), "group": join,
            "name": None if join is not None else name, "multiline": multiline or None}


def numbered_name(doc: pymupdf.Document, base: str | None, kind: str,
                  names: set[str] | None = None) -> str:
    """``base`` if free, else ``base2``, ``base3``…; the free name of ``kind`` without
    base. ``names``: as for ``free_name``."""
    if not base:
        return free_name(doc, kind, names)
    if names is None:
        names = _all_names(doc)
    if base not in names:
        return base
    n = 2
    while f"{base}{n}" in names:
        n += 1
    return f"{base}{n}"


def _note_name(doc: pymupdf.Document, page: int, xref: int, names: set[str] | None) -> None:
    """Add to ``names`` what the widget ``xref`` just created adds to ``_all_names``:
    its full name as it reads now (the name of its group for a radio button that
    joined one) and the names of the nodes above it."""
    if names is None:
        return
    target_page = doc[page]  # kept alive: a widget holds its page by a weak reference
    widget = _page_widget(target_page, xref)
    if widget is not None and widget.field_name:
        names.update(_name_nodes(widget.field_name))


def create(doc: pymupdf.Document, page: int, kind: str, rect: tuple, group: int | None,
           name: str | None = None, multiline: bool | None = None, names: set[str] | None = None,
           **_ignored) -> int:
    """Create the field; return the xref of its widget. ``names``, for a write of many
    fields: the set ``_all_names`` gave before the first one, kept up to date here, so
    that the document is not read again for each name."""
    if kind == "signature":
        xref = _create_signature(doc, page, rect, numbered_name(doc, name, kind, names))
        _note_name(doc, page, xref, names)
        return xref
    target_page = doc[page]
    as_date = kind == "date"
    name = numbered_name(doc, name, kind, names)
    kind = "text" if as_date else kind
    widget = pymupdf.Widget()
    widget.field_type = _CREATE_TYPES[kind]
    widget.field_name = name if group is None else name + "_"
    widget.rect = pymupdf.Rect(rect)
    widget.text_font = "Helv"
    widget.text_fontsize = 0
    widget.text_color = (0, 0, 0)
    widget.border_color = (0, 0, 0)
    widget.border_width = 1
    widget.fill_color = None
    if kind in ("combobox", "listbox"):
        widget.choice_values = []
    if kind in ("checkbox", "radio"):
        widget.field_value = False
    added = target_page.add_widget(widget)
    xref = added.xref
    obj = _mu.pdf_new_indirect(_pdf(doc), xref, 0)
    if kind in ("checkbox", "radio"):
        _rename_state(obj, _state_name(obj), "Oui" if kind == "checkbox" else "Choix1")
        _mu.pdf_dict_put(obj, _N["AS"], _N["Off"])
        _put_on_field(overlay._members(doc, obj), "V", _N["Off"])
    if group is not None:
        _page_no, joined, _keep = _radio_widgets(doc, group)
        target = _as_parent(doc, _widget_obj(joined))
        _move_radio(doc, obj, target)
    if target_page.rotation:
        _mu.pdf_dict_put_int(_dict_of(obj, "MK"), _N["R"], target_page.rotation)
    if multiline:
        _put_on_field(overlay._members(doc, obj), "Ff", _mu.pdf_new_int(overlay._flags(obj) | _FF_MULTILINE))
    if as_date:
        _write_format(doc, overlay._members(doc, obj), DATE_FORMAT)
    _ensure_font(doc, "Helv")
    _ensure_font(doc, "ZaDb")
    _redraw(doc, [xref], page)
    _note_name(doc, page, xref, names)
    return xref


# ---- rectangle ----------------------------------------------------------------------

def check_rect(doc: pymupdf.Document, page: Any, xref: Any, rect: Any) -> dict:
    _refuse_if_locked(doc)
    page_no, entry = _find(doc, page, xref)
    box = _rect(doc, page_no, rect)
    old = pymupdf.Rect(entry["rect"])
    resized = abs(old.width - box.width) > 0.01 or abs(old.height - box.height) > 0.01
    return {"page": page_no, "xref": xref, "rect": tuple(box), "resized": resized,
            "redraw": resized and not entry["limited"], "name": entry["name"]}


def set_rect(doc: pymupdf.Document, page: int, xref: int, rect: tuple, redraw: bool, **_ignored) -> None:
    """Move or resize the one widget ``xref``: a move keeps its appearance as it is."""
    target_page = doc[page]
    obj = _mu.pdf_new_indirect(_pdf(doc), xref, 0)
    _mu.pdf_dict_put(obj, _N["Rect"], _pdf_rect(doc, target_page, pymupdf.Rect(rect)))
    if redraw and _is_signature(obj):
        _signature_appearance(doc, obj)
    elif redraw:
        _redraw(doc, [xref])


# ---- delete -------------------------------------------------------------------------

def check_delete(doc: pymupdf.Document, page: Any, xref: Any) -> dict:
    _refuse_if_locked(doc)
    page_no, entry = _find(doc, page, xref)
    return {"page": page_no, "xref": xref, "name": entry["name"]}


def delete(doc: pymupdf.Document, page: int, xref: int, **_ignored) -> None:
    """Delete the widget ``xref``; the last widget of a field takes the field with
    it, and a parent left without kids goes too."""
    target_page = doc[page]
    for widget in overlay._widgets(target_page):
        if widget.xref != xref:
            continue
        obj = _widget_obj(widget)
        field = overlay._field_of(obj)
        parent = _mu.pdf_dict_get(obj, _N["Parent"])
        own = _num(field) == _num(obj)
        holder = None if own else parent
        top = _mu.pdf_dict_get(field, _N["Parent"]) if own else None
        _mu.pdf_delete_annot(target_page._pdf_page(), widget._annot.this)
        # MuPDF takes the widget out of /Fields and of the /Kids of its parent; the
        # nodes left without kids are taken out here.
        if holder is not None:
            _remove_ref(_mu.pdf_dict_get(holder, _N["Kids"]), obj)
            _prune(doc, holder)
        elif top is not None and _mu.pdf_is_dict(top):
            _remove_ref(_mu.pdf_dict_get(top, _N["Kids"]), obj)
            _prune(doc, top)
        else:
            _remove_ref(_fields_array(doc)[1], obj)
        return
    raise RuntimeError(f"widget {xref} vanished")


# ---- properties ---------------------------------------------------------------------

def _check_choices(value: Any) -> list[dict]:
    if not isinstance(value, list) or len(value) > overlay.MAX_CHOICES:
        raise DocumentError("invalid_input", f"choices must be a list of at most {overlay.MAX_CHOICES}")
    out = []
    for item in value:
        if not isinstance(item, dict) or set(item) - {"label", "export"} or "label" not in item:
            raise DocumentError("invalid_input", "a choice is {label, export}")
        label = _plain(item["label"], "a choice", MAX_CHOICE).strip()
        export = item.get("export")
        export = label if export is None else _plain(export, "an export value", MAX_CHOICE).strip()
        if not label:
            raise DocumentError("formprep_choice_empty", "a choice is empty")
        out.append({"label": label, "export": export or label})
    for key in ("label", "export"):
        seen = [c[key] for c in out]
        if len(set(seen)) != len(seen):
            raise DocumentError("formprep_choice_duplicate", "two choices are the same")
    return out


def _renamed_exports(old: list[dict], new: list[dict]) -> dict[str, str]:
    """The export value a write of the choices renamed: {old: new} when exactly one export
    value of ``old`` is gone and exactly one of ``new`` came (a choice renamed), else empty
    (a choice added, deleted or moved renames nothing)."""
    before, after = [c["export"] for c in old], [c["export"] for c in new]
    gone = [e for e in before if e not in after]
    came = [e for e in after if e not in before]
    return {gone[0]: came[0]} if len(gone) == len(came) == 1 else {}


def check_props(doc: pymupdf.Document, page: Any, xref: Any, props: Any) -> dict:
    _refuse_if_locked(doc)
    page_no, entry = _find(doc, page, xref)
    if not isinstance(props, dict) or not props:
        raise DocumentError("invalid_input", "props must be a non empty object")
    if entry["limited"]:
        raise DocumentError("formprep_limited", "this field only moves, resizes or goes here", status=409)
    kind, current = entry["kind"], entry["props"]
    allowed = set(PROPS[kind]) | {"name"} | ({"group"} if kind == "radio" else set())
    unknown = set(props) - allowed
    if unknown:
        raise DocumentError("invalid_input", f"unknown property {sorted(unknown)[0]!r}")
    changes: dict[str, Any] = {}
    renames: dict[str, str] = {}  # export values of choices renamed, old -> new
    for key, value in props.items():
        if key == "name":
            name = _plain(value, "name", MAX_NAME).strip()
            if not formdetect.visible(name):  # empty, spaces or invisible characters (50 B05)
                raise DocumentError("formprep_name_empty", "a field needs a name")
            if "." in name:
                raise DocumentError("formprep_name_dot", "a name holds no dot")
            if name == entry["partial"]:
                continue
            full = f"{entry['parent']}.{name}" if entry["parent"] else name
            page_ = doc[page_no]
            widget = next(w for w in overlay._widgets(page_) if w.xref == xref)
            own = {_num(k) for k, _f in overlay._members(doc, _widget_obj(widget))}
            names = _all_names(doc, skip=own)
            if full in names:
                raise DocumentError("formprep_name_taken", f"another field is named {full!r}", status=409)
            changes["name"] = name
        elif key == "group":
            if not isinstance(value, str):
                raise DocumentError("invalid_input", "group must be a string")
            if value == entry["name"]:
                continue
            if value:
                target = next((f for f in list_fields(doc)["fields"]
                               if f["kind"] == "radio" and f["name"] == value), None)
                if target is None:
                    raise DocumentError("formprep_no_group", f"no radio group {value!r}")
                changes["group"] = (target["page"], target["xref"])
            else:
                changes["group"] = None
        elif key in ("tooltip",):
            value = _plain(value, key, MAX_TOOLTIP)
        elif key in ("required", "readonly", "multiline", "default_on", "editable"):
            value = _bool(value, key)
        elif key == "font":
            if value == current["font"]:
                continue
            if value not in FONTS:
                raise DocumentError("formprep_bad_font", "the font is Helvetica, Times or Courier")
        elif key == "format":
            value = check_format(value)
        elif key == "size":
            value = _bounded(value, "size", MIN_FONT, MAX_FONT, zero=True)
        elif key == "color":
            overlay._color(value)
            value = value.lower()
        elif key in ("border_color", "fill_color"):
            if value is not None:
                overlay._color(value)
                value = value.lower()
        elif key == "border_width":
            value = _bounded(value, "border width", 0, MAX_BORDER, prop="border_width")
        elif key == "maxlen":
            value = _bounded_int(value, "maxlen", 1, overlay.MAX_TEXT, zero=True)
        elif key == "export":
            value = _plain(value, "export", MAX_NAME).strip()
            if not value or value == "Off":
                raise DocumentError("invalid_input", "an export value is a name other than Off")
        elif key == "choices":
            value = _check_choices(value)
        elif key == "default":
            if kind == "text":
                multiline = props.get("multiline", current["multiline"])
                value = _plain(value, "default", overlay.MAX_TEXT, newline=bool(multiline))
                if not multiline:
                    value = value.replace("\n", " ")
            else:
                value = _plain(value, "default", MAX_CHOICE)
        if key not in ("name", "group") and current.get(key) != value:
            changes[key] = value
    if kind == "text" and "default" in changes:
        limit = changes.get("maxlen", current["maxlen"])
        if limit and len(changes["default"]) > limit:
            raise DocumentError("invalid_input", f"the default value exceeds {limit} characters")
    if kind in ("combobox", "listbox"):
        choices = changes.get("choices", current["choices"])
        default = changes.get("default", current["default"])
        exports = [c["export"] for c in choices]
        if "default" in changes and default and default not in exports:
            raise DocumentError("invalid_input", "the default is not one of the choices")
        renames = _renamed_exports(current["choices"], choices) if "choices" in changes else {}
        # a default whose choice was renamed follows it; one no longer among the choices goes
        if "choices" in changes and "default" not in changes and default in renames:
            changes["default"] = renames[default]
        elif "choices" in changes and default and default not in exports:
            changes["default"] = ""
    if "export" in changes and kind == "checkbox" and not current["export"]:
        raise DocumentError("invalid_input", "this box has no appearance to rename")
    only_name = set(changes) == {"name"}
    label = (f"Renommer le champ {entry['name']}" if only_name else f"Modifier le champ {entry['name']}")
    return {"page": page_no, "xref": xref, "kind": kind, "changes": changes, "label": label,
            "current": current, "renames": renames}


def _da(widget: pymupdf.Widget, current: dict, changes: dict) -> tuple[str, str]:
    font = changes.get("font")
    resource = FONTS[font] if font else (widget.text_font or "Helv")
    size = changes.get("size", current["size"])
    r, g, b = _rgb(changes.get("color", current["color"]))
    return resource, f"/{resource} {size:g} Tf {r:g} {g:g} {b:g} rg"


def _write_default_button(doc, widget, kind: str, on: bool, current: dict) -> None:
    obj = _widget_obj(widget)
    members = overlay._members(doc, obj)
    state = _state_name(obj)
    old_dv = overlay._state_text(_mu.pdf_dict_get_inheritable(obj, _N["DV"]))
    value = _value_state(obj)
    if on:
        _put_on_field(members, "DV", _mu.pdf_new_name(state))
    elif old_dv == state:
        _put_on_field(members, "DV", None)
    # the shown value follows while the field was not filled otherwise
    if value in (None, "Off") and old_dv in (None, "Off") or value == old_dv:
        overlay._write_checkbox(doc, widget, on)


def set_props(doc: pymupdf.Document, page: int, xref: int, kind: str, changes: dict,
              current: dict, renames: dict | None = None, alone: bool = False, **_ignored) -> None:
    """Write every change of ``changes`` (``check_props``) in one operation; ``renames``
    maps the export value of a choice renamed to its new one. ``alone``: the caller
    knows the field has this one widget (a copy just made under a free name), so its
    redraw reads the page, not every widget of the document."""
    target_page = doc[page]
    widget = next(w for w in overlay._widgets(target_page) if w.xref == xref)
    obj = _widget_obj(widget)
    members = overlay._members(doc, obj)
    redraw = set(changes) & _DRAWN

    if "name" in changes:
        _put_on_field(members, "T", _mu.pdf_new_text_string(changes["name"]))
    if "tooltip" in changes:
        _put_on_field(members, "TU", _mu.pdf_new_text_string(changes["tooltip"])
                      if changes["tooltip"] else None)
    flag_bits = {"required": _FF_REQUIRED, "readonly": _FF_READONLY, "multiline": _FF_MULTILINE,
                 "editable": _FF_EDIT}
    if set(changes) & set(flag_bits):
        flags = overlay._flags(obj)
        for key, bit in flag_bits.items():
            if key in changes:
                flags = flags | bit if changes[key] else flags & ~bit
        _put_on_field(members, "Ff", _mu.pdf_new_int(flags))
    if set(changes) & {"font", "size", "color"}:
        resource, da = _da(widget, current, changes)
        _ensure_font(doc, resource)
        _put_on_field(members, "DA", _mu.pdf_new_text_string(da))
    for kid, _f in members:
        if "border_color" in changes or "fill_color" in changes:
            mk = _dict_of(kid, "MK")
            for key, name in (("border_color", "BC"), ("fill_color", "BG")):
                if key in changes:
                    if changes[key] is None:
                        _mu.pdf_dict_del(mk, _N[name])
                    else:
                        _mu.pdf_dict_put(mk, _N[name], _color_array(doc, changes[key]))
        if "border_width" in changes:
            _mu.pdf_dict_put_real(_dict_of(kid, "BS"), _N["W"], changes["border_width"])
    if "maxlen" in changes:
        _put_on_field(members, "MaxLen", _mu.pdf_new_int(changes["maxlen"]) if changes["maxlen"] else None)
    if "choices" in changes:
        opt = _mu.pdf_new_array(_pdf(doc), max(1, len(changes["choices"])))
        for c in changes["choices"]:
            if c["export"] == c["label"]:
                _mu.pdf_array_push(opt, _mu.pdf_new_text_string(c["label"]))
            else:
                pair = _mu.pdf_new_array(_pdf(doc), 2)
                _mu.pdf_array_push(pair, _mu.pdf_new_text_string(c["export"]))
                _mu.pdf_array_push(pair, _mu.pdf_new_text_string(c["label"]))
                _mu.pdf_array_push(opt, pair)
        _put_on_field(members, "Opt", opt)
        _put_on_field(members, "I", None)  # the indexes of the former options mean nothing now
        values = overlay._texts(_mu.pdf_dict_get_inheritable(obj, _N["V"]))
        if renames and any(v in renames for v in values):
            # the value filled follows its choice renamed
            moved = [renames.get(v, v) for v in values]
            if _mu.pdf_is_array(_mu.pdf_dict_get_inheritable(obj, _N["V"])):
                array = _mu.pdf_new_array(_pdf(doc), len(moved))
                for v in moved:
                    _mu.pdf_array_push(array, _mu.pdf_new_text_string(v))
                _put_on_field(members, "V", array)
            else:
                _put_on_field(members, "V", _mu.pdf_new_text_string(moved[0]))
            redraw = True
    if "default" in changes and kind != "checkbox":
        new = changes["default"]
        old_dv = current["default"]
        values = overlay._texts(_mu.pdf_dict_get_inheritable(obj, _N["V"]))
        _put_on_field(members, "DV", _mu.pdf_new_text_string(new) if new else None)
        if not values or values == [""] or values == [old_dv]:
            # the value shown follows the default while the field was not filled otherwise
            _put_on_field(members, "V", _mu.pdf_new_text_string(new) if new else None)
            redraw = True
    if "export" in changes:
        old, new = current["export"], changes["export"]
        if kind == "radio":
            exports = _group_exports(doc, obj, skip=_num(obj))
            if new in exports:
                new = _free_choice(exports | {new})
            shown_on = overlay._state_text(_mu.pdf_dict_get(obj, _N["AS"])) == old
            _rename_state(obj, old, new)
            field = overlay._field_of(obj)
            for name in ("V", "DV"):
                if overlay._state_text(_mu.pdf_dict_get(field, _N[name])) == old and \
                        not any(_state_name(k) == old for k, _f in members if _num(k) != _num(obj)):
                    _mu.pdf_dict_put(field, _N[name], _mu.pdf_new_name(new))
            if shown_on:
                _mu.pdf_dict_put(obj, _N["AS"], _mu.pdf_new_name(new))
        else:
            for kid, field in members:
                if _state_name(kid) == old:
                    _rename_state(kid, old, new)
            for field in _fields_of(members):
                for name in ("V", "DV"):
                    if overlay._state_text(_mu.pdf_dict_get(field, _N[name])) == old:
                        _mu.pdf_dict_put(field, _N[name], _mu.pdf_new_name(new))
        current = {**current, "export": new}
    if "default_on" in changes:
        page_ = doc[page]
        widget = next(w for w in overlay._widgets(page_) if w.xref == xref)
        _write_default_button(doc, widget, kind, changes["default_on"], current)
    if "group" in changes:
        if changes["group"] is None:
            da = _mu.pdf_dict_get_inheritable(obj, _N["DA"])
            target = _new_radio_field(doc, free_name(doc, "radio"), da)
        else:
            t_page, t_xref = changes["group"]
            keep = doc[t_page]
            joined = next(w for w in overlay._widgets(keep) if w.xref == t_xref)
            target = _as_parent(doc, _widget_obj(joined))
        _move_radio(doc, obj, target)
    if "format" in changes:
        _write_format(doc, members, changes["format"])
    if redraw and kind == "signature":
        for kid, _f in overlay._members(doc, obj):
            _signature_appearance(doc, kid)
    elif redraw:
        _redraw(doc, [_num(k) for k, _f in overlay._members(doc, obj)], page if alone else None)


def sizes_label(name: str, resized: bool) -> str:
    return f"{'Redimensionner' if resized else 'Déplacer'} le champ {name}"


# ==== step 30: the comfort of « Préparer » ===========================================
#
# Every write below keeps the form of step 29: a ``check_*`` function under the lock
# raises every refusal before anything is written (the refusals of XFA and of a
# protection first), then one writer runs as one step of the history. Rectangles
# and moves are in points of the unrotated page; what the recette says « on
# screen » (a direction, a side, a row) is computed through ``page.rotation_matrix``.

MAX_ITEMS = 500  # fields of one create-many, duplicate, move, delete or arrange
MAX_COPIES = 50
MAX_STEP = 1000.0
DATE_FORMAT = {"type": "date"}
FORMAT_TYPES = ("none", "number", "date", "zip")
MAX_DECIMALS = 4
_AA_NAME = _mu.pdf_new_name("AA")
_TABS = _mu.pdf_new_name("Tabs")
_ANNOTS = _mu.pdf_new_name("Annots")


# ---- formats (points 9 and 10) --------------------------------------------------------

def prep_format(parsed: dict | None) -> dict:
    """``props.format`` of a text field from ``overlay.widget_format``: one of the three
    formats of the panel, else ``none`` (another script stays as it is)."""
    if parsed is None:
        return {"type": "none"}
    if parsed["type"] == "number" and parsed["decimals"] <= MAX_DECIMALS:
        return {"type": "number", "decimals": parsed["decimals"]}
    if parsed["type"] == "date" and parsed["pattern"] == "dd/mm/yyyy":
        return dict(DATE_FORMAT)
    if parsed["type"] == "zip":
        return {"type": "zip"}
    return {"type": "none"}


def check_format(value: Any) -> dict:
    if not isinstance(value, dict) or set(value) - {"type", "decimals"} or value.get("type") not in FORMAT_TYPES:
        raise DocumentError("invalid_input", "format is {type: none, number, date or zip, decimals}")
    if value["type"] == "number":
        return {"type": "number",
                "decimals": _bounded_int(value.get("decimals"), "decimals", 0, MAX_DECIMALS)}
    return {"type": value["type"]}


def _scripts_of(fmt: dict) -> tuple[str | None, str | None]:
    """The format and keystroke scripts of ``props.format``; (None, None) for none.
    A number is written in style 2 (decision of the arbiter, step 30)."""
    if fmt["type"] == "number":
        d = fmt["decimals"]
        return (f'AFNumber_Format({d}, 2, 0, 0, "", true);', f'AFNumber_Keystroke({d}, 2, 0, 0, "", true);')
    if fmt["type"] == "date":
        return 'AFDate_FormatEx("dd/mm/yyyy");', 'AFDate_KeystrokeEx("dd/mm/yyyy");'
    if fmt["type"] == "zip":
        return "AFSpecial_Format(0);", "AFSpecial_Keystroke(0);"
    return None, None


def _js_action(doc: pymupdf.Document, text: str):
    xref = doc.get_new_xref()
    doc.update_object(xref, "<</S/JavaScript/JS " + pymupdf.get_pdf_str(text) + ">>")
    return _mu.pdf_new_indirect(_pdf(doc), xref, 0)


def _write_scripts(doc: pymupdf.Document, members: list, fmt_js: str | None, key_js: str | None) -> None:
    """Write the actions /AA /F and /AA /K on the field and on every object below it
    (PyMuPDF reads a widget's own); None takes the action away."""
    for field in _fields_of(members):
        for node in overlay._field_nodes(field):
            aa = _mu.pdf_dict_get(node, _AA_NAME)
            for key, js in (("F", fmt_js), ("K", key_js)):
                if js is None:
                    if _mu.pdf_is_dict(aa):
                        _mu.pdf_dict_del(aa, _mu.pdf_new_name(key))
                else:
                    if not _mu.pdf_is_dict(aa):
                        aa = _mu.pdf_dict_put_dict(node, _AA_NAME, 2)
                    _mu.pdf_dict_put(aa, _mu.pdf_new_name(key), _js_action(doc, js))
            if _mu.pdf_is_dict(aa) and _mu.pdf_dict_len(aa) == 0:
                _mu.pdf_dict_del(node, _AA_NAME)


def _write_format(doc: pymupdf.Document, members: list, fmt: dict) -> None:
    _write_scripts(doc, members, *_scripts_of(fmt))


# ---- signature fields (points 6 to 8) ---------------------------------------------------

def _is_signature(obj) -> bool:
    return _mu.pdf_to_name(_mu.pdf_dict_get_inheritable(obj, _N["FT"])) == "Sig"


def _color_ops(array, op: str) -> str | None:
    values = [_mu.pdf_to_real(v) for v in overlay._items(array)]
    text = _hex(values) if values else None
    if text is None:
        return None
    r, g, b = _rgb(text)
    return f"{r:g} {g:g} {b:g} {op}"


def _signature_appearance(doc: pymupdf.Document, obj) -> None:
    """The appearance of an empty signature field: its fill and its border, as the
    panel sets them (MuPDF would draw a « SIGN » tab)."""
    rect = _mu.pdf_to_rect(_mu.pdf_dict_get(obj, _N["Rect"]))
    w, h = abs(rect.x1 - rect.x0), abs(rect.y1 - rect.y0)
    mk = _mu.pdf_dict_get(obj, _N["MK"])
    fill = _color_ops(_mu.pdf_dict_get(mk, _N["BG"]), "rg") if _mu.pdf_is_dict(mk) else None
    stroke = _color_ops(_mu.pdf_dict_get(mk, _N["BC"]), "RG") if _mu.pdf_is_dict(mk) else None
    bs = _mu.pdf_dict_get(obj, _N["BS"])
    width = _mu.pdf_to_real(_mu.pdf_dict_get(bs, _N["W"])) if _mu.pdf_is_dict(bs) and \
        _mu.pdf_dict_get(bs, _N["W"]).m_internal else 1.0
    ops = ["q"]
    if fill:
        ops.append(f"{fill} 0 0 {w:g} {h:g} re f")
    if stroke and width > 0:
        ops.append(f"{stroke} {width:g} w {width / 2:g} {width / 2:g} {w - width:g} {h - width:g} re S")
    ops.append("Q")
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<</Type/XObject/Subtype/Form/BBox[0 0 {w:g} {h:g}]/Resources<<>>>>")
    doc.update_stream(xref, "\n".join(ops).encode())
    doc.xref_set_key(_num(obj), "AP", f"<</N {xref} 0 R>>")


def _create_signature(doc: pymupdf.Document, page: int, rect: tuple, name: str) -> int:
    """An empty signature field (/FT /Sig, no /V) of border black 1 point, no fill."""
    target_page = doc[page]
    widget = pymupdf.Widget()
    widget.field_type = pymupdf.PDF_WIDGET_TYPE_SIGNATURE
    widget.field_name = name
    widget.rect = pymupdf.Rect(rect)
    widget.border_color = (0, 0, 0)
    widget.border_width = 1
    widget.fill_color = None
    added = target_page.add_widget(widget)
    xref = added.xref
    obj = _mu.pdf_new_indirect(_pdf(doc), xref, 0)
    _put_on_field(overlay._members(doc, obj), "V", None)
    if target_page.rotation:
        _mu.pdf_dict_put_int(_dict_of(obj, "MK"), _N["R"], target_page.rotation)
    _signature_appearance(doc, obj)
    return xref


# ---- several fields of one page -------------------------------------------------------

def _xrefs(value: Any) -> list[int]:
    if not isinstance(value, list) or not value or len(value) > MAX_ITEMS:
        raise DocumentError("invalid_input", f"xrefs must be a list of 1 to {MAX_ITEMS} integers")
    if any(isinstance(x, bool) or not isinstance(x, int) for x in value):
        raise DocumentError("invalid_input", "xrefs must be integers")
    if len(set(value)) != len(value):
        raise DocumentError("invalid_input", "a field is named twice in xrefs")
    return list(value)


def _page_fields(doc: pymupdf.Document, page: Any, xrefs: Any) -> tuple[int, list[dict]]:
    """(page number, the Fields of ``xrefs`` in their order), else a refusal."""
    _refuse_if_locked(doc)
    page_no = overlay._page_no(doc, page)
    wanted = _xrefs(xrefs)
    found = {e["xref"]: e for e in _page_entries(doc, page_no, doc[page_no])}
    missing = [x for x in wanted if x not in found]
    if missing:
        raise DocumentError("formprep_no_field", f"no field widget {missing[0]} on page {page_no}", status=404)
    return page_no, [found[x] for x in wanted]


def _delta(value: Any) -> tuple[float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise DocumentError("invalid_input", "delta must be [dx, dy]")
    return overlay._number(value[0], "delta"), overlay._number(value[1], "delta")


def _block_moved(doc: pymupdf.Document, page_no: int, rects: list, delta: tuple) -> list[tuple]:
    """``rects`` moved by ``delta``, the move cut so that the whole block stays in the
    page: the block stops at the edge, no field is ever reshaped."""
    box = overlay._unrotated_rect(doc[page_no])
    block = pymupdf.Rect(rects[0])
    for r in rects[1:]:
        block |= pymupdf.Rect(r)
    dx = min(max(delta[0], box.x0 - block.x0), box.x1 - block.x1)
    dy = min(max(delta[1], box.y0 - block.y0), box.y1 - block.y1)
    return [(r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy) for r in rects]


def _refuse_limited(entries: list[dict]) -> None:
    for e in entries:
        if e["limited"]:
            raise DocumentError("formprep_limited", f"the field {e['name']!r} cannot be copied here", status=409)


# ---- create many (point 3, « Tout créer ») ----------------------------------------------

def check_create_many(doc: pymupdf.Document, page: Any, items: Any) -> dict:
    _refuse_if_locked(doc)
    page_no = overlay._page_no(doc, page)
    if not isinstance(items, list) or not items or len(items) > MAX_ITEMS:
        raise DocumentError("invalid_input", f"items must be a list of 1 to {MAX_ITEMS} fields")
    checked = []
    for item in items:
        if not isinstance(item, dict) or set(item) - {"kind", "rect", "name", "multiline"}:
            raise DocumentError("invalid_input", "an item is {kind, rect, name, multiline}")
        args = check_create(doc, page_no, item.get("kind"), item.get("rect"), None,
                            item.get("name"), item.get("multiline"))
        checked.append(args)
    # Recette 30, point 2 (B08): a proposal never lands on a field of the page, one the
    # user drew over it since the detection included, nor on another item. Such an
    # item is left out and the others are made: the list is a proposal, and the user
    # who covered one of its zones by hand meant that zone to hold the field drawn.
    taken = [pymupdf.Rect(w.rect) for w in overlay._widgets(doc[page_no])]
    kept = []
    for args in checked:
        r = pymupdf.Rect(args["rect"])
        if any(formdetect._overlap(r, t) for t in taken):
            continue
        taken.append(r)
        kept.append(args)
    if not kept:
        raise DocumentError("formprep_covered", "every item lies on a field of the page", status=409)
    label = f"Créer {len(kept)} champs" if len(kept) > 1 else "Créer 1 champ"
    return {"page": page_no, "items": kept, "label": label}


def create_many(doc: pymupdf.Document, page: int, items: list, **_ignored) -> list[int]:
    """Create every item in order (each name numbered against those made before).
    The names of the document are read once: with one reading per item, a « Tout
    créer » of 50 fields on a form of 600 widgets held the document lock for 12 s."""
    names = _all_names(doc)
    return [create(doc, **args, names=names) for args in items]


# ---- create on every page (step 50, « Tout créer sur le document ») -----------------------

MAX_DOCUMENT_ITEMS = 5000  # fields of one create-pages


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def check_create_pages(doc: pymupdf.Document, pages: Any) -> dict:
    """``pages``: a list of ``{page, items}``, each checked as ``check_create_many``. Only a
    page whose items all lie on fields drawn since (formprep_covered) is left out and named
    in ``skipped``; any other refusal (an item of a wrong form, a wrong page, a protection)
    refuses the whole request, as create-many does (B01). Nothing left: formprep_covered."""
    _refuse_if_locked(doc)
    if not isinstance(pages, list) or not pages:
        raise DocumentError("invalid_input", "pages must be a non empty list of {page, items}")
    # B04: the type of every value is checked before any use (a count, a set): a list or an
    # object as a page number, a number as items, raised a TypeError, answered by an error 500.
    seen = set()
    for entry in pages:
        if not isinstance(entry, dict) or set(entry) - {"page", "items"}:
            raise DocumentError("invalid_input", "a page is {page, items}")
        page = overlay._page_no(doc, entry.get("page"))  # an integer, never a boolean
        if not isinstance(entry.get("items"), list):
            raise DocumentError("invalid_input", f"the items of page {page} must be a list")
        if page in seen:
            raise DocumentError("invalid_input", f"page {page} given twice")
        seen.add(page)
    if sum(len(entry["items"]) for entry in pages) > MAX_DOCUMENT_ITEMS:
        raise DocumentError("invalid_input", f"at most {MAX_DOCUMENT_ITEMS} fields at once")
    kept, skipped = [], []
    for entry in pages:
        page = entry["page"]
        try:
            kept.append(check_create_many(doc, page, entry["items"]))
        except DocumentError as exc:
            if exc.code != "formprep_covered":
                raise
            overlay.log.info("create-pages: page %r left out: every item lies on a field", page)
            skipped.append(page)
    if not kept:
        raise DocumentError("formprep_covered", "no item of any page can be created", status=409)
    count = sum(len(p["items"]) for p in kept)
    label = f"Créer {_plural(count, 'champ', 'champs')} sur {_plural(len(kept), 'page', 'pages')}"
    return {"pages": kept, "skipped": skipped, "label": label}


def create_pages(doc: pymupdf.Document, pages: list, **_ignored) -> list[int]:
    """Create the items of every page of ``pages`` (``check_create_pages``) in one operation:
    the names of the document are read once and kept up to date across the pages, so that
    every name is unique in the whole document."""
    names = _all_names(doc)
    return [create(doc, **args, names=names) for p in pages for args in p["items"]]


# ---- required fields (step 50) -------------------------------------------------------------

def required_keys(doc: pymupdf.Document) -> list[str]:
    """``GET /api/formprep/required``: ``page:xref`` of every widget whose field carries the
    flag « required » (inherited from its parent field), the keys of ``GET /api/overlay/fields``.
    Only the flags are read, not the description of each widget."""
    keys = []
    for page_no in range(doc.page_count):
        page = doc[page_no]  # kept alive: a widget holds its page by a weak reference
        for widget in overlay._widgets(page):
            try:
                if overlay._flags(_widget_obj(widget)) & _FF_REQUIRED:
                    keys.append(f"{page_no}:{widget.xref}")
            except Exception:  # noqa: BLE001  a broken widget is left out, as in the list of fields
                continue
    return keys


# ---- duplicate and copies (points 11 and 12) ---------------------------------------------

def _copy(doc: pymupdf.Document, page_no: int, xref: int, rect: tuple, names: set[str] | None = None) -> int:
    """A copy of the field widget ``xref`` at ``rect``: same kind, size and properties,
    the free name of its kind, its default value (never the value filled); a radio
    button joins its group with the least free export value ``Choix<n>``. ``names``:
    as for ``create``. The original and the copy are each read alone (``_kind_props``),
    never through the Fields of their whole page."""
    kind, props = _kind_props(doc, page_no, xref)
    original = _mu.pdf_new_indirect(_pdf(doc), xref, 0)
    fmt = prep_format(overlay.widget_format(original)) if kind == "text" else {"type": "none"}
    made = "date" if fmt["type"] == "date" else kind
    new = create(doc, page_no, made, rect, xref if kind == "radio" else None, names=names)
    obj = _mu.pdf_new_indirect(_pdf(doc), new, 0)
    members = overlay._members(doc, obj)
    if kind != "signature":
        # the font, size and colour of the text as written, even a font outside the panel
        da = _mu.pdf_dict_get_inheritable(original, _N["DA"])
        if _mu.pdf_is_string(da):
            _put_on_field(members, "DA", _mu.pdf_new_text_string(_mu.pdf_to_text_string(da)))
    current = _kind_props(doc, page_no, new)[1]
    skip = {"font", "size", "color", "format"} | ({"export", "default_on"} if kind == "radio" else set())
    changes = {k: v for k, v in props.items() if k not in skip and current.get(k) != v}
    if changes:
        # a radio button copied has the other buttons of its group for members, on any page
        set_props(doc, page_no, new, kind, changes, current, alone=kind != "radio")
    if kind == "text" and overlay.widget_format(original) is not None:
        # the very scripts of a standard format, of whatever style
        _write_scripts(doc, overlay._members(doc, obj), overlay.field_script(original, "F"),
                       overlay.field_script(original, "K"))
    _redraw(doc, [new], page_no)
    return new


def check_duplicate(doc: pymupdf.Document, page: Any, xrefs: Any, delta: Any) -> dict:
    page_no, entries = _page_fields(doc, page, xrefs)
    _refuse_limited(entries)
    rects = _block_moved(doc, page_no, [tuple(e["rect"]) for e in entries], _delta(delta))
    label = (f"Dupliquer le champ {entries[0]['name']}" if len(entries) == 1
             else f"Dupliquer {len(entries)} champs")
    return {"page": page_no, "items": [(e["xref"], r) for e, r in zip(entries, rects)], "label": label}


def duplicate(doc: pymupdf.Document, page: int, items: list, **_ignored) -> list[int]:
    names = _all_names(doc)  # read once for every copy, as in create_many
    return [_copy(doc, page, xref, rect, names) for xref, rect in items]


def _screen_vector(page: pymupdf.Page, dx: float, dy: float) -> tuple[float, float]:
    """A move of (dx, dy) on screen, in points of the unrotated page."""
    back = page.derotation_matrix
    a, b = pymupdf.Point(0, 0) * back, pymupdf.Point(dx, dy) * back
    return b.x - a.x, b.y - a.y


def check_copies(doc: pymupdf.Document, page: Any, xref: Any, count: Any, direction: Any, step: Any) -> dict:
    _refuse_if_locked(doc)
    page_no, entry = _find(doc, page, xref)
    _refuse_limited([entry])
    count = _bounded_int(count, "count", 1, MAX_COPIES)
    if direction not in ("down", "right"):
        raise DocumentError("invalid_input", "direction must be down or right")
    target_page = doc[page_no]
    shown = pymupdf.Rect(entry["rect"]) * target_page.rotation_matrix
    size = shown.height if direction == "down" else shown.width
    step = _bounded(step, "step", round(size, 2), MAX_STEP)
    vx, vy = _screen_vector(target_page, step if direction == "right" else 0, step if direction == "down" else 0)
    box = overlay._unrotated_rect(target_page)
    r = entry["rect"]
    rects, fit = [], None
    for k in range(1, count + 1):
        moved = pymupdf.Rect(r[0] + k * vx, r[1] + k * vy, r[2] + k * vx, r[3] + k * vy)
        inside = moved.x0 >= box.x0 - 0.01 and moved.y0 >= box.y0 - 0.01 and \
            moved.x1 <= box.x1 + 0.01 and moved.y1 <= box.y1 + 0.01
        if not inside:
            fit = k - 1
            break
        rects.append(tuple(moved))
    if fit is not None:
        raise DocumentError("formprep_copies_dont_fit", f"only {fit} copies fit in the page", fit=fit)
    return {"page": page_no, "items": [(entry["xref"], rr) for rr in rects],
            "label": f"Créer {count} copies du champ {entry['name']}"}


# ---- move, delete (point 14) -------------------------------------------------------------

def check_move(doc: pymupdf.Document, page: Any, xrefs: Any, delta: Any) -> dict:
    page_no, entries = _page_fields(doc, page, xrefs)
    rects = _block_moved(doc, page_no, [tuple(e["rect"]) for e in entries], _delta(delta))
    label = sizes_label(entries[0]["name"], False) if len(entries) == 1 else f"Déplacer {len(entries)} champs"
    items = [(e["xref"], r) for e, r in zip(entries, rects)
             if max(abs(a - b) for a, b in zip(e["rect"], r)) > 0.001]
    return {"page": page_no, "items": items, "label": label}


def move_many(doc: pymupdf.Document, page: int, items: list, **_ignored) -> None:
    """Move each widget: a move keeps its appearance as it is."""
    for xref, rect in items:
        set_rect(doc, page, xref, rect, False)


def check_delete_many(doc: pymupdf.Document, page: Any, xrefs: Any) -> dict:
    page_no, entries = _page_fields(doc, page, xrefs)
    label = (f"Supprimer le champ {entries[0]['name']}" if len(entries) == 1
             else f"Supprimer {len(entries)} champs")
    return {"page": page_no, "xrefs": [e["xref"] for e in entries], "label": label}


def delete_many(doc: pymupdf.Document, page: int, xrefs: list, **_ignored) -> None:
    for xref in xrefs:
        delete(doc, page, xref)


# ---- align and distribute (point 15) -------------------------------------------------------

ARRANGE = ("left", "center", "right", "top", "middle", "bottom", "distribute_h", "distribute_v")


def _arranged(shown: list, how: str) -> list:
    """The rectangles on screen after the command ``how``; ``shown[0]`` is the reference."""
    ref = shown[0]
    out = []
    if how in ("distribute_h", "distribute_v"):
        h = how == "distribute_h"
        order = sorted(range(len(shown)), key=lambda i: ((shown[i].x0 + shown[i].x1) if h
                                                          else (shown[i].y0 + shown[i].y1), i))
        first, last = shown[order[0]], shown[order[-1]]
        sizes = sum((shown[i].width if h else shown[i].height) for i in order[1:-1])
        span = (last.x0 - first.x1) if h else (last.y0 - first.y1)
        gap = (span - sizes) / (len(order) - 1)
        out = list(shown)
        pos = (first.x1 if h else first.y1) + gap
        for i in order[1:-1]:
            r = shown[i]
            d = pos - (r.x0 if h else r.y0)
            out[i] = pymupdf.Rect(r.x0 + d, r.y0, r.x1 + d, r.y1) if h else pymupdf.Rect(r.x0, r.y0 + d, r.x1, r.y1 + d)
            pos += (r.width if h else r.height) + gap
        return out
    for r in shown:
        dx = dy = 0.0
        if how == "left":
            dx = ref.x0 - r.x0
        elif how == "center":
            dx = (ref.x0 + ref.x1) / 2 - (r.x0 + r.x1) / 2
        elif how == "right":
            dx = ref.x1 - r.x1
        elif how == "top":
            dy = ref.y0 - r.y0
        elif how == "middle":
            dy = (ref.y0 + ref.y1) / 2 - (r.y0 + r.y1) / 2
        else:
            dy = ref.y1 - r.y1
        out.append(pymupdf.Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy))
    return out


def check_arrange(doc: pymupdf.Document, page: Any, xrefs: Any, how: Any) -> dict:
    page_no, entries = _page_fields(doc, page, xrefs)
    if how not in ARRANGE:
        raise DocumentError("invalid_input", f"how must be one of {', '.join(ARRANGE)}")
    if len(entries) < 2:
        raise DocumentError("invalid_input", "aligning takes two fields or more")
    if how.startswith("distribute") and len(entries) < 3:
        raise DocumentError("formprep_distribute_few", "distributing takes three fields or more")
    target_page = doc[page_no]
    m, back, screen = target_page.rotation_matrix, target_page.derotation_matrix, target_page.rect
    shown = [pymupdf.Rect(e["rect"]) * m for e in entries]
    items = []
    for e, r in zip(entries, _arranged(shown, how)):
        # a field pushed out of the page comes back into it, whole
        dx = min(max(0.0, screen.x0 - r.x0), screen.x1 - r.x1) if r.x0 < screen.x0 or r.x1 > screen.x1 else 0.0
        dy = min(max(0.0, screen.y0 - r.y0), screen.y1 - r.y1) if r.y0 < screen.y0 or r.y1 > screen.y1 else 0.0
        r = pymupdf.Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy) * back
        if max(abs(a - b) for a, b in zip(e["rect"], r)) > 0.001:
            items.append((e["xref"], tuple(r)))
    word = "Répartir" if how.startswith("distribute") else "Aligner"
    return {"page": page_no, "items": items, "label": f"{word} {len(entries)} champs"}


# ---- order of tabulation (points 16 and 17) ---------------------------------------------

ROW_RULE = "same row: the vertical middle of a field within the height of the first field of the row"


def _rows(entries: list[dict], m: pymupdf.Matrix) -> list[int]:
    """The xrefs of ``entries`` by rows on screen, top to bottom, then left to right
    (``ROW_RULE``)."""
    shown = sorted(((pymupdf.Rect(e["rect"]) * m, e["xref"]) for e in entries), key=lambda s: (s[0].y0, s[0].x0))
    rows: list[list] = []
    for r, xref in shown:
        middle = (r.y0 + r.y1) / 2
        if rows and rows[-1][0][0].y0 <= middle <= rows[-1][0][0].y1:
            rows[-1].append((r, xref))
        else:
            rows.append([(r, xref)])
    return [xref for row in rows for _r, xref in sorted(row, key=lambda s: s[0].x0)]


def check_tab_order(doc: pymupdf.Document, page: Any, order: Any = None, sort: Any = None) -> dict:
    _refuse_if_locked(doc)
    page_no = overlay._page_no(doc, page)
    target_page = doc[page_no]
    entries = sorted(_page_entries(doc, page_no, target_page), key=lambda e: e["tab"])
    current = [e["xref"] for e in entries]
    if sort is True and order is None:
        wanted = _rows(entries, target_page.rotation_matrix)
    elif sort is None and order is not None:
        if not isinstance(order, list) or any(isinstance(x, bool) or not isinstance(x, int) for x in order) \
                or sorted(order) != sorted(current):
            raise DocumentError("formprep_bad_order", "order must name every field of the page once")
        wanted = list(order)
    else:
        raise DocumentError("invalid_input", "give order, or sort: true")
    tabs = doc.xref_get_key(target_page.xref, "Tabs")[0] != "null"
    return {"page": page_no, "order": wanted, "changed": wanted != current or tabs}


def tab_order(doc: pymupdf.Document, page: int, order: list, **_ignored) -> None:
    """Write ``order`` as the order of the widgets in /Annots of the page (the other
    annotations keep their places), and take /Tabs away: viewers and « Remplir »
    follow the order of the annotations then."""
    pdf = _pdf(doc)
    page_obj = _mu.pdf_lookup_page_obj(pdf, page)
    annots = _mu.pdf_dict_get(page_obj, _ANNOTS)
    wanted = set(order)
    slots = [i for i in range(_mu.pdf_array_len(annots)) if _num(_mu.pdf_array_get(annots, i)) in wanted]
    if len(slots) != len(order):
        raise RuntimeError("the widgets of the page are not all in its /Annots")
    for i, xref in zip(slots, order):
        _mu.pdf_array_put(annots, i, _mu.pdf_new_indirect(pdf, xref, 0))
    _mu.pdf_dict_del(page_obj, _TABS)
