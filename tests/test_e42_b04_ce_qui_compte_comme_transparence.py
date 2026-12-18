"""Step 42, B04: what makes undo and redo give a page a new revision, construction by construction.

B03 gave a new revision to every page that names /SMask, /Group, /BM, /CA or /ca. The probes of
B04 showed where the gap of B03 comes from: MuPDF draws a page inside a transparency group when
the flag ``transparency`` of the page is set, and the live document may keep the flag it had
before an operation added an image with an /SMask, a blend mode or a form XObject with a /Group
to a page (``Page.insert_image``, ``show_pdf_page``); the document reopened from its bytes
computes it anew. The /Group of the page itself is read at each loading, and an opacity is not
read for the flag: neither parts the two documents. So a page that carries its own /Group of
/S /Transparency never counts, whatever it reaches: both documents draw it inside a group.

Each test builds its PDF, goes through the engine (``apply``, ``undo``, ``redo``,
``render_png``) and holds the invariant: a page keeps its revision only when a fresh rendering of
it is, byte for byte, the image of that revision.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document

ZOOMS = (0.2, 1.0, 1.5, 2.0)  # the thumbnail, then the zooms of the page
GROUP = "<</S/Transparency/CS/DeviceRGB/Type/Group>>"
RECTS = "1 0 0 rg 60 200 120 100 re f 0 0 1 rg 120 240 120 100 re f"
PAINT_IMAGE = "q 160 0 0 80 50 220 cm /ImX Do Q"


# ---- building blocks ---------------------------------------------------------------------------

def _alpha_png() -> bytes:
    w, h = 40, 20
    samples = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            samples[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes([200, 30, 60, (x * 6) % 256])
    return pymupdf.Pixmap(pymupdf.csRGB, w, h, bytes(samples), True).tobytes("png")


def _jpeg() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 64, 48), False)
    pix.set_rect(pix.irect, (200, 120, 20))
    pix.set_rect(pymupdf.IRect(10, 10, 40, 30), (0, 80, 160))
    return pix.tobytes("jpeg")


def _base(n: int = 4) -> pymupdf.Document:
    doc = pymupdf.open()
    for i in range(n):
        page = doc.new_page(width=300 + 20 * i, height=400)
        page.insert_text((40, 60), f"page {i}", fontsize=24)
        page.draw_rect(pymupdf.Rect(30, 100, 200, 180), color=(0, 0.5, 0), fill=(0.9, 0.9, 0.2))
    return doc


def _res(doc, page, kind: str, name: str, value: str) -> None:
    k, v = doc.xref_get_key(page.xref, "Resources")
    if k == "xref":
        doc.xref_set_key(int(v.split()[0]), f"{kind}/{name}", value)
    else:
        doc.xref_set_key(page.xref, f"Resources/{kind}/{name}", value)


def _content(doc, page, ops: str) -> None:
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, ops.encode())
    kind, value = doc.xref_get_key(page.xref, "Contents")
    if kind == "array":
        doc.xref_set_key(page.xref, "Contents", value.rstrip("]") + f" {x} 0 R]")
    else:
        doc.xref_set_key(page.xref, "Contents", f"[{value} {x} 0 R]" if kind == "xref" else f"[{x} 0 R]")


def _gs(doc, page, body: str, ops: str = RECTS) -> None:
    _res(doc, page, "ExtGState", "GsX", f"<</Type/ExtGState{body}>>")
    _content(doc, page, f"q /GsX gs {ops} Q")


def _raw_image(doc, cs: str | None, bpc: int, samples: bytes, extra: str = "") -> int:
    x = doc.get_new_xref()
    space = f"/ColorSpace/{cs}" if cs else ""
    doc.update_object(x, f"<</Type/XObject/Subtype/Image/Width 8/Height 8{space}/BitsPerComponent {bpc}{extra}>>")
    doc.update_stream(x, samples)
    return x


def _form(doc, page, extra: str) -> None:
    x = doc.get_new_xref()
    doc.update_object(x, f"<</Type/XObject/Subtype/Form/BBox[0 0 300 400]{extra}>>")
    doc.update_stream(x, RECTS.encode())
    _res(doc, page, "XObject", "FmX", f"{x} 0 R")
    _content(doc, page, "q /FmX Do Q")


_RGB = bytes((i * 7) % 256 for i in range(192))


# ---- constructions: each changes the page given ---------------------------------------------------

def page_group(doc, page):
    doc.xref_set_key(page.xref, "Group", GROUP)


def page_group_isolated_knockout(doc, page):
    doc.xref_set_key(page.xref, "Group", "<</S/Transparency/CS/DeviceRGB/I true/K true/Type/Group>>")


def page_group_cmyk(doc, page):
    doc.xref_set_key(page.xref, "Group", "<</S/Transparency/CS/DeviceCMYK/Type/Group>>")


def page_group_by_reference(doc, page):
    x = doc.get_new_xref()
    doc.update_object(x, GROUP)
    doc.xref_set_key(page.xref, "Group", f"{x} 0 R")


def fill_opacity(doc, page):
    _gs(doc, page, "/ca 0.4")


def stroke_opacity(doc, page):
    _gs(doc, page, "/CA 0.4", "4 w 1 0 0 RG 60 200 120 100 re S 0 0 1 RG 120 240 120 100 re S")


def opacity_drawn_by_pymupdf(doc, page):
    page.draw_rect(pymupdf.Rect(80, 200, 250, 330), color=(0, 0, 1), fill=(1, 0, 0), fill_opacity=0.4,
                   stroke_opacity=0.7)


def opacity_over_an_image(doc, page):
    page.insert_image(pymupdf.Rect(40, 220, 200, 300), stream=_jpeg(), keep_proportion=False)
    _gs(doc, page, "/ca 0.4")


def blend_mode_normal(doc, page):
    _gs(doc, page, "/BM/Normal")


def soft_mask_none(doc, page):
    _gs(doc, page, "/SMask/None")


def group_and_opacity_as_word_writes(doc, page):
    """What a word processor export carries on each page: a /Group, /BM /Normal, /ca 1, an opacity."""
    page_group(doc, page)
    _res(doc, page, "ExtGState", "GsW", "<</Type/ExtGState/BM/Normal/ca 1>>")
    _res(doc, page, "ExtGState", "GsV", "<</Type/ExtGState/BM/Normal/CA 1>>")
    _gs(doc, page, "/BM/Normal/ca 0.5")


def group_and_opaque_image(doc, page):
    page_group(doc, page)
    page.insert_image(pymupdf.Rect(40, 220, 200, 300), stream=_jpeg(), keep_proportion=False)


def image_with_stencil_mask(doc, page):
    mask = _raw_image(doc, None, 1, bytes([0xAA, 0x55] * 4), "/ImageMask true")
    x = _raw_image(doc, "DeviceRGB", 8, _RGB, f"/Mask {mask} 0 R")
    _res(doc, page, "XObject", "ImX", f"{x} 0 R")
    _content(doc, page, PAINT_IMAGE)


def image_with_colour_key_mask(doc, page):
    x = _raw_image(doc, "DeviceRGB", 8, _RGB, "/Mask[0 60 0 255 0 255]")
    _res(doc, page, "XObject", "ImX", f"{x} 0 R")
    _content(doc, page, PAINT_IMAGE)


def form_without_group(doc, page):
    _form(doc, page, "")


def annotation_with_opacity(doc, page):
    annot = page.add_rect_annot(pymupdf.Rect(60, 200, 220, 320))
    annot.set_colors(stroke=(0, 0, 1), fill=(1, 0, 0))
    annot.set_opacity(0.5)
    annot.update()


def image_with_soft_mask(doc, page):
    page.insert_image(pymupdf.Rect(40, 220, 200, 300), stream=_alpha_png(), keep_proportion=False)


def raw_image_with_soft_mask(doc, page):
    mask = _raw_image(doc, "DeviceGray", 8, bytes((i * 4) % 256 for i in range(64)))
    x = _raw_image(doc, "DeviceRGB", 8, _RGB, f"/SMask {mask} 0 R")
    _res(doc, page, "XObject", "ImX", f"{x} 0 R")
    _content(doc, page, PAINT_IMAGE)


def soft_mask_of_graphics_state(doc, page):
    g = doc.get_new_xref()
    doc.update_object(g, "<</Type/XObject/Subtype/Form/BBox[0 0 300 400]/Group<</S/Transparency/CS/DeviceGray>>>>")
    doc.update_stream(g, b"0.2 g 0 0 300 400 re f 0.9 g 80 220 100 80 re f")
    _gs(doc, page, f"/SMask<</Type/Mask/S/Luminosity/G {g} 0 R>>")


def blend_mode_multiply(doc, page):
    _gs(doc, page, "/BM/Multiply")


def blend_mode_array(doc, page):
    _gs(doc, page, "/BM[/Overlay/Normal]")


def form_with_group(doc, page):
    _form(doc, page, "/Group<</S/Transparency/CS/DeviceRGB>>")


def form_with_isolated_group(doc, page):
    _form(doc, page, "/Group<</S/Transparency/CS/DeviceRGB/I true>>")


def form_with_group_by_reference(doc, page):
    x = doc.get_new_xref()
    doc.update_object(x, "<</S/Transparency/CS/DeviceRGB>>")
    _form(doc, page, f"/Group {x} 0 R")


def highlight_annotation(doc, page):
    page.add_highlight_annot(pymupdf.Rect(40, 40, 160, 66)).update()


def page_group_and_soft_masked_image(doc, page):
    page_group(doc, page)
    image_with_soft_mask(doc, page)


def page_group_and_blend_mode(doc, page):
    page_group(doc, page)
    blend_mode_multiply(doc, page)


def page_group_and_form_with_group(doc, page):
    page_group(doc, page)
    form_with_group(doc, page)


SAFE = [page_group, page_group_isolated_knockout, page_group_cmyk, page_group_by_reference, fill_opacity,
        stroke_opacity, opacity_drawn_by_pymupdf, opacity_over_an_image, blend_mode_normal, soft_mask_none,
        group_and_opacity_as_word_writes, group_and_opaque_image, image_with_stencil_mask,
        image_with_colour_key_mask, form_without_group, annotation_with_opacity,
        # its own transparency group on the page: whatever it reaches, the page does not count
        page_group_and_soft_masked_image, page_group_and_blend_mode, page_group_and_form_with_group]
COUNTED = [image_with_soft_mask, raw_image_with_soft_mask, soft_mask_of_graphics_state, blend_mode_multiply,
           blend_mode_array, form_with_group, form_with_isolated_group, form_with_group_by_reference,
           highlight_annotation]


def _name(fn) -> str:
    return fn.__name__


# ---- the walk through the engine -----------------------------------------------------------------

def _open(build=None) -> None:
    doc = _base()
    if build is not None:
        for page in doc:
            build(doc, page)
    data = doc.tobytes()
    doc.close()
    document.open_bytes(data, name="b04.pdf", discard=True)


def _images(pages) -> dict:
    revs = document.info()["page_revisions"]
    return {n: [document.render_png(n, z, page_revision=revs[n]) for z in ZOOMS] for n in pages}


def _fresh(pages) -> dict:
    return {n: [document.render_png(n, z) for z in ZOOMS] for n in pages}


def _text_on_page_3() -> None:
    document.apply("text", lambda doc: doc[2].insert_text((50, 200), "Ajout", fontsize=14), pages=[2])


def _transparent(n: int = 0) -> bool:
    with document.locked() as doc:
        return document._transparent(doc, n)


def _mupdf_flag(n: int = 0) -> int:
    """The flag of MuPDF for page ``n`` of the open document: 1 when it draws it inside a group."""
    with document.locked() as doc:
        page = doc[n]
        return pymupdf.mupdf.pdf_page_from_fz_page(page.this).m_internal.transparency


OTHERS = (0, 1, 3)


# ---- constructions that keep the revision: same image, byte for byte ------------------------------

@pytest.mark.parametrize("build", SAFE, ids=_name)
def test_present_at_the_opening_undo_and_redo_keep_the_revision_and_the_image(build):
    _open(build)
    revs = document.info()["page_revisions"]
    kept = _images(OTHERS)
    _text_on_page_3()
    assert _images(OTHERS) == kept  # precondition: the operation of page 3 left the others as they were
    with_text = document.info()["page_revisions"][2]
    assert with_text != revs[2]

    document.undo()
    after = document.info()["page_revisions"]
    assert after[2] != with_text  # positive mark: the page whose text goes is redrawn
    assert [after[n] for n in OTHERS] == [revs[n] for n in OTHERS], f"{build.__name__}: a page lost its revision"
    assert _fresh(OTHERS) == kept, f"{build.__name__}: a kept revision whose image changed after undo"

    document.redo()
    again = document.info()["page_revisions"]
    assert [again[n] for n in OTHERS] == [revs[n] for n in OTHERS]
    assert _fresh(OTHERS) == kept, f"{build.__name__}: a kept revision whose image changed after redo"


@pytest.mark.parametrize("build", SAFE, ids=_name)
def test_added_by_an_operation_undo_and_redo_keep_the_revision_and_the_image(build):
    """The construction arrives on page 1 during the session, as the image of B03 did."""
    _open()
    document.apply("build", lambda doc: build(doc, doc[0]), pages=[0])
    rev = document.info()["page_revisions"][0]
    kept = _images([0])
    _text_on_page_3()

    document.undo()
    assert document.info()["page_revisions"][0] == rev, f"{build.__name__}: page 1 lost its revision"
    assert _fresh([0]) == kept, f"{build.__name__}: a kept revision whose image changed after undo"
    document.redo()
    assert document.info()["page_revisions"][0] == rev
    assert _fresh([0]) == kept, f"{build.__name__}: a kept revision whose image changed after redo"
    document.undo()
    document.undo()  # back before the construction, then on it again: the state found by a redo
    document.redo()
    assert document.info()["page_revisions"][0] == rev
    assert _fresh([0]) == kept, f"{build.__name__}: a kept revision whose image changed after its own redo"


# ---- constructions that still count: a new revision ---------------------------------------------

@pytest.mark.parametrize("build", COUNTED, ids=_name)
def test_what_still_counts_gets_a_new_revision(build):
    _open(build)
    revs = document.info()["page_revisions"]
    assert all(_transparent(n) for n in range(4))
    _text_on_page_3()
    document.undo()
    after = document.info()["page_revisions"]
    assert all(after[n] != revs[n] for n in range(4)), f"{build.__name__}: a page kept its revision"
    document.redo()
    again = document.info()["page_revisions"]
    assert all(again[n] not in (revs[n], after[n]) for n in OTHERS)


def _stamp_of(build):
    """An operation that stamps on page 1, by ``show_pdf_page``, a page changed by ``build``."""
    src = _base(1)
    build(src, src[0])
    data = src.tobytes()
    src.close()

    def stamp(doc):
        with pymupdf.open(stream=data, filetype="pdf") as other:
            doc[0].show_pdf_page(pymupdf.Rect(20, 200, 170, 400), other, 0)
    return stamp


@pytest.mark.parametrize("operation", [
    pytest.param(lambda doc: image_with_soft_mask(doc, doc[0]), id="image_with_soft_mask_inserted"),
    pytest.param(_stamp_of(image_with_soft_mask), id="stamped_page_holding_a_soft_masked_image"),
    pytest.param(_stamp_of(blend_mode_multiply), id="stamped_page_holding_a_blend_mode"),
])
def test_the_gap_of_b03_is_there_and_gets_a_new_revision(operation):
    """The dangerous case, shown: the live document keeps the flag it had before the operation, the
    reopened one sets it, the samples differ; the page gets a new revision."""
    _open()
    document.apply("build", operation, pages=[0])
    rev = document.info()["page_revisions"][0]
    kept = _images([0])
    live_flag = _mupdf_flag()
    _text_on_page_3()
    document.undo()

    # preconditions, read apart: the two documents do not draw page 1 the same way
    assert (live_flag, _mupdf_flag()) == (0, 1), "the live document knew the flag: nothing to see"
    assert _fresh([0]) != kept, "the reopened document renders page 1 as the live one: nothing to see"

    assert _transparent(0)
    assert document.info()["page_revisions"][0] != rev, "page 1 kept a revision whose image changed"


def _drawn_signature() -> None:
    """The gesture of B03 itself, by its route: a drawn signature, a PNG with alpha, on page 1."""
    import base64

    from app.routes import overlay as overlay_routes
    samples = bytearray(40 * 20 * 4)
    for x in range(5, 35):
        samples[(10 * 40 + x) * 4:(10 * 40 + x) * 4 + 4] = bytes([200, 0, 0, 255])
    png = pymupdf.Pixmap(pymupdf.csRGB, 40, 20, bytes(samples), True).tobytes("png")
    overlay_routes.add_signature_drawing({"page": 0, "rect": [40, 260, 160, 300],
                                          "png": "data:image/png;base64," + base64.b64encode(png).decode("ascii")})


_SESSION = [
    pytest.param(lambda doc: image_with_soft_mask(doc, doc[0]), id="image_with_soft_mask_inserted"),
    pytest.param(_stamp_of(image_with_soft_mask), id="stamped_page_holding_a_soft_masked_image"),
    pytest.param(_stamp_of(blend_mode_multiply), id="stamped_page_holding_a_blend_mode"),
    pytest.param(None, id="drawn_signature"),
    pytest.param(lambda doc: highlight_annotation(doc, doc[0]), id="highlight"),
]


def _do(operation) -> None:
    if operation is None:
        _drawn_signature()
    else:
        document.apply("build", operation, pages=[0])


@pytest.mark.parametrize("operation", _SESSION)
@pytest.mark.parametrize("build", [page_group, page_group_by_reference, page_group_and_soft_masked_image,
                                   group_and_opacity_as_word_writes], ids=_name)
def test_on_a_page_with_its_own_group_what_the_session_adds_keeps_the_revision_and_the_image(build, operation):
    """The gain of B04 on a word processor export: each page carries its /Group, so the flag of
    MuPDF is 1 in the live document as in the reopened one, and what made the gap of B03 on a page
    without group (an image with alpha, a stamp, a drawn signature) renders the same here."""
    _open(build)
    assert not _transparent(0)
    _do(operation)
    rev = document.info()["page_revisions"][0]
    kept = _images([0])
    live_flag = _mupdf_flag()
    _text_on_page_3()

    document.undo()
    assert (live_flag, _mupdf_flag()) == (1, 1)  # why the two documents agree
    assert not _transparent(0)
    assert document.info()["page_revisions"][0] == rev, "page 1 lost its revision"
    assert _fresh([0]) == kept, "a kept revision whose image changed after undo"
    document.redo()
    assert document.info()["page_revisions"][0] == rev
    assert _fresh([0]) == kept, "a kept revision whose image changed after redo"
    document.undo()
    document.undo()  # back before the gesture, then on it again: the state found by a redo
    document.redo()
    assert document.info()["page_revisions"][0] == rev
    assert _fresh([0]) == kept, "a kept revision whose image changed after its own redo"


def group_without_subtype(doc, page):
    doc.xref_set_key(page.xref, "Group", "<</CS/DeviceRGB/Type/Group>>")


def group_of_another_subtype(doc, page):
    doc.xref_set_key(page.xref, "Group", "<</S/Other/CS/DeviceRGB>>")


@pytest.mark.parametrize("build", [group_without_subtype, group_of_another_subtype], ids=_name)
def test_a_group_that_is_not_of_transparency_does_not_cover_the_page(build):
    """A /Group without /S /Transparency does not set the flag of MuPDF: the gap of B03 is there
    with a drawn signature, and the page gets a new revision."""
    _open(build)
    assert not _transparent(0)  # nothing reached yet
    _drawn_signature()
    rev = document.info()["page_revisions"][0]
    kept = _images([0])
    live_flag = _mupdf_flag()
    _text_on_page_3()
    document.undo()
    assert (live_flag, _mupdf_flag()) == (0, 1), "the live document knew the flag: nothing to see"
    assert _fresh([0]) != kept, "the reopened document renders page 1 as the live one: nothing to see"
    assert _transparent(0)
    assert document.info()["page_revisions"][0] != rev, "page 1 kept a revision whose image changed"


def _three_states(operation) -> tuple[dict, dict]:
    """State 0 as opened, state 1 after ``operation`` on page 1, state 2 after a text on page 3;
    the revision and the images of page 1 at each, as the page HTML keeps them."""
    revs, kept = {}, {}
    for state, gesture in ((0, None), (1, lambda: document.apply("group", operation, pages=[0])),
                           (2, _text_on_page_3)):
        if gesture:
            gesture()
        revs[state] = document.info()["page_revisions"][0]
        kept[state] = _images([0])
    return revs, kept


def _walk_holding_the_invariant(revs: dict, kept: dict) -> list[bool]:
    """Undo, undo, redo, redo. At each state found again, page 1 has a new revision or renders as
    the image of the revision it carries. Returns, for each of the four states found (1, 0, 1, 2),
    whether page 1 kept its revision."""
    out = []
    for step, state in (("undo", 1), ("undo", 0), ("redo", 1), ("redo", 2)):
        getattr(document, step)()
        same_rev = document.info()["page_revisions"][0] == revs[state]
        if same_rev:
            assert _fresh([0]) == kept[state], f"{step} to state {state}: a kept revision whose image changed"
        out.append(same_rev)
    return out


@pytest.mark.parametrize("build", [page_group_and_soft_masked_image, page_group_and_blend_mode,
                                   group_and_opacity_as_word_writes], ids=_name)
def test_an_operation_that_removes_the_group_of_the_page(build):
    """No gesture of the engine writes the /Group of a page; an operation that would remove it
    declares its page, which takes a new revision, and each state found again holds the invariant."""
    _open(build)
    revs, kept = _three_states(lambda doc: doc.xref_set_key(doc[0].xref, "Group", "null"))
    assert revs[1] != revs[0], "the operation that removed the group redraws its page"
    same = _walk_holding_the_invariant(revs, kept)
    assert same[1], "back on the state with the group, page 1 finds its revision again"
    assert not same[0] and not same[2] and not same[3], "the states without the group get a new revision"


@pytest.mark.parametrize("build", [image_with_soft_mask, blend_mode_multiply, fill_opacity], ids=_name)
def test_an_operation_that_adds_a_group_to_the_page(build):
    _open(build)
    revs, kept = _three_states(lambda doc: page_group(doc, doc[0]))
    assert revs[1] != revs[0], "the operation that added the group redraws its page"
    same = _walk_holding_the_invariant(revs, kept)
    assert same[0] and same[2] and same[3], "the states with the group find their revision again"
    if build is not fill_opacity:
        assert not same[1], "the state without the group, which reaches a soft mask or a blend mode, counts"


def test_the_page_gestures_of_the_engine_keep_the_group_of_each_page():
    """Rotation, move and deletion (``Document.select``) leave each page its own /Group."""
    from app.engine import pages
    _open(page_group_and_soft_masked_image)

    def groups() -> list[bool]:
        with document.locked() as doc:
            return [document._own_transparency_group(doc, doc.page_xref(n)) for n in range(doc.page_count)]

    assert groups() == [True] * 4
    pages.rotate([1], 90)
    assert groups() == [True] * 4
    pages.move([3], 0)
    assert groups() == [True] * 4
    pages.delete([2])
    assert groups() == [True] * 3
    for _ in range(3):
        document.undo()
    assert groups() == [True] * 4


# ---- the rule itself --------------------------------------------------------------------------------

def test_only_the_group_of_the_page_itself_is_set_aside():
    doc = _base(8)
    page_group(doc, doc[0])
    page_group_by_reference(doc, doc[1])
    form_with_group(doc, doc[2])
    # its own transparency group covers what the page reaches
    page_group(doc, doc[3])
    form_with_group_by_reference(doc, doc[3])
    # a group of the page that is not of transparency covers nothing, but is set aside whole
    # (its name, and a soft mask its dictionary would name) and not followed
    doc.xref_set_key(doc[4].xref, "Group", "<</S/Other/CS/DeviceRGB/SMask/Other>>")
    group_without_subtype(doc, doc[5])
    form_with_group(doc, doc[5])
    group_of_another_subtype(doc, doc[6])
    blend_mode_multiply(doc, doc[6])
    assert [document._transparent(doc, n) for n in range(8)] == [False, False, True, False, False, True, True,
                                                                False]
    assert [document._own_transparency_group(doc, doc.page_xref(n)) for n in range(8)] == [
        True, True, False, True, False, False, False, False]
    doc.close()


def test_a_transparency_subtype_behind_a_reference_is_a_doubt():
    doc = _base(1)
    name = doc.get_new_xref()
    doc.update_object(name, "/Transparency")
    doc.xref_set_key(doc[0].xref, "Group", f"<</S {name} 0 R/CS/DeviceRGB>>")
    blend_mode_multiply(doc, doc[0])
    assert not document._own_transparency_group(doc, doc.page_xref(0))
    assert document._transparent(doc, 0)
    doc.close()


def test_default_values_do_not_count_and_other_values_do():
    def page_with(body: str) -> bool:
        doc = _base(1)
        _gs(doc, doc[0], body)
        try:
            return document._transparent(doc, 0)
        finally:
            doc.close()

    assert [page_with(b) for b in ("/BM/Normal", "/BM /Normal", "/SMask/None", "/SMask /None", "/ca 0.3",
                                   "/CA 0.3", "/ca 1/CA 1/BM/Normal/SMask/None", "/AIS false")] == [False] * 8
    assert [page_with(b) for b in ("/BM/Multiply", "/BM/Compatible", "/BM/NormalX", "/BM[/Normal]",
                                   "/SMask/NoneX", "/SMask<</S/Alpha>>", "/ca 0.3/BM/Screen")] == [True] * 7


def test_a_page_that_cannot_be_read_counts():
    doc = _base(1)
    assert document._transparent(doc, 0) is False
    assert document._transparent(doc, 5) is True  # no such page: a doubt
    doc.close()
