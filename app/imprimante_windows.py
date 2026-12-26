"""The printers of Windows, for ``app/engine/imprimer.py``: their list, their abilities, the window of
their driver, and a printing sent page after page. ``ctypes`` only (winspool, gdi32), no dependency.

* ``names()``: the printers installed and the one by default, read from the list of Windows without
  asking any driver: quick, and called in the server.
* ``describe(name, mode)``, ``sheet(name, mode, paper)``, ``properties(name, mode, owner)`` and
  ``Job``: these load the driver, software of someone else, in the process that calls them. They run
  in the child process of ``imprimer._call``, never in the server.

``mode`` is the DEVMODE of the printer, as bytes: its public part (paper, faces, colour) and the
private one of the driver, that nobody else reads; what « Propriétés » sets goes through it whole.

``EDITEUR_PDF_IMPRIMANTES=aucune`` hides every printer: the printing then goes by the window of the
system. The tests set it, so that none of them can reach a real printer by accident; a list of names
separated by ``;`` shows only those.
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import sys
import time
from ctypes import wintypes as w
from typing import Any

WINDOWS = sys.platform == "win32"
NONE = "aucune"

_ORIENTATION, _PAPER, _LENGTH, _WIDTH, _COPIES, _BIN = 0x1, 0x2, 0x4, 0x8, 0x100, 0x200
_COLOR, _DUPLEX, _COLLATE, _FORM = 0x800, 0x1000, 0x8000, 0x10000
_WAYS = {"off": 1, "long": 2, "short": 3}
# GetPrinter: the states worth a word, and the attribute « use offline »
_STATES = ((0x80, "offline"), (0x10, "no_paper"), (0x8, "jam"), (0x400000, "door"), (0x40000, "no_toner"),
           (0x20000, "low_toner"), (0x1, "paused"), (0x100000, "attention"), (0x2, "error"))
_OFFLINE = 0x400
_CANCELLED = 1223
WRITE_WAIT = 540.0     # seconds the spooler has to write the file of a printer that makes one


class PrinterError(Exception):
    """A refusal of Windows or of a driver; the message names the step and the code of Windows."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(code, detail)     # both arguments: it crosses from the child to the server
        self.code, self.detail = code, detail

    def __str__(self) -> str:
        return self.detail


class _DevMode(ctypes.Structure):
    _fields_ = [("device", w.WCHAR * 32), ("spec", w.WORD), ("driver", w.WORD), ("size", w.WORD),
                ("extra", w.WORD), ("fields", w.DWORD), ("orientation", ctypes.c_short),
                ("paper", ctypes.c_short), ("length", ctypes.c_short), ("width", ctypes.c_short),
                ("scale", ctypes.c_short), ("copies", ctypes.c_short), ("bin", ctypes.c_short),
                ("quality", ctypes.c_short), ("color", ctypes.c_short), ("duplex", ctypes.c_short),
                ("y_resolution", ctypes.c_short), ("tt", ctypes.c_short), ("collate", ctypes.c_short),
                ("form", w.WCHAR * 32)]


class _Info2(ctypes.Structure):
    _fields_ = [("server", w.LPWSTR), ("name", w.LPWSTR), ("share", w.LPWSTR), ("port", w.LPWSTR),
                ("driver", w.LPWSTR), ("comment", w.LPWSTR), ("location", w.LPWSTR), ("mode", ctypes.c_void_p),
                ("separator", w.LPWSTR), ("processor", w.LPWSTR), ("datatype", w.LPWSTR),
                ("parameters", w.LPWSTR), ("security", ctypes.c_void_p), ("attributes", w.DWORD),
                ("priority", w.DWORD), ("default_priority", w.DWORD), ("start", w.DWORD), ("until", w.DWORD),
                ("status", w.DWORD), ("jobs", w.DWORD), ("speed", w.DWORD)]


class _Info4(ctypes.Structure):
    _fields_ = [("name", w.LPWSTR), ("server", w.LPWSTR), ("attributes", w.DWORD)]


