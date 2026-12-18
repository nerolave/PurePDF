"""Data and page probes of the tests of lot P2 of step 25 (scripts of the tools).

``WATCH_FETCH`` wraps ``window.fetch`` of the page: every call whose path holds one of the
given fragments is counted (``window.__e25calls``, ``window.__e25inflight``); a held
fragment (``window.__e25hold``) keeps its answer until ``window.__e25release()`` is called,
so that a test can act while the call is on its way, as a slow PC lets a user do.
"""

from __future__ import annotations

import os

import pymupdf

WATCH_FETCH = """([watched, held]) => {
  window.__e25calls = {};
  window.__e25inflight = 0;
  let release;
  window.__e25gate = new Promise((r) => { release = r; });
  window.__e25release = () => release();
  const original = window.fetch;
  window.fetch = async (path, init) => {
    const key = watched.find((w) => String(path).includes(w));
    if (!key) return original(path, init);
    window.__e25calls[key] = (window.__e25calls[key] || 0) + 1;
    window.__e25inflight += 1;
    try {
      const answer = await original(path, init);
      if (held && String(path).includes(held)) await window.__e25gate;
      return answer;
    } finally {
      window.__e25inflight -= 1;
    }
  };
}"""


def watch_fetch(page, watched, held=None) -> None:
    page.evaluate(WATCH_FETCH, [list(watched), held])


def calls(page, fragment) -> int:
    return page.evaluate("(k) => (window.__e25calls || {})[k] || 0", fragment)


def settle(page) -> None:
    """Every watched call answered, then the time for the page to show its messages."""
    page.wait_for_function("window.__e25inflight === 0")
    page.wait_for_timeout(400)


DOUBLE_ENTER = """(id) => {
  const input = document.getElementById(id);
  for (let i = 0; i < 2; i++) {
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
  }
}"""


def double_enter(page, input_id: str) -> None:
    """Two presses of Entrée in the same instant: the second one before any answer."""
    page.evaluate(DOUBLE_ENTER, input_id)


def note_with_far_reply_pdf() -> bytes:
    """One page: a text note inside a Redact zone, and a reply (/IRT) to it far from the zone."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "Texte sous la zone", fontsize=12)
    note = page.add_text_annot((80, 90), "Note dans la zone")
    reply = page.add_text_annot((400, 700), "Réponse loin de la zone")
    doc.xref_set_key(reply.xref, "IRT", f"{note.xref} 0 R")
    page.add_redact_annot(pymupdf.Rect(60, 70, 300, 120))
    return doc.tobytes(garbage=3, deflate=True)


ARIAL = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")


def marked_paragraph_pdf(mark: str) -> bytes:
    """A paragraph of two lines in Arial whose text carries ``mark`` (a bidi mark, a joiner),
    as a PDF in Hebrew or Arabic mixed with Latin does (probe sonde6.py of step 07)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_font(fontname="AR", fontfile=ARIAL)
    page.insert_text((72, 100), f"Le texte {mark}du contrat signé", fontname="AR", fontsize=11)
    page.insert_text((72, 114), "porte une seconde ligne ici", fontname="AR", fontsize=11)
    return doc.tobytes(garbage=3, deflate=True)
