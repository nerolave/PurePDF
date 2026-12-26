"""Step 68: the JavaScript of a PDF, read without running it, run on demand, its usual
calculations done without it.

Analysis (``analyse``): every script of the file is listed with its trigger (opening of the
document, a page, a field: calculation, format, keystroke, validation, focus; the action of a
button or a link), its field and page, and a class read from its text, never by running it:

* ``calculation``: computes or formats a value, nothing else;
* ``interaction``: shows a message, prints, goes to another page;
* ``output``: may send something out of the file (a form sent, a web address, a mail, a program
  launched, an attached file extracted, another document);
* ``suspect``: hidden code (``eval``, ``unescape``, ``String.fromCharCode``, ``Function`` or
  its ``constructor``, a timer given a string, a long encoded string), a property reached
  between brackets by anything else than a number or a plain string (``this[k]``, its name is
  only known by running it), an XFA form, or any call no rule above knows. A plain string
  between brackets reads as the name it holds: ``this["mailDoc"]`` is ``this.mailDoc``.
  « calculation » is a white list (B09): every name used is declared by the script or of the
  vocabulary (``_KNOWN``, the ``AF...`` calls), every member reached (after ``.``, a plain string
  between brackets, a key of an object or a destructuring) is of the vocabulary, no key is
  computed, and ``new`` builds only a ``Date`` or an ``Array``; anything else is suspect.
  Two more rules keep text from the reader (B10): a name of output, interaction or access to
  code anywhere in the raw text (string, comment, regular expression) forbids « calculation »,
  and a ``/`` that could be a division or open a regular expression makes the script suspect
  (a regular expression is read only after ``( , = : [ ! & | ? { ;``, ``return`` or at the start).
  « calculation » is read in ES5 only (B11), the language of MuPDF's engine (mujs): any form out
  of it (``?.``, ``??``, ``=>``, a template, ``...``, ``**``, ``let``, ``const``, ``class``,
  ``async``, ``await``, ``yield``, ``import``, ``export``, ``for ... of``, a generator, a
  destructuring, a default parameter, ``0b``/``0o``/``1_0``/``1n`` numbers) makes the script
  suspect: MuPDF would not run it, and the reader would not read it as it stands (``this?.[k]``).

Execution (``after_field``, ``activate_calculations``): only while the user allowed it for the
document shown (``allowed``), by the JavaScript engine of MuPDF, in this process (the child of
the document, step 31). The scripts of the fields are run here, not by MuPDF's own events: each
one is compiled by ``Function`` with the names ``app``, ``mailDoc``, ``print``, ``submitForm``...
bound to a guard (``_SHIM``) and ``this`` bound to a copy of the document object whose output
methods refuse. So ``app.alert`` gives a message for the panel « Messages », and an output is
refused and said, never done. The shim is not the only guard: a script can reach MuPDF's own
objects (``Object.getPrototypeOf(this)``, ``this.app``, the global object), and MuPDF itself runs
the format scripts when it draws a field. MuPDF's own ``app`` and document cannot be changed
(their properties are neither writable nor configurable), but every output they have
(``launchURL``, ``execMenuItem``, ``mailDoc``, ``print``, ``alert``) only issues a document event
(``pdf_event_issue_*``), and MuPDF itself has no network code. So ``activate`` sets the document
event callback (``pdf_set_doc_event_callback``, called through ctypes: PyMuPDF has no Python
binding for a callback; PyMuPDF sets none of its own) to ``_on_event``, which refuses and says
every output, and turns an alert into a message; the outputs MuPDF lacks (``submitForm``...)
are defined as refusals on its real ``app``, document and field objects. The shim also mends two gaps of MuPDF's
JavaScript met in the form of the human (2026-12-10): ``Field.valueAsString`` is missing, and a
global ``String.prototype.replace`` doubles a character on an empty match (« 1 5500 »). The
shim lives in the JavaScript context only: nothing of it is ever written in the file.

The document scripts (``/Names /JavaScript``), which MuPDF runs by itself at
``pdf_enable_js``, are kept out of that call and run through the shim after it. Opening
actions of the document and of pages, and actions of buttons and links, are never run (the
Editor has no such events); a format script is run by MuPDF when it draws a field.

Without JavaScript (``builtin_calculate``), the Editor does the usual calculations of Acrobat
itself, from the text of the script and never by running it: ``AFSimple_Calculate`` (sum,
product, average, minimum, maximum) and the simplified notation (``/** BVCALC a*b EVCALC **/``).

The calculations in words (``described_calculations``, step 87) are read from the text of the
scripts too, for the section « Calculs » of the task « Formulaire ».
"""

from __future__ import annotations

import collections
import ctypes
import functools
import hashlib
import json
import math
import os
import re
import secrets
import sys
import unicodedata
from typing import Any

import pymupdf

from app.engine import document, overlay

_mu = pymupdf.mupdf

CALCULATION, INTERACTION, OUTPUT, SUSPECT = "calculation", "interaction", "output", "suspect"
CLASSES = (CALCULATION, INTERACTION, OUTPUT, SUSPECT)
HEAD_LINES = 6
HEAD_CHARS = 400
MAX_SCRIPTS = 500
MAX_NODES = 50_000   # objects of action chains walked in one pass over a document (B22)
MAX_MESSAGES = 50

# ---- triggers -----------------------------------------------------------------------------

_FIELD_TRIGGERS = {
    "K": "frappe", "F": "format", "V": "validation", "C": "calcul",
    "E": "entrée du pointeur", "X": "sortie du pointeur", "D": "clic (appui)", "U": "clic",
    "Fo": "entrée dans le champ", "Bl": "sortie du champ",
    "PO": "ouverture de la page", "PC": "fermeture de la page",
    "PV": "page affichée", "PI": "page masquée",
}
_DOC_TRIGGERS = {
    "WC": "fermeture du document", "WS": "avant l'enregistrement", "DS": "après l'enregistrement",
    "WP": "avant l'impression", "DP": "après l'impression",
}
_PAGE_TRIGGERS = {"O": "ouverture de la page", "C": "fermeture de la page"}

# ---- classification -----------------------------------------------------------------------

_MASKS = {"eval": "eval", "unescape": "unescape", "fromCharCode": "String.fromCharCode",
          "Function": "Function", "constructor": "constructor (Function)", "escape": "escape",
          "atob": "atob", "setTimeout": "setTimeout", "setInterval": "setInterval",
          "setTimeOut": "app.setTimeOut"}
_OUTPUTS = {
    "submitForm": "envoi du formulaire", "launchURL": "adresse web", "getURL": "adresse web",
    "mailDoc": "mail", "mailForm": "mail", "mailMsg": "mail", "mailGetAddrs": "mail",
    "exportDataObject": "fichier joint extrait", "importDataObject": "fichier joint",
    "createDataObject": "fichier joint", "openDoc": "autre document", "openFDF": "autre document",
    "newDoc": "autre document", "launch": "lancement d'un programme",
    "exportAsFDF": "export des données", "exportAsXFDF": "export des données",
    "exportAsText": "export des données", "importAnFDF": "import de données",
    "importAnXFDF": "import de données", "importTextData": "import de données",
    "saveAs": "enregistrement d'un fichier", "execMenuItem": "commande de menu",
    "SOAP": "service réseau", "Net": "service réseau", "ADBC": "base de données",
    "Collab": "service réseau", "RSS": "service réseau",
}
_INTERACTIONS = {
    "alert": "message", "beep": "signal sonore", "response": "question", "print": "impression",
    "pageNum": "page suivante", "gotoNamedDest": "page suivante", "setFocus": "champ suivant",
    "execDialog": "fenêtre de dialogue", "zoom": "zoom", "zoomType": "zoom",
}
_KNOWN = set("""
var let const function return if else for while do break continue switch case default new this
typeof instanceof in of null true false undefined NaN Infinity try catch finally throw void delete
event value valueAsString rc target targetName change changeEx willCommit selStart selEnd name type
source commitKey fieldFull keyDown modifier shift
getField getArray readonly required display hidden visible noView noPrint textColor fillColor
strokeColor borderStyle textSize textFont defaultValue numItems getItemAt currentValueIndices
exportValues isBoxChecked checkThisBox charLimit color black white red green blue gray transparent
calculateNow resetForm numFields getNthFieldName numPages
util printf printd scand printx
Math abs round floor ceil min max pow sqrt log exp random PI E trunc sign
Number String Boolean Array Date RegExp JSON parseFloat parseInt isNaN isFinite
toFixed toPrecision toString valueOf replace split join length indexOf lastIndexOf substring substr
slice charAt charCodeAt toUpperCase toLowerCase trim push pop shift unshift concat match test exec
search lastIndex index sort reverse splice getDate getMonth getFullYear getYear getHours getMinutes
getSeconds getDay getTime setDate setMonth setFullYear parse stringify
console println
""".split())
_TOKEN = re.compile(r"\d[\w.]*|[A-Za-z_$][\w$]*|\S")
# B10: a regular expression literal is read only where no division can stand: after one of these
# tokens or at the start of the text. A ``/`` after a name, a number, a string, ``)`` or ``]`` is a
# division; anywhere else (after ``}``, ``+``, ``-``, ``typeof``, the condition of an ``if``...) it
# could be either, and the script is suspect (``_scan`` sets ``ambiguous``).
_REGEX_BEFORE = set("(,=:[!&|?{;") | {"return", ""}
_DIVISION_BEFORE = {"x", "0", ")", "]"}
# words after which an expression starts: kept as themselves in ``prev`` (not read as a name)
_EXPRESSION_WORDS = {"return", "typeof", "case", "in", "of", "void", "delete", "new", "throw",
                     "instanceof", "else", "do", "yield", "await"}
# ``(`` after these opens a condition: a ``/`` after its ``)`` could open a regular expression
_CONDITION_WORDS = {"if", "while", "for", "with"}
# words after which ``[`` opens an array, not a property between brackets
_NOT_OBJECT = {"return", "typeof", "case", "in", "of", "new", "delete", "void", "instanceof",
               "throw", "else", "do", "var", "let", "const"}
_NAME = re.compile(r"[A-Za-z_$][\w$]*")
# B10: names of access to code, never allowed in a calculation even outside the code read
_ACCESS = set(_MASKS) | {"addScript", "setAction", "setPageAction", "getPrototypeOf",
                         "setPrototypeOf", "__proto__", "prototype", "globalThis"}
# every name of output, interaction or access to code, as a whole word of the raw text
# (a literal alternation: linear in the length of the text)
_RAW_NAMES = re.compile(r"(?<![\w$])(%s)(?![\w$])" % "|".join(
    sorted(map(re.escape, set(_OUTPUTS) | set(_INTERACTIONS) | _ACCESS), key=len, reverse=True)))
# Every reading of a script is linear in its length, whatever its text (a script of the PDF is
# hostile until read): no expression below may backtrack, and a longer script is suspect.
MAX_CODE = 200_000
# B24: characters of code read in one pass over a document (each action counts the code it names,
# shared or not); past it the analysis stops and the file is « suspect »
MAX_TEXT = 1_000_000
_ESCAPES = re.compile(r"\\x[0-9A-Fa-f]{2}|\\u[0-9A-Fa-f]{4}|%u[0-9A-Fa-f]{4}|%[0-9A-Fa-f]{2}")
_ENCODED_RUN = re.compile(r"[A-Za-z0-9+/=%\\]+")
ENCODED_LENGTH = 200
# B11: signs out of ES5, read on the text with strings, comments and regular expressions set
# apart; ``?.`` before a digit is a ternary (``a ? .5 : 1``)
_ES6_SIGNS = re.compile(r"\?\s*\.(?!\d)|\?\?|=>|\.\.\.|\*\*")
# B23: the line terminators of ES5, as mujs reads them: each one ends a ``//`` comment, a string
# or a regular expression literal, and a line for the insertion of semicolons
_LINE_ENDS = "\n\r\u2028\u2029"
_LINE_SPLIT = re.compile("\r\n|[\n\r\u2028\u2029]")
# B23: characters outside a string that the reader and mujs may read apart: every control
# character but the tab and the line terminators, the byte order mark, every space but the plain
# one, and the format characters (zero widths, bidirectional marks, soft hyphen)
_ODD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\xa0\xad\u1680\u180e\u2000-\u200f"
                  "\u202a-\u202f\u205f-\u206f\u3000\ufeff\ufff9-\ufffb]")
