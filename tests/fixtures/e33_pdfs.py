"""PDF files of the step 33 tests (tool « Sélectionner »), built by PyMuPDF, nothing downloaded.

One builder per kind of the corpus of recette 33 (point 6, T4): texts of software in several
fonts, Type 3 fonts with and without glyph names, rotated and vertical text, a turned page,
filled form fields, a visible annotation, a document that forbids copying, images (JPEG, PNG
with transparency, CMYK, inline, inside a form XObject, stacked), tables (with lines, without
lines, merged cells, empty cells, a table over two pages) and a page of 2 000 words. A scan
comes from tests/fixtures/e05_pdfs.py; the text of « Texte » is laid by the engine in the test.

``TABLES`` gives, for the builders of tables, the rows expected per page (None where a merged
cell lies).
"""

from __future__ import annotations

import os

import pymupdf

ARIAL = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")


def _save(doc: pymupdf.Document, **options) -> bytes:
    data = doc.tobytes(garbage=3, deflate=True, **options)
    doc.close()
    return data


def _arial(page: pymupdf.Page) -> str:
    page.insert_font(fontname="F0", fontfile=ARIAL)
    return "F0"


def _append_stream(page: pymupdf.Page, content: bytes) -> None:
    """Add ``content`` as a last content stream of ``page``."""
    if not page.is_wrapped:
        page.wrap_contents()
    doc = page.parent
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, content)
    kind, value = doc.xref_get_key(page.xref, "Contents")
    inner = value.strip()[1:-1] if kind == "array" else value if kind == "xref" else ""
    doc.xref_set_key(page.xref, "Contents", f"[{inner} {xref} 0 R]")


# ---- texts --------------------------------------------------------------------------------

FONTS_LINES = ["Facture numéro 2026 réglée", "Écrit en Times avec des accents à côté",
               "Courier garde ses espaces", "Arial et sa ligature ﬁnale efficace"]


def fonts_pdf() -> bytes:
    """Four lines, four fonts (Helvetica, Times, Courier, Arial embedded); the last holds the
    ligature U+FB01 written as one glyph."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), FONTS_LINES[0], fontsize=14, fontname="helv")
    page.insert_text((72, 140), FONTS_LINES[1], fontsize=14, fontname="tiro")
    page.insert_text((72, 180), FONTS_LINES[2], fontsize=14, fontname="cour")
    page.insert_text((72, 220), FONTS_LINES[3], fontsize=14, fontname=_arial(page))
    return _save(doc)


def _type3(doc: pymupdf.Document, page: pymupdf.Page, names: list[str], text: bytes, at: tuple) -> None:
    """A Type 3 font of square glyphs, without ToUnicode, codes 65.. named ``names``."""
    procs = {}
    for n in names:
        xref = doc.get_new_xref()
        doc.update_object(xref, "<<>>")
        doc.update_stream(xref, b"600 0 0 0 500 700 d1 50 0 400 700 re f")
        procs[n] = xref
    font = doc.get_new_xref()
    widths = " ".join("600" for _ in names)
    doc.update_object(font, (
        "<< /Type /Font /Subtype /Type3 /FontBBox [0 0 600 700] /FontMatrix [0.001 0 0 0.001 0 0]"
        f" /CharProcs << {' '.join(f'/{n} {x} 0 R' for n, x in procs.items())} >>"
        f" /Encoding << /Type /Encoding /Differences [65 {' '.join('/' + n for n in names)}] >>"
        f" /FirstChar 65 /LastChar {64 + len(names)} /Widths [{widths}] /Resources << >> >>"))
    name = f"T3{font}"
    page.insert_text((10, 10), " ", fontsize=1)  # makes the page resources a dictionary
    holder, key = page.xref, "Resources"
    kind, value = doc.xref_get_key(holder, key)
    if kind == "xref":
        holder, key = int(value.split()[0]), None
    path = f"{key}/Font" if key else "Font"
    kind, value = doc.xref_get_key(holder, path)
    if kind == "xref":
        doc.xref_set_key(int(value.split()[0]), name, f"{font} 0 R")
    elif kind == "dict":
        doc.xref_set_key(holder, f"{path}/{name}", f"{font} 0 R")
    else:
        doc.xref_set_key(holder, path, f"<< /{name} {font} 0 R >>")
    _append_stream(page, b"BT /" + name.encode() + b" 24 Tf %d %d Td (" % at + text + b") Tj ET")


def type3_pdf() -> bytes:
    """Two Type 3 fonts without ToUnicode: glyphs named A, B, C (read as letters) and glyphs of
    made up names (read at best, by their codes)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 80), "Police de type trois", fontsize=12)
    _type3(doc, page, ["A", "B", "C"], b"ABC CAB", (72, 700))
    _type3(doc, page, ["g1", "g2", "g3"], b"ABC", (72, 600))
    return _save(doc)


