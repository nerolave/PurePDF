"""Step 62: the engine of « Exporter » (text, Markdown, HTML), without any page.

Recipe points proven here: 4 (temporary file then replacement, a failure leaves nothing, a folder
that does not exist is refused), 5 (the state shown, unsaved changes included), 6 (a PDF whose
copy is forbidden asks first), 8 (reading order, page marks), 9 (headings, bold, italic, lists,
table, headers and footers once, images in <name>_images, no folder without image), 10 (one HTML
page, images in base64, no script nor external link), 11 (accents, ligatures, French quotes),
12 (a page without text says so and is counted), 13 (cancel leaves no file).
"""

from __future__ import annotations

import os
import re

import pymupdf
import pytest

from app.engine import document, exporter
from app.engine.document import DocumentError
from fixtures import e53_pdfs as g
from fixtures import e62_pdfs as f
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401


def _open_report():
    document.open_bytes(f.report_pdf(), name="rapport.pdf")


def _read(path) -> str:
    return path.read_bytes().decode("utf-8")


def _export(tmp_path, fmt, name="rapport", **kw) -> tuple:
    target = tmp_path / f"{name}.{fmt}"
    out = exporter.export(str(target), fmt, **kw)
    assert out["state"] == "done", out
    return target, out["result"]


def _leftovers(folder) -> list:
    return sorted(n for n in os.listdir(folder) if n.startswith(".~"))


# ---- text -------------------------------------------------------------------------------------

def test_text_reads_the_columns_one_after_the_other_with_page_marks(tmp_path):
    _open_report()
    target, result = _export(tmp_path, "txt")
    text = _read(target)
    marks = re.findall(r"^--- Page (\d+) ---$", text, re.M)
    assert marks == ["1", "2", "3"]
    order = ["Gauche premier.", "Gauche deuxième.", "Gauche troisième.", "Droite premier.", "Droite deuxième."]
    at = [text.index(t) for t in order]
    assert at == sorted(at), text
    assert text.index("Rapport annuel") < text.index("Gauche premier.") < text.index("Fin de la page un.")
    assert result["empty_pages"] == [3]
    assert "[Page 3 : aucun texte, page scannée]" in text
    assert not (tmp_path / "rapport_images").exists()


def test_page_marks_keep_the_numbers_of_the_document(tmp_path):
    document.open_bytes(f.plain_pdf(5), name="cinq.pdf")
    target, _ = _export(tmp_path, "txt", name="cinq", pages=[1, 3])
    text = _read(target)
    assert re.findall(r"^--- Page (\d+) ---$", text, re.M) == ["2", "4"]
    assert "Feuille 2" in text and "Feuille 4" in text
    assert "Feuille 1" not in text and "Feuille 3" not in text and "Feuille 5" not in text


@pytest.mark.parametrize("fmt", ["txt", "md", "html"])
def test_accents_ligatures_and_french_quotes_come_out_right(tmp_path, fmt):
    _open_report()
    target, _ = _export(tmp_path, fmt)
    text = _read(target).replace("\xa0", " ")
    assert "L'élève a dit « déjà vu » à l'école." in text
    assert "La fin du texte." in text           # U+FB01 given as its letters
    assert "ﬁ" not in text
    assert "Société Exemple" in text and "Étape une" in text and "Crème" in text


# ---- Markdown ---------------------------------------------------------------------------------

def test_markdown_structure(tmp_path):
    _open_report()
    target, result = _export(tmp_path, "md")
    md = _read(target)
    assert "# Rapport annuel\n" in md
    assert "## Résultats du semestre\n" in md
    assert "**important**" in md and "*penché*" in md
    assert "- Premier point\n- Second point\n" in md
    assert "1. Étape une\n2. Étape deux\n" in md
    assert "| Produit | Prix | Stock |\n| --- | --- | --- |\n| Crème | 12 | 4 |\n| Thé vert | 7 | 30 |" in md
    # the cells are not written a second time as paragraphs
    assert md.count("Crème") == 1
    # reading order: the left column before the right one
    assert md.index("Gauche troisième.") < md.index("Droite premier.")
    # the header and the footer of pages 1 and 2 are written once
    assert md.count(f.HEADER) == 1 and md.count(f.FOOTER) == 1
    assert "<!-- Page 1 -->" in md and "<!-- Page 3 -->" in md
    assert "[Page 3 : aucun texte, page scannée]" in md
    assert result["empty_pages"] == [3]