_ES6_WORDS = {"let", "const", "class", "async", "await", "yield", "import", "export", "super",
              "extends"}


def _scan(code: str) -> tuple[list[str], list[str], list[str], bool, list[str], bool, bool, str, bool]:
    """(identifiers, string literals, members, computed, tokens, coded, ambiguous, modern, odd) of
    ``code``, its comments, strings and regular expression literals set apart. A plain string
    between brackets (``a["name"]``) counts as the identifier it holds; ``members``: every
    property the script reaches by name (after ``.``, a plain string between brackets, a key of an
    object or a destructuring, written plainly or as a string); ``computed``: a property
    is reached between brackets by anything else than one number or one string, an object or a
    destructuring has a computed key (``{[...]: ...}``), or a template
    string holds code (``${...}``), so its name is only known by running it; a string between
    brackets that holds a backslash is computed too. ``coded``: a string or a template names a
    character by its code (``\\x..``, ``\\u....``, ``\\u{...}``, octal ``\\0`` to ``\\7``), or a
    backslash stands outside any string or regular expression (an escaped identifier), so what
    the script names is not what it shows. The escapes of a regular expression literal do not
    count. ``ambiguous``: a ``/`` stands where it could be a division or open a regular
    expression (``_REGEX_BEFORE``), so what the reader skips is not known. ``modern``: the first
    form out of ES5 found (B11), shown in the reason, or ``""``. B23: every line terminator of
    ES5 (``_LINE_ENDS``) ends a line comment and a regular expression literal. ``odd``: a line
    terminator stands raw in a string (not a template, not after a backslash), where mujs ends
    the string in error, or an ``_ODD`` character stands outside strings, comments and regular
    expressions, so the reader and mujs may not read the same text."""
    idents, strings, members = [], [], []
    computed = coded = ambiguous = odd = False
    modern = ""
    i, n, prev, prev_word = 0, len(code), "", ""
    parens: list[bool] = []  # for each open ``(``: does it open a condition?
    out: list[str] = []
    while i < n:
        c = code[i]
        if code.startswith("//", i):
            j = i + 2
            while j < n and code[j] not in _LINE_ENDS:
                j += 1
            i = j
            continue
        if code.startswith("/*", i):
            j = code.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c in "\"'`":
            if c == "`" and not modern:
                modern = "`"
            j, buf = i + 1, []
            while j < n and code[j] != c:
                if code[j] == "\\" and j + 1 < n:
                    if code[j + 1] in "xu01234567":
                        coded = True
                    step = 3 if code.startswith("\r\n", j + 1) else 2  # a line continuation
                    buf.append(code[j:j + step])
                    j += step
                    continue
                if code[j] in _LINE_ENDS and c != "`":
                    odd = True  # mujs ends this string there in error; read on here
                buf.append(code[j])
                j += 1
            if c == "`" and "${" in "".join(buf):
                computed = True
            out.append(" 0s%d " % len(strings))
            strings.append("".join(buf))
            prev, prev_word = "0", ""
            i = j + 1
            continue
        if c == "/" and prev not in _REGEX_BEFORE and prev not in _DIVISION_BEFORE:
            ambiguous = True  # a division or a regular expression: read as a division
        if c == "/" and prev in _REGEX_BEFORE:
            j, klass = i + 1, False
            while j < n and code[j] not in _LINE_ENDS:
                if code[j] == "\\":
                    j += 2
                    continue
                if code[j] == "[":
                    klass = True
                elif code[j] == "]":
                    klass = False
                elif code[j] == "/" and not klass:
                    break
                j += 1
            j += 1
            while j < n and (code[j].isalpha()):
                j += 1
            out.append(" 0 ")
            prev, prev_word = "0", ""
            i = j
            continue
        if c.isspace():
            out.append(c)
            i += 1
            continue
        m = _TOKEN.match(code, i)
        tok = m.group(0)
        if tok == "\\":
            coded = True
        out.append(tok)
        if tok == "(":
            parens.append(prev_word in _CONDITION_WORDS)
        if tok == ")" and parens and parens.pop():
            prev = ")c"  # end of a condition: a statement, maybe a regular expression, follows
        else:
            prev = tok if tok in _EXPRESSION_WORDS else (
                "x" if tok[0].isalnum() or tok[0] in "_$" else tok)
        prev_word = tok
        i = m.end()
    plain = "".join(out)
    if _ODD.search(plain):
        odd = True
    sign = _ES6_SIGNS.search(plain)
    if sign and not modern:
        modern = "".join(sign.group(0).split())
    toks = [m.group(0) for m in _TOKEN.finditer(plain)]
    params = 0  # 1 after ``function`` or ``catch``, 2 inside its parameter list
    opened: list[tuple[int, bool]] = []
    nest: list[str] = []  # the open brackets, to tell a key of an object from anything else
    n = len(toks)
    for k, tok in enumerate(toks):
        before = toks[k - 1] if k else ""
        nxt = toks[k + 1] if k + 1 < n else ""
        key = bool(nest) and nest[-1] == "{" and before in ("{", ",")
        if not modern:
            modern = _modern(tok, before, nxt, toks[k + 2] if k + 2 < n else "", nest, params)
        if tok in ("function", "catch"):
            params = 1
        elif params == 1 and tok == "(":
            params = 2
        elif params == 2 and tok == ")":
            params = 0
        elif params == 1 and not (_is_name(tok) or tok == "*"):
            params = 0
        if _is_name(tok):
            idents.append(tok)
            if (before == "." and (k < 2 or toks[k - 2] != ".")) or (key and nxt in (":", ",", "}")):
                members.append(tok)  # a member reached, or a key of an object or a destructuring
        elif tok.startswith("0s") and tok[2:].isdigit():
            if key and nxt == ":":
                held = strings[int(tok[2:])]
                members.append(held)
                if _NAME.fullmatch(held):
                    idents.append(held)
        elif tok in ("(", "{"):
            nest.append("F" if tok == "(" and before == "for" else tok)
        elif tok in (")", "}"):
            if nest:
                nest.pop()
            if tok == "}" and not modern and nxt == "=" and _assigns(toks, k + 2):
                modern = "déstructuration"
        elif tok == "[":
            member = before in (")", "]", "}") or before[:1].isdigit() or (
                _is_name(before) and before not in _NOT_OBJECT)
            if key and not member:
                computed = True  # a computed key: {[...]: ...}
            opened.append((k, member))
            nest.append("[")
        elif tok == "]":
            if nest:
                nest.pop()
            if not opened:
                continue
            start, member = opened.pop()
            if not member:
                if not modern and nxt == "=" and _assigns(toks, k + 2):
                    modern = "déstructuration"
                continue
            inner = toks[start + 1] if k - start == 2 else ""
            if inner.startswith("0s") and inner[2:].isdigit():
                held = strings[int(inner[2:])]
                if "\\" in held:
                    computed = True
                else:
                    members.append(held)
                    if _NAME.fullmatch(held):
                        idents.append(held)
            elif not inner[:1].isdigit():
                computed = True
    return idents, strings, members, computed, toks, coded, ambiguous, modern, odd


def _assigns(toks: list[str], k: int) -> bool:
    """Whether the ``=`` before ``toks[k]`` is an assignment (not ``==``, ``===`` nor ``=>``)."""
    return k >= len(toks) or toks[k] not in ("=", ">")


def _modern(tok: str, before: str, nxt: str, after: str, nest: list[str], params: int) -> str:
    """The form out of ES5 (B11) that the token ``tok`` starts, or ``""``: ``before``, ``nxt``
    and ``after`` are its neighbours, ``nest`` the open brackets (``F`` for the ``(`` of a
    ``for``), ``params`` is 2 inside the parameter list of a function or a ``catch``."""
    if tok in _ES6_WORDS:
        return tok
    if tok == "of" and nest and nest[-1] == "F" and before not in ("(", "var", ";", "."):
        return "for ... of"
    if tok == "*" and before == "function":
        return "function*"
    if tok == "var" and nxt in ("{", "["):
        return "déstructuration"
    if params == 2 and tok in ("{", "["):
        return "déstructuration"
    if params == 2 and tok == "=" and after != "=":
        return "paramètre par défaut"
    if tok[:1].isdigit() and not (tok.startswith("0s") and tok[2:].isdigit()):
        low = tok.lower()
        if low[:2] in ("0b", "0o") or "_" in tok or (low.endswith("n") and not low.startswith("0x")):
            return tok
    return ""


def _is_name(tok: str) -> bool:
    return tok[:1].isalpha() or tok[:1] in ("_", "$")


def _declared(toks: list[str]) -> set[str]:
    """The names the script declares itself, read from its tokens (strings and comments set
    apart), in one pass: each parameter list stops at its first token that is not a name or a
    comma, so no part of the text is read twice. A name assigned (``a = 1``, not ``a == 1`` nor
    ``o.a = 1``) counts as declared; a key of an object does not."""
    names, n = set(), len(toks)
    for k, tok in enumerate(toks):
        nxt = toks[k + 1] if k + 1 < n else ""
        if (_is_name(tok) and nxt == "=" and (k + 2 >= n or toks[k + 2] != "=")
                and (k == 0 or toks[k - 1] != ".")):
            names.add(tok)
        if tok in ("var", "let", "const") and _is_name(nxt):
            names.add(nxt)
        elif tok == "catch" and nxt == "(" and k + 2 < n and _is_name(toks[k + 2]):
            names.add(toks[k + 2])
        elif tok == "function":
            j = k + 1
            if j < n and _is_name(toks[j]) and toks[j] != "function":
                names.add(toks[j])
                j += 1
            if j < n and toks[j] == "(":
                j += 1
                while j < n and toks[j] != "function" and (toks[j] == "," or _is_name(toks[j])):
                    if toks[j] != ",":
                        names.add(toks[j])
                    j += 1
    return names


def shown_number(n: int) -> str:
    """``n`` as the human reads it: a no-break space between the thousands (« 1 000 000 »),
    as docs/charte-redaction.md writes every number of the interface."""
    return f"{n:,}".replace(",", "\u00a0")


