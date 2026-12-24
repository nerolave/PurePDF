"""A name of another alphabet known by the drawing of its letters: the recognition only reads the Latin
ones, and gives « Зоя » as « 304 », « Илья » as « Hi1b4 ». ``named`` puts the word back where the ink of
the page has the shape of the name drawn in one of the usual fonts; ``Finder`` then finds it as written.

A word alone is known by a close likeness only; two words of the name side by side, by a lesser one."""

from __future__ import annotations

import math
import os
import re

import pymupdf

from app.engine import biffage_encre, fonts, scanedit
from app.engine.biffage import (_COMMON, _DENSE, _FIRST, _STOP, _TITLES, Item, RTL, fold, foreign, framed, said,
                                unframed)

_ROWS, _COLS = 32, 160           # the frame the shapes are compared in
_ALONE, _SHORT = 0.75, 0.86      # what makes a word alone, and one of four letters or less
_INITIAL = 0.7                   # what makes the initial beside a word of the name
_PAIR = 0.5                      # what makes each of two words of a name that follow each other
_SPACE = 0.2                    # of the height of the letters: the least blank between two words
_GLUED = 0.08                    # what a word glued to the next ones must have more
READ = 0.4                      # what makes the word read upright
_GAPS = (0.08, 0.14, 0.2, 0.27, 0.36)        # of the height of the letters: what may part two words
_MORE = ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "georgiai.ttf", "verdana.ttf", "verdanab.ttf", "segoeui.ttf", "georgia.ttf", "cambriab.ttf",
         "tahoma.ttf")
_drawings: dict[str, list] = {}
_files: list[pymupdf.Font] = []


def alike(words: list[tuple[str, object]]) -> list[bool]:
    """For each (word read, its ink), whether the ink may be that word, drawn in one of three fonts. A few
    different figures are proof enough: letters lying on their side give « O », « m » or « N »."""
    sure = [len(set(text) & set("2345679")) > 2 and _whole(ink) is not None for text, ink in words]
    marks = iter(looks([w for w, good in zip(words, sure) if not good]))
    return [good or next(marks) >= READ for good in sure]


def looks(words: list[tuple[str, object]]) -> list[float]:
    """For each (word read, its ink), how much the ink looks like that word, in the best of three fonts."""
    drawn, out = {}, []
    for family in scanedit._FAMILIES if words else ():
        new = [t for t in dict.fromkeys(text for text, _ink in words) if scanedit._draws(scanedit._font_plan(family, False), t)]
        drawn[family] = biffage_encre.shapes(new, family)
    for text, ink in words:
        mask = _whole(ink)
        if mask is None or min(mask.shape) < 3:
            out.append(-1.0)
        else:
            mine, wide = _soft(mask)
            out.append(max((float(mine @ v) - 0.5 * abs(wide - w) for some in drawn.values()
                            if some.get(text) is not None for v, w in [_soft(some[text])]), default=-1.0))
    return out


def _fonts() -> list[pymupdf.Font]:
    if not _files:
        some = [fonts.font_file(key, style) for key in ("sans", "serif", "mono") for style in (0, 1)]
        some += [fonts.font_file(key, 2) for key in ("sans", "serif")]
        some += [os.path.join(fonts.FONTS_DIR, name) for name in _MORE]
        _files.extend(pymupdf.Font(fontfile=path) for path in some if path and os.path.isfile(path))
    return _files


def _soft(mask):
    """A mask brought to the common frame, its strokes a little spread: (vector, log of its proportions)."""
    import cv2
    import numpy as np

    small = cv2.GaussianBlur(cv2.resize(mask.astype(np.float32), (_COLS, _ROWS), interpolation=cv2.INTER_AREA), (0, 0), 1.2)
    small = small.ravel() - small.mean()
    return small / (float(np.linalg.norm(small)) + 1e-9), math.log(mask.shape[1] / mask.shape[0])


def _whole(ink):
    """``ink`` cropped to its ink, or None."""
    import numpy as np

    rows, cols = np.flatnonzero(ink.any(axis=1)), np.flatnonzero(ink.any(axis=0))
    return ink[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1] if len(rows) else None


