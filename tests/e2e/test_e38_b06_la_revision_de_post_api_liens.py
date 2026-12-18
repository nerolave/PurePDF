"""Step 38, B06: the revision of POST /api/liens/ouvrir is optional, and the page sends the wrong one.

Defect (security pass t1, probe s7_ecrit.py): ``app.engine.liens.open_uri`` skipped the check of
the revision when the body had none, and liens.js sent the revision of the moment « Ouvrir » is
clicked (``Editor.state.doc.revision``), not that of the reading of the link whose address the
question showed. A document changed while the question was open (another tool, an undo) then
opened whatever address the link at that place held in the new state, never shown to the user.

Category: what opens must be what was shown. Expected: the route requires the revision (a body
without one is refused, nothing opened); the page sends the revision of the reading of the link
or the bookmark whose address it showed; a document changed between the question and « Ouvrir »
opens nothing and says so.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, liens

ADDRESS = "https://exemple.org/montree"


def _pdf(path):
    doc = pymupdf.open()
    doc.new_page(width=400, height=600)
    doc.new_page(width=400, height=600)
    x = doc.get_new_xref()
    doc.update_object(x, "<< /Type /Annot /Subtype /Link /Rect [50 400 350 500] /Border [0 0 0] "
                         f"/A << /S /URI /URI ({ADDRESS}) >> >>")
    doc.xref_set_key(doc[0].xref, "Annots", f"[{x} 0 R]")
    toc_item = doc.get_new_xref()
    root = doc.get_new_xref()
    doc.update_object(toc_item, f"<< /Title (Site) /Parent {root} 0 R /A << /S /URI /URI ({ADDRESS}) >> >>")
    doc.update_object(root, f"<< /Type /Outlines /First {toc_item} 0 R /Last {toc_item} 0 R /Count 1 >>")
    doc.xref_set_key(doc.pdf_catalog(), "Outlines", f"{root} 0 R")
    doc.save(path)
    doc.close()


@pytest.fixture
def opened(monkeypatch):
    calls = []
    monkeypatch.setattr(liens, "_open_external", calls.append)
    return calls


def _open(page, ui, tmp_path):
    path = tmp_path / "montree.pdf"
    _pdf(path)
    page.evaluate("p => Editor._openPath(p)", str(path))
    ui.wait_open(page, "montree.pdf", 2)
    # step 67: a PDF opens on « Pages », the user chooses « Signets »
    page.get_by_role("tablist", name="Volet de navigation").get_by_role("tab", name="Signets", exact=True).click()


def test_the_route_requires_the_revision(page, ui, tmp_path, opened):
    _open(page, ui, tmp_path)
    for body in ({"page": 0, "link": 0}, {"bookmark": 0}, {"page": 0, "link": 0, "revision": None},
                 {"page": 0, "link": 0, "revision": "1"}):
        code = page.evaluate("""async (body) => {
          try { await Editor.api('/api/liens/ouvrir', { json: body, quiet: true }); return 'opened'; }
          catch (e) { return e.code; }
        }""", body)
        assert code == "liens_bad_request", (body, code)
    assert opened == []
    # with the revision of the document, it opens
    rev = document.info()["revision"]
    assert liens.open_uri({"page": 0, "link": 0}, rev) == {"opened": ADDRESS}


def _change_while_asked(page):
    """Another change of the document while the question is open, the page told of it."""
    document.apply("turn", lambda doc: doc[1].set_rotation(90))
    page.evaluate("() => Editor.refresh()")
    page.wait_for_function("r => Editor.state.doc.revision === r", arg=document.info()["revision"])


def test_a_document_changed_under_the_question_of_a_link_opens_nothing(page, ui, tmp_path, opened):
    _open(page, ui, tmp_path)
    zone = page.locator('.page-slot[data-page="0"] .e38-zone[data-id="0"]')
    expect(zone).to_have_count(1)
    box = zone.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.click(x, y)
    dialog = page.get_by_role("dialog", name="Ouvrir cette adresse\u00a0?")
    expect(dialog).to_be_visible()
    _change_while_asked(page)
    dialog.get_by_role("button", name="Ouvrir").click()
    expect(page.locator("#messages .message.error").last).to_contain_text("Le document a changé")
    assert opened == []


def test_a_document_changed_under_the_question_of_a_bookmark_opens_nothing(page, ui, tmp_path, opened):
    _open(page, ui, tmp_path)
    item = page.get_by_role("tree", name="Signets").get_by_role("treeitem", name="Site")
    expect(item).to_be_visible()
    item.locator(".e38-go").click()
    dialog = page.get_by_role("dialog", name="Ouvrir cette adresse\u00a0?")
    expect(dialog).to_be_visible()
    _change_while_asked(page)
    dialog.get_by_role("button", name="Ouvrir").click()
    expect(page.locator("#messages .message.error").last).to_contain_text("Le document a changé")
    assert opened == []
