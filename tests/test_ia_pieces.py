"""Installation of the optional readers of tables: signed list, sizes, digests, cuts, removal.

Every piece is a fake of a few bytes, served by a local HTTPS server and signed by a key made by the
tests: nothing is downloaded, no real key is read."""

from __future__ import annotations

import errno
import hashlib
import io
import json
import threading
import time
import zipfile

import pytest
import test_e77_outils as tools

from app import mise_a_jour
from app.engine import ia_pieces
from app.mise_a_jour import UpdateError

RELEASE = tools.DOWNLOAD_PATH + "ia-1/"


def contents() -> dict[str, dict[str, bytes]]:
    return {name: {f"{name}.bin": tools.installer_bytes(40_000, name.encode()), "LICENSE.txt": b"free"} for name in ia_pieces.PIECES}


def zipped(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def publish(server, files=None, archives=None, change=None, key=None, served=None) -> dict:
    """Put a list and its pieces on ``server``. ``archives``: the zip of a piece, in the list too;
    ``served``: what is sent in its place; ``change(list)``: before the signature."""
    files, listed = files or contents(), {}
    for name, held in files.items():
        data = (archives or {}).get(name) or zipped(held)
        path = f"{RELEASE}PurePDF-ia-1-{name}.zip"
        listed[name] = {"url": server.url + path, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                        "files": [{"name": n, "size": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in held.items()]}
        server.routes[path] = (200, {}, (served or {}).get(name, data))
    told = {"kind": "purepdf-ia", "format": 1, "pieces": listed}
    if change:
        change(told)
    raw = json.dumps(told).encode()
    server.routes[tools.BASE_PATH + "ia.json"] = (200, {}, raw)
    server.routes[tools.BASE_PATH + "ia.json.sig"] = (200, {}, tools.signature(raw, key))
    return told


@pytest.fixture()
def server(tmp_path):
    one = tools.Server(tmp_path / "tls")
    yield one
    one.close()


@pytest.fixture()
def home(tmp_path, monkeypatch, server):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "donnees" / "preferences.json"))
    monkeypatch.setattr(ia_pieces, "SOURCE", tools.source(server))
    monkeypatch.setattr(ia_pieces, "JOB", ia_pieces._Job())
    monkeypatch.setattr(ia_pieces, "reason", lambda: None)
    return tmp_path / "donnees" / "ia"


def install(mode: str) -> dict:
    assert ia_pieces.start_install(mode)
    end = time.monotonic() + 30
    while ia_pieces.JOB.mode is not None:
        assert time.monotonic() < end, "the installation never ends"
        time.sleep(0.01)
    return ia_pieces.status()["modes"][mode]


def downloads(server) -> list[str]:
    return [p.rsplit("-", 1)[-1][:-4] for p in server.paths() if p.endswith(".zip")]


def held(home) -> set[str]:
    return {p.name.split("-")[0] for p in (home / "pieces").iterdir()} if (home / "pieces").exists() else set()


def test_nothing_reaches_the_network_before_a_click(server, home):
    publish(server)
    assert ia_pieces.status()["modes"]["rapide"]["phase"] == "absent"
    assert server.requests == [] and not home.exists()


def test_both_modes_share_their_common_pieces(server, home):
    publish(server)
    assert install("rapide")["installed"]
    assert sorted(downloads(server)) == ["calcul", "grille", "mots"]
    assert not ia_pieces.status()["modes"]["poussee"]["installed"]
    assert install("poussee")["installed"]
    assert sorted(downloads(server)) == sorted(ia_pieces.PIECES), "a common piece is downloaded once"
    ia_pieces.remove("rapide")
    state = ia_pieces.status()["modes"]
    assert (state["rapide"]["installed"], state["poussee"]["installed"]) == (False, True)
    assert held(home) == set(ia_pieces.MODES["poussee"])
    ia_pieces.check("poussee")
    ia_pieces.remove("poussee")
    assert held(home) == set()


def test_no_request_says_more_than_the_address(server, home):
    publish(server)
    install("rapide")
    for request in server.requests:
        assert request["method"] == "GET" and "cookie" not in request["headers"]


