"""Step 93, « Retour à l'original »: the true values put back in a biffed document, or in what an AI
made of it, by the index of step 92 (``index_biffage.read``, never written here).

The worst fault would be to put back the value of another client. So, contrary to ``biffage.Finder``
which would rather take too much, everything here would rather leave a replacement as it is:

* a replacement is recognised whole: ``100001`` is not in ``1000012``;
* what may be wrong is an occurrence with a reason, ``why``, and its row comes unticked:
    ``near``     read in a picture, one character away, or two readings of the picture differ;
    ``word``     the word of a name, alone, which is also a common word (« Modèle », « Motif »);
    ``two``      it may come from two values of the index;
    ``mixed``    words of two different names side by side;
    ``written``  not written as a replacement is (« 100 001 », « 100001-2 »);
    ``initial``  « A. Modèle »: a biffed copy keeps the initial of who is not in the index;
    ``count``    under a heading or beside a word that counts shares;
    ``index``    nothing proves that the document was biffed with this index.

Which index
    The numbers of every index begin alike (100001, « 1 rue du Modèle », 01 99 00 00 01), so they
    say nothing of the folder; the names are drawn at random, and what the user typed is theirs. An
    index is *proven* by a name of two words, two different words, or a replacement that no index
    makes by itself. Another index proven where this one is not: nothing is found with this one.

Words used below
    ident     what is found, whatever its writing: one row of the window each, with ``why``.
    option    a true value an occurrence may take: more than one when ``why`` says so.

The work of the window (``read``, ``paste``, ``choose``, ``convert``, ``save``, ``forget``) follows
``biffage_travail``: one document and one pasted text at a time, in memory only. No error says a
value, a replacement nor the name of an index.
"""

from __future__ import annotations

import datetime
import itertools
import math
import os
import re
import secrets
import threading
from dataclasses import dataclass, field
from typing import Any, Callable

import pymupdf

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine import biffage_travail as travail
from app.engine import document, index_biffage, ocr, pages, partage, secours
from app.engine.document import DocumentError

MAX_TEXT = 300_000
MAX_OPTIONS = 3              # values shown for one occurrence; beyond, a reading says nothing

# ---- the replacements an index makes by itself ------------------------------------------------

_ORDINARY = {
    "compte": r"1\d{5}", "telephone": r"0199\d{6}", "nir": r"1000000\d{8}", "carte": r"400000000\d{7}",
    "iban": r"[A-Z]{2}\d\d1111.*|[A-Z]{2}0{2}1*\d{6}", "rib": r"1111\d1{5}\d{11}11", "courriel": r"contact\d+ exemple invalid",
    "adresse": r"\d+ rue du modele|\d{5} exempleville|lieu \d+", "naissance": r"19[5-9]\d-\d\d-\d\d",
    "montant": r"\d+\.00", "libre": r"(?:valeur|mention|terme) \d+",
}
_STRANGERS = re.compile(r"(?<!\d)\d+,? rue du modele(?![a-z0-9])|(?<!\d)\d{5} exempleville(?![a-z0-9])"
                        r"|(?<![a-z0-9])contact\d+@exemple\.invalid|(?<!\d)01[ .]?99(?:[ .]?\d\d){3}(?!\d)")
# replacements of names that a text also uses for what they say
_WORDS = frozenset("modele temoin fictif canevas gabarit maquette croquis prototype pochoir motif repere esquisse "
                   "archetype figurant tampon classeur trombone buvard berlin berline".split())
_MADE = frozenset(b.folded(w) for w in b._WOMEN + b._MEN + b._FAMILY)
_INVENTED = _MADE - _WORDS
# what a text says without speaking of an index: « Client A », « Compte 1 » prove nothing
_PLAIN = b._COMMON | b._STOP | frozenset(
    "client cliente clients compte comptes contrat contrats valeur valeurs lieu lieux mention mentions terme termes titulaire "
    "personne personnes dossier dossiers societe entreprise banque adresse nom prenom numero reference exemple total "
    "montant joint epargne courant livret titre titres madame monsieur epoux epouse conjoint enfant parent fonds support "
    "portefeuille conseiller agence ville rue".split())
_PLACE = re.compile(r"\d+ rue du modele|\d{5} exempleville")
_SYLLABLES = re.compile(f"(?:[{b._CONSONANTS}][{b._VOWELS}]){{3,4}}")
_BETWEEN = re.compile(r"[\s.,_'*\-/]{1,6}|(?:[\s'\-]+(?:de|du|des|la|le|d|van|von|el|ben)){1,2}[\s'\-]+")
_LONG_DATE = re.compile(r"\d{1,2}([/.\-])\d{1,2}\1\d{4}|\d{4}-\d\d-\d\d|\d{1,2}(?:er)? [a-z]+\.? \d{4}")
_LOOKS = str.maketrans("oqil|szbg", "001115286")
_DATE_SHAPE = re.compile(r"(?<![a-z0-9])[\doqil|szbg]{1,2}([/.\-])[\doqil|szbg]{1,2}\1[\doqil|szbg]{4}(?![a-z0-9])")


def _invented(word: str) -> bool:
    return word in _INVENTED or (word not in _WORDS | b._STOP | b._FIRST | b._COMMON and bool(_SYLLABLES.fullmatch(word)))


# the letters a replacement is written with (``biffage_copie.writable``): a Chinese text goes on
# without a space around « Modèle »
_W = "a-z0-9\u0370-\u058f\u10a0-\u10ff"


def _untitled(value: str) -> str:
    words = value.split()
    while len(words) > 1 and (b.folded(words[0]).strip(".") in b._TITLES or b.folded(words[0]) in ("et", "&")):
        words.pop(0)
    return " ".join(words)


