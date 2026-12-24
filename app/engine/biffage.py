"""Step 92, « Biffer le document »: the personal data of a document, and what replaces it.

This module knows text only: what identifies a client in the lines of a page (``detect``), what
each value becomes (``Book``), and where a value lies in a text however it is written
(``Finder``). ``biffage_copie`` reads the pages, writes the copy and reads it again;
``biffage_travail`` holds the work in progress for the routes; ``index_biffage`` keeps an index.

Nothing here writes on the disk, and no value found nor its replacement ever goes to a log or an
error: a refusal names the genre and the row.

Words used below
    kind      the check box of the window: one of KINDS.
    genre     what a row is, finer than its kind: one of GENRES (``iban`` is of the kind
              ``compte``). It gives the way a value is recognised, its family:
              ``name`` (word by word), ``code`` (letters and digits, spaces ignored),
              ``date`` (any way of writing it), ``amount``, ``text`` (words in order).
    key       the canonical form of a value: the same for every way of writing it.
    line      ``Line``: one line of a page, its characters and the box of each.

One value, one replacement
    A name is replaced word by word (« Mme Claire EXEMPLE » and « Exemple Claire » give the same
    two words), so that a relative keeps the same family name. A bank account keeps its own
    replacement inside its RIB and its IBAN. The way of writing is kept: capitals, groups of
    digits, form of a date.

What stays readable
    The number of shares and units (« parts », « unités », « titres »), the percentages and the
    ISIN codes are never proposed, and never replaced because they hold the same digits as a
    value (``_protected``).
"""

from __future__ import annotations

import datetime
import difflib
import itertools
import re
import secrets
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Iterable

from app.engine import structure
from app.engine.document import DocumentError

KINDS = ("nom", "compte", "adresse", "naissance", "conseiller", "image", "montant")
GENRES = {
    "nom": ("nom", "name"), "conseiller": ("conseiller", "name"),
    "compte": ("compte", "code"), "iban": ("compte", "code"), "rib": ("compte", "code"),
    "carte": ("compte", "code"), "nir": ("compte", "code"),
    "adresse": ("adresse", "text"), "courriel": ("adresse", "text"), "telephone": ("adresse", "code"),
    "naissance": ("naissance", "date"), "montant": ("montant", "amount"),
    "image": ("image", "image"), "libre": ("nom", "text"),
}
MAX_VALUE = 200
MAX_ROWS = 2000


def refuse(code: str, detail: str, status: int = 409, **extra) -> DocumentError:
    return DocumentError(code, detail, status=status, **extra)


def kind_of(genre: str) -> str:
    return GENRES[genre][0]


def family_of(genre: str) -> str:
    return GENRES[genre][1]


# ---- text -------------------------------------------------------------------------------------

_LETTERS = {"œ": "oe", "æ": "ae", "ø": "o", "đ": "d", "ł": "l", "’": "'", "‘": "'", "ʼ": "'",
            **dict.fromkeys("´`¨ˆ¸˜", ""),               # an accent written beside its letter
            **dict(zip("ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘʀꜱᴛᴜᴠᴡʏᴢ", "abcdefghijklmnoprstuvwyz")),
            **dict(zip("авекмнорстухі", "abekmhopctyxi")),   # letters of another alphabet, the same to the eye
            "ـ": "", "ى": "ي", "ی": "ي", "ک": "ك", "ة": "ه",       # the same Arabic letter, or a stretch
            "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-"}


# the letters of the other alphabets, those of a text without spaces, those written from the right
_OTHER = re.compile("[\u0370-\u1cff\u1f00-\u1fff\u2c00-\u2c5f\u2c80-\ud7ff\uf900-\ufdff\ufe70-\ufeff"
                    "\U00010000-\U0001efff\U00020000-\U0003ffff]")
_DENSE = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1100-\u11ff\u1780-\u17ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af"
                    "\uf900-\ufaff\U00020000-\U0003ffff]")
RTL = re.compile("[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")
# what Arabic and Hebrew write stuck before a word: « and », « to », « the »…
_PROCLITICS = frozenset("و ب ل ف ك ال وال بال لل ו ב ל ה מ ש כ וה שה".split())


def foreign(text: str) -> bool:
    """Whether ``text`` holds a letter of another alphabet than the Latin one."""
    return any(c.isalpha() and _OTHER.match(c) for c in text)


def _capital(c: str) -> bool:
    """A capital, or a letter of an alphabet that has none."""
    return c.isupper() or c.lower() == c.upper() and foreign(c)


def _end(text: str, k: int) -> int:
    """``k`` past the accents and vowel signs written after the letter that ends there."""
    while k < len(text) and unicodedata.category(text[k])[0] == "M":
        k += 1
    return k


def said(text: str) -> list[tuple[str, str]]:
    """The words of ``text``: (folded, as written)."""
    flat, at = fold(text)
    return [(m.group(), text[at[m.start()]:_end(text, at[m.end() - 1] + 1)]) for m in re.finditer(r"[^\W_]+", flat)]


def fold(text: str) -> tuple[str, list[int]]:
    """``text`` without case, accents, ligatures nor invisible characters, every blank a space
    (a line end stays one), and for each character kept its place in ``text``. A word cut by a
    hyphen at the end of a line reads whole."""
    out: list[str] = []
    at: list[int] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "\n":
            if out and out[-1] == "-" and len(out) > 1 and out[-2].isalpha() and i + 1 < n \
                    and text[i + 1].isalpha():
                if text[i + 1].islower():
                    out.pop()
                    at.pop()
                i += 1
                continue
            piece = "\n"
        elif c.isspace():
            piece = " "
        elif c == "\xad" or unicodedata.category(c) in ("Cf", "Cc"):
            piece = ""
        else:
            low = c.lower()
            piece = _LETTERS.get(low)
            if piece is None:
                flat = unicodedata.normalize("NFKD", low)
                piece = "".join(k for k in flat if unicodedata.category(k)[0] != "M").casefold()
                piece = "".join(_LETTERS.get(k, k) for k in piece)
        for k in piece:
            out.append(k)
            at.append(i)
        i += 1
    return "".join(out), at


def folded(text: str) -> str:
    return " ".join(fold(text)[0].split())


@dataclass
class Line:
    """A line of a page: ``text``, the box of each character on the page as displayed, the block
    it belongs to, and whether it was read by the recognition of the text."""

    text: str
    boxes: list
    block: int = 0
    ocr: bool = False
    dir: tuple[float, float] = (1.0, 0.0)                # where its text goes, one of the four sides

    @property
    def box(self) -> tuple[float, float, float, float]:
        solid = [b for c, b in zip(self.text, self.boxes) if not c.isspace()] or self.boxes
        return (min(b[0] for b in solid), min(b[1] for b in solid),
                max(b[2] for b in solid), max(b[3] for b in solid))


def framed(box, d: tuple[float, float]) -> tuple[float, float, float, float]:
    """``box`` turned so that a text that goes along ``d`` goes to the right."""
    dx, dy = d
    xs = (box[0] * dx + box[1] * dy, box[2] * dx + box[3] * dy)
    ys = (box[1] * dx - box[0] * dy, box[3] * dx - box[2] * dy)
    return (min(xs), min(ys), max(xs), max(ys))


def unframed(box, d: tuple[float, float]) -> tuple[float, float, float, float]:
    return framed(box, (d[0], -d[1]))


CELL = "     "  # between two cells of a row: wider than what the digits of one number may hold


class PageText:
    """The two readings of a page: ``views`` holds (text, places), ``places`` giving for each
    character its (line, position), or None for what separates two lines. The first follows the
    order of the file, the second the rows as seen, the cells of a row on one line. A third one, when
    pieces of a row touch each other, puts them together: a word may be written in several pieces."""

    def __init__(self, lines: list[Line]):
        self.lines = [line for line in lines if line.text.strip()]
        sides: dict[tuple, int] = {}
        for line in self.lines:
            sides[tuple(line.dir)] = sides.get(tuple(line.dir), 0) + len(line.text)
        side = max(sides, key=lambda d: sides[d], default=(1.0, 0.0))  # a sheet lying on its side is read so
        self.side = tuple(side)
        self.boxes = [framed(line.box, side) for line in self.lines]
        self.views = [self._natural(), self._rows()]
        tight = self._rows(True)
        if tight[0] != self.views[1][0]:
            self.views.append(tight)

    @staticmethod
    def _joined(parts: list[tuple[str, Any]]) -> tuple[str, list]:
        text, places = [], []
        for piece, line in parts:
            text.append(piece)
            places += [(line, k) for k in range(len(piece))] if line is not None else [None] * len(piece)
        return "".join(text), places

    def _natural(self):
        parts: list[tuple[str, Any]] = []
        before = None
        for n, line in enumerate(self.lines):
            if parts:
                parts.append(("\n" if line.block == before else "\n\n", None))
            parts.append((line.text, n))
            before = line.block
        return self._joined(parts)

    def rows(self) -> list[list[int]]:
        """The lines by rows as seen, from the top, each row from the left."""
        order = sorted(range(len(self.lines)), key=lambda n: (self.boxes[n][1] + self.boxes[n][3]))
        rows: list[list[int]] = []
        middle = height = 0.0
        for n in order:
            _x0, y0, _x1, y1 = self.boxes[n]
            here = (y0 + y1) / 2
            if rows and abs(here - middle) <= 0.35 * min(height, y1 - y0):
                rows[-1].append(n)
            else:
                rows.append([n])
                middle, height = here, y1 - y0
        return [sorted(row, key=lambda n: self.boxes[n][0]) for row in rows]

    def _rows(self, tight: bool = False):
        parts: list[tuple[str, Any]] = []
        for row in self.rows():
            if parts:
                parts.append(("\n", None))
            for k, n in enumerate(row):
                if k:
                    gap = self.boxes[n][0] - self.boxes[row[k - 1]][2]
                    height = self.boxes[n][3] - self.boxes[n][1]
                    if not (tight and abs(gap) < 0.12 * height):
                        parts.append((" " if gap < 0.45 * height else CELL, None))
                parts.append((self.lines[n].text, n))
        return self._joined(parts)

    def below(self, n: int) -> int | None:
        """The line just under the line ``n`` and over the same columns, within three heights."""
        x0, y0, x1, y1 = self.boxes[n]
        best = None
        for m, (a0, b0, a1, b1) in enumerate(self.boxes):
            if m == n or b0 < y0 + 0.6 * (y1 - y0) or b0 - y1 > 3 * (y1 - y0):
                continue
            if min(x1, a1) - max(x0, a0) <= 0 and abs(a0 - x0) > 3:
                continue
            if best is None or b0 < self.boxes[best][1]:
                best = m
        return best

    def right(self, n: int) -> int | None:
        """The next line of the same row, to the right."""
        for row in self.rows():
            if n in row:
                k = row.index(n)
                return row[k + 1] if k + 1 < len(row) else None
        return None


# ---- what a value looks like ------------------------------------------------------------------

_MONTHS = {"janvier": 1, "janv": 1, "jan": 1, "fevrier": 2, "fevr": 2, "fev": 2, "mars": 3, "mar": 3, "avril": 4,
           "avr": 4, "mai": 5, "juin": 6, "juillet": 7, "juil": 7, "aout": 8, "septembre": 9,
           "sept": 9, "sep": 9, "octobre": 10, "oct": 10, "novembre": 11, "nov": 11, "decembre": 12,
           "dec": 12}
_MONTH_NAMES = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
                "octobre", "novembre", "décembre")
# on a folded text; the year of two digits is of a birth: 30 and under is after 2000
_DATE = re.compile(
    r"(?<![\d/.])(?:(?P<d>\d{1,2})(?P<s> ?[/.\- ] ?)(?P<m>\d{1,2})(?:(?P=s))(?P<y>\d{4}|\d{2})"
    r"|(?P<iy>\d{4})(?P<is>[-/.])(?P<im>\d{2})(?P=is)(?P<id>\d{2})"
    r"|(?P<nd>\d{1,2})(?P<er>er)?(?P<n1>[ \n\-./]+)(?P<nm>" + "|".join(sorted(_MONTHS, key=len, reverse=True)) +
    r")(?P<dot>\.?)(?P<n2>[ \n\-./]+)(?P<ny>\d{4})"
    r"|(?P<cd>\d{2})(?P<cm>\d{2})(?P<cy>(?:19|20)\d{2}))(?![\d/])")


def _day(m: re.Match) -> datetime.date | None:
    g = m.groupdict()
    if g["d"]:
        y, mo, d = g["y"], int(g["m"]), int(g["d"])
        year = int(y) if len(y) == 4 else (2000 if int(y) <= 30 else 1900) + int(y)
    elif g["iy"]:
        year, mo, d = int(g["iy"]), int(g["im"]), int(g["id"])
    elif g["nd"]:
        year, mo, d = int(g["ny"]), _MONTHS[g["nm"]], int(g["nd"])
    else:
        year, mo, d = int(g["cy"]), int(g["cm"]), int(g["cd"])
    try:
        return datetime.date(year, mo, d)
    except ValueError:
        return None


def _date_patterns(day: datetime.date) -> list[re.Pattern]:
    """Every way of writing ``day``, cut by a line end or one digit per box included."""
    wide, sep = r"[\s|]{0,7}", r"[\s/.\-|]{1,7}"

    def digits(text: str) -> str:
        return wide.join(text)

    def short(n: int) -> str:
        return digits(f"{n:02d}") if n > 9 else f"(?:0{wide})?{n}"

    year = digits(f"{day.year:04d}")
    both = f"(?:{year}|{digits(f'{day.year % 100:02d}')})"
    names = "|".join(sorted((n for n, k in _MONTHS.items() if k == day.month), key=len, reverse=True))
    return [re.compile(rf"(?<!\d){body}(?!\d)") for body in (
        rf"(?P<d>{short(day.day)}){sep}(?P<m>{short(day.month)}){sep}(?P<y>{both})",
        rf"(?P<d>{digits(f'{day.day:02d}')}){wide}(?P<m>{digits(f'{day.month:02d}')}){wide}(?P<y>{year})",
        rf"(?P<y>{year})[\s/.\-|]{{0,7}}(?P<m>{digits(f'{day.month:02d}')})[\s/.\-|]{{0,7}}(?P<d>{digits(f'{day.day:02d}')})",
        rf"(?P<d>{short(day.day)})(?P<er>er|e)?{sep}(?P<n>(?:{names})\.?){sep}(?P<y>{both})")]


