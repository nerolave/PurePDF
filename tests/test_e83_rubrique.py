"""Step 83: the heading of the window « Options » seen last is a setting of options.json, like the others."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.engine.document import DocumentError
from app.routes import options

SCRIPT = Path(__file__).resolve().parents[1] / "app" / "static" / "options.js"
KEYS = ("apparence", "ouverture", "page", "enregistrement", "securite", "garde")


def test_the_page_and_the_route_know_the_same_headings():
    assert options.REGLAGES["rubrique_options"] == KEYS
    assert options.REGLAGES_DEFAULT["rubrique_options"] == "apparence"
    text = SCRIPT.read_text(encoding="utf-8")
    known = re.search(r'rubrique_options: (\[[^]]+\])', text).group(1)
    assert tuple(json.loads(known)) == KEYS


def test_it_is_kept_beside_the_look_and_the_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    options.change({"accent": "rose"})
    options.change_reglages({"zoom_ouverture": "page"})
    assert options.change_reglages({"rubrique_options": "garde"})["rubrique_options"] == "garde"
    stored = json.loads((tmp_path / "options.json").read_text(encoding="utf-8"))
    assert stored["accent"] == "rose" and stored["reglages"] == {"zoom_ouverture": "page", "rubrique_options": "garde"}


@pytest.mark.parametrize("value", ["", "Apparence", "../x", 1, None, True])
def test_an_unknown_heading_is_refused_and_a_stored_one_gives_the_first(value, tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    app = FastAPI()
    app.include_router(options.router)
    with pytest.raises(DocumentError) as refused:
        TestClient(app).put("/api/options/reglages", json={"rubrique_options": value})
    assert refused.value.code == "options_bad_request"
    (tmp_path / "options.json").write_text(json.dumps({"reglages": {"rubrique_options": value}}), encoding="utf-8")
    assert options.read_reglages()["rubrique_options"] == "apparence"
