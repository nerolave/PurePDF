"""Desktop window: the page in a pywebview window, the server and the engine in a child process.

Step 31: the window process (« the parent ») runs no PDF code. It launches the child at once,
the same executable in the mode ``--serve 0 --child`` (``serve`` below), which prints the
address of its server (``http://127.0.0.1:<port>/#token=<token>``) once it answers; the window
then shows that address, and reads the rest of both outputs of the child, in one pipe, to their
end (31/B02: a pipe nobody reads freezes its writer). The child is held by a Windows job object that ends it with the
parent, even when the parent is killed (``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE``), and by its
standard input: when the parent closes it (end of the window) or dies, the child gives the
document 10 s to end a save, then ends. ``restart_engine`` kills the child and starts a new one
(« Fermer de force » of the page, a document that does not answer): a computation in Python
cannot be stopped inside its own process. The parent imports neither uvicorn, nor fastapi, nor
PyMuPDF (``app.server``, ``app.engine``): only what the window needs, after the child is
launched, so that the start of the application is not slower.

Native features exposed to the page as ``window.pywebview.api``: open and save
dialogs of Windows, the closing of the window once the page asked (step 19) and the restart of
the engine (step 31), nothing else. pywebview resolves a name sent by the page
attribute by attribute (underscores and dunders included) on the ``js_api``
object, so that object is sealed (``NativeApi``): it answers only the contract
names, with sealed callables, and the window lives in a closure, never on it. A file dropped on the window is opened by its full path
(``pywebviewFullPath``, filled by pywebview for a ``drop`` DOM handler). Closing
the window goes through the page (``Editor.askClose``, step 20): an input in progress
is asked first (the case of « Texte »: Valider, Abandonner, Revenir), then, with unsaved
changes, the question of step 19 (Enregistrer, Ne pas enregistrer, Annuler).

Step 34, tabs: every tab of the page has its own child (``_Tabs``); the page asks the window for
a new one (``open_tab``, the spare child started in advance) and ends the child of a tab it
closed (``close_tab``); ``restart_engine`` restarts only the child named by its token. A later
launch of the same copy (a PDF opened from the Explorer) gives its file to the window in place by
a named pipe (``_Instance``, ``hand_over``) and ends; the window opens it in a new tab.

Debugging port for driving the real window by CDP (tests only): when
``EDITOR_CDP_PORT`` is set and the application is not frozen, WebView2 gets
``--remote-debugging-port=<port>`` (``WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS``),
and ``EDITOR_CDP_USER_DATA``, if given, becomes its user data folder.

Routes of the tests (step 31): outside the frozen executable only, when ``EDITOR_TEST_ROUTES``
names a package, ``serve`` adds its routes to the server (``create_app(route_packages=...)``);
the tests write that package in their own folder. No route of the tests lives in ``app/``.

Step 47, the title: ``follow_title`` reads the tab shown from the host page (``TITLE_SCRIPT``)
and sets the title of the window, composed and cleaned here (``window_title``).

Step 54, the menu of Windows: ``--assembler`` and ``--cherchable`` (app/__main__.py) give the window
an action instead of a path: ``("assemble", [paths])`` or ``("searchable", path)``, handed over by the
same pipe (``{"assemble": [...]}``, ``{"searchable": path}``) or put in the fragment of a first
launch, and done by the page (app/static/assembler.js). The Explorer starts one process per file
chosen: ``gather`` makes the first of them collect the paths of the others by a pipe of its own for
a short while, so that one document is made of them all. The window takes the identity of the
application (``icone_recents.APP_ID``) that its shortcuts and the list of its icon carry.

Step 77, the update: once the window closed normally (the closing allowed, after the question of a
document not saved), ``run`` hands over to ``app.mise_a_jour.install_after_closing``, which starts
the installer checked and downloaded before, only when « Installer à la fermeture » or « Installer
maintenant » asked for it; nothing of it runs while the window opens or before it is gone.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote


def _windows() -> bool:
    """True on Windows. Step 37: the editor runs on macOS too; what only Windows has (the job
    object, CREATE_NO_WINDOW, the handles of msvcrt and kernel32, WinForms) is asked here, at
    each call, so that a test can make ``sys.platform`` that of a Mac."""
    return sys.platform == "win32"

from app import __version__, demarrage

TITLE = f"PurePDF v{__version__}"
LOCALIZATION = {
    "global.quitConfirmation": "Des modifications ne sont pas enregistrées. Fermer quand même ?",
    "global.ok": "OK",
    "global.cancel": "Annuler",
    "global.quit": "Quitter",
    "global.saveFile": "Enregistrer le fichier",
}
_IMAGE_EXTENSIONS = "*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.tif;*.tiff;*.webp"

# Step 47: the title of the window follows the tab shown, « nom (modifié) : PurePDF v<version> ».
# The window asks the host page for the state of its tab shown (TITLE_SCRIPT, the top document
# only: a frame cannot answer it) and composes the text itself, so no page sets a title of its
# own words, and the contract of the native functions stays as it was.
TITLE_NAME_MAX = 120
TITLE_EVERY = 0.3  # seconds between two readings of the state of the tab shown
# Invisible in a title (step 65, 47 B15): controls, every format character (Cf), lone surrogates,
# line and paragraph separators, and the Hangul fillers, letters that draw nothing.
_TITLE_UNSEEN_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Zl", "Zp"))
_TITLE_FILLERS = frozenset("\u115f\u1160\u3164\uffa0")
TITLE_SCRIPT = ("(window.Editor && Editor.tabs && Editor.tabs.title) ? JSON.stringify(Editor.tabs.title()) : "
                "(window.Editor && Editor.state) ? JSON.stringify(Editor.state.doc ? "
                "{name: Editor.state.doc.name, modified: !!Editor.state.doc.modified} : {}) : null")


def _seen(char: str) -> str:
    """``char`` itself, or a space when it draws nothing in a title."""
    if char in _TITLE_FILLERS or unicodedata.category(char) in _TITLE_UNSEEN_CATEGORIES:
        return " "
    return char


def window_title(name=None, modified=False) -> str:
    """The title of the window for a document `name`: control and invisible characters taken
    out, spaces folded, the name bounded; without a name, the title of the application."""
    if not isinstance(name, str):
        return TITLE
    clean = " ".join("".join(map(_seen, name)).split())
    if not clean:
        return TITLE
    if len(clean) > TITLE_NAME_MAX:
        clean = clean[:TITLE_NAME_MAX - 1] + "…"
    return f"{clean}{' (modifié)' if modified is True else ''} : {TITLE}"


def title_of(answer) -> str | None:
    """The title for the answer of TITLE_SCRIPT (JSON text, or None while the page loads)."""
    if isinstance(answer, str):
        try:
            answer = json.loads(answer)
        except ValueError:
            return None
    if not isinstance(answer, dict):
        return None
    return window_title(answer.get("name"), answer.get("modified"))


def follow_title(window, stop, every: float = TITLE_EVERY) -> None:
    """Keep the title of `window` on the tab shown until `stop()` is true (a daemon thread)."""
    shown = TITLE
    while not stop():
        with contextlib.suppress(Exception):
            title = title_of(window.evaluate_js(TITLE_SCRIPT))
            if title and title != shown:
                window.set_title(title)
                shown = title
        time.sleep(every)


def __getattr__(name: str):
    # ``app.window.webview`` and ``app.window.uvicorn`` (tests patch them) are the modules
    # themselves, imported on first use: the window process never imports them before it has
    # launched its child (step 31, the start of the application stays as fast).
    if name in ("webview", "uvicorn"):
        import importlib

        return importlib.import_module(name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def bind_local_socket(port: int = 0) -> socket.socket:
    """The only socket the server listens on: 127.0.0.1, on ``port`` or a free one.

    Handed to uvicorn already bound (no race on the port); serve() uses it.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if os.name == "nt"
                    else socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    return sock


