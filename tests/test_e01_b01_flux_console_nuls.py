"""Defect B01: a frozen executable without console has ``sys.stdout`` and
``sys.stderr`` set to ``None``; ``main()`` must replace them by writable streams,
since any library that writes to them (uvicorn logging, pywebview) would raise.

``print(..., file=None)`` writes to nothing and raises nothing, so the check is on
the streams themselves: not ``None`` after ``main()``, and ``.write()`` works.
"""

from __future__ import annotations


def test_main_replaces_null_console_streams(monkeypatch, tmp_path):
    import multiprocessing

    import app.__main__ as entry
    import app.window

    calls = []
    monkeypatch.setattr(multiprocessing, "freeze_support", lambda: calls.append("freeze"))
    monkeypatch.setattr(app.window, "run", lambda path=None: calls.append(("run", path)))
    monkeypatch.setattr(entry.sys, "stdout", None)
    monkeypatch.setattr(entry.sys, "stderr", None)
    monkeypatch.setattr(entry.sys, "argv", ["app", str(tmp_path / "a.pdf")])
    entry.main()
    assert calls == ["freeze", ("run", str(tmp_path / "a.pdf"))]
    streams = {"stdout": entry.sys.stdout, "stderr": entry.sys.stderr}
    assert all(s is not None for s in streams.values()), f"still None: {streams}"
    for stream in streams.values():
        stream.write("written to a replaced stream\n")
        stream.flush()
