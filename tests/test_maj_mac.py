"""The Mac kit updates itself, asked by the human on 2026-12-24.

No Mac here: ``sys.platform`` and the folder of the kit are put in place by the test, GitHub is the
local HTTPS server of ``test_e77_outils``, and ``PurePDF.command`` runs in the bash of Git with the
stand-ins of ``test_e37_kit``. The last test goes through the whole chain with the real
``lancer.py``: read, download, check, unpack, put in place, start again.
"""

from __future__ import annotations

import io
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from app import __version__, mise_a_jour, mise_a_jour_mac
from test_e37_kit import BASH, LAUNCH, MAC, STUBS, _posix, _seen_by_bash, bm, needs_bash
from test_e77_outils import (BASE_PATH, DOWNLOAD_PATH, Server, key_for, manifest, publish, signature,
                             source)

NEXT = "99.1"
ARCHIVE = "support/python/cpython-3.12.16+20261124-aarch64-apple-darwin-install_only.tar.gz"
# The Python of the kit: it writes down its call; « lancer.py » ends with the code of STUB_CODE_<version>.
FAKE_PYTHON = """#!/bin/bash
V="$(cat "$STUB_KIT/support/version.txt")"
echo "$V python3 $*" >> "$STUB_LOG"
case "$*" in
    *" -m pip "*) case "$V" in "${STUB_PIP_FAILS:-none}") exit 1 ;; esac ;;
    *--poser-mise-a-jour*) if [ -n "${STUB_STAGE:-}" ] && [ -d "$STUB_STAGE" ]; then mv "$STUB_STAGE" "$STUB_KIT/mise-a-jour"; fi ;;
    *lancer.py*) case "$V" in "${STUB_EDITOR_FAILS:-none}") exit "${STUB_CODE:-3}" ;; esac ;;
esac
exit 0
"""


def _python(data: str = FAKE_PYTHON) -> bytes:
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        info = tarfile.TarInfo("python/bin/python3")
        info.size, info.mode = len(data.encode()), 0o755
        tar.addfile(info, io.BytesIO(data.encode()))
    return out.getvalue()


def listed(files: dict[str, bytes]) -> dict[str, bytes]:
    """The files of a kit with their list, as build_mac.py writes it."""
    names = sorted({*files, "support/fichiers.txt"})
    return {**files, "support/fichiers.txt": ("\n".join(names) + "\n").encode("utf-8")}


def kit_files(version: str, requirements: str = "pymupdf==2.1\n") -> dict[str, bytes]:
    return listed({LAUNCH: (MAC / LAUNCH).read_bytes().replace(b"\r\n", b"\n"),
            "LISEZMOI.txt": f"notice {version}\n".encode(), "Fiche d'essai.txt": b"[ ] 1.\n",
            "support/lancer.py": (MAC / "lancer.py").read_bytes(), "support/version.txt": f"{version}\n".encode(),
            "support/requirements.txt": requirements.encode(), "support/app/__init__.py": b"",
            "support/app/__main__.py": b"", ARCHIVE: _python()})


def kit_zip(path: Path, version: str, files: dict | None = None, root: str | None = None, links=()) -> bytes:
    root = root or f"PurePDF-Mac_v{version}"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(root + "/", b"")
        for name, data in (kit_files(version) if files is None else files).items():
            info = zipfile.ZipInfo(name[1:] if name.startswith("!") else f"{root}/{name}")
            info.create_system = 3
            info.external_attr = ((stat.S_IFLNK if name in links else stat.S_IFREG) | 0o644) << 16
            z.writestr(info, data)
    return path.read_bytes()


def lay(kit: Path, version: str, **options) -> Path:
    for name, data in kit_files(version, **options).items():
        target = kit / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return kit


# ---- where the kit is ------------------------------------------------------------------------

@pytest.mark.parametrize("platform, removed, expected", [
    ("darwin", None, True), ("win32", None, False), ("linux", None, False),
    ("darwin", LAUNCH, False), ("darwin", "support/version.txt", False)])
