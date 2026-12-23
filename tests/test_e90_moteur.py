"""Step 90, the engine and the routes: passages read clean, put under their title or their colour,
copied and written in three formats, and a hostile file that stays text and stays quick."""

from __future__ import annotations

import io
import re
import time

import pymupdf
import pytest

from app.engine import annoter, document, fiche, selection
from app.engine.document import DocumentError
from fixtures import e88_pdfs, e90_pdfs


def opened(data: bytes, name: str = "cours.pdf", **kwargs) -> None:
    document.open_bytes(data, name=name, discard=True, **kwargs)


def passages(**kwargs) -> list[dict]:
    found = fiche.read(**kwargs)
    assert found["complete"]
    return found["passages"]


def ids() -> list[str]:
    return [p["id"] for p in passages()]


def boxes(page: int, first: str, last: str) -> dict:
    words = selection.layer(page)["words"]
    texts = [w[5] for w in words]
    a = texts.index(first)
    return {"page": page, "boxes": [w[:5] for w in words[a:texts.index(last, a) + 1]]}


def refused(code: str, fn, *args, **kwargs) -> None:
    with pytest.raises(DocumentError) as e:
        fn(*args, **kwargs)
    assert e.value.code == code


# ---- recette 1 and 3: the passages, clean ----------------------------------------------------

def test_the_passages_of_another_software_with_their_page_and_meaning():
    opened(e90_pdfs.lesson())
    found = passages()
    assert [p["text"] for p in found] == [
        "Ventricule gauche envoie le sang dans l'aorte", "Systole est la contraction du muscle",
        "Valve mitrale est à gauche, peut-être la plus connue", "Plasma transporte les globules"]
    assert [p["where"] for p in found] == ["page 1, à retenir", "page 1, définition", "page 1, à revoir",
                                           "page 2, à retenir"]
    assert [p["comments"] for p in found] == [[], ["Voir le schéma"], [], []]


def test_a_mark_added_changed_removed_is_followed():
    opened(e90_pdfs.lesson(marked=False))
    assert passages() == []
    [made] = annoter.highlight([boxes(0, "ventricule", "gauche")], "green")
    assert [(p["id"], p["tone"], p["text"]) for p in passages()] == [(made, "green", "Ventricule gauche")]
    annoter.change(made, color="pink")
    assert passages()[0]["tone"] == "pink"
    annoter.remove([made])
    assert passages() == []


def test_the_names_of_the_settings():
    opened(e90_pdfs.lesson())
    found = passages(names={"yellow": "Examen", "green": "Définition", "pink": "À revoir"})
    assert found[0]["where"] == "page 1, Examen" and found[0]["tone_title"] == "Examen"
    assert found[1]["where"] == "page 1, définition"


def test_a_private_note_never_comes_out():
    opened(e90_pdfs.lesson(marked=False))
    parts = [boxes(0, "ventricule", "gauche")]
    annoter.highlight(parts)
    annoter.comment("le secret", parts=parts, password="motdepasse-e90")
    [p] = passages()
    assert p["comments"] == []
    made = fiche.compose("title", [p["id"]])
    said = fiche.to_text(made) + fiche.to_html(made) + fiche.to_markdown(made)
    assert "secret" not in said and "Note priv" not in said and "Commentaire" not in said


def test_the_comment_laid_on_a_highlight_and_the_note_set_on_it():
    opened(e90_pdfs.lesson(marked=False))
    parts = [boxes(0, "ventricule", "gauche")]
    annoter.highlight(parts, "yellow")
    annoter.comment("Un commentaire\nsur deux lignes", parts=parts)
    b = parts[0]["boxes"][0]
    annoter.comment("Une note", point={"page": 0, "x": b[0] + 2, "y": b[1] + 2})
    [p] = passages()
    assert p["tone"] == "yellow" and p["comments"][0] == "Un commentaire\nsur deux lignes"
    assert set(p["comments"]) <= {"Un commentaire\nsur deux lignes", "Une note"}


def test_two_columns_and_two_pages_are_one_passage():
    opened(e90_pdfs.two_columns_and_pages())
    found = passages()
    assert [p["text"] for p in found] == ["Commence en bas et continue en haut",
                                          "Qui finit la page par ces mots de la page suivante."]
    assert found[1]["where"] == "pages 1 et 2, à retenir"


