"""Step 25, B64 (11/B03): flat group of which one sibling is read only: writing on the
writable sibling unchooses the read only one.

Defect: two flat radios /T(G), the first /Ff 49153 (read only) and chosen, the
second writable. set_field false on the second wrote /V /Off /AS /Off on the
first; true wrote /V /g2 and /AS /Off on it. ``check_field`` of
``app/engine/overlay.py`` read the read only flag on the widget written only.

Expected: the read only sibling does not change, whether the write is refused
(``field_readonly``) or makes no change.
"""

from __future__ import annotations

import pytest

from app.engine import document
from app.engine.document import DocumentError
from fixtures import e25_m2_pdfs as pdfs


@pytest.mark.parametrize("value", [False, True])
def test_the_read_only_sibling_keeps_its_choice(tmp_path, value):
    document.open_bytes(pdfs.flat_radios("G", [("g1", True, 49153), ("g2", False, 49152)]),
                        name="g.pdf", discard=True)
    first, second = pdfs.fields()
    assert (first["readonly"], first["value"], second["readonly"]) == (True, True, False)  # precondition
    try:
        pdfs.write_field(0, second["xref"], value)
    except DocumentError as err:
        assert err.code == "field_readonly"
    out = pdfs.saved(tmp_path)
    assert (out.xref_get_key(first["xref"], "V")[1], out.xref_get_key(first["xref"], "AS")[1]) == ("/g1", "/g1")
