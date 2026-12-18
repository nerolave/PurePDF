"""Step 69, ergonomics pass of the closing: once the JavaScript of a form is allowed, the script of
the document (name tree Names/JavaScript, run at the opening) runs again at every field typed.

Since the fix of B14 (every ``document.apply`` puts MuPDF's JavaScript off, ``before_apply``), a
field written turns the JavaScript on again (``after_field`` -> ``activate``), and ``activate``
runs every script of the document once more. On ``main`` (before the step) the script of the
document ran once, at the choice « Activer les calculs ». Here a form whose script of the document
counts its runs in a field and says « Bienvenue dans le formulaire »: after three fields typed, the
counter says 4 and « Messages » shows the welcome four times. A script of the document that sets
up its fields (as many forms do) so erases what the user typed at each field.

Expected: the script of the document runs once for the opening, whatever the number of fields
typed after the choice: the counter stays at 1 and the message of the PDF is told once at most.
"""

from __future__ import annotations

import time

import pymupdf
from playwright.sync_api import expect

from fixtures import e68_pdfs as f

COUNTER = "ecart_b5_l1_inv1"
WELCOME = "Bienvenue dans le formulaire"


def _lit(code: str) -> str:
    return "(" + code.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def _form() -> bytes:
    """The three calculations of the form of the human, plus a script of the document that counts
    its runs in a field and says a welcome (an interaction: no output, the banner stays normal)."""
    doc = pymupdf.open("pdf", f.human_scripts_pdf())
    action = doc.get_new_xref()
    code = ('var k=this.getField("%s"); k.value = String(Number(k.value||0)+1);'
            'app.alert("%s");' % (COUNTER, WELCOME))
    doc.update_object(action, "<< /S /JavaScript /JS %s >>" % _lit(code))
    doc.xref_set_key(doc.pdf_catalog(), "Names", f"<< /JavaScript << /Names [ (init) {action} 0 R ] >> >>")
    return doc.tobytes()


def _value(page, name):
    fields = page.evaluate("() => Editor.api('/api/overlay/fields')")["fields"]
    got = [x["value"] for x in fields if x["name"] == name]
    assert len(got) == 1, [x["name"] for x in fields]
    return got[0]


def _until(check, what, timeout=10.0):
    deadline = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < deadline, what + " never came"
        time.sleep(0.1)


def test_the_script_of_the_document_runs_once_not_at_every_field_typed(page, ui):
    ui.open_bytes(page, "bienvenue.pdf", _form())
    ui.wait_open(page, "bienvenue.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer .e08f-field').length > 5")
    page.wait_for_function("() => window.EditorJavascript.state() && window.EditorJavascript.state().open_id")
    page.evaluate("""() => { window.__told = []; const notify = Editor.notify;
        Editor.notify = (kind, text) => { window.__told.push(String(text)); return notify(kind, text); }; }""")
    banner = page.locator("#js-banner")
    banner.get_by_role("button", name="Activer les calculs").click()
    expect(banner).to_be_hidden()
    # the decor, read apart: allowed, the script of the document ran once at the choice
    assert page.evaluate("() => Editor.api('/api/javascript').then((r) => r.allowed)") is True
    assert _value(page, COUNTER) == "1"
    for name, value in (("produit_b4_l1", "2"), ("produit_b4_l2", "3"), ("produit_b4_l3", "1500")):
        field = page.locator("#form-layer").get_by_label(name, exact=True)
        field.fill(value)
        field.press("Tab")
        _until(lambda: _value(page, name) == value, f"{name} written")
    # the calculation ran: the typing was taken by the JavaScript turned on again
    _until(lambda: _value(page, "produit_b4_l4") != "", "the product calculated")
    page.wait_for_timeout(500)
    told = page.evaluate("(n) => window.__told.filter((t) => t.includes(n)).length", WELCOME)
    runs = _value(page, COUNTER)
    assert runs == "1" and told <= 1, (
        f"the script of the document ran {runs} times and « {WELCOME} » was told {told} times "
        f"for three fields typed after « Activer les calculs »")
