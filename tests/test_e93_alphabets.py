"""Step 93: a name of another alphabet than the Latin one goes whole, in the text and in a scan, the
copy is refused when a piece of it is left, and the return gives it back. The names are invented; what
is looked at is the copy written, never only what the window proposes."""

from __future__ import annotations

import re

import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine import retour
from fixtures import e05_pdfs, e92_pdfs as pdfs

TESSDATA = str(e05_pdfs.tessdata_dir() or "")
pytestmark = pytest.mark.skipif(not TESSDATA, reason="no tessdata")
quiet = lambda *_a: None  # noqa: E731

NAMES = {
    "cyrillic": "Тарас Орлёнович Щукарев",
    "greek": "Νίκανδρος Παπαμοντέλος",
    "arabic": "سمير النموذجي",
    "hebrew": "אביתר דוגמני",
    "chinese": "欧阳模范",
}
BEFORE, AFTER = "Client :", "compte 14328, solde du mois."


def sheet(*lines: str) -> bytes:
    """A page written by an engine that shapes the letters and orders them as a word processor does."""
    with pymupdf.open() as doc:
        doc.new_page().insert_htmlbox((60, 60, 540, 400), "".join(f"<p>{line}</p>" for line in lines))
        return doc.tobytes()


def scan(data: bytes, layer: str = "") -> bytes:
    """The picture of ``data``; ``layer``: the hidden text a scanner wrote under it."""
    with pymupdf.open(stream=data, filetype="pdf") as doc, pymupdf.open() as out:
        page = out.new_page(width=doc[0].rect.width, height=doc[0].rect.height)
        page.insert_image(page.rect, pixmap=doc[0].get_pixmap(dpi=200))
        if layer:
            boxes = doc[0].get_text("dict")["blocks"][0]["lines"][0]["bbox"]
            page.insert_text((boxes[0], boxes[3] - 3), layer, fontsize=12, render_mode=3, fontname="F0",
                             fontfile="C:/Windows/Fonts/arial.ttf")
        return out.tobytes()


def read(data: bytes) -> list[dict]:
    return copie.child_read(quiet, data, TESSDATA)["pages"]


def item(value: str, book: b.Book | None = None, seems: bool = False) -> b.Item:
    genre = b.genre_of(value)
    one = b.item_of("r1", genre, b.key_of(genre, value), value, book or b.Book())
    if seems:
        one.seems = copie.seems(value, TESSDATA)
    return one


def biff(data: bytes, *items: b.Item) -> dict:
    return copie.child_make(quiet, data, TESSDATA, list(items), [], [0], read(data))


def text_of(data: bytes) -> str:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return "\n".join(page.get_text() for page in doc)


def strange(text: str) -> str:
    """The letters of another alphabet in ``text``."""
    return "".join(c for c in text if c.isalpha() and ord(c) > 0x36F and not 0x1E00 <= ord(c) < 0x1F00
                   and not 0xFB00 <= ord(c) < 0xFB07)


# ---- the text ---------------------------------------------------------------------------------

@pytest.mark.parametrize("name", NAMES.values(), ids=NAMES)
def test_a_name_goes_whole_from_the_text(name):
    data = sheet(f"{BEFORE} {name}, {AFTER}", "Fonds Monde")
    assert strange(text_of(data))                        # it was there
    one = item(name)
    made = biff(data, one)
    assert "data" in made, made
    left = text_of(made["data"])
    assert strange(left) == "", left
    assert b.folded(one.out).split()[0] in b.folded(left) and "Fonds Monde" in left and "14328" in left


@pytest.mark.parametrize("written", [
    "Т. О. Щукарев", "Щукарев Т.О.", "ЩУКАРЕВ Тарас", "Щукарева", "с Щукаревым", "Щукарев-Орлёнович", "ТарасЩукарев"])
def test_the_other_writings_of_a_cyrillic_name_leave_nothing(written):
    data = sheet(f"{BEFORE} {written}, {AFTER}")
    made = biff(data, item(NAMES["cyrillic"]))
    assert "data" in made, made
    assert strange(text_of(made["data"])).removeprefix("с") == "", text_of(made["data"])


def test_an_initial_typed_goes_with_the_name():
    data = sheet(f"{BEFORE} М. Щукарев, {AFTER}")         # a Cyrillic M, no « monsieur »
    made = biff(data, item("М. Щукарев"))
    assert strange(text_of(made["data"])) == ""