def turned_texts_pdf() -> bytes:
    """A straight line, a line written upwards (vertical) and a line turned by 30 degrees."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    f = _arial(page)
    page.insert_text((72, 100), "Ligne droite du haut", fontsize=14, fontname=f)
    page.insert_text((300, 600), "Texte vertical montant", fontsize=14, fontname=f, rotate=90)
    tw = pymupdf.TextWriter(page.rect)
    tw.append((100, 400), "Ligne penchée de trente degrés", font=pymupdf.Font(fontfile=ARIAL), fontsize=14)
    tw.write_text(page, morph=(pymupdf.Point(100, 400), pymupdf.Matrix(-30)))
    return _save(doc)


def turned_page_pdf() -> bytes:
    """Two pages: the first turned by 90 degrees (/Rotate), the second straight."""
    doc = pymupdf.open()
    for i, turn in enumerate((90, 0)):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), f"Page tournée numéro {i + 1}", fontsize=16, fontname=_arial(page))
        page.insert_text((72, 140), "Deuxième ligne de la page", fontsize=12, fontname="F0")
        page.set_rotation(turn)
    return _save(doc)


def form_pdf() -> bytes:
    """Two text fields filled and a visible annotation (free text), over a line of the page."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 80), "Formulaire rempli", fontsize=14, fontname=_arial(page))
    for i, (name, value) in enumerate((("nom", "Dupont"), ("ville", "Saint-Étienne"))):
        w = pymupdf.Widget()
        w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
        w.field_name = name
        w.field_value = value
        w.rect = pymupdf.Rect(72, 120 + 40 * i, 300, 140 + 40 * i)
        page.add_widget(w)
    page.add_freetext_annot(pymupdf.Rect(72, 300, 400, 330), "Note visible sur la page", fontsize=12)
    return _save(doc)


def no_copy_pdf() -> bytes:
    """A document whose permissions forbid copying (owner password only, opens without one),
    with a line of text and a PNG image."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Copie interdite mais permise ici", fontsize=14, fontname=_arial(page))
    page.insert_image(pymupdf.Rect(72, 200, 272, 350), pixmap=_pattern(60, 45))
    return _save(doc, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="proprietaire", user_pw="",
                 permissions=pymupdf.PDF_PERM_PRINT)


def words_pdf(count: int = 2000) -> bytes:
    """One page of ``count`` words, for the measure of point 12."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    text = " ".join(f"mot{i % 97}é" for i in range(count))
    page.insert_textbox(pymupdf.Rect(20, 20, 575, 822), text, fontsize=5.2, fontname=_arial(page))
    return _save(doc)


# ---- images -------------------------------------------------------------------------------

