"""Style check of the French text shown by the PDF editor (step 60): the interface and the guide.

    python tools/style_fr.py [--perimetre interface|guide|tous] [--racine D] [--famille F] [--charte FICHIER |
                             --sans-termes] [--json] [--motifs [--exemples N]] [--termes]

Perimeters (read as bytes, decoded as UTF-8, never written):
  interface  app/static/*.html (text nodes and shown attributes: title, aria-label, aria-description, placeholder,
             alt, label, value of an input button) and app/static/*.js (string literals that are shown French:
             simple, double and template literals, ${...} replaced by the token VAR; never a comment, a console.*
             call, the first argument of a selector or event call, an object key, a route, an identifier, nor an
             English message)
  guide      docs/guide.md (the prose: paragraphs, list items, headings and table cells; never a fenced code
             block, an HTML comment, nor inline code, which becomes VAR)
The Python engine (app/engine, app/routes) speaks English (convention 1 of CLAUDE.md) and is not read.

Families (docs/charte-redaction.md, section 3): F1 trait d'union, F2 formules bannies, F3 terme hors table, F4
deux-points en série, F5 mot de développeur, F6 nombres unités symboles, F7 tiret de ponctuation, F8 espace avant
la ponctuation double, F9 casse de titre anglaise, F10 guillemets droits. Each finding names its family, its motif,
the file, the line and an extract.

F3 reads the table of terms of the charter, between <!-- termes:debut --> and <!-- termes:fin -->: columns
"Terme proposé" and "Variantes" required, "Exceptions" optional, forms separated by " ; ", "aucune" for none. By
default the charter is <racine>/docs/charte-redaction.md; a missing charter is an error (exit 2) unless
--sans-termes says to skip F3.

Output: one line per finding (famille, motif, fichier:ligne, extrait, tab separated), then the totals; --json
writes {"perimetre", "textes_lus", "constats"}. --motifs prints, per motif, the hits on each perimeter and the first
N hits of each perimeter (--exemples, default 10). --termes prints, per notion of the table, the uses of the proposed term and of each
variant, with an example.
Exit code: 0 without finding, 1 with findings, 2 on a usage or file error.
Standard library only.
"""
import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

FAMILIES = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10")
FAMILY_NAMES = {
    "F1": "hyphen of a compound", "F2": "banned formula", "F3": "term outside the table", "F4": "colons in series",
    "F5": "developer word", "F6": "numbers, units, signs", "F7": "punctuation dash",
    "F8": "space before a double punctuation", "F9": "English title case", "F10": "straight quotes",
}
PERIMETERS = ("interface", "guide")
TERMS_START = "<!-- termes:debut -->"
TERMS_END = "<!-- termes:fin -->"
VAR = "VAR"

S = r"[   ]+"          # a blank, breaking or not
APOS = "['’]"
W = r"[^\W\d_]"                   # a letter
B = r"(?<![\w'’-])"          # the start of a word
E = r"(?![\w-])"                  # the end of a word
I = re.IGNORECASE


class UsageError(Exception):
    """An error of usage or of file: exit 2."""


# ================================================================================================ extraction
class Unit:
    """A shown text: its file, its text, and the line of each of its pieces (offset in text, line)."""

    def __init__(self, fichier, text, lines):
        self.fichier, self.text, self.lines = fichier, text, lines

    def line_at(self, offset):
        line = self.lines[0][1]
        for start, number in self.lines:
            if start <= offset:
                line = number
        return line


def _collapse(text):
    return re.sub(r"[ \t\r\n]+", " ", text)


_SHOWN_ATTRS = ("title", "aria-label", "aria-description", "aria-roledescription", "aria-placeholder",
                "placeholder", "alt", "label")
_INLINE = {"a", "abbr", "b", "bdi", "bdo", "br", "cite", "code", "em", "i", "kbd", "mark", "q", "s", "samp", "small",
           "span", "strong", "sub", "sup", "time", "u", "var", "wbr"}
_HIDDEN = {"script", "style", "svg", "template"}


class _HtmlTexts(HTMLParser):
    """Text nodes (inline elements joined) and shown attributes of an HTML text."""

    def __init__(self, base_line=1):
        super().__init__(convert_charrefs=True)
        self.base = base_line - 1
        self.out = []           # (text, [(offset, line)])
        self.hidden = 0
        self.buf, self.marks = "", []

    def _line(self):
        return self.getpos()[0] + self.base

    def _flush(self):
        text = self.buf
        lead = len(text) - len(text.lstrip())
        if text.strip():
            marks = [(max(0, o - lead), n) for o, n in self.marks]
            self.out.append((text.strip(), marks))
        self.buf, self.marks = "", []

    def handle_starttag(self, tag, attrs):
        if tag in _HIDDEN:
            self.hidden += 1
            return
        if tag not in _INLINE:
            self._flush()
        if self.hidden:
            return
        attrs = dict(attrs)
        raw = self.get_starttag_text() or ""

        def line_of(name):
            # the line where the value of the attribute starts, in a tag written over several lines
            m = re.search(r"\s" + re.escape(name) + r"\s*=\s*[\"']?", raw, re.IGNORECASE)
            return self._line() + (raw[:m.end()].count("\n") if m else 0)

        for name in _SHOWN_ATTRS:
            value = attrs.get(name)
            if value and value.strip():
                self.out.append((_collapse(value).strip(), [(0, line_of(name))]))
        if tag == "input" and (attrs.get("type") or "").lower() in ("button", "submit", "reset"):
            if (attrs.get("value") or "").strip():
                self.out.append((_collapse(attrs["value"]).strip(), [(0, line_of("value"))]))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in _HIDDEN:
            self.hidden -= 1

    def handle_endtag(self, tag):
        if tag in _HIDDEN:
            self.hidden = max(0, self.hidden - 1)
            return
        if tag not in _INLINE:
            self._flush()

    def handle_data(self, data):
        if self.hidden:
            return
        # one mark per line of the source that holds words, at the first word of that line
        first = self._line()
        for k, row in enumerate(data.split("\n")):
            piece = _collapse((" " if k else "") + row)
            if self.buf.endswith(" ") and piece.startswith(" "):
                piece = piece[1:]
            if not piece:
                continue
            if piece.strip():
                self.marks.append((len(self.buf) + len(piece) - len(piece.lstrip()), first + k))
            self.buf += piece

    def close(self):
        super().close()
        self._flush()


