"""Step 77, defect found by the security pass (tour 1): the private key goes into the repository
through a junction.

``packaging/signer_mise_a_jour.py`` refuses a folder of the key inside the repository, ``tmp/``,
``packaging/dist`` or ``versions/`` (``check_folder``). It compares the path as typed
(``os.path.abspath``, which follows no link) and looks for a ``.git`` above that path only. A
folder outside the repository that is a junction to ``versions/`` (``mklink /J``, no administrator
right needed) is then accepted, and ``write_key`` writes ``cle_privee.json`` inside ``versions/``.

Expected (recette point 6, « La clé privée n'entre jamais dans le dépôt »; consigne of the pass,
« l'outil refuse une destination dans le dépôt, tmp/, packaging/dist ou versions/ »): the folder
where the file really lands is judged, and this one is refused.

The repository here is a copy made by the test (a folder with ``.git`` and ``versions/``), given
to the tool as its ``ROOT``; the key written is a dummy dict, never a real key.
"""

from __future__ import annotations

import _winapi
from pathlib import Path

import pytest

from test_e77_outils import signer


def test_a_junction_outside_the_repository_to_versions_is_refused(tmp_path, monkeypatch):
    tool = signer()
    repo = tmp_path / "depot"
    (repo / ".git").mkdir(parents=True)
    (repo / "versions").mkdir()
    monkeypatch.setattr(tool, "ROOT", repo)
    outside = tmp_path / "dehors"
    outside.mkdir()
    link = outside / "cle-sauvegarde"
    _winapi.CreateJunction(str(repo / "versions"), str(link))

    # preconditions: the folder as such is refused, the link leads into versions/, and no
    # repository lies above the link itself
    with pytest.raises(tool.Refused):
        tool.check_folder(repo / "versions" / "cle")
    assert (link / "cle").resolve().is_relative_to((repo / "versions").resolve())
    assert tool._repositories(outside) == []

    dummy = {"n": 15, "e": 3, "d": 7, "p": 3, "q": 5}
    try:
        written = tool.write_key(dummy, link / "cle")
    except tool.Refused:
        return
    landed = written.resolve()
    pytest.fail(f"the private key was written through the junction into {landed} "
                f"(inside versions/ of the repository: {landed.is_relative_to(repo.resolve())})")