def test_the_update_exists_on_a_mac_only_in_a_whole_kit(monkeypatch, tmp_path, platform, removed, expected):
    kit = lay(tmp_path / "Mon kit", "1.0")
    if removed:
        (kit / removed).unlink()
    monkeypatch.setattr(mise_a_jour_mac, "__file__", str(kit / "support" / "app" / "mise_a_jour_mac.py"))
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.delenv("EDITEUR_PDF_PREFERENCES", raising=False)
    assert mise_a_jour_mac.kit_folder() == (kit if expected else None)
    assert mise_a_jour.update_available(mise_a_jour.PRODUCTION) is expected
    assert mise_a_jour.network_allowed(mise_a_jour.PRODUCTION) is expected
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "p.json"))
    assert mise_a_jour.network_allowed(mise_a_jour.PRODUCTION) is False, "no test reads GitHub"


# ---- latest-mac.json ---------------------------------------------------------------------------

@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setattr(mise_a_jour, "PROCESS", mise_a_jour._Process())
    running = Server(tmp_path / "tls")
    yield running
    running.close()


@pytest.fixture
def mac(monkeypatch, tmp_path):
    kit = lay(tmp_path / "Mon kit", __version__)
    monkeypatch.setattr(mise_a_jour_mac, "kit_folder", lambda: kit)
    return kit


def publish_mac(server, version: str, data: bytes, key=None, **changes) -> None:
    raw = manifest(server, version, data, name=f"PurePDF-Mac_v{version}.zip", **changes)
    server.routes[BASE_PATH + "latest-mac.json"] = (200, {}, raw)
    server.routes[BASE_PATH + "latest-mac.json.sig"] = (200, {}, signature(raw, key))
    server.routes[f"{DOWNLOAD_PATH}v{version}/PurePDF-Mac_v{version}.zip"] = (200, {}, data)


def test_each_edition_reads_its_own_file_and_never_the_other(server, monkeypatch, tmp_path):
    src = source(server)
    publish(server, "99.1", b"exe")
    publish_mac(server, "99.2", b"the kit")
    assert mise_a_jour.fetch_release(src)[0].download_url.endswith("PurePDF-Setup_v99.1.exe")
    assert not [p for p in server.paths() if "mac" in p.lower()], "nothing announced to Windows"
    server.requests.clear()
    monkeypatch.setattr(mise_a_jour_mac, "kit_folder", lambda: tmp_path)
    release = mise_a_jour.fetch_release(src)[0]
    assert release.version == "99.2" and release.download_url.endswith("PurePDF-Mac_v99.2.zip")
    assert server.paths() == [BASE_PATH + "latest-mac.json", BASE_PATH + "latest-mac.json.sig"]


def test_the_file_of_the_other_edition_is_refused_though_its_signature_is_good(server, monkeypatch, tmp_path):
    """Whoever holds the account could serve one signed file under the name of the other."""
    src = source(server)
    publish(server, NEXT, b"exe")
    publish_mac(server, NEXT, b"the kit")
    routes = server.routes
    for end in (".json", ".json.sig"):
        a, b = BASE_PATH + "latest" + end, BASE_PATH + "latest-mac" + end
        routes[a], routes[b] = routes[b], routes[a]
    for kit in (None, tmp_path):
        monkeypatch.setattr(mise_a_jour_mac, "kit_folder", lambda kit=kit: kit)
        with pytest.raises(mise_a_jour.UpdateError) as refused:
            mise_a_jour.fetch_release(src)
        assert refused.value.code == "address"


@pytest.mark.parametrize("changes, code", [
    ({"download_url": "https://example.org/PurePDF-Mac_v99.1.zip"}, "address"),
    ({"sha256": "00"}, "manifest"), ({"size": 0}, "manifest"), ({"size": None}, "manifest"),
    ({"key": key_for("other")}, "signature")])
def test_a_wrong_latest_mac_is_refused(server, mac, changes, code):
    publish_mac(server, NEXT, b"the kit", **changes)
    with pytest.raises(mise_a_jour.UpdateError) as refused:
        mise_a_jour.fetch_release(source(server))
    assert refused.value.code == code


def test_before_the_first_latest_mac_nothing_is_offered(server, mac):
    publish(server, NEXT, b"exe")
    src = source(server)
    mise_a_jour._search(src, True)
    state = mise_a_jour.status(src)
    assert state["search"] == "echec" and state["phase"] == "rien" and not state["shown"]