def html_texts(text, base_line=1):
    parser = _HtmlTexts(base_line)
    parser.feed(text)
    parser.close()
    return parser.out


# ------------------------------------------------------------------------------------------------ JavaScript
_REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^")
_REGEX_WORDS = {"return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "yield",
                "await", "instanceof"}
_JS_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def _js_unescape(body):
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c != "\\" or i + 1 >= len(body):
            out.append(c)
            i += 1
            continue
        n = body[i + 1]
        if n == "u" and body[i + 2:i + 3] == "{":
            end = body.find("}", i)
            out.append(chr(int(body[i + 3:end], 16)))
            i = end + 1
        elif n == "u" and re.fullmatch(r"[0-9a-fA-F]{4}", body[i + 2:i + 6] or ""):
            out.append(chr(int(body[i + 2:i + 6], 16)))
            i += 6
        elif n == "x" and re.fullmatch(r"[0-9a-fA-F]{2}", body[i + 2:i + 4] or ""):
            out.append(chr(int(body[i + 2:i + 4], 16)))
            i += 4
        elif n in "\r\n":
            i += 2 + (n == "\r" and body[i + 2:i + 3] == "\n")
        else:
            out.append(_JS_ESCAPES.get(n, n))
            i += 2
    return "".join(out)


# A line break of the source inside a literal's value (template on several lines, chain of literals): it keeps the
# line of each piece, and reads as a blank.
LB = "\x00"


def _template_part(raw):
    return _js_unescape(raw.replace("\r\n", "\n").replace("\n", LB))


class JsLiteral:
    """A string literal of a script: start and end offsets (quotes included), its raw body, its value."""

    def __init__(self, start, end, quote, body, value):
        self.start, self.end, self.quote, self.body, self.value = start, end, quote, body, value


def js_literals(src):
    """Every string literal of a script, comments and regular expressions skipped; a template's ${...} is VAR in its
    value, and the literals of the expression are listed too."""
    found = []
    _scan_js(src, 0, len(src), found, stop_at_brace=False)
    found.sort(key=lambda lit: lit.start)
    return found


def _scan_js(src, i, end, found, stop_at_brace):
    depth = 0
    prev = ""        # the last significant character, or word
    while i < end:
        c = src[i]
        if c in " \t\r\n":
            i += 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = end if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = end if j < 0 else j + 2
            continue
        if c == "/" and (prev == "" or prev in _REGEX_BEFORE or prev in _REGEX_WORDS):
            i += 1
            klass = False
            while i < end and (src[i] != "/" or klass) and src[i] != "\n":
                if src[i] == "\\":
                    i += 1
                elif src[i] == "[":
                    klass = True
                elif src[i] == "]":
                    klass = False
                i += 1
            i += 1
            while i < end and (src[i].isalnum()):
                i += 1
            prev = "regex"
            continue
        if c in "'\"":
            j = i + 1
            while j < end and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            body = src[i + 1:j]
            found.append(JsLiteral(i, j + 1, c, body, _js_unescape(body)))
            i = j + 1
            prev = "lit"
            continue
        if c == "`":
            j, parts = i + 1, []
            raw_start = j
            while j < end and src[j] != "`":
                if src[j] == "\\":
                    j += 2
                elif src.startswith("${", j):
                    parts.append(_template_part(src[raw_start:j]))
                    k = _scan_js(src, j + 2, end, found, stop_at_brace=True)
                    parts.append(VAR + LB * src.count("\n", j, k))
                    j = raw_start = k
                else:
                    j += 1
            parts.append(_template_part(src[raw_start:j]))
            found.append(JsLiteral(i, j + 1, "`", src[i + 1:j], "".join(parts)))
            i = j + 1
            prev = "lit"
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            if stop_at_brace and depth == 0:
                return i + 1
            depth -= 1
        if c.isalnum() or c in "_$":
            j = i
            while j < end and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            prev = src[i:j]
            i = j
            continue
        prev = c
        i += 1
    return i


_ACCENT = re.compile(r"[àâçéèêëîïôûùüÿœæÀÂÇÉÈÊËÎÏÔÛÙÜŸŒÆ«»]")
_FR_WORDS = {"le", "la", "les", "l", "de", "des", "du", "d", "un", "une", "et", "ou", "pour", "avec", "sur", "dans",
             "est", "sont", "pas", "ce", "cette", "ces", "vous", "votre", "vos", "aucun", "aucune", "au", "aux", "en",
             "ne", "n", "plus", "qui", "que", "qu", "son", "sa", "ses", "leur", "par", "page", "pages", "fichier",
             "texte", "puis", "sans", "tout", "tous", "toute", "ici", "cliquez", "choisissez", "saisissez", "ouvrir",
             "fermer", "enregistrer", "nouveau", "nouvelle", "taille", "couleur", "police", "gras", "italique",
             "souligné", "aller", "zoom", "trait", "ligne", "mot", "case", "champ", "image", "annuler", "valider"}
_EN_WORDS = {"the", "is", "are", "of", "to", "and", "with", "for", "not", "this", "that", "be", "was", "from",
             "could", "cannot", "no", "your", "has", "have", "an", "it", "its", "on", "at", "failed", "error",
             "missing", "invalid", "unknown", "must", "should", "will", "by"}