def _dated(new: datetime.date, m: re.Match, source) -> list[tuple[int, int, str]]:
    """``new`` in the places of the date ``m``, written the way it is; ``source(s, e)`` the text."""
    tokens: list[tuple[int, int, str]] = []
    for name, value in (("d", new.day), ("m", new.month), ("y", new.year)):
        if name not in m.re.groupindex:
            continue
        start, end = m.span(name)
        at = [k for k in range(start, end) if m.string[k].isdigit()]
        text = f"{value % 100:02d}" if len(at) == 2 else str(value)
        if len(text) == len(at) and at[-1] - at[0] >= len(at):       # one digit per box
            tokens += [(k, k + 1, c) for k, c in zip(at, text)]
        else:
            tokens.append((start, end, text))
    if "n" in m.re.groupindex:
        tokens.append((*m.span("n"), _cased(_MONTH_NAMES[new.month - 1], source(*m.span("n")))))
        if m.group("er"):
            tokens.append((*m.span("er"), "er" if new.day == 1 else ""))
    return sorted(tokens)


_AMOUNT = re.compile(r"(?<![\d.,])(?P<sign>[-+] ?)?(?P<n>\d{1,3}(?:[ .']\d{3})+|\d+)(?:(?P<c>[,.])(?P<d>\d{2}))?"
                     r"(?![\d,.]*\d)")
_CURRENCY = re.compile(r"[ \n]{0,3}(?:€|eur\b|euros?\b|chf\b|usd\b|\$|£|gbp\b)")
_NOT_MONEY = re.compile(r"[ \n]{0,3}(?:%|‰|parts?\b|unites?\b|uc\b|titres?\b|actions?\b|points?\b|ans?\b|mois\b"
                        r"|jours?\b)")
_ISIN = re.compile(r"(?<![a-z0-9])[a-z]{2} ?[a-z0-9]{4} ?[a-z0-9]{4} ?[a-z0-9]\d(?![a-z0-9])")
_MONEY_HEAD = re.compile(r"montant|valeur|valorisation|solde|debit|credit|euro|€|\beur\b|prix|cours|frais|versement"
                         r"|rachat|encours|capital|total|epargne|prime|revenu|impot|prelevement|dividende|coupon")
_SHARE_HEAD = re.compile(r"\bparts?\b|^nombre\b|quantite|\bunites?\b|\bqte\b|\bnb\b|^titres?$|nombre de titres")
_PERCENT_HEAD = re.compile(r"%|taux|perf|repartition|poids|allocation")
# a number and its unit, on one line and in one cell
_WITH_UNIT = re.compile(
    r"(?<![\d.,])(?<!\d )(?P<n>\d{1,3}(?: \d{3})+(?:,\d+)?|\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
    r"(?P<u> {0,2}(?:%|‰|parts?\b|unites?(?: de compte)?\b|uc\b|titres?\b|actions?\b))")
_NUMBER = re.compile(r"\d{1,3}(?:[ .']\d{3})+(?:[.,]\d+)?(?!\d)|\d+(?:[.,]\d+)?")


def isin_valid(code: str) -> bool:
    """ISO 6166: twelve characters, the last one the Luhn key of the others written in digits. A word
    before the first space is no start of one: « Compte 204317 » would pass, one number out of ten."""
    if re.match(r"\s*[A-Za-z]{3,} ", code):
        return False
    code = code.replace(" ", "").upper()
    if len(code) != 12 or not code[:2].isalpha() or not code[-1].isdigit() or not code.isalnum():
        return False
    digits = "".join(str(int(c, 36)) for c in code)
    total = 0
    for k, c in enumerate(reversed(digits)):
        v = int(c) * (2 if k % 2 else 1)
        total += v - 9 if v > 9 else v
    return total % 10 == 0


def _money(m: re.Match) -> str:
    whole = re.sub(r"\D", "", m.group("n"))
    return str(Decimal(whole + "." + (m.group("d") or "00")))


def _heads(page: PageText) -> dict[int, str]:
    """The heading over each line made of one number: the nearest lines above it, over the same
    columns, that hold words (a heading of two lines is read whole)."""
    heads: dict[int, str] = {}
    words = [(n, page.boxes[n], folded(line.text)) for n, line in enumerate(page.lines)
             if sum(c.isalpha() for c in line.text) >= 2
             or (set("%€") & set(line.text) and not any(c.isdigit() for c in line.text))]
    for n, line in enumerate(page.lines):
        if not re.fullmatch(r"[\s\d.,+\-€%'()]*\d[\s\d.,+\-€%'()]*", line.text):
            continue
        x0, y0, x1, _y1 = page.boxes[n]
        over = sorted(((b[1], b[3], t) for _m, b, t in words
                       if b[1] < y0 and min(x1, b[2]) - max(x0, b[0]) > 0), reverse=True)
        if over:
            head, top, height = over[0][2], over[0][0], over[0][1] - over[0][0]
            for begin, end, t in over[1:4]:
                if top - end > 0.6 * height or len(t) > 30 or any(c.isdigit() for c in t):
                    break
                head, top = t + " " + head, begin
            heads[n] = head
    return heads


def _labelled(flat: str, start: int) -> bool:
    """Whether the number at ``start`` comes right after « compte n° », « contrat »…"""
    before = flat[max(0, start - 40):start].split("\n")[-1]
    return bool(_NUMBER_LABEL.search(before)) and bool(re.fullmatch(
        r"[ :.()\-]*(?:n[o°.]{0,2}|numero)?[ :.]*", before[_last_end(_NUMBER_LABEL, before):]))


def _is_share(number: str, percent: bool = False) -> bool:
    """Whether a number may be one of shares, or a percentage. One that starts with a zero is a
    code; so is a long bare one."""
    whole = re.split(r"[.,](?=\d+$)(?!\d{3}$)", number)[0]
    digits = sum(c.isdigit() for c in whole)
    if percent:
        return digits <= 3
    if whole != number:
        return True
    return not (number[0] == "0" and digits > 1) and (digits <= 7 or not number.isdigit() and digits <= 9)


def _protected(page: PageText) -> set[tuple[int, int]]:
    """The places (line, position) of what stays readable whatever the values are: numbers of
    shares and units, percentages, ISIN codes. In doubt a number is not protected: a value left in
    the copy is worse than a number of shares replaced."""
    kept: set[tuple[int, int]] = set()
    for n, head in _heads(page).items():
        if len(head) > 45 or _MONEY_HEAD.search(head) or _NUMBER_LABEL.search(head):
            continue
        shares, percent = _SHARE_HEAD.search(head), _PERCENT_HEAD.search(head)
        if shares or percent:
            for m in _NUMBER.finditer(page.lines[n].text):
                if _is_share(m.group(), not shares):
                    kept |= {(n, k) for k in range(*m.span())}
    for text, places in page.views:
        flat, at = fold(text)
        spans = [m.span() for m in _ISIN.finditer(flat) if isin_valid(m.group())]
        spans += [m.span("n") for m in _WITH_UNIT.finditer(flat)
                  if _is_share(m.group("n"), m.group("u").strip() in "%‰") and not _labelled(flat, m.start())]
        for start, end in spans:
            kept |= {places[at[k]] for k in range(start, end) if places[at[k]] is not None}
    return kept


def words_of(name: str) -> list[str]:
    """The words of a name that identify: neither the title, nor « de », nor an initial. In another
    alphabet every word is one, the initials too: nothing of the name may stay."""
    return [w for w, raw in said(name) if foreign(raw) or len(w) > 1 and w not in _TITLES and w not in _PARTICLES]


def key_of(genre: str, value: str) -> str:
    """The canonical form of ``value``; empty when it is no value of this genre."""
    family = family_of(genre)
    flat = folded(value)
    if family == "name":
        return " ".join(words_of(value))
    if family == "code":
        code = re.sub(r"[^a-z0-9]", "", flat).upper()
        if genre == "telephone":
            digits = re.sub(r"\D", "", re.sub(r"^\+?(?:00)?33 ?(?:\(0\))?", "0", flat.replace("+ ", "+")))
            return digits
        if code.isdigit() and genre not in ("rib", "nir", "carte"):
            code = code.lstrip("0") or code
        return code
    if family == "date":
        m = _DATE.search(flat)
        day = _day(m) if m else None
        return day.isoformat() if day else ""
    if family == "amount":
        m = _AMOUNT.search(flat)
        return _money(m) if m else ""
    return " ".join(re.findall(r"[^\W_]+", flat))


# ---- where a value lies -----------------------------------------------------------------------

@dataclass
class Item:
    """A value to replace: ``row`` its row in the window, ``out`` what it becomes. For a name,
    ``words`` maps each of its words; ``whole`` when the user gave a name of another shape. ``raw`` is
    the value as written; ``seems``, what the recognition, which only knows Latin letters, reads of its
    words in a picture: {reading: word}."""

    row: str
    genre: str
    key: str
    out: str
    words: dict[str, str] = field(default_factory=dict)
    whole: bool = False
    raw: str = ""
    seems: dict[str, str] = field(default_factory=dict)


@dataclass
class Hit:
    """An occurrence: ``tokens`` are (start, end, new text) in the text searched."""

    item: Item
    start: int
    end: int
    tokens: list[tuple[int, int, str]]


_SEP = r"[\s.\-/_:]{0,3}"
_WIDE = r"[\s.\-/|_:]{0,7}"     # the cells of a RIB written in a table