def classify(code: str, known: frozenset = frozenset()) -> tuple[str, str]:
    """(class, reason in French) of the script ``code``, read only. ``known``: the names other
    actions of the same /Next chain declare (step 69, point 3): the run joins the chain, so a
    helper declared by one action is declared for the next one too."""
    if len(code) > MAX_CODE:
        return SUSPECT, "Script trop long pour être lu sans l'exécuter."
    idents, strings, members, computed, toks, coded, ambiguous, modern, odd = _scan(code)
    # B23: a character mujs may read otherwise than the reader (a line end, a space, a control)
    if odd:
        return SUSPECT, ("Caractère invisible ou fin de ligne inhabituelle\u00a0: ce que le "
                         "script fait ne se lit pas sans l'exécuter.")
    used = set(idents)
    masked = [shown for name, shown in _MASKS.items() if name in used]
    if computed and not masked:
        return SUSPECT, ("Nom calculé entre crochets, ce que le script appelle ne se lit pas "
                         "sans l'exécuter.")
    if coded and not masked:
        return SUSPECT, ("Caractère écrit par son code : ce que le script nomme ne se lit "
                         "pas sans l'exécuter.")
    for name, shown in _MASKS.items():
        if name in used:
            return SUSPECT, f"Code masqué par {shown}\u00a0: son effet ne se lit pas sans l'exécuter."
    # B11: MuPDF reads ES5 only; any other form is never read as a calculation
    if modern:
        return SUSPECT, ("Écrit dans une forme de JavaScript que le moteur ne lit pas"
                         "\u00a0: \u00ab\u00a0" + modern + "\u00a0\u00bb.")
    # B10, first rule: a name of output or of access to code anywhere in the raw text (string,
    # comment, regular expression included) forbids « calculation », whatever the reading.
    raw = {m.group(1) for m in _RAW_NAMES.finditer(code)}
    hidden_access = sorted(raw & _ACCESS)
    if hidden_access:
        return SUSPECT, (f"Nomme {', '.join(hidden_access[:3])} hors du code lu (chaîne, commentaire "
                         "ou expression régulière)\u00a0: son effet ne se lit pas sans l'exécuter.")
    # B10, second rule: a ``/`` read either way makes the reading unsure.
    if ambiguous:
        return SUSPECT, ("Une barre oblique se lit comme une division ou comme une expression "
                         "régulière\u00a0: ce que le script fait ne se lit pas sans l'exécuter.")
    if len(_ESCAPES.findall(code)) >= 8 or any(len(m.group(0)) >= ENCODED_LENGTH for s in strings for m in _ENCODED_RUN.finditer(s)):
        return SUSPECT, "Longue chaîne encodée\u00a0: son effet ne se lit pas sans l'exécuter."
    for name, what in _OUTPUTS.items():
        if name in used or name in raw:
            return OUTPUT, f"Peut faire sortir des données du fichier\u00a0: {what} ({name})."
    found = [(name, what) for name, what in _INTERACTIONS.items() if name in used]
    if found:
        what = ", ".join(sorted({w for _n, w in found}))
        names = ", ".join(n for n, _w in found)
        return INTERACTION, f"Agit sur l'affichage\u00a0: {what} ({names})."
    hidden = sorted(raw & set(_INTERACTIONS))
    if hidden:
        return SUSPECT, (f"Nomme {', '.join(hidden[:3])} hors du code lu (chaîne, commentaire ou "
                         "expression régulière)\u00a0: son effet ne se lit pas sans l'exécuter.")
    # White list (B09): a calculation uses only names it declares or of the vocabulary, reaches
    # only members of the vocabulary, and builds only a Date or an Array.
    declared = _declared(toks)
    unknown = sorted(i for i in used if i not in _KNOWN and i not in declared and i not in known
                     and not i.startswith("AF") and i != "app")
    if unknown:
        return SUSPECT, f"Fait appel à {', '.join(unknown[:3])}, que l'analyse ne reconnaît pas."
    foreign = sorted({m for m in members if m not in _KNOWN and not m.startswith("AF")})
    if foreign:
        shown = ", ".join(m if _NAME.fullmatch(m) else repr(m) for m in foreign[:3])
        return SUSPECT, f"Atteint {shown}, que l'analyse ne reconnaît pas."
    built = sorted({toks[k + 1] if k + 1 < len(toks) else "" for k, t in enumerate(toks) if t == "new"}
                   - {"Date", "Array"})
    if built:
        return SUSPECT, f"Construit {', '.join(built[:3]) or 'un objet'}, que l'analyse ne reconnaît pas."
    if "app" in used:
        return SUSPECT, "Fait appel à app, que l'analyse ne reconnaît pas ici."
    return CALCULATION, "Calcule ou met en forme une valeur, sans rien faire d'autre."


# ---- reading every script -----------------------------------------------------------------

_S = _mu.pdf_new_name("S")
_JS = _mu.pdf_new_name("JS")
_NEXT = _mu.pdf_new_name("Next")
_AA = _mu.pdf_new_name("AA")
_A = _mu.pdf_new_name("A")
_PARENT = _mu.pdf_new_name("Parent")
_ACTION_RE = re.compile(r"/S\s*/JavaScript(?![A-Za-z0-9#._-])")
_JS_KEY_RE = re.compile(r"/JS(?![A-Za-z0-9#._-])")
STRAY_REASON = ("Script rangé dans une action de type \u00ab\u00a0{kind}\u00a0\u00bb et non JavaScript\u00a0: "
                "un montage qui cache un script, son effet ne se lit pas sans l'exécuter.")


def _text_of(js) -> str | None:
    """The code of a /JS entry exactly as MuPDF hands it to mujs (B25): MuPDF runs an action by
    ``pdf_load_stream_or_string_as_utf8``, which follows the UTF-8 and UTF-16 byte order marks
    and reads an unmarked stream as UTF-8; any other decoding makes the analysis read another
    text than the one that runs (a U+2028 that ends a ``//`` comment for mujs only). The run
    (``_script``) and the analysis both read through here."""
    if _mu.pdf_is_string(js) or _mu.pdf_is_stream(js):
        return _mu.pdf_load_stream_or_string_as_utf8(js)
    return None


class _Overrun(Exception):
    """A walk of the actions reached MAX_NODES objects (B22) or MAX_TEXT characters of code
    (B24); ``text`` says which."""

    def __init__(self, text: bool = False) -> None:
        super().__init__(text)
        self.text = text


class _Budget:
    """The work left to the walks of the actions of one pass over a document: every object
    visited spends one, and past MAX_NODES the walk stops by ``_Overrun`` (B22); every code read
    spends its length, and past MAX_TEXT characters the walk stops too (B24: many actions that
    name one long stream are each read, so the objects alone do not bound the work)."""

    def __init__(self) -> None:
        self.left = MAX_NODES
        self.text = MAX_TEXT

    def spend(self) -> None:
        if self.left <= 0:
            raise _Overrun
        self.left -= 1

    def read(self, size: int) -> None:
        if size > self.text:
            self.text = self.left = 0
            raise _Overrun(text=True)
        self.text -= size


def _actions(action, seen: set, budget: _Budget | None = None, depth: int = 0, stray: list | None = None):
    """Every JavaScript action of ``action`` and of its /Next chain: (dict, code). Every indirect
    object visited goes to ``seen``, arrays too, and spends ``budget`` (B22: an array that names
    itself, or a diamond of arrays, ends at once); past its bound the walk raises ``_Overrun``.
    Step 69, point 2: an action whose /S is not /JavaScript but that carries a /JS entry is never
    yielded (the run never takes it); the analysis passes ``stray`` to get it as (kind, code)."""
    if budget is None:
        budget = _Budget()
    if depth > 16 or not action.m_internal:
        return
    num = _mu.pdf_to_num(action)
    if num:
        if num in seen:
            return
        seen.add(num)
    budget.spend()
    if _mu.pdf_is_array(action):
        for i in range(min(_mu.pdf_array_len(action), 64)):
            yield from _actions(_mu.pdf_array_get(action, i), seen, budget, depth + 1, stray)
        return
    if not _mu.pdf_is_dict(action):
        return
    kind = _mu.pdf_to_name(_mu.pdf_dict_get(action, _S))
    if kind == "JavaScript":
        code = _text_of(_mu.pdf_dict_get(action, _JS))
        js = _mu.pdf_dict_get(action, _JS)
        if _mu.pdf_to_num(js):
            seen.add(_mu.pdf_to_num(js))
        budget.read(len(code or ""))
        yield action, code if code is not None else ""
    elif stray is not None and _stray_js(action).m_internal:
        # B01: the object of this /JS is not marked as seen, as the run never marks it: an action
        # this /JS names that a /Next names too is still read (and shown) through the /Next
        code = _text_of(_stray_js(action))
        budget.read(len(code or ""))
        stray.append((kind or "sans type", code if code is not None else ""))
    yield from _actions(_mu.pdf_dict_get(action, _NEXT), seen, budget, depth + 1, stray)


# ---- the scripts of actions not of type JavaScript (step 69, B02 and B03) ----------------------
#
# MuPDF reads ``/AA /C /JS`` and ``/AA /F /JS`` of a field whatever its ``/S``: its own pass of the
# calculations (after a field written by a script) and the format of a field drawn run them, and
# the Editor cannot stop that pass without writing into the document. So a document that holds
# such a script (an entry « stray » of the analysis) never gets MuPDF's JavaScript: its choice
# « allowed » is refused (``allowed``, ``choose``, ``activate``) and the route says why
# (``javascript_stray``); the usual calculations the Editor does itself still run. Nothing of the
# document is changed.

def _stray_js(action):
    """The /JS of an action (read whatever its /S)."""
    return _mu.pdf_dict_get(action, _JS)


def has_stray(doc: pymupdf.Document) -> bool:
    """Whether ``doc`` holds a script in an action not of type JavaScript (see above): any
    dictionary of the file with a /JS whose /S is not the name JavaScript (no /S, an /S of another
    type). Step 69, B12 and B13: read apart from the analysis and without its caps (a file of more
    than 500 scripts, a chain of /Parent deeper than it follows), every object of the file once,
    the direct dictionaries and arrays inside it too (an indirect one is an object of its own).
    Step 70, B17: kept on the document for its revision only (``_content_key``), so every new
    revision (pages inserted, replaced, merged) is searched again; searched in full at every call
    when the key is None (another document object, an operation under way)."""
    key = _content_key(doc)
    found = getattr(doc, "_e70_stray", None)
    if found is not None and key is not None and found[0] == key:
        return found[1]
    out = _search_stray(doc)
    if key is not None:
        doc._e70_stray = (key, out)
    return out


def _search_stray(doc: pymupdf.Document) -> bool:
    pdf = pymupdf._as_pdf_document(doc)
    for xref in range(1, doc.xref_length()):
        try:
            # step 97: written out by MuPDF (a name escaped in the file comes out plain), an object
            # without this key anywhere holds no such script; walking them all took five times longer
            if "/JS" not in doc.xref_object(xref, compressed=True):
                continue
            todo = [_mu.pdf_load_object(pdf, xref)]
        except Exception:  # a broken object: MuPDF cannot read it either
            continue
        while todo:
            obj = todo.pop()
            if not obj.m_internal:
                continue
            if _mu.pdf_is_dict(obj):
                if _mu.pdf_dict_get(obj, _JS).m_internal and \
                        _mu.pdf_to_name(_mu.pdf_dict_get(obj, _S)) != "JavaScript":
                    return True
                todo.extend(v for v in (_mu.pdf_dict_get_val(obj, i) for i in range(_mu.pdf_dict_len(obj)))
                            if not _mu.pdf_is_indirect(v))
            elif _mu.pdf_is_array(obj):
                todo.extend(v for v in (_mu.pdf_array_get(obj, i) for i in range(_mu.pdf_array_len(obj)))
                            if not _mu.pdf_is_indirect(v))
    return False


def _run_codes(action, budget: _Budget) -> list[str]:
    """The codes of the chain ``action`` as the run takes them; none once ``budget`` is spent
    (the analysis of such a file is « suspect »), so nothing of a chain read in part runs."""
    try:
        return [code for _a, code in _actions(action, set(), budget)]
    except _Overrun:
        budget.left = 0
        return []


def _head(code: str) -> str:
    lines = _LINE_SPLIT.split(code.strip())[:HEAD_LINES]
    text = "\n".join(lines)
    return text if len(text) <= HEAD_CHARS else text[:HEAD_CHARS] + "…"


@functools.lru_cache(maxsize=64)
def _classed(code: str, known: frozenset = frozenset()) -> tuple[str, str]:
    """``classify`` kept by text (B24): a script named by many actions is read once."""
    return classify(code, known) if known else classify(code)


_HELPERS = {"getField", "Number", "Array", "event"}   # and every AF... function of Acrobat
_HELPER_NAMED = re.compile(r"""["'](?:AF\w+|getField|Number|Array|event)["']""")
# the usual formats of Acrobat, which show the value of the field and never another one
_USUAL_FORMAT = re.compile(r"\s*AF\w+_Format(?:Ex)?\s*\([^()]*\)\s*;?\s*")


