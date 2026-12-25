"""Route of « Remplir » in the presentation (step 99-remplir): what the rights of the open PDF allow.

The values, the ticks and the texts go by the routes of the editor (/api/overlay/field, /api/cocher/,
/api/textlayer/); this one only says beforehand what the file forbids, so that the page can tell it."""

from __future__ import annotations

import pymupdf
from fastapi import APIRouter

from app.engine import document

router = APIRouter(prefix="/api/remplir")

# ISO 32000, table 22: any of these three rights lets the fields be filled; the page itself changes
# with the right to modify alone
_FIELDS = pymupdf.PDF_PERM_FORM | pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_MODIFY


@router.get("/droits")
def rights() -> dict:
    with document.locked() as doc:
        return {"fields": bool(doc.permissions & _FIELDS),
                "page": bool(doc.permissions & pymupdf.PDF_PERM_MODIFY)}