def _cased(new: str, old: str) -> str:
    letters = [c for c in old if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        return new.upper()
    if letters and all(c.islower() for c in letters):
        return new.lower()
    return new


# family names that are also words: alone and without a capital, they are the word
_COMMON = frozenset(
    "petit petite grand grande blanc blanche noir noire roux rouge brun brune vert verte gris marchand boucher berger "
    "boulanger meunier fontaine riviere roche rocher rose marin marine clerc page court long longue bon bonne beau belle "
    "leger legere charpentier chevalier maire prevost grenier pont prix vallee mercier couturier sauvage gros gras sage "
    "doux douce droit droite fort forte franc gentil hardy haut haute jeune joli jolie juste large marie picard renard "
    "royal royale salle simple tour tournier val vieux ville voisin voisine ange boisseau bonnet boulet bourgeois "
    "breton cadet caron chene clement constant constante cousin cousine dune esprit fleur fleury francois germain "
    "guide hiver lange laurier legal legale maillet marechal menager moine normand olivier parent parents pepin perle "
    "poirier pommier potier prince princesse reine riche rousseau sable saint sainte salmon simon soleil temple "
    "tonnelier claire pierre violette marguerite constance victoire prudence aime aimee ambre iris colombe celeste "
    "france florence aurore olive jean lune etoile montagne bois champ champs croix eglise barre branche carre case "
    "chapelle coin colin cote coupe dame garde gage jardin loup maison masse mille monde moulin neuf niveau noble "
    "ordre pas pain passe perrin plus port porte pose poste premier prevot rive robe roi rue second sellier serre "
    "sire tailleur terme terre tissot tixier vaillant valet vente vigne vin vivier voile".split())
_TITLED = re.compile(r"(?<![a-z0-9])(?:m\.?|mr\.?|mme\.?|mlle\.?|mm\.?|monsieur|madame|mademoiselle|maitre|dr\.?|docteur"
                     r"|consorts|famille|epoux|epouse|veuve|nee)[ \n]{1,3}$")
_PRICED = re.compile(r"(?:[.,]\d{2}(?!\d))? {0,3}(?:€|eur\b|euros?\b|chf\b|usd\b|\$|£|gbp\b)")
_UNITS = re.compile(r" {0,2}(?:%|‰|parts?\b|unites?\b|uc\b|titres?\b|actions?\b|points?\b|ans\b|mois\b|jours?\b)")


def _in_address(flat: str, start: int, end: int) -> bool:
    """Whether the word is a part of a mail address, a site or an identifier."""
    return bool(re.search(r"[a-z0-9][@_.]$", flat[max(0, start - 2):start]) or re.match(r"[@_.][a-z0-9]", flat[end:end + 2]))


NOBODY = "[nom]"                # what a word becomes that may be the name of somebody else than the row's


def _endings(some: str) -> list[str]:
    return folded(some).split()


_VOWELS_END = folded("аяиьеоыую")
_GREEK = {"οσ": ("ου", "ο", "ε"), "ησ": ("η",), "ασ": ("α",), "η": ("ησ",), "α": ("ασ",)}
# how a Russian name ends: (its ending, the letters that go, those that come, those of the other gender)
_CASES = [(folded(end), cut, _endings(own), _endings(other)) for end, cut, own, other in (
    ("ий", 2, "ого ому ым им ом ем его ему", "ая ой ую ою яя ей юю ие ые ых их ыми ими"),
    ("ый", 2, "ого ому ым им ом ем его ему", "ая ой ую ою яя ей юю ие ые ых их ыми ими"),
    ("ой", 2, "ого ому ым им ом ем", "ая ую ою ие ые ых их ыми ими"),
    ("й", 1, "я ю ем е и", ""),
    ("ая", 2, "ой ую ою", "ий ый ого ому ым им ом ие ые ых их ыми ими"),
    ("ова", 1, "ы у ой ою е", "ым ых ыми"),
    ("ева", 1, "ы у ой ою е", "ым ых ыми"),
    ("ина", 1, "ы у ой ою е", "ым ых ыми"),
    ("а", 1, "ы и е у ой ою ей ею", ""),
    ("я", 1, "и е ю ей ею", ""),
    ("ь", 1, "я ю ем е и ью", ""),
    ("о", 1, "а у ом е ы", ""),
    ("е", 1, "я ю ем", ""),
)]
_HARD = _endings("а у ом ем ым е ы и"), _endings("ой ою ых ыми")


def _forms(word: str, raw: str) -> dict[str, int]:
    """The writings of a word of a name in another alphabet: 0 as it is, 1 with the ending of its case
    (« Щукаревым » for « Щукарев ») or the article of Arabic, 2 what may name somebody else (« Ивановой »
    for « Иванов », « علي » for « العلي »). Each the other way round too, as a file may hold those written
    from the right."""
    out = {word: 0}

    def add(forms: Iterable[str], rank: int) -> None:
        for form in forms:
            out.setdefault(form, rank)

    if RTL.search(word):
        if re.search("[\u0600-\u06ff]", word):
            bare = word[2:] if word.startswith("ال") and len(word) >= 5 else word
            if len(bare) >= 3:
                add(["لل" + bare], 1 if bare != word else 2)
                add([bare, "ال" + bare], 2)
        for form, rank in list(out.items()):
            out.setdefault(form[::-1], rank)
    elif re.search("[\u0400-\u052f]", raw) and len(word) >= 3:
        cases = [(cut, own, other) for end, cut, own, other in _CASES if word.endswith(end) and len(word) - cut >= 2]
        if word[-1] not in _VOWELS_END:
            cases.append((0, *_HARD))
            if len(word) >= 4 and word[-2] in folded("ео"):   # « Павел », « Павла »
                add([word[:-2] + word[-1] + e for e in _HARD[0]], 1)
            if word == folded("лев"):
                add([folded("льв") + e for e in _HARD[0]], 1)
        for rank in (1, 2):
            for cut, *some in cases:
                add([word[:len(word) - cut] + e for e in some[rank - 1]], rank)
        if word.endswith(tuple(_endings("ова ева ина"))):
            add([word[:-1]], 2)                          # « Иванов » for « Иванова »
    elif re.search("[\u0370-\u03ff\u1f00-\u1fff]", raw) and len(word) >= 5:
        add([word[:-len(k)] + e for k, some in _GREEK.items() if word.endswith(k) for e in some], 1)
    return out


def _plain(word: str) -> bool:
    """Whether ``word`` is written like one: letters, with a capital first, everywhere or nowhere."""
    return word.isalpha() and (word[1:].islower() or word.isupper() or word.islower()) and any(
        c in "aeiouy" for c in folded(word))


def _brief(word: str) -> bool:
    """One character of a text without spaces: a word like another, never looked for inside one."""
    return len(word) < (4 if re.match("[\u1100-\u11ff]", word) else 2)


class Finder:
    """The occurrences of ``items`` in a text. ``loose`` reads what a recognition of the text may
    have misread: a letter for the digit it looks like, one wrong letter in a long word."""

    _LOOSE = {"0": "0oq", "1": "1il|", "5": "5s", "8": "8b", "2": "2z", "6": "6g", "9": "9g"}

    def __init__(self, items: Iterable[Item], loose: bool = False):
        self.items = list(items)
        self.loose = loose
        self.words: dict[str, list[Item]] = {}
        for item in self.items:
            if family_of(item.genre) == "name":
                for word in item.words:
                    if len(word) > 1 or _DENSE.match(word):      # an initial only counts beside the name
                        self.words.setdefault(word, []).append(item)
        self.likes: dict[tuple[int, str], dict[str, float]] = {}
        ranked: dict[str, dict[str, int]] = {w: {w: 0} for w in self.words}
        self.latin = {w for i in self.items if not foreign(i.raw) for w in i.words}
        for item in self.items:
            if foreign(item.raw):
                self.latin |= {w for w, raw in said(item.raw) if not foreign(raw)}
                for word in item.words:
                    for form, rank in _forms(word, item.raw).items() if word in self.words else ():
                        ranked.setdefault(form, {}).setdefault(word, rank)
        # each writing of a word, and the word: "" for one that may name somebody else, or two of the rows
        self.forms: dict[str, str] = {}
        self.shared: dict[str, list[str]] = {}
        self.nearest: dict[str, str] = {}
        for form, some in ranked.items():
            sure = sorted((rank, word) for word, rank in some.items() if rank < 2)
            alone = len(sure) == 1 or sure and sure[0][0] == 0
            self.forms[form] = sure[0][1] if alone else ""
            self.nearest[form] = min((rank, word) for word, rank in some.items())[1]
            if len(sure) > 1:
                self.shared[form] = [w for _r, w in sure]
        self.name = self.dense = None
        if self.words:
            parts, dense, plain = [], [], []
            for word in sorted(self.forms, key=len, reverse=True):
                if _DENSE.search(word) and not _brief(word):
                    dense.append(r"\s{0,3}".join(re.escape(c) for c in word))
                    continue
                some = plain if word in self.latin else parts
                if len(word) < 4:
                    some.append(re.escape(word))
                    continue                             # cut by the end of a line: « EXEM-/PLE », « EXEM/PLE »
                some.append(r"(?:-? ?\n{1,2} ?|-)?".join(re.escape(c) for c in word))
                some.append(r"[\s|_.]{1,7}".join(re.escape(c) for c in word))   # « E X E M P L E », one per box
            # a Latin name may touch a letter of another alphabet, any other one of a text without spaces
            some = [r"(?<![a-z0-9])(?:" + "|".join(plain) + r")(?![a-z0-9])"] if plain else []
            some += [rf"(?:(?<![^\W_])|(?<={_DENSE.pattern}))(?:" + "|".join(parts)
                     + rf")(?:(?![^\W_])|(?={_DENSE.pattern}))"] if parts else []
            self.name = re.compile("|".join(some)) if some else None
            self.dense = re.compile("|".join(dense)) if dense else None
        self.codes = [(self._code(i), i) for i in self.items if family_of(i.genre) == "code"]
        self.texts = [(self._text(i), i) for i in self.items if family_of(i.genre) == "text"]
        self.dates = [(p, i) for i in self.items if family_of(i.genre) == "date"
                      for p in _date_patterns(datetime.date.fromisoformat(i.key))]
        self.amounts = {i.key: i for i in self.items if family_of(i.genre) == "amount"}
        self.glued = [("".join(p), i) for i in self.items if family_of(i.genre) == "name" and len(i.words) > 1
                      for p in (list(i.words), list(i.words)[::-1]) if len("".join(p)) >= 8 and not foreign(i.raw)]
        for i in self.items:                             # « 张三 » for « 张 三 », a hyphen not read in Hebrew
            for a, b in itertools.combinations(range(len(i.words) + 1), 2) if foreign(i.raw) else ():
                some = list(i.words)[a:b]
                for glued in {"".join(p) for p in (some, some[::-1])} if len(some) > 1 else ():
                    if len(glued) >= (2 if _DENSE.search(glued) else 5):
                        self.glued += [(g, i) for g in ({glued, glued[::-1]} if RTL.search(glued) else {glued})]

    def _char(self, c: str) -> str:
        c = c.lower()
        if self.loose and c in self._LOOSE:
            return "[" + re.escape(self._LOOSE[c]) + "]"
        return re.escape(c)

    def _code(self, item: Item) -> re.Pattern:
        key, digits = item.key, item.key.isdigit()
        sep = _WIDE if len(key) >= 20 else _SEP
        body = sep.join(self._char(c) for c in key)
        if item.genre == "telephone" and len(key) == 10 and key[0] == "0":
            rest = _SEP.join(self._char(c) for c in key[1:])
            return re.compile(r"(?<!\d)(?:(?:\+|00) ?33[\s.\-]*(?:\(0\))?[\s.\-]*|0" + _SEP + ")" + rest + r"(?!\d)")
        if digits and item.genre not in ("rib", "nir", "carte"):
            body = r"(?:0" + _SEP + ")*" + body
        if len(key) >= (7 if digits else 12):            # long enough to be itself inside a longer one
            return re.compile(body)
        boxed = r"[\s|]{1,7}".join(self._char(c) for c in key)            # one digit per box
        body = f"(?:{body}|{boxed})"
        edge = r"\d" if digits else "a-z0-9"
        return re.compile(rf"(?<![{edge}])(?<!\d[.,]){body}(?![{edge}])(?![.,]\d)")

    @staticmethod
    def _text(item: Item) -> re.Pattern:
        words = item.key.split()
        bodies = [words] + ([[w[::-1] for w in words[::-1]]] if RTL.search(item.key) else [])
        body = "|".join(r"[\W_]{0,5}".join(re.escape(w) for w in some) for some in bodies)
        if _DENSE.search(item.key):
            return re.compile(body)
        return re.compile(r"(?<![^\W_])(?:" + body + r")(?![^\W_])")

    # -- names --

    def _names(self, flat: str, at: list[int], text: str) -> list[Hit]:
        found = []
        for m in itertools.chain(*(p.finditer(flat) for p in (self.name, self.dense) if p)):
            form, source = re.sub(r"[\W_]", "", m.group()), text[at[m.start()]:at[m.end() - 1] + 1]
            word = self._whose(form, flat, *m.span())
            if form != word and not _capital(source[0]):
                continue                                 # « толстым », an adjective
            letters = "".join(c for c in source if c.isalpha())
            if "\n" in m.group() and "-" not in m.group() and not (letters.isupper() or letters[:1].isupper()
                                                                   and letters[1:].islower() or foreign(letters)):
                continue                                 # two words that follow each other
            found.append((m.start(), m.end(), word))
        damaged = self._damaged(flat, [f for f in found if f[2]])        # before the part of it that reads whole
        found = [f for f in found if f[2] or not any(f[0] < e and s < f[1] for s, e, _w in damaged)] + damaged
        found = sorted(found + self._stuck(flat, at, text, found))
        if self.loose:
            found += self._near(flat, found)
        shaped = self._shaped(flat, at, text, found)     # before a name proposed from what is misread there
        found = sorted([f for f in found if not any(f[0] < e and s < f[1] for s, e, _w in shaped)] + shaped)
        some = next(iter(self.words), "")                # the row it counts for, when its letters are damaged
        hits = [Hit(self.words[self.nearest.get(re.sub(r"[\W_]", "", flat[s:e]), some)][0], s, e, [(s, e, NOBODY)])
                for s, e, w in found if not w]
        groups: list[list[tuple[int, int, str]]] = []
        for word in found:
            if not word[2]:
                continue
            if groups:
                last = groups[-1][-1]
                between = flat[last[1]:word[0]]
                if re.fullmatch(r"(?:[\s.,_'\-/·・]{1,6}|(?:[\s'\-]+(?:de|du|des|la|le|d|van|von|el|ben)){1,2}[\s'\-]+)",
                                between) and self._together(groups[-1], word):
                    groups[-1].append(word)
                    continue
                if self._inner(between, text[at[last[1]]:at[word[0]]]) and self._together(groups[-1], word):
                    groups[-1].append(word)
                    continue
            groups.append([word])
        for group in groups:
            first = text[at[group[0][0]]]
            alone = len(group) == 1
            source = text[at[group[0][0]]:at[group[0][1] - 1] + 1]
            titled = alone and _TITLED.search(flat[max(0, group[0][0] - 20):group[0][0]])
            if alone and group[0][2] not in self.latin and not foreign(source) and flat[slice(*group[0][:2])] == group[0][2]:
                continue                                 # « Toma », in Latin letters, is not « Тома »
            if alone and not _capital(first) and not titled and not _in_address(flat, *group[0][:2]) \
                    and (len(group[0][2]) < 4 or group[0][2] in _COMMON | _STOP):
                continue
            if alone and len(group[0][2]) <= 2 and not (source.isupper() or foreign(source) and _capital(first)) and not titled:
                continue
            item = max(self.words[group[0][2]], key=lambda i: sum(w in i.words for _s, _e, w in group))
            tokens = []
            for k, (s, e, w) in enumerate(group):
                owner = item if w in item.words else self.words[w][0]
                new = ("" if k else owner.out) if owner.whole else owner.words[w]
                new = _cased(new, text[at[s]:at[e - 1] + 1]) if not owner.whole else new
                letters = [n for n in range(s, e) if flat[n].isalnum()]
                if len(letters) > 3 and all(b - a > 1 for a, b in zip(letters, letters[1:])):   # one letter per box
                    last = len(letters) - 1
                    tokens += [(n, n + 1, new[j:] if j == last else new[j:j + 1]) for j, n in enumerate(letters)]
                else:
                    tokens.append((s, e, new))
            tokens = self._between(item, group, tokens, flat, at, text)
            if foreign(item.raw):
                tokens = self._initials(item, group, tokens, flat, at, text)
            else:
                tokens = self._ends(item, group, tokens, flat, at, text)
            # the initial before the name: « C. Exemple »
            before = tokens[0][0] == group[0][0] and re.search(r"(?<![a-z0-9])([a-z])(\.? ?)$", flat[max(0, group[0][0] - 4):group[0][0]])
            if before and not foreign(item.raw) and text[at[group[0][0] - len(before.group())]].isupper() and not item.whole:
                start = group[0][0] - len(before.group())
                word = next((w for w in item.words if w[0] == before.group(1)
                             and w not in {g[2] for g in group}), None)      # « M. Jean Martin »: monsieur
                if word and before.group(2):
                    tokens.insert(0, (start, start + 1, item.words[word][:1].upper()))
            hits.append(Hit(item, tokens[0][0], tokens[-1][1], tokens))
        for m in re.finditer(r"\S*@\S*", flat):          # « cexemple@… »
            for word in self.words:
                if len(word) < 5:
                    continue
                for w in re.finditer(re.escape(word), m.group()):
                    start = m.start() + w.start()
                    if not any(h.start <= start < h.end for h in hits):
                        item = self.words[word][0]
                        new = item.out if item.whole else item.words[word]
                        end = start + len(word)
                        hits.append(Hit(item, start, end, [(start, end, re.sub(r"[\W_]", "", fold(new)[0]))]))
        for glued, item in self.glued:
            for m in re.finditer(re.escape(glued), flat):
                new = [new for word, new in item.words.items() if word in glued or word[::-1] in glued]
                hits.append(Hit(item, m.start(), m.end(), [(m.start(), m.end(), (" " if foreign(item.raw) else "").join(
                    new) if not item.whole else item.out)]))
        return hits

    def _inner(self, between: str, source: str) -> list[re.Match]:
        """The initials that are all there is between two words of a name: « Jean P. Martin ». Without a
        capital it is a word (« à »), unless a recognition read it so; « , M. » is a title."""
        if len(between) != len(source) or not re.fullmatch(r"[\s.,\-]{1,3}(?:[^\W_][.,][\s\-]{0,3}|[^\W_][\s\-]{1,3}){1,3}", between) \
                or re.match(r"\s*[,\n]\s*m\b", between):
            return []
        some = list(re.finditer(r"([^\W_])[.,]?", between))
        good = all(source[m.start()].isalpha() and _capital(source[m.start()]) or self.loose and len(m.group()) > 1 for m in some)
        return some if good else []

    def _between(self, item: Item, group: list, tokens: list, flat: str, at: list[int], text: str) -> list:
        """``tokens`` with the initials that stand inside the name: each takes the initial of the
        replacement of its word, or goes when the row does not know what it is short for."""
        left = [w for w in item.words if w not in {g[2] for g in group}]
        for (_s, end, _w), (start, _e, _w2) in zip(group, group[1:]):
            for m in self._inner(flat[end:start], text[at[end]:at[start]]):
                word = next((w for w in left if w[0] == m.group(1)), None)
                if word and not item.whole:
                    left.remove(word)
                    tokens = [*tokens, (end + m.start(), end + m.start() + 1, item.words[word][:1].upper())]
                else:                                    # with the blank before it
                    blank = len(flat[:end + m.start()]) - len(flat[:end + m.start()].rstrip(" -"))
                    tokens = [*tokens, (end + m.start() - blank, end + m.end(), "")]
        return sorted(tokens, key=lambda t: t[0])

    def _ends(self, item: Item, group: list, tokens: list, flat: str, at: list[int], text: str) -> list:
        """``tokens`` with the initials at an end of the name, one of which the row does not know: « Martin,
        Jean P. », « J. P. Martin ». After one word alone, they may be of somebody else."""
        if item.whole:
            return tokens
        left = [w for w in item.words if w not in {g[2] for g in group}]
        start, end = group[0][0], group[-1][1]

        def taken(base: int, chain: str) -> list:
            out = []
            for m in re.finditer(r"([^\W\d_])\.[ \-]*", chain):
                if not _capital(text[at[base + m.start()]]):
                    return []
                word = next((w for w in left if w[0] == m.group(1)), None)
                if word:
                    left.remove(word)
                    out.append((base + m.start(), base + m.start() + 1, item.words[word][:1].upper()))
                else:
                    out.append((base + m.start(), base + m.end(), ""))
            return out

        before = re.search(r"(?<![^\W_])(?:[^\W\d_]\.[ \-]{0,2}){2,3}$", flat[max(0, start - 14):start])
        if before and any(w[0] in re.findall(r"[^\W\d_]", before.group()) for w in left):
            tokens = [*taken(start - len(before.group()), before.group()), *tokens]
        after = re.match(r"((?:[ \-]{1,2}(?!m\.)[^\W\d_]\.){1,3})(?![^\W_])", flat[end:end + 14]) if len(group) > 1 else None
        if after:
            tokens = [*tokens, *((s - 1, e, new) if not new else (s, e, new) for s, e, new in taken(end, after.group(1)))]
        return tokens

    def _initials(self, item: Item, group: list, tokens: list, flat: str, at: list[int], text: str) -> list:
        """``tokens`` with the initials beside a name of another alphabet: « И. П. Щукарев », « Щукарев
        И. П. ». Each takes the replacement of its word, whole."""
        left = [w for w in item.words if w not in {g[2] for g in group}]
        start, end = group[0][0], group[-1][1]

        solid = [re.sub(r"[\W_]", "", flat[s:e]) for s, e, _w in group]
        shape = bool(item.seems) and any(w not in self.forms for w in solid)

        upper = text[at[start]:at[end - 1] + 1].isupper()

        def owner(m: re.Match | None, k: int, dot: bool = True) -> str | None:
            if not m or not _capital(text[at[k]]) or not dot and upper:
                return None
            if shape and left and dot:                           # read by its shape: « H. Merpos »
                return left.pop(0)
            word = next((w for w in left if w == m.group(1)), None) or next((w for w in left if w[0] == m.group(1)), None)
            if word:
                left.remove(word)
            return word

        while word := owner(m := re.search(r"(?<![^\W_])([^\W\d_])([.'\u05f3][ \n]?| )$", flat[max(0, start - 4):start]),
                            start - len(m.group()) if m else 0):
            here, dot = start - len(m.group()), not m.group(2).isspace()
            space = "" if m.group(2)[-1] in " \n" else " "
            tokens = [(here, here + 1 + dot, "" if item.whole else item.words[word] + space), *tokens]
            start = here
        while word := owner(m := re.match(r",?[ \n]{0,2}([^\W\d_])(\.|(?![^\W_]|['\u2019]))", flat[end:end + 6]),
                            end + m.start(1) if m else 0, bool(m and m.group(2))):
            here, stop = end + m.start(1), end + m.end()
            before, after = "" if m.start(1) else " ", " " if flat[stop:stop + 1].isalnum() else ""
            tokens = [*tokens, (here, stop, "" if item.whole else before + item.words[word] + after)]
            end = stop
        return tokens

    def _damaged(self, flat: str, found: list) -> list:
        """The words written from the right where the file does not say the letters of a ligature:
        « ا?ع?ي » for « العلي »."""
        out = []
        words = sorted((w for w in self.forms if len(w) >= 3 and RTL.search(w)), key=lambda w: not self.forms[w])
        for m in re.finditer(r"[^\s,;:()]+", flat) if words else ():
            known = RTL.findall(m.group())
            if len(known) < 2 or not re.search(r"[a-z\ufffd\ue000-\uf8ff]", m.group()) \
                    or any(s < m.end() and m.start() < e for s, e, _w in found):
                continue
            shape = "".join(re.escape(p) if RTL.match(p) else ".{1,4}" for p in re.findall(
                RTL.pattern + "|" + RTL.pattern.replace("[", "[^", 1) + "+", m.group()))
            word = next((w for w in words if 2 * len(known) >= len(w) and re.fullmatch(shape, w)), None)
            if word:
                out.append((*m.span(), self.forms[word]))
        return out

    def _stuck(self, flat: str, at: list[int], text: str, found: list) -> list:
        """The names glued to something else: « MmeEXEMPLE », « cexemple », « EXEMPLE14328 »."""
        taken = [(s, e) for s, e, _w in found]
        out = []
        for word in self.words:
            other = foreign(word) or any(foreign(i.raw) for i in self.words[word])
            if len(word) < (3 if other else 4) or _DENSE.search(word):
                continue
            for m in re.finditer(re.escape(word), flat):
                s, e = m.span()
                if any(s < b and a < e for a, b in taken):
                    continue
                letter = r"[^\W\d_]" if other else "[a-z]"
                before = re.search(letter + "*$", flat[max(0, s - 20):s]).group()
                after = re.match(letter + "*", flat[e:e + 20]).group()
                left = not before or before in _PROCLITICS or before in _TITLES | _PARTICLES or before in self.words \
                    or (text[at[s]].isupper() and text[at[s - 1]].islower()) \
                    or (len(before) <= 2 and len(word) >= 5 and word not in _COMMON)
                right = not after or after in self.words or (text[at[e]].isupper() and text[at[e - 1]].islower()) \
                    or (text[at[e]].islower() and text[at[e - 1]].isupper() and e - s > 1 and text[at[e - 2]].isupper()) \
                    or (len(after) == 1 and len(word) >= 5 and word not in _COMMON)
                if left and right:
                    if other:                            # no letter is left beside the name
                        s -= len(before) if len(before) <= 2 and before not in _PROCLITICS else 0
                        e += len(after) if len(after) == 1 else 0
                    out.append((s, e, word))
                    taken.append((s, e))
        return out

    def _whose(self, form: str, flat: str, start: int, end: int) -> str:
        """The word that ``form`` is; when two rows have one, the words beside it tell (« Петра Иванова »
        beside a row « Иванова Анна »)."""
        some = self.shared.get(form)
        if some:
            near = [m.group(1) for m in (re.search(r"([^\W_]+)[\s.,]{1,3}$", flat[max(0, start - 30):start]),
                                         re.match(r"[\s.,]{1,3}([^\W_]+)", flat[end:end + 30])) if m]
            near = {self.forms.get(w) for w in near} - {None, ""}
            fits = [w for w in some if any(near & (i.words.keys() - {w}) for i in self.words[w])]
            if len(fits) == 1:
                return fits[0]
        return self.forms[form]

    def _together(self, group: list, word: tuple) -> bool:
        # two words of one row, or two family names side by side (« Exemple Modèle »)
        return any(word[2] in i.words for w in group for i in self.words[w[2]])

    def _like(self, k: int, solid: str) -> dict[str, float]:
        """How much ``solid`` looks like the readings of each word of the row ``k``, from a half up."""
        kept = self.likes.get((k, solid))
        if kept is None:
            kept = self.likes[(k, solid)] = {}
            match = difflib.SequenceMatcher(None, "", solid)
            for shape, word in self.items[k].seems.items():
                if abs(len(shape) - len(solid)) <= 3:
                    match.set_seq1(shape)
                    if match.real_quick_ratio() >= 0.5 and match.quick_ratio() >= 0.5 and (score := match.ratio()) >= 0.5:
                        kept[word] = max(score, kept.get(word, 0.0))
        return kept

    def _shaped(self, flat: str, at: list[int], text: str, found: list) -> list:
        """In a picture, the words of a name of another alphabet: what is read there looks like what the
        recognition reads of their shapes. A long word is enough; a short one, that may be a Latin name
        (« Анна » is read « Anna »), needs another of the name beside it. What stands beside a word of
        the name and is no word at all goes with it; a plain word (« Vernolle ») never does."""
        out: list[tuple[int, int, str]] = []
        ordinary = _STOP | _TITLES | _PARTICLES | _FIRST | _COMMON
        tokens: list | None = None
        for n, item in enumerate(self.items):
            if not item.seems:
                continue
            if tokens is None:
                tokens = [(m, re.sub(r"[\W_]", "", m.group())) for m in re.finditer(r"[^\s,;:()\-]*[^\s,;:().\-]", flat)]
                tokens = [(m, solid) for m, solid in tokens if len(re.sub(r"\d", "", solid)) > 1]
            taken = {s: w for s, _e, w in [*found, *out] if w in item.words}
            mine = {k: taken[m.start()] for k, (m, _s) in enumerate(tokens) if m.start() in taken}

            def beside(k: int) -> list[int]:
                return [j for j in (k - 1, k + 1) if 0 <= j < len(tokens) and re.fullmatch(
                    r"[\s.\-]{1,4}", flat[tokens[min(j, k)][0].end():tokens[max(j, k)][0].start()])]

            for k, (m, solid) in enumerate(tokens):
                if k in mine or len(solid) < 4 or solid in ordinary:
                    continue
                score, word = max(((v, w) for w, v in self._like(n, solid).items()), default=(0.0, ""))
                if score == 1 and len(solid) >= 5 or self.loose and score >= 0.75 and len(solid) >= 6 \
                        or (score == 1 or self.loose and score >= 0.75) and any(
                            w != word for j in beside(k) for w in self._like(n, tokens[j][1])):
                    mine[k] = word
                    out.append((*m.span(), word))
            todo = list(mine)
            while todo:
                k = todo.pop()
                for other in beside(k):
                    m, solid = tokens[other]
                    left = [w for w in item.words if len(w) > 1 and w not in {mine.get(j) for j in range(k - 4, k + 5)}]
                    if other in mine or not left or solid in ordinary:
                        continue
                    score, word = max(((v, w) for w, v in self._like(n, solid).items() if w in left), default=(0.0, ""))
                    if not word and self.loose and not _plain(text[at[m.start()]:at[m.end() - 1] + 1]):
                        word = min(left, key=lambda w: abs(len(w) - len(solid)))
                        word = word if abs(len(word) - len(solid)) <= 3 else ""
                    if word:
                        mine[other] = word
                        out.append((*m.span(), word))
                        todo.append(other)
        return out

    def _near(self, flat: str, found: list) -> list:
        """The words one letter away from a long word of a name, as the recognition misreads."""
        taken = {s for s, _e, _w in found}
        long_ones = [w for w in self.forms if len(w) >= 6 and not foreign(w)]
        out = []
        if long_ones:
            for m in re.finditer(r"[a-z0-9|]{5,}", flat):
                if m.start() in taken:
                    continue
                for word in long_ones:
                    if abs(len(word) - len(m.group())) <= 1 and _one_apart(word, m.group()):
                        out.append((m.start(), m.end(), self.forms[word]))
                        break
        return out

    # -- all --

    def hits(self, text: str, protected=None) -> list[Hit]:
        """The occurrences in ``text``, the longest kept where two overlap. ``protected(place)``
        tells the places of ``text`` that no number may take."""
        flat, at = fold(text)
        found = self._names(flat, at, text) if self.words else []
        days = [m.span() for m in _DATE.finditer(flat) if _day(m)] if self.codes else []
        for pattern, item in self.codes:
            for m in pattern.finditer(flat):
                if m.end() == m.start():
                    continue
                if item.key.isdigit() and len(item.key) < 10 and not _labelled(flat, m.start()):
                    number = m.group()
                    if number[0] != "0" and (_PRICED.match(flat, m.end()) or _UNITS.match(flat, m.end()) or (
                            " " in number and re.match(r",\d{2}(?!\d)", flat[m.end():]))):
                        continue                         # an amount, a number of shares
                    if len(item.key) < 6 and any(s <= m.start() and m.end() <= e for s, e in days):
                        continue                         # the year of a date
                found.append(Hit(item, m.start(), m.end(), self._poured(item, flat, m)))
        for pattern, item in self.texts:
            for m in pattern.finditer(flat):
                new, source = item.out, text[at[m.start()]:at[m.end() - 1] + 1]
                if item.genre == "adresse" and source.isupper():       # « 12 RUE DES LILAS »
                    new = _cased(new, source)
                found.append(Hit(item, m.start(), m.end(), _verbatim(new, flat, m)))
        for pattern, item in self.dates:
            for m in pattern.finditer(flat):
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}", item.out):
                    tokens = _dated(datetime.date.fromisoformat(item.out), m, lambda s, e: text[at[s]:at[e - 1] + 1])
                else:
                    tokens = _verbatim(item.out, flat, m)
                found.append(Hit(item, m.start(), m.end(), tokens))
        if self.amounts:
            for m in _AMOUNT.finditer(flat):
                item = self.amounts.get(_money(m))
                if item and (m.group("d") or _CURRENCY.match(flat, m.end())) and not _NOT_MONEY.match(flat, m.end()):
                    found.append(Hit(item, m.start("n"), m.end(), [(m.start("n"), m.end(), _amount_like(item.out, m))]))
        kept: list[Hit] = []
        for hit in sorted(found, key=lambda h: (h.start - h.end, h.start)):
            if protected and family_of(hit.item.genre) in ("code", "amount") and all(
                    protected(at[k]) for k in range(hit.start, hit.end) if flat[k].isalnum()):
                continue
            rest = [t for t in hit.tokens if not any(t[0] < k.end and k.start < t[1] for k in kept)]
            if not rest:
                continue
            if len(rest) < len(hit.tokens):              # what the longer one leaves still goes
                rest = [(s, e, "") for s, e, _new in rest]
            kept.append(Hit(hit.item, rest[0][0], rest[-1][1], rest))
        back = []
        for hit in sorted(kept, key=lambda h: h.start):
            tokens = [(at[s], _end(text, at[e - 1] + 1), new) for s, e, new in hit.tokens]
            back.append(Hit(hit.item, tokens[0][0], tokens[-1][1], tokens))
        return back

    def _poured(self, item: Item, flat: str, m: re.Match) -> list[tuple[int, int, str]]:
        """The replacement of a code in the groups of the one found, when both count as many
        characters; else as it is written."""
        new = re.sub(r"[^A-Za-z0-9]", "", item.out)
        chars = [k for k in range(m.start(), m.end()) if flat[k].isalnum() or flat[k] == "|"]
        if len(new) != len(chars):
            if item.genre == "telephone" and len(chars) in (11, 12, 13) and new.startswith("0"):
                new = "".join(flat[k] for k in chars[: len(chars) - 9]) + new[1:]
            if len(new) != len(chars):
                return _verbatim(item.out, flat, m)
        tokens: list[tuple[int, int, str]] = []
        for k, c in zip(chars, new):
            if tokens and tokens[-1][1] == k:
                tokens[-1] = (tokens[-1][0], k + 1, tokens[-1][2] + c)
            else:
                tokens.append((k, k + 1, c))
        return tokens


