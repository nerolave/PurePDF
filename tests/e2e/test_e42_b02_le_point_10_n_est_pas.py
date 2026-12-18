"""Step 42, B02: the point 10 of the recette for the tabs.

« Changer d'onglet ne montre jamais l'image d'un autre document ; fermer un onglet libère ses
images gardées. » The tabs of step 34 exist only in the real window (onglets.js does nothing in a
browser), which the construction of a step may not open. The guarantee holds by construction:
each tab is a frame of its own, served by its own engine process, and the memory of the images
(``keptImages`` of core.js) lives in the scope of the core.js of that frame. These tests hold
that construction without the window:

* in the text of core.js, the memory is a local variable of its module (never a property of
  ``window``, ``window.top`` or ``window.parent``), ``Editor`` only tells its size, and core.js
  uses no storage shared between frames or kept on the disk (``localStorage``,
  ``sessionStorage``, ``indexedDB``, ``caches``, ``BroadcastChannel``, ``SharedWorker``,
  ``postMessage``);
* in the real page: two frames of the editor in one page of the same origin, as two tabs are;
  the images one keeps are not seen by the other through ``Editor``, and a document shown then
  closed in one leaves the memory of the other as it was.
"""

from __future__ import annotations

import re
from pathlib import Path

import pymupdf

CORE = Path(__file__).resolve().parents[2] / "app" / "static" / "core.js"
PAGES = 23


def _code() -> str:
    """core.js without its comments and without the text of its strings."""
    text = CORE.read_text(encoding="utf-8")
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(c + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def test_the_memory_of_the_images_is_a_local_of_core_js_and_no_storage_is_shared():
    code = _code()
    # the module is one function called at once; the memory is declared in it, by const
    assert code.lstrip().startswith("(function () {") and code.rstrip().endswith("})();")
    decl = re.findall(r"^(\s*)const keptImages\s*=\s*new Map\(\);", code, flags=re.M)
    assert decl == ["  "], decl
    # it is never given to anything else: every use reads it or changes it in place
    uses = [code[m.start() - 6:m.end() + 8] for m in re.finditer(r"\bkeptImages\b", code)]
    odd = [u for u in uses if not re.search(r"keptImages\.(get|set|delete|has|clear|keys|values|size)\b", u)
           and not u.startswith("const keptImages =")]
    assert len(uses) > 5 and odd == [], odd
    # the only thing core.js puts on window is Editor, which tells the size of the memory only
    assigned = re.findall(r"\b(?:window|self|globalThis)\s*(?:\.\s*\w+|\[[^\]]*\])\s*=(?!=)", code)
    assert [re.sub(r"\s", "", a) for a in assigned] == ["window.Editor="], assigned
    start = code.index("const Editor = {")
    editor = code[start:code.index("\n  };", start)]
    assert re.findall(r"keptImages[.\w]*", editor) == ["keptImages.size"], editor
    # nothing reaches another frame or a storage shared between frames or kept on the disk
    # (a bare `parent` is a local of core.js, the parent node of a move: only window.parent counts)
    banned = [r"\b(window|self)\s*\.\s*(top|parent|opener|frames)\b", r"(?<![.\w])(top|opener|frames)\s*[.\[]",
              r"\blocalStorage\b", r"\bsessionStorage\b", r"\bindexedDB\b", r"\bcaches\b",
              r"\bBroadcastChannel\b", r"\bSharedWorker\b", r"\bpostMessage\b", r"\bglobalThis\b"]
    found = {b: re.findall(b, code) for b in banned}
    assert {b: f for b, f in found.items() if f} == {}


# ---- two frames of the editor in one page --------------------------------------------------

def _pdf(n: int, label: str) -> bytes:
    doc = pymupdf.open()
    for i in range(n):
        p = doc.new_page(width=595, height=842)
        p.insert_text((60, 90), f"{label} {i + 1}", fontsize=40)
    data = doc.tobytes()
    doc.close()
    return data


_FRAMES = """<!doctype html><meta charset="utf-8"><title>e42 b02</title>
<iframe id="a" src="{url}" style="width:1200px;height:800px"></iframe>
<iframe id="b" src="{url}" style="width:1200px;height:800px"></iframe>"""


def _frames(page, server):
    """A page of the origin of the server with two frames of the editor, as two tabs."""
    host = server.url + "/e42-b02-frames"
    page.route(host, lambda r: r.fulfill(status=200, content_type="text/html",
                                         body=_FRAMES.format(url=server.page_url)))
    page.goto(host)
    frames = []
    for name in ("a", "b"):
        f = page.frame_locator("#" + name)
        frame = page.locator("#" + name).element_handle().content_frame()
        frame.wait_for_function("window.Editor && Editor.ready")
        frame.evaluate("Editor.ready")
        frames.append((f, frame))
    return frames


def _open_in(page, located, frame, name: str, data: bytes, n: int) -> None:
    with page.expect_file_chooser() as chooser:
        located.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": name, "mimeType": "application/pdf", "buffer": data}])
    frame.wait_for_function("(n) => Editor.state.doc && Editor.state.doc.page_count === n", arg=n, timeout=20000)


def _scroll_through(frame) -> None:
    """The whole column scrolled down then up again: the images left behind are kept."""
    for down in (True, False):
        for _ in range(200):
            moved = frame.evaluate("""(down) => { const v = document.getElementById('viewer');
              const before = v.scrollTop; v.scrollTop += down ? 600 : -600; return v.scrollTop !== before; }""", down)
            frame.wait_for_timeout(40)
            if not moved:
                break
        frame.wait_for_timeout(400)


def _kept(frame) -> dict:
    return frame.evaluate("Editor._kept()")


def test_two_frames_never_see_the_images_kept_by_each_other(page, server, tmp_path):
    (la, a), (lb, b) = _frames(page, server)
    _open_in(page, la, a, "onglet_a.pdf", _pdf(PAGES, "A"), PAGES)
    _scroll_through(a)
    a.wait_for_function("Editor._kept().count > 0", timeout=20000)
    held = _kept(a)
    revs_a = {str(r) for r in a.evaluate("Editor.state.doc.page_revisions")}
    # the other frame, no document shown: it sees no image kept
    assert _kept(b)["count"] == 0 and _kept(b)["bytes"] == 0, (_kept(b), held)
    # a document shown in the other frame: none of its images is one of the first document,
    # and its memory holds only its own
    _open_in(page, lb, b, "onglet_b.pdf", _pdf(4, "B"), 4)
    b.wait_for_function("""() => { const i = document.getElementById('page-image');
      return i.complete && i.naturalWidth > 0; }""", timeout=20000)
    shown = b.evaluate("""() => [...document.querySelectorAll('#viewer img[src]:not(.empty-logo), #thumbnails img[src]')]
      .map((i) => new URLSearchParams(i.getAttribute('src').split('?')[1]).get('page_rev'))""")
    assert shown and not set(shown) & revs_a, (shown, revs_a)
    assert _kept(b)["count"] <= 4, _kept(b)
    # that document closed in the other frame frees its images, never those of the first frame
    b.evaluate("Editor.closeDocument()")
    b.wait_for_function("!Editor.state.doc")
    assert _kept(b)["count"] == 0, _kept(b)
    assert _kept(a) == held, (_kept(a), held)
