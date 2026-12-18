"""Step 42, the engine (recette 42, points 1, 2, 4 to 7, 14 and 16): one revision per page.

« The revision of a page » is ``info()["page_revisions"][i]``: it changes only when the image
of that page may have changed. ``document.apply(..., pages=, order=)`` says which pages changed
(``pages``, numbers in the document obtained) and where each page of the document obtained was
before (``order``); a caller that says nothing, or says something that does not fit, gets every
page new. ``render_png(..., page_revision=)`` (``page_rev`` of the route) refuses a page revision
that is no longer the one of its page. ``document.on_close`` is the hook of the closing.
"""

from __future__ import annotations

import httpx
import pymupdf
import pytest

from app.engine import document, selection
from fixtures import e29_pdfs, e43_pdfs

ZOOM = 1.0


def _pdf(n: int = 4, rotate_last: bool = False) -> bytes:
    doc = pymupdf.open()
    for i in range(n):
        page = doc.new_page(width=300 + 20 * i, height=400)
        page.insert_text((40, 60), f"page {i}", fontsize=24)
    if rotate_last:
        doc[n - 1].set_rotation(90)
    data = doc.tobytes()
    doc.close()
    return data


def _open(data: bytes | None = None) -> dict:
    return document.open_bytes(data or _pdf(), name="e42.pdf", discard=True)


def revs() -> list:
    return document.info()["page_revisions"]


def _png(page_no: int, page_rev: int) -> bytes:
    return document.render_png(page_no, ZOOM, page_revision=page_rev)


def _fresh_png(page_no: int) -> bytes:
    """The image of the page rendered at the revision of the document (point 14)."""
    return document.render_png(page_no, ZOOM, revision=document.info()["revision"])


def _rotate(n: int):
    return lambda d: d[n].set_rotation((d[n].rotation + 90) % 360)


# ---- point 1 ------------------------------------------------------------------------------

def test_each_page_carries_a_revision_never_repeated_across_documents():
    first = _open()
    page_revs = first["page_revisions"]
    assert all("revision" not in p for p in first["pages"])  # the pages keep their form
    assert all(isinstance(r, int) and not isinstance(r, bool) for r in page_revs)
    assert len(set(page_revs)) == len(page_revs)
    seen = set(page_revs)
    second = _open(_pdf(3))
    again = second["page_revisions"]
    assert seen.isdisjoint(again)


def test_an_operation_moves_the_revision_of_the_document_by_one_whatever_the_pages_new():
    # step 42, decision of the arbiter: the page revisions have a counter of their own
    rev = _open(_pdf(6))["revision"]
    document.apply("rotate", _rotate(0))  # every page new
    assert document.info()["revision"] == rev + 1
    document.apply("rotate", _rotate(1), pages=[1])
    assert document.info()["revision"] == rev + 2


def test_the_revision_of_the_document_still_changes_at_every_operation():
    info = _open()
    rev = info["revision"]
    document.apply("rotate", _rotate(0), pages=[0])
    assert document.info()["revision"] != rev


def test_no_revision_while_fn_of_apply_runs():
    _open()
    seen = []
    document.apply("look", lambda d: seen.append(revs()), pages=[])
    assert seen == [[None] * 4]


# ---- point 2 ------------------------------------------------------------------------------

def test_a_caller_that_says_nothing_gets_every_page_new():
    _open()
    before = revs()
    document.apply("rotate", _rotate(1))
    after = revs()
    assert all(a != b for a, b in zip(after, before))


def test_only_the_pages_declared_get_a_new_revision():
    _open()
    before = revs()
    document.apply("rotate", _rotate(1), pages=[1])
    after = revs()
    assert after[0] == before[0] and after[2:] == before[2:]
    assert after[1] != before[1] and after[1] not in before


def test_an_operation_that_changes_no_image_may_declare_none():
    _open()
    before = revs()
    document.apply("meta", lambda d: d.set_metadata({"title": "x"}), pages=[])
    assert revs() == before


@pytest.mark.parametrize("pages, order, make", [
    ([9], None, None),                       # a number out of the document
    ([-1], None, None),
    ([True], None, None),                    # a bool is not a number of page
    ("0", None, None),                       # a wrong type
    ([0.0], None, None),
    ([], [0, 1, 2], None),                   # order shorter than the document
    ([], [0, 1, 2, 7], None),                # order names a page that did not exist
    ([], [0, 1, 2, "3"], None),
    ([], {0: 0}, None),
    ([], None, "delete"),                    # count changed, no order said
    (None, [3, 2, 1, 0], "reverse"),         # order without pages: pages not said
])
def test_a_declaration_that_does_not_fit_gives_every_page_new(pages, order, make):
    _open()
    before = revs()
    fn = {None: _rotate(0), "delete": lambda d: d.delete_page(0),
          "reverse": lambda d: d.select([3, 2, 1, 0])}[make]
    document.apply("op", fn, pages=pages, order=order)
    after = revs()
    assert set(after).isdisjoint(before), (before, after)
    assert document.info()["can_undo"]  # the operation is kept, never lost by an error


