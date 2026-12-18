"""Start window (step 76): the brand, the version and the progress of the start, shown while the
window process loads pywebview and .NET and waits for its child.

``run`` of app/window.py calls ``show(action)`` once no window in place took the file, then
``step`` at each real milestone and ``close`` at the first page loaded, before any message of
failure, when the window is asked to close, and in its ``finally``. None of the three ever raises
or waits: the window lives in a daemon thread of its own (``_live``), an error there is logged
and the editor starts without it, and LONGEST ends it whatever happens.

It is a native layered window (Win32 and GDI+, both reached by ctypes): nothing to load, so it
shows long before .NET does. It never takes the keyboard (WS_EX_NOACTIVATE, shown without
activation) and has no button in the task bar (WS_EX_TOOLWINDOW). It is drawn at the true scale of
its screen: the awareness of the scale is set for its thread only, that of the process stays to
pywebview. Its images are the large ones of packaging/make_brand.py, made smaller, never larger up
to 260 % (logo.png) and 300 % (demarrage.png).

``image`` gives the same drawing without any window. ``EDITOR_SPLASH=0`` in the environment keeps
the window away: the tests set it (tests/conftest.py), so none of them shows it unless it asks.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import sys
import threading
import time
from pathlib import Path

from app import __version__

WIDTH, HEIGHT = 760, 430  # at 100 %
LONGEST = 30.0            # seconds it stays at most, even if nobody closes it
IMAGES = Path(__file__).resolve().parent / "static"
SLOGAN = "Lecteur et éditeur PDF, léger et sans publicité"
AUTHOR = "Créé par Valérian L'HEUDE"
PROMISE = "Vos documents restent sur ce PC"
# The milestones of run(): the part of the bar, and what is being done once it is reached.
STEPS = {
    "start": (0.12, "Démarrage…"),
    "engine": (0.38, "Chargement du moteur PDF…"),      # the child is launched
    "platform": (0.64, "Préparation des outils…"),      # pywebview and .NET are loaded
    "window": (0.88, "Ouverture de l'interface…"),      # the child answers: the page loads
}
# The commands of the menus of Windows (app/__main__.py); « --assembler » on one file opens it
# as a double click does, without an action.
_MENUS = ("--assembler", "--cherchable")

FADE, RISE, SWEEP, SLIDE = 0.16, 0.45, 0.7, 0.3  # seconds of the entrance, then of the bar


# ---- drawing (GDI+) --------------------------------------------------------------------

class _RectF(ctypes.Structure):
    _fields_ = [(name, ctypes.c_float) for name in ("x", "y", "width", "height")]


class _PointF(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float)]


class _Startup(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint32), ("callback", ctypes.c_void_p),
                ("no_thread", ctypes.c_int), ("no_codecs", ctypes.c_int)]


_PREMULTIPLIED = 0xE200B  # PixelFormat32bppPARGB
_PIXELS = 2               # UnitPixel
_TITLE = ("Segoe UI Variable Display", "Segoe UI")
_SEMIBOLD = ("Segoe UI Variable Text Semibold", "Segoe UI Semibold", "Segoe UI")
_TEXT = ("Segoe UI Variable Text", "Segoe UI")


class Painter:
    """The drawing at one scale: what never changes is drawn once, each frame adds the rest."""

    def __init__(self, scale: float, version: str) -> None:
        self.scale = scale
        self.width, self.height = round(WIDTH * scale), round(HEIGHT * scale)
        self._dll = ctypes.WinDLL("gdiplus")
        self._made: list[tuple[str, ctypes.c_void_p]] = []
        self._token = ctypes.c_size_t()
        self._call("GdiplusStartup", ctypes.byref(self._token), ctypes.byref(_Startup(1)), None)
        try:
            self._ground = self._shrunk("demarrage.png", self.width, self.height)
            self._words(self._graphics(self._ground), version)
            side = round(415 * scale)
            self._emblem = self._shrunk("logo.png", side, side)
            self._emblem_side = side
            self._content = self._bitmap(self.width, self.height)
            self._pen = self._graphics(self._content)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        while self._made:
            release, handle = self._made.pop()
            getattr(self._dll, release)(handle)
        self._dll.GdiplusShutdown(self._token)

    # the calls: an int is a C int, a float a C float, a handle a c_void_p
    def _call(self, name: str, *args) -> None:
        status = getattr(self._dll, name)(*(ctypes.c_float(a) if isinstance(a, float) else a for a in args))
        if status:
            raise OSError(f"{name}: GDI+ status {status}")

    def _make(self, release: str, name: str, *args) -> ctypes.c_void_p:
        """An object of GDI+, given back by the last parameter of ``name``, released by close()."""
        handle = ctypes.c_void_p()
        self._call(name, *args, ctypes.byref(handle))
        self._made.append((release, handle))
        return handle

    def _release(self, *handles: ctypes.c_void_p) -> None:
        for entry in [e for e in self._made if any(e[1] is h for h in handles)]:
            self._made.remove(entry)
            getattr(self._dll, entry[0])(entry[1])

    def _bitmap(self, width: int, height: int, bits=None) -> ctypes.c_void_p:
        return self._make("GdipDisposeImage", "GdipCreateBitmapFromScan0", width, height,
                          4 * width if bits else 0, _PREMULTIPLIED, bits)

    def _graphics(self, image: ctypes.c_void_p) -> ctypes.c_void_p:
        g = self._make("GdipDeleteGraphics", "GdipGetImageGraphicsContext", image)
        self._call("GdipSetSmoothingMode", g, 4)       # anti-aliased
        self._call("GdipSetPixelOffsetMode", g, 4)     # pixels counted from their corner
        self._call("GdipSetInterpolationMode", g, 7)   # high quality bicubic
        self._call("GdipSetTextRenderingHint", g, 4)   # anti-aliased greys, at their true width
        return g

    def _brush(self, colour: int) -> ctypes.c_void_p:
        return self._make("GdipDeleteBrush", "GdipCreateSolidFill", ctypes.c_uint32(colour))

    def _gradient(self, x0: float, y0: float, x1: float, y1: float, first: int, last: int) -> ctypes.c_void_p:
        return self._make("GdipDeleteBrush", "GdipCreateLineBrush", ctypes.byref(_PointF(x0, y0)),
                          ctypes.byref(_PointF(x1, y1)), ctypes.c_uint32(first), ctypes.c_uint32(last), 3)

    def _shrunk(self, name: str, width: int, height: int) -> ctypes.c_void_p:
        """An image of the brand at the size it is shown at."""
        source = self._make("GdipDisposeImage", "GdipCreateBitmapFromFile", ctypes.c_wchar_p(str(IMAGES / name)))
        across, down = ctypes.c_uint(), ctypes.c_uint()
        self._call("GdipGetImageWidth", source, ctypes.byref(across))
        self._call("GdipGetImageHeight", source, ctypes.byref(down))
        edges = self._make("GdipDisposeImageAttributes", "GdipCreateImageAttributes")
        self._call("GdipSetImageAttributesWrapMode", edges, 3, 0, 0)  # mirrored: no pale border
        image = self._bitmap(width, height)
        g = self._graphics(image)
        self._call("GdipDrawImageRectRect", g, source, 0.0, 0.0, float(width), float(height),
                   0.0, 0.0, float(across.value), float(down.value), _PIXELS, edges, None, None)
        self._release(g, edges, source)
        return image

    def _rounded(self, x: float, y: float, width: float, height: float, radius: float) -> ctypes.c_void_p:
        path = self._make("GdipDeletePath", "GdipCreatePath", 0)
        d = 2.0 * radius
        for left, top, angle in ((x, y, 180.0), (x + width - d, y, 270.0),
                                 (x + width - d, y + height - d, 0.0), (x, y + height - d, 90.0)):
            self._call("GdipAddPathArc", path, float(left), float(top), d, d, angle, 90.0)
        self._call("GdipClosePathFigure", path)
        return path

    def _outline(self, g, path, colour: int, width: float) -> None:
        pen = self._make("GdipDeletePen", "GdipCreatePen1", ctypes.c_uint32(colour), float(width), _PIXELS)
        self._call("GdipDrawPath", g, pen, path)
        self._release(pen)

    def _write(self, g, text: str, x: float, baseline: float, size: float, colour: int, names=_TEXT,
               bold: bool = False, spacing: float = 0.0, right: bool = False) -> float:
        """Write ``text`` at 100 % coordinates; ``x`` is its left, or its right. Gives its width."""
        k = self.scale
        for name in names:
            try:
                family = self._make("GdipDeleteFontFamily", "GdipCreateFontFamilyFromName",
                                    ctypes.c_wchar_p(name), None)
                break
            except OSError:
                continue
        else:
            family = self._make("GdipDeleteFontFamily", "GdipGetGenericFontFamilySansSerif")
        style = 1 if bold else 0
        ascent, em = ctypes.c_uint16(), ctypes.c_uint16()
        self._call("GdipGetCellAscent", family, style, ctypes.byref(ascent))
        self._call("GdipGetEmHeight", family, style, ctypes.byref(em))
        font = self._make("GdipDeleteFont", "GdipCreateFont", family, float(size * k), style, _PIXELS)
        generic = ctypes.c_void_p()  # shared by the process: copied, never released
        self._call("GdipStringFormatGetGenericTypographic", ctypes.byref(generic))
        layout = self._make("GdipDeleteStringFormat", "GdipCloneStringFormat", generic)
        self._call("GdipSetStringFormatFlags", layout, 0x800 | 0x1000 | 0x4000)  # spaces, one line, no clip
        brush = self._brush(colour)

        def width_of(part: str) -> float:
            box, found = _RectF(0, 0, 1e5, 1e5), _RectF()
            self._call("GdipMeasureString", g, ctypes.c_wchar_p(part), len(part), font, ctypes.byref(box),
                       layout, ctypes.byref(found), None, None)
            return found.width

        parts = list(text) if spacing else [text]
        widths = [width_of(part) + spacing * k for part in parts]
        at = x * k - (sum(widths) if right else 0)
        top = round(baseline * k) - size * k * ascent.value / em.value
        for part, width in zip(parts, widths):
            self._call("GdipDrawString", g, ctypes.c_wchar_p(part), len(part), font,
                       ctypes.byref(_RectF(at, top, 1e5, 1e5)), layout, brush)
            at += width
        self._release(brush, layout, font, family)
        return sum(widths) / k

    def _words(self, g, version: str) -> None:
        """The words that never change: the name, the slogan, the version, the author."""
        pure = self._write(g, "Pure", 45, 169, 62, 0xFFFFFFFF, _TITLE, bold=True, spacing=-1.5)
        self._write(g, "PDF", 45 + pure, 169, 62, 0xFFFF5500, _TITLE, bold=True, spacing=-1.5)
        self._write(g, SLOGAN, 45, 205, 16, 0xFFA0A8B8)
        k, line = self.scale, max(1.0, round(self.scale))
        width = self._write(g, f"Version {version}", 57, 248, 13, 0xFFFF8C1A, _SEMIBOLD)
        x, y = round(45 * k) + line / 2, round(229 * k) + line / 2
        badge = self._rounded(x, y, round((width + 24) * k) - line, round(27 * k) - line, 6 * k)
        self._outline(g, badge, 0xFFFF5500, line)
        self._release(badge)
        self._write(g, AUTHOR, 45, 399, 12, 0xFFA0A8B8)
        self._write(g, PROMISE, 715, 399, 12, 0xFFA0A8B8, right=True)

    def draw(self, bits, progress: float, status: str, since: float = 60.0) -> None:
        """One frame into ``bits`` (premultiplied BGRA, the first row at the top), ``since``
        seconds after the window showed: the entrance ends within a second."""
        g, k, width, height = self._pen, self.scale, self.width, self.height
        self._call("GdipSetInterpolationMode", g, 5)  # what is drawn below has its final size
        self._call("GdipDrawImageRectI", g, self._ground, 0, 0, width, height)
        rise = (1 - min(1.0, since / RISE)) ** 3
        side = self._emblem_side
        self._call("GdipDrawImageRectI", g, self._emblem, round(330 * k), round((3 + 16 * rise) * k), side, side)
        if since < SWEEP:  # a soft light crosses the window once
            middle = -120 + (WIDTH + 240) * since / SWEEP
            self._call("GdipTranslateWorldTransform", g, float(middle * k), float(HEIGHT * k / 2), 0)
            self._call("GdipRotateWorldTransform", g, 18.0, 0)
            for x, first, last in ((-60.0, 0x00FFFFFF, 0x2BFFFFFF), (0.0, 0x2BFFFFFF, 0x00FFFFFF)):
                light = self._gradient(x * k, 0.0, (x + 60) * k, 0.0, first, last)
                self._call("GdipFillRectangle", g, light, float(x * k), float(-HEIGHT * k), float(60 * k),
                           float(2 * HEIGHT * k))
                self._release(light)
            self._call("GdipResetWorldTransform", g)
        self._write(g, status, 45, 359, 13, 0xFFFFFFFF)

        bar, halo = round(4 * k), round(9 * k)
        top, done = float(height - bar), float(width * min(1.0, max(0.0, progress)))
        track = self._brush(0xFF1E222A)
        self._call("GdipFillRectangle", g, track, 0.0, top, float(width), float(bar))
        self._release(track)
        if done >= 1:
            glow = self._gradient(0.0, top - halo - 1, 0.0, top, 0x00FF5500, 0x66FF5500)
            self._call("GdipFillRectangle", g, glow, 0.0, top - halo, done, float(halo))
            fill = self._gradient(0.0, 0.0, done, 0.0, 0xFFFF5500, 0xFFFF8C1A)
            self._call("GdipFillRectangle", g, fill, 0.0, top, done, float(bar))
            self._release(glow, fill)

        # the whole, cut by the round corners, under a thin border
        target = self._bitmap(width, height, bits)
        out = self._graphics(target)
        self._call("GdipGraphicsClear", out, ctypes.c_uint32(0))
        picture = self._make("GdipDeleteBrush", "GdipCreateTexture", self._content, 4)
        card = self._rounded(0, 0, width, height, 14 * k)
        self._call("GdipFillPath", out, picture, card)
        line = max(1.0, round(k))
        border = self._rounded(line / 2, line / 2, width - line, height - line, 14 * k - line / 2)
        self._outline(out, border, 0xFF2A2F3A, line)
        self._release(border, card, picture, out, target)
        self._call("GdipFlush", g, 1)


def image(scale: float = 1.0, version: str = __version__, progress: float = 0.88,
          status: str = STEPS["window"][1], since: float = 60.0) -> tuple[int, int, bytes]:
    """The start window without a window: its width, its height, its pixels (premultiplied BGRA)."""
    painter = Painter(scale, version)
    try:
        bits = ctypes.create_string_buffer(4 * painter.width * painter.height)
        painter.draw(bits, progress, status, since)
        return painter.width, painter.height, bits.raw
    finally:
        painter.close()


# ---- the window (Win32) ----------------------------------------------------------------

def _kept_place() -> tuple[int, int, int, int] | None:
    """Where the window was at its last closing (left, top, right, bottom), read from the file of
    app/routes/fenetre.py; that module is not imported: it would load the engine."""
    try:
        named = os.environ.get("EDITEUR_PDF_PREFERENCES")
        folder = Path(named).parent if named else Path(os.environ["APPDATA"]) / "EditeurPDF"
        kept = json.loads((folder / "fenetre.json").read_text(encoding="utf-8"))["fenetre"]
        x, y, width, height = (int(kept[key]) for key in ("x", "y", "largeur", "hauteur"))
        return x, y, x + width, y + height
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None


_SHOW = 0x40  # SWP_SHOWWINDOW; the tests put 0: the whole life of the window, never seen


def _live(splash: "Splash") -> None:
    """The thread of the start window, from its first drawing to its end."""
    from ctypes import byref, wintypes

    class Monitor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD)]

    class Blend(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ubyte) for name in ("operation", "flags", "opacity", "format")]

    class Header(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("width", wintypes.LONG), ("height", wintypes.LONG),
                    ("planes", wintypes.WORD), ("bits", wintypes.WORD), ("rest", wintypes.DWORD * 6)]

    class WindowClass(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("procedure", ctypes.c_void_p), ("extra", ctypes.c_int),
                    ("window_extra", ctypes.c_int), ("instance", ctypes.c_void_p), ("icon", ctypes.c_void_p),
                    ("cursor", ctypes.c_void_p), ("ground", ctypes.c_void_p), ("menu", wintypes.LPCWSTR),
                    ("name", wintypes.LPCWSTR)]

    handle, pointer = ctypes.c_void_p, ctypes.c_void_p
    # libraries of its own: the types set here do not reach the other users of ctypes.windll
    user32, gdi32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("gdi32", use_last_error=True)
    kernel32, shcore = ctypes.WinDLL("kernel32"), ctypes.WinDLL("shcore")

    def function(library, name: str, result, *arguments):
        found = getattr(library, name)
        found.restype, found.argtypes = result, arguments
        return found

    aware = function(user32, "SetThreadDpiAwarenessContext", handle, handle)
    from_rect = function(user32, "MonitorFromRect", handle, pointer, wintypes.DWORD)
    from_point = function(user32, "MonitorFromPoint", handle, wintypes.POINT, wintypes.DWORD)
    monitor_info = function(user32, "GetMonitorInfoW", wintypes.BOOL, handle, pointer)
    monitor_dpi = function(shcore, "GetDpiForMonitor", ctypes.c_long, handle, ctypes.c_int, pointer, pointer)
    setting = function(user32, "SystemParametersInfoW", wintypes.BOOL, wintypes.UINT, wintypes.UINT, pointer,
                       wintypes.UINT)
    register = function(user32, "RegisterClassW", wintypes.ATOM, pointer)
    create = function(user32, "CreateWindowExW", handle, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                      wintypes.DWORD, *[ctypes.c_int] * 4, *[handle] * 4)
    destroy = function(user32, "DestroyWindow", wintypes.BOOL, handle)
    place = function(user32, "SetWindowPos", wintypes.BOOL, handle, handle, *[ctypes.c_int] * 4, wintypes.UINT)
    timer = function(user32, "SetTimer", ctypes.c_size_t, handle, ctypes.c_size_t, wintypes.UINT, pointer)
    no_timer = function(user32, "KillTimer", wintypes.BOOL, handle, ctypes.c_size_t)
    get_message = function(user32, "GetMessageW", ctypes.c_int, pointer, handle, wintypes.UINT, wintypes.UINT)
    dispatch = function(user32, "DispatchMessageW", ctypes.c_ssize_t, pointer)
    update = function(user32, "UpdateLayeredWindow", wintypes.BOOL, handle, handle, pointer, pointer, handle,
                      pointer, wintypes.DWORD, pointer, wintypes.DWORD)
    memory_dc = function(gdi32, "CreateCompatibleDC", handle, handle)
    section = function(gdi32, "CreateDIBSection", handle, handle, pointer, wintypes.UINT, pointer, handle,
                       wintypes.DWORD)
    select = function(gdi32, "SelectObject", handle, handle, handle)

    # The screen the window of the editor opens on: the one it was closed on (app/routes/fenetre.py,
    # whose pixels are those of a process aware of the scale of the main screen), the main one when
    # that screen is gone; never opened yet, the one of the mouse, as Windows Forms centres it.
    aware(-2)  # DPI_AWARENESS_CONTEXT_SYSTEM_AWARE
    kept = _kept_place()
    if kept:
        screen = from_rect(byref(wintypes.RECT(*kept)), 1)  # MONITOR_DEFAULTTOPRIMARY
    else:
        mouse = wintypes.POINT()
        user32.GetCursorPos(byref(mouse))
        screen = from_point(mouse, 1)
    aware(-4)  # PER_MONITOR_AWARE_V2, this thread only: true pixels from here on
    info = Monitor(ctypes.sizeof(Monitor))
    if not monitor_info(screen, byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    dpi = wintypes.UINT(96)
    monitor_dpi(screen, 0, byref(dpi), byref(wintypes.UINT()))
    work = info.work
    room = min((work.right - work.left) / WIDTH, (work.bottom - work.top) / HEIGHT)
    animated = wintypes.BOOL(True)
    setting(0x1042, 0, byref(animated), 0)  # SPI_GETCLIENTAREAANIMATION

    window = dc = bitmap = None
    painter = Painter(min(dpi.value / 96, 0.95 * room), __version__)
    try:
        width, height = painter.width, painter.height
        bits = ctypes.c_void_p()
        header = Header(ctypes.sizeof(Header), width, -height, 1, 32)  # its first row at the top
        dc = memory_dc(None)
        bitmap = section(dc, byref(header), 0, byref(bits), None, 0)
        if not bitmap:
            raise ctypes.WinError(ctypes.get_last_error())
        select(dc, bitmap)
        # the window has no work of its own: every message goes to the default procedure
        instance = function(kernel32, "GetModuleHandleW", handle, wintypes.LPCWSTR)(None)
        register(byref(WindowClass(0, ctypes.cast(user32.DefWindowProcW, ctypes.c_void_p), 0, 0, instance, None,
                                   None, None, None, "PurePDF.Demarrage")))  # refused when there already
        left = work.left + (work.right - work.left - width) // 2
        top = work.top + (work.bottom - work.top - height) // 2
        # WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST, WS_POPUP
        window = create(0x80000 | 0x80 | 0x08000000 | 0x8, "PurePDF.Demarrage", None, 0x80000000,
                        left, top, width, height, None, None, instance, None)
        if not window:
            raise ctypes.WinError(ctypes.get_last_error())

        start = time.monotonic()
        shown = wanted = drawn = STEPS["start"][0]  # the bar: where its slide starts, ends, and is
        since_step = start

        def paint() -> bool:
            """One frame; True while something still moves."""
            nonlocal shown, wanted, drawn, since_step
            now = time.monotonic()
            goal, status = STEPS[splash.at]
            if goal != wanted:
                shown, wanted, since_step = drawn, goal, now  # a slide cut short goes on from there
            part = 1.0 if not animated else min(1.0, (now - since_step) / SLIDE)
            drawn = shown + (wanted - shown) * (1 - (1 - part) ** 3)
            age = now - start if animated else 60.0
            painter.draw(bits, drawn, status, age)
            opacity = round(255 * min(1.0, 0.1 + age / FADE))
            size, origin = wintypes.SIZE(width, height), wintypes.POINT(0, 0)
            if not update(window, None, None, byref(size), dc, byref(origin), 0,
                          byref(Blend(0, 0, opacity, 1)), 2):  # ULW_ALPHA
                raise ctypes.WinError(ctypes.get_last_error())
            return part < 1 or age < max(FADE, RISE, SWEEP)

        paint()
        if not splash._take(window):
            return  # closed before it could show
        # above the others, shown without activation: the keyboard stays where it is
        place(window, -1, 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | _SHOW)  # SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE
        timer(window, 2, int(LONGEST * 1000), None)
        timer(window, 1, 15, None)  # even with nothing moving: a step may have come before _take
        message = wintypes.MSG()
        while get_message(byref(message), None, 0, 0) > 0:
            if message.message == _CLOSE or (message.message == 0x113 and message.wParam == 2):
                break
            if message.message == _STEP or (message.message == 0x113 and message.wParam == 1):  # WM_TIMER
                if paint():
                    timer(window, 1, 15, None)
                else:
                    no_timer(window, 1)
                continue
            dispatch(byref(message))
    finally:
        splash._take(None)
        if window:
            destroy(window)
        painter.close()
        if dc:
            function(gdi32, "DeleteDC", wintypes.BOOL, handle)(dc)
        if bitmap:
            function(gdi32, "DeleteObject", wintypes.BOOL, handle)(bitmap)


_CLOSE, _STEP = 0x10, 0x8001  # WM_CLOSE, WM_APP + 1


class Splash:
    """The start window as ``run`` holds it: ``step`` and ``close``, which never raise nor wait."""

    def __init__(self) -> None:
        self.at = "start"
        self.closed = False
        self._window = None
        self._lock = threading.Lock()

    def open(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="start-window").start()

    def _run(self) -> None:
        try:
            _live(self)
        except Exception:  # noqa: BLE001 - the editor opens without its start window
            logging.getLogger(__name__).exception("the start window could not be shown")

    def _take(self, window) -> bool:
        """The window in place, given by its thread; False when it was closed meanwhile."""
        with self._lock:
            self._window = window
            return not self.closed

    def _post(self, message: int) -> None:
        with self._lock:  # the window is not destroyed while a message is sent to it
            if self._window:
                ctypes.windll.user32.PostMessageW(ctypes.c_void_p(self._window), message, None, None)

    def step(self, name: str) -> None:
        """``run`` reached the milestone ``name`` of STEPS."""
        self.at = name
        self._post(_STEP)

    def close(self) -> None:
        """Take the window away; again and again does nothing more."""
        with self._lock:
            self.closed = True
        self._post(_CLOSE)


def wanted(action: tuple | None) -> bool:
    """Whether this launch shows the start window: on Windows, for the editor itself, never for a
    command of the menus of the Explorer."""
    if sys.platform != "win32" or action is not None or sys.argv[1:2] in ([menu] for menu in _MENUS):
        return False
    return os.environ.get("EDITOR_SPLASH") != "0"


def show(action: tuple | None = None) -> Splash:
    """Start the start window, when this launch wants it, and come back at once."""
    splash = Splash()
    try:
        if wanted(action):
            splash.open()
    except Exception:  # noqa: BLE001 - the editor opens without its start window
        logging.getLogger(__name__).exception("the start window could not be started")
    return splash