def test_a_protected_folder_is_said_and_reads_nothing(mac, monkeypatch):
    monkeypatch.setattr(mise_a_jour, "SOURCE", mise_a_jour.PRODUCTION)
    monkeypatch.setattr(mise_a_jour_mac.os, "access", lambda path, mode: False)
    state = mise_a_jour.status()
    assert state["available"] is False and state["reason"] == "dossier"
    assert not mise_a_jour.start_search() and not mise_a_jour.start_auto()


# ---- the new kit unpacked beside the one in place ----------------------------------------------

def test_the_new_kit_is_unpacked_beside_and_the_one_in_place_is_untouched(tmp_path):
    kit = lay(tmp_path / "Mon kit", "1.0")
    before = {p: p.read_bytes() for p in kit.rglob("*") if p.is_file()}
    kit_zip(tmp_path / "k.zip", NEXT)
    new = mise_a_jour_mac.stage(tmp_path / "k.zip", NEXT, kit)
    assert {p.relative_to(new).as_posix(): p.read_bytes() for p in new.rglob("*") if p.is_file()} == kit_files(NEXT)
    assert (kit / "mise-a-jour" / "pret").read_bytes() == b"99.1\n"
    assert {p: p.read_bytes() for p in before} == before


def _without(name):
    return {k: v for k, v in kit_files(NEXT).items() if k != name}


@pytest.mark.parametrize("files, root, links", [
    ({**kit_files(NEXT), "!../dehors.txt": b"x"}, None, ()),
    ({**kit_files(NEXT), "../../dehors.txt": b"x"}, None, ()),
    ({**kit_files(NEXT), "!/etc/x": b"x"}, None, ()),
    ({**kit_files(NEXT), "!C:/x": b"x"}, None, ()),
    ({**kit_files(NEXT), "lien": b"/etc/passwd"}, None, ("lien",)),
    ({**kit_files(NEXT), "SUPPORT/version.txt": b"x"}, None, ()),
    (_without(LAUNCH), None, ()), (_without("support/app/__main__.py"), None, ()), (_without(ARCHIVE), None, ()),
    (None, "PurePDF-Mac_v99.2", ()), (kit_files("99.2"), None, ())])
def test_a_wrong_kit_leaves_nothing_to_install(tmp_path, files, root, links):
    kit = lay(tmp_path / "Mon kit", "1.0")
    kit_zip(tmp_path / "k.zip", NEXT, files, root, links)
    with pytest.raises(mise_a_jour_mac.KitError):
        mise_a_jour_mac.stage(tmp_path / "k.zip", NEXT, kit)
    assert not (kit / "mise-a-jour").exists() and not (tmp_path / "dehors.txt").exists()


def test_a_full_disk_or_a_file_that_is_no_zip_leaves_nothing(tmp_path, monkeypatch):
    kit = lay(tmp_path / "Mon kit", "1.0")
    (tmp_path / "k.zip").write_bytes(b"not a zip")
    with pytest.raises(mise_a_jour_mac.KitError):
        mise_a_jour_mac.stage(tmp_path / "k.zip", NEXT, kit)
    kit_zip(tmp_path / "k.zip", NEXT)
    monkeypatch.setattr(mise_a_jour_mac.shutil, "disk_usage", lambda p: shutil._ntuple_diskusage(10, 9, 1))
    with pytest.raises(mise_a_jour_mac.KitError, match="room"):
        mise_a_jour_mac.stage(tmp_path / "k.zip", NEXT, kit)
    assert not (kit / "mise-a-jour").exists()


# ---- PurePDF.command puts it in place ------------------------------------------------------------