def _pattern(width: int, height: int, alpha: bool = False, cs=pymupdf.csRGB) -> pymupdf.Pixmap:
    """A pixmap of stripes, half transparent on its right half when ``alpha``."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), alpha)
    for x in range(width):
        colour = (200, 30, 30) if (x // 5) % 2 else (30, 30, 200)
        for y in range(height):
            a = (255 if x < width // 2 else 96,) if alpha else ()
            pix.set_pixel(x, y, colour + a)
    return pix if cs is pymupdf.csRGB else pymupdf.Pixmap(cs, pix)


IMAGES = {  # name -> (width, height) of the image in the file, in pixels
    "jpeg": (80, 60), "png_alpha": (64, 48), "cmyk": (50, 40), "inline": (4, 2),
    "form": (40, 30), "under": (70, 70), "over": (30, 30),
}


def images_pdf() -> bytes:
    """Page 1: a JPEG, a PNG with transparency, a CMYK image, an inline image (no object
    number). Page 2: an image inside a form XObject. Page 3: two stacked images, the small one
    drawn last over the big one. Page 4: a scan (image of the whole page)."""
    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((72, 60), "Page des images", fontsize=12)
    p1.insert_image(pymupdf.Rect(72, 100, 232, 220), stream=_pattern(*IMAGES["jpeg"]).tobytes("jpeg"))
    p1.insert_image(pymupdf.Rect(300, 100, 428, 196), pixmap=_pattern(*IMAGES["png_alpha"], alpha=True))
    p1.insert_image(pymupdf.Rect(72, 300, 172, 380), pixmap=_pattern(*IMAGES["cmyk"], cs=pymupdf.csCMYK))
    _append_stream(p1, b"q 120 0 0 60 300 462 cm BI /W 4 /H 2 /CS /RGB /BPC 8 /F /AHx ID "
                       b"ff000000ff000000ffffff00 00ffffff00ffffff00000000> EI Q")
    # page 2: the image lives in a page shown as a form XObject
    src = pymupdf.open()
    sp = src.new_page(width=200, height=150)
    sp.insert_image(pymupdf.Rect(20, 20, 180, 140), pixmap=_pattern(*IMAGES["form"]))
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((72, 60), "Image dans un objet de formulaire", fontsize=12)
    p2.show_pdf_page(pymupdf.Rect(72, 100, 272, 250), src, 0)
    # page 3: stacked
    p3 = doc.new_page(width=595, height=842)
    p3.insert_image(pymupdf.Rect(72, 100, 272, 300), pixmap=_pattern(*IMAGES["under"]))
    p3.insert_image(pymupdf.Rect(122, 150, 222, 250), pixmap=_pattern(*IMAGES["over"], alpha=False))
    # page 4: a scan of a line of text
    scan = pymupdf.open()
    sc = scan.new_page(width=300, height=200)
    sc.insert_text((24, 60), "Ligne scannée", fontsize=18, fontname=_arial(sc))
    pix = sc.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
    p4 = doc.new_page(width=300, height=200)
    p4.insert_image(p4.rect, stream=pix.tobytes("png"))
    return _save(doc)


BLEED_SHOWN = (400, 0, 595, 142)  # the part of the bleeding image inside the page, in points


def bleeding_inline_pdf() -> bytes:
    """An inline image (no object number, so nothing for extract_image) that bleeds over the top
    and the right edges of the page, as a printer's bleed does: MuPDF draws its part inside the
    page but gives no image block for it, so its data cannot be read. 2 x 2 pixels, red and
    green on top, blue and yellow below; inside the page only the left column shows, red over
    the top 42 points, blue under it."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 60), "Image qui déborde de la page", fontsize=12)
    _append_stream(page, b"q 400 0 0 200 400 700 cm BI /W 2 /H 2 /CS /RGB /BPC 8 /F /AHx ID "
                         b"ff000000ff000000ffffff00> EI Q")
    return _save(doc)


# ---- tables -------------------------------------------------------------------------------

COLS = [72, 192, 312, 432]


def _cell_text(page, c: int, r: int, text: str, top: float = 100, step: float = 22, font: str = "F0") -> None:
    if text:
        page.insert_text((COLS[c] + 5, top + r * step + 15), text, fontsize=10, fontname=font)


def _grid(page, rows: list, top: float = 100, step: float = 22) -> None:
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            page.draw_rect(pymupdf.Rect(COLS[c], top + r * step, COLS[c + 1], top + (r + 1) * step), width=0.8)
            _cell_text(page, c, r, text, top, step)


LINED = [["Nom", "Âge", "Ville"], ["Léa", "31", "Paris"], ["Marc", "40", "Lyon"]]
EMPTY = [["Produit", "Prix", "Remarque"], ["Pomme", "", "bio"], ["Poire", "2,50", ""]]
NOLINES = [["Article", "Quantité", "Total"], ["Stylo", "12", "6,00"], ["Cahier", "3", "7,50"],
           ["Gomme", "5", "2,50"]]