class _JobInfo(ctypes.Structure):
    _fields_ = [("number", w.DWORD), ("printer", w.LPWSTR), ("machine", w.LPWSTR), ("user", w.LPWSTR),
                ("document", w.LPWSTR), ("datatype", w.LPWSTR), ("text", w.LPWSTR), ("status", w.DWORD),
                ("priority", w.DWORD), ("position", w.DWORD), ("pages", w.DWORD), ("printed", w.DWORD),
                ("submitted", w.WORD * 8)]


class _DocInfo(ctypes.Structure):
    _fields_ = [("size", ctypes.c_int), ("name", w.LPCWSTR), ("output", w.LPCWSTR), ("datatype", w.LPCWSTR),
                ("type", w.DWORD)]


class _Bitmap(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG), ("planes", w.WORD),
                ("bits", w.WORD), ("compression", w.DWORD), ("bytes", w.DWORD), ("x", w.LONG), ("y", w.LONG),
                ("used", w.DWORD), ("important", w.DWORD), ("palette", w.DWORD * 256)]


_dlls: dict[str, Any] = {}


def _spool():
    if "spool" not in _dlls:
        spool = ctypes.WinDLL("winspool.drv", use_last_error=True)
        spool.EnumPrintersW.argtypes = [w.DWORD, w.LPWSTR, w.DWORD, ctypes.c_void_p, w.DWORD,
                                        ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]
        spool.GetDefaultPrinterW.argtypes = [w.LPWSTR, ctypes.POINTER(w.DWORD)]
        spool.OpenPrinterW.argtypes = [w.LPWSTR, ctypes.POINTER(w.HANDLE), ctypes.c_void_p]
        spool.ClosePrinter.argtypes = [w.HANDLE]
        spool.GetPrinterW.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        spool.DocumentPropertiesW.argtypes = [w.HWND, w.HANDLE, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.DWORD]
        spool.DocumentPropertiesW.restype = w.LONG
        spool.DeviceCapabilitiesW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.WORD, ctypes.c_void_p, ctypes.c_void_p]
        spool.DeviceCapabilitiesW.restype = ctypes.c_int
        spool.GetJobW.argtypes = [w.HANDLE, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
        spool.SetJobW.argtypes = [w.HANDLE, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD]
        _dlls["spool"] = spool
    return _dlls["spool"]


def _gdi():
    if "gdi" not in _dlls:
        gdi = ctypes.WinDLL("gdi32", use_last_error=True)
        for name in ("CreateDCW", "CreateICW"):
            fn = getattr(gdi, name)
            fn.argtypes, fn.restype = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p], w.HDC
        gdi.ResetDCW.argtypes, gdi.ResetDCW.restype = [w.HDC, ctypes.c_void_p], w.HDC
        gdi.GetDeviceCaps.argtypes = [w.HDC, ctypes.c_int]
        gdi.StartDocW.argtypes = [w.HDC, ctypes.POINTER(_DocInfo)]
        for name in ("StartPage", "EndPage", "EndDoc", "AbortDoc", "DeleteDC"):
            getattr(gdi, name).argtypes = [w.HDC]
        gdi.SetStretchBltMode.argtypes = [w.HDC, ctypes.c_int]
        gdi.StretchDIBits.argtypes = [w.HDC, *[ctypes.c_int] * 8, ctypes.c_char_p, ctypes.c_void_p, w.UINT, w.DWORD]
        _dlls["gdi"] = gdi
    return _dlls["gdi"]


# ---- the list -------------------------------------------------------------------------------

