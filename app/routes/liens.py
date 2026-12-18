"""Routes of step 38: the links of a page, the bookmarks, and the opening of an address.

* ``GET /api/liens/page/{n}?revision=R`` -> ``app.engine.liens.page_links``;
* ``GET /api/liens/signets?revision=R`` -> ``app.engine.liens.outline``;
* ``GET /api/liens/nom?name=N&revision=R`` -> ``app.engine.liens.named_destination``, the place
  of a name in the open document (asked once another PDF a link names is open);
* ``POST /api/liens/ouvrir`` ``{page, link, revision}`` or ``{bookmark, revision}`` -> the
  address of that link or bookmark, read from the document, opened in the browser of the user;
  the revision, that of the reading shown, is required (a document changed since opens nothing).

Bodies are read as plain JSON objects here, so that every refusal carries a ``liens_...`` code
the page translates. Nothing here changes the document.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.engine import liens
from app.engine.document import DocumentError
from app.routes.document import json_of

router = APIRouter(prefix="/api/liens")


async def _body(request: Request) -> dict:
    try:
        body = json_of(await request.body() or b"null")
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise DocumentError("liens_bad_request", "the body must be a JSON object", status=422)
    return body


def _revision(value: str | None):
    if value is None or value == "":
        return None
    try:
        return int(value)
    except ValueError:
        raise DocumentError("liens_bad_request", "the revision must be a number", status=422) from None


@router.get("/page/{page}")
def page_links(page: str, revision: str | None = None) -> dict:
    try:
        index = int(page)
    except ValueError:
        raise DocumentError("liens_no_such_page", "this page does not exist", status=404) from None
    return liens.page_links(index, _revision(revision))


@router.get("/nom")
def named(name: str = "", revision: str | None = None) -> dict:
    return liens.named_destination(name, _revision(revision))


@router.get("/signets")
def bookmarks(revision: str | None = None) -> dict:
    return liens.outline(_revision(revision))


@router.post("/ouvrir")
def open_address(body: dict = Depends(_body)) -> dict:
    source = {k: body[k] for k in ("page", "link", "bookmark") if k in body}
    return liens.open_uri(source, body.get("revision"))