def _drawn(word: str) -> list:
    """(as written, vector, proportions) of ``word`` in each font and each way to write its capitals."""
    import numpy as np

    if word not in _drawings:
        if len(_drawings) > 500:
            _drawings.clear()
        out = []
        for text in dict.fromkeys((word, word.capitalize(), word.upper())):
            for font in _fonts():
                if not all(font.has_glyph(ord(c)) for c in text):
                    continue
                with pymupdf.open() as doc:
                    page = doc.new_page(width=30 + 1.1 * font.text_length(text, 40), height=90)
                    pen = pymupdf.TextWriter(page.rect)
                    pen.append((12, 58), text, font=font, fontsize=40)
                    pen.write_text(page)
                    pix = page.get_pixmap(colorspace=pymupdf.csGRAY, alpha=False)
                    ink = _whole(np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width] < 128)
                if ink is not None:
                    out.append((text, *_soft(ink)))
        _drawings[word] = out
    return _drawings[word]


def _spots(gray, box: tuple, zoom: float) -> dict[tuple, object]:
    """{box in pixels: (ink, whether it is glued to others)} of what may be the word read in ``box``:
    the recognition tells the line, the blanks between the letters where the word starts and stops."""
    import numpy as np

    tall = box[3] - box[1]
    if not 4 <= tall <= 60:
        return {}
    x0, x1 = max(0, int((box[0] - 3 * tall) * zoom)), min(gray.shape[1], int((box[2] + 3 * tall) * zoom))
    y0, y1 = max(0, int((box[1] - 0.35 * tall) * zoom)), min(gray.shape[0], int((box[3] + 0.35 * tall) * zoom))
    left, right = max(0, int(box[0] * zoom) - x0), int(box[2] * zoom) - x0 + 1
    first, last = max(0, int(box[1] * zoom) - y0), int(box[3] * zoom) - y0
    zone = gray[y0:y1, x0:x1]
    core = zone[first:last + 1, left:right]
    if not core.size:
        return {}
    far = np.abs(zone - int(np.bincount(core.ravel(), minlength=256).argmax()))
    ink = far > max(25, 0.45 * float(np.percentile(far[:, left:right], 97)))
    rows = biffage_encre.band(ink[:, left:right], first, last) or (first, last)
    top, bottom = rows[:2]
    tall = bottom - top
    edges = np.flatnonzero(np.diff(np.concatenate(([0], ink[top:bottom].any(axis=0).astype(int), [0]))))
    starts, ends = edges[::2], edges[1::2]
    if not len(starts) or tall < 6:
        return {}
    wide = [math.inf, *(starts[1:] - ends[:-1]), math.inf]                 # the blank before each piece of ink
    small = []                                           # a comma, a hyphen
    for a, z in zip(starts, ends):
        lit = np.flatnonzero(ink[top:bottom, a:z].any(axis=1))
        small.append(bool(lit[-1] - lit[0] < 0.4 * tall))
    thin = [bool(z - a < 0.35 * tall) for a, z in zip(starts, ends)]                                      # a bracket

    def edge(k: int, way: int) -> bool:
        """Whether a word may start (``way`` -1) or stop (1) at the piece ``k``."""
        if wide[k + (way > 0)] >= _SPACE * tall or small[k + way]:
            return True
        k += way
        return thin[k] and (wide[k + (way > 0)] >= _SPACE * tall or small[k + way])

    spans, glued = set(), set()
    for gap in _GAPS:
        first_ones = [k for k in range(len(starts)) if wide[k] >= gap * tall or small[k] or small[k - 1]]
        for a, z in zip(first_ones, [*(k - 1 for k in first_ones[1:]), len(ends) - 1]):
            for i in (a, a + 1):                         # a comma, a bracket that touches the word
                for j in (z, z - 1):
                    if i <= j and (i == a or thin[a]) and (j == z or thin[z]) and edge(i, -1) and edge(j, 1):
                        spans.add((int(starts[i]), int(ends[j])))
            if gap != _GAPS[-1] or z == a:
                continue
            marks = [a - 1, *(k for k in range(a, z + 1) if ends[k] - starts[k] < 0.45 * tall), z + 1]     # « Nom:Zoé/Léa; »
            for n, i in enumerate(marks):
                glued |= {(int(starts[i + 1]), int(ends[j - 1])) for j in marks[n + 1:n + 6] if j > i + 1}
    out = {}
    for a, z in [*(glued - spans), *spans]:
        if z > left and a < right and 0.3 * tall < z - a < 25 * tall and a > 0 and z < ink.shape[1]:
            mask = _whole(ink[top:bottom, a:z])
            if mask is not None and mask.shape[0] > 5:
                out[(x0 + a, y0 + top, x0 + z, y0 + bottom)] = mask, (a, z) not in spans
    return out