@functools.lru_cache(maxsize=64)
def _changes(code: str) -> frozenset | None:
    """Step 87: what ``code`` may change behind a formula in words: the names of the fields whose
    value it writes (``getField("Total").value = 0``), or None when it is not known (a field held by a
    variable) or when a helper the formulas rest on may be another one (``AFMakeNumber = ...``,
    ``function getField``, ``this["Number"]``). A helper is only ever called, ``event`` only reached by
    a member; any other use counts as a change."""
    if len(code) > MAX_CODE or _HELPER_NAMED.search(code):
        return None
    _ids, strings, _members, _computed, toks, *_rest = _scan(code)
    if "prototype" in toks or "resetForm" in toks or "value" in strings:
        return None
    written, n = set(), len(toks)

    def at(k: int) -> str:
        return toks[k] if 0 <= k < n else ""

    for k, tok in enumerate(toks):
        if tok in _HELPERS or tok.startswith("AF"):
            if at(k + 1) != ("." if tok == "event" else "(") or at(k - 1) == "function":
                return None
        elif tok in "+-" and at(k + 1) == tok and (at(k + 2) in ("this", "getField") or at(k + 3) == "."):
            return None   # ++getField("A").value
        elif tok == "value" and at(k - 1) == "." and at(k - 2) != "event":
            one, two, three = at(k + 1), at(k + 2), at(k + 3)
            if not (one == "=" and two != "=" or (one in "+-*/%&|^" and two in ("=", one))
                    or (one in "<>" and two == one) or one == "in" or (one in "]}" and two == "=" != three)):
                continue
            held = at(k - 3)
            if at(k - 2) != ")" or at(k - 4) != "(" or at(k - 5) != "getField" or not held.startswith("0s"):
                return None
            name = strings[int(held[2:])]
            if "\\" in name:
                return None
            written.add(name)
    return frozenset(written)


def _entry(code: str, trigger: str, field: str | None, page: int | None, key: str,
           known: frozenset = frozenset()) -> dict:
    cls, reason = _classed(code)
    if cls == SUSPECT and known:  # read again with the names the rest of its chain declares
        cls, reason = _classed(code, known)
    return {"class": cls, "reason": reason, "trigger": trigger, "field": field,
            "page": page, "head": _head(code), "key": key, "changes": _changes(code),
            "shows": key == "F" and not _USUAL_FORMAT.fullmatch(code),
            "digest": hashlib.sha256(code.encode("utf-8", "surrogatepass")).hexdigest()}


def _content_key(doc: pymupdf.Document) -> int | None:
    """The revision of ``doc`` when it is the open document and no operation is changing it
    (every operation, undo, redo, save or opening draws a new one, app/engine/document.py);
    None for any other document object, whose analysis is then never kept."""
    state = document._s
    if state.doc is doc and not document._applying:
        return state.revision
    return None


def analyse(doc: pymupdf.Document) -> list[dict]:
    """Every script of ``doc``, read without running it (see the head); kept on the document
    for its revision only, so pages inserted, replaced or merged are read again."""
    return _analysed(doc)[0]


def fingerprint(doc: pymupdf.Document) -> frozenset:
    """The scripts of ``doc`` as (trigger, SHA-256 of the code): what a choice was given for.
    A page moved or a field renamed keeps it; a script added or changed does not."""
    return _analysed(doc)[1]


def _analysed(doc: pymupdf.Document) -> tuple[list[dict], frozenset]:
    key = _content_key(doc)
    found = getattr(doc, "_e68_scripts", None)
    if found is not None and key is not None and found[0] == key:
        return found[1], found[2]
    out = _read_all(doc)
    prints = frozenset((s["trigger"], s.pop("digest", "")) for s in out)
    # step 87: a formula is put in words only when no script of the file may change what it is
    # made of: none redefines a helper of the calculations nor writes a field that is not known, none
    # is suspect (an XFA form is no script). doc._e87_doubt: None when no formula is sure, else the
    # fields a script writes, and those a format of its own shows with another value
    changes = [s.pop("changes", frozenset()) for s in out]
    shows = {s["field"] for s in out if s.pop("shows", False)}
    doc._e87_doubt = None if None in changes or any(
        s["class"] == SUSPECT and s["key"] != "xfa" for s in out) else (frozenset().union(*changes), shows)
    if key is not None:
        doc._e68_scripts = (key, out, prints)
    return out, prints


def _codes(action, read: set[int], budget: _Budget) -> tuple[list[str], list[tuple[str, str]]]:
    """The codes of the chain ``action`` exactly as the run reads them (``_script``: a set of its
    own, so an object read before for another role is read again); their numbers go to ``read``.
    Second: the scripts of its actions that are not of type JavaScript (step 69, point 2)."""
    nums: set[int] = set()
    stray: list[tuple[str, str]] = []
    codes = [code for _a, code in _actions(action, nums, budget, stray=stray)]
    read |= nums
    return codes, stray


_RANK = {CALCULATION: 0, INTERACTION: 1, OUTPUT: 2, SUSPECT: 3}


def _entries(found: tuple[list[str], list[tuple[str, str]]], trigger: str, field: str | None,
             page: int | None, key: str, rect: list | None = None) -> list[dict]:
    """The entries of ``found`` (``_codes``): the chain, then its scripts not of type JavaScript,
    always « suspect »; ``rect`` the place of the holder on its page (step 69, point 7)."""
    codes, stray = found
    out = _chain(codes, trigger, field, page, key)
    for kind, code in stray:
        e = _entry(code, trigger, field, page, key)
        e["class"] = SUSPECT
        e["reason"] = STRAY_REASON.format(kind=kind)
        e["stray"] = True
        out.append(e)
    if callable(rect):  # the place is looked for only when the holder has a script
        rect = rect() if out else None
    for e in out:
        e["rect"] = rect
    return out


def _chain(codes: list[str], trigger: str, field: str | None, page: int | None, key: str) -> list[dict]:
    """The entries of one chain of actions. B20: the run gives the chain joined by a line break
    (``_script``), so the joined text is classified too; each piece takes the worse class of the
    two, and a chain is « calculation » only when every piece and their joint are. Step 69,
    point 3: each piece is read with the names the joint declares (a helper of the first action
    called by the second), every other rule unchanged; a name declared nowhere stays unknown."""
    if len(codes) < 2:
        return [_entry(code, trigger, field, page, key) for code in codes]
    joint = "\n".join(codes)
    known = frozenset(_declared(_scan(joint)[4])) if len(joint) <= MAX_CODE else frozenset()
    out = [_entry(code, trigger, field, page, key, known) for code in codes]
    cls, reason = _classed(joint)
    for e in out:
        if _RANK[cls] > _RANK[e["class"]]:
            e["class"] = cls
            e["reason"] = "Lu avec les actions qui le suivent, comme il s'exécute\u00a0: " + reason
    return out


class _Full(Exception):
    """The list of the scripts read reached MAX_SCRIPTS."""


class _Capped(list):
    """A list of entries that stops the reading once it holds MAX_SCRIPTS of them (B21)."""

    def append(self, item) -> None:
        if len(self) >= MAX_SCRIPTS:
            raise _Full
        super().append(item)

    def extend(self, items) -> None:
        for item in items:
            self.append(item)


def _read_all(doc: pymupdf.Document) -> list[dict]:
    """Every script of ``doc``; past MAX_SCRIPTS the reading stops and one « suspect » line says
    so (B21): a file read in part is never green, wherever the rest of it lies."""
    out = _Capped()
    try:
        _read_into(doc, out, _Budget())
    except _Full:
        list.append(out, {
            "class": SUSPECT, "trigger": "lecture du fichier", "field": None, "page": None,
            "head": "", "key": "limit",
            "reason": (f"Plus de {shown_number(MAX_SCRIPTS)} scripts\u00a0: l'analyse s'arrête là, le reste du "
                       "fichier n'est pas lu, son effet ne se lit pas sans l'exécuter.")})
    except _Overrun as over:
        if over.text:
            list.append(out, {
                "class": SUSPECT, "trigger": "lecture du fichier", "field": None, "page": None,
                "head": "", "key": "limit",
                "reason": (f"Plus de {shown_number(MAX_TEXT)} caractères de scripts à lire\u00a0: l'analyse "
                           "s'arrête là, le reste du fichier n'est pas lu, son effet ne se lit "
                           "pas sans l'exécuter.")})
            return list(out)
        list.append(out, {
            "class": SUSPECT, "trigger": "lecture du fichier", "field": None, "page": None,
            "head": "", "key": "limit",
            "reason": (f"Plus de {shown_number(MAX_NODES)} objets d'actions à parcourir\u00a0: l'analyse s'arrête "
                       "là, le reste du fichier n'est pas lu, son effet ne se lit pas sans "
                       "l'exécuter.")})
    return list(out)


def _read_into(doc: pymupdf.Document, out: list[dict], budget: _Budget) -> None:
    # B19: « already read » holds per role, never per object. ``read`` keeps the numbers read as an
    # action (any trigger); ``holders`` the objects read as catalog, page, annotation or field node.
    # An action is read again for every trigger that names it, as the run does.
    pdf = pymupdf._as_pdf_document(doc)
    read: set[int] = set()
    holders: set[int] = set()

    def add(action, trigger, field, page, key, rect=None):
        out.extend(_entries(_codes(action, read, budget), trigger, field, page, key, rect))

    root = _mu.pdf_dict_getp(_mu.pdf_trailer(pdf), "Root")
    if root.m_internal:
        holders.add(_mu.pdf_to_num(root))
        add(_mu.pdf_dict_gets(root, "OpenAction"), "ouverture du document", None, None, "open")
        aa = _mu.pdf_dict_get(root, _AA)
        if _mu.pdf_is_dict(aa):
            for key, label in _DOC_TRIGGERS.items():
                add(_mu.pdf_dict_gets(aa, key), label, None, None, "doc-" + key)
        for _name, action in _name_tree(_mu.pdf_dict_getp(root, "Names/JavaScript")):
            add(action, "script du document, à l'ouverture", None, None, "names")
        xfa = _mu.pdf_dict_getp(root, "AcroForm/XFA")
        if xfa.m_internal:
            out.append({"class": SUSPECT, "reason": "Formulaire XFA, que PurePDF ne sait pas analyser.",
                        "trigger": "formulaire XFA", "field": None, "page": None, "head": "", "key": "xfa"})
    nodes_seen: set[int] = set()
    for page_no in range(doc.page_count):
        page = doc[page_no]
        pobj = _mu.pdf_load_object(pdf, page.xref)
        holders.add(page.xref)
        paa = _mu.pdf_dict_get(pobj, _AA)
        if _mu.pdf_is_dict(paa):
            for key, label in _PAGE_TRIGGERS.items():
                add(_mu.pdf_dict_gets(paa, key), label, None, page_no + 1, "page-" + key)
        annots = _mu.pdf_dict_gets(pobj, "Annots")
        for i in range(_mu.pdf_array_len(annots) if _mu.pdf_is_array(annots) else 0):
            annot = _mu.pdf_array_get(annots, i)
            if not _mu.pdf_is_dict(annot):
                continue
            subtype = _mu.pdf_to_name(_mu.pdf_dict_gets(annot, "Subtype"))
            if subtype != "Widget":
                if _mu.pdf_to_num(annot):
                    holders.add(_mu.pdf_to_num(annot))
                link = subtype == "Link"
                add(_mu.pdf_dict_get(annot, _A), "lien" if link else "annotation", None, page_no + 1,
                    "link" if link else "annot", lambda: _place(page, annot))
                continue
            _field_scripts(annot, page_no + 1, out, read, holders, nodes_seen, budget,
                           lambda: _place(page, annot))
    # B19: every field of the order of calculation (/CO) is run by ``_calculate``, written inline or
    # not, on a page or not: each one is read as a field.
    for field in _order(doc):
        _field_scripts(field, None, out, read, holders, nodes_seen, budget)
    # B14: a field or an annotation on no page (its page deleted, the field left in /AcroForm or
    # in /CO) is read as it was on its page, without page: its class says what its code does,
    # never « suspect » for its place only, and its fingerprint stays the one allowed.
    for xref in range(1, doc.xref_length()):
        if xref in holders or xref in read:
            continue
        obj = _mu.pdf_new_indirect(pdf, xref, 0)   # a reference: _field_scripts reads its number
        try:
            if not _mu.pdf_is_dict(obj):
                continue
            subtype = _mu.pdf_to_name(_mu.pdf_dict_gets(obj, "Subtype"))
        except Exception:  # noqa: BLE001  a broken object holds no action
            continue
        if subtype == "Widget" or (not subtype and (_mu.pdf_dict_gets(obj, "FT").m_internal
                                                    or _mu.pdf_dict_gets(obj, "T").m_internal)):
            _field_scripts(obj, None, out, read, holders, nodes_seen, budget)
        elif subtype and _mu.pdf_dict_gets(obj, "Rect").m_internal:
            holders.add(xref)
            link = subtype == "Link"
            add(_mu.pdf_dict_get(obj, _A), "lien" if link else "annotation", None, None,
                "link" if link else "annot")
    # any other action of the file, where no rule above looks: suspect. An object read only as a
    # holder (catalog, page, field) whose own dictionary is a JavaScript action is one too (B19):
    # the actions written inside it were read, not the object itself as an action.
    for xref in range(1, doc.xref_length()):
        if xref in read:
            continue
        try:
            if xref in holders:
                obj = _mu.pdf_load_object(pdf, xref)
                if (_mu.pdf_to_name(_mu.pdf_dict_get(obj, _S)) != "JavaScript"
                        and not _stray_js(obj).m_internal):
                    continue
            else:
                text = doc.xref_object(xref, compressed=True)
                if not (_ACTION_RE.search(text) or _JS_KEY_RE.search(text)):
                    continue
        except Exception:  # noqa: BLE001  a broken object holds no action
            continue
        code = ""
        try:
            for _a, code in _actions(_mu.pdf_load_object(pdf, xref), set(), budget):
                break
            else:  # a /JS entry outside any JavaScript action (step 69, point 2)
                code = _text_of(_stray_js(_mu.pdf_load_object(pdf, xref))) or ""
        except _Overrun:
            raise
        except Exception:  # noqa: BLE001
            code = ""
        entry = _entry(code, "autre endroit du fichier", None, None, "other")
        entry["class"] = SUSPECT
        entry["reason"] = "Script rangé hors des emplacements connus d'un PDF."
        out.append(entry)


