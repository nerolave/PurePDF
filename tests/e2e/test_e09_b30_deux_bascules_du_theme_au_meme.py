"""Défaut : deux bascules du thème au même instant peuvent laisser retenu un autre thème que celui
affiché, sans aucun message.

Recette 09, point 12 : le thème choisi par le bouton « Thème clair ou sombre » est retenu entre deux
lancements par PUT /api/preferences. La page envoie un PUT par clic sans attendre le précédent, et la
route, synchrone, les traite en parallèle sans ordre garanti : après deux clics donnés dans le même
instant, les deux PUT répondent 200, la page affiche un thème et preferences.json garde l'autre ; le
prochain lancement s'ouvre alors dans le thème que l'utilisateur a quitté. Le test répète la double
bascule jusqu'à 40 fois et ne compte que les essais où les deux PUT ont réussi sans message affiché.

Attendu : quand chaque PUT a répondu 200 et qu'aucun message n'est affiché, le thème retenu dans le
fichier est celui que la page affiche.
"""

from __future__ import annotations

import json


def test_two_toggles_at_once_keep_the_shown_theme(page, _preferences_file):
    statuses = []
    page.on("response", lambda r: statuses.append(r.status)
            if r.url.endswith("/api/preferences") and r.request.method == "PUT" else None)
    exercised = 0
    silent_mismatches = []
    for trial in range(40):
        page.evaluate("document.getElementById('messages').textContent = ''")
        before = len(statuses)
        page.evaluate("() => { const b = document.getElementById('btn-theme'); b.click(); b.click(); }")
        for _ in range(250):
            if len(statuses) >= before + 2:
                break
            page.wait_for_timeout(20)
        page.wait_for_timeout(50)
        done = statuses[before:]
        shown = page.evaluate("document.documentElement.dataset.theme")
        messages = page.locator("#messages .message").count()
        if len(done) != 2 or set(done) != {200} or messages:
            continue
        exercised += 1
        stored = json.loads(_preferences_file.read_text(encoding="utf-8"))["theme"]
        if stored != shown:
            silent_mismatches.append((trial, shown, stored))
            break
    assert not silent_mismatches, f"(trial, shown, stored) after two PUT answered 200: {silent_mismatches}"
    # without a mismatch, the double toggle must have been exercised with two successful PUT
    assert exercised >= 10, f"only {exercised} trials with two PUT answered 200"
