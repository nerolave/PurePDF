"""Rewrite shown French sentences of the PDF editor everywhere they live (step 60).

    python tools/reecrire_textes.py TABLE --racine D [--a-sec]

TABLE is a JSON list of entries {"ancienne": "...", "nouvelle": "...", "fichier": "app/static/x.js"?}; other keys
("ou", "famille", "raison") are read by people, not by the tool. A sentence is written as in its source: the raw
text between the quotes of a JavaScript literal (escapes as written, "${x}" kept), the text of an HTML node or
attribute (entities as written), or the prose of the guide.

Targets, under --racine: app/static/*.html, app/static/*.js and docs/guide.md (the sources), then tests/**/*.py
(the tests that cite a sentence). "fichier" restricts the sources to that one file, for a sentence that lives in
several places with different meanings; a test that cites it is then changed only when no other source holds it.

An occurrence is replaced only when it is bounded:
  * in a script: the whole body of a string literal, or a whole text node or attribute value of the markup a
    literal holds;
  * in an HTML file: a whole text node (blanks around it aside) or a whole attribute value;
  * in the guide: whole sentences of the prose (starting a line, an item, a cell, or after the end of a sentence;
    ending the sentence), never inside a fenced code block; a line break inside the old sentence is matched as a
    blank, and the new sentence is written on one line;
  * in a test: the whole body of a Python string literal that is not a regular expression.
Any other occurrence (a piece of a longer sentence, a citation in a regular expression, the sentence under another
escaped form) is listed as ambiguous, with its file and line, and never replaced. So is a literal of a test that cites
a piece of the old sentence (two words or more) that the new one no longer holds: that test would fall after the run.
The tests of the writing tools (a file that names style_fr.py or reecrire_textes.py, or carries the comment
"# reecrire_textes: samples") hold samples, not citations: their sentences are listed, never changed.

The whole table is refused, nothing written, when a new sentence loses a marker of the old one (${...}, {x}, %s,
%(x)s), a tag, an HTML entity or an escape (\\n, \\u00a0, \\'), or when an old sentence has no bounded occurrence in
the sources, or when two entries change the same text. Every entry reads the files as they are before the table: the
new sentence of an entry is never rewritten by another one. --a-sec writes nothing and says what would change.

Files are read and written as bytes, decoded as UTF-8: the line ending of each file (CRLF or LF) and a BOM are
kept; a file is written to a temporary file of its folder, then put in place of the old one. Every file to change is
checked writable before the first write (else the table is refused, nothing written), and when a write fails anyway
the files already replaced get their old bytes back: the page and its tests never end up out of step.
Exit code: 0 when every entry is applied (ambiguous citations listed), 1 when the table is refused, 2 on an
unreadable table or a wrong option. Standard library only.
"""
import argparse
import collections
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import style_fr  # noqa: E402

BOM = b"\xef\xbb\xbf"
MARKERS = re.compile(
    r"\$\{[^{}]*\}"                       # a template expression
    r"|%\([^)]*\)[-#0 +]*\d*(?:\.\d+)?[sdifr]|%[-#0 +]*\d*(?:\.\d+)?[sdifr]"   # %(x)s, %s
    r"|\{[\w.]*\}"                       # {x}
    r"|</?[a-zA-Z][^<>]*>"               # a tag
    r"|&(?:[a-zA-Z]+|#\d+|#x[0-9a-fA-F]+);"   # an entity
    r"|\\u\{[0-9a-fA-F]+\}|\\u[0-9a-fA-F]{4}|\\x[0-9a-fA-F]{2}|\\.")       # an escape


class TableError(Exception):
    """The table cannot be read: exit 2."""


def markers(text):
    return collections.Counter(MARKERS.findall(text))


def lost_markers(old, new):
    """The markers of the old sentence missing from the new one, each as often as it is missing."""
    missing = markers(old) - markers(new)
    return sorted(missing.elements())


