"""Step 34, defect: a new tab says « Sans document » (infobulle « Aucun document ouvert ») while its PDF
is being opened (recette 34, point 1: the tab shows the name of the file).

``openPath`` gives the new tab the name of the file it opens, but ``label`` shows the name only once
the document is open: until its engine has read the file, the tab of a PDF the user just chose reads
« Sans document », the same as an empty tab, for as long as the reading lasts (a large scan: seconds).

Expected: from the moment it is made, the tab of a PDF being opened names that file (or says that it
is loading), never « Sans document » nor « Aucun document ouvert ».
Skipped unless EDITOR_TEST_REAL_WINDOW=1.
"""

from __future__ import annotations

import os

import pytest

from test_e31_fermer_de_force import e31_window
from test_e34_onglets import _pdf, _wait_tabs

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")


class Precondition(Exception):
    pass


READ = """async (p) => {
  await Editor.tabs.openPath(p);
  const t = document.querySelector('#e34-bar [aria-selected=true]');
  return {label: t.getAttribute('aria-label'), title: t.title, text: t.textContent, tabs: Editor.tabs.list()};
}"""


def test_the_tab_of_a_pdf_being_opened_names_it(browser, tmp_path):
    a = _pdf(tmp_path / "premier.pdf", 2)
    big = _pdf(tmp_path / "rapport-annuel.pdf", 80, "rapport")
    with e31_window(a, tmp_path, browser.browser_type) as (_proc, page, _state):
        seen = page.evaluate(READ, str(big))
        new = [t for t in seen["tabs"] if t["active"]]
        if len(seen["tabs"]) != 2 or len(new) != 1 or new[0]["kind"] != "frame" or new[0]["open"]:
            raise Precondition(f"the new tab is not shown while its PDF is still being opened: {seen['tabs']}")
        _wait_tabs(page, 2)
        assert "Sans document" not in seen["label"] and seen["title"] != "Aucun document ouvert", (
            f"the tab of rapport-annuel.pdf, being opened, reads: {seen['label']!r} / {seen['title']!r}")
