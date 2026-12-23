"""Routes of step 86 under /api/partage: the menu « Partager ».

``POST /api/partage`` writes a temporary copy (``app/engine/partage.py``) and hands it to Windows
(``app/partage_windows.py``): the share pane, a message, the clipboard, Word, Excel, the Explorer.
PurePDF sends nothing and opens no connection. Every route is under the guard of ``/api/`` (local
address and token), as its neighbours.

``GET /api/partage`` tells what this PC can do, read each time the menu opens: a mail program or
Word may have been installed meanwhile. An action this PC cannot do is refused before any copy is
written (``share_no_mail``, ``share_no_word``, ``share_no_excel``, ``share_no_pane``), and what
Windows refuses after it is ``share_refused``.
"""

from __future__ import annotations

import contextlib
import threading

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app import partage_windows
from app.engine import document, partage, secours
from app.engine.document import DocumentError
from app.routes.document import body_of

router = APIRouter(prefix="/api/partage")


class Share(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    action: str
    revision: int
    pages: list[int] | None = None
    copy_as: str = "telle"
    password: str | None = None
    confirmation: str | None = None
    confirm_unprotect: bool = False


class Copy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    path: str
    copy_as: str
    revision: int
    password: str | None = None
    confirmation: str | None = None
    overwrite: bool = False
    confirm_unprotect: bool = False


class Nothing(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


# action -> (what this PC must have, the refusal, the hand-over)
_HANDS = {
    "application": (lambda: partage_windows.share_ready(), "share_no_pane",
                    lambda made: partage_windows.share(made["path"], made["name"])),
    "mail": (lambda: partage_windows.mail_ready(), "share_no_mail",
             lambda made: partage_windows.mail(made["path"], made["name"])),
    "copier": (lambda: True, "", lambda made: partage_windows.copy_file(made["path"])),
    "word": (lambda: partage_windows.opens(".docx"), "share_no_word",
             lambda made: partage_windows.open_file(made["path"])),
    "excel": (lambda: partage_windows.opens(".xlsx"), "share_no_excel",
              lambda made: partage_windows.open_file(made["path"])),
    "dossier": (lambda: True, "", lambda made: partage_windows.show(made["path"])),
}


@router.get("")
def ready() -> dict:
    """The name shown at the head of the menu, and what this PC can do."""
    with document.locked():
        name = document._s.path and partage.os.path.basename(document._s.path) or secours.suggested_name()
    return {"name": name, "application": partage_windows.share_ready(), "mail": partage_windows.mail_ready(),
            "word": partage_windows.opens(".docx"), "excel": partage_windows.opens(".xlsx")}


@router.post("")
def share(body: Share = Depends(body_of(Share, "share_bad_request"))) -> dict:
    """The copy written and handed over; the reply says what it is, never where it is."""
    if body.action not in _HANDS:
        raise DocumentError("share_bad_request", "unknown action", status=422)
    able, refusal, hand = _HANDS[body.action]
    with partage.alone():
        with document.locked():
            pass                                        # no document: said before anything else
        if not able():
            raise DocumentError(refusal, "this PC has no program for it", status=409)
        made = partage.prepare(body.action, body.pages, body.revision, body.copy_as, body.password,
                               body.confirmation, body.confirm_unprotect)
        try:
            hand(made)
        except partage_windows.HandError as error:
            raise DocumentError("share_refused", str(error), status=409) from error
    return {k: v for k, v in made.items() if k != "path"}


@router.post("/enregistrer")
def save_copy(body: Copy = Depends(body_of(Copy, "share_bad_request"))) -> dict:
    """« Enregistrer une copie allégée » and « Enregistrer une copie protégée »: written at ``path``."""
    with partage.alone():
        return partage.save_copy(body.path, body.copy_as, body.revision, body.password, body.confirmation,
                                 body.overwrite, body.confirm_unprotect)


@router.get("/avancement")
def progress() -> dict:
    """``{done, total, phase}``, in pages, of the share or of the conversion to Word running; a total
    of 0 is a work that has no count, ``phase`` is of ``app/engine/word.py`` (empty otherwise)."""
    return partage.progress()


@router.post("/annuler")
def cancel(_body: Nothing = Depends(body_of(Nothing, "share_bad_request"))) -> dict:
    return partage.cancel()


def _sweep() -> None:
    with contextlib.suppress(Exception):
        partage.sweep()


# the start of the application: the copies of the windows closed since are erased, in the background
threading.Thread(target=_sweep, name="partage-sweep", daemon=True).start()
