"""Défaut : la lecture du thème au démarrage, quand elle répond après le délai de secours de 1,5 s,
remplace le thème qu'un clic venait de choisir, et la page affiche un autre thème que celui retenu.

Recette 09, point 12 : le choix du bouton « Thème clair ou sombre » est retenu entre deux lancements.
Au démarrage, core.js demande GET /api/preferences ; sans réponse après 1,5 s, la page s'affiche en
clair (secours). Si l'utilisateur clique alors le bouton, la page passe en sombre et PUT écrit
« sombre » (200). Quand la réponse du GET, partie avant le clic, arrive ensuite, themeLoaded applique
le thème qu'elle porte (« clair ») par dessus le choix de l'utilisateur, sans message : la page montre
clair, le fichier garde sombre, et le lancement suivant s'ouvre dans le thème que l'écran ne montrait pas.

Le test retient la réponse réelle du serveur au GET (lue au moment de la requête, avant le clic, sur
un fichier de préférences absent : premier lancement), la livre après le clic et son PUT, puis compare
le thème affiché au thème du fichier.

Attendu : une fois tout répondu, le thème affiché est celui que preferences.json retient.
"""

from __future__ import annotations

import json

import pytest


def test_late_startup_read_keeps_the_theme_clicked(browser, server, _preferences_file):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    try:
        held = []

        def hold_first_get(route):
            if route.request.method == "GET" and not held:
                # the real answer of the server, read now (before the click), delivered later
                held.append((route, route.fetch()))
                return
            route.continue_()

        context.route("**/api/preferences", hold_first_get)
        page = context.new_page()
        page.set_default_timeout(10000)
        puts = []
        page.on("response", lambda r: puts.append(r.status)
                if r.url.endswith("/api/preferences") and r.request.method == "PUT" else None)
        page.goto(server.page_url)

        # decor: the read of the theme is held, its real answer is "clair" (no file yet)
        for _ in range(250):
            if held:
                break
            page.wait_for_timeout(20)
        assert len(held) == 1
        route, answer = held[0]
        assert answer.status == 200 and answer.json() == {"theme": "clair"}, answer.text()
        assert not _preferences_file.exists()

        # the fallback of 1.5 s shows the page while the read is still on its way
        try:
            page.wait_for_function("!!document.documentElement.dataset.theme", timeout=5000)
            shown_before_read = True
        except Exception:
            shown_before_read = False  # a page that waits for the read cannot be clicked before it
        if shown_before_read and not page.evaluate("document.getElementById('btn-theme').disabled"):
            assert page.evaluate("document.documentElement.dataset.theme") == "clair"
            page.get_by_role("button", name="Changer de thème", exact=True).click()
            for _ in range(250):
                if puts:
                    break
                page.wait_for_timeout(20)
            if puts:
                assert puts == [200], puts
                assert json.loads(_preferences_file.read_text(encoding="utf-8")) == {"theme": "sombre"}

        route.fulfill(response=answer)
        page.evaluate("Editor.ready")
        page.wait_for_timeout(300)

        shown = page.evaluate("document.documentElement.dataset.theme")
        stored = (json.loads(_preferences_file.read_text(encoding="utf-8"))["theme"]
                  if _preferences_file.exists() else "clair")
        messages = page.locator("#messages .message").all_text_contents()
        assert shown == stored, f"shown {shown!r}, kept in preferences.json {stored!r}, messages {messages}"
    finally:
        context.close()
