"""Step 77, the update from GitHub, without window: app/mise_a_jour.py and its routes.

Recette points 1, 4, 5, 6 and 8. Every reading goes to a local HTTPS server of the test (certificate
and authority made by the test, tests/test_e77_outils.py) through a source given to the functions;
no test reaches GitHub, and the source of production refuses any network while the preferences of
the tests are in place. The keys of the signatures are a pair made by the test: the real private
key is never read.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from app import __version__, mise_a_jour
from test_e77_outils import (BASE_PATH, DOWNLOAD_PATH, Server, installer_bytes, key_for, manifest,
                             public, publish, signature, signer, source)

ROOT = Path(__file__).resolve().parents[1]
NEXT = "99.1"     # a version higher than any version of the application


@pytest.fixture(autouse=True)
def _fresh_process(monkeypatch):
    monkeypatch.setattr(mise_a_jour, "PROCESS", mise_a_jour._Process())
    yield


@pytest.fixture
def server(tmp_path):
    running = Server(tmp_path / "tls")
    yield running
    running.close()


def wait_for(condition, timeout=15.0):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "the condition was not reached in time"
        time.sleep(0.02)


# ---- point 4: the signature --------------------------------------------------------------------

def test_a_signature_of_the_key_is_valid_and_every_other_is_refused(server):
    raw = manifest(server, NEXT, installer_bytes())
    good = signature(raw)
    assert mise_a_jour.signature_valid(raw, good, public(key_for()))
    # another key, the same file
    assert not mise_a_jour.signature_valid(raw, signature(raw, key_for("other")), public(key_for()))
    # one byte of the file changed
    changed = raw.replace(NEXT.encode(), b"99.2")
    assert not mise_a_jour.signature_valid(changed, good, public(key_for()))
    # one bit of the signature changed, a signature cut, a signature that is not base64
    sig = bytearray(base64.b64decode(good))
    sig[-1] ^= 1
    assert not mise_a_jour.signature_valid(raw, base64.b64encode(bytes(sig)), public(key_for()))
    assert not mise_a_jour.signature_valid(raw, base64.b64encode(bytes(sig[:-1])), public(key_for()))
    assert not mise_a_jour.signature_valid(raw, b"not base64 !", public(key_for()))
    assert not mise_a_jour.signature_valid(raw, b"", public(key_for()))


def _raw_signature(block: bytes, key: dict) -> bytes:
    return pow(int.from_bytes(block, "big"), key["d"], key["n"]).to_bytes(len(block), "big")


def test_the_whole_block_is_compared_never_a_lenient_reading_of_the_padding():
    key = key_for()
    message = b'{"version": "99.1"}'
    size = (key["n"].bit_length() + 7) // 8
    digest = hashlib.sha256(message).digest()
    info = mise_a_jour.SHA256_PREFIX + digest
    good = b"\x00\x01" + b"\xff" * (size - len(info) - 3) + b"\x00" + info
    assert mise_a_jour.verify(message, _raw_signature(good, key), public(key))
    forged = [
        b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest,             # no DigestInfo
        b"\x00\x02" + b"\xff" * (size - len(info) - 3) + b"\x00" + info,                 # block type 2
        b"\x00\x01" + b"\xff" * (size - len(info) - 11) + b"\x00" + info + b"\x00" * 8,  # garbage after
        b"\x00\x01" + b"\xfe" + b"\xff" * (size - len(info) - 4) + b"\x00" + info,       # padding not FF
        b"\x00\x01" + b"\xff" * 8 + b"\x00" + b"\x01" * (size - len(info) - 11) + info,  # bytes hidden in it
    ]
    for block in forged:
        assert len(block) == size
        assert not mise_a_jour.verify(message, _raw_signature(block, key), public(key)), block[:12]
    # a signature not lower than the modulus, a short key, an even exponent
    assert not mise_a_jour.verify(message, key["n"].to_bytes(size, "big"), public(key))
    small = key_for("tls-leaf", 2048)
    assert not mise_a_jour.verify(message, signer().sign(message, small), public(small))
    assert not mise_a_jour.verify(message, _raw_signature(good, key), (key["n"], 2))


def test_the_public_key_of_the_application_is_rsa_3072_and_no_private_part_is_in_the_code():
    n, e = mise_a_jour.PUBLIC_KEY
    assert n.bit_length() == 3072 and e == 65537
    # a modulus of two primes: nothing small divides it (a key typed by hand would show it)
    assert all(n % p for p in range(3, 20000, 2))
    text = (ROOT / "app" / "mise_a_jour.py").read_text(encoding="utf-8")
    assert '"d"' not in text and "PRIVATE KEY" not in text


# ---- point 4: the version ------------------------------------------------------------------------

def test_versions_are_compared_number_by_number():
    assert mise_a_jour.newer("1.10", "1.9")
    assert mise_a_jour.newer("1.43", "1.42")
    assert mise_a_jour.newer("2.0", "1.99")
    assert not mise_a_jour.newer("1.42", "1.42")
    assert not mise_a_jour.newer("1.42.0", "1.42")
    assert not mise_a_jour.newer("1.9", "1.10")
    assert not mise_a_jour.newer("1.41", "1.42")
    for wrong in ("", "1", "v1.43", "1.43a", "1..4", None, 143):
        assert not mise_a_jour.newer(wrong, "1.0"), wrong


@pytest.mark.parametrize("version", [__version__, "1.0"], ids=["equal", "lower"])
def test_a_version_equal_or_lower_is_never_offered_nor_downloaded(server, tmp_path, version):
    publish(server, version, installer_bytes())
    src = source(server)
    release = mise_a_jour.check(src)
    assert release.version == version
    state = mise_a_jour.status(src)
    assert state["phase"] == "rien" and state["release"] is None and not state["shown"]
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.download(release, src, target=tmp_path / "dl")
    assert refused.value.code == "version"
    assert not any(p.startswith(DOWNLOAD_PATH) for p in server.paths()), "not a byte of the installer is read"
    assert not (tmp_path / "dl").exists() or not list((tmp_path / "dl").iterdir())
    assert not mise_a_jour.start_download(src)


# ---- point 4: the file downloaded ----------------------------------------------------------------

def test_the_installer_is_written_as_part_then_renamed_after_its_checks(server, tmp_path):
    data = installer_bytes()
    publish(server, NEXT, data)
    src = source(server)
    release = mise_a_jour.check(src)
    seen = []
    path = mise_a_jour.download(release, src, target=tmp_path / "dl",
                                progress=lambda done, total: seen.append((done, total, sorted(
                                    p.name for p in (tmp_path / "dl").iterdir()))))
    assert path.read_bytes() == data
    assert sorted(p.name for p in (tmp_path / "dl").iterdir()) == [f"PurePDF-Setup_v{NEXT}.exe"]
    assert seen and all(names == [f"PurePDF-Setup_v{NEXT}.exe.part"] for _, _, names in seen)
    assert seen[-1][:2] == (len(data), len(data))


def _refused_download(server, tmp_path, served, code):
    data = installer_bytes()
    publish(server, NEXT, data, served=served)
    src = source(server)
    release = mise_a_jour.check(src)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.download(release, src, target=tmp_path / "dl")
    assert refused.value.code == code
    assert list((tmp_path / "dl").iterdir()) == [], "neither the file nor its .part stays"


def test_a_file_modified_is_refused_and_removed(server, tmp_path):
    data = bytearray(installer_bytes())
    data[1000] ^= 0xFF
    _refused_download(server, tmp_path, bytes(data), "checksum")


def test_a_file_truncated_is_refused_and_removed(server, tmp_path):
    data = installer_bytes()

    def cut(handler):   # no length announced, the connection closes early
        handler.send_response(200)
        handler.end_headers()
        handler.wfile.write(data[: len(data) // 2])

    publish(server, NEXT, data)
    url = json.loads(manifest(server, NEXT, data))["download_url"]
    server.routes[url[len(server.url):]] = cut
    src = source(server)
    release = mise_a_jour.check(src)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.download(release, src, target=tmp_path / "dl")
    assert refused.value.code == "size"
    assert list((tmp_path / "dl").iterdir()) == []


def test_a_connection_lost_in_the_middle_is_refused_and_removed(server, tmp_path):
    data = installer_bytes()

    def lost(handler):   # the whole length announced, half the bytes sent
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data[: len(data) // 2])

    publish(server, NEXT, data)
    url = json.loads(manifest(server, NEXT, data))["download_url"]
    server.routes[url[len(server.url):]] = lost
    src = source(server)
    release = mise_a_jour.check(src)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.download(release, src, target=tmp_path / "dl")
    assert refused.value.code in ("network", "size")   # http.client ends the body early or says so
    assert list((tmp_path / "dl").iterdir()) == []


def test_a_file_longer_than_announced_is_refused(server, tmp_path):
    data = installer_bytes()

    def longer(handler):
        handler.send_response(200)
        handler.end_headers()
        handler.wfile.write(data + b"more")

    publish(server, NEXT, data)
    url = json.loads(manifest(server, NEXT, data))["download_url"]
    server.routes[url[len(server.url):]] = longer
    src = source(server)
    release = mise_a_jour.check(src)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.download(release, src, target=tmp_path / "dl")
    assert refused.value.code == "size"
    assert list((tmp_path / "dl").iterdir()) == []


def test_a_wrong_signature_stops_everything_before_the_download(server):
    raw = publish(server, NEXT, installer_bytes(), key=key_for("other"))
    src = source(server)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.check(src)
    assert refused.value.code == "signature"
    assert mise_a_jour.read_state().get("manifest") is None, "a refused latest.json is never kept"
    assert mise_a_jour.status(src)["phase"] == "rien"
    assert not mise_a_jour.start_download(src)
    assert not any(p.startswith(DOWNLOAD_PATH) for p in server.paths())
    # kept by hand in the state, it is refused again at each reading
    mise_a_jour.write_state({"manifest": base64.b64encode(raw).decode(),
                             "signature": base64.b64encode(signature(raw, key_for("other"))).decode()})
    assert mise_a_jour.stored_release(mise_a_jour.read_state(), src) is None


# ---- point 5: addresses ----------------------------------------------------------------------------

def test_only_https_on_the_repository_and_the_download_servers_of_github():
    ok = ["https://raw.githubusercontent.com/nerolave/PurePDF/main/latest.json",
          "https://github.com/nerolave/PurePDF/releases/download/v1.43/PurePDF-Setup_v1.43.exe",
          "https://objects.githubusercontent.com/github-production-release-asset/1/2?X-Amz=1%2F2",
          "https://release-assets.githubusercontent.com/github-production-release-asset/1/2?sp=r",
          "https://GitHub.com:443/nerolave/PurePDF/releases/download/v1/x.exe"]
    refused = ["http://raw.githubusercontent.com/nerolave/PurePDF/main/latest.json",
               "ftp://github.com/nerolave/PurePDF/x", "file:///C:/x.exe",
               "https://github.com/other/PurePDF/releases/download/v1/x.exe",
               "https://github.com/nerolave/PurePDFx/releases/x.exe",
               "https://github.com/nerolave/PurePDF/../other/x.exe",
               "https://github.com/nerolave/PurePDF/%2e%2e/other/x.exe",
               "https://github.com.evil.example/nerolave/PurePDF/x.exe",
               "https://evil.example/nerolave/PurePDF/x.exe",
               "https://user@github.com/nerolave/PurePDF/x.exe",
               "https://github.com:8443/nerolave/PurePDF/x.exe",
               "https://githubusercontent.com/nerolave/PurePDF/x",
               "https://github.com/nerolave/PurePDF/x .exe", "https://github.com\\@evil.example/nerolave/PurePDF/",
               "https://gíthub.com/nerolave/PurePDF/x", "", None]
    for url in ok:
        assert mise_a_jour.allowed_url(url, mise_a_jour.HOSTS), url
    for url in refused:
        assert not mise_a_jour.allowed_url(url, mise_a_jour.HOSTS), url


def test_a_redirection_inside_the_list_is_followed(server, tmp_path):
    data = installer_bytes()
    publish(server, NEXT, data)
    url = json.loads(manifest(server, NEXT, data))["download_url"]
    asset = "/nerolave/PurePDF/assets/1"
    server.routes[asset] = server.routes.pop(url[len(server.url):])
    server.routes[url[len(server.url):]] = (302, {"Location": server.url + asset}, b"")
    src = source(server)
    path = mise_a_jour.download(mise_a_jour.check(src), src, target=tmp_path / "dl")
    assert path.read_bytes() == data
    assert asset in server.paths()


@pytest.mark.parametrize("target", ["https://evil.example/nerolave/PurePDF/x.exe",
                                    "http://{host}/nerolave/PurePDF/x.exe",
                                    "https://{host}/other/x.exe"],
                         ids=["other host", "http", "other path"])
def test_a_redirection_outside_the_list_stops_everything(server, tmp_path, target):
    data = installer_bytes()
    publish(server, NEXT, data)
    url = json.loads(manifest(server, NEXT, data))["download_url"]
    server.routes[url[len(server.url):]] = (302, {"Location": target.format(host=server.host)}, b"")
    server.routes["/other/x.exe"] = (200, {}, data)
    src = source(server)
    release = mise_a_jour.check(src)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.download(release, src, target=tmp_path / "dl")
    assert refused.value.code == "address"
    assert "/other/x.exe" not in server.paths() and "/nerolave/PurePDF/x.exe" not in server.paths()
    assert list((tmp_path / "dl").iterdir()) == []
    # a redirection of latest.json itself
    server.routes[BASE_PATH + "latest.json"] = (302, {"Location": target.format(host=server.host)}, b"")
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.check(src)
    assert refused.value.code == "address"


@pytest.mark.parametrize("url", ["https://evil.example/nerolave/PurePDF/releases/download/v9/x.exe",
                                 "https://{host}/nerolave/PurePDF/main/x.exe",
                                 "http://{host}/nerolave/PurePDF/releases/download/v9/x.exe",
                                 "https://{host}/nerolave/PurePDF/releases/download/v9/x.msi"],
                         ids=["other host", "not a release", "http", "not an exe"])
def test_an_installer_address_outside_the_releases_is_refused_at_the_reading(server, url):
    publish(server, NEXT, installer_bytes(), download_url=url.format(host=server.host))
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.check(source(server))
    assert refused.value.code == "address"


def test_the_request_carries_nothing_but_its_address_and_the_user_agent(server, tmp_path):
    publish(server, NEXT, installer_bytes())
    src = source(server)
    mise_a_jour.download(mise_a_jour.check(src), src, target=tmp_path / "dl")
    assert len(server.requests) == 3
    for request in server.requests:
        assert request["method"] == "GET"
        assert "?" not in request["path"] and "#" not in request["path"]
        assert request["headers"]["user-agent"] == "PurePDF"
        assert set(request["headers"]) <= {"host", "user-agent", "accept-encoding", "connection"}, request


def test_the_opener_knows_https_alone_and_keeps_no_cookie():
    built = mise_a_jour.opener(mise_a_jour.Source(proxies={}))
    assert set(built.handle_open) == {"https"}
    assert not any(isinstance(h, (urllib.request.HTTPHandler, urllib.request.FileHandler,
                                  urllib.request.FTPHandler, urllib.request.DataHandler,
                                  urllib.request.HTTPCookieProcessor)) for h in built.handlers)
    assert built.addheaders == [("User-Agent", "PurePDF")]


def test_the_source_of_production_makes_no_call_in_the_tests(monkeypatch):
    assert os.environ.get("EDITEUR_PDF_PREFERENCES"), "precondition: the preferences of the tests"
    opened = []
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: opened.append(a) or (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: opened.append(a) or (_ for _ in ()).throw(OSError()))
    assert mise_a_jour.SOURCE is mise_a_jour.PRODUCTION
    assert not mise_a_jour.network_allowed(mise_a_jour.PRODUCTION)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.fetch_release()
    assert refused.value.code == "network"
    assert not mise_a_jour.start_auto()
    assert mise_a_jour.read_state() == {}, "nothing written when nothing is read"
    assert opened == []
    # and the source of production names GitHub alone
    assert mise_a_jour.BASE_URL == "https://raw.githubusercontent.com/nerolave/PurePDF/main/"
    assert set(mise_a_jour.HOSTS) == {"github.com", "raw.githubusercontent.com",
                                      "objects.githubusercontent.com", "release-assets.githubusercontent.com"}
    assert mise_a_jour.PRODUCTION.context is None and mise_a_jour.PRODUCTION.public_key == mise_a_jour.PUBLIC_KEY


# ---- point 1: the rhythm ---------------------------------------------------------------------------

def _reads(server):
    return [p for p in server.paths() if p == BASE_PATH + "latest.json"]


def test_the_automatic_reading_is_made_once_a_day_in_a_thread(server):
    publish(server, NEXT, installer_bytes())
    src = source(server)
    assert mise_a_jour.start_auto(src)
    wait_for(lambda: not mise_a_jour.PROCESS.searching)
    assert len(_reads(server)) == 1
    assert mise_a_jour.read_state()["last_auto"] == mise_a_jour.today()
    state = mise_a_jour.status(src)
    assert state["phase"] == "disponible" and state["shown"] and state["release"]["version"] == NEXT
    assert not mise_a_jour.start_auto(src), "a second reading the same day"
    mise_a_jour.PROCESS = mise_a_jour._Process()   # another tab, another launch: the same day still
    assert not mise_a_jour.start_auto(src)
    assert len(_reads(server)) == 1
    # the next day
    mise_a_jour.change_state(lambda s: s.__setitem__("last_auto", "2000-01-01"))
    assert mise_a_jour.start_auto(src)
    wait_for(lambda: not mise_a_jour.PROCESS.searching)
    assert len(_reads(server)) == 2


def test_the_option_off_stops_every_automatic_reading(server):
    publish(server, NEXT, installer_bytes())
    src = source(server)
    mise_a_jour.set_auto(False)
    assert not mise_a_jour.start_auto(src)
    assert server.requests == []
    # on demand, it still reads
    assert mise_a_jour.start_search(src)
    wait_for(lambda: not mise_a_jour.PROCESS.searching)
    assert mise_a_jour.PROCESS.search_result == "disponible"
    assert len(_reads(server)) == 1


def test_without_network_the_reading_returns_at_once_and_shows_nothing(tmp_path):
    closed = socket.socket()
    closed.bind(("127.0.0.1", 0))
    port = closed.getsockname()[1]
    closed.close()
    src = mise_a_jour.Source(base_url=f"https://127.0.0.1:{port}/nerolave/PurePDF/main/",
                             hosts={f"127.0.0.1:{port}": "/nerolave/PurePDF/"}, proxies={}, timeout=2.0)
    started = time.monotonic()
    assert mise_a_jour.start_auto(src)
    assert time.monotonic() - started < 0.5, "the reading never waits on the way of the caller"
    wait_for(lambda: not mise_a_jour.PROCESS.searching)
    state = mise_a_jour.status(src)
    assert state["phase"] == "rien" and not state["shown"] and state["search"] is None


def test_later_and_ignore_hide_the_point_and_the_box(server):
    publish(server, NEXT, installer_bytes())
    src = source(server)
    mise_a_jour.check(src)
    assert mise_a_jour.status(src)["shown"]
    mise_a_jour.later(src)
    assert not mise_a_jour.status(src)["shown"]
    mise_a_jour.change_state(lambda s: s.__setitem__("later", "2000-01-01"))
    assert mise_a_jour.status(src)["shown"], "« Plus tard » lasts until the next day"
    mise_a_jour.ignore(src)
    assert not mise_a_jour.status(src)["shown"]
    # a newer one than the version ignored shows again
    publish(server, "99.2", installer_bytes())
    mise_a_jour.check(src)
    assert mise_a_jour.status(src)["shown"]


# ---- point 3: the installation, after the closing -------------------------------------------------

def _ready(server, src):
    data = installer_bytes()
    publish(server, NEXT, data)
    mise_a_jour.check(src)
    assert mise_a_jour.start_download(src)
    wait_for(lambda: mise_a_jour.PROCESS.download is None)
    assert mise_a_jour.status(src)["phase"] == "pret", mise_a_jour.PROCESS.error
    return mise_a_jour.download_folder() / f"PurePDF-Setup_v{NEXT}.exe"


def test_the_installer_starts_after_the_closing_only_when_asked(server, monkeypatch):
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    path = _ready(server, src)
    started = []
    assert not mise_a_jour.install_after_closing(src, launch=started.append), "nothing asked"
    assert mise_a_jour.ask_install("fermeture")
    mise_a_jour.tell_documents([r"C:\docs\a.pdf", r"\\nas\share\b.pdf"])
    assert mise_a_jour.install_after_closing(src, launch=started.append)
    assert started == [[str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/MISEAJOUR=1"]]
    state = mise_a_jour.read_state()
    assert "install" not in state and state["reopen"] == {"version": NEXT,
                                                          "paths": [r"C:\docs\a.pdf", r"\\nas\share\b.pdf"]}
    # once only
    assert not mise_a_jour.install_after_closing(src, launch=started.append)
    assert len(started) == 1


def test_an_installer_changed_after_its_download_is_never_started(server, monkeypatch):
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    path = _ready(server, src)
    assert mise_a_jour.ask_install("maintenant")
    data = bytearray(path.read_bytes())
    data[5] ^= 1
    path.write_bytes(bytes(data))
    started = []
    assert not mise_a_jour.install_after_closing(src, launch=started.append)
    assert started == [] and not path.exists()
    state = mise_a_jour.status(src)
    assert state["phase"] == "disponible" and state["install"] is None


def test_the_window_hands_over_to_the_installation_once_closed(monkeypatch):
    from app import window

    called = []
    monkeypatch.setattr(mise_a_jour, "install_after_closing", lambda: called.append(1) or True)
    assert window.update_after_closing() is True and called == [1]
    monkeypatch.setattr(mise_a_jour, "install_after_closing", lambda: 1 / 0)
    assert window.update_after_closing() is False, "a failure never stops the closing"
    text = (ROOT / "app" / "window.py").read_text(encoding="utf-8")
    end = text[text.index("        tabs.stop()\n"):]
    assert end.startswith('        tabs.stop()\n        if closing["allowed"]:\n            update_after_closing()')


def test_the_documents_are_given_again_once_and_only_by_the_new_version(monkeypatch):
    mise_a_jour.write_state({"reopen": {"version": __version__, "paths": [r"C:\a.pdf"]}})
    assert mise_a_jour.take_reopen() == [r"C:\a.pdf"]
    assert mise_a_jour.take_reopen() == []
    mise_a_jour.write_state({"reopen": {"version": NEXT, "paths": [r"C:\a.pdf"]}})
    assert mise_a_jour.take_reopen() == [], "the installation did not happen: nothing opens by itself"


def test_the_installer_goes_once_its_version_is_in_place(server, monkeypatch):
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    path = _ready(server, src)
    monkeypatch.setattr(mise_a_jour, "__version__", NEXT)
    assert mise_a_jour.status(src)["phase"] == "rien"
    assert not path.exists() and "ready" not in mise_a_jour.read_state()


def test_cancel_stops_the_download_and_removes_the_part(server, monkeypatch):
    data = installer_bytes(2_000_000)
    gate = threading.Event()

    def slow(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data[:300_000])
        handler.wfile.flush()
        gate.wait(10)
        try:
            handler.wfile.write(data[300_000:])
        except OSError:
            pass

    publish(server, NEXT, data)
    url = json.loads(manifest(server, NEXT, data))["download_url"]
    server.routes[url[len(server.url):]] = slow
    src = source(server)
    mise_a_jour.check(src)
    assert mise_a_jour.start_download(src)
    part = mise_a_jour.download_folder() / f"PurePDF-Setup_v{NEXT}.exe.part"
    wait_for(lambda: mise_a_jour.status(src)["phase"] == "telechargement"
             and mise_a_jour.status(src)["progress"]["done"] > 0)
    mise_a_jour.cancel_download(src)
    gate.set()
    wait_for(lambda: mise_a_jour.PROCESS.download is None)
    assert not part.exists() and not (mise_a_jour.download_folder() / f"PurePDF-Setup_v{NEXT}.exe").exists()
    assert mise_a_jour.status(src)["phase"] == "disponible"


# ---- the routes --------------------------------------------------------------------------------

def test_the_routes_answer_the_state_and_refuse_a_wrong_body(make_server, server, monkeypatch):
    import urllib.request

    monkeypatch.setattr(mise_a_jour, "SOURCE", source(server))
    publish(server, NEXT, installer_bytes())
    live = make_server()

    def call(path, body=None, method=None):
        request = urllib.request.Request(live.url + "/api/mise-a-jour" + path, method=method or (
            "GET" if body is None else "POST"), headers={**live.headers(), "Content-Type": "application/json"},
            data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as error:
            return error.code, json.loads(error.read())

    status, got = call("")
    assert status == 200 and got["phase"] == "rien" and got["current"] == __version__
    status, got = call("/rechercher", {})
    wait_for(lambda: call("")[1]["searching"] is False)
    status, got = call("")
    assert got["phase"] == "disponible" and got["search"] == "disponible" and got["release"]["notes"]
    assert call("/installer", {"quand": "maintenant"})[0] == 409, "nothing ready"
    assert call("/installer", {"quand": "demain"})[0] == 422
    assert call("/documents", {"paths": "C:/a.pdf"})[0] == 422
    assert call("/option", {"auto": "non"}, "PUT")[0] == 422
    assert call("/option", {"auto": False}, "PUT") == (200, {"auto": False})
    assert call("/option") == (200, {"auto": False})
    assert call("/rouvrir", {}) == (200, {"paths": []})
    # the token is checked as for every route
    request = urllib.request.Request(live.url + "/api/mise-a-jour")
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(request, timeout=10)


# ---- point 6: the private key ------------------------------------------------------------------------

def test_the_tool_writes_the_private_key_outside_the_repository_and_never_prints_it(tmp_path):
    tool = signer()
    lines = []
    folder = tmp_path / "cle"
    assert tool.main(["--dossier", str(folder), "cle"], say=lines.append) == 0
    said = "\n".join(lines)
    data = json.loads((folder / "cle_privee.json").read_text())
    for secret in ("d", "p", "q"):
        assert data[secret] not in said and str(int(data[secret], 16)) not in said
    assert str(folder / "cle_privee.json") in said
    assert "clé USB" in said and "Copiez ce fichier maintenant" in said
    assert "PUBLIC_KEY = (int(" in said and format(int(data["n"], 16), "x")[:64] in said
    # signed, then checked by the application with that public key
    latest = tmp_path / "latest.json"
    latest.write_bytes(b'{"version": "99.1"}')
    lines.clear()
    assert tool.main(["--dossier", str(folder), "signer", str(latest)], say=lines.append) == 2, \
        "a key that is not the one of the application is said"
    sig = (tmp_path / "latest.json.sig").read_bytes()
    assert mise_a_jour.signature_valid(latest.read_bytes(), sig, (int(data["n"], 16), int(data["e"], 16)))
    assert all(data[s] not in "\n".join(lines) for s in ("d", "p", "q"))
    # never replaced
    lines.clear()
    assert tool.main(["--dossier", str(folder), "cle"], say=lines.append) == 2
    assert "jamais remplacée" in "\n".join(lines)


@pytest.mark.parametrize("inside", ["", "tmp/cle", "packaging/dist/cle", "versions/cle", "app"])
def test_the_tool_refuses_a_folder_of_the_repository(inside):
    tool = signer()
    lines = []
    assert tool.main(["--dossier", str(ROOT / inside), "cle"], say=lines.append) == 2
    assert lines and lines[0].startswith("Refusé")
    assert not (ROOT / inside / "cle_privee.json").exists()


_PEM_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----\s+[A-Za-z0-9+/=\s]{100,}-----END")
_JSON_KEY = re.compile(r'"d"\s*:\s*"[0-9a-fA-F]{200,}"')


def test_no_file_followed_by_git_nor_the_spec_of_the_executable_holds_a_private_key():
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True).stdout
    found = []
    for name in filter(None, listed.decode("utf-8").split("\0")):
        path = ROOT / name
        try:
            text = path.read_bytes()[:5_000_000].decode("utf-8", errors="ignore")
        except OSError:
            continue
        if _PEM_KEY.search(text) or _JSON_KEY.search(text) or "cle_privee" in text and name.endswith(".spec"):
            found.append(name)
    assert found == []
    spec = (ROOT / "packaging" / "EditeurPDF.spec").read_text(encoding="utf-8")
    assert "PurePDF-signature" not in spec and "signer_mise_a_jour" not in spec and "cle_privee" not in spec