def test_a_mark_of_the_editor_over_two_pages_is_one_passage():
    opened(e90_pdfs.lesson(marked=False))
    annoter.highlight([boxes(0, "être", "connue."), boxes(1, "Le", "plasma")], "yellow")
    [p] = passages()
    assert p["text"] == "Être la plus connue. Le sang le plasma" and p["where"].startswith("pages 1 et 2")


@pytest.mark.parametrize("lines,text", [
    (["un mot cou-", "pé ici"], "un mot coupé ici"),
    (["un mot cou\xad", "pé ici"], "un mot coupé ici"),
    (["peut-", "être"], "peut-être"),
    (["lui-", "même"], "lui-même"),
    (["y a-t-", "il"], "y a-t-il"),
    (["Jean-", "Paul"], "Jean-Paul"),
    (["COVID-", "19"], "COVID-19"),
    (["10-", "20 grammes"], "10-20 grammes"),
    (["le non-", "respect"], "le non-respect"),
    (["une contre-", "indication"], "une contre-indication"),
    (["se contre-", "dire"], "se contredire"),
    (["sous-", "jacent"], "sous-jacent"),
    (["sous-", "crire"], "souscrire"),
    (["un arc-en-", "ciel"], "un arc-en-ciel"),
    (["un chef-", "lieu"], "un chef-lieu"),
    (["des couvre-", "feux"], "des couvre-feux"),       # written in one piece elsewhere
    (["une par-", "tie"], "une partie"),
    (["deux  espaces \x07", "\u202eet  un"], "deux espaces et un"),
    (["la phase 2 -", "la suite"], "la phase 2 - la suite"),
])
def test_the_words_cut_at_the_end_of_a_line(lines, text):
    assert fiche.join_lines(lines, {"couvre-feux"}) == text


@pytest.mark.parametrize("text,tidy", [
    ("le cœur", "Le cœur"), ("• une puce ,", "Une puce"), (") la suite (", "La suite"), ("pH acide", "pH acide"),
    ("x = 2", "x = 2"), ("« le mot »", "« Le mot »"), ("à droite", "À droite"), ("12 os", "12 os"),
    ("ﬁn", "ﬁn"), ("l'aorte", "L'aorte"), ("", "")])
def test_the_first_letter_and_the_lost_punctuation(text, tidy):
    assert fiche._tidy(text) == tidy


@pytest.mark.parametrize("rotation,crop", [(90, True), (180, False), (270, True)])
def test_a_turned_page_reads_the_same(rotation, crop):
    opened(e88_pdfs.lesson_pdf(rotation=rotation, crop=crop))
    annoter.highlight([boxes(0, "ventricule", "gauche")])
    assert passages()[0]["text"] == "Ventricule gauche"


# ---- recette 2: under the titles -------------------------------------------------------------

def test_the_titles_told_by_their_size():
    opened(e90_pdfs.lesson())
    found = fiche.read()
    assert found["titles"] == "sizes"
    assert [p["section_title"] for p in found["passages"]] == ["Le rythme", "Le rythme", "Les valves", "Le sang"]


def test_the_bookmarks_come_first():
    opened(e90_pdfs.lesson(bookmarks=True))
    found = fiche.read()
    assert found["titles"] == "bookmarks"
    assert [p["section_title"] for p in found["passages"]] == ["Le rythme", "Le rythme", "Les valves", "Annexe"]


def test_without_a_title_by_page():
    opened(e88_pdfs.foreign_pdf())
    data = pymupdf.open()
    for n in range(2):
        page = data.new_page()
        page.insert_text((50, 200), f"Une phrase tout en bas numero {n}", fontsize=11)
        e90_pdfs.mark(page, "phrase tout")
    opened(data.tobytes())
    found = fiche.read()
    assert found["titles"] is None
    assert [p["section_title"] for p in found["passages"]] == ["Page 1", "Page 2"]


