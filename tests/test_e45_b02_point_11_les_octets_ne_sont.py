"""Defect B02 of step 45: point 11 (a text without strike nor highlight is written exactly as before
the step) was never compared with the bytes written before the step: the test compared two outputs of
the new code with each other.

Expected: for each reference case without strike nor highlight (outil Texte in versions 1 and 2 of its
key, the insert route, « Modifier la ligne » and « Modifier le paragraphe »), the page content, the
content of every form drawn by the page and every key ``EditeurPDFTexte`` give the sha256 written below,
computed once on commit 91b7f71, the start of step 45, by the very function of this file.

To compute them again on a tree (a worktree of 91b7f71, say): copy this file into its ``tests`` folder
and run, from the root of the main repository,
``.venv/Scripts/python.exe <tree>/tests/test_e45_b02_point_11_les_octets_ne_sont.py``;
it prints the digests of that tree.
"""

from __future__ import annotations

import hashlib
import itertools
import sys
from pathlib import Path

if __name__ == "__main__":  # the tree of this file first, then its tests (fixtures)
    _TREE = Path(__file__).resolve().parent.parent
    sys.path[:0] = [str(_TREE), str(_TREE / "tests")]

from app.engine import document, richtext, textlayer  # noqa: E402
from fixtures import e03_pdfs, e07_pdfs  # noqa: E402

# sha256 computed on 91b7f71 (2026-11-27), by the command of the module docstring
BEFORE_THE_STEP = {
    "richtext_insert": "226d249c35b40b07d066fac0fa7d6921ef4330669e0594dbb91bae5ec9750243",
    "richtext_ligne": "2dbba524b8d62050d61d102bebaf4cce547290f6e7148225bd293a90c0188166",
    "richtext_paragraphe": "735585a358d9ad4e8b3f693276b54a60bc3a17905223714330780d1a68038bb5",
    "textlayer_v1_formatted": "e2be635ee8f042f237e9bbdb7ea631df9cf54a74dad0dd11f1335ed593e83090",
    "textlayer_v1_plain": "0fecec987dbdb332f3e9a8014e0ada7f632586795e79791148d85e33b9296f50",
    "textlayer_v2_runs": "844548271428b7a27f0ab01d71a8593e18048eced0ca0c8109ecd27a0f7144a5",
}

STYLE = {"font": "helv", "size": 14, "color": "#000000", "bold": False, "italic": False, "underline": False}
RUNS = [{"text": "Bonjour ", **STYLE}, {"text": "gras", **{**STYLE, "bold": True}},
        {"text": " et\nsouligné", **{**STYLE, "font": "tiro", "size": 18, "color": "#cc0000", "underline": True}}]


def _body(**kw) -> dict:
    b = {"page": 0, "x": 100, "y": 150, "text": "Ancien texte", **STYLE}
    b.update(kw)
    return b


TEXT_CASES = {
    "v1_plain": _body(),
    "v1_formatted": _body(text="Titre centré\nsouligné", bold=True, underline=True, align="centre"),
    "v2_runs": _body(text="".join(r["text"] for r in RUNS), runs=RUNS),
}


def _page_bytes(doc) -> list:
    """The content streams of page 0, then each form it draws, with its key EditeurPDFTexte if any."""
    page = doc[0]
    out = [doc.xref_stream(x) or b"" for x in page.get_contents()]
    for x, _name, ref, _b in page.get_xobjects():
        if ref == 0:
            out.append(doc.xref_stream(x) or b"")
            kind, raw = doc.xref_get_key(x, textlayer.KEY)
            if kind == "string":
                out.append(raw.encode("utf-8"))
    return out


def _digest() -> str:
    with document.locked() as doc:
        return hashlib.sha256(b"\x00".join(_page_bytes(doc))).hexdigest()


def _open(data: bytes, name: str) -> None:
    document.close()
    document.open_bytes(data, name=name)


OFF = {"strike": False, "highlight": None}  # the fields of step 45 at their default, as the routes pass them


def _with_off(body: dict) -> dict:
    """``body`` with the fields of step 45 at their default, at its top and in each of its runs."""
    out = {**body, **OFF}
    if "runs" in out:
        out["runs"] = [{**r, **OFF} for r in out["runs"]]
    return out


def digests(fields: bool = False) -> dict:
    """The sha256 of every reference case, written by the tree imported; with ``fields``, every call
    also carries ``strike`` and ``highlight`` at their default, as the routes of the step pass them."""
    counter = itertools.count(1)
    saved = textlayer.secrets.token_hex
    textlayer.secrets.token_hex = lambda n=16: "%032x" % next(counter)  # the identifiers drawn
    extra = OFF if fields else {}
    try:
        result = {}
        for name, body in TEXT_CASES.items():
            _open(e03_pdfs.pages_pdf(), "o.pdf")
            textlayer.add(_with_off(body) if fields else body)
            result["textlayer_" + name] = _digest()
        for mode in ("ligne", "paragraphe"):
            _open(e07_pdfs.CASES["rapport"]["build"](), "r.pdf")
            blk = [x for x in richtext.analyze(0)["blocks"] if x["type"] == "paragraphe"][0]
            lines = [blk["lines"][1]["rect"]] if mode == "ligne" else [ln["rect"] for ln in blk["lines"]]
            s = blk["spans"][0]
            p = {"text": "Texte réécrit en partie gras", "font": s["font_id"], "size": s["size"], "bold": False,
                 "italic": False, "underline": True, "color": s["color"], **extra}
            richtext.edit(0, lines, [p, {**p, "text": " fin", "bold": True}], revision=document.info()["revision"],
                          mode=mode)
            result["richtext_" + mode] = _digest()
        _open(e03_pdfs.pages_pdf(), "i.pdf")
        richtext.insert(0, 80, 300, "Inséré\nsouligné", "helv", 12, "#000000", bold=True, underline=True,
                        **extra)
        result["richtext_insert"] = _digest()
        return result
    finally:
        textlayer.secrets.token_hex = saved
        document.close()


def test_a_text_without_strike_nor_highlight_writes_the_bytes_of_before_the_step():
    got = digests()
    changed = {k: got[k] for k in BEFORE_THE_STEP if got.get(k) != BEFORE_THE_STEP[k]}
    assert not changed and set(got) == set(BEFORE_THE_STEP), f"cases written otherwise than on 91b7f71: {changed}"


def test_the_fields_of_the_step_at_their_default_write_the_bytes_of_before_the_step():
    """The same cases, each call carrying ``strike=False`` and ``highlight=None`` as the routes pass them
    (app/routes/richtext.py) and as the body of the text tool may hold them: the bytes stay those written
    on 91b7f71.

    Without the code of the step this test falls (``richtext.insert`` of 91b7f71 has no such argument), which
    the negative control of ``clore`` needs. The guard of the bytes above passes there by design, as it compares
    with 91b7f71 itself: its red is the mutation of turn 2, ``_UNDERLINE_WIDTH`` 0.06 -> 0.07 in
    app/engine/richtext.py, which changes four cases (decision of the pilot, 2026-11-27)."""
    got = digests(fields=True)
    changed = {k: got[k] for k in BEFORE_THE_STEP if got.get(k) != BEFORE_THE_STEP[k]}
    assert not changed and set(got) == set(BEFORE_THE_STEP), f"cases written otherwise than on 91b7f71: {changed}"


if __name__ == "__main__":
    for key, value in sorted(digests().items()):
        print(key, value)