def _spelled(real: str, seen: str, address: bool) -> str:
    """The word ``real`` of a name in the capitals of the replacement ``seen``."""
    if address:
        return b.folded(real)
    letters = [c for c in seen if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        return real.upper()
    if letters and all(c.islower() for c in letters):
        return real.lower()
    return real.capitalize() if len(real) > 1 and (real.isupper() or real.islower()) else real


@dataclass
class Back:
    """What an index puts back: ``entries`` and ``values`` are its content."""

    entries: list[dict]
    values: list[dict]
    only: set | None = None                              # the rows ticked, for ``hits``

    def __post_init__(self) -> None:
        self.words: dict[str, dict[str, str]] = {}       # word of a replacement: {true key: true word}
        self.names: set[frozenset[str]] = set()          # the words that go together
        self.codes: dict[str, dict[str, tuple[str, str]]] = {}      # replacement: {true key: (genre, value)}
        self.texts: dict[str, dict[str, tuple[str, str]]] = {}
        self.days: dict[str, dict[str, tuple[str, str]]] = {}
        self.sums: dict[str, dict[str, tuple[str, str]]] = {}
        whole = {e["key"] for e in self.entries if e["family"] == "whole"}
        spelling: dict[str, str] = {}
        self.persons: list[tuple[frozenset[str], dict[str, str]]] = []      # (their replacements, their words as written)
        self.family: set[str] = set()                    # the replacements that end a name
        self.said: dict[str, list[str]] = {}             # the words of a text, as the index writes them
        self.apart: dict[str, re.Pattern] = {}
        names = []
        for v in self.values:
            if v["genre"] not in b.GENRES or not v["out"].strip() or not v["value"].strip():
                continue
            key = v["key"] or b.key_of(v["genre"], v["value"])       # no key: a former replacement (``biffage_travail._keep``)
            if b.family_of(v["genre"]) == "name":
                names.append((key, v["value"], v["out"]))
            elif key:
                self._add(v["genre"], key, v["value"], v["out"])
        for key, value, given in names:
            # the initial of a name of another alphabet had its point: it comes back with it
            mine = {flat: word + "." * (len(flat) == 1 and b.foreign(word) and not b._DENSE.match(word))
                    for flat, word in b.said(value)}
            for flat, word in mine.items():              # « LEFEVRE » and « Lefèvre »: the one with its accents
                if flat not in spelling or _accents(word) > _accents(spelling[flat]):
                    spelling[flat] = word
            real, outs, bare = key.split(), b.words_of(given), _untitled(given)
            if key in whole or len(real) != len(outs) or len(re.findall(f"[{_W}]+", b.folded(bare))) != len(outs):
                if not any(set(real) < set(k.split()) and b.folded(_untitled(o)) == b.folded(bare) for k, _v, o in names):
                    self._add("nom", key, _untitled(value), bare)
                continue
            self.names.add(frozenset(outs))
            self.persons.append((frozenset(outs), {w: mine.get(w, w) for w in real}))
            self.family |= {outs[-1]} if len(outs) > 1 else set()
            for word, out in zip(real, outs):
                self.words.setdefault(out, {})[word] = word
        for reals in self.words.values():
            for word in reals:
                reals[word] = spelling.get(word, word)
        self._spoken: dict[frozenset, dict[str, str]] = {}
        for e in self.entries:
            if not e["out"].strip():
                continue
            if e["family"] == "word":
                self.words.setdefault(b._flat_key(e["out"]), {}).setdefault(e["key"], spelling.get(e["key"], e["key"]))
            elif e["family"] == "whole":
                self._add("nom", e["key"], _untitled(e["value"]), _untitled(e["out"]))
            elif e["genre"] in b.GENRES and b.family_of(e["genre"]) != "name":
                self._add(e["genre"], e["key"], e["value"], e["out"])
        self._built: dict[bool, list] = {}
        self._can: dict[str, bool] = {}

    def __getstate__(self) -> dict:
        return {"entries": self.entries, "values": self.values, "only": self.only}

    def __setstate__(self, state: dict) -> None:
        self.__dict__.update(state)
        self.__post_init__()

    def _add(self, genre: str, key: str, value: str, out: str) -> None:
        family, flat = b.family_of(genre), b.folded(out)
        code = re.sub(r"[^a-z0-9]", "", flat).upper()
        digits = sum(c.isdigit() for c in code)
        if family == "date" and (m := b._DATE.fullmatch(flat)) and (day := b._day(m)):
            if true := _iso(value):
                value = f"{true:%d/%m/%Y}"
            self.days.setdefault(day.isoformat(), {}).setdefault(key, (genre, value))
        elif family == "amount" and (m := b._AMOUNT.fullmatch(flat)):
            self.sums.setdefault(b._money(m), {}).setdefault(key, (genre, value))
        elif family == "code" and digits * 2 >= len(code) and digits:
            self.codes.setdefault(code, {}).setdefault(key, (genre, value))
        elif words := " ".join(re.findall(f"[{_W}]+", flat)):
            self.texts.setdefault(words, {}).setdefault(key, (genre, value))
            self.said.setdefault(words, re.findall(r"[^\W_]+", out))
            # nothing between two words but what the index puts there: « lieu, 1 » is not « Lieu 1 »
            loose, space = f"[^{_W}]{{0,5}}", r"[\s*_\-']{1,4}" if _telling(words) else r"[ *_\-]{1,4}"
            parts = re.findall(f"[{_W}]+|[^{_W}]+", flat.strip(" .,;:()[]*'\"-_/"))
            self.apart.setdefault(words, re.compile(
                f"(?<![{_W}])" + "".join(re.escape(p) if p[0].isalnum() else loose if p.strip() or genre == "courriel"
                                           else space for p in parts) + f"(?![{_W}])"))

    # -- the occurrences --

    def _unwritten(self, one: "Seen") -> bool:
        """Whether no font can write a true value in a page: letters that join or go from the right, Chinese."""
        some = {new for o in one.options for _s, _e, new in o.tokens if b.foreign(new)}
        self._can.update({new: copie.writable(new) for new in some if new not in self._can})
        return not all(self._can[new] for new in some)

    def seen(self, text: str, read: Callable[[int], bool] | None = None, doubt: Callable[[int], bool] | None = None,
             protected: Callable[[int], bool] | None = None) -> list["Seen"]:
        """The occurrences in ``text``, never two at one place, the longest first served. ``read(k)``:
        the character was read in a picture; ``doubt(k)``: two readings differ there; ``protected(k)``:
        it is of a number of shares, which no number of the index can be."""
        flat, at = b.fold(text)
        scanned = read is not None and any(read(k) for k in range(len(text)))
        found = self._names(flat, at, text, read if scanned else None)
        found += self._codes(flat, scanned) + self._texts(flat, at, text) + self._days(flat, at, text, scanned)
        found += self._sums(flat)
        kept: list[Seen] = []
        taken = bytearray(len(flat))
        for one in sorted(found, key=lambda s: (s.start - s.end, bool(s.why), s.start)):
            if any(taken[one.start:one.end]):
                continue
            solid = [at[k] for k in range(one.start, one.end) if flat[k].isalnum()]
            if one.why == "near" and not all(read(k) for k in solid):
                continue                                 # a text that was not read in a picture says what it says
            if protected and not one.why and one.genre != "nom" and all(protected(k) for k in solid):
                one.why = "count"
            if not one.why and doubt and any(doubt(k) for k in solid):
                one.why = "near"
            kept.append(one)
            taken[one.start:one.end] = b"\1" * (one.end - one.start)
        for one in kept:
            head = ""
            if one.genre == "nom" and (title := _title(flat, one.start)):
                head = _written(text, at[title.start() + max(0, one.start - 20)], at[one.start], []) + " "
            for o in one.options:
                o.tokens = [(at[s], at[e - 1] + 1, new) for s, e, new in o.tokens]
            one.start, one.end = at[one.start], at[one.end - 1] + 1
            one.shown = head + _written(text, one.start, one.end, [])
            for o in one.options:
                o.shown = head + _written(text, one.start, one.end, o.tokens)
        return sorted(kept, key=lambda s: s.start)

    def _names(self, flat: str, at: list[int], text: str, read) -> list["Seen"]:
        long_ones = [w for w in self.words if len(w) >= 5] if read else []
        found = []                                       # (start, end, word of a replacement, read one letter away)
        for m in re.finditer(f"[{_W}]+", flat):
            word = m.group()
            if word in self.words:
                found.append((*m.span(), word, False))
            elif len(word) >= 4 and long_ones and read(at[m.start()]):
                close = [w for w in long_ones if b._one_apart(w, word)]
                if len(close) == 1:
                    found.append((*m.span(), close[0], True))
        groups: list[list] = []
        joined: set[int] = set()                         # groups side by side that are of no one
        for one in found:
            if groups:
                last = groups[-1]
                between = flat[last[-1][1]:one[0]]
                if one[2] not in {w for _s, _e, w, _n in last} and _BETWEEN.fullmatch(between) \
                        and any({w for _s, _e, w, _n in last} | {one[2]} <= some for some in self.names):
                    last.append(one)
                    continue
                roles = {w in self.family for _s, _e, w, _n in [*last, one]}
                if between in (" ", "-", " - ") or len(last) == 1 and len(roles) == 2 and re.fullmatch(r"[\s*_]{1,6}", between):
                    joined |= {len(groups) - 1, len(groups)}
            groups.append([one])
        out = []
        for number, group in enumerate(groups):
            if flat[max(0, group[0][0] - 7):group[0][0]] == "rue du ":
                group = group[1:]                        # « 3 rue du Modèle », the replacement of an address
                if not group:
                    continue
            start, end, words = group[0][0], group[-1][1], [w for _s, _e, w, _n in group]
            source = lambda s, e: text[at[s]:at[e - 1] + 1]  # noqa: E731
            address = b._in_address(flat, start, end)
            capitals = [source(s, e)[0].isupper() for s, e, _w, _n in group]
            capital, titled = any(capitals), bool(_title(flat, start))
            sure = titled or (capital and _invented(words[0]) if len(words) == 1 else all(capitals) or any(map(_invented, words)))
            if not sure and not capital and not address and not any(map(_invented, words)):
                continue                                 # « un modèle »
            initials = self._initial(flat, at, text, group)
            why = "initial" if initials else "" if sure else "word"
            if address and not sure:
                why = "word"
            if number in joined:
                why = "mixed"
            spoken = self._written_by(frozenset(words))
            reals = list(itertools.islice(itertools.product(
                *([(key, spoken.get(key, new)) for key, new in self.words[w].items()] for w in words)), MAX_OPTIONS + 1))
            if len(reals) > MAX_OPTIONS:
                continue
            if len(reals) > 1 or (initials and len(initials[0]) > 1):
                why = "two"
            if any(n for *_x, n in group):
                if len(group) == 1 and not (titled or _invented(words[0])):
                    continue                             # « Modèles »
                why = "near"
            options = []
            for real in reals:
                for first in initials[0] if initials else [""]:
                    tokens = [(s, e, _spelled(new, source(s, e), address)) for (s, e, _w, _n), (_key, new) in zip(group, real)]
                    if first:
                        tokens.insert(0, (initials[2], initials[2] + 1, first))
                    options.append(Option((*sorted(key for key, _new in real), first), tokens))
            ident = ("name", *sorted(words), "titled" if titled and len(words) == 1 else "",
                     flat[initials[2]] if initials else "", *(sorted(w for w in re.findall(r"[a-z0-9]+", flat[start:end]))
                                                              if why == "near" else ()))
            out.append(Seen(initials[2] if initials else start, end, "nom", ident, options, why,
                            evidence=frozenset(words) if len(words) > 1 or sure else frozenset(), strong=len(words) > 1))
        return out

    def _written_by(self, words: frozenset) -> dict[str, str]:
        """The true words as those who bear all these replacements write them: Anne Lefèvre, Paul Lefevre."""
        if words not in self._spoken:
            out: dict[str, str] = {}
            for outs, mine in self.persons:
                for key, word in mine.items() if words <= outs else ():
                    if key not in out or _accents(word) > _accents(out[key]):
                        out[key] = word
            self._spoken[words] = out
        return self._spoken[words]

    def foreign(self, text: str) -> bool:
        """Whether a name an index invents, but not this one, stands in ``text``."""
        flat, at = b.fold(text)
        mine = {w for words in self.texts for w in words.split()}
        return any(m.group() in _MADE and m.group() not in self.words and m.group() not in mine
                   and text[at[m.start()]].isupper() and (m.group() in _INVENTED or _title(flat, m.start()))
                   for m in re.finditer(r"[a-z]+", flat))

    def _initial(self, flat: str, at: list[int], text: str, group: list) -> tuple[list[str], bool, int] | None:
        """« A. Modèle »: (the true initials it may have, whether it is written as one, its place)."""
        start = group[0][0]
        if re.search(r"(?<![a-z0-9])m\.? ?$", flat[max(0, start - 4):start]):
            return None                                  # « M. Modèle », monsieur
        m = re.search(r"(?<![a-z0-9])([a-z])(\.? ?)$", flat[max(0, start - 4):start])
        if not m or not m.group(2):
            return None
        place = start - len(m.group())
        if text[at[place]] != m.group(1).upper():
            return None
        words = {w for _s, _e, w, _n in group}
        reals = {real[0].upper() for some in self.names if words <= some for w in some - words if w[0] == m.group(1)
                 for real in self.words.get(w, {}).values()}
        return (sorted(reals)[:MAX_OPTIONS], "." in m.group(2), place) if reals else None

    def _patterns(self, loose: bool) -> list[tuple[re.Pattern, str, str]]:
        if loose not in self._built:
            made = []
            finder = b.Finder([], loose=loose)
            for code, reals in self.codes.items():
                genre = next(iter(reals.values()))[0]
                wide = b._WIDE if len(code) >= 20 else r"[\s.\-/|_:*]{0,3}"
                body = wide.join(finder._char(c) if c.isdigit() else re.escape(c.lower()) for c in code)
                if genre == "telephone" and len(code) == 10 and code[0] == "0":
                    rest = wide.join(finder._char(c) for c in code[1:])
                    body = r"(?:(?:\+|(?<![a-z0-9])00) ?33[\s.\-]*(?:\(0\))?[\s.\-]*|" + finder._char("0") + wide + ")" + rest
                made.append((re.compile(r"(?<![a-z0-9])(?<!\d[.,])" + body + r"(?![a-z0-9])(?![.,]\d)"), code, genre))
            self._built[loose] = made
        return self._built[loose]

    def _codes(self, flat: str, scanned: bool) -> list["Seen"]:
        spots: dict[tuple[int, int], Seen] = {}
        days = [m.span() for m in b._DATE.finditer(flat) if b._day(m)]
        for pattern, code, genre in self._patterns(scanned):
            for m in pattern.finditer(flat):
                got = re.sub(r"[^a-z0-9|]", "", m.group())
                phone = genre == "telephone" and got[-9:] == code[-9:].lower()
                why = "" if phone or got == code.lower() else "near"
                split = not m.group().isalnum()
                if len(code) < 12 and genre != "telephone":
                    label = b._labelled(flat, m.start())
                    if b._PRICED.match(flat, m.end()) or not label and b._UNITS.match(flat, m.end()):
                        continue                         # an amount, a number of shares
                    if any(s <= m.start() and m.end() <= e for s, e in days):
                        continue
                    if split and (re.search(r"\d[ .']$", flat[max(0, m.start() - 2):m.start()])
                                  or re.match(r"[ .']\d", flat[m.end():])):
                        continue                         # inside a longer number
                    if not why and (split and not label or len(code) < 5 and not label):
                        why = "written"                  # « Bilan de 2025 »
                if phone and not why and (
                        re.match(r"[ .]\d{1,2}(?![\d/.,])(?! ?\d\d[ .]\d\d)", flat[m.end():])
                        or re.search(r"(?<![\d/.,])(?<!\d\d[ .])\d{1,3}[ .]$", flat[max(0, m.start() - 8):m.start()])):
                    why = "written"                      # inside a longer number
                if not why and (re.search(r"[a-z0-9][\-/_]$", flat[max(0, m.start() - 2):m.start()])
                                or re.match(r"[\-/_][a-z0-9]", flat[m.end():])
                                or genre == "rib" and re.search(r"[a-z]{2}\d\d ?$", flat[max(0, m.start() - 5):m.start()])):
                    why = "written"
                self._code_seen(spots, m.span(), flat, code, why)
        if scanned:                                      # one wrong digit
            for m in re.finditer(r"(?<![a-z0-9.,])\d{6,}(?![a-z0-9])(?![.,]\d)", flat):
                close = [c for c in self.codes if len(c) == len(m.group()) and sum(x != y for x, y in zip(c, m.group())) == 1]
                if m.group() in self.codes or not 0 < len(close) <= MAX_OPTIONS or b._PRICED.match(flat, m.end()) \
                        or b._UNITS.match(flat, m.end()):
                    continue
                for code in close:
                    self._code_seen(spots, m.span(), flat, code, "near")
        return [s for s in spots.values() if len(s.options) <= MAX_OPTIONS]

    def _code_seen(self, spots: dict, span: tuple[int, int], flat: str, code: str, why: str) -> None:
        reals = self.codes[code]
        options = [Option((key,), self._poured(value, flat, *span, genre)) for key, (genre, value) in reals.items()]
        genre = next(iter(reals.values()))[0]
        if len(options) > 1 and not why:
            why = "two"
        if span in spots:                                # « 10000g »: 100006 or 100009
            old = spots[span]
            old.options += [o for o in options if o.key not in {p.key for p in old.options}]
            return
        ident = ("code", code if why != "near" else re.sub(r"[^a-z0-9|]", "", flat[span[0]:span[1]]))
        spots[span] = Seen(*span, genre, ident, options, why, _typed(genre, code))

    @staticmethod
    def _poured(value: str, flat: str, start: int, end: int, genre: str) -> list[tuple[int, int, str]]:
        """The true number in the groups of the replacement when they count as many characters."""
        found = flat[start:end]
        solid = re.sub(r"[^A-Za-z0-9]", "", value)
        chars = [k for k in range(start, end) if flat[k].isalnum() or flat[k] == "|" and len(found) > 1 and "||" not in found]
        if genre == "telephone" and re.match(r"\+|00", found) and solid.startswith("0") and len(chars) > 10:
            solid = "".join(flat[k] for k in chars[:len(chars) - 9]) + solid[1:]
        if len(solid) == len(chars) and (not found.isalnum() or len(solid) >= 12):
            tokens: list[tuple[int, int, str]] = []
            for k, c in zip(chars, solid):
                if tokens and tokens[-1][1] == k:
                    tokens[-1] = (tokens[-1][0], k + 1, tokens[-1][2] + c)
                else:
                    tokens.append((k, k + 1, c))
            return tokens
        return [(start, end, value)]

    def _texts(self, flat: str, at: list[int], text: str) -> list["Seen"]:
        out = []
        for words, reals in self.texts.items():
            genre = next(iter(reals.values()))[0]
            said, telling = self.said[words], _telling(words)
            for m in self.apart[words].finditer(flat):
                start, end = m.span()
                before, after = flat[max(0, start - 2):start], flat[end:end + 2]
                why = "two" if len(reals) > 1 else ""
                if genre == "courriel" and (re.search(r"[\w.+\-]$", before) or re.match(r"[\-_]\w|\.\w", after)):
                    continue
                if words[-1].isdigit() and genre != "courriel" and (
                        re.match(r" \d{3}(?!\d)|[.,]\d", flat[end:end + 5]) or b._PRICED.match(flat, end) or b._UNITS.match(flat, end)):
                    continue                             # « Valeur 1 001,00 € », an amount after its heading
                if words[0].isdigit() and re.search(r"\d[ .,\-/]$", before) or words[-1].isdigit() and re.match(r"[.,\-/]\d", after):
                    why = why or "written"
                titled = b.family_of(genre) == "name" and _title(flat, start)
                if " " not in words and not any(c.isdigit() for c in words) and not titled:
                    why = why or "word"
                here = re.findall(r"[^\W_]+", text[at[start]:at[end - 1] + 1])
                if genre != "courriel" and not _PLACE.fullmatch(words) and len(here) == len(said):
                    # « le client a versé » is not « Client A »
                    lone = not telling and any(len(w) == 1 and w.isalpha() for w in said)
                    if any(w[0].isupper() and not h[0].isupper() for w, h in zip(said, here)) or lone and (
                            here != said or re.match(r"\. ?[a-z]", flat[end:end + 3])):
                        why = why or "word"
                options = [Option((key,), [(start, end, value)]) for key, (_genre, value) in reals.items()]
                out.append(Seen(start, end, genre, ("text", words, "titled" if titled else ""), options[:MAX_OPTIONS], why,
                                telling and _typed(genre, words)))
        return out

    def _days(self, flat: str, at: list[int], text: str, scanned: bool) -> list["Seen"]:
        if not self.days:
            return []
        plain = _DATE_SHAPE.sub(lambda m: m.group().translate(_LOOKS), flat) if scanned else flat
        out = []
        for iso, reals in self.days.items():
            for pattern in b._date_patterns(datetime.date.fromisoformat(iso)):
                for m in pattern.finditer(plain):
                    start, end = m.span()
                    if re.search(r"\d[/.\-]$", plain[max(0, start - 2):start]) or re.match(r"[/.\-]\d", plain[end:]):
                        continue
                    near = plain[start:end] != flat[start:end]
                    why = "near" if near else "two" if len(reals) > 1 else "" if _LONG_DATE.fullmatch(m.group()) else "written"
                    options = []
                    for key, (_genre, value) in reals.items():
                        tokens = [(start, end, value)]
                        if true := _iso(key):
                            tokens = b._dated(true, m, lambda s, e: text[at[s]:at[e - 1] + 1])
                        options.append(Option((key,), tokens))
                    out.append(Seen(start, end, "naissance", ("date", iso, flat[start:end] if near else ""),
                                    options[:MAX_OPTIONS], why, _typed("naissance", iso)))
        return out

    def _sums(self, flat: str) -> list["Seen"]:
        out = []
        for m in b._AMOUNT.finditer(flat) if self.sums else ():
            reals = self.sums.get(b._money(m))
            if not reals or not (m.group("d") or b._CURRENCY.match(flat, m.end())) or b._NOT_MONEY.match(flat, m.end()):
                continue
            why = "two" if len(reals) > 1 else "" if m.group("d") else "written"
            options = [Option((key,), [(m.start("n"), m.end(), b._amount_like(key, m))]) for key in reals]
            out.append(Seen(m.start("n"), m.end(), "montant", ("amount", b._money(m)), options[:MAX_OPTIONS], why,
                            _typed("montant", b._money(m))))
        return out

    # -- for ``biffage_copie._assemble``: the titles of the bookmarks --

    def hits(self, text: str, protected=None) -> list[b.Hit]:
        out = []
        for one in self.seen(text, protected=protected):
            for o in one.options:
                if self.only and (one.ident, one.why, o.key) in self.only:
                    out.append(b.Hit(b.Item("", one.genre, "", ""), one.start, one.end, o.tokens))
                    break
        return out


def _telling(words: str) -> bool:
    """Whether these words are of an index, and not those of any text."""
    return any(len(w) >= 4 and not w.isdigit() and w not in _PLAIN for w in words.split())


def _accents(word: str) -> int:
    return sum(ord(c) > 127 for c in word)


def _iso(value: str) -> datetime.date | None:
    try:
        return datetime.date.fromisoformat(value) if re.fullmatch(r"\d{4}-\d\d-\d\d", value) else None
    except ValueError:
        return None


def _title(flat: str, start: int) -> re.Match | None:
    """« Mme » just before ``start``, the stars of a pasted text between them or not."""
    return b._TITLED.search(re.sub(r"[*_]", " ", flat[max(0, start - 20):start]))


@dataclass
class Option:
    key: tuple                                           # the true value
    tokens: list[tuple[int, int, str]]                   # (start, end, new text)
    shown: str = ""
    pieces: list = field(default_factory=list)           # the same on the lines of a page


@dataclass
class Seen:
    start: int
    end: int
    genre: str
    ident: tuple
    options: list[Option]
    why: str
    strong: bool = False                                 # proves the index by itself
    evidence: frozenset = frozenset()
    spot: Any = ()                                       # the places it covers, in the text or on its page
    shown: str = ""


def _typed(genre: str, out: str) -> bool:
    """Whether this replacement is one no index makes by itself."""
    return not re.fullmatch(_ORDINARY.get(genre, r"(?!)"), out) and len(re.sub(r"\W", "", out)) >= 5


def _written(text: str, start: int, end: int, tokens: list[tuple[int, int, str]]) -> str:
    out, at = [], start
    for s, e, new in tokens:
        out.append(text[at:s] + new)
        at = e
    return " ".join("".join(out + [text[at:end]]).replace("*", " ").split())


def page_seen(page: b.PageText, back: Back, doubt: set | None = None) -> list[Seen]:
    """The occurrences of a page, their options as pieces (line, start, end, new text). Both readings of
    the page count, the longest occurrence first served."""
    kept, doubt = b._protected(page), doubt or set()
    found = []
    for text, places in page.views:
        for one in back.seen(text, lambda k: places[k] is not None and page.lines[places[k][0]].ocr,  # noqa: B023
                             lambda k: places[k] in doubt, lambda k: places[k] in kept):  # noqa: B023
            covered: set = set()
            for o in one.options:
                pieces, places_ = b.pieces_of(page, places, o.tokens)
                o.pieces, covered = [tuple(p) for p in pieces], covered | places_
            found.append((covered, one))
    out, taken = [], set()
    for covered, one in sorted(found, key=lambda f: (-len(f[0]), bool(f[1].why))):
        if covered and not covered & taken:
            taken |= covered
            one.spot = covered
            out.append((min(covered), one))
    return [one for _place, one in sorted(out, key=lambda f: f[0])]      # in the order of the page


# ---- in the child process ---------------------------------------------------------------------

def _unpainted(pix: pymupdf.Pixmap, dpi: int) -> pymupdf.Pixmap | None:
    """The picture with each large patch of colour as white and what is written on it, or beside it, as
    black: the recognition takes a slice of a chart and its labels for a drawing. None without a patch."""
    import numpy as np

    pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * 3] \
        .reshape(pix.height, pix.width, 3)
    small = pixels[::3, ::3]                             # the patches are looked for on a ninth of the points
    coarse = (small >> 5).astype(np.int32)
    codes = coarse[..., 0] * 64 + coarse[..., 1] * 8 + coarse[..., 2]
    counts = np.bincount(codes.ravel(), minlength=512)
    many = [c for c in np.argsort(-counts)[:8] if counts[c] > 0.002 * codes.size]
    if len(many) < 2:
        return None

    def spread(mask, r: int):
        """Whether a square of half side ``r`` around each point holds some of ``mask``."""
        total = np.zeros((mask.shape[0] + 1, mask.shape[1] + 1), np.int32)
        np.cumsum(np.cumsum(mask, axis=0, dtype=np.int32), axis=1, out=total[1:, 1:])
        y, x = np.arange(mask.shape[0]), np.arange(mask.shape[1])
        y0, y1 = np.maximum(y - r, 0), np.minimum(y + r + 1, mask.shape[0])
        x0, x1 = np.maximum(x - r, 0), np.minimum(x + r + 1, mask.shape[1])
        low, high = total[y0], total[y1]
        return (high[:, x1] - low[:, x1] - high[:, x0] + low[:, x0]) > 0

    thin, wide = max(1, round(2 * dpi / 216)), round(9 * dpi / 216)
    patches = []
    for c in many:                                       # the largest first: the paper, then the patches
        mask = codes == c
        heart = ~spread(~mask, thin)
        if heart.sum() >= 0.001 * codes.size:
            tone = np.median(small[heart][::11], axis=0).astype(np.int16)
            inside = ~spread(~spread(heart, wide), wide)     # its holes filled: what is written on it
            patches.append((tone, inside, spread(heart, thin + 1) & mask))
    if len(patches) < 2:
        return None
    ink = np.full(pixels.shape[:2], 255, np.uint8)
    whole = pixels.astype(np.int16)

    def large(mask):
        return np.repeat(np.repeat(mask, 3, axis=0), 3, axis=1)[:pixels.shape[0], :pixels.shape[1]]

    for tone, inside, _own in patches:
        where = large(inside)
        ink[where] = np.minimum(2 * np.abs(whole[where] - tone).max(axis=1), 255)
    for tone, _inside, own in patches:                   # point by point: the edge of a digit is no paper
        ink[large(own) & (np.abs(whole - tone).max(axis=2) <= 40)] = 0
    ink[large(sum(spread(own, 2).astype(np.int8) for _t, _i, own in patches) > 1)] = 0      # the edge of two patches
    return pymupdf.Pixmap(pymupdf.csGRAY, pix.width, pix.height, (255 - ink).tobytes(), False)


