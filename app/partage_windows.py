"""Step 86: hand one file to Windows, for the menu « Partager » (app/routes/partage.py).

PurePDF opens no connection: every function here gives a local file to a piece of Windows, and the
user sends it, or not, from there. No document is read or changed. ``ctypes`` only, no new
dependency; each function names a file by its path as data, never in a command line.

* ``share(path, title)``: the share pane of Windows (applications installed, nearby sharing).
  ``DataTransferManager`` through ``IDataTransferManagerInterop``, with a window: the document runs
  in a child process of the window (step 31), and Windows refuses the window of another process, so
  a thread of the child makes its own, invisible, laid over that of PurePDF (``_Share``).
* ``mail(path, title)``: a new message with the file attached, by Simple MAPI (``MAPISendMailW``)
  with its window: no recipient, nothing sent before the user sends it.
* ``copy_file(path)``: the file in the clipboard (``CF_HDROP``), to paste in a folder, a message.
* ``show(path)``: the folder of the file in the Explorer, the file selected.
* ``open_file(path)``: the file in the program of its extension (Word, Excel).
* ``mail_ready()``, ``share_ready()``, ``opens(extension)``: what this PC can do, read before the
  menu offers it.
"""

from __future__ import annotations

import contextlib
import ctypes
import os
import sys
import threading
import time
import uuid
from ctypes import wintypes as w

WINDOWS = sys.platform == "win32"
HR = ctypes.c_int32          # an HRESULT, read as signed: negative is a failure
_SHARE_WAIT = 12.0           # seconds the pane may take to ask for the file
_SHARE_KEEP = 600.0          # seconds the file stays served to the application chosen


class HandError(Exception):
    """Windows refused; the message names the step and the code, never the file."""


def _guid(text: str) -> ctypes.Array:
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


# ---- what this PC can do -----------------------------------------------------------------------

def _registry(root, key: str, name: str = "") -> str | None:
    import winreg

    try:
        with winreg.OpenKey(root, key) as opened:
            value, _ = winreg.QueryValueEx(opened, name)
    except OSError:
        return None
    return value if isinstance(value, str) and value.strip() else None


def _outlook_has_account() -> bool:
    """Classic Outlook without any profile answers a message by a window of its own, in English on
    a French PC, then refuses (measured on 2026-12-22): it counts as no mail program."""
    import winreg

    for version in ("16.0", "15.0"):
        key = f"Software\\Microsoft\\Office\\{version}\\Outlook\\Profiles"
        with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
            if winreg.QueryInfoKey(opened)[0]:
                return True
    return False


def mail_ready() -> bool:
    """A mail program that takes an attachment (Simple MAPI) is the default one. Asked before the
    call: without one, Windows shows a window of its own, in the words of a system error."""
    if not WINDOWS:
        return False
    import winreg

    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        name = _registry(root, "SOFTWARE\\Clients\\Mail")
        if name is None:
            continue
        if name.casefold() == "microsoft outlook" and not _outlook_has_account():
            return False
        for home in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            key = "SOFTWARE\\Clients\\Mail\\" + name
            if any(_registry(home, key, value) for value in ("DLLPathEx", "DLLPath", "MSIComponentID")):
                return True
        return False
    return False


def share_ready() -> bool:
    """The share pane exists since Windows 10 (build 10240)."""
    return WINDOWS and sys.getwindowsversion().build >= 10240


