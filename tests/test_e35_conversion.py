"""Step 35, the engine of « Rendre le texte modifiable » (recipe, points 3 to 6, 9 and 10)."""

from __future__ import annotations

import os
import threading
import time

import numpy as np
import pymupdf
import pytest

from app.engine import document, ocr, richtext, scanedit, textedit
from app.engine.document import DocumentError
from fixtures import e05_pdfs, e35_pdfs

FONTS = e35_pdfs.FONTS


@pytest.fixture(autouse=True)
def languages(monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    yield
    scanedit.wait(60)
    document.close()


def opened(data: bytes, name="t.pdf"):
    document.close()
    document.open_bytes(data, name=name)


def converted(data: bytes) -> dict:
    opened(data)
    job = scanedit.convert(scope="all")
    assert job["state"] == "done", job
    return job


def spans(n=0) -> list:
    """The visible spans of a page: (text, font, size, colour, flags, bbox)."""
    with document.locked() as doc:
        out = []
        for b in doc[n].get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                for s in line["spans"]:
                    if s["text"].strip():
                        out.append(s)
        return out


def visible(n=0) -> list:
    with document.locked() as doc:
        return [s for s in doc[n].get_texttrace() if s["type"] != 3 and s["opacity"] > 0]


def coloured_scan(paper=(0.95, 0.9, 0.78), ink=(0.1, 0.15, 0.55)) -> bytes:
    src = pymupdf.open()
    page = src.new_page(width=400, height=200)
    page.draw_rect(page.rect, color=None, fill=paper)
    page.insert_font(fontname="F0", fontfile=os.path.join(FONTS, "arial.ttf"))
    page.insert_text((40, 80), "Rendez-vous confirmé pour mardi", fontsize=14, fontname="F0", color=ink)
    page.insert_text((40, 120), "dans nos bureaux de Lyon", fontsize=14, fontname="F0", color=ink)
    return e35_pdfs._scan(src, 300, gray=False)


def stamped_letter() -> bytes:
    """The letter with a stamp written across a word of its body: those two words overlap."""
    src = pymupdf.open()
    page = src.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=os.path.join(FONTS, "cour.ttf"))
    page.insert_font(fontname="F1", fontfile=os.path.join(FONTS, "arialbd.ttf"))
    e35_pdfs._write(page, e35_pdfs.LETTER, "F0", 11, 72, 110, 17)
    # « PAYÉ » over « rendez-vous » of the first line of the body
    page.insert_text((340, 234), "PAYÉ", fontsize=16, fontname="F1", color=(0.6, 0, 0))
    return e35_pdfs._scan(src, 300, gray=False)


# ---- point 3: the words, their place, size, colour, family and weight --------------------------------

def test_ink_and_paper_colours_are_kept():
    paper, ink = (0.95, 0.9, 0.78), (0.1, 0.15, 0.55)
    converted(coloured_scan(paper, ink))
    ss = spans()
    assert " ".join(s["text"] for s in ss).split() == "Rendez-vous confirmé pour mardi dans nos bureaux de Lyon".split()
    for s in ss:
        c = pymupdf.sRGB_to_pdf(s["color"])
        assert all(abs(a - b) < 0.15 for a, b in zip(c, ink)), (s["text"], c)
    with document.locked() as doc:
        fills = [d["fill"] for d in doc[0].get_drawings() if d.get("fill")]
    assert fills and all(all(abs(a - b) < 0.04 for a, b in zip(f, paper)) for f in fills)


@pytest.mark.parametrize("build,family", [(lambda: e35_pdfs.letter(300), "Courier New"),
                                          (lambda: e35_pdfs.two_columns(300), "Times New Roman"),
                                          (lambda: e35_pdfs.invoice(300), "Arial")])
def test_family_of_the_scan(build, family):
    converted(build().data)
    fonts = {s["font"].split("+")[-1] for s in spans()}
    assert any(f.replace(" ", "").lower().startswith(family.replace(" ", "").lower()) for f in fonts), fonts


def test_size_from_the_height_of_the_line():
    converted(e35_pdfs.letter(300).data)
    sizes = [s["size"] for s in spans()]
    assert all(abs(s - 11) <= 0.6 for s in sizes), sorted(set(round(s, 1) for s in sizes))


