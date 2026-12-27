"""Step 56, the menu « Options »: the accent (both themes) and the background of each theme, kept between
launches.

The store is ``options.json`` in the folder of the preferences (the parent of the file that
``EDITEUR_PDF_PREFERENCES`` names, next to ``preferences.json``; the tests always set it)::

    {"accent": "bleu-electrique", "fond": "graphite", "fond_clair": "papier"}

``accent`` holds for both themes (app.css gives each its variant); ``fond`` is the background of the
dark theme, ``fond_clair`` the one of the light theme, two settings apart.

* ``GET /api/options`` -> the three keys. A missing or unreadable file, or a value this module does not
  know, gives the default of that key without error. A reading never writes nor creates anything
  in the folder: with no ``options.json`` it answers the defaults at once, without the lock.
* ``PUT /api/options`` (``POST`` too) takes an object of one to three keys, each with a known value;
  any other key, value or body is refused with ``options_bad_request`` (422), translated by the page
  (options.js). The answer is the whole store after the change.

The theme itself (clair or sombre) stays in ``preferences.json`` (app/routes/preferences.py).

Step 58, the other settings of the view « Options », kept in the same file under the key
``reglages`` (only the settings the user changed are there)::

    {"accent": ..., "reglages": {"zoom_ouverture": "largeur", "secours_intervalle": 120}}

* ``GET /api/options/reglages`` -> every setting of ``REGLAGES``, the default of a missing, unknown
  or invalid one (``REGLAGES_DEFAULT``: the behaviour before step 58). A reading creates nothing.
* ``PUT /api/options/reglages`` (``POST`` too) takes one to all of them, each with a known value
  (a boolean is ``true`` or ``false``, never 0 or 1); anything else is refused with
  ``options_bad_request`` (422). The answer is every setting after the change.
* A write of the appearance keeps the settings stored, and a write of the settings keeps the
  appearance stored: both read, merge and write under the same lock.
* ``stored_reglages()`` gives the settings the user changed, read without the lock and kept
  while the file does not change: the thread of the copies of rescue asks it at each tick
  (app/engine/secours.py, through app/routes/secours.py).

Every process of the window (one child per tab, step 34) may write this one file: each change, and
each reading of a file that exists, holds ``options.lock`` of the same folder, the lock of
app/routes/recents.py; a reading never creates it (step 65, B22). A writing goes through a temporary file of the same folder, then a
replacement: never half a file.
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
import threading
import time
from pathlib import Path

from fastapi import APIRouter, Depends, Request

from app.engine.document import DocumentError, replace_flushed
from app.routes.preferences import preferences_path
from app.routes.recents import _lock_fd, _unlock_fd, open_lock

router = APIRouter(prefix="/api/options")

ACCENTS = ("bleu-electrique", "cobalt", "glacier", "indigo", "rose", "orange", "framboise", "ambre")
FONDS = ("graphite", "nuit-bleutee", "noir-profond", "ardoise")
FONDS_CLAIR = ("papier", "gris-neutre", "blanc-pur", "brume-bleutee", "lin")
CHOICES = {"accent": ACCENTS, "fond": FONDS, "fond_clair": FONDS_CLAIR}
DEFAULT = {"accent": "bleu-electrique", "fond": "graphite", "fond_clair": "papier"}

# step 58: each setting, its known values, and its default (the behaviour before the step)
BOOLEAN = (True, False)
REGLAGES = {
    "zoom_ouverture": ("largeur", "page", "100"),
    "affichage_ouverture": ("une", "deux"),
    "rouvrir_session": BOOLEAN,
    "secours": BOOLEAN,
    "secours_intervalle": (30, 60, 120, 300),
    "rappel_obligatoires": BOOLEAN,
    "demander_portee": BOOLEAN,
    "encadrer_calculs": BOOLEAN,   # step 69: the frames of the fields of a calculation
    "aides_visuelles": BOOLEAN,    # step 82: the visual aids on the page may be shown at all
    "aides_affichees": BOOLEAN,    # step 82: the button of the zoom bar shows them (True) or hides them
    "fond_presentation": ("theme", "noir"),   # step 89: the background around the pages in « Présentation »
    "commentaires_affiches": BOOLEAN,   # the comments beside the page, in the editor and in « Présentation »
    # step 83: the heading of the window « Options » seen last, where it opens again
    "rubrique_options": ("apparence", "ouverture", "page", "enregistrement", "securite", "garde"),
}
REGLAGES_DEFAULT = {
    "zoom_ouverture": "100",
    "affichage_ouverture": "une",
    "rouvrir_session": True,
    "secours": True,
    "secours_intervalle": 30,
    "rappel_obligatoires": True,
    "demander_portee": True,
    "encadrer_calculs": True,
    "aides_visuelles": True,
    "aides_affichees": True,
    "fond_presentation": "theme",
    "commentaires_affiches": False,
    "rubrique_options": "apparence",
}
REGLAGES_KEY = "reglages"

STORE_NAME = "options.json"
LOCK_NAME = "options.lock"
TEMP_PREFIX = ".options-"
LOCK_WAIT = 5.0     # seconds a change waits for the other processes of the window
MAX_BODY = 4096     # bytes; the largest valid body is far below

_THREAD_LOCK = threading.RLock()


def store_path() -> Path:
    return preferences_path().parent / STORE_NAME


def _write_error(error: OSError) -> DocumentError:
    # the text of an OSError names the path: only its number goes out
    return DocumentError("options_write_failed", "the options could not be written "
                         f"(error {getattr(error, 'errno', None)})", status=422)


@contextlib.contextmanager
def _locked(read: bool = False):
    """Hold the store for this thread and every other process (the folder must exist). A ``read``
    neither creates ``options.lock`` nor opens it for writing (step 65, B22): without a lock it can
    open, it reads under the lock of the threads alone."""
    with _THREAD_LOCK:
        try:
            fd = open_lock(store_path().parent / LOCK_NAME, read=read)
        except OSError as error:
            raise _write_error(error) from error
        if fd is None:
            yield
            return
        try:
            deadline = time.monotonic() + LOCK_WAIT
            while True:
                try:
                    _lock_fd(fd)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise DocumentError("options_busy", "the options stay held by another window",
                                            status=503) from None
                    time.sleep(0.01)
            try:
                yield
            finally:
                _unlock_fd(fd)
        finally:
            os.close(fd)


def _clean(data) -> dict:
    """The three keys, every missing, unknown or invalid value replaced by its default."""
    data = data if isinstance(data, dict) else {}
    return {key: data.get(key) if data.get(key) in allowed else DEFAULT[key]
            for key, allowed in CHOICES.items()}


def _known(key: str, value) -> bool:
    """Whether ``value`` is a value of the setting ``key``, of its own type (1 is no true, 30.0 no 30)."""
    allowed = REGLAGES[key]
    if allowed is BOOLEAN:
        return isinstance(value, bool)
    return type(value) is type(allowed[0]) and value in allowed


def _clean_reglages(data) -> dict:
    """The settings stored with a known value, and those only."""
    data = data if isinstance(data, dict) else {}
    return {key: data[key] for key in REGLAGES if key in data and _known(key, data[key])}


def _raw() -> dict:
    try:
        data = json.loads(store_path().read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):  # RecursionError: JSON nested too deep
        return {}
    return data if isinstance(data, dict) else {}


def _load() -> dict:
    return _clean(_raw())


def read() -> dict:
    """The stored options; nothing is created when there are none."""
    if not store_path().is_file():
        return dict(DEFAULT)
    with _locked(read=True):
        return _load()


def _save(options: dict) -> None:
    """Write through a temporary file of the same folder, then replace. Called with the lock held."""
    path = store_path()
    try:
        fd, temp = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(options, handle, ensure_ascii=False)
            replace_flushed(temp, path)
        except BaseException:
            Path(temp).unlink(missing_ok=True)
            raise
    except OSError as error:
        raise _write_error(error) from error


def change(values: dict) -> dict:
    """Set the keys of ``values`` (already checked), keep the others, and write."""
    try:
        store_path().parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise _write_error(error) from error
    with _locked():
        raw = _raw()
        options = {**_clean(raw), **values}
        kept = _clean_reglages(raw.get(REGLAGES_KEY))   # step 58: the settings stay
        _save({**options, REGLAGES_KEY: kept} if kept else options)
        return options


# ---- step 58: the settings ---------------------------------------------------------------------

def read_reglages() -> dict:
    """Every setting, the default of those not stored; nothing is created when there are none."""
    if not store_path().is_file():
        return dict(REGLAGES_DEFAULT)
    with _locked(read=True):
        return {**REGLAGES_DEFAULT, **_clean_reglages(_raw().get(REGLAGES_KEY))}


def change_reglages(values: dict) -> dict:
    """Set the settings of ``values`` (already checked), keep the others and the appearance."""
    try:
        store_path().parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise _write_error(error) from error
    with _locked():
        raw = _raw()
        look = {key: raw[key] for key, allowed in CHOICES.items() if raw.get(key) in allowed}
        kept = {**_clean_reglages(raw.get(REGLAGES_KEY)), **values}
        _save({**look, REGLAGES_KEY: kept})
        return {**REGLAGES_DEFAULT, **kept}


_stored_cache: tuple = (None, {})   # (path, mtime, size) of the file read, its settings


def stored_reglages() -> dict:
    """The settings the user changed, without the lock (a writing replaces the whole file at once),
    read again only when the file changed; {} without a file. Never raises."""
    global _stored_cache
    path = store_path()
    try:
        st = path.stat()
    except OSError:
        return {}
    key = (str(path), st.st_mtime_ns, st.st_size)
    if _stored_cache[0] == key:
        return dict(_stored_cache[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except OSError:
        # held a moment by a replacement: the settings read last from this same file
        same = _stored_cache[0] is not None and _stored_cache[0][0] == str(path)
        return dict(_stored_cache[1]) if same else {}
    except (ValueError, RecursionError):
        data = {}
    found = _clean_reglages(data.get(REGLAGES_KEY) if isinstance(data, dict) else None)
    _stored_cache = (key, found)
    return dict(found)


def _bad() -> DocumentError:
    return DocumentError("options_bad_request",
                         'the body must be {"accent": <known accent>, "fond": <known dark background>, '
                         '"fond_clair": <known light background>}, '
                         "one key at least", status=422)


async def _body(request: Request) -> dict:
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise _bad()
    try:
        body = json.loads(raw or b"null")
    except (ValueError, RecursionError):  # RecursionError: JSON nested too deep
        raise _bad() from None
    if not isinstance(body, dict) or not body or not set(body) <= set(CHOICES):
        raise _bad()
    if any(not isinstance(value, str) or value not in CHOICES[key] for key, value in body.items()):
        raise _bad()
    return body


def _bad_reglages() -> DocumentError:
    return DocumentError("options_bad_request",
                         "the body must hold one setting at least, each a known one with a known value "
                         "(zoom_ouverture, affichage_ouverture, rouvrir_session, secours, "
                         "secours_intervalle, rappel_obligatoires, demander_portee, encadrer_calculs)", status=422)


async def _body_reglages(request: Request) -> dict:
    raw = await request.body()
    if len(raw) > MAX_BODY:
        raise _bad_reglages()
    try:
        body = json.loads(raw or b"null")
    except (ValueError, RecursionError):  # RecursionError: JSON nested too deep
        raise _bad_reglages() from None
    if not isinstance(body, dict) or not body or not set(body) <= set(REGLAGES):
        raise _bad_reglages()
    if any(not _known(key, value) for key, value in body.items()):
        raise _bad_reglages()
    return body


@router.get("")
def get_options() -> dict:
    return read()


@router.put("")
@router.post("")
def set_options(body: dict = Depends(_body)) -> dict:
    return change(body)


@router.get("/reglages")
def get_reglages() -> dict:
    return read_reglages()


@router.put("/reglages")
@router.post("/reglages")
def set_reglages(body: dict = Depends(_body_reglages)) -> dict:
    return change_reglages(body)
