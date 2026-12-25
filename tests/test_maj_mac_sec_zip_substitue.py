"""What is unpacked is what was checked, not the file found under the same name a moment later."""

from __future__ import annotations

import threading

from app import mise_a_jour, mise_a_jour_mac
from test_e77_outils import source
from test_maj_mac import NEXT, kit_files, kit_zip, mac, publish_mac, server  # noqa: F401 - fixtures


def test_a_zip_changed_after_its_check_is_not_unpacked(server, mac, monkeypatch, tmp_path):  # noqa: F811
    """Another program of the same user, which may write in Application Support, replaces the zip between
    the SHA-256 and the unpacking. (It needs the rights of the user already; the folder of the kit may be
    out of its reach, macOS protects Downloads, Desktop and Documents.)"""
    publish_mac(server, NEXT, kit_zip(tmp_path / "k.zip", NEXT))
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    mise_a_jour._search(src, True)
    assert mise_a_jour.start_download(src)
    for thread in [t for t in threading.enumerate() if t.name == "update-download"]:
        thread.join(20)
    assert mise_a_jour.ask_install("fermeture"), "precondition: downloaded, then asked"

    other = kit_zip(tmp_path / "other.zip", NEXT, {**kit_files(NEXT), "support/app/__main__.py": b"print('other')\n"})
    zip_kept = mise_a_jour.download_folder() / f"PurePDF-Mac_v{NEXT}.zip"
    real, seen = mise_a_jour.file_matches, []

    def then_replaced(path, size, sha256):
        good = real(path, size, sha256)
        if path == zip_kept and good and not seen:
            seen.append(path)
            zip_kept.write_bytes(other)
        return good

    monkeypatch.setattr(mise_a_jour, "file_matches", then_replaced)
    mise_a_jour.install_after_closing()
    assert seen, "precondition: the good zip was checked, then replaced"
    unpacked = mac / "mise-a-jour" / "nouveau" / "support" / "app" / "__main__.py"
    waits = (mac / "mise-a-jour" / "pret").is_file()
    assert not (waits and b"other" in unpacked.read_bytes()), "a kit that nobody signed waits to be started"