def test_bold_where_the_stroke_is_bold():
    converted(e35_pdfs.invoice(300).data)
    by_text = {s["text"].strip(): s for s in spans()}
    title = next(s for t, s in by_text.items() if t.startswith("FACTURE"))
    body = next(s for t, s in by_text.items() if t.startswith("Atelier"))
    assert title["flags"] & pymupdf.TEXT_FONT_BOLD or "bold" in title["font"].lower(), title["font"]
    assert not (body["flags"] & pymupdf.TEXT_FONT_BOLD) and "bold" not in body["font"].lower(), body["font"]


# ---- point 4: what is no word stays in the image, to the pixel -------------------------------------

def unchanged_outside(before: pymupdf.Pixmap, after: pymupdf.Pixmap, zones: list, dpi: int) -> bool:
    a = np.frombuffer(before.samples, np.uint8).reshape(before.height, before.width, before.n)
    b = np.frombuffer(after.samples, np.uint8).reshape(after.height, after.width, after.n)
    keep = np.ones(a.shape[:2], bool)
    z = dpi / 72
    for r in zones:
        keep[max(int(r.y0 * z), 0):int(r.y1 * z) + 1, max(int(r.x0 * z), 0):int(r.x1 * z) + 1] = False
    assert keep.mean() > 0.8
    return bool((a[keep] == b[keep]).all())


def test_pixels_outside_the_words_unchanged():
    """Point 4: out of the true boxes of the words written on the invoice (grown by 3 points,
    the edges of their ink and the paper painted over it), the page is the same to the pixel:
    its photo, its table rules, its paper. The zones come from the PDF the scan was made of,
    never from what the conversion did (a wrong erasure would hide itself)."""
    scan = e35_pdfs.invoice(300)
    assert scan.boxes
    zones = [r + (-3, -3, 3, 3) for r in scan.boxes]
    before = pymupdf.open("pdf", scan.data)[0].get_pixmap(dpi=144, annots=False)
    job = converted(scan.data)
    assert job["converted"] >= 35
    with document.locked() as doc:
        after = doc[0].get_pixmap(dpi=144, annots=False)
    assert unchanged_outside(before, after, zones, 144)


def test_pixels_check_bites_on_a_wrong_erasure():
    """The comparison of the test above sees an erasure outside the words: a rule of the table
    painted over in the converted page makes it fail (its negative control)."""
    scan = e35_pdfs.invoice(300)
    zones = [r + (-3, -3, 3, 3) for r in scan.boxes]
    before = pymupdf.open("pdf", scan.data)[0].get_pixmap(dpi=144, annots=False)
    converted(scan.data)
    with document.locked() as doc:
        work = pymupdf.open("pdf", doc.tobytes())
    work[0].draw_rect(pymupdf.Rect(300, 202, 340, 206), color=None, fill=(1, 1, 1))  # a piece of a rule
    after = work[0].get_pixmap(dpi=144, annots=False)
    assert not unchanged_outside(before, after, zones, 144)


# ---- point 5: a word not trusted stays in the image, and keeps its reading ------------------------------

STAMP = pymupdf.Rect(338, 220, 386, 236)  # « PAYÉ » across « rendez-vous » (stamped_letter)


def test_word_under_a_stamp_stays_in_the_image_and_keeps_a_reading():
    data = stamped_letter()
    before = pymupdf.open("pdf", data)[0].get_pixmap(clip=STAMP, dpi=144).samples
    job = converted(data)
    assert job["low"] >= 1, job
    with document.locked() as doc:
        page = doc[0]
        # not converted: no visible letter over the stamp, its pixels as they were
        assert not [s for s in page.get_texttrace()
                    if s["type"] != 3 and pymupdf.Rect(s["bbox"]).intersects(STAMP)]
        assert page.get_pixmap(clip=STAMP, dpi=144).samples == before
        # its reading is kept, invisible: « Corriger le scan » finds the word there
        hidden = [w for w in page.get_text("words") if pymupdf.Rect(w[:4]).intersects(STAMP)]
    assert hidden, "the word left in the image lost its reading"
    w = hidden[0]
    found = ocr.locate(0, [(w[0] + w[2]) / 2, (w[1] + w[3]) / 2])
    assert found["text"] == w[4]
    # the words around it are converted
    text = " ".join(s["text"] for s in spans())
    assert "confirme" in text and "présente" in text and "mardi" in text