def names() -> tuple[list[str], str | None]:
    """The printers installed, sorted, and the one by default."""
    only = os.environ.get("EDITEUR_PDF_IMPRIMANTES", "").strip()
    if not WINDOWS or only == NONE:
        return [], None
    spool = _spool()
    needed, count = w.DWORD(), w.DWORD()
    flags = 0x2 | 0x4   # those of this PC and the connections to those of the network
    data = ctypes.create_string_buffer(1)
    for _ in range(3):   # a printer may be added between the two calls
        if spool.EnumPrintersW(flags, None, 4, data, len(data), ctypes.byref(needed), ctypes.byref(count)):
            break
        if not needed.value:
            return [], None   # the spooler is stopped
        data = ctypes.create_string_buffer(needed.value)
    else:
        return [], None
    infos = ctypes.cast(data, ctypes.POINTER(_Info4))
    found = sorted({infos[i].name for i in range(count.value) if infos[i].name}, key=str.casefold)
    if only:
        found = [n for n in found if n in {x.strip() for x in only.split(";")}]
    size = w.DWORD(0)
    spool.GetDefaultPrinterW(None, ctypes.byref(size))
    default = None
    if size.value:
        text = ctypes.create_unicode_buffer(size.value)
        if spool.GetDefaultPrinterW(text, ctypes.byref(size)):
            default = text.value
    return found, default if default in found else (found[0] if found else None)


# ---- a printer ------------------------------------------------------------------------------

@contextlib.contextmanager
def _opened(name: str):
    spool, handle = _spool(), w.HANDLE()
    if not spool.OpenPrinterW(name, ctypes.byref(handle), None):
        raise PrinterError("printer_gone", f"OpenPrinter: {ctypes.get_last_error()}")
    try:
        yield handle
    finally:
        spool.ClosePrinter(handle)


def _fields(mode) -> _DevMode:
    return _DevMode.from_buffer(mode)


def _settled(handle, name: str, mode: bytes | None, change=None, owner=None, ask: bool = False):
    """The DEVMODE of the printer as a buffer, read again by its driver: ``mode`` (the settings by
    default without it), changed by ``change(fields)``; ``ask`` shows the window of the driver.
    None when that window was closed by « Annuler »."""
    spool = _spool()
    size = spool.DocumentPropertiesW(None, handle, name, None, None, 0)
    if size < ctypes.sizeof(_DevMode):
        raise PrinterError("printer_refused", f"DocumentProperties: {size}, {ctypes.get_last_error()}")
    # some drivers write a little past the size they give
    given = ctypes.create_string_buffer(max(size, len(mode or b"")) + 1024)
    if mode is None:
        if spool.DocumentPropertiesW(None, handle, name, given, None, 2) < 0:   # DM_OUT_BUFFER
            raise PrinterError("printer_refused", f"DocumentProperties: {ctypes.get_last_error()}")
    else:
        ctypes.memmove(given, mode, len(mode))
    if change is not None:
        change(_fields(given))
    out = ctypes.create_string_buffer(len(given))
    # DM_IN_BUFFER | DM_OUT_BUFFER, and DM_IN_PROMPT
    answer = spool.DocumentPropertiesW(owner, handle, name, out, given, 8 | 2 | (4 if ask else 0))
    if ask and answer == 2:
        return None
    if answer < 0:
        raise PrinterError("printer_refused", f"DocumentProperties: {answer}, {ctypes.get_last_error()}")
    return out


def _bytes(mode) -> bytes:
    fields = _fields(mode)
    return bytes(mode.raw[:fields.size + fields.extra])


def _info(handle) -> dict:
    spool, needed = _spool(), w.DWORD()
    spool.GetPrinterW(handle, 2, None, 0, ctypes.byref(needed))
    data = ctypes.create_string_buffer(max(needed.value, ctypes.sizeof(_Info2)))
    if not spool.GetPrinterW(handle, 2, data, len(data), ctypes.byref(needed)):
        raise PrinterError("printer_gone", f"GetPrinter: {ctypes.get_last_error()}")
    info = _Info2.from_buffer(data)
    state = [word for bit, word in _STATES if info.status & bit]
    if info.attributes & _OFFLINE and "offline" not in state:
        state.insert(0, "offline")
    return {"port": info.port or "", "driver": info.driver or "", "location": info.location or "",
            "jobs": info.jobs, "state": state}


def _able(name: str, port: str, what: int, out=None, mode=None) -> int:
    return _spool().DeviceCapabilitiesW(name, port, what, out, mode)


