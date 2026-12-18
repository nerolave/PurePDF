"""Step 48, B18: whether PUT /api/mentions/style writes style_texte.json is decided by the server,
under the lock, from the file as it is now, never from a copy a page read earlier. Every case
validated sends its style (app/static/mentions.js keepStyle); the write is spared only when the
file already holds that style, or when none was ever kept and the style is Helvetica 12 black.
"""

from __future__ import annotations

import json

import pytest

from app.routes import mentions


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    target.parent.mkdir(parents=True)
    return target.parent


def _kept(folder):
    store = folder / "style_texte.json"
    return json.loads(store.read_text(encoding="utf-8")) if store.exists() else None


def test_the_style_of_a_first_launch_never_kept_writes_nothing(folder):
    assert mentions.set_style({"font": "helv", "size": 12, "color": "#000000"})["style"]["font"] == "helv"
    assert _kept(folder) is None


def test_the_default_style_replaces_a_style_another_tab_kept(folder):
    (folder / "style_texte.json").write_text('{"font": "tiro", "size": 20, "color": "#1e40af"}', encoding="utf-8")
    mentions.set_style({"font": "helv", "size": 12, "color": "#000000"})
    assert _kept(folder) == {"font": "helv", "size": 12.0, "color": "#000000"}


def test_a_style_after_the_file_was_removed_by_another_tab_is_written(folder):
    mentions.set_style({"font": "tiro", "size": 20, "color": "#1E40AF"})
    mentions.reset_style()  # « Réinitialiser le style » of another tab
    mentions.set_style({"font": "tiro", "size": 20, "color": "#1e40af"})
    assert _kept(folder) == {"font": "tiro", "size": 20.0, "color": "#1e40af"}


def test_the_same_style_already_in_the_file_is_not_written_again(folder):
    store = folder / "style_texte.json"
    store.write_text('{"font": "tiro", "size": 20.0, "color": "#1e40af"}', encoding="utf-8")
    before = store.stat().st_mtime_ns
    mentions.set_style({"font": "tiro", "size": 20, "color": "#1e40af"})
    assert store.stat().st_mtime_ns == before
