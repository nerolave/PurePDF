"""Step 54, points 2 to 5 and 9: the command line of the menu of Windows (app/__main__.py, app/window.py).

``--assembler <pdf> ...`` and ``--cherchable <pdf>``; a path alone (double click, « Ouvrir avec »)
opens as before. The Explorer may start one process per file chosen: the first gathers the paths
of the others by a pipe (``gather``), so one document is made of them all, in one window or one
tab of the window already open (the pipe of step 34 carries the action). A command line refused
(unknown option, missing file, no file) says why and ends before anything starts: no window, no
child, no pipe left. No real window, no box of Windows: ``say_refusal`` is replaced, and a child
Python has a console, so it writes its refusal to its error output.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest

import app.__main__ as entry
from app import window as appwin
from fixtures import e54_pdfs

ROOT = Path(__file__).resolve().parents[1]
CHILD_ENV = {"PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}


@pytest.fixture
def files(tmp_path):
    made = e54_pdfs.write_set(tmp_path / "choix", {f"f{i}.pdf": e54_pdfs.labelled(f"f{i}") for i in range(3)})
    return [str(p) for p in made.values()]


@pytest.fixture
def own_pipes(monkeypatch, tmp_path):
    """The pipes of this test apart from any window of the PC (instance_address reads it)."""
    monkeypatch.setenv("EDITOR_CDP_USER_DATA", str(tmp_path / "wv2"))
    return str(tmp_path / "wv2")


# ---- parse ---------------------------------------------------------------------------------------------

def test_a_path_alone_opens_as_before(files):
    assert entry.parse([]) == ("open", None)
    assert entry.parse([files[0]]) == ("open", files[0])
    assert entry.parse(["absent.pdf"]) == ("open", "absent.pdf")  # the page says it, as before
    assert entry.parse(["--serve", "0", "--child"]) == ("serve", 0, True)
    assert entry.parse(["--serve"]) == ("serve", 0, False)


def test_the_two_verbs(files):
    assert entry.parse(["--assembler", *files]) == ("assemble", [os.path.abspath(f) for f in files])
    assert entry.parse(["--cherchable", files[1]]) == ("searchable", os.path.abspath(files[1]))


@pytest.mark.parametrize("args, said", [
    (["--inconnu"], "Option inconnue : --inconnu"),
    (["--assembler"], "Aucun fichier n'a été donné"),
    (["--cherchable"], "Aucun fichier n'a été donné"),
    (["--assembler", "--autre"], "Option inconnue : --autre"),
    (["--assembler", "C:\\nulle\\part\\absent.pdf"], "Fichier introuvable : C:\\nulle\\part\\absent.pdf"),
])
def test_refusals_name_their_cause(args, said):
    kind, message = entry.parse(args)
    assert kind == "refuse" and said in message


def test_searchable_takes_one_file_and_assemble_a_bounded_list(files):
    assert entry.parse(["--cherchable", *files[:2]])[0] == "refuse"
    many = ["--assembler", *([files[0]] * (appwin.ASSEMBLE_MAX_FILES + 1))]
    assert entry.parse(many)[0] == "refuse"


# ---- main ----------------------------------------------------------------------------------------------

@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(appwin, "run", lambda path=None, action=None: seen.append(("run", path, action)))
    monkeypatch.setattr(appwin, "serve", lambda *a, **k: seen.append(("serve", a, k)))
    monkeypatch.setattr(appwin, "say_refusal", lambda text: seen.append(("refusal", text)))
    return seen


def main_with(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["EditeurPDF.exe", *args])
    entry.main()


def test_main_refuses_before_anything_starts(monkeypatch, calls):
    monkeypatch.setattr(appwin, "gather", lambda paths: calls.append(("gather", paths)))
    with pytest.raises(SystemExit) as ended:
        main_with(monkeypatch, "--inconnu")
    assert ended.value.code == entry.REFUSED
    assert calls == [("refusal", "Option inconnue : --inconnu")]


def test_main_gives_the_window_the_lot_gathered(monkeypatch, calls, files):
    monkeypatch.setattr(appwin, "gather", lambda paths: [*paths, files[2], files[0]])
    main_with(monkeypatch, "--assembler", files[0], files[1])
    assert calls == [("run", None, ("assemble", [os.path.abspath(f) for f in files[:2]] + [files[2]]))]


def test_main_opens_one_file_alone_as_a_double_click(monkeypatch, calls, files):
    monkeypatch.setattr(appwin, "gather", lambda paths: list(paths))
    main_with(monkeypatch, "--assembler", files[0])
    assert calls == [("run", os.path.abspath(files[0]), None)]


def test_main_of_a_file_gathered_by_another_process_does_nothing(monkeypatch, calls, files):
    monkeypatch.setattr(appwin, "gather", lambda paths: None)
    main_with(monkeypatch, "--assembler", files[0])
    assert calls == []


def test_main_searchable_and_plain_path(monkeypatch, calls, files):
    main_with(monkeypatch, "--cherchable", files[0])
    main_with(monkeypatch, files[1])
    assert calls == [("run", None, ("searchable", os.path.abspath(files[0]))), ("run", files[1], None)]


def test_a_refused_command_line_ends_at_once_without_child_nor_window(tmp_path):
    for args, said in ((["--inconnu"], "Option inconnue"), (["--assembler"], "Aucun fichier"),
                       (["--cherchable", str(tmp_path / "absent.pdf")], "Fichier introuvable")):
        started = time.monotonic()
        # the interpreter itself: the python.exe of a venv on Windows is a launcher that starts it as a child
        python = getattr(sys, "_base_executable", None) or sys.executable
        proc = subprocess.Popen([python, "-m", "app", *args], cwd=ROOT, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, env={**os.environ, **CHILD_ENV},
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        watched = psutil.Process(proc.pid)
        children = set()
        while proc.poll() is None and time.monotonic() - started < 30:
            try:
                for c in watched.children(recursive=True):
                    try:
                        if c.name().lower() == "conhost.exe":
                            continue  # the console host Windows gives any console program, not ours
                        children.add((c.pid, c.name(), " ".join(c.cmdline())))
                    except psutil.Error:
                        children.add((c.pid, "?", "?"))
            except psutil.NoSuchProcess:
                break
            time.sleep(0.01)
        out, err = proc.communicate(timeout=30)
        assert proc.returncode == entry.REFUSED, (args, err)
        assert said in err.decode("utf-8", "replace"), err
        assert children == set(), f"{args}: a child was started"


# ---- the pipe of the window carries the actions -------------------------------------------------------

def test_the_pipe_of_the_window_takes_an_action_and_starts_no_child(own_pipes, files, monkeypatch):
    got = []
    holder = appwin._Instance(appwin.instance_address())
    if not holder.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    holder.deliver_to(got.append)
    launched = []
    monkeypatch.setattr(appwin._Engine, "launch", lambda self: launched.append(self))
    try:
        appwin.run(action=("assemble", files))
        appwin.run(action=("searchable", files[0]))
        appwin.run(files[1])  # a double click, as before
    finally:
        holder.close()
    assert launched == []
    assert got == [("assemble", files), ("searchable", files[0]), files[1]]


def test_the_pipe_drops_a_malformed_action(own_pipes):
    got = []
    holder = appwin._Instance(appwin.instance_address())
    if not holder.claim():
        raise RuntimeError("precondition: the pipe of this test is free")
    holder.deliver_to(got.append)
    try:
        for message in ({"assemble": []}, {"assemble": "a.pdf"}, {"assemble": [1]}, {"searchable": None},
                        {"searchable": "a.pdf", "open": "b.pdf"}, {"other": "a.pdf"},
                        {"assemble": ["a.pdf"] * (appwin.ASSEMBLE_MAX_FILES + 1)}):
            assert not appwin.hand_over_message(holder.address, message, wait=1), message
        assert got == []
        assert appwin.hand_over_message(holder.address, {"assemble": ["a.pdf"]})
        assert got == [("assemble", ["a.pdf"])]
    finally:
        holder.close()


def test_the_page_gets_the_script_of_each_action():
    script = appwin._page_script(("assemble", ["C:\\a b\\x.pdf"]))
    assert 'Editor.e54.assemble(["C:\\\\a b\\\\x.pdf"])' in script and script.endswith(": false")
    assert "Editor.e54.searchable(\"C:\\\\x.pdf\")" in appwin._page_script(("searchable", "C:\\x.pdf"))
    assert appwin._page_script("C:\\x.pdf") == appwin._open_script("C:\\x.pdf")


def test_a_first_launch_puts_the_action_in_the_fragment(files):
    from urllib.parse import parse_qs

    def read(fragment):
        return {k: v[0] for k, v in parse_qs(fragment.lstrip("&")).items()}

    assert json.loads(read(appwin._fragment(("assemble", files)))["e54assemble"]) == files
    assert read(appwin._fragment(("searchable", files[0]))) == {"e54cherchable": files[0]}
    assert read(appwin._fragment(files[0])) == {"open": files[0]}
    assert appwin._fragment(None) == ""


# ---- several processes, one document -------------------------------------------------------------------

GATHER_CHILD = """
import json, sys
from app import window
print(json.dumps(window.gather([sys.argv[1]], quiet=float(sys.argv[2]), longest=10.0)), flush=True)
"""


def test_one_process_per_file_gathers_one_lot(own_pipes, files, tmp_path):
    script = tmp_path / "gather_child.py"
    script.write_text(GATHER_CHILD, encoding="utf-8")
    env = {**os.environ, **CHILD_ENV, "EDITOR_CDP_USER_DATA": own_pipes}
    procs = []
    for path in files:  # as the Explorer: one process per file, a few milliseconds apart
        procs.append(subprocess.Popen([sys.executable, str(script), path, "2.0"], cwd=ROOT,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
        time.sleep(0.02)
    answers = []
    for proc in procs:
        out, err = proc.communicate(timeout=60)
        assert proc.returncode == 0, err
        answers.append(json.loads(out.decode().strip().splitlines()[-1]))
    lots = [a for a in answers if a is not None]
    assert len(lots) == 1, answers
    assert sorted(lots[0]) == sorted(os.path.abspath(f) for f in files)


def test_gather_alone_answers_its_own_paths_and_frees_its_pipe(own_pipes, files):
    started = time.monotonic()
    assert appwin.gather([files[0]], quiet=0.2, longest=2.0) == [os.path.abspath(files[0])]
    assert time.monotonic() - started < 2.5
    again = appwin._Instance(appwin.gather_address())
    assert again.claim(), "the pipe of the gathering stayed taken"
    again.close()


def test_gather_in_threads_of_one_process(own_pipes, files):
    answers = {}

    def one(path):
        answers[path] = appwin.gather([path], quiet=1.0, longest=5.0)

    threads = [threading.Thread(target=one, args=(p,)) for p in files]
    for t in threads:
        t.start()
        time.sleep(0.05)
    for t in threads:
        t.join(15)
    lots = [a for a in answers.values() if a is not None]
    assert len(lots) == 1 and sorted(lots[0]) == sorted(files)
