"""Step 02, point 5 (security pass of the closing): the open document itself is never the target.

Defect: ``check_target`` compares the target with the file of the open document through
``os.path.realpath``, which keeps a ``\\\\?\\`` prefix and an administrative share
``\\\\localhost\\C$\\...`` as they are. A target spelled that way is not seen as the document's
own file: it is only "an existing file", and once the overwrite is confirmed (or sent by the
window, which sends ``overwrite`` true at once) the extract replaces the open document's file
with the extracted pages; every other page of the file is lost.

Expected: refused with the message "celui du document ouvert", the file intact byte for byte.
"""

from __future__ import annotations

import pytest
from playwright.sync_api import expect

from fixtures import e02_pdfs as f


def _save_to_new_pdf(page):
    """Step 08: the extract is "Sauvegarder dans un nouveau PDF" of the menu of a selected thumbnail."""
    first = page.evaluate("Math.min(...Editor.state.selection)")
    f.thumb(page, first + 1).click(button="right")
    page.get_by_role("menuitem", name="Enregistrer dans un nouveau PDF", exact=True).click()


def _spelling(path: str, kind: str) -> str:
    if kind == "prefixe_long":
        return "\\\\?\\" + path
    return "\\\\localhost\\" + path[0] + "$" + path[2:]


@pytest.mark.parametrize("kind", ["prefixe_long", "partage_admin"])
def test_extract_never_replaces_the_open_document_whatever_its_spelling(page, tmp_path, kind):
    src = tmp_path / "doc.pdf"
    src.write_bytes(f.words_pdf())
    original = src.read_bytes()
    page.evaluate("(p) => Editor._openPath(p)", str(src))
    expect(page.locator("#doc-name")).to_have_text("doc.pdf")

    # Precondition, read apart: the plain spelling is refused as the document's own file.
    _save_to_new_pdf(page)
    f.answer_path(page, src)
    f.wait_message(page, "error", "celui du document ouvert")
    assert src.read_bytes() == original

    page.evaluate("document.getElementById('messages').replaceChildren()")
    dialogs = []
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept()))
    _save_to_new_pdf(page)
    f.answer_path(page, _spelling(str(src), kind))
    outcome = page.locator(".message.success, .message.error").first
    expect(outcome).to_be_visible()
    shown = outcome.text_content()
    assert src.read_bytes() == original, (
        f"the open document's file was replaced by the extract: it now holds {f.read_back(src)[0]}; "
        f"page said {shown!r} after the dialogs {dialogs}")
    assert "celui du document ouvert" in shown
