"""Step 54: the list of the icon (the Jump List of Windows) follows the list of recent files.

The list Windows shows on a right click of the icon of the editor in the task bar holds one
category of its own, « Fichiers récents »: the files of the home screen (step 47,
``app/routes/recents.py``), the pinned ones first, then the others, in their order there. A
choice opens the file by the command of the editor (``launch_command``): in the window already
open, if there is one, through its pipe (step 34). Every change of that list (an opening, a pin,
« Retirer », « Effacer la liste », « Ne plus garder ») writes the list of the icon again from the
file of the list (``refresh``, called once after every change by ``app/routes/recents.py``).

* Only paths go to Windows, never a password nor anything read from a file.
* ``SHAddToRecentDocs`` is never called; the destinations Windows noted by itself for the
  application (the files picked in its dialogs) are removed at every writing, so the icon never
  shows a file the list of the home screen no longer holds.
* The window (``app/window.py``), its shortcuts (``packaging/EditeurPDF.iss``,
  ``packaging/installer.ps1``) and this list carry one identity, ``APP_ID``.
* Any failure of Windows (a policy, the lists of recent items turned off in the settings, COM
  missing, any exception) is swallowed: nothing fails, no message.
* ``active()``: only with the real preferences of the user. A process given another folder of
  preferences (``EDITEUR_PDF_PREFERENCES``: every test, every probe) never touches the list of the
  icon of the user, nor takes the identity of the application.

``commit(app_id, items)`` is the call to Windows; the tests replace it.
"""

import logging
import ntpath
import os
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

APP_ID = "EditeurPDF.Editeur"
CATEGORY = "Fichiers récents"
MAX_ITEMS = 10              # Windows shows about ten items by default (BeginList gives its number)
DOCUMENT_ICON = "EditeurPDF-document.ico"

_UPDATE_LOCK = threading.Lock()


def active() -> bool:
    """True on Windows, with the real preferences of the user only (see the head)."""
    return sys.platform == "win32" and not os.environ.get("EDITEUR_PDF_PREFERENCES")


@dataclass(frozen=True)
class Item:
    title: str       # the name of the file, shown
    path: str        # the full path, in the tooltip
    program: str
    arguments: str
    folder: str
    icon: str


def launch_command(path: str) -> tuple[str, str, str]:
    """``(program, arguments, working folder)`` that opens ``path`` in the editor.

    The executable: itself with the path. The Python copy (packaging/installer.ps1): pythonw.exe
    of the same Python, ``-E -s -m app``, from the folder above ``app``."""
    quoted = '"' + path + '"'
    if getattr(sys, "frozen", False):
        return sys.executable, quoted, os.path.dirname(sys.executable)
    program = Path(sys.executable)
    windowed = program.with_name("pythonw.exe")
    if program.name.lower() == "python.exe" and windowed.is_file():
        program = windowed
    root = str(Path(__file__).resolve().parents[1])
    return str(program), "-E -s -m app " + quoted, root


def _icon() -> str:
    places = [Path(__file__).resolve().parent / DOCUMENT_ICON]
    if getattr(sys, "frozen", False):
        places.insert(0, Path(sys.executable).resolve().parent / DOCUMENT_ICON)
    for place in places:
        if place.is_file():
            return str(place)
    return ""


def items_of(entries) -> list[Item]:
    """The items of the list of the icon for the entries of the list of recent files
    (``{"path", "pinned", ...}``): the pinned ones first, at most MAX_ITEMS, paths only."""
    valid = [e for e in (entries or []) if isinstance(e, dict) and isinstance(e.get("path"), str)
             and e["path"] and len(e["path"]) <= 32767 and '"' not in e["path"] and "\0" not in e["path"]]
    chosen = [e for e in valid if e.get("pinned")] + [e for e in valid if not e.get("pinned")]
    icon = _icon()
    items = []
    for entry in chosen[:MAX_ITEMS]:
        path = entry["path"]
        program, arguments, folder = launch_command(path)
        items.append(Item(ntpath.basename(path) or path, path, program, arguments, folder, icon))
    return items


def _entries() -> list[dict]:
    from app.routes import recents

    return recents.read()["recents"]


def _update() -> None:
    with _UPDATE_LOCK:
        try:
            commit(APP_ID, items_of(_entries()))
        except Exception as error:  # noqa: BLE001  the list of the icon never makes anything fail
            log.debug("the list of the icon was not written: %s", type(error).__name__)


def refresh() -> threading.Thread | None:
    """Write the list of the icon again from the list of recent files, in the background; the
    thread, or None when the list of the icon is not used (``active``)."""
    try:
        if not active():
            return None
        thread = threading.Thread(target=_update, daemon=True, name="icon-list")
        thread.start()
        return thread
    except Exception:  # noqa: BLE001
        return None


def __getattr__(name: str):
    """``after_change``: the dependency of the routes of ``app/routes/recents.py`` that writes the
    list of the icon again once a route that changes the list has answered or failed (a failure
    may have changed it: « Ne plus garder » refused by a file held). Made on first use, so that the
    window, which imports this module for ``APP_ID``, never imports the server (step 31)."""
    if name != "after_change":
        raise AttributeError(name)
    from starlette.requests import Request

    def after_change(request: Request):
        try:
            yield
        finally:
            if request.method != "GET" and not request.url.path.rstrip("/").endswith("/session"):
                refresh()

    globals()["after_change"] = after_change
    return after_change


# ---- the call to Windows (COM, by ctypes) ----------------------------------------------------------