def test_markdown_images_go_to_a_folder_beside_linked_relatively(tmp_path):
    _open_report()
    target, result = _export(tmp_path, "md")
    folder = tmp_path / "rapport_images"
    assert folder.is_dir()
    names = sorted(os.listdir(folder))
    assert names == ["p002_01.png", "p003_01.png"]
    assert (folder / "p002_01.png").read_bytes().startswith(b"\x89PNG")
    md = _read(target)
    assert "](rapport_images/p002_01.png)" in md
    assert result["images"] == 2
    assert _leftovers(tmp_path) == []


def test_markdown_without_image_makes_no_folder(tmp_path):
    document.open_bytes(f.plain_pdf(2), name="deux.pdf")
    _export(tmp_path, "md", name="deux")
    assert sorted(os.listdir(tmp_path)) == ["deux.md"]


def test_markdown_image_folder_with_other_files_is_refused(tmp_path):
    _open_report()
    folder = tmp_path / "rapport_images"
    folder.mkdir()
    (folder / "notes.txt").write_text("à moi", encoding="utf-8")
    with pytest.raises(DocumentError) as err:
        exporter.export(str(tmp_path / "rapport.md"), "md")
    assert err.value.code == "export_images_taken"
    assert sorted(os.listdir(folder)) == ["notes.txt"]
    assert not (tmp_path / "rapport.md").exists()


def test_markdown_again_replaces_the_images_of_the_former_export(tmp_path):
    _open_report()
    _export(tmp_path, "md")
    (tmp_path / "rapport_images" / "p009_01.png").write_bytes(b"old")
    _export(tmp_path, "md", overwrite=True)
    assert sorted(os.listdir(tmp_path / "rapport_images")) == ["p002_01.png", "p003_01.png"]
    assert _leftovers(tmp_path) == []


# ---- HTML -------------------------------------------------------------------------------------

def test_html_is_one_page_without_script_nor_external_link(tmp_path):
    _open_report()
    target, _ = _export(tmp_path, "html")
    page = _read(target)
    assert page.startswith("<!DOCTYPE html>") and '<meta charset="utf-8">' in page
    assert "<h1>Rapport annuel</h1>" in page and "<h2>Résultats du semestre</h2>" in page
    assert "<strong>important</strong>" in page and "<em>penché</em>" in page
    assert "<ul>\n<li>Premier point</li>\n<li>Second point</li>\n</ul>" in page
    assert "<ol>\n<li>Étape une</li>" in page
    assert "<th>Produit</th>" in page and "<td>Thé vert</td>" in page
    assert page.count(f.HEADER) == 1
    images = re.findall(r'<img [^>]*src="([^"]+)"', page)
    assert len(images) == 2 and all(src.startswith("data:image/png;base64,") for src in images)
    lowered = page.lower()
    assert "<script" not in lowered and "javascript:" not in lowered
    assert not re.search(r"(src|href)\s*=\s*\"(?!data:)", lowered)
    assert "http://" not in lowered and "https://" not in lowered
    assert sorted(os.listdir(tmp_path)) == ["rapport.html"]


# ---- the document shown, protection, scope ----------------------------------------------------

def test_the_export_holds_the_unsaved_changes(tmp_path):
    document.open_bytes(f.plain_pdf(2), name="deux.pdf")

    def add(doc):
        doc[0].insert_text((72, 300), "Ajout non enregistré", fontsize=12)

    document.apply("test", add, label="Ajout")
    assert document.info()["modified"]
    target, _ = _export(tmp_path, "txt", name="deux")
    assert "Ajout non enregistré" in _read(target)


def test_a_pdf_whose_copy_is_forbidden_asks_first(tmp_path):
    document.open_bytes(g.no_copy_pdf(), name="secret.pdf")
    with pytest.raises(DocumentError) as err:
        exporter.export(str(tmp_path / "secret.txt"), "txt")
    assert err.value.code == "would_remove_protection"
    assert os.listdir(tmp_path) == []
    target, _ = _export(tmp_path, "txt", name="secret", confirm_unprotect=True)
    assert "Secret 1" in _read(target)


def test_bad_format_and_bad_pages_are_refused(tmp_path):
    _open_report()
    with pytest.raises(DocumentError) as err:
        exporter.export(str(tmp_path / "x.docx"), "docx")
    assert err.value.code == "export_bad_format"
    with pytest.raises(DocumentError) as err:
        exporter.export(str(tmp_path / "x.txt"), "txt", pages=[7])
    assert err.value.code == "bad_pages"
    with pytest.raises(DocumentError) as err:
        exporter.export(str(tmp_path / "x.md"), "txt")
    assert err.value.code == "wrong_extension"
    assert os.listdir(tmp_path) == []