_EN_SINGLE = {"Enter", "Escape", "Tab", "Delete", "Backspace", "Home", "End", "Control", "Shift", "Alt", "Meta",
              "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Helvetica", "Times", "Courier",
              "Arial", "Symbol", "Insert", "Space", "Spacebar", "Dead", "Unidentified", "Process", "Error",
              "TypeError", "Promise", "Object", "Array", "Date", "Math", "JSON", "Number", "String", "Boolean",
              "Infinity", "NaN", "Content", "Type", "Accept", "None", "Off", "Yes", "No", "True", "False", "Win",
              "Mac", "Linux", "Windows", "Root", "Catalog", "Page", "Pages", "Annot", "Widget", "Link", "Text",
              "Btn", "Tx", "Ch", "Sig", "Courier-Bold", "Bold", "Italic"}
_SELECTOR_CALL = re.compile(
    r"(?:querySelector(?:All)?|closest|matches|getElementById|getElementsByClassName|getElementsByTagName|"
    r"getAttribute|setAttribute|removeAttribute|hasAttribute|toggleAttribute|addEventListener|removeEventListener|"
    r"dispatchEvent|CustomEvent|Event|createElement|createElementNS|add|remove|toggle|contains|api|fetch|"
    r"startsWith|endsWith|includes|indexOf|split|join|replace|getPropertyValue|setProperty|setItem|getItem|"
    r"removeItem|postMessage|has|get|set|delete|Symbol|require|import|Error|RangeError|TypeError|plural)"
    r"\(\s*$")


_PROSE = re.compile(r"[A-ZÀ-ÝŒ](?:[^\W_]|[   ,'’()+.?!:;…-])*")   # capital first, then letters, digits, blanks, signs


def is_shown_french(value):
    """True when a literal reads as French text shown to the human, not as code nor as English."""
    text = value.replace(VAR, " ").strip()
    if not re.search(r"[^\W\d_]{2}", text):
        return False
    if re.match(r"^(?:/|\.{0,2}/|https?:|data:|#[\w-]+$|[.#]?[\w-]+\[|\[[\w-]+)", text):
        return False
    # a semicolon of code sticks to what it ends; the French one has a blank before it
    if re.search(r"[{}]|(?<![   ]);|=>|\$\(|\w\(\)|==", text) and not _ACCENT.search(text):
        return False
    if re.search(r"[\w\])*]\s*\{[^{}]*:[^{}]*\}|/\*|\*/", text):
        return False  # a style sheet, whatever its comments say
    words = re.findall(r"[^\W\d_]+", text.lower())
    if _ACCENT.search(text):
        if " " not in text and re.search(r"[_/=#]|^[\w-]+-[\w-]+$", text):
            return False
        return True
    fr = sum(1 for w in words if w in _FR_WORDS)
    en = sum(1 for w in words if w in _EN_WORDS)
    if len(words) >= 2 and " " in text:
        if fr > en and fr > 0:
            return True
        # a sentence without accent nor small word of the list ("Outil Cocher", "Raccourcis clavier"): read when it
        # opens on a capital, holds no English word, and is written as prose (letters, blanks, French punctuation)
        return en == 0 and bool(_PROSE.fullmatch(text)) and not all(w.capitalize() in _EN_SINGLE for w in words)
    # one word, alone or before its punctuation ("Continuer ?")
    word = re.sub(r"[   ]*[?!:.…]+$", "", text)
    if re.fullmatch(r"[A-Z][a-z]{2,}", word) and word not in _EN_SINGLE:
        return True
    return False


_JOIN = re.compile(r"\s*\+\s*(?:[\w.$]+(?:\([^()\"'`;{}]*\))?(?:\.[\w$]+(?:\([^()\"'`;{}]*\))?)*\s*\+\s*)?")


def js_chains(src):
    """The literals of a script, those joined by + (directly, or around one simple expression, which becomes VAR)
    merged into one: "Le fichier " + name + " existe." reads "Le fichier VAR existe."."""
    chains = []
    for lit in js_literals(src):
        if chains and lit.start < chains[-1].end:
            continue  # a literal inside a template expression of a chain already listed
        if chains:
            last = chains[-1]
            between = src[last.end:lit.start]
            if "+" in between and _JOIN.fullmatch(between):
                middle = (VAR if re.search(r"[\w$]", between) else "") + LB * between.count("\n")
                chains[-1] = JsLiteral(last.start, lit.end, last.quote, last.body, last.value + middle + lit.value)
                continue
        chains.append(lit)
    return chains


def _prev_char(src, start):
    j = start - 1
    while j >= 0 and src[j] in " \t\r\n":
        j -= 1
    return src[j] if j >= 0 else ""


def _next_char(src, end):
    j = end
    while j < len(src) and src[j] in " \t\r\n":
        j += 1
    return src[j] if j < len(src) else ""


def _in_console(src, start):
    line_start = src.rfind("\n", 0, start) + 1
    before = src[line_start:start]
    m = None
    for m in re.finditer(r"console\.\w+\(", before):
        pass
    if not m:
        return False
    rest = before[m.end():]
    return rest.count("(") >= rest.count(")")


