"""Step 25, B69 (02/B18): PDF to Word and PDF to images of a PDF whose copy is forbidden
write its content without any question.

Defect: a PDF whose restrictions forbid copying (permissions without PDF_PERM_COPY), opened
without its owner password, was converted at once: the .docx (or the PNG files) carried its
text in clear, without the restriction, and nobody was asked.

Expected (rule 4 of recipe 25): « PDF vers Word » and « PDF vers images » ask the same
question as the extract (``would_remove_protection``, then ``confirm_unprotect``) before
writing anything; refused, nothing is written. No question when the copy is allowed or when
the owner password opened the document.
"""

from __future__ import annotations

import httpx
import pytest

from app.engine import convert, document
from app.engine.document import DocumentError
from fixtures import e02_pdfs as e02
from fixtures import e25_m3_pdfs as f

CONVERSIONS = {
    "word": (lambda path, **kw: convert.pdf_to_word(path, **kw), "out.docx"),
    "images": (lambda path, **kw: convert.pdf_to_images(None, path, dpi=72, **kw), "out.png"),
}


def _written(folder):
    return sorted(p.name for p in folder.iterdir())


def _open(case):
    if case == "restricted":
        document.open_bytes(f.restricted(f.NO_COPY), name="r.pdf")
    elif case == "user":
        document.open_bytes(f.user_protected(f.NO_COPY), name="u.pdf", password=f.USER_PASSWORD)
    else:
        raise RuntimeError(case)


@pytest.mark.parametrize("case", ["restricted", "user"])
@pytest.mark.parametrize("kind", sorted(CONVERSIONS))
def test_a_copy_forbidden_pdf_is_asked_first_and_nothing_written(tmp_path, case, kind):
    run, name = CONVERSIONS[kind]
    _open(case)
    with pytest.raises(DocumentError) as err:
        run(str(tmp_path / name))
    assert err.value.code == "would_remove_protection"
    assert err.value.status == 409
    assert _written(tmp_path) == []
    run(str(tmp_path / name), confirm_unprotect=True)
    assert _written(tmp_path), "nothing written once the question is accepted"


@pytest.mark.parametrize("kind", sorted(CONVERSIONS))
@pytest.mark.parametrize("case", ["copy_allowed", "owner", "plain"])
def test_no_question_when_nothing_forbids_the_copy(tmp_path, case, kind):
    run, name = CONVERSIONS[kind]
    if case == "copy_allowed":
        document.open_bytes(f.restricted(f.COPY), name="c.pdf")
    elif case == "owner":
        document.open_bytes(f.user_protected(f.NO_COPY), name="o.pdf", password=f.OWNER_PASSWORD)
    else:
        document.open_bytes(f.words_pdf(), name="p.pdf")
    run(str(tmp_path / name))
    assert _written(tmp_path)


@pytest.mark.parametrize("route,name", [("/api/convert/pdf-to-word", "out.docx"),
                                        ("/api/convert/pdf-to-images", "out.png")])
def test_the_routes_take_the_answer(make_server, tmp_path, route, name):
    server = make_server()
    document.open_bytes(f.restricted(f.NO_COPY), name="r.pdf")
    body = {"path": str(tmp_path / name), "all": True, "dpi": 72}
    reply = httpx.post(server.url + route, headers=server.headers(), json=body, timeout=120)
    assert reply.status_code == 409 and reply.json()["error"] == "would_remove_protection"
    assert _written(tmp_path) == []
    reply = httpx.post(server.url + route, headers=server.headers(),
                       json={**body, "confirm_unprotect": True}, timeout=120)
    assert reply.status_code == 200, reply.text
    assert _written(tmp_path)


@pytest.mark.parametrize("accept", [False, True])
@pytest.mark.parametrize("command,name,done", [
    ("PDF vers Word", "out.docx", "Document Word écrit"),
    ("PDF vers images", "out.png", "fichier"),
])
def test_the_page_asks_before_writing(page, tmp_path, ui, accept, command, name, done):
    e02.open_doc(page, f.restricted(f.NO_COPY), "restreint.pdf")
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept() if accept else d.dismiss()))
    ui.command(page, command).click()
    if command == "PDF vers Word": page.locator("#pages-word-dialog button[value=ok]").click()  # step 53: confirm the scope window
    if command == "PDF vers images":
        page.get_by_role("dialog", name="PDF vers images").get_by_role(
            "button", name="Choisir le fichier").click()
    e02.answer_path(page, tmp_path / name)
    if accept:
        e02.wait_message(page, "success", done)
        assert _written(tmp_path)
    else:
        e02.wait_message(page, "info", "Opération annulée")
        assert _written(tmp_path) == []
    assert len(dialogs) == 1, dialogs
    assert "copie" in dialogs[0] and "restrictions" in dialogs[0], dialogs