def _tight(words: list, plain: pymupdf.Pixmap, dpi: int) -> list:
    """The box of a label beside a bar has the height of the bar: brought back to the ink of the word,
    since the size of what is written there comes from it."""
    import numpy as np

    paper = np.frombuffer(plain.samples, dtype=np.uint8).reshape(plain.height, plain.stride)[:, :plain.width]
    zoom, out = dpi / 72, []
    for rect, word, *where in words:
        x0, y0, x1, y1 = rect
        size = (x1 - x0) / max(0.2, sum(copie._widths(word)))
        if y1 - y0 > 1.3 * size:
            top = max(0, int(y0 * zoom))
            rows = np.flatnonzero((paper[top:math.ceil(y1 * zoom), max(0, int(x0 * zoom)):math.ceil(x1 * zoom)] < 128)
                                  .any(axis=1))
            if len(rows):                                # the tallest run of rows, an accent kept with its letter
                run = max(np.split(rows, np.flatnonzero(np.diff(rows) > 0.2 * size * zoom) + 1), key=len)
                if len(run) > 0.4 * size * zoom:
                    rect = (x0, (top + int(run[0])) / zoom, x1, (top + int(run[-1]) + 1) / zoom)
        out.append((rect, word, *where))
    return out


def child_look(say, data: bytes, tessdata: str) -> list[dict]:
    """The pages as ``biffage_copie.child_read`` gives them, and ``doubt``: the places of the numbers
    that a second reading of the picture, at another size, reads otherwise. The labels of a chart are read
    apart (``_unpainted``)."""
    got = copie.child_read(say, data, tessdata)["pages"]
    doc = None
    for n, page in enumerate(got):
        page["doubt"], plain = [], None
        if page["words"] is not None:
            doc = doc or copie.prepare(data)[0]
            dpi = copie._dpi_of(doc[n], copie.READ_DPI)
            plain = _unpainted(doc[n].get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False), dpi)
            if plain:
                words = _tight(copie.read_words(plain, doc[n].rect.width, doc[n].rect.height, tessdata, dpi), plain, dpi)
                own = [line for line in page["lines"] if not line[3]]
                words = copie._beside(words, [b.Line(*line) for line in own])
                words += copie._beside(page["words"], [b.Line(w[1], [w[0]] * len(w[1])) for w in words])
                page["lines"] = own + [(m.text, m.boxes, m.block, True, m.dir) for m in copie.lines_of(words, 100_000)]
        read = [(k, line) for k, line in enumerate(page["lines"]) if line[3] and tuple(line[4]) == copie.SIDES[0]
                and any(c.isdigit() for c in line[0])]
        if not read:
            continue
        doc = doc or copie.prepare(data)[0]
        words = copie.read_words(plain, doc[n].rect.width, doc[n].rect.height, tessdata, copie.CHECK_DPI) if plain \
            else copie.recognised(doc[n], tessdata, copie.CHECK_DPI, False)
        for k, (text, boxes, *_more) in read:
            for m in re.finditer(r"\S*\d\S*", text):
                token = re.sub(r"[^a-z0-9]", "", b.folded(m.group()))
                box = pymupdf.Rect(boxes[m.start()]) | pymupdf.Rect(boxes[m.end() - 1])
                again = "".join(re.sub(r"[^a-z0-9]", "", b.folded(w)) for r, w, *_line in words
                                if box.y0 < (r[1] + r[3]) / 2 < box.y1 and min(box.x1, r[2]) - max(box.x0, r[0]) > 0.3 * min(
                                    box.width, r[2] - r[0]))
                if len(token) >= 4 and any(c.isdigit() for c in again) and token not in again:
                    page["doubt"] += [(k, j) for j in range(*m.span())]
    return got


