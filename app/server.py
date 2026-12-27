"""Local web server of the editor: page, scripts and ``/api`` routes.

Security model: the server listens on 127.0.0.1 only, yet any web page of the
machine can send requests to it. So:

* every request must carry a ``Host`` header equal to ``127.0.0.1:<port>`` or
  ``localhost:<port>`` (defeats DNS rebinding);
* every ``/api/`` request must carry the token drawn at launch, in the header
  ``X-Editor-Token``; only page images (``GET /api/document/page/...``) may carry
  it as the ``token`` query parameter, because an ``<img>`` cannot send headers.

The page receives the token in the fragment of its address (``/#token=...``),
which is never sent to any server. Anything else gets 403 before any route runs.

The page carries a Content-Security-Policy (``PAGE_POLICY``): should a PDF ever slip code into
it, that code does not run, and the page sends nothing out by a connection, an image or a form
(a policy does not stop a page from going to another address).
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException

from app.engine import journal
from app.engine.document import DocumentError
from app.routes.document import INVALID_REQUEST
from app.routes import include_routers

STATIC_DIR = Path(__file__).resolve().parent / "static"
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
}
_IMAGE_PREFIX = "/api/document/page/"
# What the page may load and run; all the rest is refused by the browser.
# * 'unsafe-eval': pywebview builds ``window.pywebview.api`` by ``new Function`` and reads the
#   page by ``eval`` (``evaluate_js``); without it the window loses its native functions. The
#   scripts of the page use neither, and a script written inline stays refused.
# * 'unsafe-inline' for the styles only: each module brings its own ``<style>``.
# * 127.0.0.1 on any port: a tab is an iframe served by a child process of its own.
PAGE_POLICY = "; ".join((
    "default-src 'none'",
    "script-src 'self' 'unsafe-eval'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "connect-src 'self'",
    "frame-src http://127.0.0.1:*",
    "frame-ancestors http://127.0.0.1:*",
    "base-uri 'none'",
    "form-action 'none'",
))
# Modules whose own refusal of a bad body has a code of their own, read by their script; a
# validation error under their prefix keeps that code (the others get ``bad_request``).
_OWN_BAD_REQUEST = ("ocr", "preferences", "richtext", "structure", "textedit")


class _Guard:
    """ASGI middleware enforcing the Host header and the token (see module doc)."""

    def __init__(self, app, token: str, port: int):
        self.app = app
        self.token = token.encode()
        self.hosts = {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not self._allowed(scope):
            await Response("Forbidden", status_code=403)(scope, receive, send)
            return
        if scope["type"] == "websocket" and not self._allowed(scope):
            # closed before it is accepted: the server answers the handshake by 403. A browser
            # does not hold a websocket to the same origin policy: same rule as a request.
            await send({"type": "websocket.close", "code": 1008})
            return
        await self.app(scope, receive, send)

    def _allowed(self, scope) -> bool:
        headers = dict(scope.get("headers") or [])
        if headers.get(b"host", b"").lower() not in self.hosts:
            return False
        path = scope["path"]
        if not path.startswith("/api/"):
            return True
        given = headers.get(b"x-editor-token")
        if given is None and scope.get("method") == "GET" and path.startswith(_IMAGE_PREFIX):
            values = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("token")
            given = values[0].encode() if values else None
        return given is not None and secrets.compare_digest(given, self.token)


def _bad_body(request) -> JSONResponse:
    """The coded refusal of a body that cannot be read or checked; it never quotes the body."""
    parts = request.url.path.split("/")
    module = parts[2] if len(parts) > 2 and parts[1] == "api" else ""
    code = f"{module}_bad_request" if module in _OWN_BAD_REQUEST else "bad_request"
    return JSONResponse({"error": code, "detail": INVALID_REQUEST}, status_code=422)


def create_app(token: str, port: int, route_packages: tuple[str, ...] = (),
               static_dirs: tuple[str | Path, ...] = ()) -> FastAPI:
    """Build the application.

    ``route_packages`` and ``static_dirs`` add packages of routes and folders of
    page scripts to the real ones (``app.routes`` and ``app/static``), discovered
    by the same code; the tests point them to a temporary fake module.
    """
    # No slash redirection: its Location repeats the address, the token of a page image
    # included (01/B12); an address with a final slash is a 404.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    dirs = [STATIC_DIR, *(Path(d) for d in static_dirs)]

    @app.exception_handler(DocumentError)
    async def document_error(request, exc: DocumentError):
        if exc.code in ("operation_failed", "save_failed"):  # step 52: unexpected, journaled
            await run_in_threadpool(journal.record, exc, request.method, request.url.path)
        return JSONResponse({"error": exc.code, "detail": exc.detail, **exc.extra},
                            status_code=exc.status)

    # Every validation error of every route (a typed parameter, a body that is not JSON) is a
    # coded refusal with a French detail; the default reply of FastAPI is in English and copies
    # what was sent (a password included) in its ``input`` field. The modules that check their
    # body themselves keep their own codes (DocumentError above), and so does a validation error
    # under their prefix (_OWN_BAD_REQUEST).
    @app.exception_handler(RequestValidationError)
    async def validation_error(request, _exc: RequestValidationError):
        return _bad_body(request)

    # A body FastAPI cannot read at all (bytes that are not UTF-8, a JSON nested too deep) is
    # answered by an HTTPException 400 in English, without a code: the same coded refusal
    # (step 20, B34 and B35). The routes of the app raise no HTTPException 400 themselves;
    # any other status (404, 405) keeps the reply of FastAPI.
    @app.exception_handler(HTTPException)
    async def http_error(request, exc: HTTPException):
        if exc.status_code == 400:
            return _bad_body(request)
        return await http_exception_handler(request, exc)

    # Step 52: an exception no route handles gets a line of the journal, and the same reply as
    # before (500, « Internal Server Error »); Starlette then raises it again, as before.
    @app.exception_handler(Exception)
    async def unexpected_error(request, exc: Exception):
        await run_in_threadpool(journal.record, exc, request.method, request.url.path)
        return PlainTextResponse("Internal Server Error", status_code=500)

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html", media_type=_TYPES[".html"],
                            headers={"Cache-Control": "no-store",
                                     "Content-Security-Policy": PAGE_POLICY})

    @app.get("/static/{name}")
    def static(name: str):
        suffix = Path(name).suffix
        if _SAFE_NAME.match(name) and suffix in _TYPES:
            for folder in dirs:
                candidate = folder / name
                if candidate.is_file():
                    return FileResponse(candidate, media_type=_TYPES[suffix],
                                        headers={"Cache-Control": "no-store"})
        return Response("Not found", status_code=404)

    @app.get("/api/modules")
    def modules() -> dict:
        """Scripts the page loads after core.js, in a stable order."""
        names = []
        for folder in dirs:
            for script in sorted(folder.glob("*.js")):
                if script.name != "core.js" and _SAFE_NAME.match(script.name) \
                        and script.name not in names:
                    names.append(script.name)
        return {"scripts": names}

    include_routers(app, ["app.routes", *route_packages])
    app.add_middleware(_Guard, token=token, port=port)
    return app
