"""Step 80: « Envoyer une remarque » (a problem, an idea, anything else), page app/static/remarque.js.

PurePDF sends nothing and opens no connection: it hands an address to the browser or to the mail
program of the user, who reads the remark there and sends it. Two destinations only, both written
here: a new ticket on the public repository (``GITHUB``) and a mail to ``MAIL``. The page names one
of the two (``github`` or ``mail``), never an address, and any other key of the body is refused.

* ``GET /api/remarque`` -> ``{"mail": MAIL, "infos": [{"key", "text"}]}``: the technical facts that
  may go with a remark, as they will be written: ``version``, ``systeme``, ``forme``. The page adds
  ``echelle``, the only one it knows itself (a whole percentage).
* ``POST /api/remarque/texte`` ``{genre, titre, texte, infos, echelle}`` -> ``{"text"}``: the whole
  remark, for « Copier ».
* ``POST /api/remarque/ouvrir``, the same body and ``vers`` -> ``{"opened": "github" | "mail"}``.

``infos`` lists the facts the user keeps. Nothing about a document is read here: this module never
calls ``app.engine.document`` for more than its error class, so no name, path, title or content of
a document can enter a remark, and no error message is ever attached.

Safety of the address: the title is one line, the control and direction characters are dropped
(``_clean``), and both texts are percent-encoded whole (``quote`` with nothing safe). A line break,
``&cc=`` or ``%0A`` typed by the user stay text: they add neither a recipient nor a header.

Length. Nothing is ever cut: past the limit of the destination, ``remarque_too_long`` (422) says by
how many characters to take off the end (``over``) and nothing opens. Measured on Windows 11 on 2026-12-22 with
``os.startfile``: an address of 32 000 characters reaches the program whole, a longer one raises
ValueError. The limits are therefore those of the programs behind: some mail programs take no more
than about 2 000 characters, and GitHub refuses an address of about 8 000, which its sign-in page
encodes a second time (about 1.7 times longer).

Other refusals: ``remarque_empty`` (no title), ``remarque_title_too_long``, ``remarque_open_failed``
(no program for that address). None of them quotes the remark.
"""

from __future__ import annotations

import platform
import sys
import unicodedata
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from app import __version__
from app.engine import liens
from app.engine.document import DocumentError
from app.routes.document import body_of

router = APIRouter(prefix="/api/remarque")

MAIL = "purepdf.contact@gmail.com"
GITHUB = "https://github.com/nerolave/PurePDF/issues/new"
MAX_ADDRESS = {"mail": 2000, "github": 4500}
MAX_TITLE = 200          # GitHub takes 256, the kind of the remark included
MAX_TEXT = 100_000       # of « Copier »
KINDS = {"bug": "Problème", "idee": "Idée", "autre": "Remarque"}
INFOS = ("version", "systeme", "forme", "echelle")


class Remark(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    genre: Literal["bug", "idee", "autre"]
    titre: str
    texte: str
    infos: list[Literal["version", "systeme", "forme", "echelle"]] = Field(max_length=len(INFOS))
    echelle: int = Field(ge=10, le=1000)


class Sending(Remark):
    vers: Literal["github", "mail"]


def _system() -> str:
    if sys.platform == "win32":
        # platform.release() still says 10 on some editions of Windows 11: the build decides
        return "Windows 11" if sys.getwindowsversion().build >= 22000 else f"Windows {platform.release()}"
    if sys.platform == "darwin":
        return f"macOS {platform.mac_ver()[0]}".strip()
    return platform.system()


def _shape() -> str:
    if not getattr(sys, "frozen", False):
        return "kit Python"
    installed = (Path(sys.executable).resolve().parent / "unins000.exe").is_file()
    return "version installée" if installed else "version sans installation"


def facts() -> dict:
    return {"version": f"PurePDF {__version__}", "systeme": _system(), "forme": _shape()}


def _clean(text: str) -> str:
    """The text without the characters nobody sees and that could mislead its reader: controls
    (line break and tab apart), lone surrogates, and the marks that turn the reading direction."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\u2029", "\n")
    return "".join(c for c in text if c in "\n\t" or not (
        unicodedata.category(c) in ("Cc", "Cs")
        or "\u202a" <= c <= "\u202e" or "\u2066" <= c <= "\u2069"))


def compose(remark: Remark) -> tuple[str, str]:
    """The title and the text of the remark, exactly as they are copied, mailed or posted."""
    title = " ".join(_clean(remark.titre).split())
    if all(unicodedata.category(c) in ("Cf", "Zs") for c in title):   # nothing visible
        raise DocumentError("remarque_empty", "the remark has no title", status=422)
    if len(title) > MAX_TITLE:
        raise DocumentError("remarque_title_too_long", "the title is too long", status=422)
    text = _clean(remark.texte).strip()
    if len(text) > MAX_TEXT:
        raise DocumentError("remarque_too_long", "the remark is too long", status=422,
                            over=len(text) - MAX_TEXT)
    known = {**facts(), "echelle": f"affichage {remark.echelle}\u00a0%"}
    kept = ", ".join(known[key] for key in INFOS if key in remark.infos)
    return f"{KINDS[remark.genre]}\u00a0: {title}", "\n\n".join(part for part in (text, kept) if part)


def address(to: str, title: str, text: str) -> str:
    """The address handed to the system, whatever its length (see ``_over``)."""
    if to == "mail":
        head = f"mailto:{MAIL}?subject={quote('PurePDF, ' + title, safe='')}&body="
        body = quote(text.replace("\n", "\r\n"), safe="")
    else:
        head = f"{GITHUB}?title={quote(title, safe='')}&body="
        body = quote(text, safe="")
    return head + body


def _over(excess: int, typed: str, to: str) -> int:
    """How many characters to take off the end of what was typed to win ``excess`` characters of
    the address: a letter takes one of them, an accented one six, an emoji twelve."""
    count = 0
    for c in reversed(typed):
        if excess <= 0:
            break
        excess -= len(quote("\r\n" if c == "\n" and to == "mail" else c, safe=""))
        count += 1
    return count


@router.get("")
def get_infos() -> dict:
    return {"mail": MAIL, "infos": [{"key": key, "text": text} for key, text in facts().items()]}


@router.post("/texte")
def post_text(remark: Remark = Depends(body_of(Remark))) -> dict:
    title, text = compose(remark)
    return {"text": f"{title}\n\n{text}" if text else title}


@router.post("/ouvrir")
def post_open(remark: Sending = Depends(body_of(Sending))) -> dict:
    title, text = compose(remark)
    uri = address(remark.vers, title, text)
    excess = len(uri) - MAX_ADDRESS[remark.vers]
    if excess > 0:
        typed = " ".join(_clean(remark.titre).split()) + _clean(remark.texte).strip()
        raise DocumentError("remarque_too_long", "the remark is too long for an address", status=422,
                            over=_over(excess, typed, remark.vers))
    try:
        liens._open_external(uri)
    except (OSError, ValueError) as error:
        raise DocumentError("remarque_open_failed", f"nothing could open it ({type(error).__name__})",
                            status=422) from None
    return {"opened": remark.vers}
