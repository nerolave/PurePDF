"""Step 64, defect B18 (recette 64, point 19): saving the data of a form in JSON (tool « Formulaire
en JSON » of step 63) opens the save dialog of Windows with the filter « Tous les fichiers (*.*) ».

app/static/formjson.js asks Editor.pickSavePath for a name ending in « _donnees.json »; app/window.py
(_save_types) picks the filters of the dialog from the extension of that name, and knew no « .json ».

Expected: the dialog offers « Fichiers JSON (*.json) » for that name. Tested without the real window,
on the function of app/window.py that picks the filters from the suggested name.
"""

from __future__ import annotations

import re
from pathlib import Path

import app.window as appwin

FORMJSON = Path(__file__).resolve().parents[1] / "app" / "static" / "formjson.js"


def test_the_name_formjson_suggests_gets_the_json_filter():
    source = FORMJSON.read_text(encoding="utf-8")
    suffix = re.search(r'\+ "(_donnees\.json)"', source)
    assert suffix, "formjson.js no longer suggests a name ending in _donnees.json"
    assert appwin._save_types("Contrat de location" + suffix.group(1)) == ("Fichiers JSON (*.json)",)


def test_the_json_filter_ignores_the_case_of_the_extension():
    assert appwin._save_types("C:/Dossier/formulaire_donnees.JSON") == ("Fichiers JSON (*.json)",)
