"""Step 51, the engine: marks posed, moved, resized and deleted (points 1, 2 and 6), what an
applied mark leaves in the saved file (point 3), « Chercher et masquer » (points 4 to 8).

Every IBAN and social security number is built by ``fixtures.e51_pdfs`` from invented
digits, its key computed; a wrong key is made from it.
"""

from __future__ import annotations

import logging

import httpx
import numpy as np
import pymupdf
import pytest

from app.engine import document, ocr, scanedit, structure
from fixtures import e05_pdfs, e51_pdfs as F


def rev() -> int:
    return document.info()["revision"]


def open_case(name: str) -> None:
    document.open_bytes(F.CASES[name](), name=f"{name}.pdf", discard=True)


def refused(code: str, fn, *args):
    with pytest.raises(document.DocumentError) as err:
        fn(*args)
    assert err.value.code == code, (err.value.code, err.value.detail)
    return err.value


def word(n: int, text: str) -> pymupdf.Rect:
    with document.locked() as doc:
        return pymupdf.Rect(next(w for w in doc[n].get_text("words") if w[4] == text)[:4])


def near(a, b) -> bool:
    """Two rectangles, or two lists of them, the same to 0.01 point (a /Rect is stored rounded)."""
    if isinstance(a, list) and a and not isinstance(a[0], (int, float)):
        return len(a) == len(b) and all(near(x, y) for x, y in zip(a, b))
    return len(a) == len(b) == 4 and all(abs(x - y) < 0.01 for x, y in zip(a, b))


def redacts(n: int = 0) -> list[pymupdf.Rect]:
    with document.locked() as doc:
        return [pymupdf.Rect(a.rect) for a in doc[n].annots(types=[pymupdf.PDF_ANNOT_REDACT])]


def saved(tmp_path, name="out.pdf") -> pymupdf.Document:
    path = tmp_path / name
    document.save(str(path))
    return pymupdf.open(path)


def streams(doc: pymupdf.Document) -> bytes:
    out = b""
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref):
            out += doc.xref_stream(xref) or b""
        out += (doc.xref_object(xref) or "").encode("latin-1", "replace")
    return out


def pixels_under(doc: pymupdf.Document, zone: pymupdf.Rect) -> np.ndarray:
    """The pixels of the image of page 0 that lie under ``zone`` (one pixel inside its edges)."""
    page = doc[0]
    xref = page.get_images(full=True)[0][0]
    where = page.get_image_rects(xref)[0]
    pix = pymupdf.Pixmap(doc, xref)
    if pix.n - pix.alpha > 3 or pix.alpha:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    sx, sy = pix.width / where.width, pix.height / where.height
    part = zone & where
    x0, x1 = int((part.x0 - where.x0) * sx) + 1, int((part.x1 - where.x0) * sx) - 1
    y0, y1 = int((part.y0 - where.y0) * sy) + 1, int((part.y1 - where.y0) * sy) - 1
    return arr[y0:y1, x0:x1]


@pytest.fixture(autouse=True)
def closed():
    yield
    document.close()


# ---- points 1 and 2: the marks -------------------------------------------------------------

