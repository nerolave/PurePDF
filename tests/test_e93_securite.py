"""Step 93: a wrong true value is never put back, nor a true value let through (first turn of validation).

Each case came ticked and wrong at first: common words taken for a replacement, the value of another
folder, a replacement freed then given again, what is under a zone to redact. All is invented.
"""

from __future__ import annotations

import time

import pymupdf
import pytest

from app.engine import biffage as b
from app.engine import biffage_travail as travail
from app.engine import document, index_biffage, retour
from fixtures import e05_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse


def built(rows, typed=(), forced=()):
    """(entries, values) as step 92 keeps them for ``rows`` (genre, value). ``typed``: (genre, value,
    replacement) typed by the user, by ``biffage.typed``. ``forced``: {word: replacement} for names."""
    book = b.Book()
    for word, out in dict(forced).items():
        book._keep({"family": "word", "genre": "nom", "key": word, "value": word, "out": out})
    said = {(g, v): o for g, v, o in typed}
    values = []
    for genre, val in [*rows, *said]:
        key = b.key_of(genre, val)
        if (genre, val) in said:
            b.typed(genre, key, val, said[genre, val], book)
        else:
            b.item_of("", genre, key, val, book)
        values.append((genre, key, val))
    kept = [{"genre": g, "key": k, "value": v, "out": b.shown(g, v, book)} for g, k, v in values]
    return [dict(e) for e in book.entries.values()], kept


def stored(name, made, password=None):
    index = index_biffage.create(name, password)
    index.entries, index.values = made
    index_biffage.save(index)
    return index.ident


def table(made):
    return retour.Back(*[list(p) for p in made])


def through(text, ident):
    """(what the window does without a touch: paste, choose, convert the ticked rows, the choice)."""
    got = retour.paste(text)
    chosen = retour.choose(got["work"], ident)
    ticked = [r["id"] for r in chosen["rows"] if not r["why"]]
    done = retour.convert(got["work"], ticked)["text"] if ticked else text
    return done, got["suggested"], chosen


def pdf(*lines, size=11, rotate=0, width=595, height=842, extra=None, font="helv"):
    """``lines``: texts, or (x, y, text[, size])."""
    with pymupdf.open() as doc:
        page = doc.new_page(width=width, height=height)
        for k, line in enumerate(lines):
            x, y, text, s = (50, 80 + 22 * k, line, size) if isinstance(line, str) else (*line, size)[:4]
            page.insert_text((x, y), text, fontsize=s, fontname=font)
        if extra:
            extra(doc, page)
        if rotate:
            page.set_rotation(rotate)
        return doc.tobytes()


def opened(tmp_path, data, name="document.pdf"):
    path = tmp_path / name
    path.write_bytes(data)
    document.open_path(str(path))
    return path


def back(tmp_path, data, ident):
    """(rows, text of the copy) of a document put back without a touch"""
    path = opened(tmp_path, data)
    got = retour.read(document._s.revision)
    chosen = retour.choose(got["work"], ident)["rows"]
    rows, ticked = [(r["found"], r["value"], r["count"], r["why"]) for r in chosen], [r["id"] for r in chosen if not r["why"]]
    if not ticked:
        return rows, None
    out = tmp_path / "retour.pdf"
    retour.save(got["work"], ticked, str(out), True)
    assert path.read_bytes() == data
    with pymupdf.open(out) as doc:
        return rows, "\n".join(page.get_text(sort=True) for page in doc)