def _listed(name: str, port: str, mode, ids: int, texts: int, length: int) -> list[tuple[int, str]]:
    count = _able(name, port, ids, None, mode)
    if count <= 0:
        return []
    numbers = (w.WORD * count)()
    words = ctypes.create_unicode_buffer(count * length)
    if _able(name, port, ids, numbers, mode) != count or _able(name, port, texts, words, mode) != count:
        return []
    return [(numbers[i], words[i * length:(i + 1) * length].split("\0", 1)[0].strip()) for i in range(count)]


def _writes(port: str, driver: str) -> str | None:
    """The extension of the file a printer writes, when it asks for one: PurePDF asks for its name
    itself, since the window of the spooler would open behind."""
    if port.strip().upper() not in ("PORTPROMPT:", "FILE:"):
        return None
    if "PDF" in driver.upper():
        return ".pdf"
    return ".oxps" if "XPS" in driver.upper() else ".prn"


def describe(name: str, mode: bytes | None = None) -> dict:
    """``papers`` and ``bins`` (id, name, size in points), what the printer can do, its state, and
    ``now``: what its settings say (those of Windows without ``mode``)."""
    with _opened(name) as handle:
        info = _info(handle)
        held = _settled(handle, name, mode)
    port = info["port"]
    papers = _listed(name, port, held, 2, 16, 64)
    count = _able(name, port, 3, None, held)
    sizes = (w.POINT * max(count, 1))()
    if count != len(papers) or _able(name, port, 3, sizes, held) != count:
        papers = []
    known, seen = [], set()
    for (number, text), size in zip(papers, sizes, strict=False):
        if number in seen or size.x <= 0 or size.y <= 0:
            continue
        seen.add(number)
        known.append({"id": number, "name": text or f"{size.x / 10:g} x {size.y / 10:g} mm",
                      "size": [size.x * 72 / 254, size.y * 72 / 254]})
    fields = _fields(held)
    paper = fields.paper & 0xFFFF
    if paper not in seen:
        # a size of the user, set in the window of the driver
        known.insert(0, {"id": paper, "name": fields.form or "", "size": sheet(name, _bytes(held), paper)["size"]})
    two = _able(name, port, 7, None, held) == 1
    color = _able(name, port, 32, None, held) == 1
    way = {v: k for k, v in _WAYS.items()}.get(fields.duplex, "off") if two and fields.fields & _DUPLEX else "off"
    return {
        **info, "name": name, "papers": known,
        "bins": [{"id": i, "name": t} for i, t in _listed(name, port, held, 6, 12, 24) if t],
        "duplex": two, "color": color, "collate": _able(name, port, 22, None, held) == 1,
        "copies": max(1, _able(name, port, 18, None, held)), "file": _writes(port, info["driver"]),
        "now": {"paper": paper, "bin": fields.bin & 0xFFFF if fields.fields & _BIN else None, "duplex": way,
                "gray": bool(color and fields.fields & _COLOR and fields.color == 1),
                "landscape": bool(fields.fields & _ORIENTATION and fields.orientation == 2),
                "copies": max(1, fields.copies) if fields.fields & _COPIES else 1},
        "mode": _bytes(held),
    }


def _changer(want: dict):
    def change(f: _DevMode) -> None:
        # the sheet goes in portrait: PurePDF turns the image itself, but in a file
        f.orientation = 2 if want.get("landscape") else 1
        f.fields |= _ORIENTATION
        paper = want.get("paper")
        if paper is not None and paper != f.paper & 0xFFFF:
            f.paper = ctypes.c_short(paper).value
            f.fields = (f.fields | _PAPER) & ~(_LENGTH | _WIDTH | _FORM)
        if want.get("bin") is not None:
            f.bin = ctypes.c_short(want["bin"]).value
            f.fields |= _BIN
        if want.get("copies") is not None:
            f.copies = want["copies"]
            f.fields |= _COPIES
            f.collate = 1 if want.get("collate") else 0
            f.fields |= _COLLATE
        if want.get("duplex") is not None:
            f.duplex = _WAYS[want["duplex"]]
            f.fields |= _DUPLEX
        if want.get("color") is not None:
            f.color = 2 if want["color"] else 1
            f.fields |= _COLOR
    return change