def test_a_failed_operation_gives_every_page_new():
    _open()
    before = revs()

    def fail(doc):
        doc[0].set_rotation(90)
        raise RuntimeError("refused")

    with pytest.raises(document.OperationFailed):
        document.apply("fail", fail, pages=[])
    assert set(revs()).isdisjoint(before)


def test_an_operation_that_replaces_the_document_gives_every_page_new():
    _open()
    before = revs()
    other = _pdf(4)
    document.apply("replace", lambda d: document._reopen(other), pages=[])
    assert set(revs()).isdisjoint(before)


def test_a_settling_redraw_renews_the_pages_it_redrew():
    """A settled form (step 43): a filling of one field redraws its widget; the page holding
    it gets a new revision even when the caller declared nothing, the other keeps its own."""
    _open(e43_pdfs.flagged(e43_pdfs.no_appearance_form()))
    before = revs()
    with document.locked() as doc:
        xref = next(w.xref for w in doc[1].widgets() if w.field_name == "nom1")

    def fill(doc):
        doc.xref_set_key(xref, "V", "(Martin)")

    document.apply("fill", fill, pages=[])
    after = revs()
    assert after[0] == before[0] and after[1] != before[1]
    assert _png(1, after[1]) == _fresh_png(1)


# ---- point 3: open, save ------------------------------------------------------------------

def test_save_gives_every_page_new(tmp_path):
    _open()
    document.apply("rotate", _rotate(0), pages=[0])
    before = revs()
    document.save(str(tmp_path / "saved.pdf"))
    assert set(revs()).isdisjoint(before)


# ---- point 4: order -------------------------------------------------------------------------

def test_a_move_keeps_the_revision_of_each_page_moved():
    _open()
    before = revs()
    images = [_png(i, r) for i, r in enumerate(before)]
    document.apply("move", lambda d: d.select([3, 0, 1, 2]), pages=[], order=[3, 0, 1, 2])
    after = revs()
    assert after == [before[3], before[0], before[1], before[2]]
    assert [_png(i, r) for i, r in enumerate(after)] == [images[3], images[0], images[1], images[2]]
    assert [_fresh_png(i) for i in range(4)] == [images[3], images[0], images[1], images[2]]


def test_a_deletion_keeps_the_others():
    _open()
    before = revs()
    document.apply("delete", lambda d: d.select([0, 2, 3]), pages=[], order=[0, 2, 3])
    assert revs() == [before[0], before[2], before[3]]


def test_an_insertion_gives_new_pages_only_to_the_pages_inserted():
    _open()
    before = revs()
    other = pymupdf.open(stream=_pdf(2), filetype="pdf")

    def insert(doc):
        doc.insert_pdf(other, start_at=1)

    document.apply("insert", insert, pages=[], order=[0, None, None, 1, 2, 3])
    other.close()
    after = revs()
    assert after[0] == before[0] and after[3:] == before[1:]
    assert len(set(after)) == 6 and set(after[1:3]).isdisjoint(before)
    assert [_png(i, r) for i, r in enumerate(after)] == [_fresh_png(i) for i in range(6)]


def test_a_new_page_at_the_end():
    _open()
    before = revs()
    document.apply("blank", lambda d: d.new_page(width=200, height=200), pages=[],
                   order=[0, 1, 2, 3, None])
    after = revs()
    assert after[:4] == before and after[4] not in before


def test_a_duplicate_gives_a_new_revision_to_the_copy():
    _open()
    before = revs()
    document.apply("dup", lambda d: d.select([0, 0, 1, 2, 3]), pages=[], order=[0, 0, 1, 2, 3])
    after = revs()
    assert after[0] == before[0] and after[2:] == before[1:]
    assert after[1] not in before and len(set(after)) == 5


def test_a_page_moved_and_changed_gets_a_new_revision():
    _open()
    before = revs()

    def move_and_turn(doc):
        doc.select([1, 0, 2, 3])
        doc[0].set_rotation(90)

    document.apply("op", move_and_turn, pages=[0], order=[1, 0, 2, 3])
    after = revs()
    assert after[0] not in before and after[1:] == [before[0], before[2], before[3]]


# ---- point 5: undo and redo -------------------------------------------------------------

@pytest.mark.parametrize("make", ["text", "flagged_form", "rotated", "flagged_form_29"])
def test_undo_and_redo_give_back_the_revisions_with_the_same_images(make):
    data = {"text": lambda: _pdf(3),
            "flagged_form": lambda: e43_pdfs.flagged(e43_pdfs.no_appearance_form()),
            "rotated": lambda: _pdf(3, rotate_last=True),
            "flagged_form_29": lambda: e43_pdfs.flagged(e29_pdfs.other_software_form())}[make]()
    _open(data)
    if make.startswith("flagged"):
        with document.locked() as doc:
            assert not e43_pdfs.flag_of(doc), "the form is not settled at the opening"
    first = revs()
    images = [_png(i, r) for i, r in enumerate(first)]
    document.apply("rotate", _rotate(0), pages=[0])
    second = revs()
    images2 = [_png(i, r) for i, r in enumerate(second)]
    assert second[1:] == first[1:] and second[0] != first[0]

    document.undo()
    assert revs() == first
    assert [_png(i, r) for i, r in enumerate(first)] == images
    assert [_fresh_png(i) for i in range(len(first))] == images
    document.redo()
    assert revs() == second
    assert [_png(i, r) for i, r in enumerate(second)] == images2