def start_server(app, sock: socket.socket, timeout: float = 20.0) -> tuple:
    """Run uvicorn in a daemon thread and wait until the port answers: (server, thread)."""
    import uvicorn

    server = uvicorn.Server(uvicorn.Config(app, log_config=None, log_level="warning",
                                           lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    port = sock.getsockname()[1]
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.started:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return server, thread
            except OSError:
                pass
        if not thread.is_alive():
            break
        time.sleep(0.005)
    server.should_exit = True
    raise RuntimeError(f"the local server did not start on port {port}")


def _file_types(accept: str | None) -> tuple[str, ...]:
    """Windows dialog filters from an HTML ``accept`` value (".pdf,image/*")."""
    patterns = []
    for item in (accept or "").split(","):
        item = item.strip().lower()
        if item == "image/*":
            patterns.append(_IMAGE_EXTENSIONS)
        elif item == "application/pdf":
            patterns.append("*.pdf")
        elif item.startswith(".") and item[1:].isalnum():
            patterns.append("*" + item)
    types = []
    if patterns:
        types.append(f"Fichiers acceptés ({';'.join(patterns)})")
    types.append("Tous les fichiers (*.*)")
    return tuple(types)


_SAVE_TYPES = {
    ".pdf": "Fichiers PDF (*.pdf)",
    ".png": "Images PNG (*.png)",
    ".docx": "Documents Word (*.docx)",
    ".json": "Fichiers JSON (*.json)",   # the data of a form (formjson.js, step 63)
    ".xlsx": "Classeurs Excel (*.xlsx)",
    ".csv": "Fichiers CSV (*.csv)",
}


def _save_types(suggested: str | None) -> tuple[str, ...]:
    """Save dialog filters matching the extension of the suggested name (PDF by default)."""
    name = (suggested or "document.pdf").lower()
    ext = name[name.rfind("."):] if "." in name else ".pdf"
    label = _SAVE_TYPES.get(ext)
    return (label,) if label else ("Tous les fichiers (*.*)",)


class _Sealed:
    """A callable with no readable attribute (no ``__globals__``, ``__self__``...)."""

    __slots__ = ("_fn",)

    def __init__(self, fn) -> None:
        object.__setattr__(self, "_fn", fn)

    def __call__(self, *args):
        return object.__getattribute__(self, "_fn")(*args)

    def __getattribute__(self, name):
        raise AttributeError(name)


class NativeApi:
    """The ``js_api`` of the window: only the contract names, each a sealed callable.

    Every other attribute read fails, so the dotted names that pywebview follows
    from a page call reach nothing else. ``dir()`` is empty: the page stubs come
    from ``window.expose`` of the same functions, called by exact name only.
    """

    __slots__ = ("_calls",)

    def __init__(self, **functions) -> None:
        object.__setattr__(self, "_calls", {n: _Sealed(f) for n, f in functions.items()})

    def __getattribute__(self, name):
        calls = object.__getattribute__(self, "_calls")
        if name in calls:
            return calls[name]
        raise AttributeError(name)

    def __setattr__(self, name, value):
        raise AttributeError(name)

    def __dir__(self):
        return []


def _native_functions(get_window, closing: dict | None = None) -> tuple:
    """The contract functions of the page that act on the window; ``get_window()`` gives it.

    ``closing`` (step 19) is the state shared with the ``closing`` handler of ``run``:
    ``close_window`` sets ``allowed`` and closes the window for good, once the page has
    asked its question (Enregistrer, Ne pas enregistrer, Annuler) and the answer wants it.
    ``run`` adds ``restart_engine`` (step 31), which acts on the child, not on the window."""
    closing = closing if closing is not None else {}

    def pick_files(accept: str | None = None, multiple: bool = False):
        import webview

        result = get_window().create_file_dialog(webview.FileDialog.OPEN,
                                                 allow_multiple=bool(multiple),
                                                 file_types=_file_types(accept))
        if not result:
            return None
        return list(result) if multiple else result[0]

    def pick_save_path(suggested: str | None = None):
        import webview

        result = get_window().create_file_dialog(webview.FileDialog.SAVE,
                                                 save_filename=suggested or "document.pdf",
                                                 file_types=_save_types(suggested))
        if not result:
            return None
        return result if isinstance(result, str) else result[0]

    def close_window():
        closing["allowed"] = True
        get_window().destroy()
        return True

    return pick_files, pick_save_path, close_window



def _is_full_screen(window) -> bool:
    return bool(getattr(getattr(window, "native", None), "is_fullscreen", False))


def _geometry(form) -> dict:
    """The place, the size and the state of the form, as ``fenetre.write_window`` takes them."""
    if getattr(form, "is_fullscreen", False):
        location, size, state = form.old_location, form.old_size, "plein_ecran"
        x, y, width, height = location.X, location.Y, size.Width, size.Height
    else:
        shown = str(form.WindowState)
        bounds = form.Bounds if shown == "Normal" else form.RestoreBounds
        state = "agrandie" if shown == "Maximized" else "normale"
        x, y, width, height = bounds.X, bounds.Y, bounds.Width, bounds.Height
    return {"x": int(x), "y": int(y), "largeur": int(width), "hauteur": int(height), "etat": state}


def keep_window(window, before_presentation: dict | None = None) -> None:
    """Step 67: the place, the size and the state of the window, kept for the next launch.

    Read on the form of Windows Forms (``window.native``), in the pixels of the screen: the
    normal bounds of a window maximized (``RestoreBounds``) or full screen (the bounds pywebview
    kept before it), so that the next launch maximizes over the right screen and restores to the
    right size. ``before_presentation`` is the window as it was when « Présentation » put it full
    screen: closed during the mode, it is that window that opens again, not a full screen.
    Never raises: a window that cannot be read is not kept."""
    form = getattr(window, "native", None)
    if form is None:
        return
    try:
        from app.routes import fenetre

        lent = before_presentation if _is_full_screen(window) else None
        fenetre.write_window(lent or _geometry(form))
    except Exception:  # noqa: BLE001 - a window not kept never stops its closing
        logging.getLogger(__name__).exception("the window could not be kept")


def restore_window(window) -> bool:
    """Step 67: before the window shows, the place, size and state kept at the last closing.

    A place on no screen plugged now goes to the centre of the primary screen
    (``fenetre.place``). Returns True when the window must go full screen once shown."""
    form = getattr(window, "native", None)
    if form is None:
        return False
    try:
        from app.routes import fenetre

        kept = fenetre.read_window()
        if kept is None:
            return False
        from System.Drawing import Point, Size
        from System.Windows.Forms import FormStartPosition, FormWindowState, Screen

        def area(screen):
            a = screen.WorkingArea
            return (a.X, a.Y, a.Width, a.Height)

        x, y, width, height = fenetre.place(kept, [area(s) for s in Screen.AllScreens],
                                            area(Screen.PrimaryScreen))
        form.StartPosition = FormStartPosition.Manual
        form.Location = Point(x, y)
        form.Size = Size(max(width, form.MinimumSize.Width), max(height, form.MinimumSize.Height))
        if kept["etat"] == "agrandie":
            form.WindowState = FormWindowState.Maximized
        return kept["etat"] == "plein_ecran"
    except Exception:  # noqa: BLE001 - a window not restored still opens, at its default place
        logging.getLogger(__name__).exception("the window kept could not be restored")
        return False


def _cdp_settings() -> str | None:
    """Set up the WebView2 debugging port when asked and not frozen; return the data folder."""
    port = os.environ.get("EDITOR_CDP_PORT")
    if not port or getattr(sys, "frozen", False) or not port.isdigit():
        return None
    import webview

    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = f"--remote-debugging-port={port}"
    webview.settings["REMOTE_DEBUGGING_PORT"] = int(port)
    folder = os.environ.get("EDITOR_CDP_USER_DATA")
    if folder:
        os.environ["WEBVIEW2_USER_DATA_FOLDER"] = folder
    return folder


BUSY_WAIT = 0.5  # seconds the closing of the window waits for the answer of the child
PIPE_LOOK = 0.1  # seconds between two looks of the engine at the pipe of the window
RELEASE_WAIT = 10.0  # seconds a save in progress gets to end before the child ends
STARTUP_WAIT = 20.0  # seconds the window waits for the address of a new child
# seconds the window waits for its child to end, once its input is closed: the RELEASE_WAIT of
# the child, plus one second for the end of the process itself; then the child is killed
END_WAIT = RELEASE_WAIT + 1.0


def modified_or_busy(port: int | None, token: str | None, wait: float = BUSY_WAIT) -> bool:
    """Whether the document of the child at ``port`` has unsaved changes, asked by
    ``GET /api/document`` within ``wait`` seconds: a long computation holds the document (36 s
    for a form of 1 776 fields, 2026-11-24), and the closing of the window must not wait for it.
    A child that does not answer in time, refuses or is dead counts as modified, so the page asks
    before closing. Straight to 127.0.0.1 (http.client: no proxy of the environment)."""
    import http.client

    if not port or not token:
        return True
    conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=wait)
    try:
        conn.request("GET", "/api/document", headers={"X-Editor-Token": token,
                                                      "Host": f"127.0.0.1:{port}"})
        reply = conn.getresponse()
        if reply.status != 200:
            return True
        info = json.loads(reply.read())
    except (OSError, ValueError, http.client.HTTPException):
        return True
    finally:
        conn.close()
    return bool(info.get("open") and info.get("modified"))


def release_document(wait: float = RELEASE_WAIT) -> bool:
    """Close the document at the end of the child if its lock comes within ``wait`` seconds;
    False when a computation still holds it (the child then ends anyway). The wait lets
    an ordinary save end (written to a temporary file then moved, so an end of the process
    never harms the file saved); « Word » converts in memory, nothing of it is left behind."""
    from app.engine import document

    if not document._lock.acquire(timeout=wait):
        return False
    try:
        document.close()
    finally:
        document._lock.release()
    return True


def _test_route_packages() -> tuple[str, ...]:
    """The package of routes of the tests named by ``EDITOR_TEST_ROUTES``, never when frozen."""
    name = os.environ.get("EDITOR_TEST_ROUTES", "").strip()
    if not name or getattr(sys, "frozen", False):
        return ()
    return (name,)


def _std_fd(index: int) -> int | None:
    """The descriptor of the standard input (0) or output (1) the parent gave this process.

    A frozen executable without console may have no ``sys.stdin`` or ``sys.stdout`` (or the
    stand-in of ``__main__``) while the parent gave it pipes: they are then reached by their
    Windows handles."""
    stream = (sys.stdin, sys.stdout)[index]
    with contextlib.suppress(AttributeError, OSError, ValueError):
        if stream is not None and stream.fileno() == index:
            return index
    if not _windows():
        return None
    import ctypes
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetStdHandle.restype = ctypes.c_void_p
    handle = kernel32.GetStdHandle(-10 - index)  # STD_INPUT_HANDLE, STD_OUTPUT_HANDLE
    if not handle or handle == ctypes.c_void_p(-1).value:
        return None
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY if index == 0 else os.O_WRONLY)
    except OSError:
        return None