def _commit_to_windows(app_id: str, items: list[Item]) -> None:
    import ctypes
    import uuid
    from ctypes import POINTER, byref, c_uint, c_ulong, c_ushort, c_void_p, c_wchar_p

    class GUID(ctypes.Structure):
        _fields_ = [("data", ctypes.c_ubyte * 16)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", ctypes.c_uint32)]

    class PROPVARIANT(ctypes.Structure):
        _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                    ("value", c_wchar_p), ("rest", c_void_p)]

    def guid(text: str) -> GUID:
        return GUID.from_buffer_copy(uuid.UUID(text).bytes_le)

    clsid_destinations = guid("77f10cf0-3db5-4966-b520-b7c54fd35ed6")
    iid_custom_list = guid("6332debf-87b5-4670-90c0-5e57b408a49e")
    clsid_app_destinations = guid("86c14003-4d6b-4ef3-a7b4-0506663b2e68")
    iid_app_destinations = guid("12337d35-94c6-48a0-bce7-6a9c69d4d600")
    clsid_collection = guid("2d3468c1-36a7-43b6-ac24-d3f02fd9607a")
    iid_collection = guid("5632b1a4-e38a-400a-928a-d4cd63230295")
    iid_object_array = guid("92ca9dcd-5622-4bba-a805-5e9f541bd8c9")
    clsid_shell_link = guid("00021401-0000-0000-c000-000000000046")
    iid_shell_link = guid("000214f9-0000-0000-c000-000000000046")
    iid_property_store = guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99")
    title_key = PROPERTYKEY(guid("f29f85e0-4ff9-1068-ab91-08002b27b3d9"), 2)

    ole32 = ctypes.windll.ole32
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoCreateInstance.restype = ctypes.c_long
    held: list[int] = []

    def method(obj: int, index: int, *argtypes):
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *argtypes)(table[index])
        return lambda *args: fn(obj, *args)

    def release(obj: int) -> None:
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        ctypes.WINFUNCTYPE(c_ulong, c_void_p)(table[2])(obj)

    def create(clsid: GUID, iid: GUID) -> int:
        out = c_void_p()
        result = ole32.CoCreateInstance(byref(clsid), None, 1, byref(iid), byref(out))  # CLSCTX_INPROC_SERVER
        if result < 0 or not out.value:
            raise OSError(f"CoCreateInstance failed: {result & 0xFFFFFFFF:#x}")
        held.append(out.value)
        return out.value

    def query(obj: int, iid: GUID) -> int:
        out = c_void_p()
        method(obj, 0, c_void_p, POINTER(c_void_p))(byref(iid), byref(out))
        held.append(out.value)
        return out.value

    started = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    try:
        # what Windows noted by itself for the application goes first
        destinations = create(clsid_app_destinations, iid_app_destinations)
        method(destinations, 3, c_wchar_p)(app_id)          # SetAppID
        method(destinations, 5)()                           # RemoveAllDestinations

        custom = create(clsid_destinations, iid_custom_list)
        method(custom, 3, c_wchar_p)(app_id)                # SetAppID
        slots = c_uint()
        removed = c_void_p()
        method(custom, 4, POINTER(c_uint), c_void_p, POINTER(c_void_p))(
            byref(slots), byref(iid_object_array), byref(removed))  # BeginList
        try:
            gone: set[str] = set()
            if removed.value:
                held.append(removed.value)
                count = c_uint()
                method(removed.value, 3, POINTER(c_uint))(byref(count))  # GetCount
                for i in range(count.value):
                    link = c_void_p()
                    try:
                        method(removed.value, 4, c_uint, c_void_p, POINTER(c_void_p))(
                            i, byref(iid_shell_link), byref(link))   # GetAt
                    except OSError:
                        continue
                    held.append(link.value)
                    buffer = ctypes.create_unicode_buffer(32800)
                    method(link.value, 10, c_wchar_p, ctypes.c_int)(buffer, len(buffer))  # GetArguments
                    gone.add(buffer.value)
            shown = [item for item in items if item.arguments not in gone][:slots.value or MAX_ITEMS]
            if shown:
                collection = create(clsid_collection, iid_collection)
                for item in shown:
                    link = create(clsid_shell_link, iid_shell_link)
                    method(link, 20, c_wchar_p)(item.program)            # SetPath
                    method(link, 11, c_wchar_p)(item.arguments)          # SetArguments
                    method(link, 9, c_wchar_p)(item.folder)              # SetWorkingDirectory
                    method(link, 7, c_wchar_p)(item.path[:1023])         # SetDescription
                    if item.icon:
                        method(link, 17, c_wchar_p, ctypes.c_int)(item.icon, 0)  # SetIconLocation
                    store = query(link, iid_property_store)
                    title = PROPVARIANT(31, 0, 0, 0, item.title, None)   # VT_LPWSTR
                    method(store, 6, POINTER(PROPERTYKEY), POINTER(PROPVARIANT))(
                        byref(title_key), byref(title))                  # SetValue
                    method(store, 7)()                                   # Commit
                    method(collection, 5, c_void_p)(link)                # AddObject
                method(custom, 5, c_wchar_p, c_void_p)(CATEGORY, collection)  # AppendCategory
            method(custom, 8)()                                          # CommitList
        except BaseException:
            try:
                method(custom, 11)()                                     # AbortList
            except OSError:
                pass
            raise
    finally:
        for obj in reversed(held):
            try:
                release(obj)
            except Exception:  # noqa: BLE001
                pass
        if started in (0, 1):
            ole32.CoUninitialize()


commit = _commit_to_windows
