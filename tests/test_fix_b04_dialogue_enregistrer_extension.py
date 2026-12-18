"""The native save dialog offers the filter of the suggested extension (step 02 B04)."""

from __future__ import annotations

import pytest
import webview

import app.window as appwin


@pytest.mark.parametrize("suggested, expected", [
    ("rapport.docx", ("Documents Word (*.docx)",)),
    ("scan.PNG", ("Images PNG (*.png)",)),
    ("extrait.pdf", ("Fichiers PDF (*.pdf)",)),
    (None, ("Fichiers PDF (*.pdf)",)),
    ("", ("Fichiers PDF (*.pdf)",)),
    ("notes.txt", ("Tous les fichiers (*.*)",)),
])
def test_save_types_follow_the_suggested_extension(suggested, expected):
    assert appwin._save_types(suggested) == expected


def test_pick_save_path_passes_the_matching_filter(monkeypatch):
    captured = {}
    monkeypatch.setattr(appwin, "_preload_window_platform", lambda: None)  # no .NET in a test without the real window (step 32)
    monkeypatch.setattr(appwin.webview, "start",
                        lambda **_k: captured.setdefault("w", webview.windows[-1]))
    appwin.run()
    win = captured["w"]
    try:
        calls = []
        monkeypatch.setattr(win, "create_file_dialog",
                            lambda kind, **kw: calls.append(kw) or "C:/x/a.docx")
        assert win._functions["pick_save_path"]("a.docx") == "C:/x/a.docx"
        assert calls[0]["file_types"] == ("Documents Word (*.docx)",)
    finally:
        if win in webview.windows:
            webview.windows.remove(win)
