"""Step 63: the values of a form written to a JSON file, and a form filled from one.

Export: the fields of the document shown (unsaved changes included), one entry per field name,
in a ``.json`` file in UTF-8, indented, written through a temporary file of the target folder
(``pages.write_atomic``)::

    {"pdf": "<name of the PDF>", "date": "<ISO date>", "champs": [
        {"nom": ..., "type": ..., "valeur": ..., "page": <1 based>, "choix": [...]?}, ...]}

``type`` is « texte », « case », « bouton radio », « liste », « liste déroulante » or
« signature »; a check box is ``true`` or ``false``, a radio group the export value of the
button chosen (``null``: none), and so is a check box field whose boxes carry different export
values (« Homme », « Femme »: a choice of one made of check boxes), with its ``choix``; a multiple choice list a list; a signature field only says
whether it is signed (``true`` or ``false``), never its image.

Import: a field is matched by its name; every value is checked first (``overlay.check_field``)
and every accepted value is written in one ``document.apply``, so a single Ctrl+Z undoes the
whole import. A field absent from the document, read only, of another type, or whose value the
field refuses is skipped and named with its reason, in French. The PDF is never saved.
"""

from __future__ import annotations

import datetime
import json
import os
from typing import Any

import pymupdf

from app.engine import document, overlay
from app.engine.document import DocumentError
from app.engine.pages import check_target, write_atomic

MAX_FILE_BYTES = 5 * 1024 * 1024
EXTENSION = ".json"
LABEL = "Import des données du formulaire"

TYPES = {
    "text": "texte",
    "checkbox": "case",
    "radio": "bouton radio",
    "listbox": "liste",
    "combobox": "liste déroulante",
    "signature": "signature",
}


def _refuse(code: str, detail: str, status: int = 422, **extra) -> DocumentError:
    return DocumentError(code, detail, status=status, **extra)


# ---- reading the fields of the document -------------------------------------------------

def _fields(doc: pymupdf.Document) -> dict:
    """``{name: field}`` in the order of the document: one field per name, its widgets kept."""
    out: dict[str, dict] = {}
    widgets = overlay.list_fields(doc)["fields"]
    widgets += [w for w in overlay.other_widgets(doc) if w["kind"] == "signature"]
    for w in widgets:
        field = out.setdefault(w["name"], {"name": w["name"], "kind": w["kind"], "widgets": []})
        if field["kind"] != w["kind"]:
            field["mixed"] = True
        field["widgets"].append(w)
    for field in out.values():
        field["readonly"] = any(w.get("readonly") for w in field["widgets"])
    return out


def _states(widgets: list) -> list:
    """The export values (« on » states) of the boxes of a field, each once, in order; a box
    without appearance (its state « Yes » made up by ``overlay``) counts only when all are."""
    shown = [w for w in widgets if not w.get("no_appearance")] or widgets
    return list(dict.fromkeys(w["on_state"] for w in shown))


def _is_choice(field: dict) -> bool:
    """A check box field whose boxes carry different export values is a choice of one."""
    return field["kind"] == "checkbox" and len(_states(field["widgets"])) > 1


def _entry(field: dict) -> dict:
    kind, widgets = field["kind"], field["widgets"]
    first = widgets[0]
    entry: dict[str, Any] = {"nom": field["name"], "type": TYPES[kind]}
    if kind == "checkbox" and not _is_choice(field):
        entry["valeur"] = any(w["value"] for w in widgets)
    elif kind in ("checkbox", "radio"):
        chosen = [w["on_state"] for w in widgets if w["value"]]
        entry["valeur"] = chosen[0] if chosen else None
    elif kind == "signature":
        entry["valeur"] = any(w.get("signed") for w in widgets)
    elif kind == "listbox" and first.get("multiselect"):
        entry["valeur"] = list(first.get("values") or [])
    else:
        entry["valeur"] = first.get("value", "")
    entry["page"] = min(w["page"] for w in widgets) + 1
    if kind == "radio":
        entry["choix"] = list(dict.fromkeys(w["on_state"] for w in widgets))
    elif _is_choice(field):
        entry["choix"] = _states(widgets)
    elif kind in ("listbox", "combobox"):
        entry["choix"] = [o["value"] for o in first.get("options") or []]
    return entry