def _groups(flat: str, m: re.Match) -> list[tuple[int, int]]:
    return [(m.start() + g.start(), m.start() + g.end()) for g in re.finditer(r"\S+", flat[m.start():m.end()])]


def _verbatim(new: str, flat: str, m: re.Match) -> list[tuple[int, int, str]]:
    """The replacement whole at the start of what is found."""
    return [(s, e, new if k == 0 else "") for k, (s, e) in enumerate(_groups(flat, m))]


def _amount_like(out: str, m: re.Match) -> str:
    """The amount ``out`` (« 1001.00 ») written as the one found."""
    value = key_of("montant", out)
    if not value:
        return out
    whole, cents = value.split(".")
    between = re.search(r"\d([ .'])\d{3}", m.group("n"))
    if between or (len(whole) > 3 and len(m.group("n")) <= 3):
        sep = between.group(1) if between else " "
        whole = f"{int(whole):,}".replace(",", sep)
    return whole + ((m.group("c") + cents) if m.group("d") else "")


def _one_apart(a: str, b: str) -> bool:
    """One letter added, missing or wrong between ``a`` and ``b``."""
    if a == b:
        return True
    k = 0
    while k < min(len(a), len(b)) and a[k] == b[k]:
        k += 1
    if len(a) == len(b):
        return a[k + 1:] == b[k + 1:]
    return a[k + 1:] == b[k:] if len(a) > len(b) else a[k:] == b[k + 1:]