# ---- point 6: one step, page by page, stopped without trace, never frozen --------------------------------

def three_pages() -> bytes:
    out = pymupdf.open()
    for _n in range(3):
        out.insert_pdf(pymupdf.open("pdf", e35_pdfs.letter(200).data))
    return out.tobytes()


def test_one_step_to_undo():
    opened(e35_pdfs.letter(200).data)
    with document.locked() as doc:
        before = doc[0].get_pixmap(dpi=50).samples
    job = scanedit.convert(scope="all")
    info = job["info"]
    assert info["undo_label"] == scanedit.LABEL == "Rendre le texte modifiable"
    assert info["can_undo"]
    document.undo()
    assert not document.info()["can_undo"]
    with document.locked() as doc:
        assert doc[0].get_pixmap(dpi=50).samples == before
    assert visible() == []


def test_progress_and_stop_leave_the_document_untouched():
    opened(three_pages())
    revision = document.info()["revision"]
    started = scanedit.start(None, "all")
    assert started["state"] == "running" and started["total"] == 3
    # stopped once a page is done and the next one under way: nothing of either stays
    seen = set()
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        p = scanedit.progress()
        seen.add((p["done"], p["page"]))
        if p["done"] >= 1 or p["state"] != "running":
            break
        time.sleep(0.05)
    assert p["state"] == "running" and p["done"] == 1 and p["page"] == 1, p
    assert (0, 0) in seen
    scanedit.cancel()
    job = scanedit.wait(60)
    assert job["state"] == "cancelled"
    assert document.info()["revision"] == revision and not document.info()["can_undo"]
    assert visible(0) == visible(1) == visible(2) == []


def test_reading_the_document_answers_during_the_conversion():
    opened(three_pages())
    scanedit.start(None, "all")
    seen = []
    while scanedit.progress()["state"] == "running":
        t = threading.Event()

        def read():
            document.info()
            with document.locked() as doc:
                doc[0].get_pixmap(dpi=20)
            t.set()

        threading.Thread(target=read).start()
        assert t.wait(1.5), "the document lock is held by the conversion"
        seen.append(scanedit.progress()["done"])
    assert scanedit.progress()["state"] == "done"
    assert seen and max(seen) <= 3


def test_a_change_meanwhile_makes_the_conversion_stale():
    opened(three_pages())
    scanedit.start(None, "all")
    document.apply("e35_change", lambda d: d[2].set_rotation(90))
    job = scanedit.wait(60)
    assert job["state"] == "stale"
    assert visible(0) == []
    with document.locked() as doc:
        assert doc[2].rotation == 90


def test_second_start_while_running_is_refused():
    opened(three_pages())
    scanedit.start(None, "all")
    with pytest.raises(DocumentError) as e:
        scanedit.start(None, "all")
    assert e.value.code == "scanedit_busy"
    scanedit.cancel()


def test_page_scope_and_refusals():
    out = pymupdf.open()
    out.insert_pdf(pymupdf.open("pdf", e05_pdfs.software_pdf()))
    out.insert_pdf(pymupdf.open("pdf", e35_pdfs.letter(200).data))
    opened(out.tobytes())
    with pytest.raises(DocumentError) as e:
        scanedit.start(0, "page")
    assert e.value.code == "scanedit_not_scan"
    with pytest.raises(DocumentError) as e:
        scanedit.start(5, "page")
    assert e.value.code == "scanedit_bad_request"
    with pytest.raises(DocumentError) as e:
        scanedit.start(1, "pages")
    assert e.value.code == "scanedit_bad_request"
    job = scanedit.convert(1, "page")
    assert job["state"] == "done" and job["pages"] == [1]
    opened(e05_pdfs.software_pdf())
    with pytest.raises(DocumentError) as e:
        scanedit.start(None, "all")
    assert e.value.code == "scanedit_no_scan"


def test_languages_missing_refused_before_starting(monkeypatch, tmp_path):
    monkeypatch.setenv(ocr.ENV, str(tmp_path))
    opened(e35_pdfs.letter(150).data)
    with pytest.raises(DocumentError) as e:
        scanedit.start(None, "all")
    assert e.value.code == "ocr_unavailable"


