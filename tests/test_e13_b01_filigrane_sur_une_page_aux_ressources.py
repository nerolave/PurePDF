"""Step 13, defect B01: a watermark on a page whose /Resources are inherited.

Defect: on a page that takes its /Resources from the /Pages node, the watermark
was written into resources of the page's own that copied nothing of the inherited
ones: ``get_text()`` read the watermark as ``\\x00%\\x005...`` and the page lost
its own font (drawn in a fallback font).

Expected (recipe 13, point 8): read back in a new process, the watermark text is
exact on the chosen pages and absent from the others, and the original text of
every page is extracted and drawn exactly as before (same fonts, same pixels in
its zone). This holds for inherited resources, for resources of the page's own
and for one resource dictionary shared by two pages: watermarking one of them
leaves the other one as it was.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pymupdf
import pytest

from app.engine import document, structure

WM = "BROUILLON œ €"
TEXTS = ["Original text here", "Second page text"]
ALL = {"print": True, "copy": True, "modify": True, "annotate": True}

_READ = r"""
import hashlib, json, sys, pymupdf
d = pymupdf.open(sys.argv[1])
out = []
for p in d:
    clip = pymupdf.Rect(60, 70, 330, 110)
    pix = p.get_pixmap(dpi=100, clip=clip)
    out.append({"text": p.get_text(), "fonts": sorted(f[3] for f in p.get_fonts(full=True)),
                "zone": hashlib.sha256(pix.samples).hexdigest()})
print(json.dumps(out))
"""


def read_back(path) -> list[dict]:
    run = subprocess.run([sys.executable, "-c", _READ, str(path)], capture_output=True,
                         text=True, encoding="utf-8", timeout=120)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def two_pages(layout: str) -> bytes:
    """Two pages of text in Times (a fallback font would show), resources laid out as asked."""
    d = pymupdf.open()
    for text in TEXTS:
        d.new_page(width=595, height=842).insert_text((72, 100), text, fontsize=20, fontname="tiro")
    kind, value = d.xref_get_key(d[0].xref, "Resources")
    if layout == "inherited":
        pages = int(d.xref_get_key(d.pdf_catalog(), "Pages")[1].split()[0])
        d.xref_set_key(pages, "Resources", value)
        for page in d:
            d.xref_set_key(page.xref, "Resources", "null")
    elif layout == "shared":
        d.xref_set_key(d[1].xref, "Resources", value)
    data = d.tobytes()
    d.close()
    return data


@pytest.mark.parametrize("layout", ["inherited", "own", "shared"])
@pytest.mark.parametrize("pages", ["1", "2", "all"])
def test_watermark_keeps_the_page_resources(tmp_path, layout, pages):
    src = tmp_path / "src.pdf"
    src.write_bytes(two_pages(layout))
    before = read_back(src)
    assert [b["text"].strip() for b in before] == TEXTS
    document.open_path(str(src), discard=True)
    target = tmp_path / "out.pdf"
    structure.write_settings(
        {"opening": {"mode": "none"}, "permissions": dict(ALL),
         "watermark": {"text": WM, "size": 48, "color": "#ff0000", "opacity": 30, "angle": 45,
                       "pages": pages}},
        str(target), False, document.info()["revision"])
    after = read_back(target)
    chosen = {0, 1} if pages == "all" else {int(pages) - 1}
    problems = []
    for n, (b, a) in enumerate(zip(before, after)):
        lines = [line for line in a["text"].splitlines() if line]
        if lines[:1] != [TEXTS[n]]:
            problems.append((n, "original text", a["text"]))
        if (WM in lines) != (n in chosen) or any(line not in (TEXTS[n], WM) for line in lines):
            problems.append((n, "watermark text", a["text"]))
        if not set(b["fonts"]) <= set(a["fonts"]):
            problems.append((n, "fonts", b["fonts"], a["fonts"]))
        if a["zone"] != b["zone"]:
            problems.append((n, "drawing of the original text changed"))
        if n not in chosen and a["fonts"] != b["fonts"]:
            problems.append((n, "page without watermark got resources", a["fonts"]))
    assert not problems, problems