def child_back(say, data: bytes, tessdata: str, back: Back, todo: dict[int, list], read: list[dict]) -> dict:
    """``{data, report}``: the document with the pieces ``todo`` of each page (line, start, end, new text,
    genre) written, and read again, value by value. A page is written as those of a biffed copy."""
    doc, known = copie.prepare(data)
    chosen = list(range(doc.page_count))
    built: dict[int, bytes] = {}
    modes: dict[int, str] = {}
    small: set[int] = set()
    # nothing is written under a zone to redact: it would be read under the black
    covered: set[int] = set()
    asked, todo = todo, {}
    for n, some in asked.items():
        zones = [pymupdf.Rect(m) for m in known[n]["marks"]]
        for p in some:
            box = pymupdf.Rect()
            for r in read[n]["lines"][p[0]][1][p[1]:p[2]] if zones else ():
                box |= pymupdf.Rect(r)
            if any(abs(box & z) > 0.3 * abs(box) for z in zones):
                covered.add(p[5])
            else:
                todo.setdefault(n, []).append(p)
    with pymupdf.open(stream=data, filetype="pdf") as whole:
        lost = whole.embfile_count() + sum(a.type[0] in copie._BLIND and a.type[0] != pymupdf.PDF_ANNOT_REDACT
                                           for page in whole for a in page.annots())
    layers_off = any(not ocg.get("on", True) for ocg in doc.get_ocgs().values())

    def build(n: int, force: bool) -> None:
        one = copie.alone(doc, n)
        lines = [b.Line(*line) for line in read[n]["lines"]]
        own = sum(not line.ocr for line in lines)
        pieces = [(*p[:4], b.Item("", p[4], "", "")) for p in todo.get(n, ())]
        marks = known[n]["marks"]
        if not force and not pieces and not marks:
            built[n], modes[n] = one.tobytes(), "text"
            return
        new = None
        if not force and all(p[0] < own for p in pieces) and [line.text for line in copie._raw(one[0])[0]] == [
                line.text for line in lines[:own]]:
            try:
                new = copie.text_page(one, pieces, marks, [])
            except Exception:  # noqa: BLE001 - whatever MuPDF cannot rewrite goes as an image
                new = None
        modes[n] = "text" if new else "image"
        new = new or copie.image_page(doc[n] if layers_off else one[0], lines, pieces, marks, [])
        built[n] = new.tobytes()
        (small.add if getattr(new, "small", False) else small.discard)(n)

    for k, n in enumerate(chosen):
        say("ecriture", k, len(chosen))
        build(n, False)
    missing: list[int] = []
    left: list[int] = []
    copy = _assembled(doc, chosen, built, modes, back)
    for again in (True, False):
        with pymupdf.open(stream=copy, filetype="pdf") as made:
            wrong = [n for n in chosen if todo.get(n) and not _all_there(made[n], todo[n])]
        if again and any(modes[n] == "text" for n in wrong):
            for n in wrong:
                build(n, True)
            copy = _assembled(doc, chosen, built, modes, back)
            continue
        missing = wrong
        break
    with pymupdf.open(stream=copy, filetype="pdf") as made:
        for k, n in enumerate(n for n in chosen if todo.get(n)):
            say("relecture", k, len(todo))
            lines = copie._raw(made[n])[0]
            if modes[n] == "image":
                lines = lines + copie.lines_of(copie.recognised(made[n], tessdata, copie.CHECK_DPI, False))
            if any(back.hits(line.text) for line in lines):
                left.append(n)
    return {"data": copy, "report": {
        "pages": len(chosen), "as_images": [n for n in chosen if modes[n] == "image"], "small": sorted(small),
        "missing": missing, "left": left, "covered": len(covered), "lost": lost, "marks": sum(len(p["marks"]) for p in known)}}


