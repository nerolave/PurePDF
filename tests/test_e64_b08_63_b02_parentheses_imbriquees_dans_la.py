"""Step 64, B08 (63/B02): nested parentheses in the reason of a skipped field.

Defect: « Importer depuis JSON » names each skipped field with its reason between parentheses
(``importMessage`` of app/static/formjson.js: « « nom » (raison) »). The engine gives a text over
the limit of its field the reason « texte plus long que la limite du champ (20 caractères) », so the
message reads « « nom » (texte plus long que la limite du champ (20 caractères)) »: two closing
parentheses in a row. A value of another type than the field gets the same: « type « case »
différent du champ (« liste ») ».

Expected: each reason reads in one piece, without parentheses of its own, so that the message never
nests them.
"""

from __future__ import annotations

import json

import pytest

from app.engine import document, formjson
from fixtures import e63_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def test_no_reason_of_a_skipped_field_carries_parentheses():
    document.open_bytes(f.form_pdf(), name="formulaire.pdf", discard=True)
    out = formjson.import_data(json.dumps({"champs": [
        {"nom": "nom", "valeur": "x" * 21},
        {"nom": "couleur", "type": "case", "valeur": True},
    ]}, ensure_ascii=False).encode("utf-8"))
    reasons = {s["nom"]: s["raison"] for s in out["skipped"]}
    assert set(reasons) == {"nom", "couleur"}, reasons  # both skipped, the setting of the test
    assert "20" in reasons["nom"] and "liste" in reasons["couleur"], reasons
    nested = {name: why for name, why in reasons.items() if "(" in why or ")" in why}
    assert not nested, f"reasons shown between parentheses carry their own: {nested}"
