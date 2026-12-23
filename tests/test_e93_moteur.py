"""Step 93, the engine (recette 93, points 1 to 9): what an index puts back in a text, a document, a
scan, and what it leaves. The work of the child processes is done in this one."""

from __future__ import annotations

import math

import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_copie as copie
from app.engine import biffage_travail as travail
from app.engine import document, index_biffage, retour
from app.engine.document import DocumentError
from fixtures import e05_pdfs, e92_pdfs as pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder

pytestmark = pytest.mark.skipif(e05_pdfs.tessdata_dir() is None, reason="no tessdata")


@pytest.fixture(autouse=True)
def here(monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(travail, "_run", lambda work, args, first, total: work(lambda *_a: None, *args))
    yield
    retour.forget()


def entry(family, genre, key, value, out):
    return {"family": family, "genre": genre, "key": key, "value": value, "out": out}


def value(genre, val, out):
    return {"genre": genre, "key": b.key_of(genre, val), "value": val, "out": out}


NAMES = [entry("word", "nom", "claire", "claire", "Alvane"), entry("word", "nom", "vernolle", "vernolle", "Modèle"),
         entry("word", "conseiller", "paul", "paul", "Corvin"), entry("word", "conseiller", "durand", "durand", "Canevas")]
VALUES = [value("nom", "Mme Claire VERNOLLE", "Mme Alvane MODÈLE"), value("conseiller", "Paul Durand", "Corvin Canevas"),
          value("compte", "14328", "100001"), value("compte", "0009-4477-12", "100002"),
          value("naissance", "12/03/1961", "01/01/1950"), value("adresse", "12 rue des Lilas", "1 rue du Modèle"),
          value("adresse", "75012 PARIS", "00001 Exempleville"), value("telephone", "06 12 34 56 78", "01 99 00 00 01"),
          value("courriel", "claire.vernolle@mail.test", "contact1@exemple.invalid"), value("montant", "1 250,75", "1 001,00"),
          value("iban", pdfs.IBAN, "FR00 1111 1111 1100 0001 0000 111")]
CODES = [entry("code", "compte", "14328", "14328", "100001"), entry("code", "compte", "9447712", "0009-4477-12", "100002")]


def back(values=VALUES, entries=(*NAMES, *CODES)):
    return retour.Back(list(entries), list(values))


def seen(text, table=None, **how):
    """[(found, [true values], why)]"""
    return [(s.shown, [o.shown for o in s.options], s.why) for s in (table or back()).seen(text, **how)]


def turned(text, table=None):
    """The text with everything sure put back."""
    out, at = [], 0
    for s in (table or back()).seen(text):
        if not s.why:
            for start, end, new in s.options[0].tokens:
                out.append(text[at:start] + new)
                at = end
    return "".join(out) + text[at:]


# ---- a text -----------------------------------------------------------------------------------

@pytest.mark.parametrize("text, wanted", [
    ("Mme Alvane MODÈLE détient le compte 100001.", "Mme Claire VERNOLLE détient le compte 14328."),
    ("Madame Modèle, voici", "Madame Vernolle, voici"),
    ("MODÈLE Alvane", "VERNOLLE Claire"), ("**Alvane Modèle**", "**Claire Vernolle**"),
    ("Votre conseiller Corvin Canevas", "Votre conseiller Paul Durand"), ("A. Modèle", "A. Modèle"),
    ("| 100002 | 100001 |", "| 0009-4477-12 | 14328 |"),
    ("née le 01/01/1950", "née le 12/03/1961"), ("née le 1er janvier 1950", "née le 12 mars 1961"),
    ("née le 1950-01-01", "née le 1961-03-12"),
    ("1 rue du Modèle, 00001 Exempleville", "12 rue des Lilas, 75012 PARIS"),
    ("01 99 00 00 01 ou +33 1 99 00 00 01", "06 12 34 56 78 ou +33 6 12 34 56 78"),
    ("contact1@exemple.invalid", "claire.vernolle@mail.test"), ("versé 1 001,00 € le", "versé 1 250,75 € le"),
    ("versé 1001,00 €", "versé 1250,75 €"),
    ("IBAN FR00 1111 1111 1100 0001 0000 111", "IBAN " + pdfs.IBAN),
    ("IBAN FR0011111111110000010000111", "IBAN " + pdfs.IBAN.replace(" ", "")),
])
def test_what_is_whole_comes_back(text, wanted):
    assert turned(text) == wanted


@pytest.mark.parametrize("text", [
    "1000012", "2100001", "le dossier A100001", "100001,50", "3.100001", "100001 €", "100001 parts", "1 100 001",
    "un modèle de canevas", "Modèles", "3 rue du Modèle", "11 rue du Modèle", "900001 Exempleville", "contact12@exemple.invalid",
    "xcontact1@exemple.invalid", "02/01/1950", "1001 parts", "11 001,00 €", "Alvanes", "FR00 1111 1111 1100 0001 0000 1112",
    "01 99 00 00 012", "10001"])
def test_what_is_not_whole_stays(text):
    assert turned(text) == text


@pytest.mark.parametrize("text, why", [
    ("Modèle de courrier", "word"), ("Le Motif, le Canevas", "word"), ("compte de 100 001 ans", None), ("le 100 001 du", "written"),
    ("100001-2", "written"), ("né le 01/01/50", "written"), ("1 001 €", "written"), ("Alvane Canevas", "mixed")])
def test_what_may_be_wrong_says_why(text, why):
    got = seen(text)
    assert {w for _f, _v, w in got} == ({why} if why else set()), got
    assert turned(text) == text


def test_one_replacement_for_two_values_gives_both_and_none_is_sure():
    table = back(VALUES + [value("compte", "55667", "100001")])
    assert seen("compte 100001", table) == [("100001", ["14328", "55667"], "two")]
    two = back(entries=NAMES + [entry("word", "nom", "martin", "martin", "Modèle")])
    [(found, values, why)] = seen("Mme Modèle", two)
    assert why == "two" and sorted(values) == ["Mme Martin", "Mme Vernolle"] and found == "Mme Modèle"


def test_a_picture_is_read_one_character_away_and_a_text_never():
    text = "Compte 10000Z, Mme Alvame Modèle, né 0l/01/1950, 100007 et 100001"
    assert [f for f, _v, _w in seen(text)] == ["Modèle", "100001"]
    got = seen(text, read=lambda _k: True)
    assert got == [("10000Z", ["0009-4477-12"], "near"), ("Mme Alvame Modèle", ["Mme Claire Vernolle"], "near"),
                   ("0l/01/1950", ["12/03/1961"], "near"), ("100007", ["14328", "0009-4477-12"], "near"),
                   ("100001", ["14328"], "")]
    assert seen("100001", read=lambda _k: True, doubt=lambda _k: True) == [("100001", ["14328"], "near")]


def test_a_name_given_as_one_and_a_replacement_typed():
    table = retour.Back([entry("whole", "nom", "claire vernolle", "Mme Claire VERNOLLE", "Dossier Alpha 7")],
                        [value("nom", "Mme Claire VERNOLLE", "Mme Dossier Alpha 7"), value("compte", "14328", "Compte courant")])
    assert turned("Mme Dossier Alpha 7 : Compte courant", table) == "Mme Claire VERNOLLE : 14328"
    assert seen("son compte courant", table) == [("compte courant", ["14328"], "word")]


def _page(*lines) -> b.PageText:
    with pymupdf.open() as doc:
        page = doc.new_page()
        for k, text in enumerate(lines):
            page.insert_text((60, 80 + 30 * k), text, fontsize=11)
        return b.PageText(copie._raw(page)[0])


def test_the_rows_of_a_page_come_in_its_order():
    page = _page("Compte 100001 de Mme Alvane Modèle", "Contact contact1@exemple.invalid, contrat 100002")
    assert [s.shown for s in retour.page_seen(page, back())] == [
        "100001", "Mme Alvane Modèle", "contact1@exemple.invalid", "100002"]


@pytest.mark.parametrize("label", ["Compte", "COMPTE", "Client"])
def test_a_word_and_a_number_are_not_the_code_of_a_fund(label):
    """« compte100002 » has the key of an ISIN: it was protected, so left as it is, here and in a biffed copy."""
    for n in range(100001, 100011):
        table = back([value("compte", "14328", str(n))], [])
        assert [s.shown for s in retour.page_seen(_page(f"{label} {n}"), table)] == [str(n)]
        assert str(n) in [f.value for f in b.detect([_page(f"{label} {n}")])]
    for code in ("FR0010315770", "FR 0010315770", "FR00 1031 5770"):
        assert b.isin_valid(code)


# ---- the work ---------------------------------------------------------------------------------

def index_of(name, values=VALUES, entries=(*NAMES, *CODES), password=None):
    made = index_biffage.create(name, password)
    made.entries, made.values = [dict(e) for e in entries], [dict(v) for v in values]
    index_biffage.save(made)
    return made.ident


OTHER = ([entry("word", "nom", "jean", "jean", "Orlian"), entry("word", "nom", "tavernier", "tavernier", "Gabarit"),
          entry("code", "compte", "777123", "777123", "100001")],
         [value("nom", "M. Jean Tavernier", "M. Orlian Gabarit"), value("compte", "777123", "100001")])


def test_the_index_of_another_folder_finds_nothing_and_names_the_right_one():
    mine, other = index_of("A"), index_of("B", OTHER[1], OTHER[0])
    got = retour.paste("Mme Alvane Modèle, compte 100001")
    assert got["suggested"] == mine
    assert retour.choose(got["work"], other) == {"rows": [], "more": 0, "fit": "other", "better": mine}
    right = retour.choose(got["work"], mine)
    assert right["fit"] == "ok" and [(r["value"], r["why"]) for r in right["rows"]] == [("Mme Claire Vernolle", ""), ("14328", "")]


def test_numbers_alone_prove_no_index_when_there_are_several():
    """100001 stands in every index: the value of another client must not come ticked."""
    mine = index_of("A")
    got = retour.paste("compte 100001")
    assert got["suggested"] == mine and [r["why"] for r in retour.choose(got["work"], mine)["rows"]] == [""]
    other = index_of("B", OTHER[1], OTHER[0])
    got = retour.paste("compte 100001")
    assert got["suggested"] is None
    for ident in (mine, other):
        chosen = retour.choose(got["work"], ident)
        assert chosen["fit"] == "unsure" and [r["why"] for r in chosen["rows"]] == ["index"]


def test_a_text_about_two_folders_leaves_their_common_numbers():
    mine = index_of("A")
    index_of("B", OTHER[1], OTHER[0])
    got = retour.paste("Mme Alvane Modèle 100001 et 100002 ; M. Orlian Gabarit 100001")
    rows = {(r["found"], r["why"]) for r in retour.choose(got["work"], mine)["rows"]}
    assert rows == {("Mme Alvane Modèle", ""), ("100001", "index"), ("100002", "index")}


def test_a_replacement_unknown_to_the_index_puts_its_numbers_in_doubt():
    mine = index_of("A")
    got = retour.paste("Mme Alvane Modèle 100001, contact9@exemple.invalid")
    assert {(r["found"], r["why"]) for r in retour.choose(got["work"], mine)["rows"]} == {
        ("Mme Alvane Modèle", ""), ("100001", "index")}


def test_an_index_closed_by_a_password_is_never_opened_by_itself():
    mine = index_of("A", password="Mot de passe 93 !")
    got = retour.paste("Mme Alvane Modèle, compte 100001")
    assert got["suggested"] is None
    for password, code in ((None, "biffage_index_locked"), ("x" * 9, "biffage_index_wrong_password")):
        with pytest.raises(DocumentError) as error:
            retour.choose(got["work"], mine, password)
        assert error.value.code == code
    assert len(retour.choose(got["work"], mine, "Mot de passe 93 !")["rows"]) == 2
    assert len(retour.choose(got["work"], mine)["rows"]) == 2                 # open for this window


def test_the_text_keeps_what_is_unticked_and_refuses_two_values_for_one():
    mine = index_of("A", VALUES + [value("compte", "55667", "100002")])
    text = "Mme Alvane Modèle\r\n\t100001 et 100002"
    got = retour.paste(text)
    rows = retour.choose(got["work"], mine)["rows"]
    name = next(r["id"] for r in rows if r["genre"] == "nom")
    assert retour.convert(got["work"], [name]) == {"text": "Mme Claire Vernolle\r\n\t100001 et 100002", "replaced": 1}
    two = [r["id"] for r in rows if r["found"] == "100002"]
    assert len(two) == 2 and len({r["place"] for r in rows if r["found"] == "100002"}) == 1
    for ticked, code in ((two, "retour_two_values"), ([], "biffage_nothing"), (["r99"], "biffage_gone")):
        with pytest.raises(DocumentError) as error:
            retour.convert(got["work"], ticked)
        assert error.value.code == code and "14328" not in str(error.value)


# ---- a document -------------------------------------------------------------------------------

def opened(tmp_path, data, name="document.pdf"):
    path = tmp_path / name
    path.write_bytes(data)
    document.open_path(str(path))
    return path


def biffed(tmp_path, data, name="Dossier Essai"):
    """(the biffed copy, the id of its index, its rows ticked)"""
    opened(tmp_path, data, "original.pdf")
    made = index_biffage.create(name)
    work = travail.search(document._s.revision)["work"]
    rows = [r for r in travail.choose(work, made.ident)["rows"] if r["kind"] != "image"]
    copy, _report = travail.make(work, [r["id"] for r in rows])
    return copy, made.ident, rows


def tight(data):
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return "".join("".join(page.get_text(sort=True) for page in doc).split())


def put_back(tmp_path, ident, all_rows=True):
    found = retour.read(document._s.revision)
    chosen = retour.choose(found["work"], ident)
    ticked, places = [], set()
    for r in chosen["rows"]:
        if (all_rows or not r["why"]) and r["place"] not in places:
            places.add(r["place"])
            ticked.append(r["id"])
    out = tmp_path / "retour.pdf"
    return out, retour.save(found["work"], ticked, str(out), True), chosen


def test_a_biffed_document_comes_back_value_by_value(tmp_path):
    """Recette 93, point 7: biffed with an index then put back by it, every true value is read again."""
    data = pdfs.statement(everywhere=True)
    copy, ident, rows = biffed(tmp_path, data)
    path = opened(tmp_path, copy, "biffé.pdf")
    index_file = index_biffage.folder() / f"{ident}.index"
    before = index_file.read_bytes()
    out, report, chosen = put_back(tmp_path, ident)
    assert chosen["fit"] == "ok" and report["missing"] == [] and report["left"] == []
    assert path.read_bytes() == copy and index_file.read_bytes() == before
    first, last = tight(data), tight(out.read_bytes())
    for row in rows:
        value_ = "".join(row["value"].split())
        assert first.count(value_) == last.count(value_) or row["genre"] == "nom", row["genre"]
        assert value_.casefold() in last.casefold(), row["genre"]
        assert "".join(row["out"].split()) not in last or row["out"].isdigit(), row["genre"]
    with pymupdf.open(stream=data, filetype="pdf") as one, pymupdf.open(out) as two:
        assert [t for _l, t, _p in two.get_toc()] == [t for _l, t, _p in one.get_toc()]
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".~")]


