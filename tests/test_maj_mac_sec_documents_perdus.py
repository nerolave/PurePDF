"""The documents open at the closing open again after the update, also when another window put it off."""

from __future__ import annotations

import threading

from app import mise_a_jour, mise_a_jour_mac
from test_e77_outils import source
from test_maj_mac import NEXT, kit_zip, mac, publish_mac, server  # noqa: F401 - fixtures

PATHS = ["/Users/x/Documents/a.pdf", "/Users/x/Documents/b.pdf"]


def _asked(server, monkeypatch, tmp_path):
    publish_mac(server, NEXT, kit_zip(tmp_path / "k.zip", NEXT))
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    mise_a_jour._search(src, True)
    assert mise_a_jour.start_download(src)
    for thread in [t for t in threading.enumerate() if t.name == "update-download"]:
        thread.join(20)
    assert mise_a_jour.ask_install("fermeture"), "precondition: downloaded, then asked"
    mise_a_jour.tell_documents(PATHS)
    assert mise_a_jour.install_after_closing(), "precondition: unpacked at the closing"
    assert (mise_a_jour_mac.kit_folder() / "mise-a-jour" / "pret").is_file()


def test_the_documents_open_again_when_no_other_window_was_opened(server, mac, monkeypatch, tmp_path):  # noqa: F811
    """The control: the new version, started at once, gets the documents."""
    _asked(server, monkeypatch, tmp_path)
    monkeypatch.setattr(mise_a_jour, "__version__", NEXT)
    assert mise_a_jour.take_reopen() == PATHS


def test_the_documents_open_again_though_a_window_of_the_old_version_opened_before(server, mac, monkeypatch, tmp_path):  # noqa: F811,E501
    """Another window was open: the update, unpacked, waits. The user opens one more window of the version
    in place, whose page asks for the documents to open again (POST /rouvrir at each start), then closes
    all of them: the update is put in place, and the new version must open the documents."""
    _asked(server, monkeypatch, tmp_path)
    mise_a_jour.take_reopen()   # the window of the version in place, while the update waits
    assert (mac / "mise-a-jour" / "pret").is_file(), "precondition: the update still waits"
    monkeypatch.setattr(mise_a_jour, "__version__", NEXT)
    assert mise_a_jour.take_reopen() == PATHS, "the documents of the user are forgotten"
