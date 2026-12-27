"""The large reader of tables: ``llama-server`` of llama.cpp, a program of its own beside the editor.

Started by the first reading that needs it, ended after ``REST`` seconds without any, at the closing of
the editor, or with it whatever way it ends (a job object of Windows closes it). It listens on
127.0.0.1 only, on a free port, and answers only to a key drawn at each start, given by its
environment, never by its command line, which any program can read. ``--offline`` forbids it the
network, its environment holds nothing else of the user's, its output goes nowhere: neither a picture
nor a text of a document reaches a log or a file. Before the first picture leaves, the port is checked
to be held by the process started here.

The graphics card is used when there is one of its own with enough free memory; when the program stops
or freezes there, the reading starts again once on the processor, and the card is left alone until the
editor is closed.
"""

from __future__ import annotations

import base64
import contextlib
import http.client
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

PROGRAM = "llama-server.exe"
WEIGHTS, SIGHT = "lecteur.gguf", "lecteur-vue.gguf"
QUESTION = "Table Recognition:"   # from the card of PaddleOCR-VL
LINE = "OCR:"                     # the same card: a text, not a table
MAX_TOKENS = 6144
CONTEXT = 16384
NEEDED = 2200          # free MiB asked of a card: the model takes 1.9 GB on a T1200
REST = 120.0           # seconds without a reading before the program is ended
START_WAIT = 120.0     # seconds given to the program to load the model
SILENCE = {True: 60.0, False: 300.0}   # seconds without a letter before it is said frozen: card, processor
_SHARED = re.compile(r"Intel(?!.*\bArc\b)|Radeon\(TM\) Graphics|llvmpipe|Basic Render", re.I)   # no memory of their own
_DEVICE = re.compile(r"^\s*(Vulkan\d+): (.+) \((\d+) MiB, (\d+) MiB free\)\s*$", re.M)
_KEPT_ENV = ("SystemRoot", "SystemDrive", "windir", "TEMP", "TMP", "LOCALAPPDATA", "APPDATA", "USERPROFILE",
             "ProgramData", "ProgramFiles", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")


class EngineError(Exception):
    """``stopped`` (it ended or never answered), ``frozen`` (alive and silent), ``refused`` (Windows
    does not let it start)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Stopped(Exception):
    """The reading was cancelled."""


def _environment(key: str | None = None) -> dict:
    env = {name: os.environ[name] for name in _KEPT_ENV if name in os.environ}
    env["PATH"] = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")
    if hasattr(sys, "_MEIPASS"):   # the C++ libraries of Microsoft, shipped with the executable, for a PC without them
        env["PATH"] += os.pathsep + sys._MEIPASS
    if key:
        env["LLAMA_API_KEY"] = key
    return env


def card(program: Path) -> str | None:
    """The name llama.cpp gives to the graphics card to use, or None for the processor."""
    try:
        told = subprocess.run([str(program), "--list-devices"], capture_output=True, timeout=30, cwd=program.parent,
                              env=_environment(), stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return best_card(told.decode("utf-8", "replace"))


def best_card(told: str) -> str | None:
    found = [(int(free), name) for name, label, _, free in _DEVICE.findall(told)
             if int(free) >= NEEDED and not _SHARED.search(label)]
    return max(found)[1] if found else None


def _holders(port: int) -> set[int]:
    """The processes that listen on 127.0.0.1:``port``, by this address or by all of them (0.0.0.0): Windows
    lets two programs share a port."""
    import ctypes
    from ctypes import wintypes

    class Row(ctypes.Structure):
        _fields_ = [(n, wintypes.DWORD) for n in ("state", "address", "port", "far", "far_port", "pid")]

    table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    size = wintypes.DWORD(0)
    table(None, ctypes.byref(size), False, 2, 3, 0)   # AF_INET, TCP_TABLE_OWNER_PID_LISTENER
    for _ in range(5):
        buffer = ctypes.create_string_buffer(size.value + 1024)
        size = wintypes.DWORD(len(buffer))
        if table(buffer, ctypes.byref(size), False, 2, 3, 0) == 0:
            count = wintypes.DWORD.from_buffer(buffer).value
            rows = (Row * count).from_buffer(buffer, ctypes.sizeof(wintypes.DWORD))
            home = int.from_bytes(socket.inet_aton("127.0.0.1"), "little")
            return {r.pid for r in rows if socket.ntohs(r.port & 0xFFFF) == port and r.address in (home, 0)}
    return set()


class Engine:
    """One ``llama-server``. ``start`` then ``ask``; ``stop`` from any thread, any time."""

    def __init__(self, folders: dict, device: str | None) -> None:
        self.device = device
        self.key = secrets.token_urlsafe(32)
        self.program = Path(folders["moteur"]) / PROGRAM
        self.model = Path(folders["lecteur"])
        self.process: subprocess.Popen | None = None
        self.job = None
        self.port = 0
        self.link: http.client.HTTPConnection | None = None
        self.said = False   # whether a letter of the reading going on has come
        self.guard = threading.Lock()   # between the birth of the process and an end asked meanwhile
        self.ended = False

    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def command(self) -> list[str]:
        """The command line; the key is not in it. Draws the port."""
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        where = ["--device", self.device, "--n-gpu-layers", "99"] if self.device else ["--device", "none", "--n-gpu-layers", "0"]
        args = [str(self.program), "-m", str(self.model / WEIGHTS), "--mmproj", str(self.model / SIGHT),
                "--host", "127.0.0.1", "--port", str(self.port), "--offline", "--no-ui", "--no-slots", "--log-disable",
                "--ctx-size", str(CONTEXT), "--parallel", "1", "--cache-ram", "0", "--temp", "0", *where]
        if not self.device:
            args += ["--no-mmproj-offload", "--threads", str(max(1, min(8, (os.cpu_count() or 2) // 2)))]
        return args

    def _born(self) -> bool:
        """The process, in a job that ends it with the editor, even killed (step 31)."""
        from app.window import _Job

        flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS | 0x4   # CREATE_SUSPENDED
        with self.guard:
            if self.ended:
                return False
            args = self.command()
            self.job = _Job()
            try:
                self.process = subprocess.Popen(args, cwd=self.program.parent, env=_environment(self.key), close_fds=True,
                                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL, creationflags=flags)
            except OSError:
                raise EngineError("refused") from None
            return self.job.adopt(self.process)

    def start(self, cancelled) -> None:
        if not self._born():
            self.stop()
            raise EngineError("stopped")
        end = time.monotonic() + START_WAIT
        while not self._ready():
            if cancelled():
                self.stop()
                raise Stopped()
            if not self.alive() or time.monotonic() > end:
                self.stop()
                raise EngineError("stopped")
            time.sleep(0.2)
        if not self._ours():
            self.stop()
            raise EngineError("stopped")

    def _ours(self) -> bool:
        return self.alive() and _holders(self.port) == {self.process.pid}

    def _ready(self) -> bool:
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        try:
            link.request("GET", "/health")
            return link.getresponse().status == 200
        except (OSError, http.client.HTTPException):
            return False
        finally:
            link.close()

    def ask(self, png: bytes, told, cancelled, question: str = QUESTION) -> tuple[str, bool]:
        """The answer of the model for the picture, and whether it went to its end. ``told(text)`` at each
        piece of it. ``cancel`` from another thread is ``stop`` or ``hush``."""
        content = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()}},
                   {"type": "text", "text": question}]
        body = json.dumps({"temperature": 0, "max_tokens": MAX_TOKENS, "stream": True, "cache_prompt": False,
                           "messages": [{"role": "user", "content": content}]}).encode()
        if not self._ours():
            raise EngineError("stopped")
        self.said = False
        link = self.link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=SILENCE[bool(self.device)])
        text, whole = "", False
        try:
            if cancelled():
                raise Stopped()
            link.request("POST", "/v1/chat/completions", body,
                         {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
            answer = link.getresponse()
            if answer.status != 200:
                raise EngineError("stopped")
            while line := answer.readline(1 << 20):
                if cancelled():
                    raise Stopped()
                if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
                    continue
                choice = (json.loads(line[5:]).get("choices") or [{}])[0]
                piece = (choice.get("delta") or {}).get("content")
                if isinstance(piece, str) and piece:
                    self.said = True
                    text += piece
                    told(text)
                if choice.get("finish_reason"):
                    whole = choice["finish_reason"] == "stop"
                    break
            else:
                raise Stopped() if cancelled() else EngineError("stopped")   # cut before its end
            return text, whole
        except TimeoutError:
            raise (Stopped() if cancelled() else EngineError("frozen")) from None
        except (OSError, http.client.HTTPException, ValueError, AttributeError):
            raise (Stopped() if cancelled() else EngineError("stopped")) from None
        finally:
            self.link = None
            link.close()

    def hush(self) -> None:
        """Cut the reading going on. A program that has not said a letter yet works on the picture and
        hears nothing: it is ended."""
        link = self.link
        if link is None or not self.said:
            self.stop()
            return
        with contextlib.suppress(OSError, AttributeError):
            link.sock.shutdown(socket.SHUT_RDWR)

    def stop(self) -> None:
        with self.guard:
            self.ended = True
            if self.job is not None:
                self.job.terminate()
            if self.process is not None:
                with contextlib.suppress(OSError):
                    self.process.kill()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    self.process.wait(10)
            if self.job is not None:
                self.job.close()
                self.job = None


class _Kept:
    """The program kept between two readings, by the only thread that reads (``ia``)."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.engine: Engine | None = None
        self.rest: threading.Timer | None = None
        self.card_left = False


KEPT = _Kept()


def _take() -> Engine | None:
    with KEPT.lock:
        if KEPT.rest is not None:
            KEPT.rest.cancel()
            KEPT.rest = None
        return KEPT.engine


def _drop(engine: Engine) -> None:
    with KEPT.lock:
        if KEPT.engine is engine:
            KEPT.engine = None
    engine.stop()


def _rest(engine: Engine) -> None:
    def end() -> None:
        with KEPT.lock:
            if KEPT.rest is not timer or KEPT.engine is not engine:
                return
            KEPT.engine = KEPT.rest = None
        engine.stop()

    timer = threading.Timer(REST, end)
    timer.daemon, timer.name = True, "ia-rest"
    with KEPT.lock:
        if KEPT.engine is engine:
            KEPT.rest = timer
            timer.start()


def read(folders, png: bytes, step, told, cancelled, question: str = QUESTION) -> tuple[str, bool, bool]:
    """The answer for a picture, whether it is whole, and whether the card made it. ``folders()`` gives
    the pieces, checked, when the program must start; ``step(name)`` tells ``demarrage``, ``lecture``."""
    while True:
        engine = _take()
        if engine is not None and not engine.alive():
            _drop(engine)
            engine = None
        try:
            if engine is None:
                step("demarrage")
                pieces = folders()
                device = None if KEPT.card_left else card(Path(pieces["moteur"]) / PROGRAM)
                if cancelled():
                    raise Stopped()
                engine = Engine(pieces, device)
                with KEPT.lock:
                    KEPT.engine = engine
                engine.start(cancelled)
            step("lecture")
            text, whole = engine.ask(png, told, cancelled, question)
            return text, whole, bool(engine.device)
        except EngineError as error:
            _drop(engine)
            if cancelled():
                raise Stopped() from None
            if not engine.device or error.code == "refused":
                raise
            KEPT.card_left = True   # once more, on the processor
        finally:
            if engine is not None:
                _rest(engine)


def hush() -> None:
    """« Annuler »: the reading going on is cut, from another thread."""
    with KEPT.lock:
        engine = KEPT.engine
    if engine is not None:
        engine.hush()


def stop() -> None:
    """The program is ended now: closing of the editor, removal of its files."""
    engine = _take()
    if engine is not None:
        _drop(engine)