@pytest.mark.parametrize(("change", "code"), [
    (lambda t: t.update(kind="purepdf-update"), "manifest"),
    (lambda t: t.update(format=2), "version"),
    (lambda t: t["pieces"].pop("mots"), "manifest"),
    (lambda t: t["pieces"]["mots"].update(url="https://example.org/nerolave/PurePDF/releases/download/ia-1/a.zip"), "address"),
    (lambda t: t["pieces"]["mots"].update(url=t["pieces"]["mots"]["url"].replace("/releases/download/", "/raw/")), "address"),
    (lambda t: t["pieces"]["mots"].update(size=True), "manifest"),
    (lambda t: t["pieces"]["mots"].update(sha256="../../x"), "manifest"),
    (lambda t: t["pieces"]["mots"]["files"][0].update(name="../evil.dll"), "manifest"),
    (lambda t: t["pieces"]["mots"]["files"][0].update(name="C:evil.dll"), "manifest"),
    (lambda t: t["pieces"]["mots"]["files"][0].update(name="a\\b.dll"), "manifest"),
    (lambda t: t["pieces"]["mots"]["files"][0].update(name="LICENSE.TXT"), "manifest"),
    (lambda t: t["pieces"]["calcul"].update(abi="cp39-win32-amd64"), "version"),
])
def test_a_signed_list_is_still_checked(server, home, change, code):
    publish(server, change=change)
    assert install("rapide")["error"] == code
    assert downloads(server) == [] and held(home) == set()


def test_a_list_signed_by_another_key_installs_nothing(server, home):
    publish(server, key=tools.key_for("thief"))
    assert install("rapide") | {"size": None} == {"installed": False, "phase": "absent", "progress": None, "error": "signature", "size": None}
    assert downloads(server) == []


def test_the_manifest_of_the_update_is_no_list_of_pieces(server, home):
    publish(server)
    raw = tools.publish(server, "9.9", b"x")
    server.routes[tools.BASE_PATH + "ia.json"] = (200, {}, raw)
    server.routes[tools.BASE_PATH + "ia.json.sig"] = (200, {}, tools.signature(raw))
    assert install("rapide")["error"] == "manifest"


@pytest.mark.parametrize(("sent", "code"), [
    (lambda good: good[:-1], "size"),
    (lambda good: good + b"x", "size"),
    (lambda good: bytes([good[0] ^ 1]) + good[1:], "checksum"),
])
def test_a_piece_altered_on_its_way_installs_nothing_and_a_new_try_ends_it(server, home, sent, code):
    publish(server)
    path = f"{RELEASE}PurePDF-ia-1-mots.zip"
    good = server.routes[path]
    server.routes[path] = (200, {}, sent(good[2]))
    assert install("rapide")["error"] == code
    assert held(home) == {"calcul"}, "the pieces already whole stay for the next try"
    server.routes[path] = good
    server.requests.clear()
    assert install("rapide")["installed"]
    assert sorted(downloads(server)) == ["grille", "mots"]


@pytest.mark.parametrize("make", [
    lambda f: zipped({**f, "extra.dll": b"x"}),
    lambda f: zipped({("../" + n if n.endswith(".bin") else n): d for n, d in f.items()}),
    lambda f: zipped({n: (b"other" + d[5:] if n.endswith(".bin") else d) for n, d in f.items()}),
    lambda f: zipped({n: d * 2 for n, d in f.items()}),
    lambda f: b"PK not a zip at all",
])
def test_an_archive_that_is_not_the_one_of_the_list(server, home, make):
    files = contents()
    publish(server, files, archives={"mots": make(files["mots"])})
    assert install("rapide")["error"] in ("checksum", "size")
    assert "mots" not in held(home) and not list(home.parent.rglob("extra.dll"))
    assert [p for p in home.parent.rglob("*.bin") if p.parent.parent != home / "pieces"] == []


