"""Défaut : un PNG tronqué est accepté comme image de signature.

Attendu (propriété 5 du passage de sécurité ; recette 11, image « lisible ») : une image envoyée par
octets et tronquée est refusée par une erreur codée, comme l'est déjà un JPEG tronqué.

Observé : les 60 premiers octets du PNG à couche alpha de ``e03_pdfs.png_alpha()`` (en tête et
morceau de données coupés) rendent 200 avec un identifiant d'image de 80 x 40 : MuPDF complète en
silence les pixels manquants, et l'image incomplète peut être insérée dans le document.
"""

from __future__ import annotations

import httpx

from fixtures import e03_pdfs


def test_truncated_png_is_refused(server):
    whole = e03_pdfs.png_alpha()
    cut = whole[:60]
    # Precondition: the cut really loses data (the whole file is longer).
    assert len(whole) > len(cut) + 10
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        full = client.post("/api/overlay/image-file", files={"file": ("s.png", whole, "image/png")})
        assert full.status_code == 200
        r = client.post("/api/overlay/image-file", files={"file": ("s.png", cut, "image/png")})
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])
    assert r.json().get("error"), r.text[:200]
