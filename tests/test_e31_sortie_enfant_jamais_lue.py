"""Step 31, defect: the window reads only the first line of the standard output of its child.

``_Engine.launch`` (app/window.py) gives the child a pipe for its standard output and reads one
line from it, the address; nothing reads that pipe afterwards. In the child (``python -m app
--serve 0 --child``, which the shortcut « PurePDF » starts as ``pythonw.exe -m app``),
``sys.stdout`` is that pipe, and PyMuPDF writes its messages there (``pymupdf.message``: one
« MuPDF error: syntax error ... » line for every error of a content stream it renders). Once the
pipe is full, the next message blocks the thread that renders, inside the lock of the document:
the document stops answering, every later call waits, and the banner « Le document ne répond
plus » shows for a damaged PDF that the editor displayed before step 31 (the server then wrote
to the console, or to nothing under pythonw). « Fermer de force » gives a new child with a new
pipe, and the same PDF freezes it again after the same number of images.

Expected (recette 31, point 1: the window opens and works as before; point 8 names the damaged
PDF as the case of a child that dies, not one that freezes): every page of a PDF whose content
streams carry syntax errors renders, and the document still answers afterwards, in the child
launched by ``_Engine`` exactly as the window launches it.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pymupdf

PAGES = 60
BROKEN = b"BT /F1 12 Tf 72 72 Td (page) Tj ET /Im9 Do zz@@ ] >> << (unterminated"
RENDER = ("import sys, pymupdf\n"
          "d = pymupdf.open(sys.argv[1])\n"
          "for p in d: p.get_pixmap(matrix=pymupdf.Matrix(0.5, 0.5))\n")


def damaged_pdf(path: Path) -> Path:
    doc = pymupdf.open()
    for i in range(PAGES):
        page = doc.new_page()
        page.insert_text((72, 72), f"page {i + 1}")
        doc.update_stream(page.get_contents()[0], BROKEN)
    doc.save(path)
    return path


def tree(pid: int) -> list:
    import psutil

    try:
        root = psutil.Process(pid)
        return [root, *root.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []


def test_a_damaged_pdf_does_not_freeze_the_child_by_its_own_messages(tmp_path, monkeypatch):
    import httpx
    import psutil

    import app.window as appwin

    copy = Path(__file__).resolve().parents[1]
    if Path(appwin.__file__).resolve().parents[1] != copy:
        raise RuntimeError(f"app.window is not the one of the copy under test: {appwin.__file__}")
    pdf = damaged_pdf(tmp_path / "abime.pdf")
    # precondition, read apart: rendering its pages makes PyMuPDF write far more than a pipe holds
    said = subprocess.run([sys.executable, "-c", RENDER, str(pdf)], capture_output=True,
                          timeout=120)
    if said.returncode != 0 or len(said.stdout) < 16384:
        raise RuntimeError(f"precondition: rendering wrote {len(said.stdout)} bytes on stdout,"
                           f" code {said.returncode}")
    print(f"\nrendering the {PAGES} pages writes {len(said.stdout)} bytes on stdout")

    monkeypatch.chdir(tmp_path)
    engine = appwin._Engine()
    engine.launch()
    members = []
    try:
        engine.wait_ready()
        members = tree(engine.proc.pid)
        port, token = engine.current
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-Editor-Token": token},
                          timeout=15, trust_env=False) as api:
            opened = api.post("/api/document/open-path", json={"path": str(pdf)})
            if opened.status_code != 200:
                raise RuntimeError(f"precondition: open-path answered {opened.status_code}")
            answered = 0
            start = time.monotonic()
            try:
                for n in range(PAGES):
                    reply = api.get(f"/api/document/page/{n}.png", params={"zoom": 0.5})
                    if reply.status_code != 200:
                        raise RuntimeError(f"page {n} answered {reply.status_code}")
                    answered += 1
            except httpx.TimeoutException:
                pass
            print(f"{answered} page images of {PAGES} in {time.monotonic() - start:.1f} s")
            assert answered == PAGES, (
                f"the child stopped answering after {answered} page images of {PAGES}: its"
                " standard output, a pipe the window no longer reads, is full")
            assert api.get("/api/document", timeout=5).status_code == 200
    finally:
        members = members or tree(engine.proc.pid)
        engine.stop()
        _gone, alive = psutil.wait_procs(members, timeout=15)
        for member in alive:
            member.kill()
        assert alive == [], f"processes of the child left: {[m.pid for m in alive]}"
