"""Printers of the tests: they take the place of app/imprimante_windows.py, in the process of the
test, and keep the sheets they receive as pixels. No sheet reaches Windows: a printing, even to
« Microsoft Print to PDF », makes that printer the one by default when Windows manages it."""

from __future__ import annotations

import time

import pymupdf

from app import imprimante_windows
from app.engine import imprimer

A4 = [595.2, 841.68]
A3 = [841.68, 1190.4]
LASER, SIMPLE, FILE = "Laser d'essai", "Simple face", "Vers un PDF"


class Printers:
    """What the printers received. ``refuse``: the next printing is refused with that code;
    ``slow``: seconds a sheet takes; ``dialog``: what « Propriétés » changes, None for « Annuler »."""

    def __init__(self) -> None:
        self.jobs: list[Job] = []
        self.refuse: str | None = None
        self.slow = 0.0
        self.cut = False      # its files stop before their end
        self.dialog: dict | None = {}
        self.names = [LASER, SIMPLE, FILE]
        self.state: list[str] = []
        self.now = {"paper": 9, "bin": 7, "duplex": "off", "gray": False, "landscape": False, "copies": 1}

    def describe(self, name, mode=None):
        rich = name == LASER
        return {
            "port": "", "driver": name, "location": "", "jobs": 0, "state": list(self.state), "name": name,
            "papers": [{"id": 9, "name": "A4", "size": A4}, {"id": 8, "name": "A3", "size": A3}],
            "bins": [{"id": 7, "name": "Automatique"}, {"id": 1, "name": "Bac 1"}] if rich else [],
            "duplex": rich, "color": name != SIMPLE, "collate": rich, "copies": 99 if rich else 1,
            "file": ".pdf" if name == FILE else None,
            "now": dict(self.now) if rich else {**self.now, "bin": None, "duplex": "off", "gray": name == SIMPLE},
            "mode": b"mode",
        }

    def sheet(self, name, mode, paper):
        margin = 0.0 if name == FILE else 12.0
        return {"size": list({9: A4, 8: A3}[paper]), "margins": [margin] * 4}

    def properties(self, name, mode, owner):
        if self.dialog is None:
            return None
        self.now.update(self.dialog)
        return b"mode"

    def job(self, name, mode, want, title, output):
        if self.refuse:
            raise imprimante_windows.PrinterError(self.refuse, "refused by the test")
        self.jobs.append(Job(self, name, want, title, output))
        return self.jobs[-1]


class Job:
    dpi = 90

    def __init__(self, owner, name, want, title, output) -> None:
        self.owner, self.name, self.want, self.title, self.output = owner, name, want, title, output
        self.pages: list[pymupdf.Pixmap] = []
        self.papers: list[int] = []
        self.state = "open"
        self.landscape = False

    def start_page(self, paper, landscape=False) -> None:
        self.landscape = landscape and bool(self.want.get("file"))
        sheet = self.owner.sheet(self.name, b"", paper)
        w, h = sheet["size"][::-1] if self.landscape else sheet["size"]
        m, k = sheet["margins"][0], self.dpi / 72
        self.physical = (round(w * k), round(h * k))
        self.reach = (m * k, m * k, self.physical[0] - m * k, self.physical[1] - m * k)
        self.papers.append(paper)
        self.held = [bytearray(b"\xff" * (self.physical[0] * 3)) for _ in range(self.physical[1])]

    def image(self, x, y, width, height, step, data, depth) -> None:
        for row in range(height * step):
            if not 0 <= y + row < self.physical[1]:
                continue
            line = data[row // step * width * depth:(row // step + 1) * width * depth]
            for i in range(width):
                px = line[i * depth:(i + 1) * depth]
                for s in range(step):
                    at = x + i * step + s
                    if at < self.physical[0]:
                        self.held[y + row][at * 3:at * 3 + 3] = px[::-1] if depth == 3 else px * 3

    def end_page(self) -> None:
        self.pages.append(pymupdf.Pixmap(pymupdf.csRGB, *self.physical, bytes(b"".join(self.held)), False))
        time.sleep(self.owner.slow)

    def end(self) -> None:
        self.state = "done"
        if self.output:
            with open(self.output, "wb") as out:
                out.write(b"%PDF-1.7 written by the printer of the test" + (b"" if self.owner.cut else b"\n%%EOF\n"))

    def abort(self) -> None:
        self.state = "aborted"


def install(monkeypatch) -> Printers:
    held = Printers()
    imprimer._end_pool()
    for kept in (imprimer._described, imprimer._modes, imprimer._sheets, imprimer._held):
        kept.clear()
    monkeypatch.setattr(imprimer, "_job", None)

    def call(fn, *args, wait=0):
        try:
            return fn(*args)
        except imprimante_windows.PrinterError as error:
            raise imprimer._refuse(error.code, str(error), 409) from error

    monkeypatch.setattr(imprimer, "_call", call)
    monkeypatch.setattr(imprimante_windows, "names", lambda: (list(held.names), held.names[0] if held.names else None))
    monkeypatch.setattr(imprimante_windows, "describe", held.describe)
    monkeypatch.setattr(imprimante_windows, "sheet", held.sheet)
    monkeypatch.setattr(imprimante_windows, "properties", held.properties)
    monkeypatch.setattr(imprimante_windows, "own_window", lambda: None)
    monkeypatch.setattr(imprimante_windows, "Job", held.job)
    return held