def opens(extension: str) -> bool:
    """A program is installed for the files of this extension (« .docx »), beyond the window of
    Windows that asks which program to take."""
    if not WINDOWS:
        return sys.platform == "darwin"                 # Pages and Numbers come with macOS
    find = ctypes.WinDLL("shlwapi").AssocQueryStringW
    find.argtypes = [w.DWORD, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    find.restype = HR
    size = w.DWORD(1024)
    program = ctypes.create_unicode_buffer(size.value)
    # ASSOCF_INIT_IGNOREUNKNOWN 0x400, ASSOCSTR_EXECUTABLE 2
    if find(0x400, 2, extension, None, program, ctypes.byref(size)) < 0 or not program.value:
        return False
    return os.path.basename(program.value).casefold() != "openwith.exe"


# ---- copy, show, open --------------------------------------------------------------------------

def _mac(*command: str) -> None:
    """macOS, written without a Mac to try it on: a list of arguments, never a line of the shell."""
    import subprocess

    try:
        subprocess.run(command, check=True, timeout=20, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        raise HandError(f"macOS refused ({type(error).__name__})") from None


def open_file(path: str) -> None:
    """The file in the program of its extension."""
    if not WINDOWS:
        return _mac("open", path)
    try:
        os.startfile(path)
    except OSError as error:
        raise HandError(f"no program opened the file ({error.winerror})") from None


def _drop_files(path: str) -> bytes:
    """The structure DROPFILES of one file: its header of 20 bytes, then the path, two ends."""
    return (20).to_bytes(4, "little") + bytes(12) + (1).to_bytes(4, "little") + \
        (path + "\0\0").encode("utf-16-le")


def copy_file(path: str) -> None:
    """The file in the clipboard, as « Copier » of the Explorer puts it (a copy, never a move)."""
    if not WINDOWS:
        return _mac("osascript", "-e", "on run argv", "-e", "set the clipboard to POSIX file (item 1 of argv)",
                    "-e", "end run", path)
    user, kernel = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GlobalAlloc.argtypes, kernel.GlobalAlloc.restype = [w.UINT, ctypes.c_size_t], w.HGLOBAL
    kernel.GlobalLock.argtypes, kernel.GlobalLock.restype = [w.HGLOBAL], ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = kernel.GlobalFree.argtypes = [w.HGLOBAL]
    user.SetClipboardData.argtypes, user.SetClipboardData.restype = [w.UINT, w.HANDLE], w.HANDLE
    user.OpenClipboard.argtypes = [w.HWND]
    user.RegisterClipboardFormatW.argtypes = [w.LPCWSTR]

    def put(kind: int, data: bytes) -> bool:
        block = kernel.GlobalAlloc(0x0002, len(data))   # GMEM_MOVEABLE
        if not block:
            return False
        ctypes.memmove(kernel.GlobalLock(block), data, len(data))
        kernel.GlobalUnlock(block)
        if user.SetClipboardData(kind, block):
            return True                                 # Windows owns the block from now on
        kernel.GlobalFree(block)
        return False

    end = time.monotonic() + 2.0                        # another program may hold it for an instant
    while not user.OpenClipboard(None):
        if time.monotonic() > end:
            raise HandError("the clipboard is held by another program")
        time.sleep(0.05)
    try:
        user.EmptyClipboard()
        ok = put(15, _drop_files(path))                 # CF_HDROP
        if ok:
            put(user.RegisterClipboardFormatW("Preferred DropEffect"), (1).to_bytes(4, "little"))
    finally:
        user.CloseClipboard()
    if not ok:
        raise HandError("the clipboard took no file")


def show(path: str) -> None:
    """The Explorer on the folder of the file, the file selected (no command line)."""
    if not WINDOWS:
        return _mac("open", "-R", path)
    shell, ole = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32")
    shell.ILCreateFromPathW.argtypes, shell.ILCreateFromPathW.restype = [w.LPCWSTR], ctypes.c_void_p
    shell.ILFree.argtypes = [ctypes.c_void_p]
    shell.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, w.UINT, ctypes.c_void_p, w.DWORD]
    shell.SHOpenFolderAndSelectItems.restype = HR
    begun = ole.CoInitializeEx(None, 2)                 # COINIT_APARTMENTTHREADED
    try:
        item = shell.ILCreateFromPathW(path)
        if not item:
            raise HandError("the file is not there")
        try:
            code = shell.SHOpenFolderAndSelectItems(item, 0, None, 0)
        finally:
            shell.ILFree(item)
        if code < 0:
            raise HandError(f"the Explorer refused ({code & 0xFFFFFFFF:#010x})")
    finally:
        if begun >= 0:
            ole.CoUninitialize()


# ---- the window of PurePDF ---------------------------------------------------------------------

def _window_of(pid: int) -> int | None:
    """The largest visible window of a process: that of PurePDF, whose child runs this code."""
    user = ctypes.WinDLL("user32")
    found: list[tuple[int, int]] = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def look(hwnd, _):
        owner = w.DWORD()
        user.GetWindowThreadProcessId(w.HWND(hwnd), ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(w.HWND(hwnd)):
            r = w.RECT()
            user.GetWindowRect(w.HWND(hwnd), ctypes.byref(r))
            found.append(((r.right - r.left) * (r.bottom - r.top), hwnd))
        return True

    user.EnumWindows(look, 0)
    return max(found)[1] if found else None


def _parent_of(pid: int) -> int | None:
    """The process that started ``pid``, read from the list of the processes of Windows."""
    class Entry(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t),
                    ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("priority", w.LONG),
                    ("flags", w.DWORD), ("name", w.WCHAR * 260)]

    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = w.HANDLE
    snapshot = w.HANDLE(kernel.CreateToolhelp32Snapshot(2, 0))     # TH32CS_SNAPPROCESS
    entry = Entry(size=ctypes.sizeof(Entry))
    try:
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.pid == pid:
                return entry.parent
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return None


def own_window() -> int | None:
    """The window this document is shown in: that of the parent, or of its own parent (a Python of
    a virtual environment starts the real one)."""
    pid: int | None = os.getpid()
    for _ in range(3):
        pid = _parent_of(pid) if pid else None
        hwnd = _window_of(pid) if pid else None
        if hwnd:
            return hwnd
    return None


# ---- the mail ----------------------------------------------------------------------------------

class _MapiFile(ctypes.Structure):
    _fields_ = [("reserved", w.ULONG), ("flags", w.ULONG), ("position", w.ULONG),
                ("path", w.LPWSTR), ("name", w.LPWSTR), ("type", ctypes.c_void_p)]


class _MapiMessage(ctypes.Structure):
    _fields_ = [("reserved", w.ULONG), ("subject", w.LPWSTR), ("text", w.LPWSTR), ("kind", w.LPWSTR),
                ("date", w.LPWSTR), ("thread", w.LPWSTR), ("flags", w.ULONG), ("sender", ctypes.c_void_p),
                ("recipients", w.ULONG), ("to", ctypes.c_void_p), ("files", w.ULONG),
                ("file", ctypes.POINTER(_MapiFile))]


_mailing = threading.Lock()


def mail(path: str, title: str, wait: float = 2.0) -> None:
    """A new message with the file attached. The call lasts as long as the window of the message:
    it runs in a thread of its own, and only a refusal within ``wait`` seconds is told."""
    if not _mailing.acquire(blocking=False):
        raise HandError("a message is already open")
    outcome: list[int] = []

    def run() -> None:
        try:
            send = ctypes.WinDLL("mapi32").MAPISendMailW
            send.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.POINTER(_MapiMessage), w.ULONG, w.ULONG]
            send.restype = w.ULONG
            attached = _MapiFile(0, 0, 0xFFFFFFFF, path, os.path.basename(path), None)
            message = _MapiMessage(subject=title, files=1, file=ctypes.pointer(attached))
            # MAPI_LOGON_UI 1, MAPI_DIALOG 8: the message is always shown, never sent from here
            outcome.append(send(0, 0, ctypes.byref(message), 0x1 | 0x8, 0))
        except (OSError, AttributeError):
            outcome.append(2)                           # MAPI_E_FAILURE
        finally:
            _mailing.release()

    thread = threading.Thread(target=run, name="partage-mail", daemon=True)
    thread.start()
    thread.join(wait)
    if outcome and outcome[0] not in (0, 1):            # SUCCESS, MAPI_E_USER_ABORT
        raise HandError(f"the mail program refused ({outcome[0]})")