def _place(page: pymupdf.Page, annot) -> list | None:
    """The /Rect of the widget or annotation ``annot`` on the displayed ``page`` at zoom 1
    ([x0, y0, x1, y1], the turn of the page applied), where the details panel shows a script
    acts (step 69, point 7); None when it has no readable rectangle."""
    try:
        # B04: the rectangle MuPDF bounds the annotation by (crop box and turn of the page
        # included, as the image of the page is drawn); the /Rect read here only for an
        # annotation written inside its page, which PyMuPDF does not list by number
        known = getattr(page, "_e69_rects", None)
        if known is None:
            known = {a.xref: a.rect for a in page.annots()}
            known.update({w.xref: w.rect for w in page.widgets()})
            page._e69_rects = known
        num = _mu.pdf_to_num(annot)
        if num and num in known:
            rect = (known[num] * page.rotation_matrix).normalize()
        else:
            r = _mu.pdf_dict_gets(annot, "Rect")
            if not _mu.pdf_is_array(r) or _mu.pdf_array_len(r) != 4:
                return None
            rect = pymupdf.Rect(*(_mu.pdf_to_real(_mu.pdf_array_get(r, i)) for i in range(4)))
            rect = (rect * (page.transformation_matrix * page.rotation_matrix)).normalize()
        if rect.is_empty or rect.is_infinite:
            return None
        return [round(v, 2) for v in (rect.x0, rect.y0, rect.x1, rect.y1)]
    except Exception:  # noqa: BLE001  a broken rectangle only loses the highlight
        return None


def _field_scripts(widget, page: int | None, out: list[dict], read: set[int], holders: set[int],
                   nodes_seen: set[int], budget: _Budget, rect: list | None = None) -> None:
    """The scripts of a field read from its widget up its /Parent chain, on ``page`` (None: on no
    page); ``rect`` the place of the widget on its page."""
    name = _full_name(widget)
    node, depth = widget, 0
    while node.m_internal and _mu.pdf_is_dict(node) and depth < 32:
        num = _mu.pdf_to_num(node)
        if num and num in nodes_seen:
            break
        if num:
            nodes_seen.add(num)
            holders.add(num)
        out.extend(_entries(_codes(_mu.pdf_dict_get(node, _A), read, budget), "clic (bouton)", name,
                            page, "A", rect))
        aa = _mu.pdf_dict_get(node, _AA)
        if _mu.pdf_is_dict(aa):
            for key, label in _FIELD_TRIGGERS.items():
                out.extend(_entries(_codes(_mu.pdf_dict_gets(aa, key), read, budget), label, name,
                                    page, key, rect))
        node = _mu.pdf_dict_get(node, _PARENT)
        depth += 1


def _name_tree(node, depth: int = 0):
    if depth > 16 or not node.m_internal or not _mu.pdf_is_dict(node):
        return
    names = _mu.pdf_dict_gets(node, "Names")
    if _mu.pdf_is_array(names):
        for i in range(0, _mu.pdf_array_len(names) - 1, 2):
            yield _mu.pdf_to_text_string(_mu.pdf_array_get(names, i)), _mu.pdf_array_get(names, i + 1)
    kids = _mu.pdf_dict_gets(node, "Kids")
    if _mu.pdf_is_array(kids):
        for i in range(min(_mu.pdf_array_len(kids), 256)):
            yield from _name_tree(_mu.pdf_array_get(kids, i), depth + 1)


def _full_name(obj) -> str:
    parts, node, depth = [], obj, 0
    while node.m_internal and _mu.pdf_is_dict(node) and depth < 32:
        t = _mu.pdf_dict_gets(node, "T")
        if _mu.pdf_is_string(t):
            parts.append(_mu.pdf_to_text_string(t))
        node = _mu.pdf_dict_get(node, _PARENT)
        depth += 1
    return ".".join(reversed(parts))


def counts(scripts: list[dict]) -> dict:
    return {cls: sum(1 for s in scripts if s["class"] == cls) for cls in CLASSES}


def dangerous(scripts: list[dict]) -> bool:
    """Whether a script of output or a suspect one is there: the red banner."""
    return any(s["class"] in (OUTPUT, SUSPECT) for s in scripts)


# ---- the choice of the user, for the opening shown -----------------------------------------
#
# One document per process (step 31): the choice is kept for the opening (``open_id`` of
# overlay.py), so an undo, a redo or a save keep it, and another opening asks again. An allowed
# choice holds for the scripts it was given for (``fingerprint``): once the document holds a
# script it was not given for (pages of another PDF inserted, replaced, merged), the JavaScript
# is blocked again and the banner asks; nothing of that content is remembered as allowed.

_choice: dict[str, tuple[bool, frozenset | None]] = {}


def allowed(open_id: str, doc: pymupdf.Document | None = None) -> bool | None:
    """True or False once chosen for this opening, None before; False once ``doc`` holds a
    script the choice « allowed » was not given for (see above)."""
    got = _choice.get(open_id)
    if got is None:
        return None
    value, prints = got
    if value and doc is not None and (prints is None or not fingerprint(doc) <= prints
                                      or has_stray(doc)):
        _choice[open_id] = (False, prints)
        deactivate(doc)
        return False
    return value


def choose(open_id: str, value: bool, doc: pymupdf.Document | None = None) -> None:
    """The choice of the user for this opening, given for the scripts ``doc`` holds now."""
    _choice.clear()  # one opening at a time in this process
    if value and doc is not None and has_stray(doc):
        value = False  # B02, B03: never allowed (see « actions not of type JavaScript »)
    _choice[open_id] = (bool(value), fingerprint(doc) if doc is not None else None)


# ---- running the scripts ------------------------------------------------------------------

_SHIM = r"""
(function (doc) {
  // Every message leaves by MuPDF's own app.alert (neither writable nor configurable), whose
  // document event ends in _on_event, in Python: no script can replace, empty or fill a box of
  // the shim, there is none.
  var native = app.alert;
  var mark = %(mark)s;
  function say(kind, text) {
    var t = "";
    try { t = "" + text; } catch (e) {}
    try { native(mark + kind + "\n" + t); } catch (e) {}
  }
  function refuse(what) { return function () { say("refused", what); return 0; }; }
  var outputs = %(outputs)s;
  var guardApp = Object.create(app);
  Object.defineProperty(guardApp, "alert", { value: function (a) {
    var text = (a !== null && typeof a === "object") ? a.cMsg : a;
    say("alert", text === undefined ? "" : text);
    return 1;
  } });
  Object.defineProperty(guardApp, "response", { value: function () { return null; } });
  Object.defineProperty(guardApp, "beep", { value: function () { return 0; } });
  var guardDoc = Object.create(doc);
  var names = [], values = [];
  for (var k in outputs) {
    var f = refuse(outputs[k]);
    Object.defineProperty(guardApp, k, { value: f });
    Object.defineProperty(guardDoc, k, { value: f });
    names.push(k); values.push(f);
  }
  names.push("app"); values.push(guardApp);
  // the outputs MuPDF lacks, defined as refusals on its real objects, for a script that reaches
  // them past the guards or that MuPDF runs itself (a format); the outputs MuPDF has are refused
  // by the document event callback (_on_event)
  function refuseOn(target) {
    for (var k in outputs) {
      if (!(k in target)) {
        try { Object.defineProperty(target, k, { value: refuse(outputs[k]) }); } catch (e) {}
      }
    }
  }
  refuseOn(app);
  refuseOn(doc);
  var plain = String.prototype.replace;
  function expand(rep, m) {
    var out = "", i = 0;
    while (i < rep.length) {
      var c = rep.charAt(i);
      if (c === "$" && i + 1 < rep.length) {
        var n = rep.charAt(i + 1);
        if (n === "$") { out += "$"; i += 2; continue; }
        if (n === "&") { out += m[0]; i += 2; continue; }
        if (n >= "1" && n <= "9") { var g = m[+n]; out += g === undefined ? "" : g; i += 2; continue; }
      }
      out += c; i += 1;
    }
    return out;
  }
  String.prototype.replace = function (re, rep) {
    if (re instanceof RegExp && re.global) {
      var s = String(this), out = "", last = 0, m;
      re.lastIndex = 0;
      while ((m = re.exec(s)) !== null) {
        out += s.slice(last, m.index);
        if (typeof rep === "function") {
          var args = []; for (var i = 0; i < m.length; i++) args.push(m[i]);
          args.push(m.index, s);
          out += String(rep.apply(null, args));
        } else {
          out += expand(String(rep), m);
        }
        last = m.index + m[0].length;
        if (m[0].length === 0) re.lastIndex = re.lastIndex + 1;
      }
      re.lastIndex = 0;
      return out + s.slice(last);
    }
    return plain.call(this, re, rep);
  };
  var mended = false;
  var api = {
    mend: function (sample) {
      if (mended) return;
      var f = doc.getField(sample);
      if (!f) return;
      var proto = Object.getPrototypeOf(f);
      refuseOn(proto);
      if (Object.getOwnPropertyDescriptor(proto, "valueAsString")) { mended = true; return; }
      Object.defineProperty(proto, "valueAsString", {
        get: function () { var v = this.value; return v === null || v === undefined ? "" : String(v); }
      });
      mended = true;
    },
    run: function (code) {
      try {
        var fn = Function.apply(null, names.concat([code]));
        fn.apply(guardDoc, values);
        return "ok";
      } catch (e) {
        say("error", e && e.message ? e.message : e);
        return "error";
      }
    }
  };
  // « 1 200 » typed by a French user: MuPDF reads 1.2 in AFMakeNumber, NaN in AFSimple_Calculate. The
  // blanks between thousands go first, as in the calculations done by the editor (_number)
  var whole = (function () { return this; })(), make = whole.AFMakeNumber;
  function tight(text) {
    return typeof text !== "string" ? text
      : text.replace(/([0-9])[ \u00a0\u202f](?=[0-9][0-9][0-9]([^0-9]|$))/g, "$1");
  }
  if (typeof make === "function") {
    whole.AFMakeNumber = function (text) { return make(tight(text)); };
    whole.AFSimple_Calculate = function (op, list) {
      if (typeof list === "string") list = list.split(/ *, */);
      var res = op === "PRD" ? 1 : 0;
      for (var i = 0; i < list.length; ++i) {
        var text = tight(whole.getField(list[i]).value), n = Number(text);
        if (isNaN(n)) n = Number(make(text));   // « 12,50 »
        if (op === "PRD") res *= n;
        else if (op === "MIN") res = i === 0 || n < res ? n : res;
        else if (op === "MAX") res = i === 0 || n > res ? n : res;
        else res += n;
      }
      if (op === "AVG") res /= list.length;
      whole.event.value = res;
    };
  }
  // neither replaced nor changed by a script: frozen, held by a property that cannot be written
  Object.freeze(api);
  Object.defineProperty((function () { return this; })(), "__editeurPdf", { value: api });
  return "ok";
})(this)
"""
_RUNTIME_OUTPUTS = {k: v for k, v in _OUTPUTS.items()
                    if k not in ("SOAP", "Net", "ADBC", "Collab", "RSS")}