def _pipe_quiet(fd: int) -> bool:
    """On Windows, wait until the pipe ``fd`` holds something to read or is closed, without a read
    pending meanwhile; then False, and the read that follows returns at once.

    A read pending on the standard input holds every other use of it, and the C runtime of a
    library looks at that input when it loads: numpy never finished to load in the engine of the
    window, which answered nothing more (2026-12-23, « Fiche de révision » in the real window)."""
    if not _windows():
        return False
    import ctypes
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.PeekNamedPipe.argtypes = [ctypes.c_void_p] * 6
    handle = msvcrt.get_osfhandle(fd)
    held = ctypes.c_uint32()
    while kernel32.PeekNamedPipe(handle, None, 0, None, ctypes.byref(held), None) and not held.value:
        time.sleep(PIPE_LOOK)
    return False  # something to read, the end, or no pipe at all: os.read says which


def _end_with_parent(fd: int) -> None:
    """In the child: once the parent closes the standard input (end of the window) or dies,
    give a save in progress RELEASE_WAIT seconds, then end the process, whether a computation
    still holds the document or not (Python cannot stop it otherwise)."""
    try:
        while _pipe_quiet(fd) or os.read(fd, 4096):
            pass
    except OSError:
        pass
    release_document(RELEASE_WAIT)
    os._exit(0)


def serve(port: int = 0, child: bool = False) -> None:
    """Run the server alone on 127.0.0.1 (no window) and print the address with its token.

    The line is printed once the server answers (01/B29): a connection made as soon as it is
    read reaches this server, never another process on the port. ``child`` (``--child``, the
    child of the window, step 31): the line goes to the standard output given by the window,
    and the end of the standard input ends the process (``_end_with_parent``).
    """
    from app.server import create_app

    token = secrets.token_urlsafe(32)
    sock = bind_local_socket(port)
    port = sock.getsockname()[1]
    server, thread = start_server(create_app(token=token, port=port,
                                             route_packages=_test_route_packages()), sock)
    line = f"http://127.0.0.1:{port}/#token={token}"
    if child:
        out = _std_fd(1)
        if out is None:
            raise RuntimeError("the engine process has no standard output to give its address")
        os.write(out, (line + "\n").encode("ascii"))
        given = _std_fd(0)
        if given is not None:
            threading.Thread(target=_end_with_parent, args=(given,), daemon=True).start()
    else:
        print(line, flush=True)
    try:
        while thread.is_alive():
            thread.join(timeout=0.5)
    finally:
        server.should_exit = True
        thread.join(timeout=5)


class _Job:
    """A Windows job object that ends its processes when its last handle closes
    (``JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE``): the window holds the only handle its whole life,
    so the child dies with it, even killed by the task manager. Nothing outside Windows."""

    def __init__(self) -> None:
        self.handle = None
        if not _windows():
            return
        import ctypes
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                        ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD),
                        ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t),
                        ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t),
                        ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BasicLimits),
                        ("IoInfo", ctypes.c_uint64 * 6),
                        ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                wintypes.DWORD)
        k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        k32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        self._k32 = k32
        handle = k32.CreateJobObjectW(None, None)
        if not handle:
            return
        limits = ExtendedLimits()
        limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k32.SetInformationJobObject(handle, 9,  # JobObjectExtendedLimitInformation
                                           ctypes.byref(limits), ctypes.sizeof(limits)):
            k32.CloseHandle(handle)
            return
        self.handle = handle

    def adopt(self, proc: subprocess.Popen) -> bool:
        """Put ``proc``, started suspended, in the job, then let it run: a process it starts
        (the launcher python.exe of a venv starts the real one) is in the job from its start."""
        adopted = bool(self.handle) and bool(
            self._k32.AssignProcessToJobObject(self.handle, int(proc._handle)))
        if _windows():
            import ctypes

            ctypes.WinDLL("ntdll").NtResumeProcess(ctypes.c_void_p(int(proc._handle)))
        return adopted

    def terminate(self) -> None:
        """End every process of the job (the child and the processes it started)."""
        if self.handle:
            self._k32.TerminateJobObject(self.handle, 1)

    def close(self) -> None:
        if self.handle:
            self._k32.CloseHandle(self.handle)
            self.handle = None


# (name in sys.flags, option of the command line) of the isolation a child of the window keeps
_ISOLATION = (("isolated", "-I"), ("ignore_environment", "-E"), ("no_user_site", "-s"),
              ("safe_path", "-P"))
# the start of a child outside the frozen executable: the folder given first (this copy of the
# package) goes first on the path, then the entry point runs with the rest of the arguments
_CHILD_START = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
                "from app.__main__ import main; main()")


