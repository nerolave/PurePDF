"""The panel « À Propos » (step 15): version, history, creator and reference texts.

* ``GET /api/apropos`` -> ``app.versions.about()``: ``version`` (``app.__version__``),
  ``history`` (``app.versions.HISTORY``, most recent first), ``creator``, then the texts of
  the sections ``privacy``, ``shortcuts`` and ``licenses``.

Read only: no other method, nothing written, no module of ``app.engine`` (this is not an
operation on a PDF) and no network. The token and the local Host are checked by the server
for every ``/api/`` path, as for the other routes.
"""

from __future__ import annotations

from fastapi import APIRouter

from app import versions

router = APIRouter(prefix="/api/apropos")


@router.get("")
def get_about() -> dict:
    return versions.about()
