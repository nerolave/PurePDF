"""Step 54, points 2 and 3: « Assembler avec PurePDF », the engine and its route.

The files chosen become one new document, « Sans titre.pdf », with no file of its own and marked
modified until saved; the pages follow the order of the names of the files (natural, without the
case of the letters); a file not a PDF, unreadable or protected is left out and named; no file
chosen is ever written; a current document with changes not saved is never dropped.
"""

from __future__ import annotations

import hashlib
import os

import httpx
import pymupdf
import pytest

from app.engine import assembler, document
from app.engine.document import DocumentError
from fixtures import e54_pdfs


def digest(path) -> tuple:
    data = open(path, "rb").read()
    return hashlib.sha256(data).hexdigest(), os.stat(path).st_mtime_ns


def texts_of_current() -> list[str]:
    with document.locked() as doc:
        return e54_pdfs.page_texts(doc)


@pytest.fixture
def chosen(tmp_path):
    return e54_pdfs.write_set(tmp_path / "choix", {
        "doc10.pdf": e54_pdfs.labelled("dix"),
        "Doc2.pdf": e54_pdfs.labelled("deux", 2),
        "doc1.pdf": e54_pdfs.labelled("un"),
        "annexe.pdf": e54_pdfs.labelled("annexe"),
    })


# ---- the order -----------------------------------------------------------------------------------

def test_order_is_natural_and_without_case_then_by_full_path():
    paths = [r"C:\b\doc10.pdf", r"C:\a\Doc2.pdf", r"C:\a\doc1.pdf", r"C:\z\Annexe.pdf", r"C:\a\annexe.pdf"]
    assert assembler.ordered(paths) == [r"C:\a\annexe.pdf", r"C:\z\Annexe.pdf", r"C:\a\doc1.pdf",
                                        r"C:\a\Doc2.pdf", r"C:\b\doc10.pdf"]


def test_a_file_named_twice_is_kept_once():
    assert assembler.ordered([r"C:\a\x.pdf", r"c:\A\X.PDF", r"C:\a\y.pdf"]) == [r"C:\a\x.pdf", r"C:\a\y.pdf"]


# ---- point 2: one new document, nothing written ---------------------------------------------------

def test_assembly_is_one_new_unnamed_document_in_the_order_of_the_names(chosen):
    before = {name: digest(path) for name, path in chosen.items()}
    info = assembler.assemble([str(p) for p in chosen.values()])
    assert info["name"] == "Sans titre.pdf" and info["path"] is None
    assert info["modified"] is True
    assert info["page_count"] == 5
    assert info["assembled"] == ["annexe.pdf", "doc1.pdf", "Doc2.pdf", "doc10.pdf"]
    assert info["skipped"] == []
    assert texts_of_current() == ["annexe p1", "un p1", "deux p1", "deux p2", "dix p1"]
    assert {name: digest(path) for name, path in chosen.items()} == before  # no file chosen written
    with pytest.raises(DocumentError) as refused:
        document.save()  # « Enregistrer » asks where: the document has no file
    assert refused.value.code == "needs_path"
    assert {name: digest(path) for name, path in chosen.items()} == before


def test_one_file_alone_is_a_new_document_of_its_pages(chosen):
    info = assembler.assemble([str(chosen["Doc2.pdf"])])
    assert info["page_count"] == 2 and info["path"] is None and info["assembled"] == ["Doc2.pdf"]


# ---- point 3: a file that cannot be assembled is named, the others are -------------------------------

def test_files_left_out_are_named_with_their_reason_and_the_others_assembled(tmp_path, chosen):
    bad = e54_pdfs.write_set(tmp_path / "choix", {
        "protege.pdf": e54_pdfs.protected(),
        "texte.pdf": e54_pdfs.not_a_pdf(),
        "coupe.pdf": e54_pdfs.truncated(),
    })
    gone = str(tmp_path / "choix" / "efface.pdf")
    paths = [str(chosen["doc1.pdf"]), *(str(p) for p in bad.values()), gone]
    before = {name: digest(path) for name, path in bad.items()}
    info = assembler.assemble(paths)
    assert info["assembled"] == ["doc1.pdf"]
    assert info["skipped"] == [{"name": "coupe.pdf", "reason": "unreadable"},
                               {"name": "efface.pdf", "reason": "missing"},
                               {"name": "protege.pdf", "reason": "protected"},
                               {"name": "texte.pdf", "reason": "not_pdf"}]
    assert texts_of_current() == ["un p1"]
    assert {name: digest(path) for name, path in bad.items()} == before
    # never a password in what the page receives
    assert e54_pdfs.PASSWORD not in repr(info)


def test_nothing_readable_is_refused_and_the_current_document_stays(tmp_path):
    bad = e54_pdfs.write_set(tmp_path / "choix", {"a.pdf": e54_pdfs.not_a_pdf(), "b.pdf": e54_pdfs.protected()})
    document.open_bytes(e54_pdfs.labelled("courant"), name="courant.pdf")
    with pytest.raises(DocumentError) as refused:
        assembler.assemble([str(p) for p in bad.values()])
    assert refused.value.code == "assemble_nothing"
    assert refused.value.extra["skipped"] == [{"name": "a.pdf", "reason": "not_pdf"},
                                              {"name": "b.pdf", "reason": "protected"}]
    assert document.info()["name"] == "courant.pdf"


def test_a_current_document_with_changes_not_saved_is_never_dropped(chosen):
    document.open_bytes(e54_pdfs.labelled("courant"), name="courant.pdf")
    document.apply("touch", lambda doc: doc[0].insert_text((20, 120), "ajout"), label="Essai")
    assert document.is_modified()
    with pytest.raises(DocumentError) as refused:
        assembler.assemble([str(chosen["doc1.pdf"])])
    assert refused.value.code == "unsaved_changes"
    assert document.info()["name"] == "courant.pdf" and document.is_modified()


@pytest.mark.parametrize("paths", [[], "a.pdf", [""], [1], ["a\x00.pdf"], ["x"] * (assembler.MAX_FILES + 1)])
def test_bad_lists_are_refused_before_any_reading(paths):
    with pytest.raises(DocumentError) as refused:
        assembler.assemble(paths)
    assert refused.value.code.startswith("assemble_")
    assert not document.info()["open"]


# ---- the route --------------------------------------------------------------------------------------

def test_the_route_assembles_and_refuses_a_bad_body_without_quoting_it(make_server, chosen):
    server = make_server()

    def post(body):
        return httpx.post(server.url + "/api/assembler", json=body, headers=server.headers(), timeout=30)

    reply = post({"paths": [str(chosen["doc10.pdf"]), str(chosen["doc1.pdf"])]})
    assert reply.status_code == 200, reply.text
    assert reply.json()["assembled"] == ["doc1.pdf", "doc10.pdf"]
    assert reply.json()["name"] == "Sans titre.pdf"
    secret = "mot-de-passe-envoye"
    refused = post({"paths": secret})
    assert refused.status_code == 422 and secret not in refused.text
    nothing = post({"paths": [str(chosen["doc1.pdf"]) + ".absent"]})
    assert nothing.status_code == 422 and nothing.json()["error"] == "assemble_nothing"
    assert httpx.post(server.url + "/api/assembler", json={"paths": []}, timeout=10).status_code == 403