def _isolation_options(flags) -> list[str]:
    """The options of the command line that give a child the isolation of ``flags``."""
    return [option for name, option in _ISOLATION if getattr(flags, name, 0)]


_ADDRESS = re.compile(r"^http://127\.0\.0\.1:(\d+)/#token=([A-Za-z0-9_-]+)$")
_SAID_KEPT = 400  # characters of what a child wrote before its address, kept for the error


def _read_output(proc: subprocess.Popen, done: threading.Event, holder: dict) -> None:
    """Read the output pipe of the child to its end, in a thread of the window that nothing
    waits for: the address line goes to ``holder["line"]`` (``done`` is set), what came before
    it to ``holder["said"]``; everything after the address is read and dropped, never echoed
    (a console of the window can block its writer, and the address carries the token)."""
    said = ""
    try:
        for raw in iter(lambda: proc.stdout.readline(8192), b""):
            if done.is_set():
                continue
            line = raw.decode("ascii", "replace").strip()
            if _ADDRESS.match(line):
                holder["line"] = line
                done.set()
            elif line:
                said = (said + " | " + line if said else line)[-_SAID_KEPT:]
                holder["said"] = said
    except (OSError, ValueError):
        pass
    finally:
        done.set()
        with contextlib.suppress(OSError):
            proc.stdout.close()


class _Group:
    """Outside Windows (step 37, macOS), the hold ``_Job`` gives on Windows: the child is started
    as the leader of a process group of its own (``start_new_session``), so ``terminate`` ends it
    and every process it started, by ``os.killpg``. The end of the window reaches the child, on
    every system, through its standard input (``_end_with_parent``, step 31): when the window
    closes it or dies, even killed, the child gives a save RELEASE_WAIT seconds, then ends."""

    def __init__(self) -> None:
        self.group: int | None = None

    def adopt(self, proc: subprocess.Popen) -> bool:
        self.group = proc.pid  # the leader of a new session: its group has its number
        return True

    def terminate(self) -> None:
        if self.group:
            with contextlib.suppress(OSError):  # the group ended already
                os.killpg(self.group, getattr(signal, "SIGKILL", 9))

    def close(self) -> None:
        self.group = None


def _temporaries_held(proc: subprocess.Popen) -> tuple[list[str], list]:
    """The temporaries of a save (``.~*.tmp``, never a ``.~old-*.tmp`` that keeps the former
    content of a file) that the child ``proc`` or one of its own children holds open: a kill
    leaves them half written next to the document (31/B04). Read before the kill, with the
    processes that hold them; never raises."""
    try:
        import psutil

        root = psutil.Process(proc.pid)
        members = [root, *root.children(recursive=True)]
    except Exception:  # noqa: BLE001 - no psutil, or the child already gone: nothing to read
        return [], []
    held = set()
    for member in members:
        try:
            files = member.open_files()
        except Exception:  # noqa: BLE001 - a member ended or refused: the others are still read
            continue
        for f in files:
            name = os.path.basename(f.path)
            if name.startswith(".~") and not name.startswith(".~old-") and name.endswith(".tmp"):
                held.add(f.path)
    return sorted(held), members


def _remove_temporaries(paths: list[str], members: list) -> None:
    """Remove the regular files ``paths`` once every process of ``members`` ended (a killed
    process lets go of its files only then); a refusal of the system leaves one."""
    if not paths:
        return
    with contextlib.suppress(Exception):
        import psutil

        psutil.wait_procs(members, timeout=5)
    for path in paths:
        with contextlib.suppress(OSError):
            if os.path.isfile(path) and not os.path.islink(path):
                os.remove(path)