def test_a_mark_posed_moved_resized_deleted_each_one_step_of_the_history():
    open_case("text")
    target = word(0, F.SECRET)
    structure.add_marks([{"page": 0, "rects": [list(target)]}], rev())
    assert document.info()["undo_label"] == "Pose d'une zone à masquer"
    [mark] = structure.marks()["marks"]
    assert mark["page"] == 0 and mark["editable"] and near(mark["rect"], target)
    with document.locked() as doc:
        annot = next(doc[0].annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        assert annot.colors["fill"] == [0.0, 0.0, 0.0]  # black once applied
        assert F.SECRET in doc[0].get_text()  # nothing applied
    moved = target + (0, 40, 0, 40)
    structure.change_mark(0, mark["xref"], list(moved), rev(), "move")
    assert document.info()["undo_label"] == "Déplacement d'une zone à masquer"
    [mark] = structure.marks()["marks"]
    assert near(mark["rect"], moved)
    bigger = moved + (-5, -5, 5, 5)
    structure.change_mark(0, mark["xref"], list(bigger), rev(), "resize")
    assert document.info()["undo_label"] == "Redimensionnement d'une zone à masquer"
    [mark] = structure.marks()["marks"]
    structure.delete_mark(0, mark["xref"], rev())
    assert document.info()["undo_label"] == "Suppression d'une zone à masquer"
    assert redacts() == []
    document.undo()
    assert near(redacts(), [bigger])
    document.undo()
    assert near(redacts(), [moved])
    document.undo()
    assert near(redacts(), [target])
    document.undo()
    assert redacts() == []


def test_marks_on_a_turned_page_with_its_cropbox_moved_cover_the_word():
    open_case("turned")
    with document.locked() as doc:
        assert doc[0].rotation == 90 and doc[0].cropbox.x0 > 0
    target = word(0, F.SECRET)
    structure.add_marks([{"page": 0, "rects": [list(target)]}], rev())
    assert near(redacts(), [target])
    structure.apply_redactions(0, rev())
    with document.locked() as doc:
        text = doc[0].get_text()
    assert F.SECRET not in text and F.KEPT in text


def test_a_mark_on_a_scan_without_text():
    open_case("scan")
    zone = pymupdf.Rect(60, 220, 300, 260)
    structure.add_marks([{"page": 0, "rects": [list(zone)]}], rev())
    assert near(redacts(), [zone])


def test_refusals_change_nothing():
    open_case("text")
    target = list(word(0, F.SECRET))
    refused("structure_stale", structure.add_marks, [{"page": 0, "rects": [target]}], rev() - 1)
    refused("structure_no_such_page", structure.add_marks, [{"page": 3, "rects": [target]}], rev())
    for bad in ([0, 0, 0, 0], [1, 2, 3], [-500, -500, -400, -400], [0, 0, float("nan"), 3], "x", [0, 0, True, 4]):
        refused("structure_bad_zone", structure.add_marks, [{"page": 0, "rects": [bad]}], rev())
    refused("structure_bad_request", structure.add_marks, [], rev())
    refused("structure_bad_request", structure.add_marks, [{"page": 0, "rects": [target]}], rev(), "apply")
    refused("structure_no_such_mark", structure.delete_mark, 0, 99999, rev())
    refused("structure_no_such_mark", structure.change_mark, 0, 99999, target, rev())
    assert redacts() == [] and not document.info()["can_undo"]


def test_a_mark_of_several_zones_is_only_deleted():
    open_case("text")
    zones = [list(word(0, F.SECRET)), list(word(0, F.KEPT))]
    structure.add_marks([{"page": 0, "rects": zones}], rev(), "selection")
    assert document.info()["undo_label"] == "Marquage de la sélection"
    [mark] = structure.marks()["marks"]
    assert not mark["editable"] and near(mark["zones"], zones)
    refused("structure_mark_not_editable", structure.change_mark, 0, mark["xref"], zones[0], rev())
    structure.apply_redactions(0, rev())
    with document.locked() as doc:
        text = doc[0].get_text()
    assert F.SECRET not in text and F.KEPT not in text


def _red_under(page: pymupdf.Page, rect: pymupdf.Rect) -> int:
    """The red pixels (frame or cross of a Redact appearance) the page shows over ``rect``
    (unrotated page), the annotations drawn as any reader draws them."""
    zoom = 3
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), annots=True, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    shown = (rect * page.rotation_matrix) * zoom
    x0, y0, x1, y1 = (int(round(v)) for v in shown)
    part = arr[max(0, y0):y1, max(0, x0):x1].astype(int)
    return int(((part[..., 0] > 180) & (part[..., 1] < 90) & (part[..., 2] < 90)).sum())


@pytest.mark.parametrize("case", ("patterns", "turned"))
def test_a_mark_of_several_zones_shows_only_its_zones_in_the_file(case, tmp_path):
    """B02: the appearance of a mark of several zones is drawn zone by zone, never over the
    union: what any reader shows covered is what « Appliquer » erases."""
    open_case(case)
    if case == "patterns":
        n = 2
        [occ] = [o for o in structure.find(["iban"])["occurrences"] if o["page"] == n]
        zones = [pymupdf.Rect(r) for r in occ["rects"]]
        outside = [word(n, "Virement"), word(n, "mardi.")]
        inside = [word(n, "DE89"), word(n, "0130")]
    else:
        n = 0
        inside = [word(n, F.SECRET), word(n, F.KEPT)]
        zones = inside
        middle = (inside[0] | inside[1])
        outside = [pymupdf.Rect(middle.x0, inside[0].y1 + 20, middle.x1, inside[1].y0 - 20)]
    assert len(zones) == 2
    structure.add_marks([{"page": n, "rects": [list(z) for z in zones]}], rev(), "selection")
    out = saved(tmp_path)
    with document.locked() as doc:
        for page in (doc[n], out[n]):
            assert all(_red_under(page, r) > 0 for r in inside), "the zones show the mark"
            assert [_red_under(page, r) for r in outside] == [0] * len(outside), \
                "the page shows covered what « Appliquer » leaves"