def pieces_of(page: PageText, places: list, tokens: list[tuple[int, int, str]]) -> tuple[list[list], set]:
    """``tokens`` of a view of ``page`` as [line, start, end, new text], one per line they run over, and
    the places they cover."""
    pieces: list[list] = []
    covered: set[tuple[int, int]] = set()
    for start, end, new in tokens:
        here = [places[k] for k in range(start, end) if places[k] is not None]
        by_line: dict[int, list[int]] = {}
        for line, k in here:
            by_line.setdefault(line, []).append(k)
        covered |= set(here)
        for j, (line, ks) in enumerate(by_line.items()):
            piece = new if j == 0 else ""
            if pieces and pieces[-1][0] == line and piece and pieces[-1][3]:
                between = page.lines[line].text[pieces[-1][2]:min(ks)]
                pieces[-1][3] += between + piece
                pieces[-1][2] = max(ks) + 1
            elif pieces and pieces[-1][0] == line:
                pieces[-1][3] += piece
                pieces[-1][2] = max(ks) + 1
            else:
                pieces.append([line, min(ks), max(ks) + 1, piece])
    return pieces, covered


def page_hits(page: PageText, finder: Finder) -> list[tuple[Hit, list[tuple[int, int, int, str]]]]:
    """The occurrences of a page, each with its pieces (line, start, end, new text), one per line
    it runs over. Both readings of the page count; one found by both comes once."""
    kept = _protected(page)
    taken: set[tuple[int, int]] = set()
    out = []
    for text, places in page.views:
        for hit in finder.hits(text, lambda k: places[k] in kept):
            pieces, covered = pieces_of(page, places, hit.tokens)
            if not covered or covered <= taken:
                continue
            if covered & taken:                          # a part is new: it goes, nothing is written
                pieces = [[line, k, k + 1, ""] for line, k in sorted(covered - taken)]
            taken |= covered
            out.append((hit, [tuple(p) for p in pieces]))
    return out


def rests(page: PageText, items: list[Item]) -> set[str]:
    """The rows whose letters or digits still follow each other in ``page``, whatever stands around or
    between them: a last look that shares no rule with ``Finder``. Not all are leaks (« Martinique »
    holds « Martin »; a number of shares may have the digits of an account): they are for the user."""
    kept = _protected(page)
    out: set[str] = set()
    for text, places in page.views:
        flat, at = fold(text)
        solid = [k for k in range(len(flat)) if flat[k].isalnum() and places[at[k]] not in kept]
        tight = "".join(flat[k] for k in solid)
        for item in items:
            family = family_of(item.genre)
            if foreign(item.raw) and family in ("name", "text"):
                some = [w for w in item.key.split() if len(w) >= (2 if _DENSE.search(w) else 3)]
                some += [w[2:] for w in some if w.startswith("ال") and len(w) >= 6]
                # the stem of a name that has endings, where a word starts
                stems = [w[:-2] if len(w) >= 7 else w[:-1] for w in some if len(w) >= 5 and not RTL.search(w) and not _DENSE.search(w)]
                if any(w in tight or RTL.search(w) and w[::-1] in tight for w in some) \
                        or any(re.search(r"(?<![^\W_])" + re.escape(w), flat) for w in stems):
                    out.add(item.row)
                continue
            keys = [w for w in item.words if len(w) >= 5 and w not in _COMMON | _STOP] if family == "name" else \
                [re.sub(r"[^a-z0-9]", "", item.key.casefold())]
            if family == "text" and any(len(w) >= 5 and w.isalpha() and w not in _STOP | _COMMON and re.search(
                    rf"(?<![a-z0-9]){w}(?![a-z0-9])", flat) for w in item.key.split()):
                out.add(item.row)                        # a word of an address, elsewhere on its own
            if family == "date":
                day = datetime.date.fromisoformat(item.key)
                keys = [f"{day:%d%m%Y}", f"{day:%Y%m%d}"]
            if family != "amount" and any(len(k) >= (5 if family == "name" else 7) and k in tight for k in keys):
                out.add(item.row)
    return out


def _solid(text: str) -> str:
    """``text`` without case nor signs: a reading of its own, that shares nothing with ``fold``."""
    flat = unicodedata.normalize("NFKD", text).casefold()
    return "".join(c for c in flat if unicodedata.category(c) not in ("Mn", "Mc", "Me", "Cf", "Cc") and c != "ـ" or c in "\n\t")


def tokens_of(texts: Iterable[str]) -> set[str]:
    return {t for text in texts for t in re.findall(r"[^\W_]+", _solid(text))}


def pieces_left(texts: list[str], items: list[Item], before: list[str]) -> str | None:
    """The row of a value a piece of which is still in the ``texts`` of the copy, word by word: a
    word of another alphabet as it was, or a word that the document did not have (its texts ``before``)
    and that is a part of one of the value. A word of an address that also stood elsewhere is not one:
    ``rests`` tells it."""
    views, were = [_solid(t) for t in texts], [_solid(t) for t in before]
    new = tokens_of(texts) - tokens_of(before)
    given = tokens_of(new for i in items for new in (i.out, *i.words.values())) | {*_MONTHS, *tokens_of([NOBODY])}
    for item in items:
        if family_of(item.genre) not in ("name", "text"):
            continue
        elsewhere: list[str] = []
        if family_of(item.genre) == "text" and foreign(item.raw):
            value = re.compile(r"[\W_]*".join(map(re.escape, re.findall(r"[^\W_]+", _solid(item.raw)))))
            elsewhere = [value.sub(" ", view) for view in were]
        for word in tokens_of([item.raw or item.key]):
            both = {word, word[::-1]} if RTL.search(word) else {word}
            if any(w in view for w in both for view in elsewhere):
                continue
            if not foreign(word):
                if len(word) >= 4 and word not in _STOP | _COMMON and any(
                        3 <= len(t) < len(word) and t.isalpha() and (word.startswith(t) or word.endswith(t))
                        and t not in given | _STOP | _COMMON | _TITLES | _PARTICLES for t in new):
                    return item.row
            elif _DENSE.search(word):
                if not _brief(word) and any(word in re.sub(r"\s", "", view) for view in views):
                    return item.row
            else:
                whole = len(word) >= (4 if word.upper() != word else 2)
                if whole and any(re.search(rf"(?<![^\W_]){w}(?![^\W_])", view) for w in both for view in views):
                    return item.row
                for t in new - given:
                    rest = "".join(c for c in t if _OTHER.match(c))
                    if rest and rest not in _PROCLITICS and any(rest in w for w in both):
                        return item.row
    return None


# ---- what a document holds --------------------------------------------------------------------

_TITLES = frozenset("m mr mme mlle mm monsieur madame mademoiselle messieurs mesdames me maitre dr docteur pr "
                    "professeur mrs ms".split())
_PARTICLES = frozenset("de du des la le les van von der den el al ben bin et ou d l".split())
_FEMALE = frozenset("mme mlle madame mademoiselle mesdames mrs ms".split())
_STOP = frozenset(
    "votre vos notre nos releve releves compte comptes contrat contrats banque banques bancaire assurance assurances "
    "vie societe monsieur madame mademoiselle date dates page pages total totaux situation numero no epargne service "
    "services client clients clientele conseiller conseillere agence nom noms prenom prenoms adresse ville pays "
    "titulaire titulaires souscripteur souscripteurs beneficiaire beneficiaires assure assures nee ne janvier fevrier "
    "mars avril mai juin juillet aout septembre octobre novembre decembre lundi mardi mercredi jeudi vendredi samedi "
    "dimanche montant montants valeur valeurs solde soldes operation operations virement virements prelevement "
    "prelevements carte cartes cheque cheques credit debit euro euros eur livret livrets placement placements fonds "
    "actions obligations support supports performance performances repartition versement versements rachat rachats "
    "frais objet reference references code iban bic rib tel telephone fax mail email courriel siret siren rcs orias "
    "tva capital siege social sa sas sarl sci scpi snc eurl groupe france paris lyon marseille lille bordeaux nantes "
    "toulouse nice strasbourg cedex bp cs tsa avenue rue boulevard place chemin allee impasse route quai cours "
    "general generale generales conditions particulieres information informations document documents annexe tableau "
    "synthese detail details historique arbitrage arbitrages gestion libre pilotee profil prudent equilibre dynamique "
    "unite unites parts part nombre cotation cours isin libelle taux net nette brut brute annuel annuelle mensuel "
    "trimestriel semestriel exercice periode debut fin du au le la les un une des cher chere objet copie original "
    "bonjour merci cordialement signature signatures fait etabli edite emis attestation certificat bulletin avis "
    "imposition fiscal fiscale fiscaux impot impots revenu revenus declaration cotisation cotisations retraite per "
    "perp pea cto patrimoine patrimonial immobilier immobiliere finance finances financier financiere investissement "
    "investissements asset management partners conseil conseils courtage courtier mutuelle prevoyance sante caisse "
    "credit agricole populaire postale mutuel europe monde amerique asie global international emergents responsable "
    "directeur directrice president gerant gerante charge chargee interlocuteur contact votre suivi par ce cette ces "
    "vous nous ils elle il est sont a pour avec sans sur dans plus moins autre autres divers non oui ref n mois annee "
    "naissance usage famille conjoint personne physique morale email internet site web www http https gestionnaire "
    "mandat mandataire notaire heritier heritiers enfant enfants epoux epouse veuf veuve celibataire marie mariee "
    "divorce divorcee nationalite francaise francais profession".split())
