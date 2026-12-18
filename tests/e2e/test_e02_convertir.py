"""Step 02, points 6, 7 and 8 in the page: images to PDF, PDF to images, PDF to Word."""

from __future__ import annotations

import pymupdf
from playwright.sync_api import expect

from fixtures import e02_pdfs as f


# ---- images to PDF ----------------------------------------------------------------

def test_images_to_pdf_new_unsaved_document_one_page_per_image(page, tmp_path, ui):
    ui.open_task(page, "Convertir")
    f.pick(page, "Images vers PDF", [("photo.jpg", f.jpeg_image(orientation=6), "image/jpeg"),
                                     ("plan.png", f.png_image(), "image/png")])
    f.wait_message(page, "success", "Nouveau document de 2 pages créé à partir des images")
    expect(page.locator("#doc-name")).to_have_text("photo.pdf")
    state = f.doc_state(page)
    assert state["path"] is None and state["page_count"] == 2
    first, second = state["pages"]
    assert first["height"] > first["width"]      # EXIF 6: the photo stands upright
    assert second["width"] > second["height"]
    # the page shows the image upright: red (left of the stored image) on top
    page.wait_for_function("document.getElementById('page-image').complete")
    out = tmp_path / "images.pdf"
    f.save_as(page, out)
    doc = pymupdf.open(out)
    pix = doc[0].get_pixmap()
    assert pix.pixel(pix.width // 2, 3)[0] > 200 and pix.pixel(pix.width // 2, pix.height - 3)[2] > 200


def test_images_to_pdf_asks_before_dropping_unsaved_changes(page, ui):
    f.open_doc(page, f.words_pdf())
    page.get_by_role("button", name="Tourner à droite", exact=True).click()
    f.wait_message(page, "success", "Rotation")
    asked = []
    page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    ui.open_task(page, "Convertir")
    f.pick(page, "Images vers PDF", [("a.png", f.png_image(), "image/png")])
    f.wait_message(page, "info", "Conversion annulée")
    assert "modifications non enregistrées" in asked[0]
    expect(page.locator("#doc-name")).to_have_text("doc.pdf")
    page.once("dialog", lambda d: d.accept())
    ui.open_task(page, "Convertir")
    f.pick(page, "Images vers PDF", [("a.png", f.png_image(), "image/png")])
    expect(page.locator("#doc-name")).to_have_text("a.pdf")


def test_not_an_image_is_refused(page, ui):
    f.open_doc(page, f.words_pdf())
    ui.open_task(page, "Convertir")
    f.pick(page, "Images vers PDF", [("a.png", f.png_image(), "image/png"),
                                     ("faux.jpg", f.NOT_PDF, "image/jpeg")])
    f.wait_message(page, "error", "« faux.jpg » n'est pas une image lisible")
    expect(page.locator("#doc-name")).to_have_text("doc.pdf")


# ---- PDF to images ------------------------------------------------------------------

def test_pdf_to_images_selection_default_dpi_and_rotation(page, tmp_path, ui):
    f.open_doc(page, f.rotated_pdf(), "scan.pdf")
    f.thumb(page, 2).click()
    ui.command(page, "PDF vers images").click()
    dialog = page.get_by_role("dialog", name="PDF vers images")
    expect(dialog.get_by_label("Résolution")).to_have_value("150")
    expect(dialog.get_by_label("Pages sélectionnées")).to_be_checked()
    dialog.get_by_role("button", name="Choisir le fichier").click()
    expect(page.get_by_label("Chemin du fichier")).to_have_value("scan.png")
    f.answer_path(page, tmp_path / "scan.png")
    f.wait_message(page, "success", "1 fichier PNG écrit dans le dossier " + str(tmp_path))
    assert [p.name for p in tmp_path.iterdir()] == ["scan_p002.png"]
    pix = pymupdf.Pixmap(str(tmp_path / "scan_p002.png"))
    assert pix.width > pix.height and abs(pix.width - 842 * 150 / 72) <= 1
    assert not f.doc_state(page)["modified"]


def test_pdf_to_images_whole_document_at_72_dpi_and_overwrite(page, tmp_path, ui):
    f.open_doc(page, f.rotated_pdf(), "scan.pdf")
    (tmp_path / "out_p003.png").write_bytes(b"old")

    def run(answer):
        ui.command(page, "PDF vers images").click()
        dialog = page.get_by_role("dialog", name="PDF vers images")
        dialog.get_by_label("Résolution").select_option("72")
        dialog.get_by_label("Tout le document").check()
        page.once("dialog", answer)
        dialog.get_by_role("button", name="Choisir le fichier").click()
        f.answer_path(page, tmp_path / "out.png")

    run(lambda d: d.dismiss())
    f.wait_message(page, "info", "Opération annulée")
    assert [p.name for p in tmp_path.iterdir()] == ["out_p003.png"]
    run(lambda d: d.accept())
    f.wait_message(page, "success", "3 fichiers PNG écrits")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["out_p001.png", "out_p002.png", "out_p003.png"]
    assert abs(pymupdf.Pixmap(str(tmp_path / "out_p003.png")).width - 595) <= 1


# ---- PDF to Word ---------------------------------------------------------------------

def test_pdf_to_word_shows_progress_and_writes_the_current_state(page, tmp_path, ui):
    import docx

    f.open_doc(page, f.words_pdf())
    page.get_by_role("button", name="Supprimer", exact=True).click()
    f.wait_message(page, "success", "1 page supprimée")
    held = []
    page.route("**/api/convert/pdf-to-word", lambda route: held.append(route))
    ui.command(page, "PDF vers Word").click()
    page.locator("#pages-word-dialog button[value=ok]").click()  # step 53: confirm the scope window
    expect(page.get_by_label("Chemin du fichier")).to_have_value("doc.docx")
    out = tmp_path / "doc.docx"
    f.answer_path(page, out)
    expect(page.get_by_role("status").filter(has_text="Conversion en Word en cours")).to_be_visible()
    expect(ui.command(page, "PDF vers Word")).to_be_disabled()
    expect(ui.command(page, "Images vers PDF")).to_be_disabled()
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(50)
    assert len(held) == 1
    held[0].continue_()
    f.wait_message(page, "success", "Document Word écrit\u00a0: " + str(out))
    expect(page.get_by_text("Conversion en Word en cours")).to_be_hidden()
    expect(ui.command(page, "PDF vers Word")).to_be_enabled()
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert "bleu" in text and "ebene" in text and "ambre" not in text
    state = f.doc_state(page)
    assert state["page_count"] == 4 and state["undo_label"] == "Suppression des pages"


def test_pdf_to_word_bad_extension_refused(page, tmp_path, ui):
    f.open_doc(page, f.words_pdf())
    ui.command(page, "PDF vers Word").click()
    page.locator("#pages-word-dialog button[value=ok]").click()  # step 53: confirm the scope window
    f.answer_path(page, tmp_path / "doc.pdf")
    f.wait_message(page, "error", "doit se terminer par .docx")
    assert list(tmp_path.iterdir()) == []