def test_what_is_unticked_stays_in_the_copy(tmp_path):
    copy, ident, _rows = biffed(tmp_path, pdfs.statement())
    opened(tmp_path, copy, "biffé.pdf")
    found = retour.read(document._s.revision)
    rows = retour.choose(found["work"], ident)["rows"]
    account = next(r for r in rows if r["value"] == "14328")
    out = tmp_path / "retour.pdf"
    retour.save(found["work"], [account["id"]], str(out))
    text = tight(out.read_bytes())
    assert "14328" in text and "Vernolle" not in text and "VERNOLLE" not in text and "contact1@exemple.invalid" in text


def report_of_an_ai(ident, link=True) -> bytes:
    """What an AI may give: other sentences, another layout, a chart, the replacements of the index."""
    index = index_biffage.read(ident)
    outs = {v["value"]: v["out"] for v in index.values}
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 80), "Synthèse pour " + outs[pdfs.NAME], fontsize=16)
        page.insert_text((60, 120), f"Le compte {outs['14328']} progresse, le contrat {outs['0009-4477-12']} recule.", fontsize=12)
        page.insert_text((60, 150), "Référence 1000012, 2 000 parts.", fontsize=12)
        page.draw_rect((60, 200, 300, 230), fill=(0.2, 0.4, 0.8))
        page.insert_text((310, 220), outs["14328"], fontsize=12)
        if link:
            page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(60, 60, 200, 90), "uri": "https://exemple.test/a"})
        return doc.tobytes()


