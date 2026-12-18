"""PDF forms of step 43 (recette 43): forms that carry /NeedAppearances true.

« The flag » is ``/NeedAppearances true`` in /AcroForm. The corpus is made of the
forms built by the fixtures of steps 03, 08, 25, 29 and 30, the flag forced on
each, plus two of this step: a form whose fields have no appearance at all, and a
form protected by an opening password. Nothing binary is kept in git.

« The file as it is » is the same PDF opened by the engine without settling: inside
``world(settled=False)`` ``document`` sees no flag at all (nothing settled, nothing raised
again by ``copy_of``), which is the code path of before step 43.

The rule of every comparison of the two worlds (B01, B02 of step 43): a world is played
whole inside ``world(settled)``, from the opening through the gesture, the writer and the
reading of the images, never only around the opening (undo, redo, « Préparer » and the
writers that open the file they write go through ``document._reopen`` or ``open_bytes``,
which settle again outside of the block). ``images()`` checks, just before it reads them,
that the open document is still the one of its world; a world that reads a written file
instead calls ``check_world()`` itself.
"""

from __future__ import annotations

import contextlib
import pathlib

import pymupdf

from fixtures import e03_pdfs, e08_formulaires_pdfs, e25_m2_pdfs, e29_pdfs, e30_pdfs

_mu = pymupdf.mupdf
USER_PASSWORD = "lecture-e43"
OWNER_PASSWORD = "proprietaire-e43"
HUMAN_FORM = pathlib.Path("echantillons") / "liens" / "formulaire-v3.pdf"


def _form(doc: pymupdf.Document):
    form = _mu.pdf_dict_getp(_mu.pdf_trailer(pymupdf._as_pdf_document(doc)), "Root/AcroForm")
    return form if form.m_internal and _mu.pdf_is_dict(form) else None


def flag_of(doc: pymupdf.Document) -> bool | None:
    """The flag of ``doc``: True, False, or None when the form has no such entry."""
    form = _form(doc)
    if form is None:
        return None
    value = _mu.pdf_dict_gets(form, "NeedAppearances")
    return bool(_mu.pdf_to_bool(value)) if value.m_internal and _mu.pdf_is_bool(value) else None


def flag_of_bytes(data: bytes, password: str | None = None) -> bool | None:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            assert doc.authenticate(password or "")
        return flag_of(doc)


def flagged(data: bytes, password: str | None = None) -> bytes:
    """``data`` with the flag raised in its /AcroForm (protection kept as it is)."""
    doc = pymupdf.open(stream=data, filetype="pdf")
    encrypted = bool(doc.is_encrypted or doc.needs_pass or (doc.metadata or {}).get("encryption"))
    if doc.needs_pass:
        assert doc.authenticate(password or "")
    form = _form(doc)
    assert form is not None, "a form of the corpus has no /AcroForm"
    _mu.pdf_dict_put_bool(form, _mu.pdf_new_name("NeedAppearances"), 1)
    out = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_KEEP) if encrypted else doc.tobytes()
    doc.close()
    return out


def no_appearance_form() -> bytes:
    """Fields of each sort without any /AP: two text fields (one multiline, filled), a
    combo box with a value and a list box, on a page turned 90 degrees and on a
    straight one. Only a reader that redraws them shows them."""
    doc = pymupdf.open()
    for rotation in (0, 90):
        page = doc.new_page(width=595, height=842)
        page.insert_text((50, 40), f"Champs sans apparence, page tournee de {rotation}", fontsize=11)
        n = page.number
        e08_formulaires_pdfs._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"nom{n}", (50, 60, 300, 80),
                                     field_value="Dupont")
        e08_formulaires_pdfs._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"note{n}", (50, 90, 300, 150),
                                     field_value="ligne une\nligne deux",
                                     field_flags=pymupdf.PDF_TX_FIELD_IS_MULTILINE)
        e08_formulaires_pdfs._widget(page, pymupdf.PDF_WIDGET_TYPE_COMBOBOX, f"ville{n}", (50, 170, 250, 190),
                                     choice_values=["Paris", "Lyon"], field_value="Lyon")
        e08_formulaires_pdfs._widget(page, pymupdf.PDF_WIDGET_TYPE_LISTBOX, f"choix{n}", (50, 200, 250, 260),
                                     choice_values=["Rouge", "Vert", "Bleu"])
        page.set_rotation(rotation)
    for page in doc:
        for widget in page.widgets():
            doc.xref_set_key(widget.xref, "AP", "null")
    data = doc.tobytes()
    doc.close()
    return data