def _measured(dc) -> dict:
    """The sheet of a device context, in its dots."""
    caps = _gdi().GetDeviceCaps
    return {"dpi": (caps(dc, 88), caps(dc, 90)), "size": (caps(dc, 110), caps(dc, 111)),
            "offset": (caps(dc, 112), caps(dc, 113)), "reach": (caps(dc, 8), caps(dc, 10))}


def sheet(name: str, mode: bytes, paper: int) -> dict:
    """The size of a paper in portrait and the margins the printer cannot reach (left, top, right,
    bottom), in points."""
    with _opened(name) as handle:
        held = _settled(handle, name, mode, _changer({"paper": paper}))
    dc = _gdi().CreateICW("WINSPOOL", name, None, held)
    if not dc:
        raise PrinterError("printer_refused", f"CreateIC: {ctypes.get_last_error()}")
    try:
        m = _measured(dc)
    finally:
        _gdi().DeleteDC(dc)
    if min(*m["dpi"], *m["size"], *m["reach"]) <= 0:
        raise PrinterError("printer_refused", "the printer gives no size")
    size = [m["size"][i] / m["dpi"][i] * 72 for i in (0, 1)]
    near = [max(0.0, m["offset"][i] / m["dpi"][i] * 72) for i in (0, 1)]
    far = [max(0.0, size[i] - near[i] - m["reach"][i] / m["dpi"][i] * 72) for i in (0, 1)]
    return {"size": size, "margins": [*near, *far]}


# ---- the window of the driver ---------------------------------------------------------------

def own_window() -> int | None:
    if not WINDOWS:
        return None
    from app import partage_windows

    return partage_windows.own_window()


def wake(owner: int | None) -> None:
    if WINDOWS and owner:
        ctypes.WinDLL("user32").EnableWindow(w.HWND(owner), True)


def properties(name: str, mode: bytes, owner: int | None) -> bytes | None:
    """The settings chosen in the window of the driver, or None after « Annuler »."""
    user = ctypes.WinDLL("user32")
    user.SetProcessDPIAware()
    with _opened(name) as handle:
        held = _settled(handle, name, mode, owner=owner, ask=True)
    return None if held is None else _bytes(held)


# ---- the printing ---------------------------------------------------------------------------