def _assembled(doc: pymupdf.Document, chosen: list[int], built: dict, modes: dict, back: Back) -> bytes:
    """The pages together, with the links to the web that a biffed copy does not keep."""
    data = copie._assemble(doc, chosen, built, modes, back)
    links = [(n, link) for n in chosen for link in doc[n].get_links() if link["kind"] == pymupdf.LINK_URI and link.get("uri")]
    if not links:
        return data
    with pymupdf.open(stream=data, filetype="pdf") as out:
        for n, link in links:
            box = pymupdf.Rect(link["from"])
            uri = link["uri"]
            if uri.lower().startswith("mailto:"):
                uri = uri[:7] + copie.replaced(uri[7:], back)  # type: ignore[arg-type]
            out[n].insert_link({"kind": pymupdf.LINK_URI, "uri": uri,
                                "from": (box * doc[n].rotation_matrix).normalize() if modes[n] == "image" else box})
        return out.tobytes(garbage=3, deflate=True)


def _all_there(page: pymupdf.Page, pieces: list) -> bool:
    """Whether every text written in the page is read there, as many times as it was written."""
    flat = "".join(re.sub(r"\s", "", line.text) for line in copie._raw(page)[0])
    wanted: dict[str, int] = {}
    for piece in pieces:
        new = re.sub(r"\s", "", piece[3])
        wanted[new] = wanted.get(new, 0) + 1
    return all(flat.count(new) >= count for new, count in wanted.items() if new)


