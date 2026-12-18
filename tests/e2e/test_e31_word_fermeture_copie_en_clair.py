"""Step 31, point 14: closing the window during « PDF vers Word » leaves no clear copy, with
the end of step 31.

Same guarantee as tests/e2e/test_e02_word_fermeture_copie_en_clair.py (step 02, point 8), on
the end that the window has since step 31: the server and the engine run in the child
``python -P -m app --serve 0 --child``; when the window is closed, it closes the standard input
of the child, which gives the document 10 s, then ends its process (``os._exit``), the
conversion still running or not. TMP and TEMP point to a folder of the test, so the leftovers
are this test's own.

Expected: once the child has ended, no file of the temporary folder holds the document in clear.
"""

from __future__ import annotations

import threading
import time

import pymupdf

from test_e31_moteur import Child, Precondition


def _protected_pdf() -> bytes:
    pdf = pymupdf.open()
    for i in range(400):
        page = pdf.new_page()
        for line in range(30):
            page.insert_text((50, 50 + line * 24), f"ligne {line} page {i} confidentiel", fontsize=11)
    return pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u-pass", owner_pw="o-pass")


def _plain(path) -> bytes:
    """The text of a PDF left behind when it opens without password, else its raw bytes."""
    data = path.read_bytes()
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        return data
    try:
        if doc.needs_pass:
            return b""
        return "".join(page.get_text() for page in doc).encode()
    finally:
        doc.close()


def test_closing_the_window_during_pdf_to_word_leaves_no_clear_copy(tmp_path):
    temp = tmp_path / "TEMP"
    out = tmp_path / "out"
    temp.mkdir()
    out.mkdir()
    child = Child(tmp_path, TMP=str(temp), TEMP=str(temp))
    try:
        with child.client(timeout=600) as api:
            r = api.post("/api/document/open-file",
                         files={"file": ("secret.pdf", _protected_pdf(), "application/pdf")},
                         data={"password": "u-pass"})
            assert r.status_code == 200 and r.json().get("encrypted") is True, r.text
            done = threading.Event()

            def convert():
                try:
                    api.post("/api/convert/pdf-to-word", json={"path": str(out / "secret.docx")})
                except Exception:  # noqa: BLE001 - cut by the end of the child
                    pass
                finally:
                    done.set()

            threading.Thread(target=convert, daemon=True).start()
            time.sleep(3)
            # precondition: the conversion of 400 pages (minutes) runs when the window closes
            if done.is_set():
                raise Precondition("the conversion ended before the window was closed")
            child.proc.stdin.close()  # what the window does when it is closed
            assert child.proc.wait(timeout=30) == 0
    finally:
        child.close()
    clear = [p.name for p in temp.iterdir() if p.is_file() and b"confidentiel" in _plain(p)]
    assert not clear, f"clear copy of the protected PDF left in the temporary folder: {clear}"