def test_a_passage_before_the_first_title():
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 100), "Un avant-propos en petites lettres", fontsize=11)
    page.insert_text((50, 200), "Chapitre premier", fontsize=22)
    page.insert_text((50, 240), "Le texte du chapitre, plus long que tout le reste.", fontsize=11)
    e90_pdfs.mark(page, "petites lettres")
    e90_pdfs.mark(page, "texte du chapitre")
    opened(doc.tobytes())
    assert [p["section_title"] for p in passages()] == [fiche.BEFORE, "Chapitre premier"]


# ---- recette 4 to 6: the order asked, the copy, the files --------------------------------------

def test_the_sheet_follows_the_order_and_what_is_set_aside():
    opened(e90_pdfs.lesson())
    a, b, c, d = ids()
    made = fiche.compose("title", [d, b, a])
    assert [(t, [p["id"] for p in ps]) for t, ps in made.groups] == [("Le rythme", [b, a]), ("Le sang", [d])]
    made = fiche.compose("color", [c, d, a, b])
    assert [(t, [p["id"] for p in ps]) for t, ps in made.groups] == [
        ("À retenir", [d, a]), ("Définition", [b]), ("À revoir", [c])]


def test_the_text_and_its_formatted_version():
    opened(e90_pdfs.lesson())
    made = fiche.compose("title", ids()[:2])
    assert fiche.to_text(made) == (
        "Fiche de révision\u00a0: cours\n\nLe rythme\n"
        "• Ventricule gauche envoie le sang dans l'aorte (page 1, à retenir)\n"
        "• Systole est la contraction du muscle (page 1, définition)\n  Commentaire\u00a0: Voir le schéma\n")
    assert fiche.to_html(made).startswith("<h1>Fiche de révision\u00a0: cours</h1><h2>Le rythme</h2><ul><li>")


@pytest.mark.parametrize("fmt", ["md", "docx", "pdf"])
def test_the_three_files(tmp_path, fmt):
    opened(e90_pdfs.lesson())
    target = tmp_path / f"fiche.{fmt}"
    before = document.info()["revision"]
    done = fiche.export(str(target), fmt, "title", ids())
    assert done["path"] == str(target) and done["passages"] == 4 and document.info()["revision"] == before
    if fmt == "md":
        text = target.read_text(encoding="utf-8")
        assert text.startswith("# Fiche de révision\u00a0: cours\n\n## Le rythme\n\n- Ventricule gauche")
    elif fmt == "docx":
        from docx import Document
        lines = [(p.style.name, p.text) for p in Document(str(target)).paragraphs]
        assert lines[:2] == [("Heading 1", "Fiche de révision\u00a0: cours"), ("Heading 2", "Le rythme")]
        assert lines[3][0] == "List Bullet" and "Voir le schéma" in lines[3][1]
        text = "\n".join(t for _s, t in lines)
    else:
        with pymupdf.open(target) as doc:
            text = " ".join(" ".join(page.get_text() for page in doc).split())
    assert "peut-être la plus connue" in text and "page 2, à retenir" in text and "Les valves" in text
    refused("file_exists", fiche.export, str(target), fmt, "title", ids())
    fiche.export(str(target), fmt, "color", ids()[:1], overwrite=True)
    assert list(tmp_path.iterdir()) == [target]


def test_a_word_longer_than_the_line_is_whole_in_the_pdf():
    word = "x" * 3000
    made = fiche.Sheet("Fiche", [("Titre " + word[:200], [{"text": word, "where": "page 1", "comments": [word]}])])
    with pymupdf.open("pdf", fiche.to_pdf(made)) as doc:
        words = [w for page in doc for w in page.get_text("words")]
        assert sum(w[4].count("x") for w in words) == 6200
        assert max(w[2] for w in words) <= doc[0].rect.width - 40
        assert len(doc.tobytes()) < 200_000


def test_the_refusals(tmp_path):
    opened(e90_pdfs.lesson())
    known = ids()
    target = str(tmp_path / "x.md")
    refused("invalid_input", fiche.export, target, "exe", "title", known)
    refused("invalid_input", fiche.compose, "size", known)
    refused("invalid_input", fiche.compose, "title", [known[0], known[0]])
    refused("fiche_empty", fiche.compose, "title", [])
    refused("stale_revision", fiche.compose, "title", ["nobody"])
    refused("stale_revision", fiche.read, 10_000)
    assert not list(tmp_path.iterdir())


