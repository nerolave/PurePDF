"""The small models of the optional readers, run in a child process (``selection._apart``, kind « ia »).

Nothing here is imported by the server but ``look``, ``find`` and ``page_lines``, given to the child by their name: the
models, and the compiled library that runs them, are loaded in the child alone, so that a crash or a
stall never touches the editor. The child receives a picture and gives back texts and places; it reads
its models from the folders it is given and writes nothing.

* ``PP-OCRv6 small`` (piece ``mots``): the lines of text of a picture, with the probability of their
  weakest letter.
* ``SLANet_plus`` (piece ``grille``): the rows and columns of a table.
* ``PP-DocLayoutV4`` (piece ``reperage``): the places of the tables of a page, by their four corners.
* ONNX Runtime (piece ``calcul``): its compiled module alone, loaded from the folder of the piece; its
  telemetry is switched off before anything else.

Measures and choices: tmp/banc-ia/plan-analyse-poussee.md.
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

_MEAN, _STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)
_TABLE, _FOUND = 21, 0.5       # the class « table » of the finder, and its least probability
_MARGIN = 8                    # pixels kept around a table cut
_MAX_LINES = 3000              # lines of text looked at in one picture
MAX_CELLS = 20000              # cells of a table: beyond, the answer of a model is a loop
_loaded: dict = {}             # in the child: (kind, folder) -> the model


def html_rows(html: str) -> list[list]:
    """The grid of an HTML table, a merged cell at its first place, None at the others."""
    grid: dict = {}
    r = -1
    for m in re.finditer(r"<(tr|td|th)\b([^>]*)>", html or ""):
        if m[1] == "tr":
            r += 1
            continue
        if len(grid) > MAX_CELLS:
            break
        r = max(r, 0)
        body = re.split(r"</?(?:tr|td|th|table|tbody|thead)\b", html[m.end():], maxsplit=1)[0]
        c = 0
        while (r, c) in grid:
            c += 1
        down, across = (max(1, min(50, int(got[1]))) if got else 1
                        for got in (re.search(k + r"\s*=\s*[\"']?(\d{1,3})", m[2]) for k in ("rowspan", "colspan")))
        for y in range(down):
            for x in range(across):
                grid[r + y, c + x] = None
        grid[r, c] = re.sub(r"<[^>]+>", " ", body).strip()
    return _full(grid)


def _full(grid: dict) -> list[list]:
    if not grid:
        return []
    wide, high = 1 + max(k[1] for k in grid), 1 + max(k[0] for k in grid)
    if wide * high > 10 * MAX_CELLS:
        return []
    return [[grid.get((y, x), "") for x in range(wide)] for y in range(high)]


# ---- the models, in the child --------------------------------------------------------------------

def _runtime(folder: str):
    """The compiled module of ONNX Runtime, from the folder of its piece, without its Python code."""
    key = ("calcul", folder)
    if key not in _loaded:
        import importlib.util
        from importlib.machinery import ExtensionFileLoader

        name, path = "onnxruntime_pybind11_state", str(Path(folder) / "onnxruntime_pybind11_state.pyd")
        loader = ExtensionFileLoader(name, path)
        module = importlib.util.module_from_spec(importlib.util.spec_from_file_location(name, path, loader=loader))
        loader.exec_module(module)
        module.disable_telemetry_events()
        _loaded[key] = module
        _normal_priority()
    return _loaded[key]


def _normal_priority() -> None:
    """The children of the reading run at the idle priority, for readings nobody waits for; this one is
    asked by a click: below the page images, above what runs at rest."""
    try:
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL_PRIORITY_CLASS
    except Exception:  # noqa: BLE001 - only slower
        pass


class _Session:
    def __init__(self, folders: dict, piece: str, file: str) -> None:
        ort = _runtime(folders["calcul"])
        options = ort.SessionOptions()
        options.log_severity_level = 4
        options.intra_op_num_threads = max(1, min(8, (os.cpu_count() or 2) // 2))
        self.session = ort.InferenceSession(options, str(Path(folders[piece]) / file), True, False)
        self.session.initialize_session([], [], set())
        self.names = [x.name for x in self.session.outputs_meta]

    def __call__(self, **inputs) -> list:
        return self.session.run(self.names, inputs, None)


def _model(folders: dict, piece: str, file: str) -> _Session:
    key = (folders[piece], file)
    if key not in _loaded:
        _loaded[key] = _Session(folders, piece, file)
    return _loaded[key]


def _characters(folders: dict, piece: str, file: str) -> list[str]:
    key = (folders[piece], file)
    if key not in _loaded:
        _loaded[key] = json.loads((Path(folders[piece]) / file).read_text(encoding="utf-8"))
    return _loaded[key]


def _scaled(img):
    import numpy as np

    return ((img.astype(np.float32) / 255 - np.float32(_MEAN)) / np.float32(_STD)).transpose(2, 0, 1)[None]


def _boxes(folders: dict, img) -> list:
    """The four corners of each line of text."""
    import cv2
    import numpy as np

    h, w = img.shape[:2]
    k = max(1.0, 736 / min(h, w))
    k = min(k, 2400 / max(h, w)) if max(h, w) > 2400 else min(k, 4000 / max(h, w))
    high, wide = max(32, round(h * k / 32) * 32), max(32, round(w * k / 32) * 32)
    p = _model(folders, "mots", "detection.onnx")(x=_scaled(cv2.resize(img, (wide, high))))[0][0, 0]
    out = []
    contours = cv2.findContours((p > 0.2).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)[0]
    for c in contours[:_MAX_LINES]:
        (cx, cy), (a, b), angle = cv2.minAreaRect(c)
        if min(a, b) < 3:
            continue
        x0, y0, ww, hh = cv2.boundingRect(c)
        mask = np.zeros((hh, ww), np.uint8)
        cv2.drawContours(mask, [c - [x0, y0]], -1, 1, -1)
        if p[y0:y0 + hh, x0:x0 + ww][mask > 0].mean() < 0.45:
            continue
        grow = 1.4 * a * b / (a + b)
        q = cv2.boxPoints(((cx, cy), (a + grow, b + grow), angle)) * [w / wide, h / high]
        s, d = q.sum(1), q[:, 1] - q[:, 0]
        q = np.float32([q[s.argmin()], q[d.argmin()], q[s.argmax()], q[d.argmax()]])
        if min(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[0] - q[3])) >= 3:
            out.append(q)
    return out


def _sides(q) -> tuple[int, int]:
    import numpy as np

    return (max(3, int(max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[3] - q[2])))),
            max(3, int(max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2])))))


def _strip(img, q):
    """The line of text, laid flat."""
    import cv2
    import numpy as np

    w, h = _sides(q)
    m = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    c = cv2.warpPerspective(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return cv2.rotate(c, cv2.ROTATE_90_COUNTERCLOCKWISE) if h > 1.5 * w else c


def _read(folders: dict, strip) -> tuple[str, float, float]:
    """The text of a line, the mean and the least probability of its letters."""
    import cv2
    import numpy as np

    w = max(16, min(3200, math.ceil(48 * strip.shape[1] / strip.shape[0])))
    x = np.zeros((1, 3, 48, max(320, w)), np.float32)
    x[0, :, :, :w] = (cv2.resize(strip, (w, 48)).astype(np.float32) / 127.5 - 1).transpose(2, 0, 1)
    p = _model(folders, "mots", "lecture.onnx")(x=x)[0][0]
    ids = p.argmax(1)
    kept = [n for n, k in enumerate(ids) if k and (n == 0 or ids[n - 1] != k)]
    letters = ["", *_characters(folders, "mots", "lettres.json"), " "]
    text = "".join(letters[ids[n]] for n in kept)
    sure = [float(p[n].max()) for n in kept]
    return text, sum(sure) / len(sure) if sure else 0.0, min(sure, default=0.0)


def _lines(folders: dict, img) -> list[tuple]:
    """``(corners, text, least probability)`` of each line of text of the picture."""
    out = []
    for q in _boxes(folders, img):
        text, _, least = _read(folders, _strip(img, q))
        if text.strip():
            out.append((q, text, least))
    return out


def _quarters(folders: dict, img) -> int:
    """The quarter turns, clockwise, that set the picture upright: by the shape of its lines, then by
    the way they are read best."""
    import cv2

    boxes = sorted(_boxes(folders, img), key=lambda q: -max(_sides(q)))[:12]
    if not boxes:
        return 0
    tall = sum(_sides(q)[1] > 1.5 * _sides(q)[0] for q in boxes) > len(boxes) / 2
    sure = [0.0, 0.0]
    for q in boxes:
        strip = _strip(img, q)   # a line that stands up is laid down by a quarter turn to the left
        for n, piece in enumerate((strip, cv2.rotate(strip, cv2.ROTATE_180))):
            sure[n] += _read(folders, piece)[1] / len(boxes)
    over = sure[1] > sure[0] + 0.1
    return (1 if over else 3) if tall else (2 if over else 0)


def _turned(img, quarters: int):
    import cv2

    ways = {1: cv2.ROTATE_90_CLOCKWISE, 2: cv2.ROTATE_180, 3: cv2.ROTATE_90_COUNTERCLOCKWISE}
    return cv2.rotate(img, ways[quarters]) if quarters else img


def _structure(folders: dict, img) -> tuple[str, list]:
    """The HTML of the table, its cells empty, and the place of each."""
    import cv2
    import numpy as np

    h, w = img.shape[:2]
    k = 488 / max(h, w)
    small = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))))
    x = np.zeros((1, 3, 488, 488), np.float32)
    x[0, :, :small.shape[0], :small.shape[1]] = _scaled(small)[0]
    a, b = _model(folders, "grille", "structure.onnx")(x=x)
    where, sure = (a, b) if a.shape[-1] == 8 else (b, a)
    marks = _characters(folders, "grille", "balises.json")
    html, places = "", []
    for n, i in enumerate(sure[0].argmax(1)):
        mark = marks[i]
        if mark == "eos":
            break
        if mark == "sos":
            continue
        html += mark
        if mark in ("<td", "<td></td>"):
            p = where[0, n].reshape(4, 2) * max(h, w)
            places.append((p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()))
    return html, places


def _filled(html: str, places: list, lines: list) -> list[list]:
    """The rows of the table, each line of text in the cell it covers best."""
    held: list = [[] for _ in places]
    for q, text, _ in lines:
        x0, y0, x1, y1 = q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()
        best = None
        for n, (a, b, c, d) in enumerate(places):
            both = max(0, min(x1, c) - max(x0, a)) * max(0, min(y1, d) - max(y0, b))
            union = (x1 - x0) * (y1 - y0) + (c - a) * (d - b) - both
            key = (1 - both / union if union > 0 else 1, abs(x0 - a) + abs(y0 - b) + abs(x1 - c) + abs(y1 - d))
            if best is None or key < best[0]:
                best = (key, n)
        if best:
            held[best[1]].append((float(y0), float(y1), float(x0), text))
    texts = []
    for cell in held:
        rows: list = []
        for y0, y1, x0, text in sorted(cell):
            if rows and (y0 + y1) / 2 < rows[-1][0]:
                rows[-1][1].append((x0, text))
            else:
                rows.append((y1, [(x0, text)]))
        texts.append(" ".join(text for _, row in rows for _, text in sorted(row)))
    rest = iter(texts)
    full = re.sub(r"<td([^>]*)></td>", lambda m: f"<td{m[1]}>{next(rest, '').replace('<', chr(1))}</td>", html)
    return [[c and c.replace(chr(1), "<") for c in row] for row in html_rows(full)]


def _drawn(folders: dict, img) -> list[list]:
    """The same table cut by the lines drawn (``grille``), filled by PP-OCRv6: the second opinion on the
    rows and columns. ``grille`` keeps its own reader in the server; it is replaced in this child only."""
    import cv2

    from app.engine import grille

    def words(gray, _tessdata=None) -> list:
        out = []
        for q, text, _ in _lines(folders, cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)):
            x0, y0, x1, y1 = q[:, 0].min(), q[:, 1].min(), q[:, 0].max(), q[:, 1].max()
            step, at = (x1 - x0) / len(text), 0
            for word in text.split(" "):
                if word:
                    out.append((float(x0 + at * step), float(y0), float(x0 + (at + len(word)) * step), float(y1), word))
                at += len(word) + 1
        return out

    kept = grille._ocr, grille._by_hand
    grille._ocr, grille._by_hand = words, lambda tables, words: False   # its test knows the mistakes of Tesseract only
    try:
        found = grille.read(grille._pixmap(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)), "", loose=False)["tables"]
    finally:
        grille._ocr, grille._by_hand = kept
    return [[None if c is None else c["text"] for c in row] for table in found for row in table["rows"]]


# ---- what the server asks of the child -----------------------------------------------------------

def _picture(shape: tuple[int, int], data: bytes):
    import cv2
    import numpy as np

    return cv2.cvtColor(np.frombuffer(data, np.uint8).reshape(shape[0], shape[1], 3), cv2.COLOR_RGB2BGR)


def _tables(folders: dict, img) -> list[tuple[float, list]]:
    """``(probability, its four corners)`` of each table of the page."""
    import cv2
    import numpy as np

    h, w = img.shape[:2]
    x = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2RGB), (800, 800), interpolation=cv2.INTER_CUBIC)
    got = _model(folders, "reperage", "reperage.onnx")(
        im_shape=np.float32([[800, 800]]), image=x.astype(np.float32).transpose(2, 0, 1)[None] / 255,
        scale_factor=np.float32([[800 / h, 800 / w]]))[0]
    return [(float(b[1]), [[float(b[k]), float(b[k + 1])] for k in (2, 4, 6, 8)])
            for b in got if int(b[0]) == _TABLE and b[1] >= _FOUND]


def _around(corners: list) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
    return min(xs), min(ys), max(xs), max(ys)


def _shared(a, b) -> float:
    both = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return both / max(1e-9, (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def _way(corners: list):
    """From the page to the table alone: the matrix, and the size of the picture."""
    import cv2
    import numpy as np

    q = np.float32(corners)
    w, h = _sides(q)
    m = _MARGIN
    to = np.float32([[m, m], [w + m, m], [w + m, h + m], [m, h + m]])
    return cv2.getPerspectiveTransform(q, to), (w + 2 * m, h + 2 * m)


def _cut(img, corners: list):
    import cv2

    way, size = _way(corners)
    return cv2.warpPerspective(img, way, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def _home(corners: list, quarters: int) -> list[list[float]]:
    """From the picture set upright back to the page: the matrix."""
    import numpy as np

    way, (w, h) = _way(corners)
    turn = {0: [[1, 0, 0], [0, 1, 0]], 1: [[0, 1, 0], [-1, 0, h]], 2: [[-1, 0, w], [0, -1, h]], 3: [[0, -1, w], [1, 0, 0]]}[quarters]
    return (np.linalg.inv(way) @ np.float64([*turn, [0, 0, 1]])).tolist()


def find(folders: dict, shape: tuple[int, int], data: bytes) -> list[list[float]]:
    """The boxes of the tables of a page, in the pixels of its picture, the first at the top."""
    return sorted((list(_around(c)) for _, c in _tables(folders, _picture(shape, data))), key=lambda b: (b[1], b[0]))


def page_lines(folders: dict, shape: tuple[int, int], data: bytes, below: float | None) -> list[list]:
    """``[corners, text, least probability, picture]`` of each line of text of a page. ``picture`` is the
    line laid flat (PNG), for the large reader, when its probability is under ``below``; else None."""
    import cv2

    img = _picture(shape, data)
    out = []
    for q, text, least in _lines(folders, img):
        png = None
        if below is not None and least < below:
            strip = cv2.copyMakeBorder(_strip(img, q), *([12] * 4), cv2.BORDER_REPLICATE)
            png = cv2.imencode(".png", cv2.resize(strip, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC))[1].tobytes()
        out.append([q.tolist(), text, least, png])
    return out


def look(folders: dict, shape: tuple[int, int], data: bytes, box: list[float], deep: bool) -> dict:
    """The table of ``box``, set upright, and what the small models read of it.

    ``quarters`` (turns given), ``lines`` (``[text, least probability]``), ``boxes`` (the box of each line in
    the picture upright), ``size`` of this picture and ``home``, its way back to the page; then ``png`` (the picture for
    the large reader) when ``deep``, or ``rows`` and ``drawn`` (the two cuttings of the fast mode)."""
    import cv2

    img = _picture(shape, data)
    x0, y0, x1, y1 = box
    corners = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    if deep:   # the finder follows a table askew; the box given stays when it sees none there
        near = max(_tables(folders, img), key=lambda t: _shared(_around(t[1]), box), default=None)
        if near is not None and _shared(_around(near[1]), box) >= 0.5:
            corners = near[1]
    piece = _cut(img, corners)
    quarters = _quarters(folders, piece)
    piece = _turned(piece, quarters)
    lines = _lines(folders, piece)
    out = {"quarters": quarters, "lines": [[text, least] for _, text, least in lines],
           "boxes": [list(_around(q.tolist())) for q, _, _ in lines], "size": [piece.shape[1], piece.shape[0]],
           "home": _home(corners, quarters)}
    if deep:
        out["png"] = cv2.imencode(".png", piece)[1].tobytes()
        return out
    out["rows"] = _filled(*_structure(folders, piece), lines)
    try:
        out["drawn"] = _drawn(folders, piece)
    except Exception:  # noqa: BLE001 - no second opinion: the table is told unsure
        out["drawn"] = []
    return out
