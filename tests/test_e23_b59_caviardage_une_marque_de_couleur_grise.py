"""Step 23, B59: applying a redaction mark whose colour is grey (one component) or CMYK (four)
fails.

Defect: ``textedit._paint`` (lot M2 of step 23) unpacks the fill as three RGB components, while
``structure.apply_redactions`` passes ``annot.colors["fill"]``, which holds one, three or four
components as the /IC of the file says (Acrobat and other tools write grey and CMYK marks).
``ValueError: not enough values to unpack`` (grey) or ``too many values`` (CMYK) stopped the
redaction. Before the step, ``add_redact_annot(fill=...)`` accepted all three forms.

Expected: as on 4cc04cc, the zone is erased and painted with the colour of the mark, by the engine
(``textedit.erase``) and by ``POST /api/structure/redactions/apply`` (200, the secret gone).
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import document, textedit

ZONE = pymupdf.Rect(60, 55, 200, 80)
# /IC of the mark -> the RGB pixel its painted zone shows, as MuPDF renders the same fill given to
# add_redact_annot on 4cc04cc (CMYK goes through the ICC profile of MuPDF)
COLOURS = {
    "grey": ("[0.5]", (127, 127, 127)),
    "cmyk": ("[0 0 0 1]", (34, 31, 31)),
    "cmyk_cyan": ("[1 0 0 0]", (0, 173, 239)),
    # no colour space has two components: nothing is painted, as add_redact_annot did on 4cc04cc
    "two_components": ("[0.5 0.2]", (255, 255, 255)),
}


def _marked(ic: str) -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Secret word")
    annot = page.add_redact_annot(ZONE)
    doc.xref_set_key(annot.xref, "IC", ic)
    return pymupdf.open(stream=doc.tobytes())


def _pixel(page: pymupdf.Page) -> tuple:
    pix = page.get_pixmap(clip=pymupdf.Rect(120, 60, 121, 61), colorspace=pymupdf.csRGB)
    return tuple(pix.pixel(0, 0))


def _close(a: tuple, b: tuple) -> bool:
    return all(abs(x - y) <= 40 for x, y in zip(a, b))


@pytest.mark.parametrize("name", list(COLOURS))
def test_erase_paints_a_grey_or_cmyk_mark(name):
    ic, rgb = COLOURS[name]
    doc = _marked(ic)
    page = doc[0]
    annot = next(page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
    fill = annot.colors.get("fill")
    if not fill or len(fill) != len(ic.strip("[]").split()):
        raise RuntimeError(f"precondition: the mark reads fill {fill!r} for /IC {ic}")
    fill = tuple(fill)
    page.delete_annot(annot)

    textedit.erase(page, ZONE, fill=fill)

    assert "Secret" not in page.get_text()
    assert _close(_pixel(page), rgb), f"{name}: zone shows {_pixel(page)}, expected about {rgb}"


@pytest.mark.parametrize("name", list(COLOURS))
def test_route_applies_a_grey_or_cmyk_mark(make_server, tmp_path, name):
    ic, rgb = COLOURS[name]
    path = tmp_path / f"{name}.pdf"
    path.write_bytes(_marked(ic).tobytes())
    server = make_server()
    document.open_path(str(path), discard=True)

    r = httpx.post(f"{server.url}/api/structure/redactions/apply",
                   json={"page": None, "revision": document.info()["revision"]},
                   headers=server.headers(), timeout=60)

    assert r.status_code == 200, f"{name}: {r.status_code} {r.text[:160]}"
    with document.locked() as doc:
        page = doc[0]
        assert "Secret" not in page.get_text()
        assert _close(_pixel(page), rgb), f"{name}: zone shows {_pixel(page)}, expected about {rgb}"
