"""Step 42, round 2 (validator, targeted pass, point 13): a stale image after an undo.

Defect: after a drawn signature (a PNG with transparency) on page 1, then a text added on page 3,
« Annuler » (undo of the text) gives page 1 back the revision it had after the signature. The
image the page HTML fetched and kept for that revision was rendered by the live document; the
document found again is the snapshot reopened from its bytes, and MuPDF renders that page of it
otherwise (samples differ). The revision stayed while the image changed: the page HTML keeps
showing the image kept in memory, which is not a fresh rendering of the page (recette 42,
points 5, 13 and 14).

Expected: after the undo, page 1 either carries a new revision, or renders, byte for byte, as the
image of the revision it carries.
"""

from __future__ import annotations

import base64

import pymupdf

from app.engine import document
from app.routes import overlay as overlay_routes


def _pdf(n: int = 4) -> bytes:
    doc = pymupdf.open()
    for i in range(n):
        page = doc.new_page(width=300 + 20 * i, height=400)
        page.insert_text((40, 60), f"page {i}", fontsize=24)
    data = doc.tobytes()
    doc.close()
    return data


def _drawn_signature() -> str:
    samples = bytearray(40 * 20 * 4)  # transparent, a red stroke in the middle
    for x in range(5, 35):
        samples[(10 * 40 + x) * 4:(10 * 40 + x) * 4 + 4] = bytes([200, 0, 0, 255])
    png = pymupdf.Pixmap(pymupdf.csRGB, 40, 20, bytes(samples), True).tobytes("png")
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def test_undo_of_another_page_gives_back_a_revision_whose_image_changed():
    document.open_bytes(_pdf(), name="signature.pdf", discard=True)
    blank = document.render_png(0, 1.0)
    overlay_routes.add_signature_drawing({"page": 0, "rect": [40, 260, 160, 300], "png": _drawn_signature()})
    signed_rev = document.info()["page_revisions"][0]
    kept = document.render_png(0, 1.0, page_revision=signed_rev)  # what the page HTML fetches and keeps
    overlay_routes.add_text({"page": 2, "x": 50, "y": 200, "text": "Ajout", "font": "helv", "size": 14,
                             "color": "#102030"})
    document.undo()  # « Annuler »: the text of page 3 goes

    # precondition, read apart: the state found again is the one with the signature on page 1
    info = document.info()
    assert info["page_count"] == 4 and info["can_redo"]
    fresh = document.render_png(0, 1.0)
    assert fresh != blank, "page 1 shows its signature again"

    now_rev = info["page_revisions"][0]
    assert now_rev != signed_rev or fresh == kept, (
        f"page 1 kept the revision {signed_rev} after the undo, but a fresh rendering of it is not the "
        f"image of that revision: the page HTML shows a stale image")


def _alpha_png() -> bytes:
    return base64.b64decode(_drawn_signature().split(",", 1)[1])


def _opaque_png() -> bytes:
    return pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False).tobytes("png")


def _text_on_page_3() -> None:
    overlay_routes.add_text({"page": 2, "x": 50, "y": 200, "text": "Ajout", "font": "helv", "size": 14,
                             "color": "#102030"})


def _shared_resources_pdf() -> bytes:
    """Pages 1 and 2 share one /Resources object; page 3 has its own."""
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page(width=300, height=400)
    font = doc.get_new_xref()
    doc.update_object(font, "<</Type/Font/Subtype/Type1/BaseFont/Times-Roman/Encoding/WinAnsiEncoding>>")
    res = doc.get_new_xref()
    doc.update_object(res, f"<</Font<</helv {font} 0 R>>>>")
    for n in (0, 1):
        c = doc.get_new_xref()
        doc.update_object(c, "<<>>")
        doc.update_stream(c, f"BT /helv 24 Tf 40 60 Td (page {n}) Tj ET".encode())
        doc.xref_set_key(doc[n].xref, "Contents", f"{c} 0 R")
        doc.xref_set_key(doc[n].xref, "Resources", f"{res} 0 R")
    doc[2].insert_text((40, 60), "seule", fontsize=24)
    data = doc.tobytes()
    doc.close()
    return data


def test_redo_gives_back_a_revision_whose_image_changed():
    document.open_bytes(_pdf(), name="signature.pdf", discard=True)
    overlay_routes.add_signature_drawing({"page": 0, "rect": [40, 260, 160, 300], "png": _drawn_signature()})
    signed_rev = document.info()["page_revisions"][0]
    kept = document.render_png(0, 1.0, page_revision=signed_rev)  # rendered by the live document
    _text_on_page_3()
    assert document.info()["page_revisions"][0] == signed_rev  # the text does not touch page 1
    document.undo()
    document.redo()  # « Rétablir »: the text of page 3 comes back

    # precondition, read apart: the state found again is the one with the text, and the reopened
    # document renders page 1 otherwise than the live one did (the defect is there to see)
    info = document.info()
    assert info["page_count"] == 4 and info["can_undo"] and not info["can_redo"]
    fresh = document.render_png(0, 1.0)
    assert fresh != kept, "the reopened document renders page 1 as the live one: nothing to see"

    now_rev = info["page_revisions"][0]
    assert now_rev != signed_rev or fresh == kept, (
        f"page 1 kept the revision {signed_rev} after the redo, but a fresh rendering of it is not the "
        f"image of that revision: the page HTML shows a stale image")