MERGED = [["Titre", "Fusion large", None], ["a1", "b1", "c1"], ["a2", "b2", "c2"]]
FIRST_HALF = [["Mois", "Recette", "Dépense"], ["Janvier", "100", "80"], ["Février", "120", "90"]]
SECOND_HALF = [["Mars", "130", "95"], ["Avril", "140", "70"]]
WRAPPED = [["Nom", "Adresse", "Ville"], ["Léa", "Rue des\nLilas", "Paris"]]  # a cell of two lines

TABLES = {
    "lined": {0: LINED}, "empty": {0: EMPTY}, "nolines": {0: NOLINES}, "merged": {0: MERGED},
    "two_pages": {0: FIRST_HALF, 1: SECOND_HALF},
    "wrapped": {0: WRAPPED},
}


def _table_page(doc) -> pymupdf.Page:
    page = doc.new_page(width=595, height=842)
    _arial(page)
    page.insert_text((72, 60), "Tableau de la page", fontsize=12, fontname="F0")
    return page


def table_pdf(kind: str) -> bytes:
    """The table ``kind`` of TABLES, with a paragraph under it that is not part of it."""
    doc = pymupdf.open()
    page = _table_page(doc)
    page.insert_text((72, 400), "Un paragraphe ordinaire sous le tableau, qui n'en fait pas partie.",
                     fontsize=11, fontname="F0")
    if kind in ("lined", "empty"):
        _grid(page, LINED if kind == "lined" else EMPTY)
    elif kind == "nolines":
        for r, row in enumerate(NOLINES):
            for c, text in enumerate(row):
                _cell_text(page, c, r, text, step=16)
    elif kind == "merged":
        page.draw_rect(pymupdf.Rect(COLS[0], 100, COLS[1], 122), width=0.8)
        page.draw_rect(pymupdf.Rect(COLS[1], 100, COLS[3], 122), width=0.8)
        _cell_text(page, 0, 0, "Titre")
        _cell_text(page, 1, 0, "Fusion large")
        _grid(page, MERGED[1:], top=122)
    elif kind == "wrapped":
        _grid(page, WRAPPED, step=34)
    elif kind == "two_pages":
        _grid(page, FIRST_HALF)
        second = _table_page(doc)
        _grid(second, SECOND_HALF)
    else:
        raise ValueError(kind)
    return _save(doc)


# ---- a scan (recette 6 bis) ---------------------------------------------------------------

SCAN_PARAGRAPH = ["Compte rendu de la réunion du conseil", "Les comptes de l'année sont approuvés"]
SCAN_TABLE = [["Nom", "Ville", "Total"], ["Martin", "Paris", "120"], ["Durand", "Lyon", "340"]]
SCAN_DPI = 200


def scan_pdf(pages: int = 1) -> bytes:
    """Pages that are an image only (no text): a paragraph of two lines and a table with lines,
    rendered at SCAN_DPI in grey, as a scanner gives them. Each page is the same."""
    src = pymupdf.open()
    page = src.new_page(width=595, height=842)
    font = _arial(page)
    for i, line in enumerate(SCAN_PARAGRAPH):
        page.insert_text((72, 90 + 26 * i), line, fontsize=16, fontname=font)
    cols = [72, 222, 372, 522]
    for r, row in enumerate(SCAN_TABLE):
        for c, text in enumerate(row):
            top = 200 + r * 32
            page.draw_rect(pymupdf.Rect(cols[c], top, cols[c + 1], top + 32), width=1.2)
            page.insert_text((cols[c] + 8, top + 22), text, fontsize=15, fontname=font)
    pix = page.get_pixmap(dpi=SCAN_DPI, colorspace=pymupdf.csGRAY, alpha=False)
    src.close()
    doc = pymupdf.open()
    for _ in range(pages):
        scan = doc.new_page(width=595, height=842)
        scan.insert_image(scan.rect, pixmap=pix)
    return _save(doc)


# ---- helpers of the end-to-end tests ------------------------------------------------------
# The clipboard is the real one of the browser of the test (permissions clipboard-read and
# clipboard-write granted to the page of the server), read by navigator.clipboard.read: never
# a variable of the page.

def grant_clipboard(page, server) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=server.url)


