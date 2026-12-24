"""Step 99: a Cyrillic or Greek name in a scan is known by the drawing of its letters."""

import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine import biffage_formes as formes
from fixtures import e05_pdfs
from fixtures import e99_scans as scans

TESSDATA = str(e05_pdfs.tessdata_dir() or "")
pytestmark = pytest.mark.skipif(not TESSDATA, reason="no tessdata")


def items(values):
    book, out = b.Book(), []
    for k, value in enumerate(values):
        genre = b.genre_of(value)
        out.append(b.item_of(f"r{k}", genre, b.key_of(genre, value), value, book))      # by its shape only: no ``seems``
    return out


def named(sheet, *values):
    """The words read on a sheet, those of the names put back."""
    with pymupdf.open(stream=sheet.scan(), filetype="pdf") as doc:
        words = copie.recognised(doc[0], TESSDATA, copie.READ_DPI, False)
        return [w[1] for w in copie._named(doc[0], words, formes.names_of(items(values)))]


@pytest.mark.parametrize("font, how", [("arial", {}), ("times", {"dpi": 150, "blur": 0.6, "noise": 4}), ("calibri", {"turn": 0.6})])
def test_no_letter_of_a_name_stays_on_a_scan(font, how):
    sheet = scans.names_page(font, **how)
    data, rows = sheet.scan(), items(scans.NAMES)
    read = copie.child_read(lambda *_a: None, data, TESSDATA)["pages"]
    made = copie.child_make(lambda *_a: None, data, TESSDATA, rows, [], [0], read)
    assert "data" in made, made
    with pymupdf.open(stream=made["data"], filetype="pdf") as doc:
        left = scans.readable(scans.left(sheet, doc))
        assert not left, [(r[0], r[1], round(r[3], 2)) for r in left]
        assert not b.foreign(doc[0].get_text())
        assert doc[0].get_text().count("solde du mois") >= 20                     # the rest of the lines stays


def test_a_name_alone_is_known_by_its_shape():
    sheet = scans.Sheet([(60, 80, "Bonjour Зоя, votre compte 14328 est ouvert.", "arial", 11),
                         (60, 110, "Avis de Черновикова (gérant du compte).", "times", 11)], [])
    assert {"Зоя", "Черновикова"} <= set(named(sheet, "Зоя Черновикова"))


@pytest.mark.parametrize("line, name", [("Madame Anna Vernolle, compte 77215.", "Анна Котова"),
                                        ("Madame Eva Mak, compte 77215.", "Ева Мирова"),
                                        ("Courriel et courrier de Mme Orlando.", "Яна Сон")])
def test_a_latin_word_of_the_same_drawing_stays(line, name):
    assert not any(map(b.foreign, named(scans.Sheet([(60, 80, line, "arial", 11)], []), name)))


def test_what_touches_the_name_stays_beside_it():
    got = named(scans.Sheet([(60, 80, "Titulaire (Илья Эскизов), compte 14328.", "arial", 11)], []), "Илья Эскизов")
    k = got.index("Илья")
    assert got[k + 1] == "Эскизов" and got[0] == "Titulaire" and "14328." in got


def test_a_name_that_goes_up_the_margin_is_known():
    with pymupdf.open() as doc:
        page = doc.new_page(width=300, height=300)
        page.insert_text((40, 40), "Relevé du compte 14328, page 1 sur 4", fontsize=11)
        page.insert_text((60, 260), "Dossier de Зоя Черновикова ici", fontsize=12, rotate=90, fontname="F0",
                         fontfile=scans.FONTS["arial"])
        words = copie.recognised(page, TESSDATA, copie.READ_DPI)
        got = [w[1] for w in copie._named(page, words, [["Зоя", "Черновикова"]])]
    assert {"Зоя", "Черновикова"} <= set(got), got
