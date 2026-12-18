"""Step 27, B03: a text of several passages (key of version 2) whose ``win:`` font is no longer
on this PC stays editable, as in version 1.

Before the correction, the missing font of a passage was replaced by the default one before
the passages were merged: a passage then of the formatting of its neighbour was merged with it,
and the key was refused (``key_runs``), the whole text not editable. Here every passage is kept
as the key holds it, its missing font alone replaced, ``missing_font`` names it, and a
« Valider » afterwards writes the text with the default font (the passages then the same merged
as the creation merges them). A key with two neighbours of the same formatting as read stays
refused (point 6). The keys are forged with pymupdf in a copy of a saved file.
"""

from __future__ import annotations

import json

import pymupdf
import pytest

from app.engine import document, textlayer
from fixtures import e03_pdfs

STYLE = {"size": 14, "color": "#000000", "italic": False, "underline": False}
TEXTS = ["aa ", "bb ", "cc"]
DEFAULT_NAME = "Helvetica"


def _open(data: bytes) -> None:
    document.close()
    document.open_bytes(data, name="e27_b03.pdf")


def _objects():
    with document.locked() as doc:
        return textlayer.objects(doc, 0)


def _saved(tmp_path, name="out.pdf") -> bytes:
    target = tmp_path / name
    document.save(str(target))
    return target.read_bytes()


def _key_xref(doc: pymupdf.Document) -> int:
    (xref,), = [(x,) for x, _n, r, _b in doc[0].get_xobjects()
                if r == 0 and doc.xref_get_key(x, textlayer.KEY)[0] != "null"]
    return xref


def _base(tmp_path) -> tuple[bytes, dict]:
    """A saved text of three passages in helv, the middle one bold (a key of version 2)."""
    _open(e03_pdfs.pages_pdf())
    passages = [{"text": t, "font": "helv", "bold": i == 1, **STYLE} for i, t in enumerate(TEXTS)]
    textlayer.add({"page": 0, "x": 100, "y": 150, "text": "".join(TEXTS), "font": "helv",
                   "bold": False, **STYLE, "runs": passages})
    data = _saved(tmp_path)
    doc = pymupdf.open(stream=data, filetype="pdf")
    k = json.loads(doc.xref_get_key(_key_xref(doc), textlayer.KEY)[1])
    doc.close()
    assert k["v"] == 2 and len(k["runs"]) == 3, k
    return data, k


def _forge(data: bytes, k: dict, fonts: list, bolds: list) -> tuple[bytes, dict]:
    """The key ``k`` with the passages of ``fonts`` (id, name) and ``bolds``, written back."""
    runs = [{**p, "font": f, "font_name": n, "bold": b} for p, (f, n), b in zip(k["runs"], fonts, bolds)]
    key = {**k, "runs": runs, "font": runs[0]["font"], "font_name": runs[0]["font_name"],
           "bold": runs[0]["bold"]}
    doc = pymupdf.open(stream=data, filetype="pdf")
    doc.xref_set_key(_key_xref(doc), textlayer.KEY, pymupdf.get_pdf_str(json.dumps(key)))
    out = doc.tobytes()
    doc.close()
    return out, key


def _absent(n: int) -> tuple[str, str]:
    return f"win:police-absente-b03-{n}.ttf", f"Police Absente {n}"


HELV = ("helv", DEFAULT_NAME)

# each case: the fonts of the three passages and their bold; the missing ones, once replaced by
# helv, would be of the formatting of a neighbour except in "absent_not_merged"
CASES = {
    "two_absent_neighbours": ([_absent(1), _absent(2), HELV], [False, False, True]),
    "absent_between_two": ([HELV, _absent(1), HELV], [False, False, False]),
    "all_absent": ([_absent(1), _absent(2), _absent(3)], [False, False, False]),
    "absent_first_like_its_neighbour": ([_absent(1), HELV, HELV], [False, False, True]),
    "absent_not_merged": ([HELV, _absent(1), HELV], [False, True, False]),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_missing_font_in_a_key_of_passages_keeps_every_passage_editable(tmp_path, case):
    fonts, bolds = CASES[case]
    data, k = _base(tmp_path)
    forged, key = _forge(data, k, fonts, bolds)
    _open(forged)
    objs = _objects()
    assert len(objs) == 1 and objs[0]["editable"], objs
    o = objs[0]
    first_missing = next(n for f, n in fonts if f.startswith("win:"))
    assert o["missing_font"] == first_missing, o
    runs = o["settings"]["runs"]
    expected = [{"text": t, "font": "helv", "font_name": n, "size": 14.0, "color": "#000000",
                 "bold": b, "italic": False, "underline": False}
                for t, (_f, n), b in zip(TEXTS, fonts, bolds)]
    assert runs == expected, runs
    assert o["settings"]["text"] == "".join(TEXTS)
    assert (o["settings"]["font"], o["settings"]["font_name"]) == ("helv", fonts[0][1])
    # « Valider » of the case reopened: the passages it shows, written with the default font
    textlayer.edit({"page": 0, "id": key["id"], "runs": [dict(p) for p in runs]})
    after = _objects()
    assert len(after) == 1 and after[0]["editable"] and after[0]["missing_font"] is None, after
    merged = []
    for p in expected:
        p = {**p, "font_name": DEFAULT_NAME}
        if merged and all(merged[-1][f] == p[f] for f in ("font", "size", "color", "bold", "italic",
                                                           "underline")):
            merged[-1] = {**merged[-1], "text": merged[-1]["text"] + p["text"]}
        else:
            merged.append(p)
    assert after[0]["settings"]["runs"] == merged, after
    assert after[0]["settings"]["text"] == "".join(TEXTS)


def test_the_list_of_a_missing_font_reads_the_same_from_a_saved_file(tmp_path):
    data, k = _base(tmp_path)
    forged, _key = _forge(data, k, *CASES["absent_between_two"])
    _open(forged)
    first = _objects()
    _open(_saved(tmp_path, "again.pdf"))
    assert _objects() == first and first[0]["editable"], first


@pytest.mark.parametrize("fonts, bolds", [([_absent(1), _absent(1), HELV], [False, False, True]),
                                          ([_absent(1), HELV, HELV], [True, False, False])],
                         ids=["same_missing_font", "same_installed_font_beside_a_missing_one"])
def test_two_neighbours_of_the_same_formatting_as_read_stay_refused(tmp_path, fonts, bolds):
    """A key with two neighbouring passages of the same formatting was not written by the
    creation, a missing font or not (point 6)."""
    data, k = _base(tmp_path)
    forged, _key = _forge(data, k, fonts, bolds)
    _open(forged)
    objs = _objects()
    assert len(objs) == 1 and not objs[0]["editable"] and objs[0]["reason"] == "key_runs", objs