def user_protected_form() -> bytes:
    """The form « of another software » of step 29 behind an opening password."""
    doc = pymupdf.open(stream=e29_pdfs.other_software_form(), filetype="pdf")
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=USER_PASSWORD,
                       owner_pw=OWNER_PASSWORD, permissions=-1)
    doc.close()
    return data


def big_form() -> bytes:
    """30 pages and 1 500 fields, the flag raised: on each page 50 text fields of one widget
    each, filled and without appearance, in two columns of 25 (written object by object, in the
    way of the generator of step 25)."""
    doc = pymupdf.open()
    fields: list[int] = []
    annots: dict = {}
    for n in range(30):
        page = doc.new_page(width=595, height=842)
        mine = []
        for i in range(50):
            x0, y0 = 40 + 270 * (i % 2), 790 - 30 * (i // 2)
            xref = doc.get_new_xref()
            doc.update_object(xref, f"<</Type/Annot/Subtype/Widget/Rect[{x0} {y0} {x0 + 250} {y0 + 20}]"
                                    f"/P {page.xref} 0 R/F 4/FT/Tx/T(p{n}_c{i})/V(Valeur {n} {i})"
                                    f"/DA(/Helv 10 Tf 0 g)>>")
            mine.append(xref)
        fields += mine
        annots[n] = mine
    return flagged(e25_m2_pdfs._finish(doc, annots, fields))


def corpus() -> list[tuple[str, bytes, str | None]]:
    """(name, bytes with the flag, opening password) for each form of the corpus."""
    made = [
        ("e03_formulaire", e03_pdfs.form_pdf(), None),
        ("e03_hybride_xfa", e03_pdfs.hybrid_pdf(), None),
        ("e08_tableau", e08_formulaires_pdfs.table_pdf(), None),
        ("e08_tous_types", e08_formulaires_pdfs.kinds_pdf(), None),
        ("e08_tourne", e08_formulaires_pdfs.rotated_pdf(), None),
        ("e08_lecture_seule", e08_formulaires_pdfs.readonly_pdf(), None),
        ("e08_signature", e08_formulaires_pdfs.signature_pdf(), None),
        ("e08_bouton", e08_formulaires_pdfs.button_pdf(), None),
        ("e08_javascript", e08_formulaires_pdfs.javascript_pdf(), None),
        ("e25_radios_jumeaux", e25_m2_pdfs.twin_radio_fields(), None),
        ("e25_deux_pages", e25_m2_pdfs.text_two_pages("Dupont", False), None),
        ("e25_grand", e25_m2_pdfs.large_form(pages=3), None),
        ("e25_parent_cyclique", e25_m2_pdfs.cyclic_parent(), None),
        ("e29_autre_logiciel", e29_pdfs.other_software_form(), None),
        ("e29_xfa", e29_pdfs.xfa_form(), None),
        ("e29_protege_restrictions", e29_pdfs.protected_form(), None),
        ("e30_formats", e30_pdfs.format_fields(), None),
        ("e30_tabulation", e30_pdfs.tabs_form("R"), None),
        ("e43_sans_apparence", no_appearance_form(), None),
        ("e43_protege_ouverture", user_protected_form(), USER_PASSWORD),
    ]
    return [(name, flagged(data, password), password) for name, data, password in made]


def human_form() -> pathlib.Path | None:
    """The form of the human (ignored by git), looked for from the root of this copy up to
    the main repository; None when it is absent. It is only ever read."""
    here = pathlib.Path(__file__).resolve().parents[2]
    for folder in (here, *here.parents):
        candidate = folder / HUMAN_FORM
        if candidate.is_file():
            return candidate
    return None


_world: list[bool] = []  # the worlds open, innermost last (True: settled)
_settlings: list[int] = []  # settlings seen inside a world of reference


def _sees_no_flag(doc) -> bool:
    return False


@contextlib.contextmanager
def world(settled: bool):
    """Play the block in one world: settled (the engine of step 43) or « the file as it is »
    (no flag seen at any opening or reopening, and any settling recorded as a fault)."""
    from app.engine import document
    if settled:
        _world.append(True)
        try:
            yield
        finally:
            _world.pop()
        return
    real_needs, real_freeze = document._needs_appearances, document._freeze

    def freeze(doc):
        _settlings.append(1)
        real_freeze(doc)

    document._needs_appearances, document._freeze = _sees_no_flag, freeze
    _world.append(False)
    _settlings.clear()
    try:
        yield
    finally:
        _world.pop()
        document._needs_appearances, document._freeze = real_needs, real_freeze


def check_world() -> None:
    """Inside a world, the open document is still the one of that world: in the world of
    reference the patch is still in place and the engine never settled anything since the
    block began; in the settled world the open document does not carry the flag. Outside of
    any world, nothing is checked.

    The flag of the world of reference is no proof by itself: the code of before lowers it
    when « Préparer » creates a field (PyMuPDF ``Page.add_widget`` calls
    ``need_appearances(False)``) and drops it with /AcroForm on a selection of pages."""
    if not _world:
        return
    from app.engine import document
    if _world[-1]:
        with document.locked() as doc:
            flag = flag_of(doc)
        assert flag is not True, "the settled world shows a document that carries the flag"
    else:
        assert document._needs_appearances is _sees_no_flag, "the world of reference lost its patch"
        assert not _settlings, f"the world of reference was settled {len(_settlings)} time(s)"


def images(page_count: int | None = None) -> list[bytes]:
    """The PNG of each page of the open document at zoom 2, the path the page follows; for a
    page that cannot be drawn, the error, so that both worlds are compared on it too."""
    from app.engine import document
    check_world()
    count = document.info()["page_count"] if page_count is None else page_count
    out = []
    for i in range(count):
        try:
            out.append(document.render_png(i, 2))
        except Exception as exc:  # noqa: BLE001  a page the file as it is cannot draw either
            out.append(f"{type(exc).__name__}: {exc}")
    return out


def walk(doc: pymupdf.Document) -> None:
    """One walk over the pages: each page loaded, as the page list and the images do."""
    for i in range(doc.page_count):
        doc[i].rect


TRIES = 3


def holds_once_in_three(measure) -> None:
    """Assert a ratio of durations that ``measure`` takes, ``(holds, message)``, retried up to
    ``TRIES`` times: the test fails only when every try misses. A load from another suite on the
    shared PC makes one try miss now and then (B17 at 0.97 against 0.95, 2026-11-28); a real loss
    of the gain (the redraw back at each load) makes all of them miss. Preconditions stay asserts
    inside ``measure``, outside of the retry."""
    misses = []
    for _ in range(TRIES):
        holds, message = measure()
        if holds:
            return
        misses.append(message)
    raise AssertionError(f"{TRIES} tries missed: " + "; ".join(misses))


def _one_send_opener():
    """An opener of urllib whose request leaves in one send, headers and body together.

    ``http.client`` sends the headers, then the body, and urllib asks for ``Connection: close``:
    a route that reads no body (undo, redo) answers on the headers alone and uvicorn closes the
    connection; a body sent after that close is answered by a reset of Windows, which throws
    away the answer already received (ConnectionResetError or ConnectionAbortedError, seen once
    in a suite on 2026-11-28, 1 call of 40 under load on 2026-11-29). The page is not concerned:
    it keeps its connections open."""
    import http.client
    import urllib.request

    class WholeRequest(http.client.HTTPConnection):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._parts = []

        def send(self, data):
            self._parts.append(bytes(data))

        def getresponse(self):
            whole, self._parts = b"".join(self._parts), []
            super().send(whole)
            return super().getresponse()

    class Handler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(WholeRequest, req)

    return urllib.request.build_opener(Handler)


def call(server, path: str, body=None):
    """(status, answer) of one call of the page to the server ``server``."""
    import json
    import urllib.error
    import urllib.request
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(server.url + path, data=data, method="GET" if body is None else "POST",
                                 headers={**server.headers(), "Content-Type": "application/json"})
    try:
        with _one_send_opener().open(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if r.headers.get_content_type() == "application/json" else raw)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw[:200]