# ---- writing ----------------------------------------------------------------------------------

def test_an_existing_file_is_kept_without_overwrite_and_replaced_with_it(tmp_path):
    _open_report()
    target = tmp_path / "rapport.txt"
    target.write_bytes(b"ancien")
    with pytest.raises(DocumentError) as err:
        exporter.export(str(target), "txt")
    assert err.value.code == "file_exists"
    assert target.read_bytes() == b"ancien"
    _export(tmp_path, "txt", overwrite=True)
    assert "Rapport annuel" in _read(target)
    assert _leftovers(tmp_path) == []


def test_a_folder_that_does_not_exist_is_refused(tmp_path):
    _open_report()
    with pytest.raises(DocumentError) as err:
        exporter.export(str(tmp_path / "absent" / "rapport.txt"), "txt")
    assert err.value.code == "folder_not_found"


def test_written_through_a_temporary_file_of_the_same_folder(tmp_path, monkeypatch):
    _open_report()
    seen = []
    real = document.replace_flushed

    def spy(tmp, target):
        seen.append((os.path.dirname(tmp), os.path.basename(tmp), os.path.exists(target)))
        real(tmp, target)

    monkeypatch.setattr(document, "replace_flushed", spy)
    _export(tmp_path, "txt")
    assert len(seen) == 1
    folder, name, existed = seen[0]
    assert os.path.normcase(folder) == os.path.normcase(str(tmp_path)) and name.startswith(".~")
    assert not existed


@pytest.mark.parametrize("fmt", ["txt", "md"])
def test_a_failure_while_writing_leaves_nothing(tmp_path, monkeypatch, fmt):
    _open_report()

    def broken(tmp, target):
        raise OSError("disk full")

    monkeypatch.setattr(document, "replace_flushed", broken)
    with pytest.raises(DocumentError) as err:
        exporter.export(str(tmp_path / f"rapport.{fmt}"), fmt)
    assert err.value.code == "write_failed"
    assert os.listdir(tmp_path) == []


def test_a_failure_puts_back_the_images_of_the_former_export(tmp_path, monkeypatch):
    _open_report()
    _export(tmp_path, "md")
    before = {n: (tmp_path / "rapport_images" / n).read_bytes() for n in os.listdir(tmp_path / "rapport_images")}
    md_before = (tmp_path / "rapport.md").read_bytes()

    def broken(tmp, target):
        raise OSError("disk full")

    monkeypatch.setattr(document, "replace_flushed", broken)
    with pytest.raises(DocumentError):
        exporter.export(str(tmp_path / "rapport.md"), "md", overwrite=True)
    after = {n: (tmp_path / "rapport_images" / n).read_bytes() for n in os.listdir(tmp_path / "rapport_images")}
    assert after == before
    assert (tmp_path / "rapport.md").read_bytes() == md_before
    assert sorted(os.listdir(tmp_path)) == ["rapport.md", "rapport_images"]


# ---- a long document: progress and cancel -----------------------------------------------------

def test_a_long_export_runs_apart_and_cancel_writes_nothing(tmp_path):
    document.open_bytes(f.slow_pdf(300), name="long.pdf")
    started = exporter.start(str(tmp_path / "long.md"), "md")
    assert started["state"] == "running" and started["total"] == 300
    with pytest.raises(DocumentError) as err:
        exporter.start(str(tmp_path / "autre.md"), "md")
    assert err.value.code == "export_busy"
    # the document answers while the export runs
    with document.locked() as doc:
        assert doc.page_count == 300
    cancelled = exporter.cancel()
    assert cancelled["state"] in ("running", "cancelled")
    end = exporter.wait(30)
    assert end["state"] == "cancelled", end
    assert end["done"] < 300
    assert os.listdir(tmp_path) == []


def test_a_long_export_ends_with_every_page(tmp_path):
    document.open_bytes(f.plain_pdf(300), name="long.pdf")
    target, result = _export(tmp_path, "txt", name="long")
    assert len(re.findall(r"^--- Page \d+ ---$", _read(target), re.M)) == 300
    assert result["empty_pages"] == []


def test_a_page_with_an_ocr_layer_is_exported_by_it(tmp_path):
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=f.png(60, 80, (240, 240, 240)))
    page.insert_text((72, 120), "Texte reconnu", fontsize=12, render_mode=3)  # invisible, as the OCR layer
    data = doc.tobytes()
    doc.close()
    document.open_bytes(data, name="scan.pdf")
    target, result = _export(tmp_path, "txt", name="scan")
    assert "Texte reconnu" in _read(target)
    assert result["empty_pages"] == []