def js_texts(src):
    """The shown French texts of a script: (text, [(offset, line)])."""
    out = []
    line_starts = [0] + [m.end() for m in re.finditer("\n", src)]

    def line_of(offset):
        lo, hi = 0, len(line_starts)
        while lo + 1 < hi:
            mid = (lo + hi) // 2
            if line_starts[mid] <= offset:
                lo = mid
            else:
                hi = mid
        return lo + 1

    for lit in js_chains(src):
        value = lit.value
        if not value.strip():
            continue
        line = line_of(lit.start)
        before = src[max(0, lit.start - 200):lit.start]
        if _SELECTOR_CALL.search(before):
            continue
        if _next_char(src, lit.end) == ":" and _prev_char(src, lit.start) in ("{", ","):
            continue
        if _in_console(src, lit.start):
            continue
        inside_tag = re.match(r"^[^<>]*(?:=|\")[^<>]*>", value)
        if inside_tag:
            line += value[:inside_tag.end()].count(LB)
            value = value[inside_tag.end():]  # the literal starts inside a tag: its attributes are code
        if "<" in value and re.search(r"<[a-zA-Z/][^<>]*>", value):
            for text, marks in html_texts(value.replace("\n", " ").replace(LB, "\n"), line):
                if is_shown_french(text):
                    out.append((text, marks))
            continue
        if not is_shown_french(value.replace(LB, " ")):
            continue
        # one row per line of the source, each row keeping its line; a blank run collapses to one space
        n, marks, text = line, [], ""
        for k, row in enumerate(value.split(LB)):
            if k:
                n += 1
            row = re.sub(r"[ \t\r\n]+", " ", row) if lit.quote == "`" or k else row
            if not row.strip():
                continue
            if not text:
                row = row.lstrip()
            elif text.endswith(" ") and row.startswith(" "):
                row = row[1:]
            marks.append((len(text), n))
            text += row
        text = text.rstrip()
        if text.strip():
            out.append((text, marks or [(0, line)]))
    return out


# ------------------------------------------------------------------------------------------------ Markdown
_INLINE_CODE = re.compile(r"``.+?``|`[^`\n]+`")
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")


def _md_clean(text):
    text = _INLINE_CODE.sub(VAR, text)
    text = _LINK.sub(lambda m: m.group(1), text)
    text = re.sub(r"\*\*|__|(?<!\w)\*(?!\s)|(?<!\s)\*(?!\w)", "", text)
    text = re.sub(r"<!--.*?-->", "", text)
    text = re.sub(r"<[^<>]+>", " ", text)
    return html.unescape(text)


def md_texts(src):
    """The prose of a Markdown text: (text, [(offset, line)]), one unit per paragraph, list item, heading or cell."""
    out = []
    lines = src.split("\n")
    fence = None
    comment = False
    current, marks = "", []

    def flush():
        nonlocal current, marks
        if current.strip():
            out.append((current.strip(), marks))
        current, marks = "", []

    for number, raw in enumerate(lines, 1):
        line = raw.rstrip("\r")
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = None
            continue
        m = re.match(r"^\s*(```+|~~~+)", line)
        if m:
            flush()
            fence = m.group(1)[:3]
            continue
        if comment:
            if "-->" in line:
                comment = False
            continue
        if stripped.startswith("<!--") and "-->" not in stripped:
            flush()
            comment = True
            continue
        if not stripped:
            flush()
            continue
        if stripped.startswith("|"):
            flush()
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
                continue
            for cell in cells:
                text = _md_clean(cell).strip()
                if text:
                    out.append((text, [(0, number)]))
            continue
        heading = re.match(r"^#{1,6}\s+(.*)$", stripped)
        item = re.match(r"^(?:[*+-]|\d+[.)])\s+(.*)$", stripped)
        if heading:
            flush()
            out.append((_md_clean(heading.group(1)).strip(), [(0, number)]))
            continue
        if item:
            flush()
            stripped = item.group(1)
        stripped = re.sub(r"^>\s?", "", stripped)
        piece = _md_clean(stripped).strip()
        if not piece:
            continue
        if current:
            current += " "
        marks.append((len(current), number))
        current += piece
    flush()
    return out


def read_text(path):
    try:
        return path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise UsageError("unreadable file: %s (%s)" % (path, exc))
    except UnicodeDecodeError as exc:
        raise UsageError("unreadable file, not UTF-8: %s (%s)" % (path, exc))


def perimeter_files(racine, perimetre):
    racine = Path(racine)
    if perimetre == "interface":
        static = racine / "app" / "static"
        return sorted(static.glob("*.html")) + sorted(static.glob("*.js"))
    guide = racine / "docs" / "guide.md"
    return [guide] if guide.is_file() else []


def collect(racine, perimetre):
    """The shown units of a perimeter."""
    units = []
    for path in perimeter_files(racine, perimetre):
        rel = path.relative_to(Path(racine)).as_posix()
        src = read_text(path)
        if path.suffix == ".js":
            pieces = js_texts(src)
        elif path.suffix == ".md":
            pieces = md_texts(src)
        else:
            pieces = html_texts(src)
        units.extend(Unit(rel, text, marks) for text, marks in pieces)
    return units


# ================================================================================================ families
def _words(*items):
    return "(?:" + "|".join(items) + ")"