@pytest.fixture
def launched(tmp_path):
    kit = lay(tmp_path / "Mon kit (essai)", "1.0")
    (kit / "Fiche d'essai.txt").write_bytes(b"[x] 1. filled\n")
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in STUBS.items():
        (stubs / name).write_bytes(f"#!/bin/bash\n{body}\n".encode())
    (stubs / "osascript").write_bytes(b'#!/bin/bash\necho "osascript $*" >> "$STUB_LOG"\n'
                                      b'case "$*" in *"display dialog"*) echo "${STUB_ANSWER:-}" ;; esac\n')
    log = tmp_path / "appels.txt"
    (tmp_path / "home").mkdir()
    env = {**os.environ, "EDITEUR_PDF_KIT_PATH": _seen_by_bash(stubs), "HOME": _posix(tmp_path / "home"),
           "STUB_LOG": _posix(log), "STUB_KIT": _posix(kit), "STUB_MACOS": "15.1", "STUB_ARCH": "arm64",
           "STUB_PY": _posix(Path(sys.executable))}
    env.pop("PYTHONPATH", None)

    def run(*args, at=kit, **extra):
        out = subprocess.run([BASH, _posix(at / LAUNCH), *args],
                             env={**env, "STUB_KIT": _posix(at), **extra}, capture_output=True,
                             timeout=60, stdin=subprocess.DEVNULL)
        calls = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
        log.unlink(missing_ok=True)
        # « 1.0 lancer », « 99.1 pip »...: who was in place at each call of its Python
        short = [c.split()[0] + (" pip" if " -m pip " in c else " poser" if "--poser" in c else " lancer")
                 for c in calls if " python3 " in c]
        return out.returncode, out.stdout.decode("utf-8", "replace"), short, calls

    return kit, run


def _staged(tmp_path, kit, version=NEXT, **options) -> Path:
    """What stage() leaves, kept apart: the fake Python moves it into the kit at « --poser »."""
    apart = tmp_path / "apart"
    apart.mkdir()
    kit_zip(tmp_path / "k.zip", version, kit_files(version, **options))
    mise_a_jour_mac.stage(tmp_path / "k.zip", version, apart)
    return apart / "mise-a-jour"


@needs_bash
def test_the_update_is_put_in_place_at_the_closing_and_started_in_the_same_window(launched, tmp_path):
    kit, run = launched
    code, out, short, _ = run(STUB_STAGE=_posix(_staged(tmp_path, kit)))
    assert code == 0, out
    # the Python and the packages are the same: nothing is installed a second time
    assert short == ["1.0 pip", "1.0 lancer", "1.0 poser", "99.1 lancer", "99.1 poser"], out
    assert (kit / "support" / "version.txt").read_text().strip() == NEXT
    assert (kit / "LISEZMOI.txt").read_text().strip() == "notice 99.1"
    assert (kit / "Fiche d'essai.txt").read_bytes() == b"[x] 1. filled\n", "the sheet of the user stays"
    assert not (kit / "mise-a-jour").exists(), "the former version goes once the new one ran"
    log = (kit / "journaux" / "editeur.log").read_text(encoding="utf-8")
    assert log.count("PurePDF 99.1\n") == 1 and "Installation de PurePDF 99.1" in log
    assert run()[2] == ["99.1 lancer", "99.1 poser"]


@needs_bash
def test_other_packages_are_installed_and_a_failure_puts_the_former_version_back(launched, tmp_path):
    kit, run = launched
    stage = _staged(tmp_path, kit, requirements="pymupdf==3.0\n")
    code, out, short, calls = run(STUB_STAGE=_posix(stage), STUB_PIP_FAILS=NEXT)
    assert short == ["1.0 pip", "1.0 lancer", "1.0 poser", "99.1 pip", "1.0 lancer", "1.0 poser"], out
    assert code == 0 and "la version précédente est remise en place" in out
    assert (kit / "support" / "version.txt").read_text().strip() == "1.0"
    assert (kit / "LISEZMOI.txt").read_text().strip() == "notice 1.0"
    assert not (kit / "mise-a-jour").exists()
    assert [c for c in calls if c.startswith("osascript")], "said in a box too"


@needs_bash
def test_a_new_version_that_stops_at_once_gives_its_place_back(launched, tmp_path):
    kit, run = launched
    code, out, short, _ = run(STUB_STAGE=_posix(_staged(tmp_path, kit)), STUB_EDITOR_FAILS=NEXT)
    # its packages, taken over by the new version, come back with it: no installation again
    assert short == ["1.0 pip", "1.0 lancer", "1.0 poser", "99.1 lancer", "1.0 lancer", "1.0 poser"], out
    assert code == 0 and (kit / "support" / "version.txt").read_text().strip() == "1.0"
    assert not (kit / "mise-a-jour").exists()


