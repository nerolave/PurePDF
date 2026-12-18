"""Step 65, point 23 (54 B08): a folder named ``x.pdf`` passed to « Assembler » is said unreadable.

Before the fix, ``pages.read_file`` refused the folder as ``file_not_found`` and the assembly named
it ``missing`` (« introuvable ») although it is there. Expected: a path that exists but is not a
file that can be read is left out as ``unreadable``; a path that does not exist stays ``missing``.
"""

from __future__ import annotations

import httpx

from app.engine import assembler
from fixtures import e54_pdfs


def test_a_folder_named_like_a_pdf_is_left_out_as_unreadable_not_missing(tmp_path):
    chosen = e54_pdfs.write_set(tmp_path / "choix", {"a.pdf": e54_pdfs.labelled("a")})
    folder = tmp_path / "choix" / "dossier.pdf"
    folder.mkdir()
    gone = tmp_path / "choix" / "efface.pdf"
    info = assembler.assemble([str(chosen["a.pdf"]), str(folder), str(gone)])
    assert info["assembled"] == ["a.pdf"]
    assert info["skipped"] == [{"name": "dossier.pdf", "reason": "unreadable"},
                               {"name": "efface.pdf", "reason": "missing"}]


def test_the_check_of_the_page_says_the_folder_unreadable_too(make_server, tmp_path):
    chosen = e54_pdfs.write_set(tmp_path / "choix", {"a.pdf": e54_pdfs.labelled("a")})
    folder = tmp_path / "choix" / "dossier.pdf"
    folder.mkdir()
    gone = tmp_path / "choix" / "efface.pdf"
    server = make_server()
    answer = httpx.post(server.url + "/api/assembler/verifier", headers=server.headers(), timeout=30,
                        json={"paths": [str(chosen["a.pdf"]), str(folder), str(gone)]})
    assert answer.status_code == 200
    assert answer.json() == {"assembled": ["a.pdf"],
                             "skipped": [{"name": "dossier.pdf", "reason": "unreadable"},
                                         {"name": "efface.pdf", "reason": "missing"}]}