# ------------------------------------------------------------------------------------------------ F1
_PRONOUN = _words("moi", "toi", "lui", "elle", "nous", "vous", "eux", "elles", "soi")
_COMPOUNDS = [
    ("F1.compose", r"ci" + S + _words("dessous", "dessus", "apr[eè]s", "contre", "joint", "jointe", "joints",
                                       "jointes", "inclus", "incluse", "dedans")),
    ("F1.compose", r"(?:au|par|l[aà])" + S + r"(?:del[aà]|dessus|dessous)"),
    ("F1.compose", r"l[aà]" + S + r"(?:bas|haut|dedans)"),
    ("F1.compose", r"c" + APOS + r"est" + S + r"[aà]" + S + r"dire"),
    ("F1.compose", r"vis" + S + r"[aà]" + S + r"vis"),
    ("F1.compose", r"(?:celui|celle|ceux|celles)" + S + r"(?:ci|l[aà])"),
    ("F1.compose", _PRONOUN + S + r"m[eê]mes?"),
    ("F1.compose", r"quelques" + S + r"(?:uns|unes)"),
    ("F1.compose", r"copier" + S + r"coll[eé]r?"),
    ("F1.compose", r"glisser" + S + r"d[ée]poser"),
    ("F1.compose", r"(?:entre" + S + r"temps|apr[eè]s" + S + r"midi|week" + S + r"ends?|pop" + S + r"ups?)"),
    ("F1.compose", r"(?:ce|cet|cette|ces)" + S + r"(?!(?:qui|que|qu|dont|sera|serait|est|sont|n|ne)(?![\w-]))"
     + W + r"+" + S + "là"),
    ("F1.compose", r"(?:dix|vingt|trente|quarante|cinquante|soixante)" + S
     + _words("deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf")),
    ("F1.compose", r"(?:qu|n)" + APOS + r"est" + S + r"ce"),
    ("F1.compose", W + r"*[aeu]" + S + r"t" + S + r"(?:il|elle|on)"),
    ("F1.compose", r"(?:faut|peut|doit|vaut|suffit)" + S + r"(?:il|on)(?=" + S + r"|[ ?]|$)"),
]
_COMPOUND_RE = [(motif, re.compile(B + "(?:" + pattern + ")" + E, I)) for motif, pattern in _COMPOUNDS]
_OBJECT = _words("le", "la", "les", "lui", "leur", "nous", "vous", "en", "y", "moi", "toi")
_NOT_VERBS = {"chez", "assez", "nez", "rez"}
_AFTER_PRONOUN = _words("dans", "de", "d" + APOS, "des", "du", "avec", "pour", "au", "aux", "[aà]", "avant",
                        "apr[eè]s", "sur", "depuis", "par", "puis", "maintenant", "ici", "l[aà]", "sous", "vers",
                        "encore", "aussi", "entre", "sans", "comme", "si", "quand")
_IMPERATIVE = re.compile(
    B + r"(?P<verbe>" + W + r"+ez|dites|faites)" + S + r"(?P<pronom>" + _OBJECT + r")"
    r"(?:(?=[   ]*(?:[.,;:!?)…»]|$))|" + S + _OBJECT + r"(?![\w-])"
    r"|(?=" + S + _AFTER_PRONOUN + E + r"))", I)
_SUBJECT_BEFORE = re.compile(
    r"(?:^|[\s(])(?:vous|ne|n" + APOS + r"|je|j" + APOS + r"|il|elle|on|nous|qui|que|qu" + APOS + r"|si)"
    r"(?:[   ]*(?:le|la|les|l" + APOS + r"|lui|leur|en|y|me|m" + APOS + r"|te|se|s" + APOS
    + r"|nous|vous)(?![\w-]))*[   ]*$", I)
_PEUT_ETRE = re.compile(B + r"peut" + S + r"[eê]tre" + E, I)
_PEUT_ETRE_BEFORE = re.compile(r"(?:^|[.!?:]|" + B + r"(?:est|sont|a|ont|[ée]tait|sera|serait|avait|aura))"
                               r"[   ]*$", I)
_PEUT_ETRE_AFTER = re.compile(r"^(?:[   ]*(?:[,;:.!?)]|$)|" + S + r"qu(?:e|" + APOS + r"))", I)


def famille_f1(text):
    found = []
    for motif, pattern in _COMPOUND_RE:
        found += [(motif, m.start(), m.group(0)) for m in pattern.finditer(text)]
    for m in _IMPERATIVE.finditer(text):
        if m.group("verbe").lower() in _NOT_VERBS or _SUBJECT_BEFORE.search(text[:m.start()]):
            continue
        found.append(("F1.imperatif", m.start(), m.group(0).strip()))
    for m in _PEUT_ETRE.finditer(text):
        if _PEUT_ETRE_BEFORE.search(text[:m.start()]) or _PEUT_ETRE_AFTER.match(text[m.end():]):
            found.append(("F1.peut_etre", m.start(), m.group(0)))
    return found


# ------------------------------------------------------------------------------------------------ F2
_F2 = [
    ("F2.rien_fait", B + r"rien" + S + r"n" + APOS + r"(?:y" + S + r")?a(?:" + S + r"[ée]t[ée])?" + S
     + W + r"+(?:[ée]e?s?|i|is|it|u|us|t)" + E),   # the closing formula, in the past: "rien n'a (été) <participle>"
    ("F2.veuillez", B + r"veuillez" + E),
    ("F2.formule", B + _words(r"n" + APOS + r"h[ée]sitez" + S + r"pas", r"pour" + S + r"information",
                               r"il" + S + r"convient" + S + r"d(?:e|" + APOS + r")",
                               r"afin" + S + r"de" + S + r"pouvoir", r"tout" + S + r"seul", r"veuillez" + S + r"noter")
     + E),
    ("F2.avec_succes", B + r"avec" + S + r"succ[eè]s" + E),
    ("F2.erreur_vague", B + r"une" + S + r"erreur" + S + r"(?:inattendue" + S + r"|inconnue" + S + r")?"
     r"(?:est" + S + r"survenue|s" + APOS + r"est" + S + r"produite)" + E),
    ("F2.etes_vous_sur", B + r"[êe]tes(?:-|" + S + r")vous" + S + r"s[ûu]re?s?" + E),
]
_F2_RE = [(motif, re.compile(pattern, I)) for motif, pattern in _F2]


def famille_f2(text):
    return [(motif, m.start(), m.group(0)) for motif, pattern in _F2_RE for m in pattern.finditer(text)]


# ------------------------------------------------------------------------------------------------ F3
def _form_pattern(form):
    parts = [re.escape(p) for p in form.split()]
    return re.compile(B + S.join(parts) + E, I)