def _follow(a: tuple, b: tuple) -> bool:
    """Whether the word in ``b`` comes just after the one in ``a``, maybe past an initial."""
    tall = max(a[3] - a[1], b[3] - b[1])
    return 0 <= b[0] - a[2] < 2.2 * tall and min(a[3], b[3]) - max(a[1], b[1]) > 0.4 * tall


def _found(spots: dict, words: list[list[str]], read) -> list[tuple]:
    """(box, word as written) of the words of the names, ``words``, whose shape is in ``spots``.
    ``read(box)``: the letters the recognition gives there."""
    import numpy as np

    boxes = list(spots)
    soft = [_soft(spots[box][0]) for box in boxes]
    less = np.array([_GLUED * spots[box][1] for box in boxes])
    inks, wides = np.array([s[0] for s in soft]), np.array([s[1] for s in soft])
    kept: list[tuple] = []
    plain = _STOP | _TITLES | _FIRST | _COMMON

    def latin(k: int, mark: float) -> bool:
        """Whether the word read there, drawn, looks as much like the ink: « Anna » is not « Анна »."""
        letters = read(boxes[k])
        return letters.isalpha() and any(float(soft[k][0] @ d[1]) - 0.5 * abs(soft[k][1] - d[2]) > mark - 0.02
                                         for d in _drawn(letters))

    for name in words:
        like = []                                        # for each word of the name: {spot: (mark, text)}
        for word in name:
            drawn = _drawn(word)
            if not drawn:
                like.append({})
                continue
            marks = inks @ np.array([d[1] for d in drawn]).T - 0.5 * np.abs(wides[:, None] - np.array([d[2] for d in drawn])[None])
            marks -= less[:, None]
            best = marks.argmax(axis=1)
            like.append({k: (float(marks[k, best[k]]), drawn[best[k]][0]) for k in np.flatnonzero(marks.max(axis=1) >= _PAIR)})
        like = [{k: m for k, m in some.items() if m[0] >= _ALONE or fold(read(boxes[k]))[0] not in plain} for some in like]
        for n, some in enumerate(like):
            for k, (mark, text) in some.items():
                if mark >= (_ALONE if len(text) > 4 else _SHORT) and not latin(k, mark):
                    kept.append((mark, boxes[k], text))
                for other in like[n + 1:] + like[:n]:
                    for j, (mark_j, text_j) in other.items():
                        if _follow(boxes[k], boxes[j]):
                            kept += [((mark + mark_j) / 2, boxes[k], text), ((mark + mark_j) / 2, boxes[j], text_j)]
    out: list[tuple] = []
    for _mark, box, text in sorted(kept, key=lambda c: -c[0]):
        if not any(min(box[2], b[2]) - max(box[0], b[0]) > 0 and min(box[3], b[3]) - max(box[1], b[1]) > 0 for b, _t in out):
            out.append((box, text))
    # « И. Эскизов »: a letter beside a word of the name, that looks like the first one of another
    for box, text in list(out):
        for name in (n for n in words if text.casefold() in [w.casefold() for w in n]):
            near = {t.casefold() for b, t in out if _follow(b, box) or _follow(box, b)}
            for first in dict.fromkeys(w[0].upper() for w in name if w.casefold() not in near | {text.casefold()}):
                tall, drawn = box[3] - box[1], _drawn(first)
                for k, spot in enumerate(boxes):
                    if spot[2] - spot[0] > 1.6 * tall or not (_follow(spot, box) or _follow(box, spot)) or not drawn \
                            or any(min(spot[2], b[2]) > max(spot[0], b[0]) and min(spot[3], b[3]) > max(spot[1], b[1]) for b, _t in out):
                        continue
                    mark = max(float(soft[k][0] @ d[1]) - 0.5 * abs(soft[k][1] - d[2]) for d in drawn)
                    if mark >= _INITIAL and not latin(k, mark):
                        out.append(((*spot[:2], spot[2] + round(0.6 * tall), spot[3]), first + "."))
                        break
    return out


def names_of(items: list[Item]) -> list[list[str]]:
    """The words of the values that may be looked for so: not those written from the right, nor by signs.
    A double name is also looked for whole: its hyphen may touch the letters."""
    out = []
    for item in items:
        words = [raw for word, raw in said(item.raw) if foreign(raw) and len(word) > 1 and not RTL.search(raw)
                 and not _DENSE.search(word)]
        whole = [re.sub(r"[\u00ad\u2010\u2011]", "-", w) for w in
                 re.findall(r"[^\W_]+(?:[-\u00ad\u2010\u2011][^\W_]+)*", item.raw)]
        whole = [w for w in whole if set(w.split("-")) <= set(words)]
        out += [words, whole] if any("-" in w for w in whole) else [words]
    return [words for words in out if words]


