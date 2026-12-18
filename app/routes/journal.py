"""Step 52: the two buttons of « À Propos » for the journal (app/engine/journal.py).

* ``POST /api/journal/open`` -> ``{"opened": true}``: the journal shown by the program of the
  system for text files, an empty one created first when there is none yet.
* ``POST /api/journal/clear`` -> ``{"cleared": true}``: both files removed (the page asks first).

A failure answers ``journal_failed`` (422), without the text of the system error, which names
the path.

Both read a body, the empty object ``{}``, as every other POST route does: a body that is not
that (not UTF-8, not JSON, another key) is refused with its code before any effect, so nothing
opens the program of the system by accident.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.engine import journal
from app.engine.document import DocumentError
from app.routes.document import body_of

router = APIRouter(prefix="/api/journal")


class Nothing(BaseModel):
    """The body of both routes: the empty object."""
    model_config = ConfigDict(extra="forbid")


def _failed(error: Exception) -> DocumentError:
    return DocumentError("journal_failed", f"the journal could not be reached ({type(error).__name__})",
                         status=422)


@router.post("/open")
def open_journal(body: Nothing = Depends(body_of(Nothing))) -> dict:
    try:
        return journal.open_journal()
    except OSError as error:
        raise _failed(error) from None


@router.post("/clear")
def clear_journal(body: Nothing = Depends(body_of(Nothing))) -> dict:
    try:
        return journal.clear()
    except OSError as error:
        raise _failed(error) from None