def test_a_reopening_that_settles_gives_every_page_new(monkeypatch):
    _open()
    first = revs()
    document.apply("rotate", _rotate(0), pages=[0])
    real = document._settling
    monkeypatch.setattr(document, "_settling", lambda doc, data, pw: (real(doc, data, pw)[0], True))
    document.undo()
    assert set(revs()).isdisjoint(first)


def test_the_revisions_of_the_states_dropped_are_freed(monkeypatch):
    monkeypatch.setattr(document, "HISTORY_CAP", 0)
    monkeypatch.setattr(document, "HISTORY_KEPT", 2)
    _open()
    for n in range(6):
        document.apply("rotate", _rotate(n % 4), pages=[n % 4])
    held = {s[3] for s in document._s.undo} | {s[3] for s in document._s.redo}
    assert len(document._s.undo) == 2 and set(document._s.kept_revs) == held
    document.undo()
    document.undo()
    assert len(document._s.redo) == 2 and set(document._s.kept_revs) == {
        s[3] for s in document._s.undo + document._s.redo}
    document.apply("rotate", _rotate(1), pages=[1])  # clears the redo stack
    assert not document._s.redo
    assert set(document._s.kept_revs) == {s[3] for s in document._s.undo}


# ---- point 6: an image asked with a page revision gone --------------------------------

def test_a_page_revision_gone_is_refused():
    _open()
    before = revs()
    document.apply("rotate", _rotate(0), pages=[0])
    with pytest.raises(document.DocumentError) as err:
        _png(0, before[0])
    assert err.value.code == "stale_revision" and err.value.status == 409
    assert _png(1, before[1]) == _fresh_png(1)  # kept: the same image as a fresh one
    # the revision of another page: the page that carries it, whatever the rank (point 4)
    assert _png(2, before[1]) == _fresh_png(1)


def test_an_address_kept_stays_valid_after_a_move():
    _open()
    before = revs()
    images = [_png(i, before[i]) for i in range(4)]
    document.apply("move", lambda d: d.select([3, 0, 1, 2]), pages=[], order=[3, 0, 1, 2])
    # each address of before, its rank of before included, still gives the image of its page
    assert [_png(i, before[i]) for i in range(4)] == images
    assert _png(0, before[3]) == _fresh_png(0) == images[3]


def test_a_page_revision_of_a_page_deleted_is_refused():
    _open()
    before = revs()
    document.apply("delete", lambda d: d.select([0, 1, 2]), pages=[], order=[0, 1, 2])
    with pytest.raises(document.DocumentError) as err:
        _png(3, before[3])
    assert err.value.code == "stale_revision"


def test_a_page_revision_of_another_document_is_refused():
    _open()
    before = revs()
    _open()
    with pytest.raises(document.DocumentError) as err:
        _png(0, before[0])
    assert err.value.code == "stale_revision"


def test_the_route_keeps_rev_and_takes_page_rev(make_server):
    server = make_server()
    info = _open()
    url = server.url + "/api/document/page/{}.png"

    def get(n, **params):
        return httpx.get(url.format(n), params=params, headers=server.headers(), timeout=60)

    first = info["page_revisions"]
    ok = get(1, zoom=ZOOM, rev=info["revision"])
    assert ok.status_code == 200 and ok.content == _fresh_png(1)
    document.apply("rotate", _rotate(0), pages=[0])
    assert get(1, zoom=ZOOM, rev=info["revision"]).status_code == 409  # rev as before
    by_page = get(1, zoom=ZOOM, page_rev=first[1])
    assert by_page.status_code == 200 and by_page.content == _fresh_png(1)
    stale = get(0, zoom=ZOOM, page_rev=first[0])
    assert stale.status_code == 409 and stale.json()["error"] == "stale_revision"


# ---- point 7: the hook of the closing ---------------------------------------------------

def test_a_close_hook_runs_after_the_state_is_forgotten_and_never_blocks():
    calls = []

    def bad():
        calls.append("bad")
        raise RuntimeError("hook fails")

    def good():
        calls.append(document.info())

    drop_bad = document.on_close(bad)
    drop_good = document.on_close(good)
    try:
        _open()
        calls.clear()
        document.close()
        assert calls == ["bad", {"open": False}]
        assert document.info() == {"open": False}
        _open()
        calls.clear()
        _open()  # an opening closes the one before
        assert calls == ["bad", {"open": False}] and document.info()["open"]
    finally:
        drop_bad()
        drop_good()
    calls.clear()
    document.close()
    assert calls == []


def test_selection_goes_through_the_hook():
    assert document.close.__module__ == "app.engine.document"
    assert selection._close_and_drop in document._close_hooks
