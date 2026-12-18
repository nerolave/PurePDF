"""Step 16, defect outside the step (extract, app/engine/pages.py, unchanged by the step).

Defect: the extract of pages of a protected PDF writes the protection guessed at the opening
(``document._s.encryption``), not the protection of the file: at case B (two distinct
passwords, opened by the opening password alone) the file extracted carries an owner password
drawn at random, so the owner password of the original no longer gives the owner rights
(bit 4 of ``authenticate``); at case C (opened by the owner password alone) the opening
password of the original no longer opens the file extracted (it is replaced by the owner one).
Expected (recipe 16, head: the password of the original file give the same rights, none is drawn
at random nor put in place of the other; the save of step 16 does it): the file extracted opens
with the opening password of the original, with its rights, and the owner password of the
original gives bit 4; or the extract is refused.
"""

from __future__ import annotations

import pymupdf
import pytest

from app.engine import document, pages

OPEN_PW = "Ouv3rt-Ext16"
OWNER_PW = "Dr0its-Ext16"
GIVEN = {"B": OPEN_PW, "C": OWNER_PW}


class Precondition(Exception):
    """The setting of the test did not happen (not the defect)."""


def _protected(tmp_path):
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page().insert_text((72, 100), f"Page {n + 1}", fontsize=14)
    path = tmp_path / "contrat.pdf"
    path.write_bytes(doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=OPEN_PW,
                                 owner_pw=OWNER_PW, permissions=pymupdf.PDF_PERM_PRINT))
    doc.close()
    return path


def _answers(data: bytes) -> dict:
    out = {}
    for pw in (OPEN_PW, OWNER_PW):
        with pymupdf.open(stream=data, filetype="pdf") as d:
            out[pw] = d.authenticate(pw)
    return out


@pytest.mark.parametrize("case", ["B", "C"])
def test_extract_keeps_the_passwords_of_the_original(tmp_path, case):
    original = _protected(tmp_path)
    data = original.read_bytes()
    before = _answers(data)
    if not (before[OPEN_PW] & 2 and not before[OPEN_PW] & 4 and before[OWNER_PW] & 4):
        raise Precondition(f"the original does not have two distinct passwords: {before}")
    document.open_path(str(original), password=GIVEN[case])
    target = tmp_path / "extrait.pdf"
    try:
        pages.extract([0], str(target))
    except document.DocumentError as refused:  # a refusal is a conforming answer
        assert not target.exists(), refused.code
        assert original.read_bytes() == data
        return
    after = _answers(target.read_bytes())
    assert after[OPEN_PW] & 2 and after[OWNER_PW] & 4, (
        f"case {case}: authenticate on the extract gives {after} "
        f"(original {before}): a password of the original was replaced")
    # step 20 (B13, recipe point 13): the rights at the opening password and the original kept
    with pymupdf.open(target) as part, pymupdf.open(original) as source:
        assert part.authenticate(OPEN_PW) and source.authenticate(OPEN_PW)
        assert part.permissions == source.permissions and part.page_count == 1
        assert "Page 1" in part[0].get_text()
    assert original.read_bytes() == data