def test_pending_redaction_refused():
    opened(e35_pdfs.letter(150).data)
    document.apply("mark", lambda d: d[0].add_redact_annot(pymupdf.Rect(10, 10, 50, 50)))
    with pytest.raises(DocumentError) as e:
        scanedit.start(None, "all")
    assert e.value.code == "scanedit_pending_redaction"


# ---- points 9 and 10: the text tools on the converted page; a scan already retouched -----------------------

def test_page_scanned_sideways_is_left_as_it_is():
    """Most readings of a page whose text runs sideways are not trusted: the page is left as it
    was, said in the result (``skipped``), and no empty step is added to the history."""
    r = pymupdf.open("pdf", e35_pdfs.letter(150).data)
    r[0].set_rotation(90)
    opened(r.tobytes())
    job = scanedit.convert(scope="all")
    assert job["state"] == "done" and job["skipped"] == [0] and job["converted"] == 0
    assert not document.info()["can_undo"] and visible() == []


def test_turned_page_scanned_upright_is_converted():
    """A scan lying on its side in the file, turned upright by the rotation of its page."""
    src = pymupdf.open("pdf", e35_pdfs.letter(150).data)
    pix = src[0].get_pixmap(matrix=pymupdf.Matrix(150 / 72, 150 / 72).prerotate(-90), colorspace=pymupdf.csGRAY)
    out = pymupdf.open()
    p = out.new_page(width=842, height=595)
    p.insert_image(p.rect, pixmap=pix)
    p.set_rotation(90)
    job = converted(out.tobytes())
    assert job["converted"] >= 75 and job["skipped"] == []
    text = " ".join(s["text"] for s in spans())
    assert "Madame, Monsieur," in text and "salutations." in text


def test_image_shared_with_another_page_stays_on_it():
    src = pymupdf.open("pdf", e35_pdfs.letter(150).data)
    xref = src[0].get_images()[0][0]
    other = src.new_page(width=595, height=842)
    other.insert_image(other.rect, xref=xref)
    before = src[1].get_pixmap(dpi=40).samples
    opened(src.tobytes())
    assert scanedit.convert(0, "page")["state"] == "done"
    with document.locked() as doc:
        assert doc[1].get_pixmap(dpi=40).samples == before


def test_recognise_one_page_only():
    """« Corriger le scan » chosen in the question of a text tool reads that page alone."""
    out = pymupdf.open()
    for _n in range(2):
        out.insert_pdf(pymupdf.open("pdf", e35_pdfs.letter(150).data))
    opened(out.tobytes())
    result = ocr.recognise([1])
    assert result["recognised"] == [1]
    with document.locked() as doc:
        assert not doc[0].get_text().strip() and "Madame," in doc[1].get_text()
    with pytest.raises(DocumentError) as e:
        ocr.recognise([7])
    assert e.value.code == "ocr_bad_request"


def test_existing_layer_is_used_without_the_ocr(monkeypatch, tmp_path):
    opened(e35_pdfs.letter(200).data)
    ocr.recognise()
    monkeypatch.setenv(ocr.ENV, str(tmp_path))  # no language: the layer of the page is read
    job = scanedit.convert(scope="all")
    assert job["state"] == "done" and job["converted"] > 50 and not job["results"][0]["ocr"]
    with document.locked() as doc:
        assert [w for w in doc[0].get_text("words")] and not [
            s for s in doc[0].get_texttrace() if s["type"] == 3]


def test_scan_retouched_by_corriger_le_scan_is_converted():
    opened(e35_pdfs.letter(300).data)
    ocr.recognise()
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "rendez-vous")
    ocr.fix(0, [(w[0] + w[2]) / 2, (w[1] + w[3]) / 2], "réunion", document.info()["revision"])
    job = scanedit.convert(scope="all")
    assert job["state"] == "done"
    text = " ".join(s["text"] for s in spans())
    assert text.count("réunion") == 1 and "rendez-vous" not in text
    assert "Madame," in text and "salutations." in text
    assert scanedit.scanned()["pages"] == []