_RUNTIME_OUTPUTS["print"] = "impression"
# the head of an alert the shim sends for itself (see _on_event_py); a script that writes it
# only adds a message of its own
_MARK = "\x01editeur-pdf:" + secrets.token_hex(8) + ":"
_SHIM_CODE = _SHIM % {"mark": json.dumps(_MARK), "outputs": json.dumps(_RUNTIME_OUTPUTS)}
_KINDS = ("alert", "refused", "error")

_messages: list[dict] = []


def take_messages() -> list[dict]:
    """The messages of the scripts since the last call (alerts, refused outputs, errors)."""
    out = list(_messages)
    _messages.clear()
    return out


def _say(kind: str, text: str) -> None:
    """Keep a message. A refusal is never dropped by the bound (a script that first sends
    many alerts cannot push its own refusals out) and is said once per reading."""
    item = {"kind": kind, "text": text[:500]}
    if kind == "refused":
        if item not in _messages:
            _messages.append(item)
    elif sum(1 for m in _messages if m["kind"] != "refused") < MAX_MESSAGES:
        _messages.append(item)


# ---- the document events of MuPDF: every output of its own objects ends here ------------------

_EVENT_ALERT = 0
_EVENT_OUTPUTS = {1: "impression", 2: "adresse web", 3: "mail", 4: "envoi du formulaire",
                  5: "commande de menu"}  # PDF_DOCUMENT_EVENT_* of mupdf/pdf/event.h


class _AlertEvent(ctypes.Structure):  # the head of pdf_alert_event (mupdf/pdf/event.h)
    _fields_ = [("doc", ctypes.c_void_p), ("message", ctypes.c_char_p), ("icon_type", ctypes.c_int),
                ("button_group_type", ctypes.c_int), ("title", ctypes.c_char_p),
                ("has_check_box", ctypes.c_int), ("check_box_message", ctypes.c_char_p),
                ("initially_checked", ctypes.c_int), ("finally_checked", ctypes.c_int),
                ("button_pressed", ctypes.c_int)]


def _library_names(platform: str) -> tuple[str, ...]:
    """The file names of the C library of MuPDF that the wheel of PyMuPDF ships, by system:
    Windows holds it in ``mupdfcpp64.dll``, macOS in ``libmupdf.dylib``, Linux in
    ``libmupdf.so`` followed by its version."""
    if platform == "win32":
        return ("mupdfcpp64.dll",)
    if platform == "darwin":
        return ("libmupdf.dylib",)
    return ("libmupdf.so",)


def _library():
    folder = os.path.dirname(_mu._mupdf.__file__)
    names = list(_library_names(sys.platform))
    if not sys.platform.startswith(("win32", "darwin")):
        names = sorted(n for n in os.listdir(folder) if n.startswith("libmupdf.so")) + names
    for name in names:
        try:
            return ctypes.CDLL(os.path.join(folder, name))
        except OSError:
            pass
    return ctypes.CDLL(names[0])  # already loaded by _mupdf, found by its name


_lib = _library()
_lib.pdf_set_doc_event_callback.argtypes = [ctypes.c_void_p] * 5
_lib.pdf_set_doc_event_callback.restype = None
_lib.pdf_access_alert_event.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
_lib.pdf_access_alert_event.restype = ctypes.POINTER(_AlertEvent)
_EVENT_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


def _on_event_py(ctx, _pdf, evt, _data) -> None:
    """A document event of MuPDF: an alert becomes a message, any other is an output, refused
    (nothing is done) and said. Never raises: it runs inside MuPDF."""
    try:
        kind = ctypes.cast(evt, ctypes.POINTER(ctypes.c_int))[0]
        if kind == _EVENT_ALERT:
            alert = _lib.pdf_access_alert_event(ctx, evt).contents
            text = (alert.message or b"").decode("utf-8", "replace")
            said, sep, rest = text[len(_MARK):].partition("\n") if text.startswith(_MARK) else ("", "", "")
            if sep and said in _KINDS:
                _say(said, rest)  # a message of the shim: an alert, a refusal, an error
            else:
                _say("alert", text)
            alert.button_pressed = 1  # « OK », as the shim answers
            return
        _say("refused", _EVENT_OUTPUTS.get(kind, "action inconnue"))
    except Exception:  # noqa: BLE001  an event that cannot be read is still not done
        _say("refused", "action inconnue")


_on_event = _EVENT_CB(_on_event_py)  # kept alive for the life of the process


def _guard_events(doc: pymupdf.Document) -> None:
    """Set ``_on_event`` as the document event callback of ``doc``."""
    pdf = pymupdf._as_pdf_document(doc)
    _lib.pdf_set_doc_event_callback(int(_mu.internal_context_get().this), int(pdf.m_internal.this),
                                    ctypes.cast(_on_event, ctypes.c_void_p), None, None)


def _js(doc: pymupdf.Document):
    return pymupdf._as_pdf_document(doc).m_internal.js


def _execute(doc: pymupdf.Document, name: str, code: str) -> str:
    return _mu.ll_pdf_js_execute(_js(doc), name, code) or ""


def _no_recalculation(doc: pymupdf.Document) -> None:
    """Step 70, B05: lower MuPDF's flag of recalculation after every script run through the
    shim. A write of ``field.value`` from a script raises it, and the next page loaded or
    drawn (``fz_load_page``, ``pdf_update_page``) would then run every calculation of ``/CO``
    through MuPDF itself, with its real ``app`` and ``document``, out of the shim. The Editor runs
    them itself (``_calculate``, ``builtin_calculate``)."""
    pymupdf._as_pdf_document(doc).m_internal.recalculate = 0


def _run(doc: pymupdf.Document, code: str) -> bool:
    """Run ``code`` through the shim; False when it threw or was stopped. An exception is said
    by the shim; a script MuPDF stopped (« script ran too long »: a loop without end) or any
    other failure of the call itself is said here, so no stop is ever silent."""
    result = _execute(doc, "script", "__editeurPdf.run(" + json.dumps(code) + ")")
    _no_recalculation(doc)
    if result == '"ok"':
        return True
    if result != '"error"':
        text = "il a tourné trop longtemps et a été arrêté" if "too long" in result else (
            result or "arrêt sans message")
        _say("error", text)
    return False


def active(doc: pymupdf.Document) -> bool:
    return bool(_mu.pdf_js_supported(pymupdf._as_pdf_document(doc)))


def activate(doc: pymupdf.Document) -> None:
    """Enable MuPDF's JavaScript on ``doc``, the shim first, then the document scripts through it."""
    if active(doc) or has_stray(doc):  # B02, B03: MuPDF would run it (« actions not of type
        return                         # JavaScript »); B16: before anything of doc is touched
    pdf = pymupdf._as_pdf_document(doc)
    names = _mu.pdf_dict_getp(_mu.pdf_trailer(pdf), "Root/Names")
    held = None
    key = _mu.pdf_new_name("JavaScript")
    if names.m_internal and _mu.pdf_is_dict(names) and _mu.pdf_dict_get(names, key).m_internal:
        held = _mu.pdf_dict_get(names, key)
        _mu.pdf_dict_del(names, key)  # MuPDF would run them at once, before the shim
    _guard_events(doc)  # before any script may run
    try:
        _mu.pdf_enable_js(pdf)
    finally:
        if held is not None:
            _mu.pdf_dict_put(names, key, held)
    if _execute(doc, "shim", _SHIM_CODE) != '"ok"':
        _mu.pdf_disable_js(pdf)
        raise RuntimeError("the shim of the JavaScript did not load")
    sample = next((w.field_name for page in doc for w in page.widgets() if w.field_name), None)
    if sample:
        _execute(doc, "mend", "__editeurPdf.mend(" + json.dumps(sample) + ")")
    if held is not None:
        budget = _Budget()
        for _name, action in _name_tree(held):
            for code in _run_codes(action, budget):
                _run(doc, code)


def deactivate(doc: pymupdf.Document) -> None:
    if active(doc):
        _mu.pdf_disable_js(pymupdf._as_pdf_document(doc))


# Step 69, B14: every operation on the document (pages inserted, a merge) runs with MuPDF's
# JavaScript off, so the fields it brings are never drawn by a script the user was not shown; the
# next write of a field enables it again when the choice still holds (``after_field``,
# ``allowed``, whose fingerprints then see the scripts brought). B18 of step 69: the write of a field and the
# calculations keep it on: they bring no script, and enabling it again would run the scripts of
# the document anew at every field written (a fresh context of MuPDF).
_KEEPS_JAVASCRIPT = frozenset({"set_field", "javascript_calculate"})


def _before_operation(doc: pymupdf.Document, name: str) -> None:
    if name not in _KEEPS_JAVASCRIPT:
        deactivate(doc)


document.before_apply(_before_operation)


def _script(node, key: str, budget: _Budget | None = None) -> str | None:
    """The script of the additional action ``key`` of the field ``node`` or of a node above;
    ``budget`` is shared by the callers that walk every field of a document (B22)."""
    name = _mu.pdf_new_name(key)
    seen: set[int] = set()
    for _ in range(32):
        aa = _mu.pdf_dict_get(node, _AA)
        if _mu.pdf_is_dict(aa) and _mu.pdf_dict_get(aa, name).m_internal:
            codes = _run_codes(_mu.pdf_dict_get(aa, name), budget or _Budget())
            return "\n".join(codes) if codes else None
        seen.add(_mu.pdf_to_num(node))
        node = _mu.pdf_dict_get(node, _PARENT)
        if not node.m_internal or not _mu.pdf_is_dict(node) or _mu.pdf_to_num(node) in seen:
            return None
    return None


def _event(doc: pymupdf.Document, field, code: str, value: str) -> tuple[bool, str]:
    """Run ``code`` as an event of ``field`` whose value is ``value``: (event.rc, event.value)."""
    js = _js(doc)
    _mu.ll_pdf_js_event_init(js, field.m_internal, value, 1)
    _run(doc, code)
    ok = bool(_mu.ll_pdf_js_event_result(js))
    got = _mu.ll_pdf_js_event_value(js)
    return ok, got if isinstance(got, str) else value