def named(pix: pymupdf.Pixmap, width: float, height: float, words: list, names: list[list[str]]) -> list:
    """``words``, what the recognition read on the picture ``pix`` of a page, with those of ``names`` as
    they are written where their shapes are."""
    import numpy as np

    if not names or not words:
        return words
    pixels = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * pix.n] \
        .reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(np.int16).mean(axis=2).astype(np.int16)
    zoom = pix.width / width
    out = list(words)
    for side in dict.fromkeys(tuple(w[3]) if len(w) > 3 else (1.0, 0.0) for w in words):
        turn, dx, dy = {(1.0, 0.0): (0, 0, 0), (0.0, -1.0): (-1, -height, 0), (-1.0, 0.0): (2, -width, -height),
                        (0.0, 1.0): (1, 0, -width)}[side]
        gray = np.rot90(pixels, k=turn)
        mine = []                                        # (place in ``out``, box in the frame of the side)
        for k, w in enumerate(out):
            if (tuple(w[3]) if len(w) > 3 else (1.0, 0.0)) == side:
                b = framed(w[0], side)
                mine.append((k, (b[0] - dx, b[1] - dy, b[2] - dx, b[3] - dy)))
        spots: dict = {}
        for _k, box in mine:
            spots.update(_spots(gray, box, zoom))
        if not spots:
            continue

        def read(spot: tuple) -> str:
            here = [k for k, b in mine if min(b[2], spot[2] / zoom) - max(b[0], spot[0] / zoom) > 0.5 * (b[2] - b[0])
                    and min(b[3], spot[3] / zoom) > max(b[1], spot[1] / zoom)]
            return re.sub(r"[\W_]", "", "".join(out[k][1] for k in here))

        swaps: dict[int, list] = {}
        for spot, text in _found(spots, names, read):
            box = tuple(v / zoom for v in spot)
            over = [(k, b) for k, b in mine if min(b[3], box[3]) - max(b[1], box[1]) > 0.3 * min(b[3] - b[1], box[3] - box[1])
                    and min(b[2], box[2]) - max(b[0], box[0]) > 0.25 * min(b[2] - b[0], box[2] - box[0])]
            if over:
                swaps.setdefault(min(over, key=lambda o: o[1][0])[0], []).append((box, text, over))
        if not swaps:
            continue
        parts: dict[int, list] = {}                      # what each word read becomes
        for k, some in swaps.items():
            for box, text, over in some:
                for j, b in over:
                    parts.setdefault(j, [(b, out[j][1])])
                    parts[j] = [piece for p in parts[j] for piece in _cut(p, box)]
                parts[k].append((box, text))
        new = []
        for k, w in enumerate(out):
            for b, text in sorted(parts[k], key=lambda p: p[0][0]) if k in parts else ():
                rect = unframed((b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy), side)
                new.append((tuple(round(v, 2) for v in rect), text, *w[2:]))
            if k not in parts:
                new.append(w)
        out = new
    return out


def _cut(piece: tuple, box: tuple) -> list[tuple]:
    """What stays of a word read, (box, text), on each side of a ``box`` taken by a name."""
    (x0, y0, x1, y1), text = piece
    if min(x1, box[2]) <= max(x0, box[0]):
        return [piece]
    step, out = (x1 - x0) / max(1, len(text)), []
    before, after = round((box[0] - x0) / step), round((x1 - box[2]) / step)
    if after < 1 and box[2] < x1 and (tail := re.search(r"[,.;:)\]]$", text)):
        after = len(tail.group())
    # a letter or two next to the name are its own, misread: « Nom:9 » before « Эскизов »
    first = re.sub(r"(?<=[\W_])[^\W_]{1,2}$|^[^\W_]{1,2}$", "", text[:before]) if before > 0 else ""
    last = re.sub(r"^[^\W_]{1,2}(?=[\W_]|$)", "", text[-after:]) if after > 0 else ""
    if first:
        out.append(((x0, y0, box[0], y1), first))
    if last:
        out.append(((min(box[2], x1 - 0.1), y0, x1, y1), last))
    return out
