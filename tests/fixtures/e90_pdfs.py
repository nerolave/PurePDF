"""PDFs of step 90: a lesson with titles and highlighted passages, made without the editor."""

from __future__ import annotations

import pymupdf

YELLOW, GREEN, PINK, BLUE = (1, 0.92, 0.33), (0.6, 0.93, 0.6), (1, 0.6, 0.8), (0.6, 0.8, 1)


def mark(page, *texts: str, color=YELLOW, comment: str = "", author: str = ""):
    """One highlight over the words found of ``texts``, as any other software leaves it. The flags: the
    search of MuPDF joins the words cut at the end of a line by itself."""
    quads = [q for t in texts for q in page.search_for(t, quads=True, flags=pymupdf.TEXT_PRESERVE_WHITESPACE)[:1]]
    assert len(quads) == len(texts), texts
    annot = page.add_highlight_annot(quads)
    annot.set_colors(stroke=color)
    annot.set_info(content=comment, title=author)
    annot.update()
    return annot


def lesson(bookmarks: bool = False, marked: bool = True) -> bytes:
    """Two pages, three titles told by their size, four passages of three colours."""
    doc = pymupdf.open()
    one = doc.new_page(width=420, height=420)
    one.insert_text((50, 60), "Le rythme", fontsize=20)
    for i, line in enumerate(("le ventricule gauche envoie le sang dans l'aor-", "te, puis vers tout le corps.",
                              "La systole est la contraction du muscle.")):
        one.insert_text((50, 100 + 16 * i), line, fontsize=11)
    one.insert_text((50, 200), "Les valves", fontsize=20)
    one.insert_text((50, 240), "La valve mitrale est à gauche, peut-", fontsize=11)
    one.insert_text((50, 256), "être la plus connue.", fontsize=11)
    two = doc.new_page(width=420, height=420)
    two.insert_text((50, 60), "Le sang", fontsize=20)
    two.insert_text((50, 100), "le plasma transporte les globules.", fontsize=11)
    one, two = doc[0], doc[1]   # adding a page orphans the ones held
    if marked:
        mark(one, "ventricule gauche envoie le sang dans l'aor-", "te")
        mark(one, "systole est la contraction du muscle", color=GREEN, comment="Voir le schéma", author="Alice")
        mark(one, "valve mitrale est à gauche, peut-", "être la plus connue", color=PINK)
        mark(two, "plasma transporte les globules", color=YELLOW)
    if bookmarks:
        doc.set_toc([[1, "Circulation", 1], [2, "Le rythme", 1], [2, "Les valves", 1], [1, "Annexe", 2]])
    data = doc.tobytes()
    doc.close()
    return data


HOSTILE = "<img src=x onerror=alert(1)> [lien](http://x) *gras* `code` <script>alert(2)</script>"


def hostile() -> bytes:
    """Texts that would be HTML or Markdown, in the page, its title, its bookmark, a comment."""
    doc = pymupdf.open()
    page = doc.new_page(width=800, height=300)
    page.insert_text((40, 60), "<b>Titre</b> # un", fontsize=20)
    page.insert_text((40, 100), HOSTILE, fontsize=10)
    page.insert_text((40, 120), "1. Une ligne ordinaire pour la taille du texte courant du document.", fontsize=10)
    page.insert_text((40, 135), "Une autre ligne ordinaire pour la taille du texte courant du document.", fontsize=10)
    mark(page, HOSTILE, comment="<svg onload=alert(3)>\n# titre\n- puce")
    mark(page, "1. Une ligne ordinaire")
    doc.set_toc([[1, "<b>Titre</b> # un", 1]])
    data = doc.tobytes()
    doc.close()
    return data


def two_columns_and_pages() -> bytes:
    """A passage from the foot of a column to the top of the other; one over two pages."""
    doc = pymupdf.open()
    one = doc.new_page(width=500, height=400)
    for i, line in enumerate(("Colonne de gauche, premiere", "ligne puis la suite qui", "commence en bas et conti-")):
        one.insert_text((40, 100 + 14 * i), line, fontsize=10)
    for i, line in enumerate(("nue en haut de la droite.", "Autre phrase de la colonne", "qui finit la page par ces")):
        one.insert_text((270, 100 + 14 * i), line, fontsize=10)
    one.insert_text((245, 385), "1", fontsize=9)
    two = doc.new_page(width=500, height=400)
    two.insert_text((40, 100), "mots de la page suivante.", fontsize=10)
    two.insert_text((40, 130), "Une phrase sans marque.", fontsize=10)
    one, two = doc[0], doc[1]
    mark(one, "commence en bas et conti-", "nue en haut")
    mark(one, "qui finit la page par ces")
    mark(two, "mots de la page suivante.")
    data = doc.tobytes()
    doc.close()
    return data


def scan(marked: bool = False) -> bytes:
    """A page that is an image: no text at all."""
    source = pymupdf.open("pdf", lesson(marked=False))
    pix = source[0].get_pixmap(dpi=110)
    doc = pymupdf.open()
    page = doc.new_page(width=420, height=420)
    page.insert_image(page.rect, pixmap=pix)
    if marked:
        annot = page.add_highlight_annot(pymupdf.Rect(50, 90, 300, 108))
        annot.set_colors(stroke=YELLOW)
        annot.update()
    data = doc.tobytes()
    doc.close()
    source.close()
    return data


def many(pages: int = 20, per_page: int = 250) -> bytes:
    """Thousands of marks, as a hostile file may hold (annotations written by hand: quicker)."""
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page(width=600, height=800)
        for i in range(50):
            page.insert_text((30, 40 + 15 * i), f"Ligne {n} {i} " + "mots de remplissage " * 4, fontsize=9)
        refs = []
        for i in range(per_page):
            y = 800 - 40 - 15 * (i % 50)
            xref = doc.get_new_xref()
            doc.update_object(xref, f"<</Type/Annot/Subtype/Highlight/C[1 0.92 0.33]/Rect[30 {y - 3} 300 {y + 9}]"
                                    f"/QuadPoints[30 {y + 9} 300 {y + 9} 30 {y - 3} 300 {y - 3}]>>")
            refs.append(f"{xref} 0 R")
        doc.xref_set_key(page.xref, "Annots", "[" + " ".join(refs) + "]")
    data = doc.tobytes()
    doc.close()
    return data