@needs_bash
@pytest.mark.parametrize("answer, after", [
    ("Revenir", ["1.0 lancer", "1.0 poser"]), ("Garder la nouvelle", ["99.1 lancer", "99.1 poser"]),
    ("", ["99.1 lancer", "99.1 poser"])])   # the box closed, or no answer: nothing is undone
def test_a_new_version_frozen_then_stopped_is_kept_and_the_next_start_asks(launched, tmp_path, answer, after):
    kit, run = launched
    code, out, short, calls = run(STUB_STAGE=_posix(_staged(tmp_path, kit)), STUB_EDITOR_FAILS=NEXT, STUB_CODE="137")
    assert code == 137 and short == ["1.0 pip", "1.0 lancer", "1.0 poser", "99.1 lancer"], out
    assert not [c for c in calls if "display dialog" in c], "nothing asked at the first start"
    code, out, short, calls = run(STUB_ANSWER=answer)
    assert code == 0 and short == after, out
    assert len([c for c in calls if "display dialog" in c]) == 1
    assert (kit / "support" / "version.txt").read_text().strip() == after[0].split()[0]
    assert not (kit / "mise-a-jour").exists()


@needs_bash
def test_a_crash_of_the_new_version_at_its_start_gives_its_place_back(launched, tmp_path):
    kit, run = launched
    code, out, short, _ = run(STUB_STAGE=_posix(_staged(tmp_path, kit)), STUB_EDITOR_FAILS=NEXT, STUB_CODE="139")
    assert short[-3:] == ["99.1 lancer", "1.0 lancer", "1.0 poser"], out


@needs_bash
def test_a_kit_moved_after_the_update_was_unpacked_still_installs_it(launched, tmp_path):
    kit, run = launched
    assert run()[0] == 0
    shutil.move(_staged(tmp_path, kit), kit / "mise-a-jour")
    moved = tmp_path / "Ailleurs" / "PDF é"
    moved.parent.mkdir()
    shutil.move(kit, moved)
    code, out, short, _ = run(at=moved)
    assert code == 0 and short == ["99.1 lancer", "99.1 poser"], out


@needs_bash
def test_another_window_of_the_kit_puts_the_update_off_until_the_next_start(launched, tmp_path):
    kit, run = launched
    other = f"/x/python3 -s {_seen_by_bash(kit)}/support/lancer.py"
    code, out, short, _ = run(STUB_STAGE=_posix(_staged(tmp_path, kit)), STUB_PS=other)
    assert code == 0 and "quand toutes les fenêtres de PurePDF seront fermées" in out
    assert short == ["1.0 pip", "1.0 lancer", "1.0 poser"]
    assert (kit / "support" / "version.txt").read_text().strip() == "1.0"
    code, out, short, calls = run("/tmp/a b.pdf")   # the document given to that start is opened
    assert short == ["99.1 lancer", "99.1 poser"], out
    assert any("lancer.py /tmp/a b.pdf" in c for c in calls) or any("a b.pdf" in c for c in calls), calls


@needs_bash
def test_a_stop_of_the_mac_in_the_middle_puts_the_former_version_back_then_goes_on(launched, tmp_path):
    kit, run = launched
    assert run()[0] == 0
    shutil.move(_staged(tmp_path, kit), kit / "mise-a-jour")
    shutil.move(kit / "support", kit / "mise-a-jour" / "precedent")   # stopped between the two moves
    code, out, short, _ = run()
    assert code == 0 and short == ["99.1 lancer", "99.1 poser"], out


@needs_bash
def test_an_editor_that_fails_without_update_keeps_its_code_and_asks_no_installation(launched):
    kit, run = launched
    code, out, short, _ = run(STUB_EDITOR_FAILS="1.0")
    assert code == 3 and short == ["1.0 pip", "1.0 lancer"] and "s'est arrêté sur une erreur" in out


# ---- the whole chain -------------------------------------------------------------------------------