# ---- the work of the window -------------------------------------------------------------------

@dataclass
class _Work:
    ident: str
    revision: int | None = None                          # None for a pasted text
    text: str = ""
    read: list = field(default_factory=list)
    signed: bool = False
    index: index_biffage.Index | None = None
    back: Back | None = None
    seen: list[tuple[int, Seen]] = field(default_factory=list)      # (page, occurrence)
    rows: dict[str, tuple] = field(default_factory=dict)            # id: (ident, why, option)
    turn: int = 0                                        # the rows of a former choice are no longer rows


_lock = threading.RLock()
_works: dict[str, _Work] = {}                            # « document » and « texte »


def _current(ident: Any) -> _Work:
    work = next((w for w in _works.values() if w.ident == ident), None)
    if work is None:
        raise b.refuse("biffage_gone", "this work has ended")
    if work.revision is not None:
        with document.locked():
            if document._s.revision != work.revision:
                raise b.refuse("stale_revision", "the document changed since it was read")
    return work


def _held(kind: str) -> index_biffage.Index | None:
    """The index of the former work: its password is not asked again when the text is typed on."""
    return _works[kind].index if kind in _works else None


def forget() -> dict:
    with _lock:
        _works.clear()
    return {}


def read(revision: int, confirm_unprotect: bool = False) -> dict:
    """Read the document: ``{work, suggested, pages, unread, signed}``."""
    tessdata = ocr._tessdata()
    data, selected, signed = travail._source(revision, confirm_unprotect)
    got = travail._run(child_look, (data, tessdata), "lecture", len(selected))
    work = _Work(secrets.token_hex(8), revision, read=got, signed=signed)
    with _lock:
        if document._s.revision != revision:
            raise b.refuse("stale_revision", "the document changed during the reading")
        work.index = _held("document")
        _works["document"] = work
    return {"work": work.ident, "suggested": _suggested(work), "pages": len(selected), "signed": signed,
            "unread": [n for n, page in enumerate(got) if page["unread"]]}


