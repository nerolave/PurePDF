"""PDF files and images of the step 02 tests, built here (no real file leaves the machine)."""

from __future__ import annotations

import random
import struct

import pymupdf

PASSWORD = "source-pass-7"
WORDS = ["ambre", "bleu", "cuivre", "dune", "ebene"]
SOURCE_WORDS = ["xenon", "yucca"]
OTHER_WORDS = ["zinc"]
NOT_PDF = b"This file is plain text, neither a PDF nor an image.\n" * 20


def _save(doc: pymupdf.Document, **kwargs) -> bytes:
    data = doc.tobytes(**kwargs)
    doc.close()
    return data


def words_pdf(words=WORDS, rotated: dict | None = None, **save) -> bytes:
    """One A4 page per word, the word written on its page; ``rotated`` maps page to rotation."""
    doc = pymupdf.open()
    for i, word in enumerate(words):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 120), word, fontsize=32)
        if rotated and i in rotated:
            page.set_rotation(rotated[i])
    return _save(doc, **save)


def source_pdf() -> bytes:
    return words_pdf(SOURCE_WORDS)


def other_pdf() -> bytes:
    return words_pdf(OTHER_WORDS)


def rotated_pdf() -> bytes:
    """WORDS[:3], page 2 already rotated by 90 degrees."""
    return words_pdf(WORDS[:3], rotated={1: 90})


def encrypted_source_pdf(password: str = PASSWORD) -> bytes:
    return words_pdf(SOURCE_WORDS, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password,
                     owner_pw=password + "-owner")


def page_words(doc: pymupdf.Document) -> list[str]:
    """The word of each page, in order (the first word of its text)."""
    return [(page.get_text().split() or [""])[0] for page in doc]


def _two_colour_pixmap(width: int, height: int) -> pymupdf.Pixmap:
    """Left half red, right half blue."""
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), False)
    pix.set_rect(pymupdf.IRect(0, 0, width // 2, height), (255, 0, 0))
    pix.set_rect(pymupdf.IRect(width // 2, 0, width, height), (0, 0, 255))
    return pix


def png_image(width: int = 300, height: int = 200) -> bytes:
    return _two_colour_pixmap(width, height).tobytes("png")


def jpeg_image(width: int = 200, height: int = 100, orientation: int | None = None) -> bytes:
    """A JPEG; with ``orientation``, an APP1 Exif segment written by hand carrying that tag."""
    data = _two_colour_pixmap(width, height).tobytes("jpeg")
    if orientation is None:
        return data
    ifd = struct.pack(">H", 1) + struct.pack(">HHIHH", 0x0112, 3, 1, orientation, 0) + struct.pack(">I", 0)
    payload = b"Exif\x00\x00" + b"MM\x00*" + struct.pack(">I", 8) + ifd
    return data[:2] + b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload + data[2:]


def scanned_pdf(pages: int = 50, seed: int = 1) -> bytes:
    """``pages`` A4 pages, each one grey JPEG at 150 dpi (1240 x 1754 pixels) with some noise."""
    rng = random.Random(seed)
    width, height = 1240, 1754
    doc = pymupdf.open()
    row = bytes(rng.randrange(200, 256) for _ in range(width))
    for n in range(pages):
        lines = bytearray()
        for y in range(height):
            shift = (y * 7 + n * 13) % width
            lines += row[shift:] + row[:shift]
        pix = pymupdf.Pixmap(pymupdf.csGRAY, width, height, bytes(lines), False)
        page = doc.new_page(width=595, height=842)
        page.insert_image(page.rect, stream=pix.tobytes("jpeg", jpg_quality=75))
    return _save(doc)


# ---- helpers of the end-to-end tests (tests/e2e/test_e02_*.py) ---------------------

def read_back(path) -> tuple[list[str], list[int]]:
    """Words and rotations of the pages of a PDF file reopened from the disk."""
    doc = pymupdf.open(path)
    try:
        return page_words(doc), [p.rotation for p in doc]
    finally:
        doc.close()


def pick(page, button: str, files: list[tuple[str, bytes, str]]) -> None:
    """Click the tool ``button`` and give ``files`` (name, bytes, type) to the file chooser."""
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name=button, exact=True).click()
    chooser.value.set_files(files=[{"name": n, "buffer": b, "mimeType": t} for n, b, t in files])


def open_doc(page, data: bytes, name: str = "doc.pdf") -> None:
    from playwright.sync_api import expect

    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": name, "mimeType": "application/pdf", "buffer": data}])
    expect(page.locator("#doc-name")).to_have_text(name)


def answer_path(page, path) -> None:
    """Type ``path`` in the save field of the page (the browser stand-in of the native dialog)."""
    field = page.get_by_label("Chemin du fichier")
    field.fill(str(path))
    page.get_by_role("button", name="Valider").click()


def save_as(page, path) -> None:
    from playwright.sync_api import expect

    page.locator("#btn-save-menu").click()
    page.get_by_role("menuitem", name="Enregistrer sous").click()
    answer_path(page, path)
    expect(page.locator(".message.success").last).to_contain_text("Document enregistré")


def wait_message(page, level: str, text: str) -> None:
    from playwright.sync_api import expect

    expect(page.locator(f".message.{level}").filter(has_text=text).last).to_be_visible()


def thumb(page, n: int):
    """Thumbnail of page ``n`` (1 based)."""
    return page.get_by_role("button", name=f"Page {n}", exact=True)


def doc_state(page) -> dict:
    return page.evaluate("Editor.api('/api/document')")