def famille_f3(text, termes=()):
    found = []
    for term in termes:
        masked = []
        for exception in term["exceptions"]:
            masked += [m.span() for m in _form_pattern(exception).finditer(text)]
        for form in term["variantes"]:
            for m in _form_pattern(form).finditer(text):
                if any(a <= m.start() and m.end() <= b for a, b in masked):
                    continue
                found.append(("F3." + term["terme"], m.start(), m.group(0)))
    return found


def read_terms(path):
    """The rows of the table of terms of the charter: {"notion", "terme", "variantes", "exceptions"}."""
    path = Path(path)
    if not path.is_file():
        raise UsageError("charter not found: %s (give --charte FILE, or --sans-termes to skip F3)" % path)
    text = read_text(path)
    start, end = text.find(TERMS_START), text.find(TERMS_END)
    if start < 0 or end < start:
        raise UsageError("charter without a table between %s and %s: %s" % (TERMS_START, TERMS_END, path))
    rows = [l.strip() for l in text[start + len(TERMS_START):end].splitlines() if l.strip().startswith("|")]

    def cells(line):
        return [c.strip() for c in line.strip().strip("|").split("|")]

    if not rows:
        raise UsageError("empty table of terms: %s" % path)
    header = [h.lower() for h in cells(rows[0])]
    if "terme proposé" not in header or "variantes" not in header:
        raise UsageError("table of terms: columns \"Terme proposé\" and \"Variantes\" required: %s" % path)
    i_term, i_var = header.index("terme proposé"), header.index("variantes")
    i_exc = header.index("exceptions") if "exceptions" in header else None
    i_notion = header.index("notion") if "notion" in header else None

    def forms(cell):
        items = [x.strip() for x in cell.split(";") if x.strip()]
        return [] if len(items) == 1 and items[0].lower() in ("aucun", "aucune") else items

    terms = []
    for line in rows[1:]:
        row = cells(line)
        if all(re.fullmatch(r":?-+:?", c) for c in row if c):
            continue
        row += [""] * (len(header) - len(row))
        terms.append({"notion": row[i_notion] if i_notion is not None else "", "terme": row[i_term],
                      "variantes": forms(row[i_var]), "exceptions": forms(row[i_exc]) if i_exc is not None else []})
    return terms


# ------------------------------------------------------------------------------------------------ F4
_SENTENCE_END = re.compile(r"(?<=[.!?])(?=\s|$)")
# A counted colon closes words: after a letter, a digit, ")" or "»", then a blank or the end; never a time (13:30),
# an address (://), nor a colon cited among signs ("les caractères < > : |").
_COLON = re.compile(r"(?<=[\w)»])[   ]?:(?=[\s  ]|$)")


def famille_f4(text):
    found, offset = [], 0
    for sentence in _SENTENCE_END.split(text):
        if len(_COLON.findall(sentence)) >= 2:
            lead = len(sentence) - len(sentence.lstrip())
            found.append(("F4.deux_points", offset + lead, sentence.strip()))
        offset += len(sentence)
    return found


# ------------------------------------------------------------------------------------------------ F5
_F5 = [
    ("F5.mot_dev", B + _words(r"moteur", r"serveur", r"requ[eê]tes?", r"API", r"JSON", r"backend", r"frontend",
                               r"timeout", r"xref", r"payload", r"bug", r"crash", r"plant[ée]", r"exception",
                               r"pywebview", r"PyMuPDF", r"MuPDF", r"Python", r"script", r"HTTP", r"param[eè]tres?",
                               r"objet", r"flux", r"index", r"null", r"undefined", r"true", r"false", r"geste")
     + E),
    ("F5.invalide", B + r"(?:valeur|saisie|donn[ée]e|entr[ée]e|chemin|format|nombre)s?" + S + r"invalides?" + E),
    ("F5.pronominale", B + r"(?:se|s" + APOS + r")" + r"[   ]*"
     + _words(r"calcule", r"lit", r"mesure", r"r[èe]gle", r"change", r"choisit", r"saisit", r"coche", r"pose",
              r"retire", r"dessine")
     + E),
]
_F5_RE = [(motif, re.compile(pattern, I if motif != "F5.mot_dev" else 0)) for motif, pattern in _F5]
_F5_DEV_CI = re.compile(B + _words(r"moteur", r"serveur", r"requ[eê]tes?", r"backend", r"frontend", r"timeout",
                                   r"payload", r"bug", r"crash", r"plant[ée]", r"geste") + E, I)
_F5_DEV_CASE = re.compile(B + _words(r"API", r"JSON", r"xref", r"HTTP", r"null", r"undefined", r"NaN") + E)
# "geste" is the word of the mechanics ("refaites ce geste"), never in the idiom "d'un geste".
_F5_IDIOM = re.compile(r"d" + APOS + r"un" + S + r"geste" + E, I)


def famille_f5(text):
    idioms = [m.span() for m in _F5_IDIOM.finditer(text)]
    found = [("F5.mot_dev", m.start(), m.group(0)) for m in _F5_DEV_CI.finditer(text)
             if not any(a <= m.start() < b for a, b in idioms)]
    found += [("F5.mot_dev", m.start(), m.group(0)) for m in _F5_DEV_CASE.finditer(text)]
    for motif, pattern in _F5_RE[1:]:
        found += [(motif, m.start(), m.group(0)) for m in pattern.finditer(text)]
    return found


# ------------------------------------------------------------------------------------------------ F6
_F6 = [
    ("F6.symbole", r"[~×→←⇒⇐↔]|(?<=\s)(?:->|=>|<-)(?=\s)"),
    ("F6.unite_anglaise", r"(?<=\d)[   ]?(?:KB|MB|GB|kB)\b|\b(?:\d+(?:st|nd|rd|th))\b"),
    ("F6.pourcent_colle", r"(?<=\d)%"),
    ("F6.trois_points", r"(?<!\.)\.\.\.(?!\.)"),
]
_F6_RE = [(motif, re.compile(pattern)) for motif, pattern in _F6]


