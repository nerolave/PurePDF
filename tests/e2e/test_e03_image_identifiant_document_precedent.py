"""Défaut : l'identifiant d'une image chargée pour un document précédent s'insère dans le suivant.

Attendu (propriété 5 du passage de sécurité) : un identifiant d'image d'un document précédent est
refusé par une erreur codée, et le document ouvert n'est pas modifié.

Observé : les images chargées vivent dans un dictionnaire global du processus (``overlay._images``),
qu'aucune ouverture de document ne vide : l'identifiant obtenu sous a.pdf, envoyé à
POST /api/overlay/image après l'ouverture de b.pdf, rend 200 et écrit l'image dans b.pdf.
"""

from __future__ import annotations

import httpx
import pytest

from fixtures import e03_pdfs


class Precondition(Exception):
    """A step before the assertion failed: not the expected failure of the reported defect."""


def _open(client, name, data):
    r = client.post("/api/document/open-file", files={"file": (name, data, "application/pdf")},
                    data={"discard": "true"})
    if r.status_code != 200:
        raise Precondition(r.text)
    return r.json()


def test_image_id_of_a_previous_document_is_refused(server):
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        _open(client, "a.pdf", e03_pdfs.pages_pdf(embed_font=False))
        held = client.post("/api/overlay/image-file",
                           files={"file": ("s.png", e03_pdfs.png_alpha(), "image/png")})
        if held.status_code != 200:
            raise Precondition(held.text)
        image = held.json()["id"]
        info_b = _open(client, "b.pdf", e03_pdfs.form_pdf())
        # Precondition: b.pdf is open, unmodified, with nothing to undo.
        if info_b["name"] != "b.pdf" or info_b["can_undo"] is not False:
            raise Precondition(str(info_b))
        r = client.post("/api/overlay/image", json={"page": 0, "rect": [100, 300, 180, 340],
                                                    "image": image})
        info = client.get("/api/document").json()
    assert info["revision"] == info_b["revision"] and info["can_undo"] is False, \
        f"image of a.pdf written into b.pdf (status {r.status_code})"
    assert 400 <= r.status_code < 500 and r.json().get("error"), r.text[:200]