def read_table(path):
    try:
        data = json.loads(Path(path).read_bytes().decode("utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise TableError("unreadable table: %s (%s)" % (path, exc))
    if isinstance(data, dict) and isinstance(data.get("phrases"), list):
        data = data["phrases"]
    if not isinstance(data, list):
        raise TableError("table: a list of entries is expected: %s" % path)
    entries = []
    for n, entry in enumerate(data, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("ancienne"), str) \
                or not isinstance(entry.get("nouvelle"), str) or not entry["ancienne"]:
            raise TableError("table: entry %d must carry \"ancienne\" and \"nouvelle\", two strings" % n)
        fichier = entry.get("fichier")
        if fichier is not None and not isinstance(fichier, str):
            raise TableError("table: the \"fichier\" of entry %d must be a string" % n)
        entries.append({"n": n, "ancienne": entry["ancienne"], "nouvelle": entry["nouvelle"],
                        "fichier": fichier.replace("\\", "/") if fichier else None})
    return entries


# ------------------------------------------------------------------------------------------------ files
class Text:
    """A file read as bytes: its text (line endings as they are), its BOM, and whether it changed."""

    def __init__(self, root, path):
        self.path = path
        self.rel = path.relative_to(root).as_posix()
        self.raw = path.read_bytes()
        self.bom = self.raw.startswith(BOM)
        self.text = self.raw[len(BOM):].decode("utf-8") if self.bom else self.raw.decode("utf-8")
        self.original = self.text

    def line(self, offset):
        return self.text.count("\n", 0, offset) + 1

    def data(self):
        return (BOM if self.bom else b"") + self.text.encode("utf-8")


def _unwritable(files):
    """The files that cannot be replaced: read only, or a folder where no temporary file can be made."""
    out = []
    for file in files:
        if not os.access(str(file.path), os.W_OK):
            out.append(file.rel)
            continue
        try:
            fd, tmp = tempfile.mkstemp(prefix=".reecrire-", dir=str(file.path.parent))
            os.close(fd)
            os.remove(tmp)
        except OSError:
            out.append(file.rel)
    return out


def _put(path, data):
    """Write data to a temporary file of the folder of path, then put it in place of path."""
    fd, tmp = tempfile.mkstemp(prefix=".reecrire-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def write_all(files):
    """Write every changed file, or none: on a failed write, the files already replaced get their old bytes back.
    Returns "" or the error, naming the file that failed and what was put back."""
    done = []
    for file in files:
        try:
            _put(file.path, file.data())
        except OSError as exc:
            restored, lost = [], []
            for old in reversed(done):
                try:
                    _put(old.path, old.raw)
                    restored.append(old.rel)
                except OSError:
                    lost.append(old.rel)
            return "cannot write %s (%s); put back as before: %s%s" % (
                file.rel, exc, ", ".join(restored) or "nothing to put back",
                "; NOT put back, to restore by hand: " + ", ".join(lost) if lost else "")
        done.append(file)
    return ""


def source_files(root):
    static = root / "app" / "static"
    files = sorted(static.glob("*.html")) + sorted(static.glob("*.js"))
    guide = root / "docs" / "guide.md"
    return files + ([guide] if guide.is_file() else [])


def test_files(root):
    tests = root / "tests"
    return sorted(p for p in tests.rglob("*.py") if p.is_file()) if tests.is_dir() else []


# ------------------------------------------------------------------------------------------------ bounds
# A bounded occurrence comes with the quotes that close around it, innermost first: ("entity", q) for the quote of an
# HTML attribute, ("backslash", q) for the quote of a JavaScript or Python literal. The new sentence is written with
# each of these quotes escaped, so that it never ends the attribute or the literal it is written in. None: not bounded.
def _html_bounded(text, start, end):
    """A whole text node (blanks aside) or a whole attribute value of the markup around [start, end)."""
    before, after = text[max(0, start - 200):start], text[end:end + 200]
    if re.search(r">[ \t\r\n]*$", before) and re.match(r"^[ \t\r\n]*<", after):
        return []
    m = re.search(r"=[ \t]*([\"'])$", before)
    if m and after.startswith(m.group(1)):
        return [("entity", m.group(1))]
    return None


def _js_bounded(src, start, end, literals):
    for lit in literals:
        if lit.start < start and end < lit.end:
            if lit.start + 1 == start and end == lit.end - 1:
                return [("backslash", lit.quote)]
            if "<" not in src[lit.start:lit.end]:
                return None
            inner = _html_bounded(src[lit.start + 1:lit.end - 1], start - lit.start - 1, end - lit.start - 1)
            return None if inner is None else inner + [("backslash", lit.quote)]
    return None


def _escaped(new, quotes):
    """The new sentence with each closing quote around its place escaped (see _html_bounded)."""
    for how, quote in quotes:
        if how == "entity":
            new = new.replace(quote, "&quot;" if quote == '"' else "&#39;")
        else:
            for q in sorted(set(quote)):
                new = re.sub(r"(?<!\\)((?:\\\\)*)" + re.escape(q), lambda m: m.group(1) + "\\" + q, new)
    return new


_PY_STRING = re.compile(r"(?P<prefix>[rRbBuUfF]{0,2})(?P<q>\"\"\"|'''|\"|')")


class PyLiteral(collections.namedtuple("PyLiteral", "body_start body_end prefix before quote chain")):
    """A Python string literal: its body, prefix, the text before it, its quote, and the number of the chain of
    adjacent literals it belongs to (implicit concatenation: "a " "b" is one string)."""


_PY_BETWEEN = re.compile(r"(?:[ \t\r\n]|\\\r?\n|#[^\n]*)*")


def _py_literal_spans(src):
    """Every Python string literal of a source (PyLiteral), comments skipped, adjacent literals chained."""
    raw = _py_raw_spans(src)
    spans, chain = [], -1
    for k, (body_start, body_end, prefix, before, quote) in enumerate(raw):
        if k:
            prev_end = raw[k - 1][1] + len(raw[k - 1][4])
            lit_start = body_start - len(quote) - len(prefix)
            if not _PY_BETWEEN.fullmatch(src, prev_end, lit_start):
                chain += 1
        else:
            chain = 0
        spans.append(PyLiteral(body_start, body_end, prefix, before, quote, chain))
    return spans


def _py_chains(spans):
    """The chains of two adjacent literals or more: lists of PyLiteral."""
    chains = collections.defaultdict(list)
    for lit in spans:
        chains[lit.chain].append(lit)
    return [c for c in chains.values() if len(c) > 1]


def _py_raw_spans(src):
    """(start of body, end of body, prefix, before, quote) of each Python string literal, comments skipped."""
    spans, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c == "#":
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        m = _PY_STRING.match(src, i)
        if m and (m.group("prefix") == "" or not (i > 0 and (src[i - 1].isalnum() or src[i - 1] == "_"))) \
                and (m.group("prefix") or c in "\"'"):
            q = m.group("q")
            j = m.end()
            while j < n and not src.startswith(q, j):
                if src[j] == "\\" and "r" not in m.group("prefix").lower():
                    j += 2
                    continue
                if len(q) == 1 and src[j] == "\n":
                    break
                j += 1
            spans.append((m.end(), j, m.group("prefix"), src[max(0, i - 60):i], q))
            i = j + len(q)
            continue
        if c.isalnum() or c == "_":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_"):
                j += 1
            i = j
            continue
        i += 1
    return spans


def _py_bounded(src, start, end, spans):
    """("", the literal) or (a reason why the occurrence is ambiguous, None)."""
    chained = {c[0].chain for c in _py_chains(spans)}
    for lit in spans:
        if lit.body_start <= start and end <= lit.body_end:
            if "r" in lit.prefix.lower() or re.search(r"\bre\.\w+\(\s*$|compile\(\s*$", lit.before):
                return "citation in a regular expression", None
            if lit.chain in chained:
                return "piece of a string made of adjacent literals", None
            if lit.body_start == start and end == lit.body_end:
                return "", lit
            return "piece of a longer string", None
    return "outside a Python string", None


SAMPLES_MARK = "reecrire_textes: samples"
_TOOL_NAMED = re.compile(r"\b(?:style_fr|reecrire_textes)\.py\b")


def _holds_samples(text):
    """True for a test of the writing tools themselves (it names style_fr.py or reecrire_textes.py) or a file that
    carries SAMPLES_MARK: its sentences are samples of faults and fixes, real or made up, never citations to follow."""
    return SAMPLES_MARK in text or bool(_TOOL_NAMED.search(text))


def _is_piece(body):
    """A literal long enough to be a citation of a piece of a sentence (a head that a test reads), not a lone word."""
    return len(body.strip()) >= 12 and len(body.split()) >= 2


def _py_split_citations(src, phrase, spans):
    """Offsets of the citations of phrase that run over two adjacent literals or more ("a " "b"): never rewritten."""
    out = []
    for chain in _py_chains(spans):
        joined, edges = "", []
        for lit in chain:
            edges.append((len(joined), lit))
            joined += src[lit.body_start:lit.body_end]
        for m in re.finditer(re.escape(phrase), joined):
            pieces = [lit for offset, lit in edges
                      if offset < m.end() and m.start() < offset + lit.body_end - lit.body_start]
            if len(pieces) > 1:
                out.append(pieces[0].body_start + m.start() - next(o for o, l in edges if l is pieces[0]))
    return out


# Where a unit of the guide starts on its line: a list item, a heading, a quote, a table cell, or after the end of a
# sentence of the same line.
_BLOCK_MARK = r"(?:(?:[*+-]|\d+[.)])[ \t]+|#+[ \t]+|>[ \t]*)"
_START_ON_LINE = re.compile(r"(?:^[ \t]*" + _BLOCK_MARK + r"|[.!?…][ \t]+|\|[ \t]*)$")
_HEAD_OF_LINE = re.compile(r"^[ \t]*$")
_BLOCK_LINE = re.compile(r"^[ \t\r]*(?:" + _BLOCK_MARK + r"|\||```|~~~|$)")


def _line_bounds(text, pos):
    start = text.rfind("\n", 0, pos) + 1
    end = text.find("\n", pos)
    return start, len(text) if end < 0 else end


def _md_starts(text, start):
    """True when start opens a sentence of the guide: after a block mark or a cell bar, after the end of a sentence
    on the same line, or at the head of a line that opens a block (first line, after a blank line) or that follows
    the end of a sentence. The head of a wrapped line, in the middle of a sentence, is not a start."""
    line_start, _ = _line_bounds(text, start)
    head = text[line_start:start]
    if _START_ON_LINE.search(head):
        return True
    if not _HEAD_OF_LINE.match(head):
        return False
    if line_start == 0:
        return True
    prev_start, _ = _line_bounds(text, line_start - 1)
    prev = text[prev_start:line_start].rstrip("\r\n")
    return not prev.strip() or bool(re.search(r"[.!?…][ \t]*$", prev)) or bool(re.match(r"^[ \t]*#", prev))


def _md_ends(text, end, phrase):
    """True when end closes a sentence of the guide: the old sentence ends with its own final sign and a blank follows,
    or a final sign then a blank follows it, or the unit ends there (a cell bar, the end of a heading or of a block:
    a blank line, the next item, the end of the text). A sentence that goes on after it is not an end."""
    after = text[end:]
    if phrase.rstrip().endswith((".", "!", "?", "…", ":")):
        return bool(re.match(r"(?:[ \t\r\n]|\||$)", after))
    if re.match(r"[.!?…](?:[ \t\r\n]|\||$)", after) or re.match(r"[ \t]*(?:\||$)", after):
        return True
    m = re.match(r"[ \t]*\r?\n", after)
    if not m:
        return False
    line_start, _ = _line_bounds(text, end)
    if re.match(r"^[ \t]*#", text[line_start:end]):
        return True                                   # a heading ends with its line
    next_start = end + m.end()
    _, next_end = _line_bounds(text, next_start)
    return bool(_BLOCK_LINE.match(text[next_start:next_end]))


def _md_bounded(text, start, end, phrase):
    return _md_starts(text, start) and _md_ends(text, end, phrase)


def _fences(text):
    spans, fence = [], None
    for m in re.finditer(r"(?m)^[ \t]*(```|~~~).*$", text):
        if fence is None:
            fence = m.start()
        else:
            spans.append((fence, m.end()))
            fence = None
    return spans


def _phrase_pattern(phrase, flexible):
    if not flexible:
        return re.compile(re.escape(phrase))
    parts = [re.escape(p) for p in phrase.split(" ")]
    return re.compile(r"(?:[ \t]*\r?\n[ \t]*|[ \t]+)".join(parts))


def _variants(phrase):
    """Other escaped forms of a sentence, listed as ambiguous where they are found."""
    forms = set()
    swaps = [("'", "\\'"), ('"', '\\"'), ("'", "&#39;"), ("'", "&apos;"), ('"', "&quot;"), (" ", "\\u00a0"),
             (" ", "&nbsp;"), (" ", "\\u202f"), ("\\'", "'"), ('\\"', '"'), ("&#39;", "'"),
             ("&quot;", '"'), ("\\u00a0", " "), ("&nbsp;", " "), ("’", "'"), ("'", "’")]
    for old, new in swaps:
        if old in phrase:
            forms.add(phrase.replace(old, new))
    forms.discard(phrase)
    return sorted(forms)


def _occurrences(file, phrase, kind, literals=None, spans=None):
    """(start, end, quotes, reason) of each occurrence of phrase in a file: quotes is None when the occurrence is not
    bounded, else the quotes to escape in the new sentence written there (see _html_bounded)."""
    text = file.text
    flexible = kind == "md" and " " in phrase
    fences = _fences(text) if kind == "md" else []
    out = []
    for m in _phrase_pattern(phrase, flexible).finditer(text):
        start, end = m.span()
        if kind == "js":
            quotes, why = _js_bounded(text, start, end, literals), "piece of a string, or outside a string"
        elif kind == "html":
            quotes, why = _html_bounded(text, start, end), "piece of a text node or of an attribute"
        elif kind == "md":
            if any(a <= start < b for a, b in fences):
                quotes, why = None, "inside a code block"
            else:
                quotes, why = ([] if _md_bounded(text, start, end, phrase) else None), "piece of a longer sentence"
        else:
            why, lit = _py_bounded(text, start, end, spans)
            quotes = None if why else [("backslash", lit.quote)]
        out.append((start, end, quotes, why))
    return out


def plan(root, entries):
    """What the table would change: (changes per file, report lines, errors)."""
    root = Path(root)
    sources = {p.relative_to(root).as_posix(): Text(root, p) for p in source_files(root)}
    tests = {p.relative_to(root).as_posix(): Text(root, p) for p in test_files(root)}
    report, errors = [], []
    for entry in entries:
        lost = lost_markers(entry["ancienne"], entry["nouvelle"])
        if lost:
            errors.append("table:%d: the new sentence loses %s: %r" % (entry["n"], ", ".join(lost),
                                                                         entry["nouvelle"]))
    if errors:
        return sources, tests, report, errors
    # Every entry reads the files as they are before the table: an entry never sees, nor rewrites, what another one
    # writes. The edits are applied at the end, once all are known; two edits over the same text are refused.
    edits = collections.defaultdict(list)       # rel -> [(start, end, text, entry number)]
    for entry in entries:
        old, new, only = entry["ancienne"], entry["nouvelle"], entry["fichier"]
        if old == new:
            report.append("table:%d kept as it is" % entry["n"])
            continue
        if only and only not in sources:
            errors.append("table:%d: file outside the sources: %s" % (entry["n"], only))
            continue
        replaced, elsewhere = 0, False
        for rel, file in sources.items():
            kind = "md" if rel.endswith(".md") else "html" if rel.endswith(".html") else "js"
            literals = style_fr.js_literals(file.text) if kind == "js" else None
            hits = _occurrences(file, old, kind, literals)
            if only and rel != only:
                elsewhere = elsewhere or any(q is not None for _, _, q, _ in hits)
                continue
            for start, end, quotes, why in hits:
                if quotes is not None:
                    report.append("table:%d replaced %s:%d" % (entry["n"], rel, file.line(start)))
                    edits[rel].append((start, end, _escaped(new, quotes), entry["n"]))
                    replaced += 1
                else:
                    report.append("table:%d ambiguous %s:%d (%s)" % (entry["n"], rel, file.line(start), why))
            for variant in _variants(old):
                for m in re.finditer(re.escape(variant), file.text):
                    report.append("table:%d ambiguous %s:%d (another escaped form)" % (
                        entry["n"], rel, file.line(m.start())))
        if not replaced:
            errors.append("table:%d: no bounded occurrence in the sources: %r" % (entry["n"], old))
            continue
        for rel, file in tests.items():
            spans = _py_literal_spans(file.text)
            samples = _holds_samples(file.text)
            for start, end, quotes, why in _occurrences(file, old, "py", spans=spans):
                if quotes is not None and samples:
                    report.append("table:%d ambiguous %s:%d (sample of a test of the writing tools)" % (
                        entry["n"], rel, file.line(start)))
                elif quotes is not None and not elsewhere:
                    report.append("table:%d test changed %s:%d" % (entry["n"], rel, file.line(start)))
                    edits[rel].append((start, end, _escaped(new, quotes), entry["n"]))
                else:
                    reason = why or "the sentence also lives outside the file aimed at"
                    report.append("table:%d ambiguous %s:%d (%s)" % (entry["n"], rel, file.line(start), reason))
            for start in _py_split_citations(file.text, old, spans):
                report.append("table:%d ambiguous %s:%d (citation split over adjacent literals)" % (
                    entry["n"], rel, file.line(start)))
            for lit in spans:
                body = file.text[lit.body_start:lit.body_end]
                if body != old and _is_piece(body) and body in old and body not in new:
                    report.append("table:%d ambiguous %s:%d (cites a piece of the old sentence that the new one "
                                  "drops)" % (entry["n"], rel, file.line(lit.body_start)))
            for variant in _variants(old):
                for m in re.finditer(re.escape(variant), file.text):
                    report.append("table:%d ambiguous %s:%d (another escaped form)" % (
                        entry["n"], rel, file.line(m.start())))
    files = dict(sources, **tests)
    for rel, changes in sorted(edits.items()):
        changes.sort()
        for (s1, e1, _, n1), (s2, e2, _, n2) in zip(changes, changes[1:]):
            if s2 < e1:
                errors.append("table:%d and table:%d change the same text: %s:%d" % (
                    min(n1, n2), max(n1, n2), rel, files[rel].line(s2)))
    if errors:
        return sources, tests, report, errors
    for rel, changes in edits.items():
        file = files[rel]
        for start, end, text, _ in reversed(changes):
            file.text = file.text[:start] + text + file.text[end:]
    return sources, tests, report, errors


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rewrite shown French sentences everywhere they live: the page, the scripts, the guide and the "
                                                 "tests that cite them.")
    parser.add_argument("table", help='JSON list of entries {"ancienne", "nouvelle", "fichier" when needed}')
    parser.add_argument("--racine", required=True, help="root of the repository")
    parser.add_argument("--a-sec", action="store_true", help="dry run: write nothing, say what would change")
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    root = Path(args.racine)
    if not root.is_dir():
        print("error: root not found: %s" % root, file=sys.stderr)
        return 2
    try:
        entries = read_table(args.table)
    except TableError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    sources, tests, report, errors = plan(root, entries)
    for line in report:
        print(("dry run: " if args.a_sec else "") + line)
    if errors:
        for line in errors:
            print("refused: " + line)
        print("table refused: no file written")
        return 1
    changed = [f for f in list(sources.values()) + list(tests.values()) if f.text != f.original]
    unwritable = _unwritable(changed)
    if unwritable:
        print("refused: cannot write %s" % ", ".join(unwritable))
        print("table refused: no file written")
        return 1
    if not args.a_sec:
        failure = write_all(changed)
        if failure:
            print("refused: " + failure)
            print("table refused: no file left changed")
            return 1
    print("%s%d file%s %s" % ("dry run: " if args.a_sec else "", len(changed), "s" if len(changed) != 1 else "",
                              "to write, nothing written" if args.a_sec else "written"))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