def big_word_letter() -> bytes:
    """The letter with « devis » written in blue at 17 points in a line of 11: a word much larger
    than its line, which the conversion leaves in the image (``size``), on plain paper, one ink."""
    src = pymupdf.open()
    page = src.new_page(width=595, height=842)
    page.insert_font(fontname="F0", fontfile=os.path.join(FONTS, "cour.ttf"))
    lines = list(e35_pdfs.LETTER)
    n = next(i for i, t in enumerate(lines) if "devis" in t)
    text = lines[n]
    lines[n] = text[:text.index("devis")]  # the big word ends the line: no word on its right
    e35_pdfs._write(page, lines, "F0", 11, 72, 110, 17)
    x = 72 + pymupdf.Font(fontfile=os.path.join(FONTS, "cour.ttf")).text_length(text[:text.index("devis")], 11)
    y = 110 + 17 * n
    page.insert_text((x, y), "devis", fontsize=17, fontname="F0", color=(0.1, 0.2, 0.85))
    return e35_pdfs._scan(src, 300, gray=False)


def test_paragraph_keeping_a_word_in_the_image_is_edited_and_the_word_leaves_the_image():
    """B09: a paragraph of a converted page that keeps a word in its image (point 5) is edited as
    on a program PDF (point 9); the pixels of that word leave the image with it."""
    job = converted(big_word_letter())
    assert job["low"] >= 1
    a = richtext.analyze(0)
    block = next(b for b in a["blocks"] if "examinerons" in b["text"])
    assert block["kept_in_image"] and not block["scan"]
    with document.locked() as doc:
        red = doc[0].get_pixmap(dpi=72, clip=pymupdf.Rect(block["display_rect"]))
    import numpy as np
    arr = np.frombuffer(red.samples, np.uint8).reshape(red.height, red.width, red.n).astype(int)
    assert ((arr[..., 2] - arr[..., 0]) > 80).any()  # precondition: the blue ink is in the image
    result = richtext.edit(0, [ln["rect"] for ln in block["lines"]],
                           [{"text": "Un paragraphe tout neuf.", "font": block["spans"][0]["font_id"],
                             "size": 11, "bold": False, "italic": False, "underline": False,
                             "color": "#000000"}], revision=document.info()["revision"])
    assert result["text"].startswith("Un paragraphe tout neuf.")
    with document.locked() as doc:
        after = doc[0].get_pixmap(dpi=72, clip=pymupdf.Rect(block["display_rect"]))
    arr = np.frombuffer(after.samples, np.uint8).reshape(after.height, after.width, after.n).astype(int)
    assert not ((arr[..., 2] - arr[..., 0]) > 80).any(), "the blue ink of the word left in the image stayed"


def test_paragraph_whose_word_left_in_the_image_cannot_be_erased_alone_is_refused_clearly():
    converted(stamped_letter())
    a = richtext.analyze(0)
    block = next(b for b in a["blocks"] if b["kept_in_image"] and "douze" in b["text"])
    assert not block["scan"]
    line = next(ln for ln in block["lines"] if "douze" in ln["text"])
    assert not line["scan"]
    with pytest.raises(DocumentError) as e:
        richtext.edit(0, [ln["rect"] for ln in block["lines"]],
                      [{"text": "Nouveau.", "font": block["spans"][0]["font_id"], "size": 11, "bold": False,
                        "italic": False, "underline": False, "color": "#000000"}],
                      revision=document.info()["revision"])
    assert e.value.code == "richtext_left_in_image"


def test_text_tools_work_on_the_converted_page():
    scan = e35_pdfs.letter(300)
    converted(scan.data)
    a = richtext.analyze(0)
    assert a["blocks"] and not any(b["scan"] for b in a["blocks"])
    body = next(b for b in a["blocks"] if b["text"].startswith("Je vous confirme"))
    assert body["editable"] and len(body["lines"]) == 5
    with document.locked() as doc:
        w = next(w for w in doc[0].get_text("words") if w[4] == "devis")
    point = [(w[0] + w[2]) / 2, (w[1] + w[3]) / 2]
    found = textedit.locate(0, [point])
    assert found["text"] == "devis"
    textedit.replace(0, [point], "bon", document.info()["revision"])
    words = [s["text"] for s in spans()]
    assert any("bon" in t for t in words) and not any("devis" in t for t in words)