@pytest.mark.parametrize("text, name", [
    ("客户欧阳模范的账户", "欧阳模范"), ("客户 欧 阳 模 范 的账户", "欧阳模范"), ("张 三的账户", "张三"), ("和张三", "张 三"),
    ("وسمير", "سمير"), ("ريمس", "سمير"), ("ןתיבא", "ןתיבא"[::-1]), ("김모델은", "김모델")])
def test_a_name_with_no_space_around_or_written_backwards(text, name):
    out = copie.replaced(text, b.Finder([item(name)]))
    pieces = [w for w in name.split() if len(w) > 1] or [name.replace(" ", "")]
    assert not any(p in out.replace(" ", "") or p[::-1] in out for p in pieces), out


def test_a_word_that_only_looks_like_the_name_stays():
    finder = b.Finder([item("Иван Щукарев")])
    for text in ("Иванов", "диван", "щука", "Martin", "HBax"):
        assert copie.replaced(text, finder) == text
    assert copie.replaced("欧阳", b.Finder([item("欧阳模范")])) == "欧阳"


# ---- a scan -----------------------------------------------------------------------------------

@pytest.mark.parametrize("name", [NAMES["cyrillic"], NAMES["greek"]], ids=["cyrillic", "greek"])
def test_a_scan_with_its_layer_loses_the_name_in_the_picture_too(name):
    line = f"{BEFORE} {name}, {AFTER}"
    data = scan(sheet(line), layer=line)
    made = biff(data, item(name, seems=True))             # as the window gives it
    assert "data" in made, made
    assert strange(text_of(made["data"])) == ""
    seen = b.folded(pdfs.recognised(made["data"], TESSDATA))
    assert "14328" in seen and made["report"]["replaced"] == 1
    for shape in copie.seems(name, TESSDATA):            # what the recognition reads of these letters
        assert shape not in re.sub(r"[\W_]", "", seen), seen


@pytest.mark.parametrize("name", [NAMES["cyrillic"], NAMES["greek"]], ids=["cyrillic", "greek"])
def test_a_scan_without_a_layer_loses_the_name_whole(name):
    """The recognition only reads Latin letters: the name is known by what it reads of its shape."""
    data = scan(sheet(f"{BEFORE} {name}, {AFTER}"))
    one = item(name, seems=True)
    made = biff(data, one)
    assert "data" in made, made
    assert made["report"]["replaced"] >= 1 and made["report"]["blind"] == [0]
    with pymupdf.open(stream=data, filetype="pdf") as old, pymupdf.open(stream=made["data"], filetype="pdf") as new:
        seen = b.folded(pdfs.recognised(made["data"], TESSDATA))
        assert old[0].get_images() and new[0].get_images()
    assert not any(shape in re.sub(r"[\W_]", "", seen) for shape in one.seems), seen
    assert b.folded(one.out).split()[-1] in seen and "14328" in seen


def test_the_name_typed_wins_over_the_one_proposed_from_its_misread_letters():
    data = scan(sheet(f"{BEFORE} {NAMES['cyrillic']}, {AFTER}"))
    lines = [b.Line(*line) for line in read(data)[0]["lines"]]
    book = b.Book()
    proposed = [b.item_of(f"p{k}", f.genre, f.key, f.value, book) for k, f in enumerate(b.detect([b.PageText(lines)]))]
    assert any(p.genre == "nom" for p in proposed)       # « Tapac OprëHopnu II »
    genre, key = "nom", b.key_of("nom", NAMES["cyrillic"])
    one = b.item_of("r1", genre, key, NAMES["cyrillic"], book)
    one.seems = copie.seems(NAMES["cyrillic"], TESSDATA)
    made = biff(data, *proposed, one)
    seen = b.folded(pdfs.recognised(made["data"], TESSDATA))
    assert set(b.folded(one.out).split()) <= set(re.findall(r"[^\W_]+", seen)), seen
    hits = b.page_hits(b.PageText(lines), b.Finder([*proposed, one], loose=True))
    assert [h.item.row for h, _p in hits if h.item.genre == "nom"] == ["r1"]


def test_the_letters_a_scan_cannot_read_are_told():
    data = scan(sheet(f"{BEFORE} {NAMES['arabic']}, {AFTER}"))
    account = b.item_of("r2", "compte", "14328", "14328", b.Book())
    made = biff(data, item(NAMES["arabic"], seems=True), account)
    assert made["report"]["blind"] == [0]
    assert biff(data, account)["report"]["blind"] == []


# ---- the copy is read again word by word ------------------------------------------------------