_FIRST = frozenset(
    "adele adrien agathe agnes alain albert alexandra alexandre alexis alice alicia aline alix amandine ambre amelie "
    "anais andre andree angele angelique anne annick annie anthony antoine antoinette antonio arlette armand arnaud "
    "arthur astrid aude audrey augustin aurelie aurelien axel baptiste barbara bastien beatrice benedicte benjamin "
    "benoit bernadette bernard berthe bertrand blandine brigitte bruno camille carine carla carole caroline catherine "
    "cecile cedric celia celine chantal charles charlotte chloe christelle christian christiane christine christophe "
    "claire clara claude claudette claudine clemence clement clementine colette constance coralie corinne cyril damien "
    "daniel daniele danielle david deborah delphine denis denise didier dominique dorothee edith edouard elena eliane "
    "elisabeth elise elodie eloise emile emilie emma emmanuel emmanuelle enzo eric estelle esther ethan etienne eugene "
    "eva evelyne fabien fabienne fabrice fanny fatima felix fernand florence florent florian france francine francis "
    "francois francoise franck frederic frederique gabriel gabrielle gael gaelle gaston genevieve georges georgette "
    "gerald gerard germaine ghislaine gilbert gilberte gilles ginette gisele gregory guillaume gustave guy gwenaelle "
    "hector helene henri henriette herve hubert hugo hugues ines irene isabelle jacqueline jacques jean jeanne "
    "jeannine jennifer jeremy jerome jessica joel joelle joseph josette josiane jules julia julie julien juliette "
    "justine karim karine katia kevin laetitia laura laure laurence laurent lea leo leon leonie lena liliane lina lionel "
    "lisa loic louis louise luc lucas lucette lucie lucien lucienne ludovic lydia lydie madeleine magali manon marc "
    "marcel marcelle margaux margot marguerite maria marianne marie marina marine marion marthe martine mathias "
    "mathieu mathilde matthieu maud maurice maxence maxime melanie melissa michael michel michele micheline mireille "
    "mohamed monique morgane muriel myriam nadege nadia nadine nathalie nathan nicolas nicole noel noelle noemie "
    "odette odile olivia olivier oceane pascal pascale patrice patricia patrick paul paule paulette pauline philippe "
    "pierre pierrette quentin rachel raphael raymond raymonde rebecca regine regis remi renaud rene renee richard "
    "robert roger roland rolande romain romane rosalie rose sabine sabrina samuel sandra sandrine sarah sebastien "
    "serge severine simon simone solange solene sonia sophie stephane stephanie suzanne sylvain sylvie tanguy theo "
    "theodore therese thibault thierry thomas tiphaine tristan valentin valentine valerie vanessa veronique victor "
    "victoire vincent violette virginie viviane william xavier yann yannick yasmine yolande yves yvette yvonne zoe".split())
_WORD = re.compile(r"[^\W\d_](?:[^\W\d_]|['’\-\u0300-\u036f\u0591-\u05c7\u064b-\u065f])*")
_CIVIL = re.compile(r"(?<![a-z0-9])(?:m\.?|mr\.?|mrs\.?|mme\.?|mlle\.?|mm\.?|monsieur|madame|mademoiselle|messieurs|"
                    r"mesdames|maitre|me|dr\.?|docteur|pr\.?|professeur)"
                    r"(?: (?:et|ou|&) (?:m\.?|mr\.?|mme\.?|mlle\.?|monsieur|madame|mademoiselle))?(?= )")
_ADVISER = re.compile(r"conseill|interlocut|gestionnaire|votre contact|chargee? d|banquier|courtier|directeur|"
                      r"directrice|suivi par|redige par|dossier suivi|votre agent|signataire|responsable")
_NAME_LABEL = re.compile(
    r"(?<![a-z])(?:nom(?: et| ,|/)? ?(?:prenoms?)?(?:\(s\))?|prenoms?(?:\(s\))?(?: et)?(?: nom)?|nom d'usage|nom de naissance|"
    r"nom de famille|(?:co-?)?titulaires?|(?:co-?)?souscripteurs?|(?:co-?)?adherente?s?|assuree?s?|beneficiaires?|"
    r"emetteur|destinataire|donneur d'ordre|representant legal|conjointe?|clients?|locataire|emprunteurs?|"
    r"interlocut(?:eur|rice)|conseill(?:er|ere)|gestionnaire|signataire|suivi par)(?:\(e\))?(?:\(s\))?"
    r"(?: du (?:compte|contrat|foyer))?(?: \d)?(?= ?:|\s{2}|\s*$|\n)")
_NUMBER_LABEL = re.compile(
    r"(?<![a-z])(?:(?:n[o°.]{0,2}|numero|num\.?|ref(?:erence)?\.?|id(?:entifiant)?|code) ?(?:de |du |d')?)?"
    r"(?:comptes?|contrats?|clients?|adhesion|adherent|police|dossier|mandat|rum|abonne|souscription|souscripteur|"
    r"fiscal|foyer|allocataire|matricule|identifiant|personne|assure|plan|pret|carte|livret|pea|cto|sinistre|convention)"
    r"(?:(?: titres?| especes?| courant| cheques?| epargne| support| de depot| joint| bancaire| internet| client"
    r"|-titres| fiscale?| de (?:compte|contrat|client|pret)))*(?: ?(?:n[o°.]{0,2}|numero|num\.?))?(?=[ :\n]|$)"
    r"|(?<![a-z])(?:n[o°]|numero) (?=[\d])")
_NOT_CLIENT = re.compile(r"(?:siren|siret|rcs|orias|capital|isin|tva|naf|ape|acpr|agrement|amf|fax|www)[^\n]{0,25}$")
_STREET = re.compile(
    r"(?<![\d.,])(?!(?:19|20)\d\d,? +clos\b)(?:\d{1,4} ?(?:bis|ter|quater|[a-d](?= ))?,? +)(?:rue|avenue|ave?\.?|boulevard|bd\.?|blvd|place|pl\.?|"
    r"chemin|ch\.?|che|impasse|imp\.?|allees?|all\.?|route|rte|quai|cours|square|sq\.?|passage|villa|residence|"
    r"lotissement|lot\.?|hameau|sentier|esplanade|faubourg|fbg?|clos|voie|ruelle|montee|rond-point|cite|parc|domaine|mail|"
    r"promenade|chaussee|sente|venelle|traverse|cour|galerie|quartier|r\.) [^\n,;]{2,60}")
_POSTAL = re.compile(r"(?<![\d.,a-z])(?:f-? ?)?(?:0[1-9]|[1-8]\d|9[0-8])(?: ?\d{3}) +[a-z][a-z' \-]{1,40}(?: cedex(?: \d{1,2})?)?"
                     r"(?![a-z])")
_NOT_TOWN = re.compile(r"\d{3} +(?:eur|euros?|parts?|titres?|actions?|unites?|uc|points?|de|du|au|a|et|le|la|clients?|"
                       r"personnes?|assures?|adherents?|fois|km)\b")
_PLACE = re.compile(r"^(?:appt?\.?|appartement|bat\.?|batiment|escalier|esc\.?|etage|residence|res\.?|immeuble|bp|cs|tsa|"
                    r"lieu[ -]dit|chez|c/o|porte|hall|entree|lot|villa|le|la|les|domaine|tour)\b")
_BORN = re.compile(r"(?<![a-z])(?:nee?|ne\(e\)|naissance|naiss\.?)(?![a-z])")
_CARD = re.compile(r"(?<!\d)(?:\d{4}[ \-]){3}\d{4}(?!\d)")
_RIB = re.compile(r"(?<![a-z0-9])\d{5}\s{1,6}\d{5}\s{1,6}(?=[a-z0-9]*\d{4})[a-z0-9]{11}\s{1,6}\d{2}(?![a-z0-9])")
_IBAN_LIKE = re.compile(r"(?<![a-z0-9])[a-z]{2}\d{2}(?:[ \n]{0,2}[a-z0-9]{4}){3,7}(?:[ \n]{0,2}[a-z0-9]{1,3})?(?![a-z0-9])")


@dataclass
class Found:
    genre: str
    value: str
    key: str
    order: tuple


def _name_words(line: str, start: int, most: int = 5) -> tuple[int, int] | None:
    """The span of the name that starts at ``start`` of ``line``: words with a capital, « de »
    and « la » between them, up to a word that is no name."""
    end, kept, at = start, 0, start
    while kept < most:
        gap = re.match(r"[ \xa0]?", line[at:])
        m = _WORD.match(line, at + gap.end())
        if not m or (kept and not gap.group()):
            break
        word, flat = m.group(), folded(m.group())
        if flat in _PARTICLES and flat not in ("et", "ou"):
            at = m.end()
            continue
        if not _capital(word[0]) or flat in _STOP or flat in _TITLES:
            break
        kept += 1
        at = end = m.end()
        if line[at:at + 1] == "." and len(word) == 1 and kept > 1:       # « Jean P. Martin »
            at += 1
        elif line[at:at + 1] and line[at] not in " \xa0":
            break
    return (start, end) if kept else None


def _adviser_near(page: PageText, n: int, start: int) -> bool:
    """A word such as « conseiller » before the name on its line or row, or just above it."""
    if _ADVISER.search(folded(page.lines[n].text[:start])):
        return True
    x0, y0, _x1, y1 = page.boxes[n]
    for m, (a0, b0, a1, b1) in enumerate(page.boxes):
        same_row = abs((b0 + b1) - (y0 + y1)) < (y1 - y0) and a1 <= x0 + 1 and x0 - a1 < 200
        above = 0 <= y0 - b1 < 1.2 * (y1 - y0) and abs(a0 - x0) < 60
        if m != n and (same_row or above) and _ADVISER.search(folded(page.lines[m].text)):
            return True
    return False


def _detect_names(page: PageText, add) -> None:
    lines = page.lines

    def found(n: int, start: int, end: int, shown: int | None = None) -> None:
        value = " ".join(lines[n].text[start if shown is None else shown:end].split())
        if words_of(value):
            add("conseiller" if _adviser_near(page, n, start) else "nom", value, n)

    for n, line in enumerate(lines):
        text = line.text
        flat, at = fold(text)
        # « M. », « Madame »
        for m in _CIVIL.finditer(flat):
            begin = at[m.start()]
            if not text[begin].isupper():
                continue
            start = at[m.end() - 1] + 2
            span = _name_words(text, start)
            if span:
                found(n, span[0], span[1], begin)
                rest = re.match(r"\s*$", text[span[1]:])
                below = page.below(n)
                # « Madame Claire » at the end of a line, the family name under it
                if rest and len(words_of(text[span[0]:span[1]])) == 1 and not text[span[0]:span[1]].isupper() \
                        and below is not None and lines[below].block == line.block:
                    more = _name_words(lines[below].text, 0, 2)
                    if more and lines[below].text[more[0]:more[1]].isupper():
                        found(below, *more)
        # « Nom : », « Titulaire », the value beside or under it
        for m in _NAME_LABEL.finditer(flat):
            after = re.match(r"\s*:?\s*", text[at[m.end() - 1] + 1:])
            start = at[m.end() - 1] + 1 + after.end()
            places = [(n, start)] if start < len(text) else []
            if not places:
                places = [(k, 0) for k in (page.right(n), page.below(n)) if k is not None]
            strict = ":" not in flat[m.end():m.end() + 3]
            for k, begin in places:
                span = _name_words(lines[k].text, begin)
                if not span:
                    continue
                value = lines[k].text[span[0]:span[1]]
                words = words_of(value)
                if strict and k != n and not (value.isupper() or _FIRST & set(words)):
                    continue
                if lines[k].text[span[1]:].strip(" .,;:()") and k != n and len(words) < 2:
                    continue
                if _ADVISER.search(m.group()):
                    add("conseiller", " ".join(value.split()), k)
                else:
                    found(k, *span)
                break
        # a known first name beside a name: « Claire EXEMPLE », « EXEMPLE Claire »
        for m in _WORD.finditer(text):
            if not m.group()[0].isupper() or folded(m.group()).split("-")[0] not in _FIRST:
                continue
            span = _name_words(text, m.start(), 4)
            if span and len(words_of(text[span[0]:span[1]])) >= 2:
                found(n, *span)
                continue
            before = re.search(r"([A-ZÀ-ÖØ-Ý][A-ZÀ-ÖØ-Ý'’\-]+) $", text[:m.start()])
            if before and folded(before.group(1)) not in _STOP | _TITLES | _PARTICLES:
                found(n, before.start(1), m.end())


def _detect_addresses(page: PageText, add) -> None:
    for n, line in enumerate(page.lines):
        text = line.text
        flat, at = fold(text)
        for m in _STREET.finditer(flat):
            value = text[at[m.start()]:at[m.end() - 1] + 1]
            value = re.split(r"\s{3,}|\s+(?=(?:F-)?\d{5}\s)", value)[0]
            add("adresse", " ".join(value.split()), n)
        for m in _POSTAL.finditer(flat):
            if _NOT_TOWN.search(m.group()) or _NUMBER_LABEL.search(flat[max(0, m.start() - 30):m.start()]):
                continue
            town = text[at[m.start()]:at[m.end() - 1] + 1]
            words = re.split(r"\s{3,}", town)[0].split()
            keep = [words[0]]
            for w in words[1:]:
                if not (w[0].isupper() or w[0].isdigit() or folded(w) in _PARTICLES | {"sur", "sous", "en", "aux"}):
                    break
                keep.append(w)
            while keep and folded(keep[-1]) in _PARTICLES | {"sur", "sous", "en", "aux"}:
                keep.pop()
            if len(keep) < 2:
                continue
            add("adresse", " ".join(keep), n)
            _address_block(page, n, add)
    _split_addresses(page, add)