def famille_f6(text):
    return [(motif, m.start(), m.group(0)) for motif, pattern in _F6_RE for m in pattern.finditer(text)]


# ------------------------------------------------------------------------------------------------ F7
_DASH = re.compile(r"[‒–—―]|(?<=[\w)»,.] )-(?= [\w(«])|(?<=\w )--(?= \w)")


def famille_f7(text):
    return [("F7.tiret", m.start(), text[max(0, m.start() - 12):m.end() + 12].strip()) for m in _DASH.finditer(text)]


# ------------------------------------------------------------------------------------------------ F8
# Before ":" ";" "?" "!" and "%", French typography wants a no-break space. "sans_espace": none at all ("Erreur:"),
# never a time (13:30), an address (://), a key name (Ctrl+?) nor "?!" ; "espace_simple": a breaking space.
_F8_NONE = re.compile(r"(?<=[^\W\d_»)])(?:[:;](?=[\s  ]|$)|[?!](?=[\s  »]|$))")
_F8_SPACE = re.compile(r"(?<=\S) (?:[:;?!](?=[\s  »]|$)|%(?![\w]))")


def famille_f8(text):
    found = [("F8.sans_espace", m.start(), text[max(0, m.start() - 15):m.end()].strip())
             for m in _F8_NONE.finditer(text)]
    found += [("F8.espace_simple", m.start(), text[max(0, m.start() - 15):m.end()].strip())
              for m in _F8_SPACE.finditer(text)]
    return found


# ------------------------------------------------------------------------------------------------ F9
# A label in English title case: a word after the first starts with a capital, inside a short text (a label, not a
# sentence), and is neither an acronym, a proper noun of the application nor a key name.
_PROPER = {"PDF", "PDFs", "Éditeur", "Windows", "Word", "Excel", "Mac", "macOS", "Explorateur", "Ctrl", "Maj", "Alt",
           "Entrée", "Échap", "Tab", "Suppr", "Retour", "Espace", "Début", "Fin", "Haut", "Bas", "OCR", "A4", "A3",
           "A5", "Letter", "Legal", "Helvetica", "Times", "Courier", "Arial", "Inno", "Setup", "PowerShell", "NAS",
           "Python", "Unicode", "Tesseract", "Google", "Microsoft", "Edge", "Chrome", "Adobe", "Acrobat", "Reader",
           "Outlook", "Office", "LibreOffice", "VAR", "Smart", "App", "Control", "Ouvrir", "Enregistrer", "Fermer",
           "Graphite", "Papier", "Bleu", "Cobalt", "Glacier", "Indigo", "Lin", "Nuit", "Noir", "Brume", "Options",
           "Pages", "Signets", "Moi", "Contrôle", "Shift", "Page", "Home", "End", "Insert", "Delete",
           "Inser", "Pg", "PgUp", "PgDn", "Préc", "Suiv", "JPEG", "PNG", "TIFF", "Word", "DOCX", "Paris", "Arial",
           "Calibri", "Cambria", "Verdana", "Georgia", "Tahoma", "Segoe", "UI", "Symbol", "ZapfDingbats", "Noto",
           "Sans", "Serif", "Mono", "Roboto", "Liberation"}
_F9_WORD = re.compile(r"(?<=[   '’(])([A-ZÀ-Ý][a-zà-ÿ]+)(?![\w.])")


def famille_f9(text):
    words = text.split()
    if not words or not re.match(r"[A-ZÀ-Ý]", words[0]) or len(words) < 2 or len(words) > 6 or re.search(r"[.!?:;]\s", text) or text.rstrip().endswith((".", "?", "!")):
        return []
    if any(re.match(r"[a-zà-ÿ]", w) for w in re.findall(r"[^\W\d_]+", mask_quotes(text))[1:]):
        return []  # a word in lower case: a sentence case label ("Mode 0 pour Automatique"), not title case
    found = []
    for m in _F9_WORD.finditer(text):
        word = m.group(1)
        if word in _PROPER:
            continue
        before = text[:m.start()].rstrip()
        if not before or before[-1] in "«\"(":
            continue
        found.append(("F9.casse_titre", m.start(), text.strip()))
        break
    return found


# ------------------------------------------------------------------------------------------------ F10
_F10 = re.compile(r"(?<![\w=])\"([^\"\n]{1,60})\"(?![\w=])")


def famille_f10(text):
    found = []
    for m in _F10.finditer(text):
        inner = m.group(1)
        if re.search(r"[^\W\d_]{2}", inner):
            found.append(("F10.guillemets_droits", m.start(), m.group(0)))
    return found


DETECTORS = {"F1": famille_f1, "F2": famille_f2, "F4": famille_f4, "F5": famille_f5, "F6": famille_f6,
             "F7": famille_f7, "F8": famille_f8, "F9": famille_f9, "F10": famille_f10}


_QUOTED = re.compile("«[^«»]*»")
# A citation between French quotes is a label or a message of the screen: its fault lives where it is shown, so these
# families do not read inside it.
_MASKED_FAMILIES = {"F2", "F3", "F4", "F5", "F6", "F9"}


def mask_quotes(text):
    return _QUOTED.sub(lambda m: "«" + " " * (len(m.group(0)) - 2) + "»", text)


def detect(text, termes=None, familles=FAMILIES):
    """Every finding of a text: a list of (famille, motif, offset, extrait)."""
    found = []
    masked = mask_quotes(text)
    for family in familles:
        read = masked if family in _MASKED_FAMILIES else text
        if family == "F3":
            if termes is not None:
                hits = famille_f3(read, termes)
            else:
                continue
        else:
            hits = DETECTORS[family](read)
        found += [(family, motif, offset, extract) for motif, offset, extract in hits]
    return found


