"""Défaut : une image aux dimensions démesurées dans un petit fichier (bombe de décompression) est acceptée.

Attendu (propriété 5 du passage de sécurité) : une image envoyée par octets dont les dimensions sont
démesurées pour sa taille est refusée par une erreur codée, sans charger le serveur, et les requêtes
suivantes répondent.

Observé : ``overlay.load_image`` décode l'image entière par ``pymupdf.Pixmap`` sans borne sur ses
dimensions. Un PNG de 48 Ko qui annonce 20 000 x 20 000 pixels (400 mégapixels) rend 200 avec un
identifiant d'image ; une variante RVB 8 bits de 746 Ko (16 000 x 16 000) monte le serveur à 2,3 Go de
mémoire de pointe, et s'insère puis s'enregistre. La borne de 20 Mo ne porte que sur les octets du fichier.
"""

from __future__ import annotations

import struct
import zlib

import httpx


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def bomb_png(width: int, height: int) -> bytes:
    """A valid 1 bit grey PNG of ``width`` x ``height`` zero pixels: tiny once deflated."""
    row = b"\x00" * (1 + (width + 7) // 8)
    comp = zlib.compressobj(9)
    body = b"".join(comp.compress(row * 256) for _ in range(height // 256))
    body += comp.compress(row * (height % 256)) + comp.flush()
    ihdr = struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", body) + _chunk(b"IEND", b"")


def test_decompression_bomb_is_refused_with_a_coded_error(server):
    data = bomb_png(20000, 20000)
    # Precondition: the file is small, far below the 20 MB bound of the route.
    assert len(data) < 100_000
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=120) as client:
        r = client.post("/api/overlay/image-file", files={"file": ("b.png", data, "image/png")})
        alive = client.get("/api/overlay/fonts")
    assert alive.status_code == 200
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])
    assert r.json().get("error"), r.text[:200]
