"""Step 02, point 5 (security pass of the closing): an extract of a protected PDF stays protected.

Defect: a PDF encrypted with an owner password only (no password to open it, but printing
allowed and copying, changing or annotating forbidden) opens with ``unknown_owner`` true; "Enregistrer"
then asks before removing its restrictions (code ``would_remove_protection``). "Extraire" (since step 08
"Sauvegarder dans un nouveau PDF", same route) asks nothing and writes a PDF without encryption and with every permission: the restrictions are
dropped silently.

Expected: the extract keeps the encryption and the permissions of the document, or is refused
with a coded 4xx (as the save does) and writes nothing.
"""

from __future__ import annotations

import httpx
import pymupdf

from fixtures import e02_pdfs as f

PERMISSIONS = pymupdf.PDF_PERM_PRINT


def _restricted_pdf() -> bytes:
    return f.words_pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner-secret", user_pw="",
                       permissions=PERMISSIONS)


def _describe(path) -> dict:
    doc = pymupdf.open(path)
    try:
        return {"encryption": (doc.metadata or {}).get("encryption"), "permissions": doc.permissions}
    finally:
        doc.close()


def test_extract_of_an_owner_restricted_pdf_keeps_its_restrictions(server, tmp_path):
    source = tmp_path / "restricted.pdf"
    source.write_bytes(_restricted_pdf())
    # Precondition, read apart: the source is encrypted and forbids copying and changing.
    before = _describe(source)
    assert before["encryption"] and before["permissions"] & pymupdf.PDF_PERM_MODIFY == 0

    c = httpx.Client(base_url=server.url, headers=server.headers(), timeout=60)
    r = c.post("/api/document/open-file", files={"file": ("restricted.pdf", source.read_bytes(), "application/pdf")})
    assert r.status_code == 200 and r.json()["unknown_owner"] is True, r.text

    out = tmp_path / "extrait.pdf"
    r = c.post("/api/pages/extract", json={"pages": [0, 1], "path": str(out)})
    if r.status_code != 200:
        assert 400 <= r.status_code < 500 and "error" in r.json(), r.text
        assert not out.exists()
        return
    after = _describe(out)
    assert after["encryption"], f"the extract is written without encryption: {after}, source {before}"
    assert after["permissions"] == before["permissions"], f"restrictions changed: {after}, source {before}"