def _order(doc: pymupdf.Document) -> list:
    pdf = pymupdf._as_pdf_document(doc)
    co = _mu.pdf_dict_getp(_mu.pdf_trailer(pdf), "Root/AcroForm/CO")
    out = []
    if _mu.pdf_is_array(co):
        for i in range(_mu.pdf_array_len(co)):
            item = _mu.pdf_array_get(co, i)
            if _mu.pdf_is_dict(item):
                out.append(item)
    return out


def _redraw(doc: pymupdf.Document) -> None:
    for page in doc:
        _mu.pdf_update_page(pymupdf._as_pdf_page(page))


def _calculate(doc: pymupdf.Document) -> bool:
    """Every calculation script of ``/CO``, in its order; whether a value changed."""
    pdf = pymupdf._as_pdf_document(doc)
    changed = False
    budget = _Budget()
    for field in _order(doc):
        code = _script(field, "C", budget)
        if not code:
            continue
        old = _mu.pdf_field_value(field)
        ok, new = _event(doc, field, code, old)
        if ok and new != old:
            _mu.pdf_set_field_value(pdf, field, new, 1)
            changed = True
    return changed


def _field_value(obj) -> str:
    return _mu.pdf_field_value(obj) or ""


def field_value(doc: pymupdf.Document, xref: int) -> str | None:
    """The value of the field of the widget ``xref`` (inherited from its field), or None."""
    try:
        return _field_value(_mu.pdf_new_indirect(pymupdf._as_pdf_document(doc), xref, 0))
    except Exception:  # noqa: BLE001  a widget that cannot be read has no value to give back
        return None


def run_change(doc: pymupdf.Document, xref: int, previous: str | None) -> None:
    """The events of a change of the field ``xref``: keystroke (commit), validation, then every
    calculation. A value refused by a script goes back to ``previous``. JavaScript must be active."""
    pdf = pymupdf._as_pdf_document(doc)
    obj = _mu.pdf_new_indirect(pdf, xref, 0)
    value = _field_value(obj)
    budget = _Budget()
    for key in ("K", "V"):
        code = _script(obj, key, budget)
        if not code:
            continue
        ok, got = _event(doc, obj, code, value)
        if not ok:
            if previous is not None:
                _mu.pdf_set_field_value(pdf, obj, previous, 1)
            _messages.append({"kind": "rejected", "text": value})
            break
        if got != value:
            _mu.pdf_set_field_value(pdf, obj, got, 1)
            value = got
    _calculate(doc)
    _redraw(doc)


def after_field(doc: pymupdf.Document, xref: int, previous: str | None, open_id: str) -> None:
    """After a write of the field ``xref``: its events and the calculations when the user allowed
    the JavaScript of this opening, else the usual calculations the Editor does itself."""
    if allowed(open_id, doc):
        activate(doc)
        run_change(doc, xref, previous)
    else:
        deactivate(doc)
        builtin_calculate(doc)


def runs_on_change(doc: pymupdf.Document, open_id: str) -> bool:
    """Whether a write of a field may change other fields (then every page is drawn again)."""
    if allowed(open_id, doc):
        return any(s["key"] in ("C", "K", "V") for s in analyse(doc))
    budget = _Budget()
    return any(_builtin(_script(f, "C", budget) or "") is not None for f in _order(doc))


def activate_calculations(doc: pymupdf.Document) -> bool:
    """Enable the JavaScript of ``doc`` and run every calculation; whether a value changed."""
    activate(doc)
    changed = _calculate(doc)
    if changed:
        _redraw(doc)
    return changed


# ---- the usual calculations, without JavaScript (recette point 8) ---------------------------

_SIMPLE = re.compile(r'\s*AFSimple_Calculate\(\s*"(SUM|PRD|AVG|MIN|MAX)"\s*,\s*'
                     r'(?:new\s+Array\s*\(([^()]*)\)|\[([^\[\]]*)\])\s*\)\s*(?:;\s*)?')
_NAME_LIST = re.compile(r'\s*"((?:[^"\\]|\\.)*)"\s*(?:,|$)')
# found in two searches, not one ``BVCALC(.*?)EVCALC``: a lazy span tried from every start
# would read the text again for each « /** BVCALC » without an end
_BV = re.compile(r"/\*\*\s*BVCALC")
_EV = re.compile(r"EVCALC\s*\*\*/")


def _builtin(code: str) -> dict | None:
    """The usual calculation ``code`` names: {"op", "names"} or {"expr"}; None for anything else."""
    m = _SIMPLE.fullmatch(code)
    if m:
        inner = m.group(2) if m.group(2) is not None else m.group(3)
        names, pos = [], 0
        inner = inner.strip()
        while pos < len(inner):
            n = _NAME_LIST.match(inner, pos)
            if not n:
                return None
            names.append(n.group(1).replace('\\"', '"'))
            pos = n.end()
        return {"op": m.group(1), "names": names} if names else None
    m = _BV.search(code)
    end = _EV.search(code, m.end()) if m else None
    if m and end:
        try:
            tree = _Parser(code[m.end():end.start()]).parse()
        except (ValueError, RecursionError):  # step 87: parentheses nested without end too
            return None
        return {"expr": tree}
    return None


class _Parser:
    """The simplified notation of Acrobat: field names, numbers, + - * / and parentheses."""

    _TOKENS = re.compile(r"\s*(?:(\d+(?:[.,]\d+)?|\.\d+)|((?:[A-Za-z_À-ÿ]|\\.)(?:[\w.À-ÿ]|\\.)*)|([-+*/()]))")

    def __init__(self, text: str):
        self.tokens, pos, text = [], 0, text.strip()
        while pos < len(text):
            m = self._TOKENS.match(text, pos)
            if not m or m.end() == pos:
                raise ValueError("not the simplified notation")
            if m.group(1):
                self.tokens.append(("num", float(m.group(1).replace(",", "."))))
            elif m.group(2):
                self.tokens.append(("name", re.sub(r"\\(.)", r"\1", m.group(2))))
            else:
                self.tokens.append(("op", m.group(3)))
            pos = m.end()
            while pos < len(text) and text[pos].isspace():
                pos += 1
        self.i = 0

    def _peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else (None, None)

    def parse(self):
        tree = self._sum()
        if self.i != len(self.tokens):
            raise ValueError("trailing tokens")
        return tree

    def _sum(self):
        left = self._product()
        while self._peek() in (("op", "+"), ("op", "-")):
            op = self.tokens[self.i][1]
            self.i += 1
            left = (op, left, self._product())
        return left

    def _product(self):
        left = self._unary()
        while self._peek() in (("op", "*"), ("op", "/")):
            op = self.tokens[self.i][1]
            self.i += 1
            left = (op, left, self._unary())
        return left

    def _unary(self):
        if self._peek() == ("op", "-"):
            self.i += 1
            return ("neg", self._unary())
        if self._peek() == ("op", "+"):
            self.i += 1
            return self._unary()
        kind, value = self._peek()
        if kind == "num":
            self.i += 1
            return ("num", value)
        if kind == "name":
            self.i += 1
            return ("name", value)
        if (kind, value) == ("op", "("):
            self.i += 1
            inner = self._sum()
            if self._peek() != ("op", ")"):
                raise ValueError("unclosed parenthesis")
            self.i += 1
            return inner
        raise ValueError("unexpected token")


def _number(text: str) -> float:
    """A value as AFMakeNumber reads it: spaces dropped, a comma for the point; 0 when empty."""
    t = re.sub(r"[\s \u202f]", "", text or "").replace(",", ".")
    t = re.sub(r"[^0-9.+\-eE]", "", t)
    try:
        return float(t) if t else 0.0
    except ValueError:
        return 0.0


def _evaluate(tree, values: dict[str, str]) -> float:
    kind = tree[0]
    if kind == "num":
        return tree[1]
    if kind == "name":
        return _number(values.get(tree[1], ""))
    if kind == "neg":
        return -_evaluate(tree[1], values)
    a, b = _evaluate(tree[1], values), _evaluate(tree[2], values)
    if kind == "+":
        return a + b
    if kind == "-":
        return a - b
    if kind == "*":
        return a * b
    return a / b if b else math.inf


def _values(doc: pymupdf.Document) -> dict[str, str]:
    out: dict[str, str] = {}
    for page in doc:
        for w in page.widgets():
            if w.field_name and w.field_name not in out:
                value = w.field_value
                out[w.field_name] = "" if value in (None, "Off") else str(value)
    return out


def _simple(op: str, names: list[str], values: dict[str, str]) -> float:
    numbers = []
    for name in names:
        hits = [v for k, v in values.items() if k == name or k.startswith(name + ".")]
        numbers.extend(_number(v) for v in hits or [""])
    if op == "SUM":
        return sum(numbers)
    if op == "PRD":
        out = 1.0
        for n in numbers:
            out *= n
        return out
    if op == "AVG":
        return sum(numbers) / len(numbers) if numbers else 0.0
    if op == "MIN":
        return min(numbers) if numbers else 0.0
    return max(numbers) if numbers else 0.0


def _shown(number: float) -> str:
    """A number as JavaScript writes it in a field: 6, 2.5, never 6.0."""
    if not math.isfinite(number):
        return ""
    if number == int(number) and abs(number) < 1e21:
        return str(int(number))
    return repr(round(number, 12)).rstrip("0").rstrip(".")


def builtin_calculate(doc: pymupdf.Document) -> bool:
    """The usual calculations of ``/CO`` done by the Editor itself; whether a value changed."""
    pdf = pymupdf._as_pdf_document(doc)
    changed = False
    budget = _Budget()
    for field in _order(doc):
        found = _builtin(_script(field, "C", budget) or "")
        if found is None:
            continue
        values = _values(doc)
        number = _simple(found["op"], found["names"], values) if "op" in found \
            else _evaluate(found["expr"], values)
        text = _shown(number)
        fmt = overlay.widget_format(field)
        if text and fmt and fmt.get("type") == "number":
            try:
                text = overlay.apply_format(text, fmt)
            except Exception:  # noqa: BLE001  a value the format refuses is written as it is
                pass
        if text != _field_value(field):
            _mu.pdf_set_field_value(pdf, field, text, 1)
            changed = True
    if changed:
        _redraw(doc)
    return changed


# ---- the fields of the calculations (step 69, point 8) -----------------------------------------
#
# Which fields each calculation of ``/CO`` fills (its result) and reads (its inputs), read from the
# text of its script without running it, so the frames of the form show with the JavaScript
# blocked too: every string literal of the script, every name of a usual calculation
# (AFSimple_Calculate, simplified notation) and every name of its simplified notation that is the
# name of a field of the document. A field named by no calculation gets no frame.

_BV_NAMES = re.compile(r"[A-Za-z_][\w.]*")


def calculations(doc: pymupdf.Document) -> list[dict]:
    """[{"result": name, "inputs": [names]}] for every field of ``/CO`` with a calculation script;
    kept on the document for its revision only, as the analysis (step 70, B06)."""
    return [{"result": c["result"], "inputs": c["inputs"]} for c in described_calculations(doc)]


def described_calculations(doc: pymupdf.Document) -> list[dict]:
    """Step 87: ``calculations`` with what the section « Calculs » shows of each one:
    ``text`` (« Total = Prix × Quantité », or « Remise : calcul personnalisé »), ``known`` (whether
    it was put in words), ``usual`` (the Editor does it itself with the JavaScript blocked),
    ``page`` and ``rect`` of its field (None when it is on no page), ``hidden`` when the page does
    not show it, ``code`` its script as written, ``cut`` when only its beginning is given. Read
    without running anything."""
    key = _content_key(doc)
    found = getattr(doc, "_e70_calculations", None)
    if found is not None and key is not None and found[0] == key:
        return found[1]
    out = _read_calculations(doc)
    if key is not None:
        doc._e70_calculations = (key, out)
    return out