# ---- the share pane ----------------------------------------------------------------------------

_IID_INTEROP = "3A3DCD6C-3EAB-43DC-BCDE-45671CE800C8"
_IID_MANAGER = "A5CAEE9B-8708-49D1-8D36-67D25A8DA00C"
_IID_ASYNC = "00000036-0000-0000-C000-000000000046"
_IID_FOLDERS = "08F327FF-85D5-48B9-AEE9-28511E339F9F"
_IID_ITEMS = "BB8B8418-65D1-544B-B083-6D172F568C73"      # IIterable<IStorageItem>
_IID_HANDLER = "EC6F9CC8-46D0-5E0E-B4D2-7D7773AE37A0"    # TypedEventHandler<manager, arguments>
_HANDLED = {uuid.UUID(t).bytes_le for t in (_IID_HANDLER, "00000000-0000-0000-C000-000000000046",
                                            "94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90")}   # IAgileObject


def _call(pointer, slot: int, *args, types=(), check: bool = True) -> int:
    """The method ``slot`` of a COM object, the first pointer of which is its table."""
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    code = ctypes.WINFUNCTYPE(HR, ctypes.c_void_p, *types)(table[slot])(pointer, *args)
    if check and code < 0:
        raise HandError(f"the share pane refused (method {slot}, {code & 0xFFFFFFFF:#010x})")
    return code