def _split_addresses(page: PageText, add) -> None:
    """The addresses of a scan whose number the recognition reads apart from its street, or whose
    postal code from its town, as those written with wide letters: « 20 » « RUE DES LILAS ». A code
    alone is one only under a street."""
    streets = []
    for row in page.rows():
        row = [n for n in row if tuple(page.lines[n].dir) == page.side]      # not the same words read upside down
        for n, m in zip(row, row[1:]):
            one, two, a, b = page.lines[n], page.lines[m], page.boxes[n], page.boxes[m]
            height = a[3] - a[1]
            if not (one.ocr and two.ocr and 0 <= b[0] - a[2] < 4 * height):
                continue
            number, text = one.text.strip(), two.text.strip()
            whole = f"{number} {text}"
            if re.fullmatch(r"\d{1,4}(?: ?(?:bis|ter|quater|[a-d]))?,?", folded(number)):
                if _STREET.match(folded(whole)):
                    add("adresse", re.split(r"\s{3,}", whole)[0], n)
                    streets.append(a)
            elif re.fullmatch(r"\d{5}", number) and text[:1].isupper() and _POSTAL.match(folded(whole)) \
                    and not _NOT_TOWN.search(folded(whole)):
                over = streets + [box for line, box in zip(page.lines, page.boxes) if _STREET.match(folded(line.text))]
                if any(abs(s[0] - a[0]) < 4 and 0 < a[1] - s[1] < 5 * height for s in over):
                    add("adresse", re.split(r"\s{3,}", whole)[0], n)
                    _address_block(page, n, add)


def _address_block(page: PageText, n: int, add) -> None:
    """The lines over the postal code ``n``: the places, then the name of who lives there."""
    x0, y0, _x1, y1 = page.boxes[n]
    height, top = y1 - y0, y0
    over = sorted((m for m, b in enumerate(page.boxes) if b[1] < y0 and abs(b[0] - x0) < 4),
                  key=lambda m: -page.boxes[m][1])
    seen_place = bool(_STREET.search(folded(page.lines[n].text)))
    for m in over[:6]:
        box = page.boxes[m]
        if top - box[3] > 1.4 * height:
            break
        top = box[1]
        text = page.lines[m].text.strip()
        flat = folded(text)
        if _STREET.search(flat):
            seen_place = True
            continue
        if _PLACE.match(flat) and len(flat) < 60 and not flat.endswith("."):
            add("adresse", " ".join(text.split()), m)
            seen_place = True
            continue
        span = _name_words(page.lines[m].text, len(page.lines[m].text) - len(page.lines[m].text.lstrip()))
        words = words_of(text)
        if seen_place and span and 2 <= len(words) <= 5 and not any(c.isdigit() for c in text) \
                and page.lines[m].text[span[1]:].strip() == "" and not set(words) & _STOP:
            add("conseiller" if _adviser_near(page, m, 0) else "nom", " ".join(text.split()), m)
            break


def _detect_numbers(page: PageText, add) -> None:
    kept = _protected(page)
    for text, places in page.views:
        flat, at = fold(text)

        def line_of(k: int) -> int:
            while k < len(places) and places[at[k]] is None:
                k += 1
            return places[at[k]][0] if k < len(places) else 0

        gone = list(flat)

        def take(genre: str, start: int, end: int) -> None:
            add(genre, " ".join(text[at[start]:at[end - 1] + 1].split()), line_of(start))
            hide(start, end)

        def hide(start: int, end: int) -> None:
            for k in range(start, end):
                if gone[k] != "\n":
                    gone[k] = "\0"

        for m in _ISIN.finditer(flat):
            if isin_valid(m.group()):
                hide(*m.span())
        # one blank for several: an IBAN goes on from a line, or a cell, to the next
        some = [k for k in range(len(flat)) if not (flat[k].isspace() and k and flat[k - 1].isspace())]
        tight = "".join(" " if flat[k].isspace() else text[at[k]] for k in some)
        for start, end in structure._iban_spans(tight):
            if gone[some[start]] != "\0":
                take("iban", some[start], some[end - 1] + 1)
        for m in _IBAN_LIKE.finditer("".join(gone)):
            label = flat[max(0, m.start() - 60):m.start()]
            code = re.sub(r"[^a-z0-9]", "", m.group()).upper()
            size, end = structure._IBAN_LENGTHS.get(code[:2], len(code)), m.end()
            if len(code) > size:                         # what follows on the next line
                end = [k for k in range(*m.span()) if flat[k].isalnum()][size - 1] + 1
                code = code[:size]
            if re.search(r"iban|rib|compte", label) or structure._IBAN_LENGTHS.get(code[:2]) == len(code):
                if sum(c.isdigit() for c in code) >= 10:
                    take("iban", m.start(), end)
        for m in _RIB.finditer("".join(gone)):
            take("rib", *m.span())
        for m in structure._NIR.finditer(_plain(gone).upper()):
            code = re.sub(r"\s", "", m.group())
            if structure.nir_valid(code) or re.search(r"secu|nir|insee|immatricul", flat[max(0, m.start() - 60):m.start()]):
                take("nir", *m.span())
        for m in _CARD.finditer("".join(gone)):
            take("carte", *m.span())
        for m in structure._PHONE.finditer(_plain(gone)):
            if not re.search(r"n[o°]|compte|contrat|client", flat[max(0, m.start() - 12):m.start()]):
                take("telephone", *m.span())
        for m in structure._EMAIL.finditer("".join(gone)):
            take("courriel", *m.span())
        for m in _DATE.finditer("".join(gone)):
            if m.group("cd") or _day(m) is None:
                continue
            before = flat[max(0, m.start() - 45):m.start()]
            if _BORN.search(before) and not _DATE.search(before[_last(_BORN, before):]):
                take("naissance", *m.span())
            else:
                hide(*m.span())
        for m in _AMOUNT.finditer("".join(gone)):
            if (m.group("d") or _CURRENCY.match(flat, m.end()) or _NOT_MONEY.match(flat, m.end())) \
                    and not (m.group("d") is None and len(re.sub(r"\D", "", m.group("n"))) >= 9):
                hide(*m.span())
        for k in range(len(gone)):                       # numbers of shares, percentages
            if gone[k] != "\0" and places[at[k]] in kept:
                hide(k, k + 1)
        left = "".join(gone)
        for m in re.finditer(r"(?<![a-z0-9])(?=[a-z0-9.\-/ ]*\d)[a-z]{0,4}[.\-/]?\d[a-z0-9]*(?:[ .\-/]?[a-z]{0,3}\d[a-z0-9]*)*",
                             left):
            code = re.sub(r"[^a-z0-9]", "", m.group())
            digits = sum(c.isdigit() for c in code)
            before = left[max(0, m.start() - 40):m.start()].split("\n")[-1]
            label = _NUMBER_LABEL.search(before) and re.fullmatch(
                r"[ :.()\-]*(?:n[o°.]{0,2}|numero)?[ :.]*", before[_last_end(_NUMBER_LABEL, before):])
            if re.fullmatch(r"(?:19|20)\d\d", code):     # « relevé de compte 2025 »
                continue
            if label and digits >= 4:
                take("compte", *m.span())
            elif digits >= 8 and code.isdigit() and " " not in m.group() \
                    and not _NOT_CLIENT.search(flat[max(0, m.start() - 40):m.start()]):
                take("compte", *m.span())
    # the number under its label, in a column
    for n, line in enumerate(page.lines):
        flat = folded(line.text)
        if any(c.isdigit() for c in flat) or not (m := _NUMBER_LABEL.search(flat)) or len(flat) > m.end() + 6:
            continue
        for k in (page.right(n), page.below(n)):
            if k is None:
                continue
            value = page.lines[k].text.strip()
            code = re.sub(r"[^A-Za-z0-9]", "", value)
            if re.fullmatch(r"[A-Za-z]{0,4}[ .\-/]?[0-9][0-9A-Za-z .\-/]*", value) and sum(c.isdigit() for c in code) >= 4 \
                    and not re.fullmatch(r"(?:19|20)\d\d", code) and not _DATE.search(folded(value)) and len(code) <= 34 and not isin_valid(code):
                add("compte", " ".join(value.split()), k)
                break


def _plain(chars: list[str]) -> str:
    return "".join(" " if c == "\n" else c for c in chars)


def _last(pattern: re.Pattern, text: str) -> int:
    return max((m.start() for m in pattern.finditer(text)), default=0)


def _last_end(pattern: re.Pattern, text: str) -> int:
    return max((m.end() for m in pattern.finditer(text)), default=0)


def _detect_amounts(page: PageText, add) -> None:
    kept, heads = _protected(page), _heads(page)
    for text, places in page.views:
        flat, _at = fold(text)
        for m in _AMOUNT.finditer(flat):
            place = places[_at[m.start("n")]]
            if place is None or place in kept or _NOT_MONEY.match(flat, m.end()):
                continue
            head = heads.get(place[0], "")
            if _CURRENCY.match(flat, m.end()) or (m.group("d") and (_MONEY_HEAD.search(head)
                                                                    or _MONEY_HEAD.search(flat[max(0, m.start() - 40):m.start()].split("\n")[-1]))):
                add("montant", " ".join(text[_at[m.start("n")]:_at[m.end() - 1] + 1].split()), place[0])


_SURE = re.compile(r"(?<!\d)\d{2}/\d{2}/\d{4}(?!\d)|\d,\d{2}(?![0-9])")


def sure(text: str) -> bool:
    """Whether a line was read the right way up without any doubt: it holds a common word, a date or
    an amount. A line on its side gives letters too, but no word."""
    words = re.findall(r"[a-z]+", folded(text))
    known = [w for w in words if len(w) > 1 and (w in _STOP or w in _FIRST)]
    return bool(_SURE.search(text)) or any(len(w) > 3 for w in known) or (
        len(known) > 1 and sum(map(len, known)) >= 0.25 * sum(map(len, words)))


def detect(pages: list[PageText]) -> list[Found]:
    """What identifies someone in ``pages``, each value once, in the order of the pages. A
    proposal: rules on French statements, never certain to be complete."""
    found: dict[tuple[str, str], Found] = {}
    for number, page in enumerate(pages):
        def add(genre: str, value: str, line: int) -> None:
            read = page.lines[line]                      # letters of a scan read the wrong way up
            if read.ocr and tuple(read.dir) != page.side and not (sure(read.text) or any(
                    len(w) > 2 and w in _TITLES for w in folded(read.text).split())):
                return
            value = value.strip(" ,;:.")[:MAX_VALUE]
            if page.lines[line].ocr and family_of(genre) == "name":      # « EXEMPLEa », the space not seen
                value = re.sub(r"(?<=[A-ZÀ-Þ]{3})[a-zà-ÿ](?![\w])", "", value)
            key = key_of(genre, value)
            if not key or len(re.sub(r"\s", "", key)) < 2:
                return
            family = family_of(genre)
            same = (family if family != "code" else "code", key)
            old = found.get(same)
            if old is None:
                found[same] = Found(genre, value, key, (number, page.boxes[line][1], page.boxes[line][0]))
            elif genre == "conseiller" and old.genre == "nom":
                old.genre = "conseiller"

        _detect_names(page, add)
        _detect_numbers(page, add)
        _detect_addresses(page, add)
        _detect_amounts(page, add)
    rows = list(found.values())
    # a name inside a longer one is not a row of its own: its words are replaced with it
    names = [f for f in rows if family_of(f.genre) == "name"]
    sets = {id(f): set(f.key.split()) for f in names}
    drop = {id(f) for f in names for g in names
            if f is not g and (sets[id(f)] < sets[id(g)] or (sets[id(f)] == sets[id(g)] and f.order > g.order))}
    # nor a number inside an address
    order = {k: n for n, k in enumerate(("nom", "conseiller", "compte", "naissance", "adresse", "montant"))}
    rows = [f for f in rows if id(f) not in drop]
    rows.sort(key=lambda f: (order.get(kind_of(f.genre), 9), f.order))
    return rows


# ---- what replaces a value --------------------------------------------------------------------

# first names nobody bears, or nearly: one of an index must not be the true one of another document
_WOMEN = ("Alvane", "Berlane", "Corvine", "Dorane", "Elvine", "Florane", "Galvine", "Hermiane", "Ysoline", "Jolivane",
          "Lorvane", "Mirvane", "Nolvine", "Orliane", "Pervane", "Rosvane", "Silvane", "Talvine", "Ulvine", "Zelvine")
_MEN = ("Alvan", "Berlan", "Corvin", "Doran", "Elvin", "Floran", "Galvin", "Hermian", "Ysolin", "Jolivan", "Lorvan",
        "Mirvan", "Nolvin", "Orlian", "Pervan", "Rosvan", "Silvan", "Talvin", "Ulvin", "Zelvin")
_FAMILY = ("Modèle", "Témoin", "Fictif", "Canevas", "Gabarit", "Maquette", "Croquis", "Prototype", "Patronet",
           "Calquin", "Pochoir", "Motif", "Repère", "Esquisse", "Ebauchon", "Archetype", "Figurant", "Imaginet",
           "Papierin", "Tampon", "Classeur", "Trombone", "Agrafin", "Buvard")
_CONSONANTS, _VOWELS = "bdfglmnprtv", "aeiou"


