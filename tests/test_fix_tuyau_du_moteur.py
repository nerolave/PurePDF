"""The engine started as the window starts it (``window._Engine``, its standard input a pipe of the
window) answers when a request loads numpy (2026-12-23: « Fiche de révision » froze PurePDF)."""

from __future__ import annotations

import json
import time
import urllib.request

import pymupdf
import pytest

from app import window


def _ask(engine, path, body=None, timeout=20):
    port, token = engine.current
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", None if body is None else json.dumps(body).encode(),
                                     {"X-Editor-Token": token, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return json.loads(reply.read())


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    started = window._Engine()
    started.launch()
    try:
        started.wait_ready()
        yield started
    finally:
        started._kill()


def test_the_sheet_of_the_highlights_answers_and_so_does_the_engine_after_it(engine, tmp_path):
    source = tmp_path / "cours.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((60, 60), "Un passage du cours")
        page.add_highlight_annot(page.search_for("passage")[0])
        document.save(source)
    _ask(engine, "/api/document/open-path", {"path": str(source)})
    assert "passage" in json.dumps(_ask(engine, "/api/fiche"), ensure_ascii=False)
    assert _ask(engine, "/api/options")


def test_the_engine_still_ends_when_the_window_closes_the_pipe(engine):
    began = time.monotonic()
    engine.proc.stdin.close()
    engine.proc.wait(10)
    assert time.monotonic() - began < 5
