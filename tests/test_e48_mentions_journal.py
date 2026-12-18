"""Step 48, recipe point 6: a mention of sensitive content (an IBAN) is never written in a log nor in a
message.

The routes of « Mes mentions » (app/routes/mentions.py) are called over HTTP as the page calls them, with
every logger of the process at DEBUG (uvicorn's own included, the server running in a thread of this
process) and the outputs of the process captured: the IBAN is added, changed, moved, set as the place,
refused (too long, an invisible character, a key too many, a broken JSON body, a body that is not an
object, a store that cannot be written), deleted, and laid as a case of « Texte » (/api/textlayer/add, the
route the page calls at « Valider » of a mention laid). No piece of the IBAN may reach a log record, the
outputs, or the answer of a refusal.

The IBANs are invented (the checksum is not even right); the folder of the preferences is one of the test.
"""

from __future__ import annotations

import logging
import re

import httpx
import pytest

from fixtures import e03_pdfs

IBAN = "FR76 1027 8061 9876 5432 1098 765"
OTHER = "DE89 3704 0044 0532 0130 00"


def _pieces(*ibans: str) -> list[str]:
    """Every group of four signs of each IBAN, and each IBAN written without its spaces."""
    out = []
    for iban in ibans:
        out += [g for g in iban.split() if len(g) >= 4]
        out.append(iban.replace(" ", ""))
    return out


@pytest.fixture
def client(make_server, tmp_path, monkeypatch):
    folder = tmp_path / "prefs"
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(folder / "preferences.json"))
    server = make_server()
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=10) as c:
        c.folder = folder
        yield c


@pytest.fixture
def every_log(caplog, client):
    """Every logger of the process at DEBUG, set once the server runs (uvicorn sets its own levels then);
    a logger that does not hand its records to the root one gets the handler of caplog itself."""
    caplog.set_level(logging.DEBUG)
    added = []
    names = [""] + [n for n, x in logging.root.manager.loggerDict.items() if isinstance(x, logging.Logger)]
    names += ["uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "app"]
    for name in dict.fromkeys(names):
        caplog.set_level(logging.DEBUG, logger=name)
        logger = logging.getLogger(name)
        if name and not logger.propagate:
            logger.addHandler(caplog.handler)
            added.append(logger)
    yield caplog
    for logger in added:
        logger.removeHandler(caplog.handler)


def test_an_iban_mention_reaches_no_log_and_no_message(client, every_log, capfd):
    refusals = []

    def refused(r, *codes):
        assert r.status_code >= 400 and r.json()["error"] in codes, r.text
        refusals.append(r.text)

    r = client.post("/api/mentions", json={"text": IBAN})
    assert r.status_code == 200, r.text
    mention = r.json()["mentions"][0]["id"]
    r = client.post("/api/mentions", json={"text": "Lu et approuvé"})
    assert r.status_code == 200
    assert client.put("/api/mentions/" + mention, json={"text": OTHER}).status_code == 200
    assert client.post(f"/api/mentions/{mention}/descendre").status_code == 200
    assert client.post(f"/api/mentions/{mention}/monter").status_code == 200
    assert client.put("/api/mentions/lieu", json={"place": IBAN}).status_code == 200

    refused(client.post("/api/mentions", json={"text": IBAN + " " + "9" * 200}), "mentions_bad_request")
    refused(client.put("/api/mentions/" + mention, json={"text": IBAN + "​"}), "mentions_bad_request")
    refused(client.post("/api/mentions", json={"text": IBAN, "more": IBAN}), "mentions_bad_request")
    refused(client.put("/api/mentions/deadbeef", json={"text": IBAN}), "mentions_unknown")
    refused(client.put("/api/mentions/lieu", json={"place": IBAN + "9" * 80}), "mentions_bad_request")
    for broken in ('{"text": "' + IBAN, '{"text": "' + IBAN + '",}', '"' + IBAN + '"', "[\"" + IBAN + "\"]"):
        r = client.post("/api/mentions", content=broken.encode("utf-8"), headers={"Content-Type": "application/json"})
        assert r.status_code in (400, 422), (broken, r.text)
        refusals.append(r.text)

    # laid as a case of « Texte » and validated: the route the page calls
    r = client.post("/api/document/open-file", files={"file": ("p.pdf", e03_pdfs.pages_pdf(), "application/pdf")})
    assert r.status_code == 200, r.text
    r = client.post("/api/textlayer/add", json={"page": 0, "x": 80, "y": 200, "text": OTHER, "font": "helv",
                                                "size": 12, "color": "#000000"})
    assert r.status_code == 200, r.text
    r = client.post("/api/textlayer/add", json={"page": 0, "x": 80, "y": 200, "text": OTHER, "font": "helv",
                                                "size": 900, "color": "#000000"})
    assert r.status_code >= 400, r.text
    refusals.append(r.text)

    assert client.delete("/api/mentions/" + mention).status_code == 200
    # a store that cannot be written: its refusal holds the name of the file and the reason only
    store = client.folder / "mentions.json"
    store.unlink()
    for lock in client.folder.glob("*.lock"):  # the lock files of B16, which carry no data
        lock.unlink()
    client.folder.rmdir()
    client.folder.write_bytes(b"a file, not a folder")
    refused(client.post("/api/mentions", json={"text": IBAN}), "mentions_write_failed")

    # the capture itself is checked: a DEBUG record of the logger of the routes is caught
    logging.getLogger("app.routes.mentions").debug("canary of the capture")
    out, err = capfd.readouterr()
    logged = every_log.text + "\n".join(rec.getMessage() for rec in every_log.records)
    assert "canary of the capture" in logged
    leaks = {where: [p for p in _pieces(IBAN, OTHER) if re.search(re.escape(p), text)]
             for where, text in (("log", logged), ("stdout", out), ("stderr", err),
                                 ("refusals", "\n".join(refusals)))}
    assert not any(leaks.values()), leaks