@pytest.mark.parametrize("picture", [False, True])
def test_the_report_of_an_ai_as_a_text_and_as_a_picture(tmp_path, picture):
    _copy, ident, _rows = biffed(tmp_path, pdfs.statement())
    data = report_of_an_ai(ident)
    opened(tmp_path, pdfs.scanned(data) if picture else data, "ia.pdf")
    out, report, chosen = put_back(tmp_path, ident, all_rows=False)
    rows = {r["value"]: r["count"] for r in chosen["rows"] if not r["why"]}
    assert rows == {"Mme Claire VERNOLLE": 1, "14328": 2, "0009-4477-12": 1}
    assert report["as_images"] == ([0] if picture else []) and report["left"] == []
    text = tight(out.read_bytes())
    for wanted in ("MmeClaireVERNOLLE", "compte14328", "0009-4477-12", "1000012"):
        assert wanted in text, wanted
    if not picture:
        with pymupdf.open(out) as doc:
            assert [link["uri"] for link in doc[0].get_links()] == ["https://exemple.test/a"]


def chart(first, second, dpi=200, gray=False) -> bytes:
    """A bar and a pie as an AI draws them, their labels on the colours and beside them."""
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((60, 120), f"Le compte {first} progresse, le contrat {second} recule.", fontsize=12)
        page.draw_rect((60, 200, 300, 230), fill=(0.2, 0.4, 0.8))
        page.insert_text((310, 220), first, fontsize=12)
        c, a = (300, 420), 0
        for part, colour, label in ((130, (.2, .4, .8), first), (110, (.9, .5, .1), second), (70, (.3, .7, .3), first),
                                    (50, (.95, .85, .3), second)):
            edge = math.radians(a)
            page.draw_sector(c, (c[0] + 100 * math.cos(edge), c[1] + 100 * math.sin(edge)), -part, color=(1, 1, 1), fill=colour)
            middle = math.radians(a + part / 2)
            page.insert_text((c[0] + 62 * math.cos(middle) - 18, c[1] + 62 * math.sin(middle) + 4), label, fontsize=10,
                             color=(1, 1, 1) if part > 100 else (0, 0, 0))
            page.insert_text((c[0] + 128 * math.cos(middle) - 18, c[1] + 112 * math.sin(middle) + 4), label, fontsize=11)
            a += part
        if gray:
            return pdfs.scanned(doc.tobytes(), dpi)
        pix = page.get_pixmap(dpi=dpi)
    with pymupdf.open() as out:
        sheet = out.new_page()
        sheet.insert_image(sheet.rect, stream=pix.tobytes("png"))
        return out.tobytes(deflate=True)


