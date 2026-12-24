"""How a text of a picture is drawn, measured in its pixels: ``image_page`` of ``biffage_copie``
writes a replacement that looks like the words around it.

The box the recognition gives to a word is the one of its whole line, with some paper and at times
the top of the line under it: neither the size nor the baseline of the letters can be read from it.
Here they come from the ink, with the family (``scanedit``), the weight, the width of the letters
and the colour. Everything is in points, in the frame of the line (its text goes to the right)."""

from __future__ import annotations

import itertools
import math
import re
import statistics
from dataclasses import dataclass

import pymupdf

from app.engine import scanedit

_CONTRAST = 0.45                 # share of the way from the paper to the ink that makes a letter
_ROWS = 32                       # height the letters are compared at
_LETTERS = re.compile(r"[^\W\d_]{2,}")
_SERIF = 0.12                    # what it must gain in letters of 18 pixels or less, where any stroke looks like one
_masks: dict[tuple, tuple] = {}


@dataclass
class Word:
    """The ink of a word: its first and last rows, its columns, and its mask."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    mask: object
    colour: tuple
    weight: float                # share of its box that its ink would fill, drawn sharp


@dataclass
class Hand:
    """What writes like a line: the ``plan`` of a font, its ``size``, the horizontal ``scale``."""

    family: str
    bold: bool
    size: float
    scale: float
    colour: tuple

    @property
    def plan(self):
        return scanedit._font_plan(self.family, self.bold)

    def draws(self, text: str) -> bool:
        return scanedit._draws(self.plan, text)

    def left(self, text: str) -> float:
        """The paper before the first letter of ``text``."""
        return scanedit._word_extent(self.family, text)[0] * self.size * self.scale

    def baseline(self, words: list[Word]) -> float:
        return statistics.median(w.bottom - scanedit._word_extent(self.family, w.text)[2] * self.size for w in words)


def band(ink, first: int, last: int) -> tuple[int, int, int, int] | None:
    """(top, bottom, least, most) in rows of ``ink`` for the text whose box goes from ``first`` to
    ``last``: its letters, and how far around them no other line starts. None when the box may hold
    two lines: nobody can say then which one is the text, and the whole box goes."""
    rows = ink.sum(axis=1)
    if not rows[first:last].any():
        return None
    inside = rows.copy()
    inside[:first] = inside[last:] = 0
    top, bottom = scanedit._band(inside)
    tall = bottom - top
    if top and rows[top - 1]:                            # letters out of the box, or those of a line that touches
        some = range(max(0, top - round(0.3 * tall)), top + round(0.15 * tall) + 1)
        top = min(some, key=lambda k: (rows[k], abs(k - top)))
        top += bool(rows[top] == 0)
    if bottom < len(rows) and rows[bottom]:
        some = range(bottom - round(0.15 * tall) - 1, min(len(rows), bottom + round(0.3 * tall) + 1))
        bottom = min(some, key=lambda k: (rows[k], abs(k - bottom)))
    least, most = 0, len(rows)
    for a, b in scanedit._runs_of(rows):
        if a < bottom and top < b:
            least, most = max(least, top) if a < top else least, min(most, bottom) if b > bottom else most
            continue
        within = min(b, last) - max(a, first)
        if within > 0.4 * (bottom - top) or within > 0.5 * (b - a) and b - a > 0.3 * (bottom - top):
            return None
        if within > 0.5 * (b - a):                       # a dot, an accent: it goes with the letters
            top, bottom = min(top, a), max(bottom, b)
        elif b <= top:
            least = max(least, b)
        else:
            most = min(most, a)
    return top, bottom, least, most


_OUT = 0.35                      # of the height of the letters: how far an accent or a tail goes out of their rows
_NEAR = 0.22                     # as far over the letters, a small mark alone is their accent


def beyond(ink, first: int, last: int, left: int, right: int, tall: int):
    """The ink of the letters painted over in the rows ``first`` to ``last`` and the columns ``left`` to
    ``right`` that goes out of them: the accent of a capital, the tail of a letter, between the letters of
    a line that is too near. What may be of either goes. ``tall``: the height of the letters."""
    import cv2
    import numpy as np

    count, names, stats, _middles = cv2.connectedComponentsWithStats(ink.astype(np.uint8), connectivity=8)
    out = np.zeros_like(ink)
    held = np.bincount(names[first:last, left:right].ravel(), minlength=count)
    for n in range(1, count):
        x, y, wide, high, area = (int(v) for v in stats[n])
        over, under = first - y, y + high - last
        if held[n] == area:
            continue
        if not held[n]:                                  # a mark on its own
            middle = x + wide / 2
            if left <= middle < right and high <= _OUT * tall and wide <= tall and 0 <= first - (y + high) <= _NEAR * tall:
                out |= names == n
            continue
        aside = max(left - x, x + wide - right)
        if under > 0 and high <= _OUT * tall and held[n] < 0.5 * area:
            continue                                     # an accent of the line under it
        if over <= _OUT * tall and under <= _OUT * tall:
            if aside <= 0 or aside <= _OUT * tall and held[n] > 0.5 * area:
                out |= names == n
            continue
        rows = np.flatnonzero((names[first:last, left:right] == n).any(axis=1))
        if len(rows) and rows[-1] - rows[0] >= 0.4 * tall:       # a letter that touches one of the next line
            some = names == n
            some[:max(0, first - round(0.3 * tall))] = some[last + round(0.3 * tall):] = False
            some[:, :left] = some[:, right:] = False
            out |= some
    return out


def bared(pixels, zoom: float) -> tuple:
    """(how far each pixel is from its paper, the thin lines along the rows): the bands of colour are the
    paper of what is written on them, and a line drawn through a text or around it is taken out."""
    import cv2
    import numpy as np

    gray = pixels.astype(np.int16).mean(axis=2)
    ground = float(np.bincount(gray[::3, ::3].astype(int).ravel(), minlength=256).argmax())
    far = np.abs(gray - ground)
    # a band: what is left of the ink, on a small picture, once the letters are worn away
    step = max(1, round(zoom / 1.5))
    unit = zoom / step                                   # the pixels of the small picture in a point
    near = max(1, round(6 * unit))                       # the holes of white letters
    rim = max(2, round(3 * unit))                        # what the wear takes at a corner
    for turn in range(5):                                # bands that touch are one shape: a colour at a time
        small = (far[::step, ::step] > 14).astype(np.uint8)
        worn = cv2.morphologyEx(small, cv2.MORPH_OPEN, np.ones((rim, rim), np.uint8))
        count, names, stats, _middles = cv2.connectedComponentsWithStats(worn, connectivity=4)
        bands = [n for n in range(1, count) if stats[n][2] >= 25 * unit and stats[n][3] >= 6 * unit]
        done = True
        for n in bands:
            x, y, wide, high, _area = stats[n]
            x0, y0, x1, y1 = max(0, x - rim), max(0, y - rim), x + wide + rim, y + high + rim
            held = cv2.copyMakeBorder((names[y0:y1, x0:x1] == n).astype(np.uint8), near, near, near, near, cv2.BORDER_CONSTANT)
            held = cv2.morphologyEx(held, cv2.MORPH_CLOSE, np.ones((2 * near + 1,) * 2, np.uint8))[near:-near, near:-near]
            y0, x0 = y0 * step, x0 * step
            spot = pixels[y0:y0 + held.shape[0] * step, x0:x0 + held.shape[1] * step].astype(np.int16)
            held = cv2.resize(held, (spot.shape[1], spot.shape[0]), interpolation=cv2.INTER_NEAREST)
            zone = far[y0:y0 + spot.shape[0], x0:x0 + spot.shape[1]]
            inside = held.astype(bool) & (zone > 14)
            if not inside.any():
                continue
            some = spot[inside]
            kinds = (some >> 3) @ np.array([1024, 32, 1])[:some.shape[1]]
            paper = np.median(some[kinds == np.bincount(kinds).argmax()], axis=0)
            flat = np.abs(spot - np.roll(spot, step, axis=1)).max(axis=2) < 25
            if flat[inside].mean() < (0.65 if not turn else 0.75):
                continue                                 # a small blurred text, whose letters touch
            done = False
            own = np.abs(spot - paper).max(axis=2).astype(far.dtype)
            heart = cv2.erode(held, np.ones((2 * step + 5,) * 2, np.uint8), borderValue=0).astype(bool)
            # on its edge, the paper of the page counts too, and what is between the two colours
            edge = cv2.dilate(held, np.ones((2 * rim * step + 1,) * 2, np.uint8)).astype(bool) & ~heart & (zone > 14)
            way = paper - ground
            part = np.clip(((spot[edge] - ground) @ way) / max(1.0, float(way @ way)), 0, 1)
            edge[edge] = np.abs(spot[edge] - ground - part[:, None] * way).max(axis=1) < 40
            _count, parts = cv2.connectedComponents((edge | heart).astype(np.uint8), connectivity=8)
            held_in = np.zeros(_count, bool)             # not a letter of the page next to the band
            held_in[np.unique(parts[heart])] = True
            zone[edge & held_in[parts]] = 0
            zone[heart] = own[heart] if not turn else np.minimum(own, zone)[heart]
        if done:
            break
    ruled = np.zeros(far.shape, bool)
    for turned in (False, True):
        shown = far.T if turned else far
        ink = np.ascontiguousarray(shown > 40).astype(np.uint8)
        lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, max(3, round(25 * zoom))), np.uint8))
        count, names, stats, _middles = cv2.connectedComponentsWithStats(lines, connectivity=8)
        thin = stats[:, 3] <= max(4, 2.2 * zoom)
        thin[0] = False
        for n in np.flatnonzero(thin):                   # a row of blurred letters is pale between them
            x, y, wide, high, _area = stats[n]
            held = np.where(names[y:y + high, x:x + wide] == n, shown[y:y + high, x:x + wide], 0).max(axis=0)
            pale, usual = np.percentile(held, (5, 40))
            thin[n] = pale >= 0.7 * usual
        lines = thin[names]
        if not lines.any():
            continue
        grown = cv2.dilate(lines.astype(np.uint8), np.ones((5, 1), np.uint8)).astype(bool)
        rest = ink.copy()
        rest[grown] = 0                                  # the letters it cuts are joined again
        joined = cv2.morphologyEx(rest, cv2.MORPH_CLOSE, np.ones((round(1.5 * zoom) + 7, 1), np.uint8)).astype(bool)
        shown[grown & ~joined] = 0
        if not turned:
            ruled = lines
    return far, ruled


def struck(ruled, box: tuple) -> bool:
    """Whether one of the lines ``ruled`` goes through the letters of ``box``, in pixels."""
    x0, y0, x1, y1 = box
    tall = y1 - y0
    zone = ruled[max(0, y0 + round(0.25 * tall)):max(0, y1 - round(0.28 * tall)), max(0, x0):max(0, x1)]
    return bool(zone.size) and float(zone.any(axis=0).mean()) > 0.6


def unread(far, boxes: list[tuple], zoom: float) -> bool:
    """Whether a picture holds a row of letters that no word read covers: ``far``, how far each pixel is
    from the paper; ``boxes``, in pixels, those of the words."""
    import cv2
    import numpy as np

    _count, _names, stats, middles = cv2.connectedComponentsWithStats((far > 60).astype(np.uint8), connectivity=8)
    covered = np.zeros(far.shape, bool)
    for x0, y0, x1, y1 in boxes:
        grow = round(0.15 * min(y1 - y0, x1 - x0)) + 1
        covered[max(0, y0 - grow):y1 + grow, max(0, x0 - grow):x1 + grow] = True
    x, y, wide, high, area = stats.T
    like = (high >= 3 * zoom) & (high <= 30 * zoom) & (wide <= 2.5 * high) & (area >= 0.1 * wide * high) & (area <= 0.85 * wide * high)
    like &= ~covered[np.minimum(middles[:, 1].astype(int), far.shape[0] - 1), np.minimum(middles[:, 0].astype(int), far.shape[1] - 1)]
    like[0] = False
    left = np.flatnonzero(like)
    left = left[np.argsort(x[left])]
    ends: list[list] = []                                # of each row: its last letter, how many it has
    for n in left:
        row = next((r for r in ends if 0 <= x[n] - (x[r[0]] + wide[r[0]]) + 0.3 * high[n] <= 1.2 * high[n]
                    and abs(y[n] + high[n] - y[r[0]] - high[r[0]]) <= 0.4 * high[n] and 0.5 <= high[n] / high[r[0]] <= 2), None)
        if row:
            row[0], row[1] = n, row[1] + 1
        else:
            ends.append([n, 1])
    return any(count >= 6 for _n, count in ends)


def crossed(far, rows: list[list[tuple]], zoom: float) -> bool:
    """Whether a text goes through the lines of a page, a quarter turn away, close to their words or over
    them: its ink fills the blank between a line and the next, twice or more at the same place, where a
    text has only a few tails. ``rows``: the (word, box in pixels) of each line."""
    import numpy as np

    dark = far > 50
    lines, slopes, talls = [], [], []
    for row in rows:
        good = []
        for word, (x0, y0, x1, y1) in row:
            many = dark[max(0, y0):y1, max(0, x0):x1].sum(axis=1)
            if len(word) < 3 or not many.size or not many.any():
                continue
            body = np.flatnonzero(many >= 0.35 * np.sort(many)[-max(1, len(many) // 5)])
            parts = np.split(body, np.flatnonzero(np.diff(body) > 1.5 * zoom) + 1)
            body = max(parts, key=lambda run: int(many[run].sum()))      # a slanted box holds some of the next line
            good.append((0.5 * (x0 + x1), max(0, y0) + body[-1] + 1))
            if word.isalpha() and word.islower():
                talls.append(1.4 * (body[-1] + 1 - body[0]))     # the small letters, then the capitals
        if good:
            lines.append((good, min(b[0] for _w, b in row), max(b[2] for _w, b in row)))
            if good[-1][0] - good[0][0] > 80 * zoom:
                slopes.append((good[-1][1] - good[0][1]) / (good[-1][0] - good[0][0]))
    if len(lines) < 3 or not talls:
        return False
    slope, tall = statistics.median(slopes) if slopes else 0.0, statistics.median(talls)
    kept = sorted((statistics.median(y - slope * x for x, y in good), x0, x1) for good, x0, x1 in lines)
    ink = np.zeros((far.shape[0] + 1, far.shape[1]), np.int32)
    np.cumsum(dark, axis=0, out=ink[1:])
    wide, hits, after = max(3, round(5 * zoom)), {}, {}
    for i, (base, x0, x1) in enumerate(kept):
        for low, a, z in kept[i + 1:]:
            gap = low - base - tall
            if gap > 1.6 * tall:
                break
            if gap < 0.15 * tall or min(x1, z) <= max(x0, a):
                continue
            xs = np.arange(max(0, int(min(x0, a) - 18 * zoom)), min(far.shape[1], int(max(x1, z) + 18 * zoom)))
            top = np.clip(base + slope * xs + 0.12 * tall, 0, far.shape[0]).astype(int)
            end = np.clip(low - tall + slope * xs - 0.05 * tall, 0, far.shape[0]).astype(int)
            part = np.where(end > top, (ink[end, xs] - ink[top, xs]) / np.maximum(1, end - top), 0.0)
            full = np.zeros(far.shape[1], bool)
            full[xs] = np.convolve(part, np.ones(wide) / wide, "same") > 0.25
            hits[i], after[i] = full, low
            break
    starts = {base: i for i, (base, _x0, _x1) in enumerate(kept)}
    least = np.ones(round(3 * zoom))                     # a tail over an accent, twice, is not as wide
    return any(np.convolve(full & hits[starts[after[i]]], least, "valid").max() > len(least) - 0.5
               for i, full in hits.items() if starts[after[i]] in hits)


def cut(ink, kept: int, text: str, tall: int) -> int | None:
    """The column before which the ``kept`` first characters of ``text``, a word whose ``ink`` this is, are
    written and the others are not; None when it cannot be told. ``tall``: the height of the letters."""
    runs = columns(ink)
    if len(runs) == len(text) and _one_each(runs, text, tall):
        return (runs[kept - 1][1] + runs[kept][0] + 1) // 2
    if len(runs) <= kept or any(c.isalnum() for c in text[:kept]):
        return None
    for (a, b), c in zip(runs, text[:kept]):             # commas and brackets: each is a mark of its own
        rows = ink[:, a:b].any(axis=1).nonzero()[0]
        if b - a > 0.4 * tall or c in ".,'’" and rows[-1] - rows[0] > 0.5 * tall:
            return None
    return (runs[kept - 1][1] + runs[kept][0] + 1) // 2


_PLAIN = pymupdf.Font("helv")


def _one_each(runs: list[tuple[int, int]], text: str, tall: int) -> bool:
    """Whether each of the ``runs`` of columns may be the letter of ``text`` of the same rank: « 8) » in one
    run and a quote in two make the right number too."""
    ends = [0.0, *itertools.accumulate(_PLAIN.glyph_advance(ord(c)) or 0.5 for c in text)]
    first, last = runs[0][0], runs[-1][1]
    step = (last - first) / ends[-1]
    return all(abs((a + z) / 2 - first - step * (ends[k] + ends[k + 1]) / 2) < 0.25 * tall
               and z - a < 1.3 * step * (ends[k + 1] - ends[k]) + 0.1 * tall for k, (a, z) in enumerate(runs))


def columns(ink) -> list[tuple[int, int]]:
    """The runs of columns that hold some ink."""
    return [(int(a), int(b)) for a, b in scanedit._runs_of(ink.any(axis=0))] if ink.any() else []


def ink_of(zone, paper) -> object:
    """The pixels of ``zone`` nearer to its ink than to the ``paper``."""
    import numpy as np

    far = np.abs(zone.astype(int) - np.array(paper)).max(axis=2)
    strong = far[far > 40]
    if not len(strong):
        return far > 255
    return far > max(40, _CONTRAST * np.percentile(strong, 90))


def word(text: str, zone, first: int, last: int, x: float, y: float, zoom: float, paper) -> Word | None:
    """``text`` in ``zone``, upright, whose corner is at ``x``, ``y``; its box goes from the row
    ``first`` to the row ``last``."""
    import numpy as np

    ink = ink_of(zone, paper)
    rows = band(ink, first, last)
    if rows is None:
        return None
    top, bottom = rows[:2]
    cols = np.flatnonzero(ink[top:bottom].any(axis=0))
    if bottom - top < 4 or len(cols) < 2:
        return None
    mask = ink[top:bottom, cols[0]:cols[-1] + 1]
    shown = zone[top:bottom, cols[0]:cols[-1] + 1].astype(int)
    letters = shown[mask]
    far = np.abs(letters - np.array(paper)).sum(axis=1)
    colour = np.median(letters[far >= np.percentile(far, 75)], axis=0)
    # thin letters drawn small never get black: their ink is counted as a share of a full black
    dark = max(colour) < 128 and max(colour) - min(colour) < 40 and min(paper) > 160
    full = max(paper) if dark else np.abs(colour - np.array(paper)).max()
    grey = np.abs(shown - np.array(paper)).max(axis=2) / max(1.0, float(full))
    return Word(text, float(x + cols[0] / zoom), float(x + (cols[-1] + 1) / zoom), float(y + top / zoom),
                float(y + bottom / zoom), mask, tuple(int(v) for v in colour), float(np.minimum(grey, 1).mean()))


def _draw(texts: list[str], family: str, bold: bool) -> None:
    """Keep the shapes of ``texts`` in that font, drawn on one page: putting a font in a page is what is
    slow. The same drawing as ``scanedit._mask_of``."""
    import numpy as np

    if len(_masks) > 4000:
        _masks.clear()
    plan, size, row = scanedit._font_plan(family, bold), 60.0, 120
    with pymupdf.open() as doc:
        page = doc.new_page(width=40 + 1.2 * max(plan.width(text, size) for text in texts), height=row * len(texts))
        pen = pymupdf.TextWriter(page.rect)
        for k, text in enumerate(texts):
            pen.append((20, row * k + size * 1.4), text, font=plan.font, fontsize=size)
        pen.write_text(page)
        pix = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False)
    ink = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.stride)[:, :pix.width] < 128
    for k, text in enumerate(texts):
        mask = scanedit._crop_scaled(ink[row * k:row * (k + 1)], 64)
        _masks[text, family, bold] = (mask, mask.shape[1] / mask.shape[0], float(mask.mean())) if mask is not None else (None, 1.0, 0.0)


def shapes(texts: list[str], family: str) -> dict[str, object]:
    """The mask of each of ``texts`` in the regular font of ``family``."""
    new = [text for text in texts if (text, family, False) not in _masks]
    if new:
        _draw(new, family, False)
    return {text: _drawn(text, family, False)[0] for text in texts}


def _drawn(text: str, family: str, bold: bool) -> tuple:
    """(mask, width over height, share of the box inked) of ``text`` in that font."""
    if (text, family, bold) not in _masks:
        _draw([text], family, bold)
    return _masks[text, family, bold]


def _overlap(a, b) -> float:
    """The share of ink two masks have in common, brought to the same box."""
    import numpy as np

    rows, cols = _ROWS, max(8, round(_ROWS * a.shape[1] / a.shape[0]))
    a, b = (m[(np.arange(rows) * m.shape[0] / rows).astype(int)][:, (np.arange(cols) * m.shape[1] / cols).astype(int)]
            for m in (a, b))
    return float((a & b).sum() / max(1, (a | b).sum()))


def _marks(words: list[Word]) -> dict[str, float]:
    """How well the letters of each family cover those of the longest words, and make them all wider
    or narrower by the same share: a typewriter gives an « I » the width of an « M »."""
    sample = sorted((w for w in words if _LETTERS.fullmatch(w.text)), key=lambda w: -len(w.text))[:8]
    out = {}
    for family in scanedit._FAMILIES:
        known = [w for w in sample if scanedit._draws(scanedit._font_plan(family, False), w.text)]
        for bold in (False, True) if known else ():
            new = list(dict.fromkeys(w.text for w in known if (w.text, family, bold) not in _masks))
            if new:
                _draw(new, family, bold)
            fonts = [_drawn(w.text, family, bold) for w in known]
            wide = [math.log(w.mask.shape[1] / w.mask.shape[0] / f[1]) for w, f in zip(known, fonts)]
            usual = statistics.median(wide)
            alike = statistics.median(_overlap(w.mask, f[0]) for w, f in zip(known, fonts))
            mark = alike - 2 * statistics.mean(abs(v - usual) for v in wide) - 0.5 * abs(usual)
            if family == "serif":
                mark -= _SERIF * min(1.0, max(0.0, (30 - statistics.median(w.mask.shape[0] for w in known)) / 12))
            out[family] = max(mark, out.get(family, -math.inf))
    return out


def _family(words: list[Word], around: list[Word]) -> str:
    """The family of the ``words`` of a line; one word says little, none nothing: ``around`` counts then."""
    own, near = _marks(words), _marks(around) if len(words) < 2 else {}
    some = [f for f in scanedit._FAMILIES if f in own or f in near]
    return max(some, key=lambda f: own.get(f, 0.0) + 0.5 * near.get(f, 0.0), default="sans")


def _bold(words: list[Word], family: str) -> bool:
    """Whether the quantity of ink, which a blurred picture keeps, is nearer to the bold font."""
    votes = []
    for w in sorted(words, key=lambda w: -len(w.text))[:6]:
        regular, bold = (_drawn(w.text, family, some)[2] for some in (False, True))
        if bold > regular > 0:
            votes.append((w.weight - regular) / (bold - regular))
    return bool(votes) and statistics.median(votes) > 0.6


def hand(words: list[Word], around: list[Word]) -> Hand | None:
    """How ``words``, those of a line, are written; ``around`` tells the family of a line of digits."""
    lettered = [w for w in words if _LETTERS.fullmatch(w.text)]
    family = _family(lettered, around)
    known = [w for w in words if any(c.isalnum() for c in w.text)
             and scanedit._draws(scanedit._font_plan(family, False), w.text)]
    if not known:
        return None
    sizes = []
    for w in known:
        _left, above, below = scanedit._word_extent(family, w.text)
        sizes.append((w.bottom - w.top) / max(0.1, above + below))
    size = float(statistics.median(sizes))
    bold = _bold(known, family)
    plan = scanedit._font_plan(family, bold)
    wide = [(w.x1 - w.x0) / plan.width(w.text, size) for w in known if len(w.text) > 2] or [1.0]
    longest = sorted(known, key=lambda w: -len(w.text))[:5]
    colour = tuple(statistics.median(w.colour[k] for w in longest) for k in range(3))
    if max(colour) < 128 and max(colour) - min(colour) < 40:     # written thin again, they would get paler still
        share = statistics.median(w.weight / max(0.01, _drawn(w.text, family, bold)[2]) for w in longest)
        colour = tuple(min(v, 255 * max(0.0, 1 - share)) for v in colour)
    return Hand(family, bold, size, min(1.25, max(0.75, float(statistics.median(wide)))), colour)
