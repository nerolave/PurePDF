"""Défaut : un texte en police de Windows ajouté à un fichier déjà enrichi par l'éditeur disparaît.

Recette 03, points 4 et 6 : relu, chaque mot saisi se retrouve par ``get_text`` dans la police
choisie, et jamais un caractère n'est perdu ou remplacé en silence.

Geste : ajouter « abc » en Arial, enregistrer sous premier.pdf ; rouvrir premier.pdf, ajouter
« xyz QW » en Arial, enregistrer sous second.pdf. Observé : relu, second.pdf rend « abc » puis six
caractères ``\\x00`` au lieu de « xyz QW », et la ligne ne laisse aucun pixel sombre au rendu. Le nom de
ressource de la police est stable (``EPDF`` + empreinte du nom du fichier) : la page rouverte porte déjà
cette police, réduite à « abc » par l'enregistrement précédent, et ``insert_text`` la réutilise sans
les nouvelles lettres ; aucun message n'est donné.
"""

from __future__ import annotations

import httpx
import pymupdf

from fixtures import e03_pdfs


def _text(client, y, words):
    r = client.post("/api/overlay/text", json={"page": 0, "x": 100, "y": y, "text": words,
                                               "font": "win:arial.ttf", "size": 20, "color": "#000000"})
    assert r.status_code == 200, r.text


def test_text_added_in_arial_to_a_reopened_file_is_written(server, tmp_path):
    first, second = tmp_path / "premier.pdf", tmp_path / "second.pdf"
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=60) as client:
        fonts = [f["id"] for f in client.get("/api/overlay/fonts").json()["fonts"]]
        assert "win:arial.ttf" in fonts  # precondition: Arial is offered on this machine
        r = client.post("/api/document/open-file",
                        files={"file": ("p.pdf", e03_pdfs.pages_pdf(embed_font=False), "application/pdf")})
        assert r.status_code == 200
        _text(client, 200, "abc")
        assert client.post("/api/document/save", json={"path": str(first)}).status_code == 200
        # Precondition: the first file reads back with its Arial line.
        doc = pymupdf.open(first)
        assert "abc" in doc[0].get_text()
        doc.close()
        r = client.post("/api/document/open-path", json={"path": str(first), "discard": True})
        assert r.status_code == 200, r.text
        _text(client, 300, "xyz QW")
        assert client.post("/api/document/save", json={"path": str(second)}).status_code == 200
    doc = pymupdf.open(second)
    text = doc[0].get_text()
    pix = doc[0].get_pixmap(clip=pymupdf.Rect(95, 295, 260, 330))
    doc.close()
    dark = sum(1 for i in range(0, len(pix.samples), pix.n) if pix.samples[i] < 128)
    assert "xyz" in text and "QW" in text, f"second line read back as {text!r}"
    assert dark > 0, "the second line leaves no ink on the rendered page"