@pytest.mark.parametrize("name, piece", [
    (NAMES["cyrillic"], "Щу"), (NAMES["greek"], "Παπα"), (NAMES["arabic"], "النمو"), (NAMES["hebrew"], "דוגמ"),
    (NAMES["chinese"], "欧阳模范"), ("Mme Claire Vernolle", "Vern"), (NAMES["cyrillic"], "Тарас")])
def test_a_copy_that_keeps_a_piece_is_refused(monkeypatch, name, piece):
    data = sheet(f"{BEFORE} {name}, {AFTER}")
    write = copie.text_page
    monkeypatch.setattr(copie, "text_page", lambda *a: _with(write(*a), piece))
    monkeypatch.setattr(copie, "image_page", lambda *a: _with(write(a[0].parent, *a[2:5]), piece))
    made = biff(data, item(name))
    assert made.get("leak", {}).get("row") == "r1", made.keys()


def _with(doc: pymupdf.Document, piece: str) -> pymupdf.Document:
    doc[0].insert_htmlbox((60, 500, 500, 540), f"<p>{piece} reste</p>")
    return doc


def test_a_piece_that_was_another_word_of_the_page_is_no_leak():
    data = sheet(f"{BEFORE} {NAMES['cyrillic']}, {AFTER}", "Щука, рев и тара")
    made = biff(data, item(NAMES["cyrillic"]))
    assert "data" in made and "Щука, рев и тара" in text_of(made["data"])


# ---- what replaces it, and the way back -------------------------------------------------------

@pytest.mark.parametrize("text, can", [
    ("Modèle", True), ("Петров", True), ("Μοντέλο", True), ("模型", False), ("نموذج", False), ("דוגמה", False)])
def test_a_replacement_no_font_can_write_is_known(text, can):
    assert copie.writable(text) is can


def _back(book: b.Book, name: str) -> retour.Back:
    genre, key = b.genre_of(name), b.key_of(b.genre_of(name), name)
    return retour.Back(list(book.entries.values()),
                       [{"genre": genre, "key": key, "value": name, "out": b.shown(genre, name, book)}])


@pytest.mark.parametrize("name", [*NAMES.values(), "Т. О. Щукарев", "Щукарев Т. О.", "张 三"])
def test_the_return_gives_the_name_back_in_a_text(name):
    book = b.Book()
    one = item(name, book)
    text = f"{BEFORE} {name}, {AFTER}"
    given = copie.replaced(text, b.Finder([one]))
    assert strange(given) == "", given
    back = _back(book, name)
    seen = back.seen(given)
    assert [(len(s.options), s.why) for s in seen] == [(1, "")], seen
    out, at = [], 0
    for start, end, new in seen[0].options[0].tokens:
        out.append(given[at:start] + new)
        at = end
    assert "".join(out) + given[at:] == text


@pytest.mark.parametrize("name", [NAMES["cyrillic"], NAMES["greek"]], ids=["cyrillic", "greek"])
def test_the_return_writes_the_name_in_a_document(name):
    book = b.Book()
    given = biff(sheet(f"{BEFORE} {name}, {AFTER}"), item(name, book))["data"]
    back = _back(book, name)
    got = retour.child_look(quiet, given, TESSDATA)
    seen = retour.page_seen(b.PageText([b.Line(*line) for line in got[0]["lines"]]), back)
    todo = {0: [(*p, "nom", k) for k, s in enumerate(seen) for p in s.options[0].pieces]}
    made = retour.child_back(quiet, given, TESSDATA, back, todo, got)
    assert made["report"]["missing"] == [] and name in " ".join(text_of(made["data"]).split())

# ---- what a review of this work found -----------------------------------------------------------------------

def rows_of(*names: str, seems: int = -1) -> list[b.Item]:
    book = b.Book()
    out = [b.item_of(f"r{k}", b.genre_of(n), b.key_of(b.genre_of(n), n), n, book) for k, n in enumerate(names)]
    if seems >= 0:
        out[seems].seems = copie.seems(names[seems], TESSDATA)
    return out


def written(text: str, *names: str) -> tuple[str, list[b.Item]]:
    rows = rows_of(*names)
    made = biff(sheet(text), *rows)
    assert "data" in made, made
    return " ".join(text_of(made["data"]).split()), rows


def test_a_form_of_two_names_goes_to_the_right_person():
    left, (man, woman) = written("Счёт Ивановой закрыт.", "Иванов Пётр", "Иванова Анна")
    assert woman.words[b.folded("иванова")] in left and man.words[b.folded("иванов")] not in left
    left, (man, woman) = written("Счёт Петра Иванова закрыт.", "Иванов Пётр", "Иванова Анна")
    assert set(man.words.values()) <= set(re.findall(r"\w+", left)) and not set(woman.words.values()) & set(left.split())