def test_a_protected_document_asks_before_its_text_goes_out(tmp_path):
    doc = pymupdf.open("pdf", e90_pdfs.lesson())
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="proprietaire", user_pw="",
                       permissions=pymupdf.PDF_PERM_PRINT)
    opened(data)
    refused("would_remove_protection", fiche.export, str(tmp_path / "x.pdf"), "pdf", "title", ids())


# ---- hostile files ----------------------------------------------------------------------------

def test_a_text_of_the_document_is_never_markup(tmp_path):
    opened(e90_pdfs.hostile(), name="<i>nom.pdf")
    made = fiche.compose("title", ids())
    page = fiche.to_html(made)
    assert re.findall(r"<(\w+)", page) and set(re.findall(r"</?(\w+)", page)) <= {
        "h1", "h2", "ul", "li", "small", "br", "i"}
    assert "&lt;img src=x onerror=alert(1)&gt;" in page and "&lt;i&gt;nom" in page
    text = fiche.to_markdown(made)
    assert not re.search(r"(?<!\\)[<>`]", text)
    assert "\\[lien\\](http" in text and "\\*gras\\*" in text and "- 1\\. Une ligne" in text
    assert "\\# titre" in text and "\\- puce" in text
    fiche.export(str(tmp_path / "x.pdf"), "pdf", "title", ids())
    with pymupdf.open(tmp_path / "x.pdf") as doc:
        assert "<script>alert(2)</script>" in " ".join(doc[0].get_text().split())
        assert not doc[0].get_links()


def test_thousands_of_marks_stay_bounded():
    opened(e90_pdfs.many())
    started = time.monotonic()
    calls, found = 0, {"complete": False}
    while not found["complete"]:
        t = time.monotonic()
        found = fiche.read()
        # the first call pays for the list of the annotations (step 88), the next ones do not
        assert time.monotonic() - t < (40 if calls == 0 else 8)
        calls += 1
        assert calls < 20
    assert 0 < len(found["passages"]) <= annoter.MAX_ITEMS
    assert time.monotonic() - started < 90
    again = time.monotonic()
    fiche.read()
    assert time.monotonic() - again < 6


def test_a_scan_says_it_has_no_text():
    opened(e90_pdfs.scan())
    found = fiche.read()
    assert found["textless"] is True and found["passages"] == []
    # a mark on an empty place, or on a picture, of a document that has a text elsewhere
    data = pymupdf.open("pdf", e90_pdfs.scan(marked=True))
    data.set_toc([[1, "Signet", 1]])
    opened(data.tobytes())
    assert fiche.read()["textless"] is True
    data.new_page().insert_text((50, 50), "du texte")
    opened(data.tobytes())
    assert fiche.read()["textless"] is False
    opened(e90_pdfs.scan(marked=True))
    found = fiche.read()
    assert found["textless"] is True and [p["text"] for p in found["passages"]] == [""]
    assert fiche.NO_TEXT in fiche.to_text(fiche.compose("title", ids()))


# ---- the routes ---------------------------------------------------------------------------------

def test_the_routes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.server import create_app
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "preferences.json"))
    client = TestClient(create_app(token="t90", port=8090), base_url="http://127.0.0.1:8090",
                        headers={"X-Editor-Token": "t90"})
    opened(e90_pdfs.lesson())
    found = client.get("/api/fiche").json()
    order = [p["id"] for p in found["passages"]]
    assert len(order) == 4
    body = {"by": "color", "order": order[:1], "revision": found["revision"]}
    copied = client.post("/api/fiche/copy", json=body).json()
    assert "À retenir" in copied["text"] and "<h2>À retenir</h2>" in copied["html"]
    target = tmp_path / "f.docx"
    done = client.post("/api/fiche/export", json={**body, "path": str(target), "format": "docx"})
    assert done.status_code == 200 and pymupdf.open(stream=io.BytesIO(target.read_bytes()), filetype="docx")
    assert client.post("/api/fiche/copy", json=[1]).status_code == 400
    assert client.get("/api/fiche", params={"rev": 9999}).status_code == 409