def _require_form(fields: dict) -> None:
    if not fields:
        raise _refuse("formjson_no_form", "the document has no form field", status=409)


def summary() -> dict:
    """``{fields, protected}``: how many fields the document shown carries (0: no form), and
    whether its protection forbids an import."""
    with document.locked() as doc:
        return {"fields": len(_fields(doc)), "protected": editable_reason(doc) is not None}


def data_of(doc: pymupdf.Document) -> dict:
    fields = _fields(doc)
    _require_form(fields)
    name = document.info().get("name") or ""
    return {"pdf": name, "date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "champs": [_entry(f) for f in fields.values()]}


# ---- export -------------------------------------------------------------------------------

def export(path: Any, overwrite: bool = False) -> dict:
    """Write the values of the form shown to ``path`` (``.json``); ``{path, fields}``."""
    with document.locked() as doc:
        data = data_of(doc)
    target = check_target(path, EXTENSION, overwrite)
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(text.encode("utf-8"))

    write_atomic(target, write)
    return {"path": target, "fields": len(data["champs"])}


# ---- import -------------------------------------------------------------------------------

def read_path(path: Any) -> bytes:
    """The bytes of the JSON file chosen; refused over ``MAX_FILE_BYTES``."""
    if isinstance(path, str) and path and "\x00" not in path:
        overlay.checked_source(path)
    if not isinstance(path, str) or not os.path.isfile(path):
        raise _refuse("file_not_found", f"no such file: {path}", status=404)
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            raise _refuse("formjson_too_big", f"the file exceeds {MAX_FILE_BYTES} bytes")
        with open(path, "rb") as fh:
            return fh.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise _refuse("file_unreadable", f"cannot read {path}: {exc}", status=409) from None


def parse(data: bytes) -> list:
    """The list ``champs`` of a JSON file, or a refusal; nothing of the document is read."""
    if len(data) > MAX_FILE_BYTES:
        raise _refuse("formjson_too_big", f"the file exceeds {MAX_FILE_BYTES} bytes")
    try:
        value = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise _refuse("formjson_not_json", "the file is not JSON") from None
    if not isinstance(value, dict) or not isinstance(value.get("champs"), list):
        raise _refuse("formjson_no_fields", "the JSON holds no list « champs »")
    return value["champs"]


def editable_reason(doc: pymupdf.Document) -> str | None:
    """The refusal of a protection that forbids to fill the form (as ``formprep``), else None."""
    needed = pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM
    if doc.permissions & needed != needed:
        return "formjson_protected"
    return None


def _check(doc: pymupdf.Document, widget: dict, value: Any) -> dict | str:
    try:
        return overlay.check_field(doc, widget["page"], widget["xref"], value)
    except DocumentError:
        return "valeur refusée par le champ"


def _plan(doc: pymupdf.Document, field: dict, item: dict) -> list | str:
    """The writes of one entry (``check_field`` results), or the French reason of its skip."""
    kind, widgets = field["kind"], field["widgets"]
    first = widgets[0]
    if "valeur" not in item:
        return "aucune valeur"
    value = item["valeur"]
    wrong = "valeur d'un autre type que le champ"
    if kind == "checkbox" and _is_choice(field):
        # The boxes carry different export values: the value names the box ticked
        # (null or false: none); a bare true does not say which box.
        if value is True:
            return "case à plusieurs valeurs : la valeur doit nommer la case cochée"
        if value is None or value is False:
            ticked = next((w for w in widgets if w["value"]), first)
            checked = _check(doc, ticked, False)
        elif not isinstance(value, str):
            return wrong
        else:
            target = next((w for w in widgets if w["on_state"] == value
                           and not w.get("no_appearance")), None)
            if target is None:
                return f"choix « {value} » inexistant"
            checked = _check(doc, target, True)
    elif kind == "checkbox":
        if not isinstance(value, bool):
            return wrong
        checked = _check(doc, first, value)
    elif kind == "radio":
        if value is None:
            checked = _check(doc, first, False)
        elif not isinstance(value, str):
            return wrong
        else:
            target = next((w for w in widgets if w["on_state"] == value), None)
            if target is None:
                return f"choix « {value} » inexistant"
            checked = _check(doc, target, True)
    elif kind == "text":
        if not isinstance(value, str):
            return wrong
        limit = first.get("maxlen") or 0
        if limit and len(value.replace("\r\n", "\n")) > limit:
            return f"texte plus long que la limite du champ, {limit} caractères au plus"
        checked = _check(doc, first, value)
    else:
        options = [o["value"] for o in first.get("options") or []]
        multi = kind == "listbox" and first.get("multiselect")
        values = value if multi and isinstance(value, list) else [value]
        if any(not isinstance(v, str) for v in values) or (isinstance(value, list) and not multi):
            return wrong
        if not (kind == "combobox" and first.get("editable")):
            missing = [v for v in values if v not in options]
            if missing:
                return f"choix « {missing[0]} » inexistant"
        checked = _check(doc, first, value)
    return checked if isinstance(checked, str) else [checked]


def import_data(data: bytes) -> dict:
    """Fill the form shown from the JSON ``data`` in one undoable step; never saves the PDF.

    ``{filled, skipped: [{nom, raison}], info}``: ``info`` the description of the document."""
    with document.locked() as doc:
        fields = _fields(doc)
        _require_form(fields)
        reason = editable_reason(doc)
        if reason:
            raise _refuse(reason, "the protection of the PDF forbids to fill its form", status=409)
        items = parse(data)
        writes: list[dict] = []
        skipped: list[dict] = []
        seen: set[str] = set()
        for item in items:
            name = item.get("nom") if isinstance(item, dict) else None
            if not isinstance(name, str):
                skipped.append({"nom": "", "raison": "entrée sans nom"})
                continue
            if name in seen:
                skipped.append({"nom": name, "raison": "nommé plusieurs fois dans le fichier"})
                continue
            seen.add(name)
            field = fields.get(name)
            if field is None:
                skipped.append({"nom": name, "raison": "absent du document"})
                continue
            if field["kind"] == "signature":
                skipped.append({"nom": name, "raison": "champ de signature, que l'import ne remplit pas"})
                continue
            if field["readonly"]:
                skipped.append({"nom": name, "raison": "en lecture seule"})
                continue
            declared = item.get("type")
            if declared is not None and declared != TYPES[field["kind"]]:
                skipped.append({"nom": name, "raison": f"type « {declared} » différent de celui du champ, "
                                                      f"« {TYPES[field['kind']]} »"})
                continue
            if field.get("mixed"):
                skipped.append({"nom": name, "raison": "valeur refusée par le champ"})
                continue
            plan = _plan(doc, field, item)
            if isinstance(plan, str):
                skipped.append({"nom": name, "raison": plan})
            else:
                writes.extend(plan)
        if writes:
            def fill(d: pymupdf.Document) -> None:
                for w in writes:
                    overlay.set_field(d, w["page"], w["xref"], w["value"])

            document.apply("formjson_import", fill, label=LABEL)
    return {"filled": len(writes), "skipped": skipped, "info": document.info()}


def import_path(path: Any) -> dict:
    with document.locked() as doc:
        _require_form(_fields(doc))
        reason = editable_reason(doc)
        if reason:
            raise _refuse(reason, "the protection of the PDF forbids to fill its form", status=409)
    return import_data(read_path(path))
