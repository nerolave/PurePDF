"""Step 31, defect: « Fermer de force » during a save leaves the half written temporary file
next to the document, for good.

``save`` (app/engine/document.py) writes the document to ``.~<random>.tmp`` in the folder of the
target, then moves it on the target; on a failure it removes that temporary file. « Fermer de
force » (``restart_engine``, ``_Engine.restart`` of app/window.py) kills the child in the middle
of the write: the original stays intact (point 12), but nothing removes the half written
``.~*.tmp``, neither the window nor the new child, and it stays in the folder of the user (a
share of the NAS included) with half the content of the document.

Expected (recette 31, point 12, convention 4: the save goes through a temporary file that is
removed on any failure): after « Fermer de force » during a save, the folder of the document
holds the original only, intact.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pymupdf
import pytest

from test_e31_moteur import routes_package, tree


def _pdf(path: Path) -> Path:
    doc = pymupdf.open()
    for i in range(3):
        doc.new_page().insert_text((72, 72), f"page {i + 1}")
    doc.save(path)
    return path


def test_force_close_during_a_save_leaves_no_temporary_file(tmp_path, monkeypatch):
    import httpx
    import psutil

    import app.window as appwin

    copy = Path(__file__).resolve().parents[1]
    if Path(appwin.__file__).resolve().parents[1] != copy:
        raise RuntimeError(f"app.window is not the one of the copy under test: {appwin.__file__}")
    folder = tmp_path / "docs"
    folder.mkdir()
    pdf = _pdf(folder / "original.pdf")
    original = pdf.read_bytes()
    signal = tmp_path / "half-written"
    routes = tmp_path / "routes"
    monkeypatch.setenv("EDITOR_TEST_ROUTES", routes_package(routes))
    monkeypatch.setenv("PYTHONPATH", str(routes))
    run_dir = tmp_path / "cwd"
    run_dir.mkdir()
    monkeypatch.chdir(run_dir)

    engine = appwin._Engine()
    engine.launch()
    seen = {}
    try:
        engine.wait_ready()
        for m in tree(engine.proc.pid):
            seen[m.pid] = m
        port, token = engine.current
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-Editor-Token": token},
                          timeout=120, trust_env=False) as api:
            if api.post("/api/document/open-path", json={"path": str(pdf)}).status_code != 200:
                raise RuntimeError("precondition: the document did not open")
            if api.post("/api/pages/rotate", json={"pages": [0], "delta": 90}).status_code != 200:
                raise RuntimeError("precondition: the rotation failed")
            if api.post("/api/e31/slow-write",
                        json={"pause": 60, "signal": str(signal)}).status_code != 200:
                raise RuntimeError("precondition: no route of the tests in the child")

            def save():
                try:
                    api.post("/api/document/save", json={})
                except Exception:  # noqa: BLE001 - cut by « Fermer de force »
                    pass

            threading.Thread(target=save, daemon=True).start()
            deadline = time.monotonic() + 30
            while not signal.exists():
                if time.monotonic() > deadline:
                    raise RuntimeError("precondition: the save never started writing")
                time.sleep(0.1)
            partial = [p.name for p in folder.iterdir() if p.name.startswith(".~")]
            if len(partial) != 1:
                raise RuntimeError(f"precondition: no temporary file being written: {partial}")
            print(f"\nwriting {partial[0]} when « Fermer de force » is clicked")

            address = engine.restart(token)  # what « Fermer de force » calls
        if "#token=" not in address:
            raise RuntimeError(f"precondition: the restart gave no address: {address}")
        for m in tree(engine.proc.pid):
            seen[m.pid] = m
        port, token = engine.current
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", headers={"X-Editor-Token": token},
                          timeout=30, trust_env=False) as api:
            if api.get("/api/document").status_code != 200:
                raise RuntimeError("precondition: the new child does not answer")
        time.sleep(1)
        assert pdf.read_bytes() == original
        left = sorted(p.name for p in folder.iterdir())
        assert left == ["original.pdf"], (
            f"after « Fermer de force » during a save, the folder of the document holds {left}")
    finally:
        engine.stop(wait=2)
        _gone, alive = psutil.wait_procs(list(seen.values()), timeout=15)
        for member in alive:
            member.kill()
        assert not alive, f"processes of the child left: {[m.pid for m in alive]}"
