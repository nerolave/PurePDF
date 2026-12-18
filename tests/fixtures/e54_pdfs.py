"""Files of the step 54 tests (« Assembler », « Rendre cherchable »), built by PyMuPDF.

Each PDF of ``labelled`` carries on every page the text ``<label> p<n>``, so a test reads the order
of the pages of an assembly from their text. ``write_set`` writes a set of files in a folder of the
test; nothing is downloaded, no file of ``echantillons/`` is read.
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

from fixtures import e01_pdfs

PASSWORD = e01_pdfs.PASSWORD


def labelled(label: str, pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for n in range(1, pages + 1):
        doc.new_page(width=300, height=200).insert_text((20, 60), f"{label} p{n}", fontsize=18)
    data = doc.tobytes()
    doc.close()
    return data


def protected() -> bytes:
    """A PDF that needs the password ``PASSWORD`` to open."""
    return e01_pdfs.encrypted_pdf(PASSWORD)


def not_a_pdf() -> bytes:
    return "Ceci est un fichier texte renommé en .pdf.\n".encode("utf-8")


def truncated() -> bytes:
    """A PDF cut short (its end is missing): unreadable."""
    data = labelled("coupe", 3)
    return data[: len(data) // 2]


def page_texts(doc: pymupdf.Document) -> list[str]:
    return [" ".join(page.get_text().split()) for page in doc]


def write_set(folder: Path, files: dict[str, bytes]) -> dict[str, Path]:
    """Write ``{name: bytes}`` in ``folder``; the paths by name."""
    folder.mkdir(parents=True, exist_ok=True)
    made = {}
    for name, data in files.items():
        target = folder / name
        target.write_bytes(data)
        made[name] = target
    return made