class _Share:
    """One request of the share pane, wholly on its own thread: its window, its messages, its COM."""

    _name = "PurePDF.Partage"
    _class_made = False

    def __init__(self, path: str, title: str, owner: int | None) -> None:
        self.path, self.title, self.owner = path, title, owner
        self.asked = threading.Event()
        self.failure: str | None = None
        self.done = threading.Event()
        self.pointers: list = []

    # one pointer obtained, released at the end
    def _out(self, pointer, slot: int, *args, types=()) -> ctypes.c_void_p:
        got = ctypes.c_void_p()
        _call(pointer, slot, *args, ctypes.byref(got), types=(*types, ctypes.c_void_p))
        if not got.value:
            raise HandError(f"the share pane gave nothing (method {slot})")
        self.pointers.append(got)
        return got

    def _text(self, text: str) -> ctypes.c_void_p:
        made = ctypes.c_void_p()
        self.combase.WindowsCreateString(ctypes.c_wchar_p(text), len(text.encode("utf-16-le")) // 2,
                                         ctypes.byref(made))
        return made

    def _factory(self, name: str, iid: str) -> ctypes.c_void_p:
        got = ctypes.c_void_p()
        text = self._text(name)
        code = self.combase.RoGetActivationFactory(text, _guid(iid), ctypes.byref(got))
        self.combase.WindowsDeleteString(text)
        if code < 0:
            raise HandError(f"the share pane is absent ({code & 0xFFFFFFFF:#010x})")
        self.pointers.append(got)
        return got

    def _pump(self) -> None:
        message = w.MSG()
        while self.user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            self.user.TranslateMessage(ctypes.byref(message))
            self.user.DispatchMessageW(ctypes.byref(message))

    def _result(self, operation) -> ctypes.c_void_p:
        info = self._out(operation, 0, _guid(_IID_ASYNC), types=(ctypes.c_void_p,))
        status, end = ctypes.c_int(0), time.monotonic() + 5.0
        while True:
            _call(info, 7, ctypes.byref(status), types=(ctypes.c_void_p,))
            if status.value:
                break
            if time.monotonic() > end:
                raise HandError("the share pane read no file")
            self._pump()
            time.sleep(0.01)
        if status.value != 1:                           # AsyncStatus.Completed
            raise HandError("the share pane could not read the file")
        return self._out(operation, 8)

    def _items(self) -> ctypes.c_void_p:
        """The file as the pane wants it: the items of its folder, which holds nothing else."""
        folder = self._text(os.path.dirname(self.path))
        opened = self._result(self._out(self._factory("Windows.Storage.StorageFolder", _IID_FOLDERS), 6,
                                        folder, types=(ctypes.c_void_p,)))
        self.combase.WindowsDeleteString(folder)
        return self._out(self._result(self._out(opened, 15)), 0, _guid(_IID_ITEMS), types=(ctypes.c_void_p,))

    def _handler(self, items) -> ctypes.c_void_p:
        """The delegate Windows calls when the pane asks what to share."""
        def query(this, iid, out):
            known = bytes(ctypes.cast(iid, ctypes.POINTER(ctypes.c_ubyte * 16))[0]) in _HANDLED
            ctypes.cast(out, ctypes.POINTER(ctypes.c_void_p))[0] = this if known else None
            return 0 if known else -2147467262          # E_NOINTERFACE

        def invoke(this, sender, args):
            try:
                data = self._out(self._out(args, 6), 6)
                properties = self._out(data, 7)
                title = self._text(self.title)
                _call(properties, 7, title, types=(ctypes.c_void_p,))
                self.combase.WindowsDeleteString(title)
                _call(data, 22, items, types=(ctypes.c_void_p,))      # SetStorageItemsReadOnly
            except HandError as error:
                self.failure = str(error)
            self.asked.set()
            return 0

        p = ctypes.c_void_p
        kinds = (ctypes.WINFUNCTYPE(HR, p, p, p), ctypes.WINFUNCTYPE(w.ULONG, p), ctypes.WINFUNCTYPE(w.ULONG, p),
                 ctypes.WINFUNCTYPE(HR, p, p, p))
        methods = [kind(fn) for kind, fn in zip(kinds, (query, lambda this: 2, lambda this: 1, invoke))]
        table = (p * 4)(*(ctypes.cast(m, p) for m in methods))
        body = (p * 1)(ctypes.addressof(table))
        self.kept = (methods, table, body)              # alive as long as Windows may call it
        return p(ctypes.addressof(body))

    def _window(self) -> int:
        """A window of this process, invisible, over the one of PurePDF: the pane opens on it."""
        u = self.user
        u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
        u.CreateWindowExW.restype = w.HWND
        r = w.RECT(0, 0, 800, 600)
        if self.owner:
            u.GetWindowRect(w.HWND(self.owner), ctypes.byref(r))
        # WS_EX_TOOLWINDOW, WS_EX_LAYERED, WS_EX_TRANSPARENT: no button in the bar of tasks, not
        # drawn, the mouse goes through; WS_POPUP
        hwnd = u.CreateWindowExW(0x80 | 0x80000 | 0x20, "Static", "PurePDF", 0x80000000, r.left, r.top,
                                 r.right - r.left, r.bottom - r.top, None, None, None, None)
        if not hwnd:
            raise HandError("no window for the share pane")
        u.SetLayeredWindowAttributes(w.HWND(hwnd), 0, 0, 2)
        u.ShowWindow(w.HWND(hwnd), 5)
        u.SetForegroundWindow(w.HWND(hwnd))
        return hwnd

    def _step_aside(self, hwnd: int) -> None:
        """The pane closed, Windows gives the keyboard to the invisible window: PurePDF takes it back."""
        front = self.user.GetForegroundWindow()
        if front not in (hwnd, self.owner) or not self.user.IsWindowVisible(w.HWND(hwnd)):
            return
        if front == hwnd and self.owner:
            self.user.SetForegroundWindow(w.HWND(self.owner))
        self.user.ShowWindow(w.HWND(hwnd), 0)

    def run(self) -> None:
        self.user, self.combase = ctypes.WinDLL("user32"), ctypes.WinDLL("combase")
        self.user.GetForegroundWindow.restype = w.HWND
        for name in ("RoGetActivationFactory", "WindowsCreateString", "RoInitialize"):
            getattr(self.combase, name).restype = HR
        self.combase.RoGetActivationFactory.argtypes = [ctypes.c_void_p] * 3
        self.combase.WindowsDeleteString.argtypes = [ctypes.c_void_p]
        self.combase.WindowsCreateString.argtypes = [ctypes.c_wchar_p, w.UINT, ctypes.c_void_p]
        begun = self.combase.RoInitialize(0)            # one apartment for the thread
        hwnd, token, manager = None, ctypes.c_int64(), None
        try:
            items = self._items()
            interop = self._factory("Windows.ApplicationModel.DataTransfer.DataTransferManager", _IID_INTEROP)
            hwnd = self._window()
            manager = self._out(interop, 3, w.HWND(hwnd), _guid(_IID_MANAGER), types=(w.HWND, ctypes.c_void_p))
            _call(manager, 6, self._handler(items), ctypes.byref(token), types=(ctypes.c_void_p, ctypes.c_void_p))
            _call(interop, 4, w.HWND(hwnd), types=(w.HWND,))
            end = time.monotonic() + _SHARE_WAIT
            while not self.asked.is_set() and time.monotonic() < end:
                self._pump()
                time.sleep(0.01)
            if not self.asked.is_set():
                self.failure = "the share pane did not open"
            self.done.set()
            # the application chosen reads the file through this thread
            end = time.monotonic() + _SHARE_KEEP
            while self.failure is None and time.monotonic() < end and _current is self:
                self._pump()
                self._step_aside(hwnd)
                time.sleep(0.02)
        except (HandError, OSError, AttributeError) as error:
            self.failure = str(error) if isinstance(error, HandError) else type(error).__name__
        finally:
            self.done.set()
            with contextlib.suppress(HandError, OSError):
                if token.value and manager:
                    _call(manager, 7, token, types=(ctypes.c_int64,), check=False)
            for pointer in reversed(self.pointers):
                table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
                ctypes.WINFUNCTYPE(w.ULONG, ctypes.c_void_p)(table[2])(pointer)
            if hwnd:
                self.user.DestroyWindow(w.HWND(hwnd))
            if begun >= 0:
                self.combase.RoUninitialize()


_current: _Share | None = None


def share(path: str, title: str) -> None:
    """The share pane of Windows open on this file, alone in its folder."""
    global _current
    request = _Share(path, title, own_window())
    _current = request                                  # the one before stops serving its file
    threading.Thread(target=request.run, name="partage-windows", daemon=True).start()
    if not request.done.wait(_SHARE_WAIT + 6.0) or request.failure:
        raise HandError(request.failure or "the share pane did not answer")