def test_undo_after_an_image_with_transparency_gives_a_new_revision():
    from app.engine import overlay
    document.open_bytes(_pdf(), name="image.pdf", discard=True)
    held = overlay.load_image(_alpha_png())["id"]
    overlay_routes.add_image({"page": 0, "rect": [40, 260, 160, 300], "image": held})
    image_rev = document.info()["page_revisions"][0]
    kept = document.render_png(0, 1.0, page_revision=image_rev)
    _text_on_page_3()
    document.undo()

    # precondition, read apart: page 1 carries an image with a soft mask, rendered otherwise now
    with document.locked() as doc:
        assert any(img[1] for img in doc[0].get_images()), "the image of page 1 has a /SMask"
    fresh = document.render_png(0, 1.0)
    assert fresh != kept, "the reopened document renders page 1 as the live one: nothing to see"

    now_rev = document.info()["page_revisions"][0]
    assert now_rev != image_rev or fresh == kept, (
        f"page 1 kept the revision {image_rev} after the undo, but its image changed")


def test_undo_gives_a_new_revision_to_a_page_sharing_resources_with_the_signed_one():
    document.open_bytes(_shared_resources_pdf(), name="partage.pdf", discard=True)
    untouched_rev = document.info()["page_revisions"][1]
    kept = document.render_png(1, 1.0, page_revision=untouched_rev)
    overlay_routes.add_signature_drawing({"page": 0, "rect": [40, 260, 160, 300], "png": _drawn_signature()})
    overlay_routes.add_text({"page": 2, "x": 50, "y": 200, "text": "Ajout", "font": "helv", "size": 14,
                             "color": "#102030"})
    document.undo()

    # preconditions, read apart: pages 1 and 2 share their /Resources, which now name the
    # signature; page 2 kept its revision through the signature; the reopened document renders it
    # otherwise than the live one did
    with document.locked() as doc:
        r0 = doc.xref_get_key(doc[0].xref, "Resources")
        assert r0[0] == "xref" and r0 == doc.xref_get_key(doc[1].xref, "Resources")
        assert any(img[1] for img in doc[1].get_images()), "the shared resources hold the signature"
    fresh = document.render_png(1, 1.0)
    assert fresh != kept, "the reopened document renders page 2 as before: nothing to see"

    now_rev = document.info()["page_revisions"][1]
    assert now_rev != untouched_rev or fresh == kept, (
        f"page 2 kept the revision {untouched_rev} after the undo, but its image changed")


def test_without_transparency_undo_keeps_the_revisions_of_the_other_pages():
    """The gain of step 42 stays: text and an opaque image only, undo of page 3 keeps the others."""
    from app.engine import overlay
    document.open_bytes(_pdf(), name="opaque.pdf", discard=True)
    held = overlay.load_image(_opaque_png())["id"]
    overlay_routes.add_image({"page": 0, "rect": [40, 260, 160, 300], "image": held})
    overlay_routes.add_text({"page": 1, "x": 50, "y": 200, "text": "Texte", "font": "helv", "size": 14,
                             "color": "#102030"})
    revs = document.info()["page_revisions"]
    kept = {n: document.render_png(n, 1.0, page_revision=revs[n]) for n in (0, 1, 3)}
    _text_on_page_3()

    # precondition, read apart: the image is opaque (no /SMask)
    with document.locked() as doc:
        images = doc[0].get_images()
        assert images and not any(img[1] for img in images)

    document.undo()
    after = document.info()["page_revisions"]
    for n in (0, 1, 3):
        assert after[n] == revs[n], f"page {n + 1} lost its revision"
        assert document.render_png(n, 1.0, page_revision=after[n]) == kept[n]
    document.redo()
    again = document.info()["page_revisions"]
    for n in (0, 1, 3):
        assert again[n] == revs[n], f"page {n + 1} lost its revision after the redo"


def test_what_counts_as_transparency():
    """A highlight (its appearance blends by /BM /Multiply) counts; since B04 an opacity alone (an
    /ExtGState /ca) does not, no more than the caption /MK /CA of a button."""
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page(width=300, height=400)
    doc[0].draw_rect(pymupdf.Rect(20, 20, 120, 120), color=(0, 0, 1), fill=(1, 0, 0), fill_opacity=0.5)
    page = doc[1]
    annot = page.add_highlight_annot(pymupdf.Rect(20, 20, 120, 40))
    annot.set_opacity(0.4)
    annot.update()
    w = pymupdf.Widget()
    w.field_type, w.field_name, w.rect = pymupdf.PDF_WIDGET_TYPE_BUTTON, "imprimer", pymupdf.Rect(20, 20, 120, 50)
    w.button_caption = "Imprimer"
    button_page = doc[2]
    button_page.add_widget(w)
    assert "/MK" in doc.xref_object(button_page.first_widget.xref, compressed=True)  # precondition
    assert [document._transparent(doc, n) for n in range(3)] == [False, True, False]
