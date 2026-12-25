"""The documents to open again outlive a window opened while the update is being unpacked."""

from __future__ import annotations

import threading

import pytest

from app import mise_a_jour, mise_a_jour_mac
from test_e77_outils import source
from test_maj_mac import NEXT, kit_zip, mac, publish_mac, server  # noqa: F401 - fixtures

PATHS = ["/Users/x/Documents/a.pdf", "/Users/x/Documents/b.pdf"]


@pytest.mark.parametrize("when", ["after the unpacking", "during the unpacking"])
def test_a_window_opened_while_the_kit_is_unpacked_does_not_forget_the_documents(server, mac, monkeypatch,  # noqa: F811,E501
                                                                                 tmp_path, when):
    """« Installer à la fermeture », the window closed: 200 MB are read and unpacked for some seconds, and
    nothing is on the screen but the Terminal. The user opens PurePDF again meanwhile: the page of that
    window, of the version in place, asks for the documents to open again (POST /rouvrir at each start).
    The update is put in place when this window closes, and must open the documents."""
    publish_mac(server, NEXT, kit_zip(tmp_path / "k.zip", NEXT))
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    mise_a_jour._search(src, True)
    assert mise_a_jour.start_download(src)
    for thread in [t for t in threading.enumerate() if t.name == "update-download"]:
        thread.join(20)
    assert mise_a_jour.ask_install("fermeture"), "precondition: downloaded, then asked"
    mise_a_jour.tell_documents(PATHS)
    real, asked = mise_a_jour_mac._members, []

    def unpacking(archive, version):
        if when == "during the unpacking":
            asked.append(mise_a_jour.take_reopen())   # the other window, of the version in place
        return real(archive, version)

    monkeypatch.setattr(mise_a_jour_mac, "_members", unpacking)
    assert mise_a_jour.install_after_closing(), "precondition: unpacked at the closing"
    if when == "after the unpacking":
        asked.append(mise_a_jour.take_reopen())
    assert asked == [[]], "precondition: the window of the version in place opens none of them"
    assert (mac / "mise-a-jour" / "pret").is_file(), "precondition: the update waits"
    monkeypatch.setattr(mise_a_jour, "__version__", NEXT)
    assert mise_a_jour.take_reopen() == PATHS, "the documents of the user are forgotten"