def test_marks_of_the_selection_are_one_step():
    open_case("patterns")
    found = structure.find(["iban", "nir", "email", "phone"])
    items = [{"page": o["page"], "rects": o["rects"]} for o in found["occurrences"]]
    structure.add_marks(items, found["revision"], "selection")
    assert sum(len(redacts(n)) for n in range(3)) == len(items)
    document.undo()
    assert sum(len(redacts(n)) for n in range(3)) == 0
    assert not document.info()["can_undo"]


# ---- point 3: what an applied mark leaves in the file --------------------------------------

def test_text_image_and_note_under_an_applied_mark_are_not_in_the_saved_file(tmp_path):
    open_case("text")
    with document.locked() as doc:
        before = pixels_under(pymupdf.open("pdf", doc.tobytes()), F.ZONE).copy()
    assert before.std() > 5  # stripes of colour under the zone
    structure.add_marks([{"page": 0, "rects": [list(F.ZONE)]}], rev())
    structure.apply_redactions(None, rev())
    out = saved(tmp_path)
    page = out[0]
    assert F.SECRET not in page.get_text() and F.KEPT in page.get_text()
    raw = streams(out)
    assert F.SECRET.encode() not in raw and F.NOTE.encode() not in raw
    assert not any(F.NOTE in (a.info.get("content") or "") for a in page.annots())
    assert list(page.annots()) == []
    after = pixels_under(out, F.ZONE)
    assert after.std() == 0 and not np.array_equal(after, before)
    # the part of the image beside the zone is kept
    right = pixels_under(out, pymupdf.Rect(370, 205, 415, 275))
    assert right.std() > 5


def _scan_checks(out: pymupdf.Document, zone: pymupdf.Rect) -> None:
    page = out[0]
    assert F.SECRET not in page.get_text()
    assert "dossier" in page.get_text() and F.KEPT in page.get_text()
    raw = streams(out)
    assert F.SECRET.encode() not in raw
    assert pixels_under(out, zone).std() == 0


def test_a_scan_with_an_invisible_ocr_layer(tmp_path):
    open_case("scan_ocr")
    with document.locked() as doc:
        assert b"3 Tr" in doc[0].read_contents()  # the layer is drawn invisible
        assert scanedit.is_scanned(doc[0]) and F.SECRET in doc[0].get_text()
    zone = word(0, F.SECRET) + (-2, -2, 2, 2)
    structure.add_marks([{"page": 0, "rects": [list(zone)]}], rev())
    structure.apply_redactions(None, rev())
    _scan_checks(saved(tmp_path), zone)


def test_a_scan_made_editable_by_step_35(tmp_path, monkeypatch):
    monkeypatch.setenv(ocr.ENV, str(e05_pdfs.tessdata_dir()))
    open_case("scan_ocr")
    job = scanedit.convert(scope="all")
    assert job["state"] == "done", job
    with document.locked() as doc:
        assert not scanedit.is_scanned(doc[0])  # visible text now
        assert F.SECRET in doc[0].get_text()
    zone = word(0, F.SECRET) + (-2, -2, 2, 2)
    structure.add_marks([{"page": 0, "rects": [list(zone)]}], rev())
    structure.apply_redactions(None, rev())
    _scan_checks(saved(tmp_path), zone)


# ---- points 4 to 8: « Chercher et masquer » ------------------------------------------------

def test_keys_of_the_iban_and_of_the_social_security_number():
    assert structure.iban_valid(F.iban()) and not structure.iban_valid(F.bad_iban())
    assert structure.iban_valid(F.iban(*F.SPLIT_IBAN))
    assert structure.nir_valid(F.nir()) and not structure.nir_valid(F.bad_nir())
    assert structure.nir_valid(F.nir(F.CORSICA)) and not structure.nir_valid(F.bad_nir(F.CORSICA))
    # 2A reads 19, 2B reads 18: the same digits with the other department are wrong
    assert not structure.nir_valid(F.nir(F.CORSICA).replace("2B", "2A"))


def found_by_kind(found: dict) -> dict:
    out: dict = {}
    for o in found["occurrences"]:
        out.setdefault(o["kind"], []).append((o["page"], o["excerpt"]["match"], len(o["rects"])))
    return out


