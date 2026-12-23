"""« Soutenir PurePDF » (asked by the human, 2026-12-23), page app/static/soutenir.js.

A gift by PayPal, in Bitcoin or on Ethereum, never asked for: a button of « À propos », nothing else. PurePDF
sees neither the money nor who gives it, and opens no connection.

* ``POST /api/soutenir/ouvrir`` (no body; one that cannot be read is refused) -> ``{"opened": "paypal"}``: the page of PayPal of the
  author in the browser of the user. The address is written here and the page never names one.

Refusal: ``soutenir_open_failed`` (no program for an address of the web).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import liens
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/soutenir")

PAYPAL = "https://paypal.me/nerolave"


@router.post("/ouvrir")
def post_open(_body: Any = Body(None)) -> dict:
    try:
        liens._open_external(PAYPAL)
    except (OSError, ValueError) as error:
        raise DocumentError("soutenir_open_failed", f"nothing could open it ({type(error).__name__})",
                            status=422) from None
    return {"opened": "paypal"}
