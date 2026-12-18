"""Fixtures of step 27: a text of several passages for /api/textlayer/ and a font of this PC.

The pages come from tests/fixtures/e03_pdfs.py (three pages: straight, rotated by 90,
rotated by 270)."""

from __future__ import annotations

from app.engine import overlay


def installed_font() -> dict:
    """A font installed on this PC (``win:``) that writes the letters of ``runs``, Georgia first."""
    found = [f for f in overlay.list_fonts() if not f["standard"] and not f["bold"] and not f["italic"]
             and not overlay.unsupported_chars("Géorgie €", f)]
    found.sort(key=lambda f: (f["id"] != "win:georgia.ttf", f["id"]))
    if not found:
        raise RuntimeError("no installed font writes the letters of the test")
    return found[0]


def runs(font_id: str | None = None) -> list:
    """Four passages: plain, bold, underlined in Times over a line break, and a font of this PC."""
    font_id = font_id or installed_font()["id"]
    return [{"text": "Bonjour ", "font": "helv", "size": 14, "color": "#000000",
             "bold": False, "italic": False, "underline": False},
            {"text": "gras", "font": "helv", "size": 14, "color": "#000000",
             "bold": True, "italic": False, "underline": False},
            {"text": " et\nsouligné ", "font": "tiro", "size": 18, "color": "#cc0000",
             "bold": False, "italic": False, "underline": True},
            {"text": "Géorgie €", "font": font_id, "size": 12, "color": "#0000ff",
             "bold": False, "italic": True, "underline": False}]


def body(passages: list, page: int = 0, x: float = 100, y: float = 150, **extra) -> dict:
    """The body of /api/textlayer/add for ``passages``: the top fields are those of the first."""
    first = passages[0]
    return {"page": page, "x": x, "y": y, "text": "".join(p["text"] for p in passages),
            **{k: first[k] for k in ("font", "size", "color", "bold", "italic", "underline")},
            "runs": passages, **extra}
