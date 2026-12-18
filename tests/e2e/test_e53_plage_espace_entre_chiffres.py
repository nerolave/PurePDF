"""Step 53, security pass of round 2: a range « 1 5 » prints page 15, without any message.

Defect: ``pages.parse_range`` removes every space of an item before reading it
(``re.sub(r"\\s+", "", raw)``), so « 1 5 » (two pages typed without their comma) is read as
page 15 (and « 2 3-4 0 » as the pages 23 to 40). The window « Imprimer » then prepares and
prints page 15, which nobody asked. Expected (recipe, point 2):
a range badly written is refused with a message that says what to correct, before any
preparation; the same reading serves « PDF vers Word » and « Numéros et tampons », where the
stamp would go on page 15.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e53_pdfs as g

COUNTER = """() => {
  window.__prints = [];
  window.print = () => {
    const v = document.getElementById('print-view');
    const imgs = v ? [...v.querySelectorAll('img')] : [];
    window.__prints.push(imgs.map((i) => i.getAttribute('src')));
  };
}"""


def _open(page, data, name):
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": name, "mimeType": "application/pdf", "buffer": data}])
    expect(page.locator("#doc-name")).to_have_text(name)


def test_two_page_numbers_without_their_comma_are_refused_not_read_as_one(page):
    page.evaluate(COUNTER)
    _open(page, g.long_pdf(20), "vingt.pdf")
    asked = []
    page.on("request", lambda r: asked.append(r.url) if "/api/document/page/" in r.url and "zoom=2.8" in r.url else None)
    page.keyboard.press("Control+p")
    dialog = page.locator("#print-scope-dialog")
    expect(dialog).to_be_visible()
    field = dialog.get_by_label("Plage de pages")
    error = dialog.get_by_role("alert")
    # precondition: a range badly written is refused here, with its message, before any image
    field.fill("1;5")
    dialog.get_by_role("button", name="Imprimer", exact=True).click()
    expect(error).to_contain_text("n'est pas lisible")
    expect(dialog).to_be_visible()

    field.fill("1 5")
    dialog.get_by_role("button", name="Imprimer", exact=True).click()
    page.wait_for_timeout(1500)
    prints = page.evaluate("window.__prints")
    printed = [int(s.split("/api/document/page/")[1].split(".png")[0]) + 1 for p in prints for s in p]
    assert prints == [] and asked == [], f"« 1 5 » printed the pages {printed}, asked {len(asked)} images"
    expect(dialog).to_be_visible()
    expect(error).to_be_visible()
