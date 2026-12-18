"""Defect B11 of step 45 (minor, reported): ``richtext._stream_tokens`` copies the rest of the
stream (``data[pos:]``) after each inline image, so reading a stream of many inline images costs
the size of the stream times their number (2.2 s for 3000 images of 2 KB, measured on 67791c2).

Expected: the stream is read once, the bytes handed to ``textedit._tokens`` summing to no more
than twice the size of the stream, whatever the number of inline images.
"""

from __future__ import annotations

import pytest

from app.engine import richtext, textedit

IMAGE = b"q 1 0 0 1 0 0 cm BI /W 10 /H 10 /CS /G /BPC 8 ID " + b"A" * 200 + b" EI Q\n"


class Precondition(Exception):
    """The decor of the test is not the one it needs."""


def test_a_stream_of_many_inline_images_is_read_once(monkeypatch):
    data = IMAGE * 400
    read = []
    original = textedit._tokens

    def counting(chunk):
        read.append(len(chunk))
        return original(chunk)

    monkeypatch.setattr(textedit, "_tokens", counting)
    marks = richtext._style_marks(data)
    if marks != [] or not read:
        raise Precondition("the reader did not go through textedit._tokens on a stream without marks")
    assert sum(read) <= 2 * len(data), (
        f"{sum(read)} bytes tokenized for a stream of {len(data)} bytes in {len(read)} reads")
