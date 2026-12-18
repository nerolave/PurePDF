"""Counts shown on the rail of tasks (step 39), read without the whole structure.

* ``counts()``: ``{"redactions": n}``, the number of pending redaction zones of the open
  document (Redact annotations not applied), the badge of the task « Structure ». The same
  number as the sum of ``rects`` of ``structure.describe()["redactions"]`` (one zone per
  Redact annotation), but read from the annotations alone: no font, no object, no
  bookmark and no metadata of the document is read, so the badge stays right at every
  revision while the panel « Structure » is not shown (and reads nothing).

Read only, under the document lock; ``DocumentError`` ``no_document`` when none is open.
"""

from __future__ import annotations

import pymupdf

from app.engine import document


def counts() -> dict:
    """The counts of the rail for the open document."""
    with document.locked() as doc:
        redactions = 0
        for page in doc:
            redactions += sum(1 for _ in page.annots(types=[pymupdf.PDF_ANNOT_REDACT]))
        return {"redactions": redactions}