def open_pdf(page, server, data: bytes, name: str, pages: int) -> None:
    """Open ``data`` by « Ouvrir » and wait for the text layer of the first page."""
    from playwright.sync_api import expect

    grant_clipboard(page, server)
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": name, "mimeType": "application/pdf", "buffer": data}])
    expect(page.locator("#doc-name")).to_have_text(name)
    expect(page.locator("#doc-pages")).to_have_text(f"{pages} page" + ("s" if pages > 1 else ""))
    wait_layer(page, 0)


def wait_layer(page, n: int = 0):
    """The layer of page ``n`` (0 based) at the revision shown, with its words; its locator."""
    layer = page.locator(f'.page-slot[data-page="{n}"] > .sel-layer')
    page.wait_for_function(
        """n => { const l = document.querySelector('.page-slot[data-page="' + n + '"] > .sel-layer');
                  return l && Editor.state.doc && l.dataset.rev === String(Editor.state.doc.revision); }""", arg=n)
    return layer


def words(page, n: int = 0):
    return page.locator(f'.page-slot[data-page="{n}"] > .sel-layer .sel-w')


def drag_select(page, first, last) -> None:
    """Select by the mouse, from the left of the word ``first`` to the right of ``last``."""
    a = first.bounding_box()
    b = last.bounding_box()
    page.mouse.move(a["x"] + 1, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move((a["x"] + b["x"]) / 2, (a["y"] + b["y"]) / 2 + 1, steps=4)
    page.mouse.move(b["x"] + b["width"] - 1, b["y"] + b["height"] / 2, steps=4)
    page.mouse.up()


def clear_clipboard(page) -> None:
    page.evaluate("navigator.clipboard.writeText('-')")


def read_clipboard(page, wait_for: str | None = None, timeout: float = 10.0) -> dict:
    """The types of the clipboard and their content: text for text/*, [width, height, has
    alpha] for image/png. With ``wait_for``, waits until that type is there and not '-'."""
    import time

    end = time.monotonic() + timeout
    while True:
        try:
            got = _read_clipboard_once(page)
        except Exception as e:  # a write still in progress ("Clipboard data has changed"): read again
            if "Clipboard" not in str(e) or time.monotonic() > end:
                raise
            page.wait_for_timeout(100)
            continue
        # the Windows clipboard ends the lines of a text written by navigator.clipboard.write
        # with CR LF (the copy event keeps LF): both are one line break for every application
        if isinstance(got.get("text/plain"), str):
            got["text/plain"] = got["text/plain"].replace("\r\n", "\n")
        if wait_for is None or (wait_for in got and got[wait_for] != "-"):
            return got
        if time.monotonic() > end:
            raise AssertionError(f"the clipboard holds no {wait_for}: {got!r}")
        page.wait_for_timeout(100)


def _read_clipboard_once(page) -> dict:
    return page.evaluate("""async () => {
            const out = {};
            for (const item of await navigator.clipboard.read()) {
              for (const type of item.types) {
                const blob = await item.getType(type);
                if (type === "image/png") {
                  const bmp = await createImageBitmap(blob);
                  const c = new OffscreenCanvas(bmp.width, bmp.height);
                  const g = c.getContext("2d");
                  g.drawImage(bmp, 0, 0);
                  const px = g.getImageData(0, 0, bmp.width, bmp.height).data;
                  let alpha = false;
                  for (let i = 3; i < px.length; i += 4) if (px[i] < 255) { alpha = true; break; }
                  out[type] = [bmp.width, bmp.height, alpha];
                } else {
                  out[type] = await blob.text();
                }
              }
            }
            return out;
        }""")


def menu(page):
    return page.locator("#sel-menu")


def menu_items(page) -> list[str]:
    return [t.strip() for t in menu(page).get_by_role("menuitem").all_inner_texts()]


def right_click(page, n: int, x: float, y: float) -> None:
    """A right click at the point (x, y) in points of the displayed page ``n``; waits for the menu."""
    from playwright.sync_api import expect

    box = page.locator(f'.page-slot[data-page="{n}"]').bounding_box()
    zoom = page.evaluate("Editor.state.zoom")
    page.mouse.click(box["x"] + x * zoom, box["y"] + y * zoom, button="right")
    expect(menu(page)).to_be_visible()
