"""Step 48, defect of the closing security pass (round 3), a variant of B05: a read of
style_texte.json made at the same time refuses the write or the removal of the style kept.

In app/routes/mentions.py, ``_STYLE_LOCK`` covers the write (PUT /api/mentions/style) and the
removal (DELETE, « Réinitialiser le style ») but not the read of GET /api/mentions/style
(``get_style`` calls ``read_style`` without the lock), whereas the docstring says « Every read,
change and write of a file holds the one lock of that file ». On Windows a file open for reading
cannot be replaced nor removed: ``os.replace`` and ``unlink`` fail with « Accès refusé » or « le
fichier est utilisé par un autre processus ». Measured in this pass: with four clients reading the
style, 24 of 150 PUT and 73 of 150 DELETE answered 422 ``mentions_write_failed``; the style
chosen is then not kept (the page says « il vaut pour cette séance seulement ») and
« Réinitialiser le style » says « n'a pas pu être supprimé », the old file still there.

Expected (brief of the pass, B05 to retry on style_texte.json: two calls in flight never lose one
of their changes; point 3, « Réinitialiser le style » removes style_texte.json): every PUT and
DELETE answers 200 whatever reads run at the same time.
"""

from __future__ import annotations

import threading

import httpx
import pytest


@pytest.fixture
def folder(tmp_path, monkeypatch):
    target = tmp_path / "prefs" / "preferences.json"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(target))
    return target.parent


def _put(client, server, i):
    return client.put(server.url + "/api/mentions/style", headers=server.headers(),
                      json={"font": "helv", "size": 10 + (i % 20), "color": "#112233"})


def test_reads_at_the_same_time_never_refuse_the_write_nor_the_reset(make_server, folder):
    server = make_server()
    with httpx.Client(timeout=20) as client:
        # the decor, read apart: without reads in flight every write and removal succeeds
        alone = [(_put(client, server, i).status_code,
                  client.delete(server.url + "/api/mentions/style", headers=server.headers()).status_code)
                 for i in range(20)]
    assert alone == [(200, 200)] * 20, alone

    stop = threading.Event()
    reads: list[int] = []

    def reader():
        with httpx.Client(timeout=20) as c:
            while not stop.is_set():
                reads.append(c.get(server.url + "/api/mentions/style", headers=server.headers()).status_code)

    threads = [threading.Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    refused = []
    try:
        with httpx.Client(timeout=20) as client:
            for i in range(150):
                r = _put(client, server, i)
                if r.status_code != 200:
                    refused.append(("PUT", r.status_code, r.json().get("error")))
                r = client.delete(server.url + "/api/mentions/style", headers=server.headers())
                if r.status_code != 200:
                    refused.append(("DELETE", r.status_code, r.json().get("error")))
    finally:
        stop.set()
        for t in threads:
            t.join()
    assert reads and set(reads) == {200}, reads[:5]  # the reads did run, and succeeded
    assert refused == [], (len(refused), refused[:4])
    assert not (folder / "style_texte.json").exists()  # the last « Réinitialiser » removed it
