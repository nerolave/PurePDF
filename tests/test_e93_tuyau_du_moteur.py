"""Step 93 by the engine started as the window starts it (``window._Engine``, its standard input a pipe of
the window): the return on a scan answers, and so does the engine after it.

It also answered before ``window._pipe_quiet`` (``test_fix_tuyau_du_moteur.py``, checked on 2026-12-23): numpy
and the recognition load in a child process (``word.run``), never in the engine. This test keeps it so."""

from __future__ import annotations

import pymupdf
import pytest

from fixtures import e05_pdfs, e92_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse
from test_e93_moteur import index_of
from test_fix_tuyau_du_moteur import _ask, engine  # noqa: F401 - the fixture

pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


@pytest.fixture(autouse=True)
def tessdata(monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))


def test_the_return_on_a_scan_answers_and_so_does_the_engine_after_it(tessdata, engine, tmp_path):  # noqa: F811
    source, target = tmp_path / "scan.pdf", tmp_path / "retour.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 90), "Compte 100001 de Mme Alvane Modèle", fontsize=14)
        source.write_bytes(e92_pdfs.scanned(doc.tobytes()))
    before = source.read_bytes()
    index = index_of("Dossier")                          # in the preferences of this test, those of the engine
    revision = _ask(engine, "/api/document/open-path", {"path": str(source)})["revision"]
    work = _ask(engine, "/api/retour/lire", {"revision": revision}, 90)["work"]
    rows = _ask(engine, "/api/retour/choisir", {"work": work, "index": index}, 60)["rows"]
    assert {(r["found"], r["value"], r["why"]) for r in rows} == {
        ("100001", "14328", ""), ("Mme Alvane Modèle", "Mme Claire Vernolle", "")}
    report = _ask(engine, "/api/retour/enregistrer", {"work": work, "rows": [r["id"] for r in rows], "path": str(target)}, 90)
    assert report["replaced"] == 2 and report["left"] == [] and source.read_bytes() == before
    with pymupdf.open(target) as doc:
        text = " ".join(doc[0].get_text().split())
    assert "14328" in text and "Vernolle" in text
    assert _ask(engine, "/api/options")