def _read_calculations(doc: pymupdf.Document) -> list[dict]:
    order = _order(doc)
    if not order:
        return []
    names = _Names(doc)
    out, budget, room, read = [], _Budget(), SHOWN_CODES, set()
    for field in order:
        node = _named(field)
        if node in read:   # a field listed again is still one calculation
            continue
        read.add(node or None)
        code = _script(field, "C", budget)
        result = _full_name(field)
        if not code or not result:
            continue
        found: set[str] = set()
        if len(code) <= MAX_CODE:
            found.update(_scan(code)[1])
        usual = _builtin(code)
        if usual and "names" in usual:
            found.update(usual["names"])
        m = _BV.search(code)
        end = _EV.search(code, m.end()) if m else None
        if m and end:
            found.update(_BV_NAMES.findall(code[m.end():end.start()]))
        inputs = sorted((found & names.nodes.keys()) - {result})
        page_no, rect, hidden = names.places.get((result, node), (None, None, False))
        said = names.result(result, node)
        formula = _formula(code, names) if said else None
        shown = code[:min(SHOWN_CODE, room)]
        room -= len(shown)
        out.append({"result": result, "inputs": inputs, "usual": usual is not None,
                    "page": page_no, "rect": rect, "hidden": hidden,
                    "code": shown, "cut": len(shown) < len(code), "known": formula is not None,
                    "text": f"{said} = {formula}" if formula else
                            _shown_name(result) + "\u00a0: calcul personnalisé"})
    return out


# ---- a calculation in words (step 87) ------------------------------------------------------------
#
# A calculation is put in words only when its whole script says nothing else: AFSimple_Calculate
# alone, or one statement ``event.value = ...`` of values of fields, numbers, + - * / and
# parentheses. The simplified notation (the comment BVCALC) is never believed by itself: the code
# that follows it must say the same formula, since the code runs once allowed. Every name must be
# one field of the document, the one getField finds, that no other script writes (``_Names``).
# Anything else stays « calcul personnalisé »: no formula rather than a
# wrong one. The names are text of the PDF: shown between « » when they could read as a part of the
# formula, without their invisible characters.

SHOWN_CODE = 20_000       # characters of one script given to the page
SHOWN_CODES = 200_000     # and of all the scripts of a document
MAX_FORMULA_CODE = 4_000  # a longer script is not put in words
MAX_FORMULA = 400         # nor a longer formula
MAX_SHOWN_NAME = 80
_UNSEEN = (1, 3)          # Widget.field_display: hidden, not shown on the screen
MAX_LISTED = 6            # past it, « la somme de 12 champs, dont A, B et L »

_GET_FIELD = (r"""(?:this\s*\.\s*)?getField\s*\(\s*(?:"([^"\\]+)"|'([^'\\]+)')\s*\)"""
              r"""\s*\.\s*value(?![\w$])""")
_NUMBER_OF = re.compile(r"(?:AFMakeNumber|Number)\s*\(\s*" + _GET_FIELD + r"\s*\)")
_RAW_VALUE = re.compile(_GET_FIELD)
_PLAIN_NUMBER = re.compile(r"(?:(?:0|[1-9]\d*)(?:\.\d+)?|\.\d+)(?![\w.$])", re.ASCII)
_ASSIGN = re.compile(r"\s*event\s*\.\s*value\s*=(?!=)")


def _named(node) -> int:
    """The number of the object that gives a widget its name: itself, or its nearest /Parent with /T."""
    for _ in range(32):
        if not node.m_internal or not _mu.pdf_is_dict(node):
            return 0
        if _mu.pdf_is_string(_mu.pdf_dict_gets(node, "T")):
            return _mu.pdf_to_num(node)
        node = _mu.pdf_dict_get(node, _PARENT)
    return 0


class _Names:
    """The fields of the document as a formula may name them; ``places``: (name, object) -> (page
    from 1, its place, hidden) of its first widget, a shown one first."""

    def __init__(self, doc: pymupdf.Document):
        self.nodes: dict[str, set[int]] = {}   # name -> the fields of that name on the pages
        self.places: dict[tuple[str, int], tuple[int, list, bool]] = {}
        for page in doc:
            for w in page.widgets():
                if not w.field_name:
                    continue
                hidden = w.field_display in _UNSEEN
                key = (w.field_name, _named(_mu.pdf_annot_obj(w._annot)))
                self.nodes.setdefault(w.field_name, set()).add(key[1])
                if key not in self.places or (self.places[key][2] and not hidden):
                    r = (w.rect * page.rotation_matrix).normalize()
                    self.places[key] = (page.number + 1, [round(v, 2) for v in (r.x0, r.y0, r.x1, r.y1)], hidden)
        analyse(doc)   # sets doc._e87_doubt
        self.doubt = doc._e87_doubt
        self.shown = collections.Counter(_shown_name(name) for name in self.nodes)
        self.form = _mu.pdf_dict_getp(_mu.pdf_trailer(pymupdf._as_pdf_document(doc)), "Root/AcroForm/Fields")
        self.known: dict[str, str | None] = {}

    def result(self, name: str, node: int) -> str | None:
        if self.doubt is None or name in self.doubt[1] or self.nodes.get(name) != {node}:
            return None
        return self._word(name)

    def __getitem__(self, name: str) -> str:
        """The name as the formula shows it; ValueError when it may not be the field it reads as."""
        if self.doubt is None or self._word(name) is None:
            raise ValueError("not surely that field")
        return self.known[name]

    def _word(self, name: str) -> str | None:
        if name not in self.known:
            self.known[name] = _shown_name(name) if self._sure(name) else None
        return self.known[name]

    def _sure(self, name: str) -> bool:
        nodes = self.nodes.get(name)
        if not nodes or len(nodes) > 1 or 0 in nodes or self.shown[_shown_name(name)] > 1:
            return False
        for other in self.doubt[0]:   # a field written with its group, or its group with it
            if name == other or name.startswith(other + ".") or other.startswith(name + "."):
                return False
        # « Prix » with a Cyrillic letter reads as another field
        scripts = {unicodedata.name(c, "?").split()[0] for c in name if c.isalpha()}
        if len(scripts) > 1:
            return False
        try:   # the field getField finds under that name, which may be on no page
            return _mu.pdf_to_num(_mu.pdf_lookup_field(self.form, name)) in nodes
        except Exception:  # noqa: BLE001 - a name MuPDF refuses is no sure field
            return False


class _CodeParser(_Parser):
    """The expression given to ``event.value``, read as the simplified notation is: the value of a
    field is one name. ValueError for any other JavaScript."""

    def __init__(self, text: str):
        self.tokens, self.i, pos, raw = [], 0, 0, False
        text = text.rstrip().removesuffix(";").rstrip()
        while pos < len(text):
            if text[pos].isspace():
                pos += 1
                continue
            m = _NUMBER_OF.match(text, pos) or _RAW_VALUE.match(text, pos)
            if m:
                raw = raw or m.re is _RAW_VALUE
                self.tokens.append(("name", m.group(1) or m.group(2)))
                pos = m.end()
                continue
            m = _PLAIN_NUMBER.match(text, pos)
            if m:
                self.tokens.append(("num", float(m.group(0))))
                pos = m.end()
                continue
            if text[pos] not in "+-*/()" or text[pos:pos + 2] in ("++", "--", "//", "/*", "**"):
                raise ValueError("not a formula")
            self.tokens.append(("op", text[pos]))
            pos += 1
        # + between two values as they are may join two texts: 1 and 2 give 12
        if raw and ("op", "+") in self.tokens:
            raise ValueError("a sum of raw values")


def _formula(code: str, names: _Names) -> str | None:
    """The calculation ``code`` in words, or None when it is not surely a plain formula."""
    if len(code) > MAX_FORMULA_CODE or _ODD.search(code):
        return None
    try:
        said = _simple_words(code, names) if _SIMPLE.fullmatch(code) else _tree_words(code, names)
    except (ValueError, RecursionError):
        return None
    return said if said and len(said) <= MAX_FORMULA else None


def _simple_words(code: str, names: _Names) -> str | None:
    found = _builtin(code)
    if not found or re.search(r",\s*[\])]", code):   # new Array("A",) is refused by the engine
        return None
    op, shown = found["op"], [names[n] for n in found["names"]]
    if len(shown) == 1:
        return shown[0]
    if op in ("SUM", "PRD") and len(shown) <= MAX_LISTED:
        return (" + " if op == "SUM" else " × ").join(shown)
    head = {"SUM": "la somme de", "PRD": "le produit de", "AVG": "la moyenne de",
            "MIN": "le plus petit de", "MAX": "le plus grand de"}[op]
    if len(shown) > MAX_LISTED:
        return f"{head} {shown_number(len(shown))} champs, dont {shown[0]}, {shown[1]} et {shown[-1]}"
    return f"{head} {', '.join(shown[:-1])} et {shown[-1]}"


def _tree_words(code: str, names: _Names) -> str | None:
    text, noted = code.strip(), None
    if text.startswith("/*"):
        close = text.find("*/", 2) + 2
        m = _BV.match(text)
        end = _EV.search(text, m.end()) if m else None
        if not end or end.end() != close:
            return None
        noted = _Parser(text[m.end():end.start()]).parse()
        text = text[close:]
    m = _ASSIGN.match(text)
    if not m:
        return None
    tree = _CodeParser(text[m.end():]).parse()
    if noted is not None and noted != tree:
        return None
    return _words(tree, names)[0]


_SIGNS = {"+": "+", "-": "\u2212", "*": "×", "/": "÷"}


def _words(tree, names: _Names) -> tuple[str, int]:
    """(the formula ``tree`` in French, its rank: 1 a sum, 2 a product, 3 a value); parentheses
    stand where the order of reading needs them."""
    kind = tree[0]
    if kind == "num":
        return _french_number(tree[1]), 3
    if kind == "name":
        return names[tree[1]], 3
    if kind == "neg":
        said, rank = _words(tree[1], names)
        return "\u2212" + (said if rank == 3 else f"({said})"), 1
    mine, parts = 1 if kind in "+-" else 2, []
    for side, node in enumerate(tree[1:]):
        said, rank = _words(node, names)
        if kind == "*" and node[0] == "num" and 0 < node[1] < 1:
            percent = round(node[1] * 100, 10)
            if percent / 100 == node[1]:
                said = _french_number(percent) + "\u00a0%"
        # a - (b + c), a ÷ (b × c): at right, the same rank needs them, but for a + (b + c)
        plain = rank > mine or (rank == mine and (side == 0 or (kind in "+*" and node[0] == kind)))
        parts.append(said if plain else f"({said})")
    return f" {_SIGNS[kind]} ".join(parts), mine


def _french_number(number: float) -> str:
    """``number`` as the human reads it (« 1 200,5 »); ValueError when it would be another one."""
    text = _shown(number)
    if not text or "e" in text or float(text) != number:
        raise ValueError("not shown exactly")
    whole, _dot, rest = text.partition(".")
    return shown_number(int(whole)) + ("," + rest if rest else "")


_FORMULA_WORDS = re.compile(r"(?i)(?<!\S)(?:x|et|dont)(?!\S)|^(?:la somme|le produit|la moyenne|le plus) ")


def _shown_name(name: str) -> str:
    """The name of a field as a word of a formula: its spaces joined, its invisible and control
    characters dropped, cut when it is long, between « » unless it is made of letters, digits,
    spaces, dots, underscores and inner hyphens, starts with a letter, and holds no word of a
    formula (« Prix x Quantité », « A et B »)."""
    text = " ".join(name.split())
    text = "".join(c for c in text if not unicodedata.category(c).startswith("C"))
    long = len(text) > MAX_SHOWN_NAME
    if long:
        text = text[:MAX_SHOWN_NAME] + "…"
    plain = (text[:1].isalpha() and not long and " -" not in text and "- " not in text
             and all(c.isalpha() or c in "0123456789 ._'\u2019-" for c in text)
             and not _FORMULA_WORDS.search(text))
    return text if plain else f"\u00ab\u00a0{text}\u00a0\u00bb"
