"""Défaut : un caractère de substitution isolé (U+D800) dans le texte fait rendre une erreur 500.

Attendu (recette 18) : une entrée invalide rend une erreur codée que la page traduit en français,
jamais une erreur 500 ; le document reste inchangé.

Observé : POST /api/overlay/text avec ``"text": "\\ud800"`` (JSON valide, et ce que rend
``JSON.stringify`` d'une chaîne qui porte une moitié d'émoji) : ``check_text`` lève bien
``unsupported_chars``, mais l'erreur porte le caractère brut dans ``chars`` ; le gestionnaire
d'erreur ne sait pas l'encoder en UTF-8 (``UnicodeEncodeError: surrogates not allowed``) et le serveur
rend 500 « Internal Server Error ».
"""

from __future__ import annotations

import httpx

from fixtures import e03_pdfs


def test_lone_surrogate_in_text_gets_a_coded_error(server):
    body = ('{"page": 0, "x": 100, "y": 100, "text": "a\\ud800b", "font": "helv", "size": 12,'
            ' "color": "#000000"}')
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post("/api/document/open-file",
                        files={"file": ("p.pdf", e03_pdfs.pages_pdf(embed_font=False), "application/pdf")})
        assert r.status_code == 200
        revision = r.json()["revision"]
        # Precondition: the same body with a plain letter is written (the route works).
        ok = client.post("/api/overlay/text", content=body.replace("\\ud800", "c"),
                         headers={"Content-Type": "application/json"})
        assert ok.status_code == 200, ok.text
        client.post("/api/document/undo")
        revision = client.get("/api/document").json()["revision"]
        r = client.post("/api/overlay/text", content=body, headers={"Content-Type": "application/json"})
        info = client.get("/api/document").json()
    assert info["revision"] == revision and info["can_undo"] is False
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])
    assert r.json().get("error"), r.text[:200]
