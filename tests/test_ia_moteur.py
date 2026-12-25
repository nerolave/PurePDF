"""The program that holds the large model: its start, its end, its crashes and freezes, its secrets.

The program is a fake, in Python, that behaves as ``mode.txt`` of its folder tells; the real one was
measured by hand (tmp/banc-ia). Windows only, as the readers themselves."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from app.engine import ia_moteur
from app.engine.ia_moteur import EngineError, Stopped

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="the readers exist on Windows only")

FAKE = r'''
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

args = sys.argv[1:]
home = Path(args[args.index("-m") + 1]).parent
told = lambda: (home / "mode.txt").read_text().split()
with open(home / "starts.jsonl", "a") as f:
    f.write(json.dumps({"pid": os.getpid(), "args": args, "env": dict(os.environ)}) + "\n")
if "exit" in told() or ("card-exit" in told() and "none" not in args):
    sys.exit(3)
if "never" in told():
    time.sleep(600)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.end_headers()
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        with open(home / "asks.jsonl", "a") as f:
            f.write(json.dumps({"key": self.headers["Authorization"], "body": json.loads(body)}) + "\n")
        mode = told()
        if "crash" in mode: os._exit(1)
        if "mute" in mode: time.sleep(600)
        self.send_response(200); self.end_headers()
        def say(text, end=None):
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": end}]}).encode() + b"\n\n")
            self.wfile.flush()
        say("<fcel>one")
        if "half" in mode: os._exit(1)
        if "endless" in mode:
            while True:
                say("<fcel>more"); time.sleep(0.05)
        say("<fcel>two<nl>")
        say("", "length" if "long" in mode else "stop")
        self.wfile.write(b"data: [DONE]\n\n")

ThreadingHTTPServer(("127.0.0.1", int(args[args.index("--port") + 1])), H).serve_forever()
'''


@pytest.fixture()
def fake(tmp_path, monkeypatch):
    """``fake(mode)`` sets how the program behaves; ``fake.starts()`` and ``fake.asks()`` what it saw."""
    (tmp_path / "fake.py").write_text(FAKE, encoding="utf-8")
    real = ia_moteur.Engine.command

    def command(self):
        return [sys._base_executable, "-I", str(tmp_path / "fake.py"), *real(self)[1:]]
    monkeypatch.setattr(ia_moteur.Engine, "command", command)
    monkeypatch.setattr(ia_moteur, "KEPT", ia_moteur._Kept())
    monkeypatch.setattr(ia_moteur, "card", lambda program: None)

    class Fake:
        folders = {"moteur": str(tmp_path), "lecteur": str(tmp_path)}

        def __call__(self, mode: str) -> None:
            (tmp_path / "mode.txt").write_text(mode)

        def _lines(self, name: str) -> list[dict]:
            path = tmp_path / name
            return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

        def starts(self):
            return self._lines("starts.jsonl")

        def asks(self):
            return self._lines("asks.jsonl")

        def read(self, cancelled=lambda: False, told=lambda text: None, steps=None):
            return ia_moteur.read(lambda: self.folders, b"\x89PNG picture", (steps if steps is not None else []).append, told, cancelled)
    one = Fake()
    one("")
    yield one
    ia_moteur.stop()


def alive(pid: int) -> bool:
    told = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    return str(pid) in told.split()


def gone(pid: int, within: float = 10) -> bool:
    end = time.monotonic() + within
    while alive(pid):
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def test_one_program_for_two_readings_and_its_answer(fake):
    heard, steps = [], []
    assert fake.read(told=heard.append, steps=steps) == ("<fcel>one<fcel>two<nl>", True, False)
    assert heard[0] == "<fcel>one" and steps == ["demarrage", "lecture"]
    fake.read(steps=steps)
    assert len(fake.starts()) == 1 and steps[2:] == ["lecture"]


def test_it_listens_here_only_with_a_key_that_no_command_line_shows(fake):
    fake.read()
    first = fake.starts()[0]
    args, key = first["args"], first["env"]["LLAMA_API_KEY"]
    assert args[args.index("--host") + 1] == "127.0.0.1"
    assert {"--offline", "--no-ui", "--no-slots", "--log-disable"} <= set(args)
    assert len(key) > 30 and key not in " ".join(args)
    assert fake.asks()[0]["key"] == f"Bearer {key}"
    ia_moteur.stop()
    fake.read()
    assert fake.starts()[1]["env"]["LLAMA_API_KEY"] != key


def test_its_environment_holds_nothing_of_the_user(fake, monkeypatch):
    monkeypatch.setenv("SECRET_TOKEN", "do-not-tell")
    monkeypatch.setenv("LLAMA_ARG_HOST", "0.0.0.0")
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy")
    fake.read()
    env = {name.upper() for name in fake.starts()[0]["env"]}
    assert not env & {"SECRET_TOKEN", "LLAMA_ARG_HOST", "HTTPS_PROXY"}


def test_an_answer_cut_by_its_length_is_not_whole(fake):
    fake("long")
    assert fake.read()[1] is False


@pytest.mark.parametrize("mode", ["exit", "crash", "half"])
def test_a_program_that_ends_is_said_and_the_next_reading_works(fake, mode):
    fake(mode)
    with pytest.raises(EngineError) as told:
        fake.read()
    assert told.value.code == "stopped"
    fake("")
    assert fake.read()[1]


def test_a_frozen_program_is_ended_and_said(fake, monkeypatch):
    monkeypatch.setitem(ia_moteur.SILENCE, False, 1.0)
    fake("mute")
    with pytest.raises(EngineError) as told:
        fake.read()
    assert told.value.code == "frozen"
    assert gone(fake.starts()[0]["pid"])


def test_a_program_that_never_gets_ready_is_ended(fake, monkeypatch):
    monkeypatch.setattr(ia_moteur, "START_WAIT", 1.5)
    fake("never")
    with pytest.raises(EngineError):
        fake.read()
    assert gone(fake.starts()[0]["pid"])


def test_a_failure_of_the_card_goes_once_to_the_processor_and_stays_there(fake, monkeypatch):
    asked = []
    monkeypatch.setattr(ia_moteur, "card", lambda program: asked.append(1) or "Vulkan1")
    fake("card-exit")
    assert fake.read()[1:] == (True, False)
    devices = [s["args"][s["args"].index("--device") + 1] for s in fake.starts()]
    assert devices == ["Vulkan1", "none"]
    ia_moteur.stop()
    fake.read()
    assert len(asked) == 1 and len(fake.starts()) == 3


@pytest.mark.parametrize("mode", ["mute", "endless", "never"])
def test_the_cancel_is_heard_at_any_time(fake, mode):
    fake(mode)
    stop, ended = threading.Event(), []

    def run():
        try:
            fake.read(cancelled=stop.is_set)
        except Exception as error:  # noqa: BLE001
            ended.append(error)
    thread = threading.Thread(target=run)
    thread.start()
    end = time.monotonic() + 20
    while not (fake.starts() if mode == "never" else fake.asks()):
        assert time.monotonic() < end
        time.sleep(0.02)
    time.sleep(0.3)
    stop.set()
    start = time.monotonic()
    ia_moteur.hush()
    thread.join(10)
    assert not thread.is_alive() and time.monotonic() - start < 3
    assert isinstance(ended[0], Stopped)
    if mode != "endless":
        assert gone(fake.starts()[0]["pid"])
    fake("")
    assert fake.read()[1]


def test_an_end_asked_before_the_birth_starts_nothing(fake):
    engine = ia_moteur.Engine(fake.folders, None)
    engine.stop()
    with pytest.raises(EngineError):
        engine.start(lambda: False)
    assert fake.starts() == [] and engine.process is None


def test_the_program_ends_at_rest(fake, monkeypatch):
    monkeypatch.setattr(ia_moteur, "REST", 0.5)
    fake.read()
    assert gone(fake.starts()[0]["pid"])
    assert ia_moteur.KEPT.engine is None
    fake.read()
    assert len(fake.starts()) == 2


def test_the_program_ends_with_the_editor_even_killed(fake, tmp_path):
    fake("")
    root = str(Path(ia_moteur.__file__).parents[2])
    script = tmp_path / "editor.py"
    script.write_text(
        "import sys, time\n"
        f"sys.path[:0] = {[root, *[p for p in sys.path if p]]!r}\n"
        "from app.engine import ia_moteur as m\n"
        "real = m.Engine.command\n"
        f"m.Engine.command = lambda self: [{sys._base_executable!r}, '-I', {str(tmp_path / 'fake.py')!r}, *real(self)[1:]]\n"
        "m.card = lambda program: None\n"
        f"m.read(lambda: {fake.folders!r}, b'x', print, lambda t: None, lambda: False)\n"
        "print('read', flush=True)\ntime.sleep(600)\n", encoding="utf-8")
    editor = subprocess.Popen([sys._base_executable, str(script)], stdout=subprocess.PIPE, text=True,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        while (line := editor.stdout.readline()) and "read" not in line:
            pass
        pid = fake.starts()[0]["pid"]
        assert alive(pid)
    finally:
        editor.kill()
        editor.wait(10)
        editor.stdout.close()
    assert gone(pid)


def test_a_port_taken_by_another_program_receives_no_picture(fake, monkeypatch):
    """Another program of the PC answers on the port: nothing is sent to it."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    got = []

    class Other(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()

        def do_POST(self):
            got.append(self.path)
    other = ThreadingHTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    fake("never")
    kept = ia_moteur.Engine.command

    def command(self):
        args = kept(self)
        self.port = other.server_address[1]
        return args
    monkeypatch.setattr(ia_moteur.Engine, "command", command)
    try:
        with pytest.raises(EngineError):
            fake.read()
    finally:
        other.shutdown()
        other.server_close()
    assert got == []


@pytest.mark.parametrize("address", ["127.0.0.1", "0.0.0.0"])
def test_a_port_shared_with_another_program_receives_no_picture(fake, address):
    """Windows lets two programs listen on one port (SO_REUSEADDR): both must be known."""
    import os
    import socket

    fake.read()
    engine = ia_moteur.KEPT.engine
    assert ia_moteur._holders(engine.port) == {engine.process.pid}
    with socket.socket() as other:
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        other.bind((address, engine.port))
        other.listen()
        assert ia_moteur._holders(engine.port) == {engine.process.pid, os.getpid()}
        with pytest.raises(EngineError):
            engine.ask(b"x", lambda text: None, lambda: False)
    assert len(fake.asks()) == 1


@pytest.mark.parametrize(("told", "name"), [
    ("Available devices:\n  Vulkan0: Intel(R) UHD Graphics (16000 MiB, 15000 MiB free)\n"
     "  Vulkan1: NVIDIA T1200 Laptop GPU (4152 MiB, 3561 MiB free)\n", "Vulkan1"),
    ("  Vulkan0: NVIDIA GeForce (4096 MiB, 900 MiB free)\n", None),
    ("  Vulkan0: AMD Radeon(TM) Graphics (16000 MiB, 15000 MiB free)\n", None),
    ("  Vulkan0: Intel(R) Arc(TM) A770 (16000 MiB, 15000 MiB free)\n", "Vulkan0"),
    ("", None),
])
def test_the_card_chosen(told, name):
    assert ia_moteur.best_card(told) == name