def test_find_every_pattern_page_by_page():
    open_case("patterns")
    found = structure.find(["iban", "nir", "email", "phone"], "dossier rouge")
    kinds = found_by_kind(found)
    assert kinds["iban"] == [(0, F.iban(), 1), (2, F.iban(*F.SPLIT_IBAN), 2)]
    assert kinds["nir"] == [(0, F.nir(), 1), (2, F.nir(F.CORSICA), 1)]
    assert kinds["email"] == [(0, F.MAIL, 1)]
    assert kinds["phone"] == [(0, F.PHONE, 1), (0, F.PHONE_INTL, 1)]  # none inside the IBAN of page 3
    assert kinds["text"] == [(2, "Dossier Rouge", 1), (2, "dossier rouge", 1)]
    assert found["unread"] == 1 and found["unread_pages"] == [1]
    assert [o["page"] for o in found["occurrences"]] == sorted(o["page"] for o in found["occurrences"])
    for o in found["occurrences"]:
        assert set(o["excerpt"]) == {"before", "match", "after"} and o["rects"]
    # a wrong key is never proposed
    texts = [o["excerpt"]["match"] for o in found["occurrences"]]
    assert F.bad_iban() not in texts and F.bad_nir() not in texts


def test_the_rectangles_of_an_occurrence_cover_its_words():
    open_case("patterns")
    found = structure.find(["iban"])
    split = next(o for o in found["occurrences"] if o["page"] == 2)
    with document.locked() as doc:
        words = [w for w in doc[2].get_text("words") if w[4] in F.iban(*F.SPLIT_IBAN).split()]
    rects = [pymupdf.Rect(r) for r in split["rects"]]
    for w in words:
        assert any(r.contains(pymupdf.Rect(w[:4])) for r in rects), w
    structure.add_marks([{"page": 2, "rects": split["rects"]}], found["revision"], "selection")
    structure.apply_redactions(2, rev())
    with document.locked() as doc:
        text = doc[2].get_text()
    assert all(part not in text for part in F.iban(*F.SPLIT_IBAN).split()[1:])
    assert "Virement vers" in text and "le mardi." in text


def test_only_the_patterns_asked():
    open_case("patterns")
    assert set(found_by_kind(structure.find(["email"]))) == {"email"}
    assert set(found_by_kind(structure.find([], "rangé"))) == {"text"}


def test_find_refusals_never_carry_the_text(caplog):
    caplog.set_level(logging.DEBUG)
    open_case("patterns")
    secret = "Mot-cle-tres-prive-" + "x" * 200
    err = refused("structure_find_text_too_long", structure.find, [], secret)
    assert "prive" not in err.detail
    refused("structure_nothing_to_find", structure.find, [], "   ")
    refused("structure_bad_request", structure.find, ["password"], None)
    refused("structure_bad_request", structure.find, "iban", None)
    structure.find(["iban", "nir", "email", "phone"], "dossier rouge")
    for value in ("prive", F.iban(), F.MAIL, F.nir(), "dossier rouge"):
        assert value not in caplog.text


@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, body=None, method="post"):
        headers = server.headers()
        if method == "get":
            return httpx.get(f"{server.url}{path}", headers=headers, timeout=60)
        return httpx.post(f"{server.url}{path}", json=body, headers=headers, timeout=60)

    return call


def test_api_of_the_marks_and_of_the_search(api, caplog):
    caplog.set_level(logging.DEBUG)
    open_case("patterns")
    r = api("/api/structure/find", {"kinds": ["iban", "email"], "text": "dossier rouge"})
    assert r.status_code == 200
    found = r.json()
    assert {o["kind"] for o in found["occurrences"]} == {"iban", "email", "text"}
    # the values travel in the body only: no route reads them from an address
    assert api("/api/structure/find?text=dossier", method="get").status_code in (404, 405)
    marks = [{"page": o["page"], "rects": o["rects"]} for o in found["occurrences"]]
    r = api("/api/structure/marks/add", {"marks": marks, "gesture": "selection", "revision": found["revision"]})
    assert r.status_code == 200
    listed = api("/api/structure/marks", method="get").json()
    assert len(listed["marks"]) == len(marks) and listed["revision"] == rev()
    m = next(x for x in listed["marks"] if x["editable"])
    r = api("/api/structure/marks/change", {"page": m["page"], "xref": m["xref"],
                                            "rect": [r + 2 for r in m["rect"]], "revision": rev()})
    assert r.status_code == 200
    r = api("/api/structure/marks/delete", {"page": m["page"], "xref": m["xref"], "revision": rev()})
    assert r.status_code == 200
    r = api("/api/structure/marks/delete", {"page": m["page"], "xref": m["xref"], "revision": 1})
    assert r.status_code == 409 and r.json()["error"] == "structure_stale"
    r = api("/api/structure/find", {"kinds": [], "text": "z" * 201})
    assert r.status_code == 400 and "zzz" not in r.text
    for value in (F.iban(), F.MAIL, "dossier rouge"):
        assert value not in caplog.text
