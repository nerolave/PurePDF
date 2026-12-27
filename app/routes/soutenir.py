"""« Soutenir PurePDF » (asked by the human, 2026-12-23), page app/static/soutenir.js.

A gift by Ko-fi, PayPal or Buy Me a Coffee (the first and the last asked on 2026-12-27), in Bitcoin or on Ethereum,
never asked for: a button of « À propos », nothing else. PurePDF
sees neither the money nor who gives it, and opens no connection.

* ``POST /api/soutenir/ouvrir`` ``{"way": "paypal" | "kofi" | "coffee"}`` (PayPal without a way) ->
  ``{"opened": way}``: that page of the author in the browser of the user. The addresses are written here and the page
  only names a way, never an address. GitHub Sponsors was left out of 1.55: the page of the author was not active yet.

Refusals: ``soutenir_unknown_way``, ``soutenir_open_failed`` (no program for an address of the web).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from app.engine import liens
from app.engine.document import DocumentError

router = APIRouter(prefix="/api/soutenir")

PAYPAL = "https://paypal.me/nerolave"
WAYS = {
    "paypal": PAYPAL,
    "kofi": "https://ko-fi.com/nerolave",
    "coffee": "https://buymeacoffee.com/nerolave",
}


@router.post("/ouvrir")
def post_open(body: Any = Body(None)) -> dict:
    body = {} if body is None else body
    way = body.get("way", "paypal") if isinstance(body, dict) else None
    if not isinstance(way, str) or way not in WAYS:
        raise DocumentError("soutenir_unknown_way", "this way to give does not exist", status=422)
    try:
        liens._open_external(WAYS[way])
    except (OSError, ValueError) as error:
        raise DocumentError("soutenir_open_failed", f"nothing could open it ({type(error).__name__})",
                            status=422) from None
    return {"opened": way}
