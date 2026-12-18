"""The window and its two panes, kept between launches (step 67, points 5 and 6).

The store is ``fenetre.json`` in the folder of the preferences (the parent of the file that
``EDITEUR_PDF_PREFERENCES`` names; the tests always set it), next to ``preferences.json``::

    {"volets": {"gauche": "ouvert" | "replie", "droite": "ouvert" | "replie"},
     "fenetre": {"x": int, "y": int, "largeur": int, "hauteur": int,
                 "etat": "normale" | "agrandie" | "plein_ecran"}}

* ``GET /api/fenetre`` -> ``{"volets": {...}}``; a missing or unreadable file gives both panes
  open, without error.
* ``PUT /api/fenetre/volets`` (``POST`` too) takes ``{"gauche": ..., "droite": ...}``, one key or
  both, each ``"ouvert"`` or ``"replie"``; anything else is refused with the code
  ``fenetre_bad_request`` (422).
* ``read_window()`` and ``write_window(geometry)`` serve ``app/window.py``: the place, the size
  and the state of the window, written when it closes and read at the next launch, in the pixels
  of the screen (those of Windows Forms); ``place`` puts it back on the screens plugged now.

Every write goes through a temporary file of the same folder, then a replace: never half a file.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from app.engine.document import DocumentError, replace_flushed
from app.routes import preferences

router = APIRouter(prefix="/api/fenetre")

STORE_NAME = "fenetre.json"
PANES = ("gauche", "droite")
PANE_STATES = ("ouvert", "replie")
WINDOW_STATES = ("normale", "agrandie", "plein_ecran")
DEFAULT_PANES = {"gauche": "ouvert", "droite": "ouvert"}
MIN_SIZE = (640, 480)      # the min_size of the window (app/window.py)
MAX_SIDE = 100_000         # a size or a place beyond it is no real screen
MIN_SEEN = 80              # pixels of the window that must show on a screen to keep its place
_lock = threading.Lock()   # the page and the window may write at once (two threads)


def store_path() -> Path:
    return preferences.preferences_path().parent / STORE_NAME


def _load() -> dict:
    try:
        data = json.loads(store_path().read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):  # RecursionError: JSON nested too deep
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict) -> None:
    path = store_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix=".fenetre-", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False)
            replace_flushed(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise DocumentError("fenetre_write_failed", str(error), status=422) from error


def read_panes() -> dict:
    """The state of each pane, every unknown or invalid value replaced by « ouvert »."""
    stored = _load().get("volets")
    stored = stored if isinstance(stored, dict) else {}
    return {pane: stored.get(pane) if stored.get(pane) in PANE_STATES else DEFAULT_PANES[pane]
            for pane in PANES}


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and abs(value) <= MAX_SIDE else None


def read_window() -> dict | None:
    """The window kept at the last closing, or None when there is none or it is invalid."""
    stored = _load().get("fenetre")
    if not isinstance(stored, dict):
        return None
    x, y = _int(stored.get("x")), _int(stored.get("y"))
    width, height = _int(stored.get("largeur")), _int(stored.get("hauteur"))
    state = stored.get("etat")
    if None in (x, y, width, height) or state not in WINDOW_STATES:
        return None
    if width < MIN_SIZE[0] or height < MIN_SIZE[1]:
        return None
    return {"x": x, "y": y, "largeur": width, "hauteur": height, "etat": state}


def write_window(geometry: dict) -> None:
    """Keep the window; a geometry that read_window would refuse is not written."""
    clean = {"x": _int(geometry.get("x")), "y": _int(geometry.get("y")),
             "largeur": _int(geometry.get("largeur")), "hauteur": _int(geometry.get("hauteur")),
             "etat": geometry.get("etat")}
    if None in clean.values() or clean["etat"] not in WINDOW_STATES:
        return
    with _lock:
        data = _load()
        data["fenetre"] = clean
        _save(data)


def place(kept: dict, screens: list[tuple[int, int, int, int]],
          primary: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """The place (x, y, width, height) to give the window kept, on the screens plugged now.

    ``screens`` and ``primary`` are working areas (x, y, width, height). A window that still shows
    on a screen by a band of MIN_SEEN pixels both ways, title bar included, keeps its place; one
    that shows on none (its screen unplugged since) is centred on the primary screen. Its size never
    exceeds the screen it lands on."""
    x, y, w, h = kept["x"], kept["y"], kept["largeur"], kept["hauteur"]

    def seen(area) -> bool:
        ax, ay, aw, ah = area
        across = min(x + w, ax + aw) - max(x, ax)
        # the title bar (the top MIN_SEEN pixels of the window) must be on the screen to drag it
        down = min(y + MIN_SEEN, ay + ah) - max(y, ay)
        return across >= MIN_SEEN and down >= MIN_SEEN // 2

    def overlap(area) -> int:
        ax, ay, aw, ah = area
        return max(0, min(x + w, ax + aw) - max(x, ax)) * max(0, min(y + h, ay + ah) - max(y, ay))

    # on two screens at once, the window belongs to the one that holds most of it
    home = max((area for area in screens if seen(area)), key=overlap, default=None)
    if home is None:
        ax, ay, aw, ah = primary
        w, h = min(w, aw), min(h, ah)
        return ax + (aw - w) // 2, ay + (ah - h) // 2, w, h
    return x, y, min(w, home[2]), min(h, home[3])


async def _body(request: Request) -> dict:
    try:
        body = json.loads(await request.body() or b"null")
    except (ValueError, RecursionError):  # RecursionError: JSON nested too deep
        body = None
    if (not isinstance(body, dict) or not body or not set(body) <= set(PANES)
            or any(v not in PANE_STATES for v in body.values())):
        raise DocumentError("fenetre_bad_request",
                            'the body must be {"gauche"?: "ouvert" | "replie", "droite"?: "ouvert" | "replie"}',
                            status=422)
    return body


@router.get("")
def get_fenetre() -> dict:
    return {"volets": read_panes()}


@router.put("/volets")
@router.post("/volets")
def set_panes(body: dict = Depends(_body)) -> dict:
    with _lock:
        data = _load()
        panes = read_panes()
        panes.update(body)
        data["volets"] = panes
        _save(data)
    return {"volets": panes}