class Job:
    """A document sent to a printer. ``dpi``: the dots per inch the caller draws in, the same both
    ways; ``physical`` and ``reach``: the sheet and what the printer reaches of it, in those dots."""

    def __init__(self, name: str, mode: bytes, want: dict, title: str, output: str | None) -> None:
        self.gdi = _gdi()
        self.name, self.want, self.paper, self.landscape = name, want, want.get("paper"), False
        with _opened(name) as handle:
            self.mode = _settled(handle, name, mode, _changer(want))
        self.dc = self.gdi.CreateDCW("WINSPOOL", name, None, self.mode)
        if not self.dc:
            raise PrinterError("printer_refused", f"CreateDC: {ctypes.get_last_error()}")
        self._measure()
        info = _DocInfo(ctypes.sizeof(_DocInfo), title[:200], output, None, 0)
        self.number = self.gdi.StartDocW(self.dc, ctypes.byref(info))
        if self.number <= 0:
            error = ctypes.get_last_error()
            self.gdi.DeleteDC(self.dc)
            self.dc = None
            raise PrinterError("print_given_up" if error == _CANCELLED else "printer_refused", f"StartDoc: {error}")

    def _measure(self) -> None:
        m = _measured(self.dc)
        if min(*m["dpi"], *m["size"], *m["reach"]) <= 0:
            raise PrinterError("printer_refused", "the printer gives no size")
        self.dpi = min(m["dpi"])
        self.ratio = (m["dpi"][0] / self.dpi, m["dpi"][1] / self.dpi)
        self.offset = m["offset"]
        self.physical = (m["size"][0] / self.ratio[0], m["size"][1] / self.ratio[1])
        x, y = m["offset"][0] / self.ratio[0], m["offset"][1] / self.ratio[1]
        self.reach = (x, y, x + m["reach"][0] / self.ratio[0], y + m["reach"][1] / self.ratio[1])

    def _failed(self, step: str) -> PrinterError:
        error = ctypes.get_last_error()
        return PrinterError("print_given_up" if error == _CANCELLED else "printer_refused", f"{step}: {error}")

    def start_page(self, paper: int, landscape: bool = False) -> None:
        landscape = landscape and bool(self.want.get("file"))
        if (paper, landscape) != (self.paper, self.landscape):
            want = {**self.want, "paper": paper, "landscape": landscape}
            with _opened(self.name) as handle:
                self.mode = _settled(handle, self.name, _bytes(self.mode), _changer(want))
            if not self.gdi.ResetDCW(self.dc, self.mode):
                raise self._failed("ResetDC")
            self.paper, self.landscape = paper, landscape
            self._measure()
        if self.gdi.StartPage(self.dc) <= 0:
            raise self._failed("StartPage")
        self.gdi.SetStretchBltMode(self.dc, 3)   # COLORONCOLOR: no blur between two rows of dots

    def image(self, x: int, y: int, width: int, height: int, step: int, data: bytes, depth: int) -> None:
        """Rows of pixels, the first at the top, at ``(x, y)`` of the sheet; each pixel covers
        ``step`` dots. ``depth``: 1 (grey) or 3 (blue, green, red) bytes per pixel."""
        bitmap = _Bitmap(40, width, -height, 1, 8 * depth, 0, len(data), 0, 0, 256 if depth == 1 else 0, 0)
        if depth == 1:
            for i in range(256):
                bitmap.palette[i] = i * 0x010101
        # both edges rounded: two slices one under the other neither overlap nor leave a line
        left, right = (round(v * self.ratio[0]) - self.offset[0] for v in (x, x + width * step))
        top, bottom = (round(v * self.ratio[1]) - self.offset[1] for v in (y, y + height * step))
        done = self.gdi.StretchDIBits(self.dc, left, top, right - left, bottom - top, 0, 0, width, height, data,
                                      ctypes.byref(bitmap), 0, 0x00CC0020)
        if done in (0, -1):
            raise self._failed("StretchDIBits")

    def end_page(self) -> None:
        if self.gdi.EndPage(self.dc) <= 0:
            raise self._failed("EndPage")

    def end(self) -> None:
        dc, self.dc = self.dc, None
        done = self.gdi.EndDoc(dc)
        error = ctypes.get_last_error()
        self.gdi.DeleteDC(dc)
        if done <= 0:
            raise PrinterError("printer_refused", f"EndDoc: {error}")
        if self.want.get("file"):
            self._wait_written()

    def _wait_written(self) -> None:
        """The spooler writes the file after the last sheet was given: it is whole once the job has
        left the queue, or is marked as printed there."""
        spool, until = _spool(), time.monotonic() + WRITE_WAIT
        with _opened(self.name) as handle:
            while time.monotonic() < until:
                needed = w.DWORD()
                spool.GetJobW(handle, self.number, 1, None, 0, ctypes.byref(needed))
                data = ctypes.create_string_buffer(max(needed.value, ctypes.sizeof(_JobInfo)))
                if not spool.GetJobW(handle, self.number, 1, data, len(data), ctypes.byref(needed)):
                    return
                status = _JobInfo.from_buffer(data).status
                if status & (0x80 | 0x1000):     # JOB_STATUS_PRINTED, JOB_STATUS_COMPLETE
                    return
                if status & 0x2:                 # JOB_STATUS_ERROR
                    break
                time.sleep(0.1)
            spool.SetJobW(handle, self.number, 0, None, 5)     # JOB_CONTROL_DELETE, of this job alone
        raise PrinterError("printer_refused", "the file was not written")

    def abort(self) -> None:
        dc, self.dc = self.dc, None
        if dc:
            self.gdi.AbortDoc(dc)
            self.gdi.DeleteDC(dc)
