"""Categories of the step 03 security pass (B08, B09, B11 to B13), beyond the gesture of each red test.

B09: no field write reaches a document other than the one it was typed for, whatever
the way the document changed (another document opened by the API behind the page,
the native Editor._openPath, an undo). The server refuses a write whose doc_token is
not the one of the open document; the page writes a pending value into its own
document first, or never carries it over, and says so.
B08: every form of network path is refused by the route at once, with its code.
B11 and B13: a truncated image or one declaring too many pixels is refused by both routes.
B12: a lone surrogate in any string input of the routes gets a coded error, never a 500.
"""

from __future__ import annotations

import time
from pathlib import Path

import httpx
import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e03_pdfs


def _form_b() -> bytes:
    """The same form with its field "nom" renamed "iban": same objects, same xrefs."""
    doc = pymupdf.open(stream=e03_pdfs.form_pdf(), filetype="pdf")
    widget = next(w for w in doc[0].widgets() if w.field_name == "nom")
    kind, parent = doc.xref_get_key(widget.xref, "Parent")
    doc.xref_set_key(int(parent.split()[0]) if kind == "xref" else widget.xref, "T", "(iban)")
    data = doc.tobytes()
    doc.close()
    return data


def _open_bytes(client, data, name):
    r = client.post("/api/document/open-file", data={"discard": "true"},
                    files={"file": (name, data, "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()


def _fields(client):
    return client.get("/api/overlay/fields").json()


def _field(client, name):
    return next(f for f in _fields(client)["fields"] if f["name"] == name)


# ---- B09 by the API ---------------------------------------------------------------

def test_field_write_with_the_token_of_a_previous_document_is_refused(server):
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        _open_bytes(client, e03_pdfs.form_pdf(), "a.pdf")
        nom = _field(client, "nom")
        token_a = _fields(client)["doc_token"]
        _open_bytes(client, _form_b(), "b.pdf")
        token_b = _fields(client)["doc_token"]
        assert token_b != token_a and _field(client, "iban")["xref"] == nom["xref"]  # precondition
        body = {"page": nom["page"], "xref": nom["xref"], "value": "Jeanne Martin"}
        stale = client.post("/api/overlay/field", json={**body, "doc_token": token_a})
        missing = client.post("/api/overlay/field", json=body)
        info = client.get("/api/document").json()
        iban = _field(client, "iban")
        # Positive control: the token of b.pdf writes into b.pdf.
        ok = client.post("/api/overlay/field", json={**body, "value": "FR76", "doc_token": token_b})
    assert (stale.status_code, stale.json()["error"]) == (409, "stale_document")
    assert (missing.status_code, missing.json()["error"]) == (400, "invalid_input")
    assert iban["value"] == "" and info["can_undo"] is False
    assert ok.status_code == 200 and ok.json()["undo_label"] == "Remplissage d'un champ"


def test_field_write_typed_before_an_undo_is_refused(server):
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        _open_bytes(client, e03_pdfs.form_pdf(), "a.pdf")
        nom, token = _field(client, "nom"), _fields(client)["doc_token"]
        body = {"page": nom["page"], "xref": nom["xref"], "doc_token": token}
        assert client.post("/api/overlay/field", json={**body, "value": "un"}).status_code == 200
        assert _fields(client)["doc_token"] == token  # a write keeps the token
        assert client.post("/api/document/undo").status_code == 200
        r = client.post("/api/overlay/field", json={**body, "value": "deux"})
        value = _field(client, "nom")["value"]
        can_redo = client.get("/api/document").json()["can_redo"]
    assert (r.status_code, r.json()["error"]) == (409, "stale_document")
    assert value == "" and can_redo is True  # nothing written, the redo stack kept


# ---- B09 by the page ----------------------------------------------------------------

def _type_in_nom(page, ui):
    ui.open_bytes(page, "formulaire-a.pdf", e03_pdfs.form_pdf())
    ui.wait_open(page, "formulaire-a.pdf", 2)
    ui.open_task(page, "Formulaire")
    panel = page.locator("#panel-form")
    panel.get_by_label("nom").click()
    page.keyboard.type("Jeanne Martin")
    expect(panel.get_by_label("nom")).to_have_value("Jeanne Martin")
    return panel


@pytest.mark.parametrize("rebuilt", [True, False], ids=["panel-rebuilt", "panel-not-rebuilt"])
def test_document_changed_behind_the_page_receives_nothing(page, server, ui, rebuilt):
    panel = _type_in_nom(page, ui)
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        _open_bytes(client, _form_b(), "formulaire-b.pdf")  # another way to open, unknown to the page
    if rebuilt:
        page.evaluate("Editor.refresh()")
        expect(panel.get_by_label("iban")).to_be_visible()
        expect(page.locator(".message").last).to_contain_text("saisissez de nouveau")
        panel.get_by_label("iban").focus()
    page.keyboard.press("Tab")
    page.wait_for_timeout(800)
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        info = client.get("/api/document").json()
        iban = _field(client, "iban")
    assert info["name"] == "formulaire-b.pdf"
    assert iban["value"] == "" and info["can_undo"] is False, (iban, info["undo_label"])
    expect(page.locator(".message").last).to_contain_text("saisissez de nouveau")


def test_native_open_path_writes_the_pending_value_into_its_own_document(page, server, ui, tmp_path):
    target = tmp_path / "formulaire-b.pdf"
    target.write_bytes(_form_b())
    questions = []
    page.on("dialog", lambda d: (questions.append(d.message), d.accept()))
    panel = _type_in_nom(page, ui)
    page.evaluate("(p) => Editor._openPath(p)", str(target))
    ui.wait_open(page, "formulaire-b.pdf", 2)
    ui.open_task(page, "Formulaire")
    expect(panel.get_by_label("iban")).to_be_visible()
    page.keyboard.press("Tab")
    page.wait_for_timeout(800)
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        info = client.get("/api/document").json()
        iban = _field(client, "iban")
    # a.pdf got its value first, so leaving it asked the question of the unsaved changes.
    assert questions and "modifications non enregistrées" in questions[0]
    assert iban["value"] == "" and info["can_undo"] is False, (iban, info["undo_label"])


# ---- B08 by the route ---------------------------------------------------------------

# Since 2026-11-21 a share is read where it is (decision of the human); the device
# namespace stays refused at once, before any access.
@pytest.mark.parametrize("path", [r"\\.\UNC\hote-e03\partage\s.png", r"\\.\pipe\e03",
                                  r"\\?\GLOBALROOT\Device\e03\s.png", r"\\hote-e03"])
def test_device_path_refused_at_once(server, path):
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=30) as client:
        start = time.perf_counter()
        r = client.post("/api/overlay/image-path", json={"path": path})
        took = time.perf_counter() - start
    assert (r.status_code, r.json()["error"]) == (400, "invalid_input")
    assert took < 0.5, took


def test_no_message_of_the_old_network_refusal():
    text = (Path(__file__).resolve().parents[2] / "app" / "static" / "overlay.js").read_text(encoding="utf-8")
    assert "network_path" not in text
    assert "image_too_many_pixels:" in text and "stale_document:" in text


# ---- B11 and B13 by both routes -------------------------------------------------------

def _bomb() -> bytes:
    import struct
    import zlib
    ihdr = struct.pack(">IIBBBBB", 9000, 9000, 1, 0, 0, 0, 0)
    chunk = struct.pack(">I", 13) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk


@pytest.mark.parametrize("data, code", [
    (_bomb(), "image_too_many_pixels"),
    (e03_pdfs.jpeg_image()[:-10], "not_image"),
    (e03_pdfs.jpeg_image()[:300], "not_image"),
    (e03_pdfs.png_alpha()[:-5], "not_image")], ids=["bomb", "jpeg-end", "jpeg-half", "png-end"])
def test_image_refused_by_bytes_and_by_path(server, tmp_path, data, code):
    path = tmp_path / "image.png"
    path.write_bytes(data)
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        by_bytes = client.post("/api/overlay/image-file", files={"file": ("s.png", data, "image/png")})
        by_path = client.post("/api/overlay/image-path", json={"path": str(path)})
    for r in (by_bytes, by_path):
        assert (r.status_code, r.json()["error"]) == (400, code), r.text[:200]


# ---- B12: every string input -------------------------------------------------------------

LONE = "\\ud800"
CASES = {
    "text": ("/api/overlay/text", '{"page":0,"x":100,"y":100,"text":"a%sb","font":"helv","size":12,"color":"#000000"}'),
    "font": ("/api/overlay/text", '{"page":0,"x":100,"y":100,"text":"ab","font":"helv%s","size":12,"color":"#000000"}'),
    "color": ("/api/overlay/text", '{"page":0,"x":100,"y":100,"text":"ab","font":"helv","size":12,"color":"#00000%s"}'),
    "key": ("/api/overlay/text", '{"page":0,"x":100,"y":100,"text":"ab","font":"helv","size":12,"color":"#000000","%s":1}'),
    "image": ("/api/overlay/image", '{"page":0,"rect":[10,10,60,60],"image":"%s"}'),
    "path": ("/api/overlay/image-path", '{"path":"C:/x%s.png"}'),
    "value": ("/api/overlay/field", '{"page":0,"xref":XREF,"value":"a%sb","doc_token":"TOKEN"}'),
    "token": ("/api/overlay/field", '{"page":0,"xref":XREF,"value":"ab","doc_token":"%s"}'),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_lone_surrogate_in_any_string_gets_a_coded_error(server, case):
    route, template = CASES[case]
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        _open_bytes(client, e03_pdfs.form_pdf(), "f.pdf")
        nom, token = _field(client, "nom"), _fields(client)["doc_token"]
        template = template.replace("XREF", str(nom["xref"])).replace("TOKEN", token)
        revision = client.get("/api/document").json()["revision"]
        r = client.post(route, content=template % LONE, headers={"Content-Type": "application/json"})
        info = client.get("/api/document").json()
    assert 400 <= r.status_code < 500, (r.status_code, r.text[:200])
    assert r.json()["error"] == "invalid_input", r.text[:200]
    assert info["revision"] == revision and info["can_undo"] is False
