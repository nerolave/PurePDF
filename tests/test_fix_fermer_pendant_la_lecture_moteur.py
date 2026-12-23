"""``document.unsaved``: the answer of the engine to the closing of the window (2026-12-23)."""

from __future__ import annotations

import contextlib
import threading
import time

import pymupdf
import pytest

from app.engine import document


@pytest.fixture
def opened():
    doc = pymupdf.open()
    doc.new_page()
    document.open_bytes(doc.tobytes(), name="a.pdf")
    yield
    document.close()


@contextlib.contextmanager
def held(how):
    """Another thread is inside ``how()`` for the time of the block."""
    taken, release = threading.Event(), threading.Event()

    def run():
        with how():
            taken.set()
            release.wait(20)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert taken.wait(5)
    try:
        yield
    finally:
        release.set()
        thread.join(5)
        assert not thread.is_alive()


def _change():
    document.apply("turn", lambda doc: doc[0].set_rotation(90))


def test_a_free_document_says_what_it_is(opened):
    assert document.unsaved() is False
    _change()
    assert document.unsaved() is True
    document.undo()
    assert document.unsaved() is False


def test_a_reading_does_not_delay_the_answer(opened):
    for expected in (False, True):
        with held(document.reading):
            start = time.monotonic()
            assert document.unsaved() is expected
            assert time.monotonic() - start < 1
        if not expected:
            _change()


def test_any_other_computation_gives_no_answer(opened):
    for how in (lambda: document._lock, document.locked):
        with held(how):
            start = time.monotonic()
            assert document.unsaved() is None
            assert time.monotonic() - start < 1


def test_a_change_being_applied_gives_no_answer_even_inside_a_reading(opened):
    inside, release = threading.Event(), threading.Event()

    def slow(doc):
        inside.set()
        release.wait(20)
        doc[0].set_rotation(90)

    def run():
        with document.reading():
            document.apply("turn", slow)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert inside.wait(5)
    try:
        assert document.unsaved() is None
    finally:
        release.set()
        thread.join(5)
    assert document.unsaved() is True
    assert document._reading == 0


def test_a_reading_that_fails_is_counted_out(opened):
    with pytest.raises(ZeroDivisionError), document.reading():
        raise ZeroDivisionError
    assert document._reading == 0