def paste(text: str) -> dict:
    """Take a pasted text: ``{work, suggested}``."""
    if not isinstance(text, str) or not text.strip():
        raise b.refuse("retour_no_text", "no text", 422)
    if len(text) > MAX_TEXT:
        raise b.refuse("retour_long_text", "too long a text", 422)
    work = _Work(secrets.token_hex(8), text=text)
    with _lock:
        work.index = _held("texte")
        _works["texte"] = work
    return {"work": work.ident, "suggested": _suggested(work)}


def _look(work: _Work, back: Back) -> list[tuple[int, Seen]]:
    if work.revision is None:
        seen = back.seen(work.text)
        for one in seen:
            one.spot = range(one.start, one.end)
        return [(0, one) for one in seen]
    return [(n, one) for n, page in enumerate(work.read)
            for one in page_seen(b.PageText([b.Line(*line) for line in page["lines"]]), back,
                                 {tuple(place) for place in page["doubt"]})]


def _proof(seen: list[tuple[int, Seen]]) -> int:
    """How much what is found proves the index; 0 when nothing does."""
    strong = {s.ident for _n, s in seen if s.strong and s.why in ("", "written")}
    words = {w for _n, s in seen if not s.why for w in s.evidence}
    return len(strong) + len(words) if strong or len(words) > 1 else 0


def _others(but: str | None) -> tuple[list[tuple[str, Back]], int]:
    """The indexes that open without a password, and how many do not."""
    out, closed = [], 0
    for row in index_biffage.listed():
        if row["id"] == but:
            continue
        try:
            if row["locked"] or not row["readable"] or len(out) >= travail.MAX_SUGGESTED:
                raise b.refuse("biffage_index_locked", "not looked at")
            index = index_biffage.read(row["id"])
            out.append((row["id"], Back(index.entries, index.values)))
        except (DocumentError, ValueError):              # closed, or damaged
            closed += 1
    return out, closed


def _suggested(work: _Work) -> str | None:
    """The index the document proves; without a proof, the only one there is."""
    others, closed = _others(None)
    proofs = [(_proof(_look(work, back)), ident) for ident, back in others]
    best = max(proofs, default=(0, ""), key=lambda p: p[0])
    if best[0]:
        return best[1]
    return others[0][0] if len(others) == 1 and not closed else None


