"""Step 02, point 8 (security pass of the closing): no clear copy of a protected PDF stays on the disk.

Defect: ``pdf_to_word`` writes the whole document, decrypted (``doc.tobytes()``), to a file
``editeur-pdf-*.pdf`` of the temporary folder of Windows, removed only when the conversion
ends. When the window is closed during the conversion, ``app.window.run`` stops the server,
waits 5 s and returns; the conversion thread dies with the process, so the clear copy of the
protected PDF stays in %TEMP% for good (and a ``.~*.tmp`` stays in the folder chosen).

The child process below is ``app.window.run`` without its window: the same server, then,
once the conversion has started, the same steps as the ``finally`` of ``run`` (``should_exit``,
``join(timeout=5)``, ``document.close()``) and a normal end of the process. TMP and TEMP point
to a folder of the test so that the leftovers are this test's own.

Expected: once the process has ended, no file of the temporary folder holds the document in
clear.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

CHILD = textwrap.dedent(r'''
    import glob, os, sys, tempfile, threading, time
    sys.path.insert(0, sys.argv[1])
    import httpx, pymupdf
    from app.engine import document
    from app.server import create_app
    from app.window import bind_local_socket, start_server

    out_dir = sys.argv[2]
    pdf = pymupdf.open()
    for i in range(400):
        page = pdf.new_page()
        for line in range(30):
            page.insert_text((50, 50 + line * 24), f"ligne {line} page {i} confidentiel", fontsize=11)
    data = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u-pass", owner_pw="o-pass")
    sock = bind_local_socket()
    port = sock.getsockname()[1]
    server, thread = start_server(create_app(token="t", port=port), sock)
    c = httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-Editor-Token": "t"}, timeout=600)
    r = c.post("/api/document/open-file", files={"file": ("secret.pdf", data, "application/pdf")},
               data={"password": "u-pass"})
    print("open", r.status_code, r.json().get("encrypted"), flush=True)

    started, done = threading.Event(), threading.Event()

    def convert():
        try:
            started.set()
            r = c.post("/api/convert/pdf-to-word", json={"path": os.path.join(out_dir, "secret.docx")})
            print("convert", r.status_code, flush=True)
        except Exception as exc:
            print("convert interrupted", type(exc).__name__, flush=True)
        finally:
            done.set()

    threading.Thread(target=convert, daemon=True).start()
    # The conversion of 400 pages lasts minutes: 3 s after the request it is running
    # (read without relying on a file the conversion may or may not write).
    started.wait(30)
    time.sleep(3)
    print("converting", started.is_set() and not done.is_set(), flush=True)
    # The window is closed: what app.window.run does once webview.start returns.
    server.should_exit = True
    thread.join(timeout=5)
    document.close()
''')


def test_closing_during_pdf_to_word_leaves_no_clear_copy(tmp_path):
    script = tmp_path / "child.py"
    script.write_text(CHILD, encoding="utf-8")
    temp = tmp_path / "TEMP"
    out = tmp_path / "out"
    temp.mkdir()
    out.mkdir()
    env = dict(os.environ, TMP=str(temp), TEMP=str(temp))
    run = subprocess.run([_python(), "-W", "ignore", str(script), str(ROOT), str(out)], env=env,
                         capture_output=True, text=True, timeout=600)
    lines = [line for line in run.stdout.splitlines() if not line.startswith("[INFO]")]
    # Preconditions, read apart: the protected document opened, and the conversion was running
    # when the window was closed.
    assert "open 200 True" in lines, (lines, run.stderr[-800:])
    assert "converting True" in lines, (lines, run.stderr[-800:])

    clear = [p.name for p in temp.iterdir() if p.is_file() and b"confidentiel" in _plain(p)]
    assert not clear, f"clear copy of the protected PDF left in the temporary folder: {clear}; child said {lines}"


def _python() -> str:
    """The Python of the first .venv above the project (the one with PyMuPDF), else this one."""
    for folder in [ROOT, *ROOT.parents]:
        candidate = folder / ".venv" / "Scripts" / "python.exe"
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def _plain(path: Path) -> bytes:
    """The text of a PDF left behind when it opens without password, else its raw bytes."""
    import pymupdf

    data = path.read_bytes()
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        return data
    try:
        if doc.needs_pass:
            return b""
        return "".join(page.get_text() for page in doc).encode()
    finally:
        doc.close()
