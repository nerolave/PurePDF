"""Step 38, B04: a link to a named destination of another PDF opens it at its page 1.

Defect (pass t1): for a GoToR action, ``app.engine.liens._remote_page`` read only an explicit
destination whose first item is a page number; a named destination (``/D (chapitre)``, the form
LaTeX and Word write for a link to another document) gave ``page: None``, and liens.js opened the
other PDF at its first page.

Expected (recipe point 4, « à la page visée »): once the other PDF is open, its named destination
is resolved in that PDF (``GET /api/liens/nom``) and the view goes there as for an internal link
(page, position, zoom); a name the other PDF does not know leaves its page 1 and says so.
"""

from __future__ import annotations

import pymupdf
import pytest
from playwright.sync_api import expect

from app.engine import document, liens

VIEW = """() => {
  const v = document.getElementById('viewer'), s = getComputedStyle(v), i = Editor.state.page;
  const slot = v.querySelector('.page-slot[data-page="' + i + '"]'), z = Editor.state.zoom;
  return { page: i, y: (v.scrollTop + parseFloat(s.paddingTop) - slot.offsetTop) / z,
           bottom: v.scrollTop + v.clientHeight >= v.scrollHeight - 1 };
}"""

# the links of source.pdf, by their place in its /Annots: the name they give in autre.pdf
LINKS = ["chapitre", "section", "absent"]


def _files(folder):
    other = pymupdf.open()
    for i in range(4):
        p = other.new_page(width=400, height=600)
        p.insert_text((60, 300), f"Autre {i + 1}", fontsize=28)
    leaf = other.get_new_xref()
    # « chapitre »: page 3, the whole page; « section »: page 4, its point 250 from the top
    other.update_object(leaf, "<< /Names [(chapitre) [%d 0 R /Fit] (section) [%d 0 R /XYZ 0 350 null]] >>"
                        % (other[2].xref, other[3].xref))
    other.xref_set_key(other.pdf_catalog(), "Names", f"<< /Dests {leaf} 0 R >>")
    other.save(folder / "autre.pdf")
    other.close()
    doc = pymupdf.open()
    doc.new_page(width=400, height=600)
    refs = []
    for k, name in enumerate(LINKS):
        x = doc.get_new_xref()
        y = 450 - k * 150
        doc.update_object(x, f"<< /Type /Annot /Subtype /Link /Rect [50 {y} 350 {y + 100}] /Border [0 0 0] "
                             f"/A << /S /GoToR /F (autre.pdf) /D ({name}) >> >>")
        refs.append(f"{x} 0 R")
    doc.xref_set_key(doc[0].xref, "Annots", "[" + " ".join(refs) + "]")
    doc.save(folder / "source.pdf")
    doc.close()
    return folder / "source.pdf", folder / "autre.pdf"


def _follow(page, ui, source, name):
    page.evaluate("p => Editor._openPath(p)", str(source))
    ui.wait_open(page, "source.pdf", 1)
    zone = page.locator(f'.page-slot[data-page="0"] .e38-zone[data-id="{LINKS.index(name)}"]')
    expect(zone).to_have_count(1)
    box = zone.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.click(x, y)
    ui.wait_open(page, "autre.pdf", 4)
    page.wait_for_timeout(800)
    assert document.info()["name"] == "autre.pdf"
    return page.evaluate(VIEW)


@pytest.mark.parametrize("name, want_page, want_y", [("chapitre", 2, 0.0), ("section", 3, 250.0)])
def test_a_link_to_a_named_destination_of_another_pdf_opens_it_at_that_place(page, ui, tmp_path, name, want_page, want_y):
    source, other = _files(tmp_path)
    # precondition, read apart: MuPDF resolves the names of autre.pdf to its pages 3 and 4
    with pymupdf.open(other) as d:
        names = d.resolve_names()
        assert names["chapitre"]["page"] == 2 and names["section"]["page"] == 3
    v = _follow(page, ui, source, name)
    assert v["page"] == want_page, f"autre.pdf is shown at page {v['page'] + 1}, « {name} » is on page {want_page + 1}"
    assert abs(v["y"] - want_y) < 1.5 or v["bottom"], v
    # the place is the one an internal link of autre.pdf to that name would give
    target = liens.named_destination(name, document.info()["revision"])["target"]
    assert target["kind"] == "page" and target["page"] == want_page
    expect(page.locator("#messages .message.error")).to_have_count(0)


def test_a_name_the_other_pdf_does_not_know_leaves_its_page_1_and_says_so(page, ui, tmp_path):
    source, _other = _files(tmp_path)
    v = _follow(page, ui, source, "absent")
    assert v["page"] == 0
    expect(page.locator("#messages .message.error").last).to_contain_text(
        "La destination « absent » est introuvable dans « autre.pdf »")