@pytest.mark.parametrize("how", [{}, {"dpi": 130}, {"gray": True}])
def test_the_labels_of_a_chart_come_back(tmp_path, how):
    """The use the human has: a pie an AI drew from the replacements, read with the true accounts."""
    ident = index_of("A")
    opened(tmp_path, chart("100001", "100002", **how), "graphique.pdf")
    out, report, chosen = put_back(tmp_path, ident)
    assert {(r["found"], r["value"], r["count"], r["why"]) for r in chosen["rows"]} == {
        ("100001", "14328", 6, ""), ("100002", "0009-4477-12", 5, "")}
    text = tight(out.read_bytes())
    assert text.count("14328") == 6 and text.count("0009-4477-12") == 5 and "10000" not in text
    with pymupdf.open(out) as doc:                       # the label of the bar had the height of the bar
        sizes = [s["size"] for t in doc[0].get_text("dict")["blocks"] for li in t.get("lines", []) for s in li["spans"]
                 if "14328" in s["text"]]
    assert len(sizes) == 6 and 7 < min(sizes) and max(sizes) < 13
    assert report["left"] == [] and report["missing"] == []


def test_a_document_that_changed_or_a_work_closed_is_refused(tmp_path):
    copy, ident, _rows = biffed(tmp_path, pdfs.statement())
    opened(tmp_path, copy, "biffé.pdf")
    work = retour.read(document._s.revision)["work"]
    retour.choose(work, ident)
    with pytest.raises(DocumentError) as error:
        retour.save(work, ["r1"], str(tmp_path / "biffé.pdf"), True)
    assert error.value.code == "is_current_document"
    retour.forget()
    with pytest.raises(DocumentError) as error:
        retour.choose(work, ident)
    assert error.value.code == "biffage_gone"
