"""Step 23, B19 (lead REPLACING of step 22): /api/blank is missing from the list REPLACING of overlay.js.

Defect: core.js knows the calls that replace the open document by another (REPLACES_DOC: open a
file, open a path, the blank page, « Images vers PDF »); overlay.js keeps its own list of them
(REPLACING), on which it forgets the history of the pages of the cases of « Texte » (undoPages,
redoPages) and closes every case of the old document. /api/blank is in the first list and not in
the second: after « Nouvelle page vierge », the history of the pages of the previous document stays
in overlay.js, kept for a document it no longer describes.

Expected (recette 23, point 11): the route of the blank page enters REPLACING. The test reads the
two lists in the scripts served by the application and asks the second to hold every route of the
first, so that a route added later to one list cannot be forgotten in the other.
"""

from __future__ import annotations

import re
import urllib.request


def routes_of(script: str, name: str) -> set[str]:
    found = re.search(r"const " + name + r" = new Set\(\[(.*?)\]\)", script, re.S)
    if not found:
        raise RuntimeError(f"precondition: the list {name} is not found in the script")
    return set(re.findall(r'"(/api/[^"]+)"', found.group(1)))


def served(server, name: str) -> str:
    with urllib.request.urlopen(f"{server.url}/static/{name}", timeout=10) as reply:
        return reply.read().decode("utf-8")


def test_every_call_that_replaces_the_document_is_in_replacing(server):
    replaces = routes_of(served(server, "core.js"), "REPLACES_DOC")
    replacing = routes_of(served(server, "overlay.js"), "REPLACING")
    if "/api/blank" not in replaces:
        raise RuntimeError(f"precondition: core.js does not list the blank page: {sorted(replaces)}")
    assert replaces <= replacing, f"missing from REPLACING of overlay.js: {sorted(replaces - replacing)}"