@pytest.mark.parametrize("name, text, form", [
    ("Иванов Пётр", "Счёт Ивановой закрыт.", "Иванов"), ("Фёдор Достоевский", "Счёт Достоевской.", "Достоевск"),
    ("Лев Толстой", "Анна Толстая.", "Толст"), ("سمير النموذجي", "حساب نموذجي", "نموذجي")])
def test_the_name_that_may_be_of_somebody_else_goes_and_never_comes_back_as_another(name, text, form):
    left, (one,) = written(text, name)
    assert form not in left and "[nom]" in left and not any(new in left for new in one.words.values())


@pytest.mark.parametrize("name", NAMES.values(), ids=NAMES)
def test_the_whole_name_is_written_as_its_whole_replacement(name):
    """The file of the Arabic one does not say the letters of its ligature."""
    left, (one,) = written(f"{BEFORE} {name}, {AFTER}", name)
    assert "[nom]" not in left and re.search(r"\s*".join(map(re.escape, one.out.split())), left), left


@pytest.mark.parametrize("name, text", [
    ("Лев Толстой", "Толстым"), ("Лев Толстой", "Льва Толстого"), ("Фёдор Достоевский", "Достоевским"),
    ("Павел Чех", "Павла Чеха"), ("Ян Ким", "Киму"), ("Мария Соловьёва", "Марии Соловьёвой"), ("سمير النموذجي", "للنموذجي"),
    ("Тарас Щукарев", "Щукарев Т"), ("Тарас Щукарев", "Щукарев, Т."), ("אביתר דוגמני", "א' דוגמני")])
def test_the_other_writings_of_a_name(name, text):
    left, _rows = written(text, name)
    assert strange(left) == ""


@pytest.mark.parametrize("pictured", [True, False], ids=["scan", "text"])
def test_a_latin_client_is_never_taken_for_the_name_it_looks_like(pictured):
    data = sheet("Compte 14328 de Анна Котова.", "Madame Anna Vernolle, compte 77215.")
    made = biff(scan(data) if pictured else data, *rows_of("Анна Котова", seems=0))
    left = pdfs.recognised(made["data"], TESSDATA) if pictured else text_of(made["data"])
    assert "Madame Anna Vernolle" in " ".join(left.split()), left


def test_a_latin_name_is_not_the_cyrillic_one_of_the_same_shape():
    left, _rows = written("Madame Toma Vernolle", "Тома Ора")
    assert left == "Madame Toma Vernolle"


def test_the_client_beside_the_name_of_a_scan_stays():
    made = biff(scan(sheet("Mandataire M. Vernolle Щукарев, compte 77215.")), *rows_of("Тарас Орлёнович Щукарев", seems=0))
    left = pdfs.recognised(made["data"], TESSDATA)
    assert "Vernolle" in left and made["report"]["replaced"] == 1, left


def test_a_latin_name_stuck_to_chinese():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((60, 80), "客户名称Dupont的账户", fontname="china-s", fontsize=12)
        made = biff(doc.tobytes(), *rows_of("Jean Dupont"))
    assert "Dupont" not in text_of(made["data"])


def test_a_word_of_an_address_elsewhere_is_told_and_does_not_refuse_the_copy():
    book, value = b.Book(), "ул. Ленина 5, Москва"
    one = b.item_of("r1", "adresse", b.key_of("adresse", value), value, book)
    made = biff(sheet(f"Адрес: {value}.", "Банк Москва, отделение 3."), one)
    assert "data" in made, made
    assert "Ленина" not in text_of(made["data"]) and made["report"]["doubts"] == [[0, ["r1"]]]
    assert b.pieces_left(["Банк, ул. Ленина."], [one], [f"Адрес: {value}."]) == "r1"      # left in its place


def test_the_replacement_of_another_client_is_no_piece_of_a_name():
    names = ["Paul Silvano", "Luc Dorand"]
    for _ in range(150):
        rows = rows_of(*names, "Jean Martin", "Eve Petit")
        left = [copie.replaced(n, b.Finder(rows)) for n in names]
        assert b.pieces_left(left, rows, names) is None
    rows[2].words["jean"] = "Silvan"                    # kept by an older index
    assert b.pieces_left(["Silvan"], rows, names) is None
    assert b.pieces_left(["Vern"], rows_of("Claire Vernolle"), ["Claire Vernolle"]) == "r0"
