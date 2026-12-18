"""Step 02, point 7 (security pass of the closing): a failed "PDF vers images" leaves the files intact.

Defect: ``pdf_to_images`` replaces the PNG files one after the other. When the write of one page
fails (here the file of page 2 is held open by another program, so Windows refuses to replace
it), the files of the pages before it are already replaced, and the page says
"L'écriture du fichier a échoué ; aucun fichier existant n'a été modifié", which is false.

Expected: after a failure every existing file is intact byte for byte (what the message says).
"""

from __future__ import annotations

import httpx

from fixtures import e02_pdfs as f


def test_failed_pdf_to_images_leaves_every_existing_file_intact(server, tmp_path):
    c = httpx.Client(base_url=server.url, headers=server.headers(), timeout=60)
    r = c.post("/api/document/open-file", files={"file": ("doc.pdf", f.words_pdf(), "application/pdf")})
    assert r.status_code == 200, r.text
    old = {}
    for n in (1, 2, 3):
        path = tmp_path / f"img_p{n:03d}.png"
        path.write_bytes(b"OLD %d" % n)
        old[path] = path.read_bytes()

    held = open(tmp_path / "img_p002.png", "rb")  # another program has page 2 open
    try:
        r = c.post("/api/convert/pdf-to-images",
                   json={"pages": [0, 1, 2], "path": str(tmp_path / "img.png"), "overwrite": True})
    finally:
        held.close()
    # Precondition, read apart: the conversion did fail.
    assert r.status_code >= 400, r.text

    changed = [p.name for p, data in old.items() if p.read_bytes() != data]
    assert not changed, (f"failed with {r.status_code} {r.json().get('error')} but replaced {changed}; "
                         "the page says no existing file was changed")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["img_p001.png", "img_p002.png", "img_p003.png"]