def _strangers(work: _Work, back: Back, seen: list[tuple[int, Seen]]) -> bool:
    """Whether a replacement made by an index, but not by this one, stands in the document."""
    if any(map(back.foreign, [work.text] if work.revision is None else [li[0] for page in work.read for li in page["lines"]])):
        return True
    texts = [(0, work.text)] if work.revision is None else [
        (n, line[0]) for n, page in enumerate(work.read) for line in page["lines"] if not line[3]]
    known = {re.sub(r"[^a-z0-9]", "", b.folded(s.shown)) for _n, s in seen}
    return any(not any(re.sub(r"[^a-z0-9]", "", m.group()) in k for k in known)
               for _n, text in texts for m in _STRANGERS.finditer(b.fold(text)[0]))


def choose(ident: str, index: str, password: str | None = None) -> dict:
    """What this index finds: ``{rows, more, fit, better}``, ``more`` the rows beyond those given. ``fit``: ``ok``; ``unsure``, nothing proves this
    index; ``other``, the document proves another one, ``better``, and nothing is given."""
    with _lock:
        work = _current(ident)
        key = next((w.index.key for w in _works.values() if w.index and w.index.ident == index), None)
        opened = index_biffage.read(index, password, key)
        back = Back(opened.entries, opened.values)
        seen = _look(work, back)
        others, closed = _others(index)
        proven = [(_proof(got), other, got) for other, theirs in others if _proof(got := _look(work, theirs))]
        mine, strange = _proof(seen), _strangers(work, back, seen)
        fit, better = "ok", None
        if not mine and proven:
            fit, better, seen = "other", max(proven, key=lambda p: p[0])[1], []
        elif not mine and (others or closed or strange):
            fit = "unsure" if seen else "ok"
        # at the same place, another index proven here says another value, or knows more words
        shared: dict[tuple, list[Seen]] = {(n, min(s.spot)): [] for n, s in seen if s.spot}
        for _p, _other, got in proven:
            for n, theirs in got:
                for place in theirs.spot:
                    if (n, place) in shared:
                        shared[n, place].append(theirs)
        for n, s in seen:
            plain = not s.strong and not (s.evidence and mine)
            against = any(len(o.spot) > len(s.spot) and o.why != "near" or len(o.spot) == len(s.spot)
                          and {p.key for p in o.options} - {p.key for p in s.options}
                          for o in shared.get((n, min(s.spot, default=-1)), ()))
            if not s.why and (fit == "unsure" or (strange and plain) or against):
                s.why = "index"
            if work.revision is not None and back._unwritten(s):
                s.why = "script"                         # given for a pasted text only
        work.index, work.back, work.seen, work.rows = opened, back, seen, {}
        rows = _rows(work)
        return {"rows": rows, "more": len(work.rows) - len(rows), "fit": fit, "better": better}


def _rows(work: _Work) -> list[dict]:
    """``[{id, found, value, count, why, place}]``, in the order of the document; two rows of one ``place``
    are two values for the same occurrences: one at most is ticked."""
    rows: dict[tuple, dict] = {}
    work.turn += 1
    for _n, s in work.seen:
        for o in s.options:
            row = rows.setdefault((s.ident, s.why, o.key), {
                "id": f"r{work.turn}n{len(rows) + 1}", "found": s.shown, "value": o.shown, "count": 0, "why": s.why,
                "genre": s.genre, "place": ""})
            row["count"] += 1
    places: dict[tuple, str] = {}
    for key, row in rows.items():
        row["place"] = places.setdefault(key[:2], row["id"])
        work.rows[row["id"]] = key
    out = sorted(rows.values(), key=lambda r: bool(r["why"]))
    return out[:b.MAX_ROWS]


def _ticked(work: _Work, ticked: Any) -> dict[tuple, tuple]:
    if not isinstance(ticked, list) or any(row not in work.rows for row in ticked):
        raise b.refuse("biffage_gone", "no such row", 404)
    if not ticked:
        raise b.refuse("biffage_nothing", "nothing is ticked", 422)
    out: dict[tuple, tuple] = {}
    for row in set(ticked):
        ident, why, option = work.rows[row]
        if why == "script":
            raise b.refuse("retour_script", "no font writes this alphabet", 422, row=row)
        if (ident, why) in out:
            raise b.refuse("retour_two_values", "two values for one place", 422, row=row)
        out[ident, why] = option
    return out


def _picked(work: _Work, chosen: dict[tuple, tuple]) -> list[tuple[int, Seen, Option]]:
    return [(n, s, next(o for o in s.options if o.key == chosen[s.ident, s.why])) for n, s in work.seen
            if (s.ident, s.why) in chosen]


def convert(ident: str, ticked: list[str]) -> dict:
    """The pasted text with its true values: ``{text, replaced}``."""
    with _lock:
        work = _current(ident)
        if work.revision is not None:
            raise b.refuse("biffage_gone", "not a pasted text")
        out, at = [], 0
        picked = _picked(work, _ticked(work, ticked))
        for _n, _s, o in picked:
            for start, end, new in o.tokens:
                out.append(work.text[at:start] + new)
                at = end
        return {"text": "".join(out) + work.text[at:], "replaced": len(picked)}


def proposed_name(ident: str) -> dict:
    """The name of the document as it is: no true value goes in the name of a file by itself."""
    with _lock:
        _current(ident)
    with document.locked():
        path = document._s.path
        stem = os.path.basename(path) if path else secours.suggested_name()
    stem = re.sub(r"(?i)\.pdf$", "", stem)
    return {"name": partage.clean_name(re.sub(r"(?i) biffé$", "", stem)) + " (vraies valeurs).pdf"}


def save(ident: str, ticked: list[str], path: str, overwrite: bool = False, confirm_unprotect: bool = False) -> dict:
    """The copy with the true values, written where the user chose once it was read again."""
    target = pages.check_target(path, ".pdf", overwrite)
    with _lock:
        work = _current(ident)
        if work.revision is None:
            raise b.refuse("biffage_gone", "not a document")
        chosen = _ticked(work, ticked)
        picked = _picked(work, chosen)
        back = Back(work.back.entries, work.back.values, {(*key, option) for key, option in chosen.items()})
        todo: dict[int, list] = {}
        for k, (n, s, o) in enumerate(picked):
            todo.setdefault(n, []).extend((*p, s.genre, k) for p in o.pieces)
    data, _all, signed = travail._source(work.revision, confirm_unprotect)
    got = travail._run(child_back, (data, ocr._tessdata(), back, todo, work.read), "ecriture", len(work.read))
    if got["report"]["missing"]:
        raise b.refuse("retour_unwritten", "a value is not read in the copy", 409, page=got["report"]["missing"][0])

    def write(tmp: str) -> None:
        with open(tmp, "wb") as fh:
            fh.write(got["data"])

    pages.write_atomic(target, write)
    return {**got["report"], "replaced": len(picked) - got["report"]["covered"], "unread": [n for n, page in enumerate(work.read) if page["unread"]],
            "signature_lost": signed, "path": target, "name": os.path.basename(target), "size": len(got["data"])}