class _Engine:
    """The child process of the server and the engine, and its address (step 31).

    ``current`` is the (port, token) of the child in place, read without the lock by the
    closing of the window; ``restart`` replaces the child under the lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._job = _Job() if _windows() else _Group()
        self.proc: subprocess.Popen | None = None
        self.current: tuple[int | None, str | None] = (None, None)
        self._first: tuple[threading.Event, dict] | None = None

    @staticmethod
    def _command(flags=None) -> list[str]:
        if getattr(sys, "frozen", False):
            return [sys.executable, "--serve", "0", "--child"]
        # The child keeps the isolation of the window (31/B03): the shortcut « PurePDF
        # (Python) » starts ``pythonw.exe -E -s -m app``, which keeps PYTHONHOME, PYTHONPATH and
        # the user site-packages of the PC away; the child gets the same options from sys.flags,
        # read from the process itself, never from a variable of the environment. -P always, and
        # this copy of the package put first on the path by the child itself (_CHILD_START):
        # the child imports the same app as the window, whatever the current folder holds,
        # PYTHONPATH ignored under -E or not.
        options = _isolation_options(sys.flags if flags is None else flags)
        if "-P" not in options:
            options.append("-P")
        here = str(Path(__file__).resolve().parents[1])
        return [sys.executable, *options, "-c", _CHILD_START, here, "--serve", "0", "--child"]

    def launch(self) -> None:
        """Start a child; its address is read by ``wait_ready``."""
        env = None  # the environment of the window, which the options of _command filter alike
        flags = 0
        system = {}
        if _windows():
            flags = subprocess.CREATE_NO_WINDOW | 0x4  # CREATE_SUSPENDED until it is in the job
        else:
            system["start_new_session"] = True  # a process group of its own (_Group)
        # Both outputs of the child go to one pipe, read to its end by _read_output: PyMuPDF
        # writes a message for every error of a damaged PDF (to sys.stdout, or to the descriptors
        # from C), and a pipe nobody reads blocks its writer once full, inside the lock of the
        # document (31/B02). The pipe, not the streams of the child, is what is read, so no
        # writer of the child can fill it, whatever runs it (python, pythonw, frozen executable).
        proc = subprocess.Popen(self._command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=env, creationflags=flags, **system)
        self._job.adopt(proc)
        self.proc = proc
        self.current = (None, None)
        done, holder = threading.Event(), {}
        threading.Thread(target=_read_output, args=(proc, done, holder), daemon=True).start()
        self._first = (done, holder)

    def wait_ready(self, timeout: float = STARTUP_WAIT) -> None:
        """Wait for the address of the child launched; a child that ends or stays silent is
        killed and the error says so, with the last of what it wrote."""
        done, holder = self._first
        if not done.wait(timeout):
            self._kill()
            raise RuntimeError(f"the engine process gave no address within {timeout:g} s")
        found = _ADDRESS.match(holder.get("line", ""))
        if not found:
            self._kill()
            raise RuntimeError("the engine process ended before giving its address"
                               f" (exit code {self.proc.poll()}, said {holder.get('said', '')!r})")
        self.current = (int(found.group(1)), found.group(2))

    def address(self, forced: bool = False) -> str:
        port, token = self.current
        return f"http://127.0.0.1:{port}/#token={token}" + ("&forced=1" if forced else "")

    def restart(self, seen_token: str | None = None) -> str:
        """Kill the child, start a new one and return its address for the page
        (``forced=1``: the page says the document was closed by force). A page that names a
        token which is no longer the current one asks for a child already replaced (a second
        click while the first restart ran): the current address, no second child."""
        with self._lock:
            alive = self.proc is not None and self.proc.poll() is None
            if seen_token and alive and self.current[1] and seen_token != self.current[1]:
                return self.address(forced=True)
            self._kill()
            self.launch()
            self.wait_ready()
            return self.address(forced=True)

    def _kill(self) -> None:
        proc = self.proc
        if proc is None:
            return
        with contextlib.suppress(OSError):
            proc.stdin.close()
        # 31/B04: the temporary of a save cut by the kill is removed once the child let go of it
        held = _temporaries_held(proc) if proc.poll() is None else ([], [])
        self._job.terminate()
        with contextlib.suppress(OSError):
            proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(5)
        _remove_temporaries(*held)
        # the output pipe ends with the child; _read_output closes it then
        self.current = (None, None)

    def stop(self, wait: float = END_WAIT) -> None:
        """End of the window: close the input of the child, give it ``wait`` seconds to end
        a save in progress, then kill it; no process is left."""
        with self._lock:
            proc = self.proc
            if proc is not None:
                with contextlib.suppress(OSError):
                    proc.stdin.close()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    proc.wait(wait)
                self._kill()
            self._job.close()

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None


SPARE_DELAY = 2.0  # seconds after the first page is shown before the spare child is started


class _Tabs:
    """The children of the window, one per tab of the page (step 34), and a spare one.

    Each tab has its own child (its own port and token): a document that does not answer holds
    only its tab, and « Fermer de force » restarts only its child. ``first`` is the child of the
    page the window shows (the first tab); ``open`` gives a new tab the spare child, started in
    advance (``prepare``) so that a new tab shows its first page within a second, then starts the
    next spare. A page names its child by its token (``find``): the tokens of a child restarted
    stay known, so a second click of the page that saw the old one gets the current address."""

    def __init__(self, first: _Engine, make=_Engine) -> None:
        self._lock = threading.Lock()
        self._make = make
        self.engines: list[_Engine] = [first]
        self._known: dict[str, _Engine] = {}
        self._spare: _Engine | None = None
        self._ending: list[threading.Thread] = []
        self._closed = False
        self.learn(first)

    def learn(self, engine: _Engine) -> None:
        token = engine.current[1]
        if token:
            with self._lock:
                self._known[token] = engine

    def find(self, token: str | None) -> _Engine | None:
        """The child named by ``token``; no token at all (the page of step 31) names the first
        one; any other value (empty, not a text) names none (B04)."""
        with self._lock:
            if token is None:
                return self.engines[0] if self.engines else None
            if not isinstance(token, str) or not token:
                return None
            engine = self._known.get(token)
            return engine if engine in self.engines else None

    def prepare(self) -> None:
        """Start the spare child, unless there is one already or the window is ending."""
        with self._lock:
            if self._closed or self._spare is not None:
                return
            spare = self._make()
            spare.launch()
            self._spare = spare

    def open(self) -> str:
        """A child for a new tab (the spare one when it is there), and its address."""
        with self._lock:
            if self._closed:
                raise RuntimeError("the window is closing")
            engine, self._spare = self._spare, None
        if engine is not None:
            try:
                engine.wait_ready()
            except RuntimeError:
                engine = None
            if engine is not None and not engine.alive():
                engine.stop(0)
                engine = None
        if engine is None:
            engine = self._make()
            engine.launch()
            engine.wait_ready()
        with self._lock:
            closed = self._closed
            if not closed:
                self.engines.append(engine)
        if closed:
            engine.stop(0)
            raise RuntimeError("the window is closing")
        self.learn(engine)
        threading.Thread(target=self.prepare, daemon=True).start()
        return engine.address()

    def close(self, token: str | None) -> bool:
        """End the child of a tab closed by the page (its document closed first by the page)."""
        with self._lock:
            engine = self._known.get(token or "")
            if engine is None or engine not in self.engines or engine.current[1] != token:
                return False
            self.engines.remove(engine)
            for known in [t for t, e in self._known.items() if e is engine]:
                del self._known[known]
            ending = threading.Thread(target=engine.stop, daemon=True)
            self._ending.append(ending)
        ending.start()
        return True

    def restart(self, token: str | None) -> str:
        engine = self.find(token)
        if engine is None:
            raise RuntimeError("no child of the window has this token")
        address = engine.restart(token)
        self.learn(engine)
        return address

    def current(self) -> list[tuple[int | None, str | None]]:
        with self._lock:
            return [e.current for e in self.engines]

    def any_modified(self, wait: float = BUSY_WAIT) -> bool:
        """Whether one document of the tabs has unsaved changes (or does not answer), each child
        asked at the same time within ``wait`` seconds."""
        answers: list[bool] = []
        askers = [threading.Thread(target=lambda c=c: answers.append(modified_or_busy(*c, wait=wait)),
                                   daemon=True) for c in self.current()]
        for asker in askers:
            asker.start()
        for asker in askers:
            asker.join(wait + 1.0)
        return len(answers) < len(askers) or any(answers)

    def stop(self) -> None:
        """End of the window: every child ends at the same time (each as ``_Engine.stop``)."""
        with self._lock:
            self._closed = True
            engines = list(self.engines) + ([self._spare] if self._spare else [])
            self._spare = None
            ending = list(self._ending)
        stoppers = [threading.Thread(target=e.stop, daemon=True) for e in engines]
        for thread in stoppers:
            thread.start()
        for thread in stoppers + ending:
            thread.join(END_WAIT + 5.0)


# ---- step 34: one window, a PDF opened from the Explorer goes to it ----------------------
_HAND_OVER_MAX = 65536  # bytes of one message of a new launch to the window in place


def instance_address() -> str:
    """The named pipe of the window of this copy of the editor, for this user.

    One per executable (or copy of the package) and WebView2 data folder: the installed editor,
    a copy under test and the windows of tests that run at the same time are apart."""
    import hashlib

    parts = [os.path.normcase(os.path.abspath(sys.executable)),
             "" if getattr(sys, "frozen", False) else str(Path(__file__).resolve().parents[1]),
             os.environ.get("EDITOR_CDP_USER_DATA", ""),
             os.environ.get("WEBVIEW2_USER_DATA_FOLDER", ""),
             os.environ.get("USERNAME", "")]
    digest = hashlib.sha256("|".join(parts).encode("utf-8", "replace")).hexdigest()[:24]
    return r"\\.\pipe\EditeurPDF-" + digest


# Step 97 (34/B03, 54/B07): the name of the pipe can be worked out by anyone, so its rights and its
# owner are what counts. The one who creates it lets in its own account only, from this PC only;
# the one who connects gives its paths only to a pipe its own account created. Another account that
# took the name first gets nothing, and the launch opens its own window.
_PIPE_REJECT_REMOTE_CLIENTS = 0x8
_SQOS_IDENTIFICATION = 0x00100000 | 0x00010000  # the server may read who connects, never act as it


def _security_api():
    import ctypes
    from ctypes import wintypes as w

    advapi, kernel = (ctypes.WinDLL(name, use_last_error=True) for name in ("advapi32", "kernel32"))
    pointer = ctypes.POINTER(ctypes.c_void_p)
    kernel.GetCurrentProcess.restype = w.HANDLE
    kernel.CloseHandle.argtypes = [w.HANDLE]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    kernel.CreateNamedPipeW.argtypes = [w.LPCWSTR] + [w.DWORD] * 6 + [ctypes.c_void_p]
    kernel.CreateNamedPipeW.restype = w.HANDLE
    advapi.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    advapi.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD,
                                           ctypes.POINTER(w.DWORD)]
    advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, pointer]
    advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        w.LPCWSTR, w.DWORD, pointer, ctypes.c_void_p]
    advapi.GetSecurityInfo.argtypes = [w.HANDLE, ctypes.c_int, w.DWORD, pointer, ctypes.c_void_p,
                                       ctypes.c_void_p, ctypes.c_void_p, pointer]
    advapi.GetSecurityInfo.restype = w.DWORD
    return ctypes, advapi, kernel


def _sid_text(sid) -> str:
    ctypes, advapi, kernel = _security_api()
    text = ctypes.c_void_p()
    if not advapi.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.wstring_at(text.value)
    finally:
        kernel.LocalFree(text)


def _own_sid() -> str:
    """The security identifier of the account of this process."""
    ctypes, advapi, kernel = _security_api()
    from ctypes import wintypes as w

    token = w.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0x8, ctypes.byref(token)):  # TOKEN_QUERY
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size = w.DWORD()
        advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))  # TokenUser
        room = ctypes.create_string_buffer(max(size.value, 16))
        if not advapi.GetTokenInformation(token, 1, room, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        return _sid_text(ctypes.c_void_p.from_buffer(room).value)
    finally:
        kernel.CloseHandle(token)


def _pipe_owner(handle: int) -> str:
    """The account that created the pipe ``handle`` leads to; an account cannot name another."""
    ctypes, advapi, kernel = _security_api()
    owner, descriptor = ctypes.c_void_p(), ctypes.c_void_p()
    failed = advapi.GetSecurityInfo(handle, 6, 1, ctypes.byref(owner), None, None, None,
                                    ctypes.byref(descriptor))  # the owner of a kernel object
    if failed:
        raise ctypes.WinError(failed)
    try:
        return _sid_text(owner)
    finally:
        kernel.LocalFree(descriptor)


def _new_pipe(address: str, first: bool) -> int:
    """An instance of the pipe ``address``, for this account and this PC only. OSError when the
    name is taken (``first``), or when Windows refuses these rights: never a pipe without them."""
    ctypes, advapi, kernel = _security_api()
    from ctypes import wintypes as w

    class Attributes(ctypes.Structure):
        _fields_ = [("length", w.DWORD), ("descriptor", ctypes.c_void_p), ("inherit", w.BOOL)]

    sid, descriptor = _own_sid(), ctypes.c_void_p()
    if not advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            f"O:{sid}D:P(A;;GA;;;{sid})", 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        given = Attributes(ctypes.sizeof(Attributes), descriptor, False)
        # both ways, overlapped, the first of its name when asked; whole messages; the sizes and
        # the endless wait are those of multiprocessing
        handle = kernel.CreateNamedPipeW(
            address, 0x3 | 0x40000000 | (0x00080000 if first else 0),
            0x4 | 0x2 | _PIPE_REJECT_REMOTE_CLIENTS, 255, 8192, 8192, 0xFFFFFFFF, ctypes.byref(given))
        if handle in (None, w.HANDLE(-1).value):
            raise ctypes.WinError(ctypes.get_last_error())
        return handle
    finally:
        kernel.LocalFree(descriptor)


def _listen(address: str):
    """The listener of multiprocessing on ``address``, its pipe made by ``_new_pipe``."""
    from multiprocessing import connection

    class Private(connection.PipeListener):
        def _new_handle(self, first=False):
            return _new_pipe(self._address, first)

    listener = connection.Listener.__new__(connection.Listener)
    listener._listener, listener._authkey = Private(address), None
    return listener


def _reach(address: str, wait: float):
    """A connection to the pipe ``address`` of this account; OSError when there is none, when it
    stays busy ``wait`` seconds, or when another account holds the name."""
    import _winapi
    from multiprocessing.connection import PipeConnection

    end = time.monotonic() + wait
    while True:
        try:
            _winapi.WaitNamedPipe(address, 1000)
            handle = _winapi.CreateFile(
                address, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL, _winapi.OPEN_EXISTING,
                _winapi.FILE_FLAG_OVERLAPPED | _SQOS_IDENTIFICATION, _winapi.NULL)
            break
        except OSError as error:
            if (error.winerror not in (_winapi.ERROR_SEM_TIMEOUT, _winapi.ERROR_PIPE_BUSY)
                    or time.monotonic() >= end):
                raise
    try:
        if _pipe_owner(handle) != _own_sid():
            raise PermissionError("another account holds the pipe of the editor")
        _winapi.SetNamedPipeHandleState(handle, _winapi.PIPE_READMODE_MESSAGE, None, None)
    except BaseException:
        _winapi.CloseHandle(handle)
        raise
    return PipeConnection(handle)


def hand_over(address: str, path: str | None, wait: float = 5.0) -> bool:
    """Give ``path`` (or nothing: show the window) to the window in place; False when there is
    none, or when it did not take it within ``wait`` seconds. Bytes only, never pickle."""
    return hand_over_message(address, {"open": os.path.abspath(path) if path else None}, wait)


def _message_of(action) -> dict:
    """The message of the pipe for what a launch gives (step 54): a path, None, or an action."""
    if isinstance(action, tuple):
        kind, value = action
        if kind == "assemble":
            return {"assemble": [os.path.abspath(p) for p in value]}
        return {"searchable": os.path.abspath(value)}
    return {"open": os.path.abspath(action) if action else None}


def hand_over_message(address: str, message: dict, wait: float = 5.0) -> bool:
    """Send ``message`` to the holder of the pipe ``address``; True once it said it took it."""
    if os.name != "nt":
        return False
    try:
        conn = _reach(address, max(wait, 1.0))
    except OSError:
        return False
    try:
        with contextlib.suppress(Exception):
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY: the window comes forward
        conn.send_bytes(json.dumps(message).encode("utf-8"))
        return bool(conn.poll(wait)) and conn.recv_bytes(16) == b"ok"
    except (OSError, EOFError):
        return False
    finally:
        with contextlib.suppress(OSError):
            conn.close()


_NOTHING = object()
ASSEMBLE_MAX_FILES = 100  # files of one « Assembler », as app/engine/assembler.py takes them


def _a_path(value) -> bool:
    return isinstance(value, str) and bool(value) and len(value) <= 32767 and "\0" not in value


def _given(message):
    """What a message of the pipe gives: a path or None (step 34), ``("assemble", [paths])`` or
    ``("searchable", path)`` (step 54); ``_NOTHING`` for anything else, dropped without a trace."""
    if not isinstance(message, dict) or len(message) != 1:
        return _NOTHING
    kind, value = next(iter(message.items()))
    if kind == "open":
        return value if value is None or _a_path(value) else _NOTHING
    if kind == "searchable":
        return ("searchable", value) if _a_path(value) else _NOTHING
    if kind == "assemble":
        if (isinstance(value, list) and 0 < len(value) <= ASSEMBLE_MAX_FILES
                and all(_a_path(p) for p in value)):
            return ("assemble", list(value))
    return _NOTHING


class _Instance:
    """The named pipe on which the window takes the PDF of a later launch (step 34).

    The pipe lets in its own account only, from this PC (``_new_pipe``, step 97); a
    message is read as bytes (a JSON object, at most _HAND_OVER_MAX bytes), never unpickled. What
    comes before the page can open it waits in ``waiting``."""

    _CLOSE_WAIT = 2.0  # seconds close() waits for the thread of the pipe, at most

    def __init__(self, address: str) -> None:
        self.address = address
        self._listener = None
        self._thread = None
        self._lock = threading.Lock()
        self._deliver = None
        self.waiting: list[str | None] = []
        self._closing = False

    def claim(self) -> bool:
        if os.name != "nt":
            return False
        try:
            self._listener = _listen(self.address)
        except OSError:
            return False
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return True

    def deliver_to(self, deliver) -> None:
        with self._lock:
            self._deliver = deliver
            waiting, self.waiting = self.waiting, []
        for path in waiting:
            deliver(path)

    def _serve(self) -> None:
        while True:
            try:
                conn = self._listener.accept()
            except OSError:
                return
            if self._closing:
                with contextlib.suppress(OSError):
                    conn.close()
                return
            threading.Thread(target=self._take, args=(conn,), daemon=True).start()

    def _take(self, conn) -> None:
        try:
            if not conn.poll(5):
                return
            message = json.loads(conn.recv_bytes(_HAND_OVER_MAX).decode("utf-8"))
            path = _given(message)
            if path is _NOTHING:
                return
            with self._lock:
                if self._closing:
                    return
                deliver = self._deliver
                if deliver is None:
                    self.waiting.append(path)
            if deliver is not None:
                deliver(path)
            conn.send_bytes(b"ok")
        except (OSError, EOFError, ValueError, UnicodeDecodeError, AttributeError, RecursionError):
            pass  # anything but {"open": path} is dropped without a trace (B05)
        finally:
            with contextlib.suppress(OSError):
                conn.close()

    def close(self) -> None:
        with self._lock:
            self._closing = True
        if self._listener is None:
            return
        # Wake the accept of _serve and wait for its end BEFORE the listener is closed: accept
        # creates a new instance of the pipe, then queues it, and Listener.close() closes only
        # the queued ones; an instance queued after the close would keep the name taken.
        thread = self._thread

        def wake() -> None:
            # more than once: a wake may connect to the queued instance, not the one accepted;
            # apart, because a connection to a pipe whose instances are all busy may wait long
            while thread.is_alive():
                hand_over(self.address, None, wait=0)
                thread.join(0.05)

        if thread is not None:
            threading.Thread(target=wake, daemon=True).start()
            thread.join(self._CLOSE_WAIT)  # bounded: the close of the window never hangs here
        with contextlib.suppress(OSError):
            self._listener.close()


# ---- step 54: « Assembler » on several files, one process per file ------------------------------
GATHER_QUIET = 1.0   # seconds the first process waits after the last path it got
GATHER_LONGEST = 6.0  # seconds it gathers, at most


def gather_address() -> str:
    """The pipe of the process that gathers the files of one « Assembler », apart from the pipe of
    the window (same copy, same user)."""
    return instance_address() + "-assembler"


def gather(paths: list[str], quiet: float = GATHER_QUIET, longest: float = GATHER_LONGEST) -> list[str] | None:
    """The files of one « Assembler » of the Explorer, all in this process, or None.

    The Explorer may start one process per file chosen, a few milliseconds apart. The first one takes
    the pipe ``gather_address()`` and gathers the paths the others send to it, until ``quiet``
    seconds pass without one (``longest`` at most); it answers them all. Another process gives its
    paths to it and gets None: it has nothing more to do. Without the pipe (not Windows), alone.

    Step 65 (B18): the bound of one message holds for the lot, ``ASSEMBLE_MAX_FILES`` different
    files; past it, one file more is kept (so that ``main`` refuses the lot) and the rest dropped."""
    paths = [os.path.abspath(p) for p in paths]
    if os.name != "nt":
        return paths
    address = gather_address()
    for _ in range(3):
        holder = _Instance(address)
        if holder.claim():
            break
        if hand_over_message(address, {"assemble": paths}, wait=longest + 2.0):
            return None
        time.sleep(0.05)
    else:
        return paths
    lot: list[str] = []
    seen: set[str] = set()
    last = {"at": time.monotonic()}
    lock = threading.Lock()

    def add(more: list[str]) -> None:
        for path in more:
            key = os.path.normcase(os.path.abspath(path))  # as app/__main__.py unique() counts them
            if len(seen) > ASSEMBLE_MAX_FILES:
                return
            if key not in seen:
                seen.add(key)
                lot.append(path)

    add(paths)

    def take(given) -> None:
        if isinstance(given, tuple) and given[0] == "assemble":
            with lock:
                add(given[1])
                last["at"] = time.monotonic()

    holder.deliver_to(take)
    start = time.monotonic()
    try:
        while True:
            now = time.monotonic()
            with lock:
                since = now - last["at"]
            if since >= quiet or now - start >= longest:
                break
            time.sleep(0.05)
    finally:
        holder.close()
    with lock:
        return list(lot)


def say_refusal(text: str) -> None:
    """A command line refused (step 54): the box of Windows when nobody reads the output (the
    executable without console, pythonw), else the error output. Replaced by the tests."""
    if _windows() and (getattr(sys, "frozen", False) or _NO_CONSOLE):
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "PurePDF", 0x30)
    else:
        print(text, file=sys.stderr)


_NO_CONSOLE = False  # set by app/__main__.py when the process started without standard streams


def _bring_forward(window) -> None:
    """Show the window in front of the others once a later launch gave it a PDF, as it is: a
    maximized or full screen window stays so (2026-12-11). Only a minimized window is restored,
    and Windows gives it back as it was before, maximized included; pywebview restore would make
    a maximized window windowed, so it is called only off Windows."""
    if not _windows():
        with contextlib.suppress(Exception):
            window.restore()
        return
    with contextlib.suppress(Exception):
        import ctypes

        user32 = ctypes.windll.user32
        handle = window.native.Handle.ToInt64()
        if user32.IsIconic(handle):
            user32.ShowWindow(handle, 9)  # SW_RESTORE: back to its state before the minimize
        user32.SetForegroundWindow(handle)


def real_path(path: str | None = None) -> str | None:
    """The file ``path`` names (step 34, B21 and B22): two paths of one file give one answer, so
    that a PDF is open in one tab only and never saved over another tab. A file that exists is
    named by its identity on its volume (volume serial number and file index, what
    ``os.path.samefile`` compares): links, junctions, the case of the letters, the share of the PC
    (``\\\\localhost\\C$``) and hard links are all one file. A path with no file yet (a new name of
    « Enregistrer sous ») is named by its real path, case folded. None for anything that is not a
    path. Nothing is read from the file."""
    if not isinstance(path, str) or not path or len(path) > 32767 or "\0" in path:
        return None
    try:
        found = os.stat(path)
        if found.st_ino:
            return f"file:{found.st_dev}:{found.st_ino}"
    except (OSError, ValueError):
        pass
    try:
        return os.path.normcase(os.path.realpath(path))
    except (OSError, ValueError):
        return os.path.normcase(os.path.abspath(path))


def _say_failure(error: Exception) -> None:
    """The executable without console tells why it cannot start (a message box of Windows)."""
    if getattr(sys, "frozen", False) and _windows():
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None, "PurePDF n'a pas pu démarrer son moteur de documents. Relancez-le.\n\n"
            f"({error})", TITLE, 0x10)


def _preload_window_platform() -> None:
    """Import the Windows platform of pywebview (pythonnet, .NET, WinForms, the WebView2
    assemblies) now: ``import webview`` loads only its light part, and ``webview.start``
    would load the heavy one after the wait for the child (step 32, 0.5 s at start). The
    tests that replace ``webview.start`` replace this function too, so they never load .NET.
    On a Mac (step 37), the platform of macOS (Cocoa and WebKit, through pyobjc) instead."""
    with contextlib.suppress(ImportError):
        if sys.platform == "darwin":
            import webview.platforms.cocoa  # noqa: F401
        else:
            import webview.platforms.winforms  # noqa: F401


OPEN_WAIT = 10.0  # seconds the window tries to give the page a PDF of a later launch


def _open_script(path: str) -> str:
    """The script that opens ``path`` in a tab of the page (step 34), or in the page itself when
    it has no tabs (a browser, a page older than its scripts); false while the page is loading."""
    return ("(window.Editor && Editor.ready) ? (Editor.ready.then(() => Editor.tabs ? "
            "Editor.tabs.openPath(%s) : Editor._openPath(%s)), true) : false"
            % (json.dumps(path), json.dumps(path)))


def _page_script(given) -> str:
    """The script that gives the page what a later launch gave (step 54: an action, else a path)."""
    if isinstance(given, tuple):
        call = ("Editor.e54.assemble(%s)" if given[0] == "assemble" else "Editor.e54.searchable(%s)") \
            % json.dumps(given[1])
        return ("(window.Editor && Editor.ready && Editor.e54) ? (Editor.ready.then(() => %s), true) : false"
                % call)
    return _open_script(given)


def _fragment(given) -> str:
    """What the address of a first launch carries for ``given`` (a path, or an action of step 54)."""
    if isinstance(given, tuple):
        kind, value = given
        if kind == "assemble":
            return "&e54assemble=" + quote(json.dumps([os.path.abspath(p) for p in value]))
        return "&e54cherchable=" + quote(os.path.abspath(value))
    return "&open=" + quote(os.path.abspath(given)) if given else ""


def take_identity() -> None:
    """The window takes the identity of the application its shortcuts and the list of its icon
    carry (step 54), only with the real preferences of the user (``icone_recents.active``)."""
    with contextlib.suppress(Exception):
        from app import icone_recents

        if icone_recents.active():
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(icone_recents.APP_ID)


def run(path: str | None = None, action: tuple | None = None) -> None:
    """Start the child of the server, then the window; return when the window is closed.

    Step 34: a window of this copy already open takes ``path`` in a new tab and comes forward,
    and this launch ends at once; otherwise this window takes the PDF of the later launches.
    Step 54: ``action`` (``("assemble", [paths])`` or ``("searchable", path)``) instead of a path."""
    given = action if action is not None else path
    instance = _Instance(instance_address())
    for _ in range(3):
        if instance.claim():
            break
        if hand_over_message(instance.address, _message_of(given)):
            return
        time.sleep(0.2)
    splash = demarrage.show(action)  # step 76: no window in place took the file
    take_identity()
    engine = _Engine()
    # first: the child imports the server and the engine while this process imports the window
    try:
        engine.launch()
    except BaseException:
        splash.close()
        raise
    splash.step("engine")
    tabs = _Tabs(engine)
    closing = {"allowed": False}
    try:
        import webview
        from webview.dom import DOMEventHandler

        user_data = _cdp_settings()
        # the heavy part of the window loads while the child starts, not after it
        _preload_window_platform()
        splash.step("platform")
        try:
            engine.wait_ready()
        except RuntimeError as error:
            splash.close()  # above every window, it would hide the message
            _say_failure(error)
            raise
        tabs.learn(engine)
        splash.step("window")

        fragment = _fragment(given)

        def restart_engine(seen_token: str | None = None):
            return tabs.restart(seen_token)

        def open_tab():
            # step 34: a child for a new tab of the page; its address (the page adds its own part)
            return tabs.open()

        def close_tab(token: str | None = None):
            # step 34: the page closed the document of a tab and removed the tab: its child ends
            return tabs.close(token)

        presented = {"before": None}  # the window before « Présentation » put it full screen

        def toggle_full_screen(reason: str | None = None):
            # F11 (plein_ecran.js): the window goes full screen or back; keep_window keeps the
            # state, but for the full screen of « Présentation » (reason "presentation")
            before = None
            if reason == "presentation" and not _is_full_screen(window):
                with contextlib.suppress(Exception):  # no form to read (macOS): nothing is kept
                    before = _geometry(window.native)
            presented["before"] = before
            window.toggle_fullscreen()
            return True

        def is_full_screen():
            # the page shows the buttons of the window only without a title bar (plein_ecran.js)
            return _is_full_screen(window)

        def minimize_window():
            window.minimize()
            return True

        def ask_close():
            # as the cross of the title bar: on_closing, then the questions of the page. Posted,
            # not window.destroy(): refused by on_closing, destroy would still release the
            # semaphore of evaluate_js, whose next call would come back without its result
            import ctypes
            from ctypes import wintypes

            handle = wintypes.HWND(window.native.Handle.ToInt64())
            return bool(ctypes.windll.user32.PostMessageW(handle, 0x0010, 0, 0))  # WM_CLOSE

        functions = (*_native_functions(lambda: window, closing), restart_engine, open_tab,
                     close_tab, real_path, toggle_full_screen, is_full_screen, minimize_window,
                     ask_close)
        api = NativeApi(**{f.__name__: f for f in functions})
        window = webview.create_window(TITLE, engine.address() + fragment, js_api=api,
                                       width=1280, height=860, min_size=(640, 480))
        window.expose(*functions)
        # step 67: the window opens where, as large and as maximized as it was closed
        full_screen = {"due": False}

        def on_before_show():
            full_screen["due"] = restore_window(window)

        def on_shown():
            if full_screen["due"]:
                full_screen["due"] = False
                window.toggle_fullscreen()

        def on_closing():
            # Step 19: the native closing is cancelled (a handler that returns False cancels
            # it, webview/event.py) and the page asks its questions; close_window closes for
            # good when the answers want it. Step 20: even without a change saved by the
            # engine, the page may hold an input in progress that only it knows (the case of
            # « Texte »), so every closing not yet allowed goes through the page; with nothing
            # to ask, it closes at once.
            splash.close()
            keep_window(window, presented["before"])  # step 67: kept at every closing asked, before the questions
            if closing["allowed"]:
                return True
            threading.Thread(target=ask_page, daemon=True).start()
            return False

        def ask_page():
            # asked to every child at once, off the closing handler, within BUSY_WAIT (step 31);
            # the tabs of the page (step 34) ask each of their documents, else the page its own
            modified = tabs.any_modified()
            try:
                asked = window.evaluate_js(
                    "(window.Editor && Editor.tabs && Editor.tabs.askClose) ? "
                    "(Editor.tabs.askClose(%s), true) : "
                    "(window.Editor && Editor.askClose) ? (Editor.askClose(%s), true) : false"
                    % (json.dumps(bool(modified)), json.dumps(bool(modified))))
            except Exception:
                asked = False
            if asked is True:
                return
            # a page that cannot ask (not loaded): without a change, the window closes; with
            # one, the question of Windows, never a close without one
            if not modified or window.create_confirmation_dialog(TITLE, LOCALIZATION["global.quitConfirmation"]):
                closing["allowed"] = True
                window.destroy()

        def on_drop(event):
            files = (event.get("dataTransfer") or {}).get("files") or []
            paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
            # with tabs (step 34) every file dropped opens in its own tab; without, the first
            if paths:
                window.evaluate_js("(window.Editor && Editor.tabs) ? Editor.tabs.openPaths(%s) : "
                                   "Editor._openPath(%s)" % (json.dumps(paths), json.dumps(paths[0])))

        def give_page(given):
            # a later launch (step 34): its PDF in a tab, once the page can take it; step 54: or
            # its action (« Assembler », « Rendre cherchable »)
            _bring_forward(window)
            if not given:
                return
            deadline = time.monotonic() + OPEN_WAIT
            while time.monotonic() < deadline and not closing["allowed"]:
                with contextlib.suppress(Exception):
                    if window.evaluate_js(_page_script(given)) is True:
                        return
                time.sleep(0.25)

        loads = {"n": 0}

        def on_loaded():
            # every load of the page, the one after a restart of the engine included
            splash.close()  # step 76: the page is there
            window.dom.document.on("drop", DOMEventHandler(on_drop, True, True))
            loads["n"] += 1
            if loads["n"] == 1:
                instance.deliver_to(lambda given: threading.Thread(
                    target=give_page, args=(given,), daemon=True).start())
                # the spare child of the next tab, once the first page is shown (step 34)
                spare = threading.Timer(SPARE_DELAY, tabs.prepare)
                spare.daemon = True
                spare.start()
                # step 47: the title follows the tab shown, its name and « modifié »
                threading.Thread(target=follow_title, daemon=True, name="window-title", args=(
                    window, lambda: closing["allowed"] or window not in webview.windows)).start()

        window.events.closing += on_closing
        window.events.before_show += on_before_show
        window.events.shown += on_shown
        window.events.loaded += on_loaded
        options = {"localization": LOCALIZATION, "private_mode": True}
        if user_data:
            options["storage_path"] = user_data
            options["private_mode"] = False
        webview.start(**options)
    finally:
        splash.close()
        instance.close()
        # the window is closed: each child gets END_WAIT seconds to end a save, then is killed
        tabs.stop()
        if closing["allowed"]:
            update_after_closing()


def update_after_closing() -> bool:
    """Step 77: the installation asked in « À propos », once the window and its children are gone.
    Never an error for the closing: a refusal or a failure leaves the version in place."""
    try:
        if sys.platform == "darwin":   # PurePDF.command does it: Cmd+Q never comes back here
            return False
        from app import mise_a_jour

        return mise_a_jour.install_after_closing()
    except Exception:  # noqa: BLE001 - the closing of the window never fails for the update
        return False