def test_an_archive_other_than_the_one_of_the_list_is_refused_even_with_the_same_files(server, home):
    """The date of a file changed inside the zip: the same size, the same files, another archive."""
    publish(server)
    path = f"{RELEASE}PurePDF-ia-1-mots.zip"
    good = server.routes[path][2]
    at = good.index(b"PK\x01\x02") + 12   # the time of the first file, in the directory of the zip
    other = good[:at] + bytes([good[at] ^ 1]) + good[at + 1:]
    with zipfile.ZipFile(io.BytesIO(other)) as z:
        assert z.testzip() is None and {n: z.read(n) for n in z.namelist()} == contents()["mots"]
    server.routes[path] = (200, {}, other)
    assert install("rapide")["error"] == "checksum"
    assert "mots" not in held(home)


def test_a_redirection_to_another_site_is_refused(server, home):
    publish(server)
    server.routes[f"{RELEASE}PurePDF-ia-1-mots.zip"] = (302, {"Location": "https://example.org/x.zip"}, b"")
    assert install("rapide")["error"] == "address"


def test_the_network_cut_leaves_the_other_mode_whole(server, home):
    publish(server)
    install("rapide")

    def cut(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "40000")
        handler.end_headers()
        handler.wfile.write(b"PK")
        handler.wfile.flush()
        handler.connection.close()
    server.routes[f"{RELEASE}PurePDF-ia-1-moteur.zip"] = cut
    state = install("poussee")
    assert not state["installed"] and state["error"] in ("network", "size")
    ia_pieces.check("rapide")


def test_a_cancelled_installation_leaves_nothing_of_its_own(server, home):
    publish(server)
    install("rapide")
    began, hold = threading.Event(), threading.Event()

    def slow(handler):
        handler.send_response(200)
        handler.send_header("Content-Length", "40000")
        handler.end_headers()
        handler.wfile.write(b"PK")
        handler.wfile.flush()
        began.set()
        hold.wait(20)
    server.routes[f"{RELEASE}PurePDF-ia-1-moteur.zip"] = slow
    assert ia_pieces.start_install("poussee")
    try:
        assert began.wait(20)
        state = ia_pieces.status()["modes"]["poussee"]
        assert state["phase"] == "installation" and state["progress"]["total"] > state["progress"]["done"] > 0
        assert not ia_pieces.start_install("rapide")
        start = time.monotonic()
        ia_pieces.cancel_install("poussee")
        while ia_pieces.JOB.mode is not None:
            assert time.monotonic() - start < 5, "the cancel waits for the network"
            time.sleep(0.01)
    finally:
        hold.set()
    state = ia_pieces.status()["modes"]
    assert state["poussee"]["error"] is None and state["rapide"]["installed"]
    assert held(home) == set(ia_pieces.MODES["rapide"])


@pytest.mark.parametrize("when", ["before", "during"])
def test_a_full_disk_says_so_and_harms_nothing(server, home, monkeypatch, when):
    publish(server)
    install("rapide")
    if when == "before":
        monkeypatch.setattr(ia_pieces.shutil, "disk_usage", lambda p: type("U", (), {"free": 1000})())
    else:
        class Full:
            def write(self, data):
                raise OSError(errno.ENOSPC, "no room")
        kept = ia_pieces._written
        monkeypatch.setattr(ia_pieces, "_written", lambda handle, data: kept(Full(), data))
    assert install("poussee")["error"] == "disk"
    ia_pieces.check("rapide")


def leftover(home):
    left = home / "pieces" / "neuf-dead"
    left.mkdir(parents=True)
    (left / "archive").write_bytes(b"x" * 1_000_000)
    return left


def test_the_leftover_of_an_editor_closed_in_the_middle_takes_no_room(server, home, monkeypatch):
    """PurePDF closed during a download ends at once: what it had written must not fill the disk of
    the next try. The pieces already whole are kept."""
    publish(server)
    left = leftover(home)
    monkeypatch.setattr(ia_pieces.shutil, "disk_usage", lambda p: type("U", (), {
        "free": ia_pieces.SPARE + 900_000 - sum(f.stat().st_size for f in home.rglob("*") if f.is_file())})())
    assert install("rapide")["error"] is None
    assert not left.exists()