def test_the_command_of_the_kit_checks_again_then_unpacks_what_was_asked(server, mac, monkeypatch, tmp_path):
    data = kit_zip(tmp_path / "k.zip", NEXT)
    publish_mac(server, NEXT, data)
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    mise_a_jour._search(src, True)
    assert mise_a_jour.start_download(src)
    for thread in [t for t in __import__("threading").enumerate() if t.name == "update-download"]:
        thread.join(20)
    assert mise_a_jour.status(src)["phase"] == "pret", mise_a_jour.PROCESS.error
    assert not mise_a_jour.install_after_closing(), "nothing asked"
    assert mise_a_jour.ask_install("fermeture")
    mise_a_jour.tell_documents(["/Users/x/Documents/a.pdf"])

    # the window does nothing on a Mac: PurePDF.command runs lancer.py --poser-mise-a-jour
    from app import window
    monkeypatch.setattr(sys, "platform", "darwin")
    assert window.update_after_closing() is False and not (mac / "mise-a-jour").exists()
    monkeypatch.undo()
    monkeypatch.setattr(mise_a_jour_mac, "kit_folder", lambda: mac)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    assert mise_a_jour.install_after_closing()
    assert (mac / "mise-a-jour" / "pret").read_text().strip() == NEXT
    monkeypatch.setattr(mise_a_jour, "__version__", NEXT)
    kept = mise_a_jour.download_folder() / f"PurePDF-Mac_v{NEXT}.zip"
    assert kept.is_file()
    assert mise_a_jour.take_reopen() == ["/Users/x/Documents/a.pdf"]
    assert mise_a_jour.status(src)["phase"] == "rien" and not kept.exists(), "200 MB never left behind"


def test_a_kit_refused_at_the_unpacking_keeps_the_version_in_place_and_offers_it_again(server, mac, monkeypatch, capsys):
    publish_mac(server, NEXT, b"signed but not a zip")
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    mise_a_jour._search(src, True)
    mise_a_jour.start_download(src)
    for thread in [t for t in __import__("threading").enumerate() if t.name == "update-download"]:
        thread.join(20)
    assert mise_a_jour.ask_install("maintenant")
    assert not mise_a_jour.install_after_closing()
    assert "votre version reste en place" in capsys.readouterr().out
    assert not (mac / "mise-a-jour").exists()
    state = mise_a_jour.status(src)
    assert state["phase"] == "pret" and state["install"] is None


def test_lancer_gives_the_hand_to_the_installation_without_starting_the_editor(tmp_path):
    kit = lay(tmp_path / "kit", "1.0")
    app = kit / "support" / "app"
    (app / "__main__.py").write_text("def main():\n    print('editor')\n", encoding="utf-8")
    (app / "mise_a_jour.py").write_text("def install_after_closing():\n    print('install')\n", encoding="utf-8")
    for argument, said in (("--poser-mise-a-jour", "install"), (None, "editor")):
        out = subprocess.run([sys.executable, str(kit / "support" / "lancer.py"), *([argument] if argument else [])],
                             capture_output=True, text=True, timeout=60)
        assert out.stdout.split() == [said], out.stderr


def test_the_kit_built_here_is_one_the_update_accepts(tmp_path, monkeypatch):
    """The zip of build_mac.py itself goes through ``stage``: names, modes, folder."""
    (tmp_path / "wheels").mkdir()
    (tmp_path / "tess").mkdir()
    for name in bm.build.LANGUAGE_FILES:
        (tmp_path / "tess" / name).write_bytes(b"x")
    archive = tmp_path / Path(ARCHIVE).name
    archive.write_bytes(_python())
    built = tmp_path / "staging" / bm.kit_stem()
    bm.assemble(built, tmp_path / "wheels", [archive], tmp_path / "tess")
    bm.write_zip(built, tmp_path / "k.zip")
    kit = lay(tmp_path / "Mon kit", "1.0")
    new = mise_a_jour_mac.stage(tmp_path / "k.zip", __version__, kit)
    assert (new / "support" / "app" / "mise_a_jour_mac.py").is_file()
    assert (new / "Relevé pour le développeur.command").is_file()
    assert b"GNU AFFERO GENERAL PUBLIC LICENSE" in (new / "LICENSE.txt").read_bytes()