class Book:
    """The replacement of each value: ``entries`` is what an index keeps (``index_biffage``), a
    dict ``{family, genre, key, value, out}`` each, ``family`` being ``word`` for a word of a
    name. ``known`` says whether a folded text is a word or a number of the documents seen.
    ``values``: the rows of the index; those without a key are former replacements, that stand in copies
    already given: never for another value."""

    def __init__(self, entries: Iterable[dict] = (), orderly: bool = True, values: Iterable[dict] = ()):
        self.entries: dict[tuple[str, str], dict] = {}
        self.former: dict[str, set[tuple[str, str]]] = {}
        for row in values:
            if not row["key"] and row["genre"] in GENRES:
                for out, owner in _owners(row):
                    self.former.setdefault(out, set()).add(owner)
        self.used: set[str] = set()
        self._flats: dict[str, str] = {}
        self.orderly = orderly
        self.avoid: set[str] = set()
        for entry in entries:
            self._keep(dict(entry))
        self._start = 0 if orderly else secrets.randbelow(700_000) + 100_000

    def _keep(self, entry: dict) -> dict:
        self.entries[(entry["family"], entry["key"])] = entry
        self.used.add(_flat_key(entry["out"]))
        return entry

    def copy(self) -> "Book":
        other = Book((), self.orderly)
        other.entries = {k: dict(v) for k, v in self.entries.items()}
        other.used, other.avoid, other._start = set(self.used), set(self.avoid), self._start
        other.former, other._flats = self.former, self._flats
        return other

    def avoid_texts(self, texts: Iterable[str]) -> None:
        """Every word and number of the document: none is ever a replacement."""
        for text in texts:
            flat = fold(text)[0]
            self.avoid.update(re.findall(r"[^\W_]+", flat))
            self.avoid.update(re.sub(r"\D", "", n) for n in re.findall(r"\d[\d .\-/]*\d", flat))

    def free(self, out: str) -> bool:
        flat = self._flat(out)
        return bool(flat) and flat not in self.used and flat not in self.avoid and flat not in self.former \
            and not (flat.isalpha() and any(w.startswith(flat) or w.endswith(flat) for w in self.avoid)) \
            and not any(flat == self._flat(e["key"]) for e in self.entries.values())

    def _flat(self, key: str) -> str:
        """``_flat_key``, kept: a long statement tries the same replacements for each of its amounts."""
        if key not in self._flats:
            self._flats[key] = _flat_key(key)
        return self._flats[key]

    def get(self, family: str, key: str) -> str | None:
        entry = self.entries.get((family, key))
        return entry["out"] if entry else None

    def _new(self, family: str, genre: str, key: str, value: str, candidates) -> str:
        for out in candidates:
            if self.free(out):
                return self._keep({"family": family, "genre": genre, "key": key, "value": value, "out": out})["out"]
        raise refuse("biffage_failed", "no replacement left", 500)

    def _numbers(self, first: int):
        n = first + self._start
        while True:
            yield n
            n += 1 if self.orderly else 1 + secrets.randbelow(97)

    # -- names --

    def word(self, word: str, genre: str = "nom", woman: bool | None = None, first: bool = False) -> str:
        kept = self.get("word", word)
        if kept:
            return kept
        pool = list((_WOMEN if woman else _MEN if woman is False else _WOMEN + _MEN) if first else _FAMILY)
        for k in range(len(pool) - 1, 0, -1):
            j = secrets.randbelow(k + 1)
            pool[k], pool[j] = pool[j], pool[k]

        def invented():
            yield from pool
            while True:
                yield "".join(secrets.choice(_CONSONANTS) + secrets.choice(_VOWELS)
                              for _ in range(3 + secrets.randbelow(2))).capitalize()

        return self._new("word", genre, word, word, invented())

    def words(self, value: str, genre: str = "nom") -> dict[str, str]:
        """The replacement of each word of a name, the first names told from the family name."""
        flat = folded(value)
        titles = set(re.split(r"[^a-z]+", flat)) & _TITLES
        # « M. et Mme »: neither
        woman = None if not titles or (titles & _FEMALE and titles - _FEMALE) else bool(titles & _FEMALE)
        names = words_of(value)
        capitals = {folded(w).strip() for w in re.split(r"[\s\-]+", value) if len(w) > 1 and w.isupper()}
        first = [w in _FIRST for w in names]
        if len(names) > 1 and not any(first):
            some = [w in capitals for w in names]
            first = [not s for s in some] if any(some) and not all(some) else [True] * (len(names) - 1) + [False]
        if len(names) > 1 and all(first):
            some = [w in capitals for w in names]
            first = [not s for s in some] if any(some) and not all(some) else [True] * (len(names) - 1) + [False]
        if len(names) == 1:                              # a Chinese name is one word: an invented first name is
            first = [bool(_DENSE.match(names[0]))]       # known for sure on the way back
        return {w: self.word(w, genre, woman, f) for w, f in zip(names, first)}

    # -- everything else --

    def out(self, genre: str, key: str, value: str) -> str:
        """The replacement of a value which is no name, made the first time it is asked."""
        family = family_of(genre)
        kept = self.get(family, key)
        if kept:
            return kept
        if genre in ("iban", "rib"):
            return self._bank(genre, key, value)
        if genre == "telephone":
            made = (f"0199{n % 1_000_000:06d}" for n in self._numbers(1))
        elif genre == "nir":
            made = (f"1000000{n % 1_000_000:06d}00" for n in self._numbers(1))
        elif genre == "carte":
            made = (f"400000000{n % 10_000_000:07d}" for n in self._numbers(1))
        elif family == "code":
            made = (str(100_000 + n) for n in self._numbers(1))
        elif genre == "courriel":
            made = (f"contact{n}@exemple.invalid" for n in self._numbers(1))
        elif genre == "adresse":
            m = re.match(r"(?:f )?\d{2} ?\d{3} [a-z]", key)
            if m:
                made = (f"{n % 100_000:05d} Exempleville" for n in self._numbers(1))
            elif re.match(r"\d", key):
                made = (f"{n} rue du Modèle" for n in self._numbers(1))
            else:
                made = (f"Lieu {n}" for n in self._numbers(1))
        elif genre == "naissance":
            made = ((datetime.date(1950, 1, 1) + datetime.timedelta(days=(n - 1) % 18_000)).isoformat()
                    for n in self._numbers(1))
        elif genre == "montant":
            made = (f"{(1_000 + n) if self.orderly else n % 9_000 + 1_000}.00" for n in self._numbers(1))
        else:
            label = next(w for w in ("Valeur", "Mention", "Terme") if folded(w) not in key and key not in folded(w))
            made = (f"{label} {n}" for n in self._numbers(1))
        return self._new(family, genre, key, value, made)

    def _bank(self, genre: str, key: str, value: str) -> str:
        """The account keeps its replacement in the RIB, the RIB in the IBAN; the key « 00 » of an
        IBAN and the bank « 11111 » exist nowhere."""
        french = genre == "iban" and key[:2] in ("FR", "MC") and len(key) == 27
        rib = key[4:] if french else key if genre == "rib" else ""
        if len(rib) == 23:
            known = self.get("code", rib)
            if known is None:
                account = rib[10:21].lstrip("0") or rib[10:21]
                new = self.out("compte", account, account)
                digits = re.sub(r"\D", "", new)[-11:].zfill(11)
                known = self._new("code", "rib", rib, rib,
                                  (f"{11111 + n}{'1' * 5}{digits}11" for n in range(80_000)))
            if genre == "rib":
                return known
            return self._new("code", "iban", key, value,
                             (key[:2] + f"{n:02d}" + known for n in range(100)))
        size = max(6, len(key) - 4)
        return self._new("code", genre, key, value,
                         (key[:2] + "00" + "1" * (size - 6) + f"{(100_000 + n) % 1_000_000:06d}"
                          for n in self._numbers(1)))

    def set(self, genre: str, key: str, value: str, out: str) -> None:
        """The replacement the user typed."""
        family = "whole" if family_of(genre) == "name" else family_of(genre)
        old = self.entries.pop((family, key), None)
        if old:
            self.used.discard(_flat_key(old["out"]))
        self._keep({"family": family, "genre": genre, "key": key, "value": value, "out": out})


def _flat_key(text: str) -> str:
    return re.sub(r"[\W_]", "", fold(text)[0])


def _owners(row: dict) -> list[tuple[str, tuple[str, str]]]:
    """(a replacement, the entry it was of) for each one in a row of values."""
    family, key = family_of(row["genre"]), key_of(row["genre"], row["value"])
    if family != "name":
        return [(_flat_key(row["out"]), (family, key))]
    outs = words_of(row["out"])
    if len(outs) == len(key.split()):
        return [(out, ("word", word)) for word, out in zip(key.split(), outs)]
    return [(_flat_key(row["out"]), ("whole", key))]


def shown(genre: str, value: str, book: Book) -> str:
    """The replacement of ``value`` as the window shows it: written as the value is."""
    key = key_of(genre, value)
    item = item_of("", genre, key, value, book)
    hits = Finder([item]).hits(value)
    if not hits:
        return item.out
    out, at = [], 0
    for hit in hits:
        for start, end, new in hit.tokens:
            out.append(value[at:start] + new)
            at = end
    return " ".join("".join(out + [value[at:]]).split())


def item_of(row: str, genre: str, key: str, value: str, book: Book) -> Item:
    if family_of(genre) == "name":
        whole = book.get("whole", key)
        if not whole:                                    # « Madame Exemple » after « Claire Exemple »
            mine = set(key.split())
            longer = {e["out"] for e in book.entries.values() if e["family"] == "whole" and mine <= set(e["key"].split())}
            whole = longer.pop() if len(longer) == 1 else None
        if whole:
            return Item(row, genre, key, whole, {w: whole for w in key.split()}, True, value)
        words = book.words(value, genre)
        return Item(row, genre, key, " ".join(words.values()), words, raw=value)
    return Item(row, genre, key, book.out(genre, key, value), raw=value)


def derived(genre: str, key: str) -> list[tuple[str, str]]:
    """The values a RIB or an IBAN holds, that may stand elsewhere on their own."""
    rib = key[4:] if genre == "iban" and key[:2] in ("FR", "MC") and len(key) == 27 else key if genre == "rib" else ""
    if len(rib) != 23:
        return []
    account = rib[10:21].lstrip("0")
    return ([("rib", rib)] if genre == "iban" else []) + ([("compte", account)] if len(account) >= 4 else [])


def genre_of(value: str) -> str:
    """The genre of a value the user typed by hand."""
    flat = folded(value)
    code = re.sub(r"[^a-z0-9]", "", flat)
    digits = sum(c.isdigit() for c in code)
    if "@" in flat:
        return "courriel"
    if _DATE.fullmatch(flat):
        return "naissance"
    if re.fullmatch(r"[a-z]{2}\d{2}[a-z0-9]{11,30}", code) and digits >= 10:
        return "iban"
    if code.isdigit() and len(code) == 23:
        return "rib"
    if re.fullmatch(r"(?:0|33|0033)[1-9]\d{8}", code) and not re.search(r"[a-z]", flat):
        return "telephone"
    if digits >= 3 and re.fullmatch(r"[a-z]{0,4}[ .\-/]?(?:[a-z]{0,3}\d+[a-z]{0,3}[ .\-/]?)+", flat):
        return "compte"
    names = words_of(value)
    if not digits and 1 <= len(names) <= 4 and not any(w in _STOP for w in names):
        return "nom"
    return "libre"


def held(genre: str, key: str, book: Book) -> bool:
    """Whether ``book`` already says what replaces this value."""
    family = family_of(genre)
    if family != "name":
        return book.get(family, key) is not None
    return bool(book.get("whole", key)) or all(book.get("word", w) for w in key.split())


def typed(genre: str, key: str, value: str, new: str, book: Book) -> None:
    """The replacement ``new`` typed by the user for ``value``: refused when it is empty, a value
    of the document, or already the replacement of another one."""
    new = " ".join(new.split())
    flat = _flat_key(new)
    if not flat or len(new) > MAX_VALUE or any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn") for c in new):
        raise refuse("biffage_bad_replacement", "an empty or unusable replacement", 422)
    if folded(new) == folded(shown(genre, value, book)):
        return
    family = family_of(genre)
    if family == "date":
        m = _DATE.search(folded(new))
        day = _day(m) if m else None
        new = day.isoformat() if day else new
    if family == "name":
        old, words = key.split(), words_of(new)
        real = {e["key"] for e in book.entries.values() if e["family"] == "word"} | set(old)
        if set(words) & real or flat in {_flat_key(k) for k in real}:
            raise refuse("biffage_replacement_is_real", "the replacement holds a real value", 422)
        plain = [w for w in re.split(r"[\s\-]+", new) if folded(w) in words]
        every = [w for w in re.findall(r"[^\W_]+", folded(new)) if w not in _TITLES]
        if len(old) == len(words) == len(plain) == len(every):
            for word, out in zip(old, plain):
                other = next((e for e in book.entries.values() if e["family"] == "word" and e["key"] != word
                              and _flat_key(e["out"]) == _flat_key(out)), None)
                if other or ("word", word) not in book.former.get(_flat_key(out), {("word", word)}):
                    raise refuse("biffage_replacement_taken", "this replacement stands for another value", 422)
                before = book.entries.pop(("word", word), None)
                if before:
                    book.used.discard(_flat_key(before["out"]))
                book.entries.pop(("whole", key), None)
                book._keep({"family": "word", "genre": genre, "key": word, "value": word,
                            "out": out if not out.isupper() or len(out) < 2 else out.capitalize()})
            return
    current = book.get("whole" if family == "name" else family, key)
    if flat != _flat_key(current or ""):
        if any(flat == _flat_key(e["key"]) or flat == _flat_key(e["value"]) for e in book.entries.values()):
            raise refuse("biffage_replacement_is_real", "the replacement is a real value", 422)
        mine = ("whole" if family == "name" else family, key)
        if flat in book.used or mine not in book.former.get(flat, {mine}):
            raise refuse("biffage_replacement_taken", "this replacement stands for another value", 422)
        if flat in book.avoid and (len(flat) > 3 or flat.isdigit()):
            raise refuse("biffage_replacement_is_real", "the replacement stands in the document", 422)
    book.set(genre, key, value, new)