def survey(racine, perimetres, termes, familles=FAMILIES):
    """The findings and the count of texts read of each perimeter."""
    constats, lus = [], {}
    for perimetre in perimetres:
        units = collect(racine, perimetre)
        lus[perimetre] = len(units)
        for unit in units:
            for family, motif, offset, extract in detect(unit.text, termes, familles):
                constats.append({"perimetre": perimetre, "famille": family, "motif": motif, "fichier": unit.fichier,
                                 "ligne": unit.line_at(offset), "extrait": extract, "texte": unit.text})
    # sorted by family, then by file, then by line (point 6 of the recipe); the sort is stable within a line
    constats.sort(key=lambda c: (FAMILIES.index(c["famille"]), PERIMETERS.index(c["perimetre"]), c["fichier"],
                                 c["ligne"]))
    return constats, lus


def term_uses(racine, perimetres, termes):
    """Per notion of the table, the uses of the proposed term and of each variant: {form: [count, example]}."""
    units = [u for p in perimetres for u in collect(racine, p)]
    out = []
    for term in termes:
        row = {"notion": term["notion"], "terme": term["terme"], "formes": {}}
        for form in [term["terme"]] + term["variantes"]:
            pattern = _form_pattern(form)
            count, example = 0, None
            for unit in units:
                hits = len(pattern.findall(unit.text))
                if hits and example is None:
                    example = "%s:%d : %s" % (unit.fichier, unit.line_at(pattern.search(unit.text).start()),
                                              unit.text[:140])
                count += hits
            row["formes"][form] = {"emplois": count, "exemple": example}
        out.append(row)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description="Survey of the tics of the French text shown by the PDF editor: the interface and the guide.")
    parser.add_argument("--perimetre", choices=("interface", "guide", "tous"), default="tous",
                        help="what to read: the interface, the guide, or both (default)")
    parser.add_argument("--racine", default=str(Path(__file__).resolve().parent.parent),
                        help="root of the repository (default: the one of this tool)")
    parser.add_argument("--famille", action="append", choices=FAMILIES, help="read only this family (repeatable)")
    parser.add_argument("--charte", help="charter holding the table of terms")
    parser.add_argument("--sans-termes", action="store_true", help="skip F3, the table of terms")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--motifs", action="store_true", help="hits per motif and per perimeter, with examples")
    parser.add_argument("--exemples", type=int, default=10, help="examples per motif and perimeter (default 10)")
    parser.add_argument("--termes", action="store_true", help="uses of each term of the table and of its variants")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    try:
        racine = Path(args.racine)
        if not racine.is_dir():
            raise UsageError("root not found: %s" % racine)
        termes = None
        if not args.sans_termes:
            termes = read_terms(args.charte or racine / "docs" / "charte-redaction.md")
        perimetres = PERIMETERS if args.perimetre == "tous" else (args.perimetre,)
        if args.termes:
            if termes is None:
                raise UsageError("--termes needs the table of terms: drop --sans-termes")
            uses = term_uses(racine, perimetres, termes)
            if args.json:
                print(json.dumps(uses, ensure_ascii=False, indent=1))
            else:
                for row in uses:
                    print("%s : %s" % (row["notion"], row["terme"]))
                    for form, data in row["formes"].items():
                        print("  %-28s %5d  %s" % (form, data["emplois"], data["exemple"] or ""))
            return 0
        familles = tuple(args.famille) if args.famille else FAMILIES
        constats, lus = survey(racine, perimetres, termes, familles)
    except UsageError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    if args.motifs:
        motifs = {}
        for c in constats:
            entry = motifs.setdefault(c["motif"], {"famille": c["famille"], "interface": 0, "guide": 0,
                                                   "exemples": []})
            entry[c["perimetre"]] += 1
            if sum(1 for x in entry["exemples"] if x.startswith(c["fichier"].split("/")[0])) < args.exemples:
                entry["exemples"].append("%s:%d | %s | %s" % (c["fichier"], c["ligne"], c["extrait"], c["texte"][:200]))
        if args.json:
            print(json.dumps({"textes_lus": lus, "motifs": motifs}, ensure_ascii=False, indent=1))
        else:
            for motif in sorted(motifs, key=lambda m: (FAMILIES.index(motifs[m]["famille"]), m)):
                entry = motifs[motif]
                print("%s\tinterface %d\tguide %d" % (motif, entry["interface"], entry["guide"]))
                for example in entry["exemples"]:
                    print("    " + example)
    elif args.json:
        print(json.dumps({"perimetre": args.perimetre, "textes_lus": lus, "constats": constats}, ensure_ascii=False,
                         indent=1))
    else:
        for c in constats:
            print("%s\t%s\t%s:%d\t%s" % (c["famille"], c["motif"], c["fichier"], c["ligne"], c["extrait"]))
        totals, per_file = {}, {}
        for c in constats:
            totals[c["famille"]] = totals.get(c["famille"], 0) + 1
            per_file.setdefault(c["famille"], {}).setdefault(c["fichier"], 0)
            per_file[c["famille"]][c["fichier"]] += 1
        print("texts read: " + ", ".join("%s %d" % (p, n) for p, n in lus.items()))
        for family in FAMILIES:
            if family in totals:
                print("total %s (%s): %d" % (family, FAMILY_NAMES[family], totals[family]))
                for fichier, count in per_file[family].items():
                    print("  %s: %d" % (fichier, count))
        print("total: %d finding%s" % (len(constats), "s" if len(constats) != 1 else ""))
    return 1 if constats else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