def test_the_pieces_already_whole_are_not_downloaded_again(server, home):
    publish(server)
    path = f"{RELEASE}PurePDF-ia-1-grille.zip"
    good, server.routes[path] = server.routes[path], (200, {}, b"cut")
    assert install("rapide")["error"] is not None
    whole = {n for n in held(home) if n in ("calcul", "mots")}
    assert whole, "a piece was whole before the failure"
    leftover(home)
    server.routes[path] = good
    asked = len(server.requests)
    assert install("rapide")["error"] is None
    paths = [r["path"] for r in server.requests[asked:]]
    assert any("-grille.zip" in p for p in paths)
    assert not any(f"-{n}.zip" in p for p in paths for n in whole)


def test_a_leftover_goes_when_the_state_is_first_asked(home, monkeypatch):
    """Without a second try, a gigabyte would stay there for good."""
    left = leftover(home)
    ia_pieces.status()
    assert not left.exists()
    left = leftover(home)
    with ia_pieces._alone():   # another window works there: nothing of its own is touched
        monkeypatch.setattr(ia_pieces.JOB, "tidied", False)
        ia_pieces.status()
        assert left.exists()
    ia_pieces.status()
    assert not left.exists()


@pytest.mark.parametrize("damage", ["altered", "stranger", "gone"])
def test_a_piece_changed_on_the_disk_is_never_used(server, home, damage):
    publish(server)
    install("rapide")
    place = ia_pieces.check("rapide")["mots"]
    file = next((home / "pieces").glob("mots-*")) / "mots.bin"
    assert str(file.parent) == place
    if damage == "altered":
        file.write_bytes(b"\0" + file.read_bytes()[1:])
    elif damage == "stranger":
        (file.parent / "version.dll").write_bytes(b"MZ")
    else:
        file.unlink()
    with pytest.raises(UpdateError) as told:
        ia_pieces.check("rapide")
    assert told.value.code in ("checksum", "absent")
    state = ia_pieces.status()["modes"]["rapide"]
    assert not state["installed"] and state["error"] == "altere", "the page can offer to install again"
    server.requests.clear()
    assert install("rapide")["installed"] and downloads(server) == ["mots"]
    ia_pieces.check("rapide")


def test_a_record_changed_on_the_disk_is_no_installation(server, home):
    publish(server)
    install("rapide")
    record = home / "rapide.json"
    record.write_bytes(record.read_bytes().replace(b'"format": 1', b'"format":  1'))
    assert not ia_pieces.status()["modes"]["rapide"]["installed"]


def test_a_piece_let_go_a_moment_later_is_removed(server, home):
    """Windows holds the files of a program for about a second after its end."""
    publish(server)
    install("rapide")
    held_file = open(next((home / "pieces").glob("grille-*")) / "grille.bin", "rb")  # noqa: SIM115
    timer = threading.Timer(1.0, held_file.close)
    timer.start()
    try:
        ia_pieces.remove("rapide")
    finally:
        timer.join()
    assert held(home) == set()


def test_a_piece_in_use_refuses_the_removal_and_stays_whole(server, home, monkeypatch):
    monkeypatch.setattr(ia_pieces, "LET_GO", 0.3)
    publish(server)
    install("rapide")
    with open(next((home / "pieces").glob("grille-*")) / "grille.bin", "rb"):
        with pytest.raises(UpdateError) as told:
            ia_pieces.remove("rapide")
    assert told.value.code == "in_use"
    ia_pieces.check("rapide")
    ia_pieces.remove("rapide")
    assert held(home) == set()


def test_another_window_that_installs_is_told(server, home):
    publish(server)
    home.mkdir(parents=True)
    fd = ia_pieces.os.open(home / "ia.lock", ia_pieces.os.O_RDWR | ia_pieces.os.O_CREAT)
    try:
        assert mise_a_jour._try_lock(fd)
        assert ia_pieces.status()["modes"]["rapide"]["phase"] == "ailleurs"
        assert install("rapide")["error"] == "busy"
    finally:
        mise_a_jour._unlock(fd)
    assert install("rapide")["installed"]


def test_nothing_outside_windows(home, monkeypatch, server):
    monkeypatch.undo()
    monkeypatch.setattr(ia_pieces.sys, "platform", "darwin")
    state = ia_pieces.status()
    assert state["available"] is False and state["reason"] == "systeme"
    assert not ia_pieces.start_install("rapide")