@pytest.fixture(autouse=True)
def here(monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_TESSDATA", str(e05_pdfs.tessdata_dir()))
    monkeypatch.setattr(travail, "_run", lambda work, args, first, total: work(lambda *_a: None, *args))
    yield
    retour.forget()
    travail.forget()


A = built([("nom", "Mme Claire VERNOLLE"), ("compte", "14328"), ("compte", "55667")], forced={"claire": "Alvane", "vernolle": "Modèle"})
B = built([("nom", "M. Paul DURAND"), ("nom", "Mme Lucie BERNIER"), ("compte", "777123")],
          forced={"paul": "Orlian", "durand": "Gabarit", "lucie": "Talvine", "bernier": "Patronet"})


def biff(tmp_path, data, ident, typed=()):
    """A document biffed by the true code of step 92, some replacements typed in the window: its text."""
    opened(tmp_path, data)
    work = travail.search(document._s.revision)["work"]
    rows = travail.choose(work, ident)["rows"]
    for val, new in typed:
        rows = travail.retype(work, next(r["id"] for r in rows if r["value"] == val), new)["rows"]
    copy, _report = travail.make(work, [r["id"] for r in rows if r["kind"] not in ("image", "montant")])
    with pymupdf.open(stream=copy, filetype="pdf") as doc:
        return copy, doc[0].get_text(sort=True)


def test_the_plain_way():
    assert through("Mme Alvane MODÈLE, compte 100001", stored("A", A))[0] == "Mme Claire VERNOLLE, compte 14328"


# ---- a replacement typed, « Client A », « Compte A », « Compte 1 » ---------------------------------------

@pytest.mark.parametrize("text", ["Le client a versé 500 euros.", "Votre compte a progressé de 3 %.", "Compte : 1 250,75 euros"])
def test_a_typed_replacement_made_of_common_words(tmp_path, text):
    ident = index_biffage.create("Dossier").ident
    biff(tmp_path, pdf("Mme Claire VERNOLLE, compte 14328, contrat 55667"), ident,
         [("Mme Claire VERNOLLE", "Client A"), ("14328", "Compte A"), ("55667", "Compte 1")])
    assert through(text, ident)[0] == text


def test_it_proves_the_wrong_index_and_the_account_of_another_client_comes():
    wrong = stored("Vernolle", built([("compte", "14328")], typed=[("nom", "Mme Claire VERNOLLE", "Client A")]))
    stored("Durand", B)
    text = "Le client a versé 500 euros sur le compte 100001."        # an answer about the folder « Durand »
    done, suggested, chosen = through(text, wrong)
    assert "14328" not in done, (done, suggested == wrong, chosen["fit"])


# ---- « Valeur 1 », « Lieu 1 », made by the index itself --------------------------------------------------

@pytest.mark.parametrize("text", ["Valeur : 1 001,00 €", "Valeur : 1 250,75 €", "En premier lieu, 1 contrat est ouvert.",
                                  "La réunion a lieu 1 fois par an."])
def test_the_replacements_valeur_1_and_lieu_1_are_ordinary_french(text):
    made = built([("libre", "Les Tisserands du Lac 4"), ("adresse", "Residence les Lilas"), ("nom", "Mme Claire VERNOLLE")],
                 forced={"claire": "Alvane", "vernolle": "Modèle"})
    assert [v["out"] for v in made[1]][:2] == ["Valeur 1", "Lieu 1"]
    assert through(text, stored("A", made))[0] == text


def test_in_a_table_of_a_pdf(tmp_path):
    ident = stored("A", built([("libre", "Les Tisserands du Lac 4"), ("montant", "1 250,75")]))
    _rows, text = back(tmp_path, pdf((50, 100, "Valeur"), (110, 100, "1 001,00")), ident)
    assert "1 250,75" in " ".join(text.split()) and "Tisserands" not in text, text


# ---- « M. » read as the initial of a first name -----------------------------------------------------------

@pytest.mark.parametrize("text, wanted", [
    ("M. Modèle a signé.", "M. Vernolle a signé."), ("Mme Modèle et M. Modèle", "Mme Vernolle et M. Vernolle")])
def test_monsieur_becomes_the_initial_of_his_wife(text, wanted):
    ident = stored("A", built([("nom", "Mme Claire VERNOLLE"), ("nom", "M. Paul VERNOLLE")],
                              forced={"claire": "Mirvane", "paul": "Corvin", "vernolle": "Modèle"}))
    assert through(text, ident)[0] == wanted


def test_a_true_initial_left_by_the_biffing_becomes_the_one_of_another(tmp_path):
    """« A. VERNOLLE » (Anne, nowhere else) stays « A. MODÈLE » in the copy; it comes back « C. VERNOLLE »."""
    ident = stored("A", A)
    _copy, text = biff(tmp_path, pdf("Titulaire : Mme Claire VERNOLLE", "Mandataire : A. VERNOLLE"), ident)
    assert "A. MODÈLE" in text
    assert "C. VERNOLLE" not in through(text, ident)[0]


def test_a_heading():
    text = "A. Modèle de portefeuille"
    assert through(text, stored("A", A))[0] == text


# ---- a replacement freed in the index, then given to another account ----------------------------------------

def test_the_replacement_of_an_account_given_to_another_one(tmp_path):
    ident = index_biffage.create("Dossier").ident
    _copy, first = biff(tmp_path, pdf("Compte 14328 de Mme Claire VERNOLLE"), ident)
    assert "100001" in first
    biff(tmp_path, pdf("Compte 14328 de Mme Claire VERNOLLE"), ident, [("14328", "Compte joint")])
    biff(tmp_path, pdf("Compte 77001 de M. Paul DURAND"), ident)
    done, _suggested, chosen = through(first, ident)       # an answer about the first document
    assert "77001" not in done, (done, chosen["fit"], [(r["found"], r["value"], r["why"]) for r in chosen["rows"]])


# ---- what says that the text is of another folder ------------------------------------------------------

def test_an_example_name_unknown_to_the_only_index():
    done, _suggested, chosen = through("Mme Alvane Modèle, compte 100001", stored("Durand", B))
    assert "777123" not in done, (done, chosen["fit"])


def test_the_other_index_is_closed_by_a_password():
    mine = stored("Vernolle", A)
    stored("Durand", B, "Mot de passe 93 !")
    done, _suggested, chosen = through("Mme Alvane Modèle 100001 ; M. Orlian Gabarit 100001", mine)
    assert not done.endswith("14328"), (done, chosen["fit"])


def test_a_family_name_shared_by_two_indexes():
    """« Alvane Patronet » is of the first folder; the second one has another « Patronet »."""
    stored("Vernolle", built([("nom", "Mme Claire VERNOLLE"), ("compte", "14328")], forced={"claire": "Alvane", "vernolle": "Patronet"}))
    other = stored("Durand", B)
    done, _s, chosen = through("Mme Alvane Patronet et M. Orlian Gabarit", other)
    assert "Bernier" not in done, (done, chosen["fit"])


def test_a_round_amount_proves_an_index_of_more_than_999_amounts():
    wrong = stored("Vernolle", built([("montant", f"{3000 + 3 * k},10") for k in range(1000)] + [("compte", "14328")]))
    stored("Durand", B)
    done, suggested, _c = through("Versement de 2 000,00 € sur le compte 100001.", wrong)
    assert "14328" not in done, (done, suggested == wrong)


# ---- a zone to redact -------------------------------------------------------------------------------------

def test_nothing_true_is_under_the_black_zone_of_the_copy(tmp_path):
    def redact(_doc, page):
        page.add_redact_annot((50, 90, 400, 106))
    ident = stored("A", A)
    back(tmp_path, pdf("Compte 100002 ouvert", "Compte 100001 de Mme Alvane MODÈLE", extra=redact), ident)
    with pymupdf.open(tmp_path / "retour.pdf") as doc:
        pix = doc[0].get_pixmap(clip=(60, 95, 390, 102))
        assert set(pix.samples) == {0}                     # black for the eye
        under = doc[0].get_text(clip=(50, 88, 400, 108))
    assert "14328" not in under and "VERNOLLE" not in under, under


# ---- other rows ticked that are wrong ------------------------------------------------------------------------

def test_an_invented_first_name_that_is_a_common_word():
    ident = stored("A", built([("nom", "Mme Claire VERNOLLE")], forced={"claire": "Berline", "vernolle": "Modèle"}))
    text = "Le prêt finance une berline d'occasion."
    assert through(text, ident)[0] == text


@pytest.mark.parametrize("text", ["PEA : 100 001 €", "Compte courant : 100 001 €"])
def test_an_amount_after_the_word_of_an_account(text):
    assert through(text, stored("A", A))[0] == text


def test_the_street_of_the_example_address_before_a_first_name():
    ident = stored("A", built([("nom", "Mme Claire VERNOLLE"), ("adresse", "12 rue des Lilas")], forced={"claire": "Hermiane", "vernolle": "Modèle"}))
    done = through("Domicile : 1 rue du Modèle, Hermiane a signé.", ident)[0]
    assert "rue du Vernolle" not in done, done


def test_client_2_becomes_the_client_of_the_folder(tmp_path):
    ident = index_biffage.create("Dossier").ident
    biff(tmp_path, pdf("Mme Claire VERNOLLE, compte 14328"), ident, [("Mme Claire VERNOLLE", "Client 1")])
    biff(tmp_path, pdf("Chere Madame VERNOLLE, bonjour"), ident)      # another letter of the same folder
    done = through("M. Client 2 a signé.", ident)[0]
    assert "ernolle" not in done.lower(), done


@pytest.mark.parametrize("new, text", [("2025", "Bilan de 2025"), ("1234", "1234 clients")])
def test_a_short_number_typed_for_an_account(new, text):
    assert through(text, stored("A", built([], typed=[("compte", "14328", new)])))[0] == text


def test_two_spellings_of_one_name():
    ident = stored("A", built([("nom", "M. Paul LEFEVRE"), ("nom", "Mme Anne LEFÈVRE")], forced={"paul": "Corvin", "anne": "Alvane", "lefevre": "Canevas"}))
    assert through("Mme Alvane CANEVAS", ident)[0] == "Mme Anne LEFÈVRE"


# ---- robustness ------------------------------------------------------------------------------------------------

def test_the_rows_of_an_index_sent_after_another_was_chosen():
    mine, other = stored("Vernolle", A), stored("Durand", B)
    work = retour.paste("Compte 100001, Mme Alvane Modèle. M. Orlian Gabarit.")["work"]
    ticked = [r["id"] for r in retour.choose(work, mine)["rows"] if r["value"] == "14328"]
    retour.choose(work, other)
    with pytest.raises(document.DocumentError):
        print(retour.convert(work, ticked))


def test_a_long_dense_text_holds_the_window():
    ident = stored("A", A)
    row = "100001;Alvane Modèle;100002\n"
    text = row * (retour.MAX_TEXT // len(row))
    start = time.perf_counter()
    work = retour.paste(text)["work"]
    spent = time.perf_counter() - start
    print(f"{len(text)} characters: paste {spent:.1f} s")
    retour.choose(work, ident)
    print(f"paste and choose {time.perf_counter() - start:.1f} s")
    assert spent < 10


@pytest.mark.parametrize("text", ["Mme Alvane\nPatronet", "**Alvane** Patronet", "Alvane\u00a0 Patronet"])
def test_two_names_mixed_across_a_line_end_or_bold_letters(text):
    ident = stored("A", built([("nom", "Mme Claire VERNOLLE"), ("nom", "M. Paul DURAND")],
                              forced={"claire": "Alvane", "vernolle": "Modèle", "paul": "Corvin", "durand": "Patronet"}))
    assert through(text, ident)[0] == text                 # « Alvane Patronet » on one line comes unticked: « mixed »


@pytest.mark.parametrize("text", ["Contrat 01 99 00 00 01 02", "Reference 12 01 99 00 00 01"])
def test_a_phone_inside_a_longer_number(text):
    assert through(text, stored("A", built([("telephone", "06 12 34 56 78")])))[0] == text


def test_one_damaged_index_stops_every_pasted_text():
    mine = stored("A", A)
    stored("Abime", ([{"family": "date", "genre": "naissance", "key": "1961-13-45", "value": "1961-13-45", "out": "1950-01-01"}], []))
    assert through("Mme Alvane Modèle", mine)[0] == "Mme Claire Vernolle"


def test_the_other_index_is_beyond_the_thirty_looked_at():
    stored("Durand", B)
    for k in range(30):
        stored(f"Dossier {k}", ([], []))
    done, _s, chosen = through("Mme Alvane Modèle 100001 ; M. Orlian Gabarit 100001", stored("Vernolle", A))
    assert not done.endswith("14328"), (done, chosen["fit"])


def test_notes_and_attached_files_go_without_a_word(tmp_path):
    def extra(doc, page):
        page.add_text_annot((400, 60), "Remarque importante")
        doc.embfile_add("annexe.txt", b"annexe", filename="annexe.txt")
    ident = stored("A", A)
    opened(tmp_path, pdf("Compte 100001 de Mme Alvane MODÈLE", extra=extra))
    got = retour.read(document._s.revision)
    rows = retour.choose(got["work"], ident)["rows"]
    out = tmp_path / "retour.pdf"
    report = retour.save(got["work"], [r["id"] for r in rows], str(out))
    with pymupdf.open(out) as doc:
        left = len(list(doc[0].annots())) + doc.embfile_count()
    assert left == 2 or any(k in report for k in ("notes", "files", "dropped", "lost")), (left, sorted(report))


def test_accounts_under_the_heading_number_of_securities(tmp_path):
    """The labels of a chart titled « Nombre de titres »: nothing converted, nothing said."""
    ident = stored("A", A)

    def titles(_doc, page):
        page.insert_text((60, 100), "Nombre de titres", fontsize=12)
        for k, code in enumerate(("100001", "100002")):
            page.insert_text((60 + 60 * k, 130), code, fontsize=9)
    rows, _text = back(tmp_path, pdf(extra=titles), ident)
    assert [r[1] for r in rows] == ["14328", "55667"]


def test_monsieur_martin_keeps_his_title_when_he_is_biffed():
    made = built([("nom", "M. Jean MARTIN")], forced={"jean": "Corvin", "martin": "Croquis"})
    assert made[1][0]["out"] == "M. Corvin CROQUIS"
    assert through("M. Corvin CROQUIS a signé.", stored("A", made))[0] == "M. Jean MARTIN a signé."


# ---- and what is right still comes back -------------------------------------------------------

@pytest.mark.parametrize("text, wanted", [
    ("Le Client A a versé 500 euros.", "Le Claire VERNOLLE a versé 500 euros."),
    ("Votre **Compte A** progresse", "Votre **14328** progresse"), ("Compte 1, ouvert en 2020", "55667, ouvert en 2020")])
def test_a_typed_replacement_as_it_was_typed_comes_back(text, wanted):
    made = built([], typed=[("nom", "Mme Claire VERNOLLE", "Client A"), ("compte", "14328", "Compte A"), ("compte", "55667", "Compte 1")])
    assert through(text, stored("A", made))[0] == wanted


def test_names_one_under_the_other_are_not_mixed():
    ident = stored("A", built([("nom", "Mme Claire VERNOLLE"), ("nom", "M. Paul DURAND")],
                              forced={"claire": "Alvane", "vernolle": "Modèle", "paul": "Corvin", "durand": "Patronet"}))
    assert through("Mme Alvane Modèle\nM. Corvin Patronet\nAlvane Modèle\nCorvin Patronet", ident)[0] == (
        "Mme Claire Vernolle\nM. Paul Durand\nClaire Vernolle\nPaul Durand")


def test_a_replacement_changed_brings_back_the_former_copies_too(tmp_path):
    ident = index_biffage.create("Dossier").ident
    page = pdf("Compte 14328 de Mme Claire VERNOLLE")
    _copy, first = biff(tmp_path, page, ident)
    _copy, second = biff(tmp_path, page, ident, [("14328", "Compte joint"), ("Mme Claire VERNOLLE", "Mme Zora TILLEUL")])
    _copy, third = biff(tmp_path, pdf("Compte 77001 de M. Paul DURAND"), ident)
    assert "TILLEUL" in second and "100001" in first and "100001" not in third
    for text in (first, second):
        assert " ".join(through(text, ident)[0].split()) == "Compte 14328 de Mme Claire VERNOLLE"


def test_a_former_replacement_can_be_typed_for_its_own_value_only(tmp_path):
    ident = index_biffage.create("Dossier").ident
    page = pdf("Compte 14328 et compte 77001")
    biff(tmp_path, page, ident)
    biff(tmp_path, page, ident, [("14328", "Compte joint")])
    with pytest.raises(document.DocumentError) as error:
        biff(tmp_path, page, ident, [("77001", "100001")])
    assert error.value.code == "biffage_replacement_taken"
    assert "100001" in biff(tmp_path, page, ident, [("14328", "100001")])[1]
