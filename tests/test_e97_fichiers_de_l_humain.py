"""Step 97: the files of the user, written or refused at once, and what is typed never lost.

33/B17 (a folder that refuses the write), 33/B19 (the namespace of the devices), 79/B12 (a list of
signatures saved by the Notepad), 77/B05 (an installer replaced by a newer one), 25/B101 (a field
without a name), 25/B91 (no-break spaces pasted), 25/B87 (the check of a JPEG).
79/B08 and 79/B11 have their own files, whose marks « expected to fail » went with this step.
"""

from __future__ import annotations

import base64
import getpass
import json
import os
import subprocess
import sys
import threading

import pymupdf
import pytest

from app import mise_a_jour
from app.engine import document, overlay, pages, selection
from app.engine.document import DocumentError
from app.routes import signature_gardee
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401
from test_e77_mise_a_jour import NEXT, _fresh_process, _ready, server  # noqa: F401
from test_e77_outils import installer_bytes, publish, source

windows = pytest.mark.skipif(sys.platform != "win32", reason="a rule of Windows")


def _pdf(text: str = "Bonjour") -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), text)
    return doc.tobytes()


def _account() -> str:
    return os.environ.get("USERDOMAIN", ".") + chr(92) + getpass.getuser()


def _icacls(folder, *args: str) -> None:
    subprocess.run(["icacls", str(folder), *args], check=True, capture_output=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)


@pytest.fixture
def denied(tmp_path):
    """A real folder where Windows refuses to this account the creation of a file."""
    folder = tmp_path / "interdit"
    folder.mkdir()
    who = _account()
    _icacls(folder, "/deny", f"{who}:(WD)")
    try:
        yield folder
    finally:
        _icacls(folder, "/remove:d", who)


def _in_time(fn, folder, seconds: float = 20.0):
    """What ``fn`` raised, or a failure when it did not come back (the folder is then opened
    again, which ends the endless tries)."""
    found = []

    def run():
        try:
            fn()
            found.append(None)
        except BaseException as exc:  # noqa: BLE001
            found.append(exc)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(seconds)
    came_back = bool(found)
    if not came_back:
        _icacls(folder, "/remove:d", _account())
        thread.join(seconds)
    assert came_back, "the write never came back"
    return found[0]


@windows
def test_a_save_in_a_folder_that_refuses_the_write_answers_at_once(denied):
    document.open_bytes(_pdf(), name="a.pdf")
    try:
        with pytest.raises(PermissionError):
            (denied / "essai.txt").write_text("x")  # precondition: the refusal is the one of Windows
        error = _in_time(lambda: document.save(str(denied / "b.pdf")), denied)
        assert isinstance(error, DocumentError) and error.code == "save_failed"
        error = _in_time(lambda: pages.write_atomic(str(denied / "b.png"), lambda tmp: None), denied)
        assert isinstance(error, DocumentError) and error.code == "write_failed"
        assert list(denied.iterdir()) == []
        assert document.info()["open"]
    finally:
        document.close()


@windows
@pytest.mark.parametrize("folder", ["\\\\.\\pipe", "//./pipe", "\\\\?\\pipe"])
def test_a_path_of_the_devices_is_refused_as_no_folder(folder):
    document.open_bytes(_pdf(), name="a.pdf")
    try:
        for write in (lambda: document.save(folder + "\\e97.pdf"),
                      lambda: pages.check_target(folder + "\\e97.png", ".png"),
                      lambda: selection.save_image(0, 0, folder + "\\e97.png")):
            with pytest.raises(DocumentError) as refused:
                write()
            assert refused.value.status < 500
        with pytest.raises(DocumentError) as refused:
            document.save(folder + "\\e97.pdf")
        assert refused.value.code == "folder_not_found"
    finally:
        document.close()


@windows
def test_the_long_form_of_a_drive_is_still_a_folder(tmp_path):
    assert document.is_folder(str(tmp_path)) and document.is_folder("\\\\?\\" + str(tmp_path))
    assert not document.is_folder(str(tmp_path / "absent"))
    assert not document.is_folder("\\\\.\\" + str(tmp_path))


# ---- the kept signatures ---------------------------------------------------------------------

def _url(shade: int) -> str:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 20), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(10, 5, 40, 15), (shade, 30, 30, 255))
    return "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")


def _keep(shade: int, name: str) -> None:
    signature_gardee.keep({"kind": "draw", "width": 100, "height": 30, "png": _url(shade), "name": name})


def test_a_list_saved_with_a_byte_order_mark_loses_no_signature(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "prefs" / "preferences.json"))
    for shade, name in ((10, "Alice"), (100, "Zoé"), (200, "Chloé")):
        _keep(shade, name)
    for path in (signature_gardee.others_path(), signature_gardee.json_path()):
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    _keep(50, "David")
    names = {s["name"] for s in signature_gardee.get_list()["signatures"]}
    assert names == {"Alice", "Zoé", "Chloé", "David"}
    json.loads(signature_gardee.others_path().read_text(encoding="utf-8"))


def test_a_signature_renamed_then_put_in_the_first_place_keeps_its_new_name(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITEUR_PDF_PREFERENCES", str(tmp_path / "prefs" / "preferences.json"))
    _keep(10, "Alice")
    _keep(200, "Bob")

    def refused(temp, target):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as full:
        full.setattr(signature_gardee, "replace_flushed", refused)
        signature_gardee.forget_one("premiere")
    assert not signature_gardee.json_path().exists(), "precondition: the first place is empty"
    (bob,) = signature_gardee.get_list()["signatures"]
    signature_gardee.rename(bob["id"], {"name": "Robert"})
    assert signature_gardee.json_path().exists()
    assert [(s["id"], s["name"]) for s in signature_gardee.get_list()["signatures"]] == [(bob["id"], "Robert")]


# ---- the installer of a version replaced -----------------------------------------------------

def test_the_installer_of_a_version_replaced_leaves_the_disk(server, monkeypatch):  # noqa: F811
    src = source(server)
    monkeypatch.setattr(mise_a_jour, "SOURCE", src)
    path = _ready(server, src)
    mise_a_jour.check(src)
    assert path.exists() and mise_a_jour.status(src)["phase"] == "pret", "the same version stays ready"
    publish(server, "99.2", installer_bytes(300_000))
    mise_a_jour.check(src)
    assert not path.exists()
    assert "ready" not in mise_a_jour.read_state()
    assert mise_a_jour.status(src)["phase"] == "disponible"


# ---- what is typed ---------------------------------------------------------------------------

def _unnamed(title: str) -> tuple[bytes, int]:
    """A page with one text field alone, whose name is empty or missing."""
    doc = pymupdf.open()
    page = doc.new_page()
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<</Type/Annot/Subtype/Widget/FT/Tx{title}/V(Seul)/Rect[50 700 250 720]"
                            f"/DA(/Helv 11 Tf 0 g)/F 4/P {page.xref} 0 R>>")
    doc.xref_set_key(page.xref, "Annots", f"[{xref} 0 R]")
    doc.xref_set_key(doc.pdf_catalog(), "AcroForm",
                     f"<</Fields[{xref} 0 R]/DA(/Helv 0 Tf 0 g)/DR<</Font<</Helv<</Type/Font/Subtype/Type1"
                     "/BaseFont/Helvetica>>>>>>>>")
    return doc.tobytes(), xref


@pytest.mark.parametrize("title", ["/T()", ""])
@pytest.mark.parametrize("value", ["Isolé", ""])
def test_a_field_without_a_name_keeps_what_is_typed(title, value):
    data, xref = _unnamed(title)
    doc = pymupdf.open(stream=data)
    overlay.set_field(doc, 0, xref, value)
    again = pymupdf.open(stream=doc.tobytes())
    (field,) = overlay.list_fields(again)["fields"]
    assert (field["name"], field["value"]) == ("", value)
    kind, name = again.xref_get_key(xref, "T")
    assert (kind, name) == (("string", "") if title else ("null", "null"))
    if value:
        assert value in again[0].get_text("text", clip=again[0].rect) or value in next(again[0].widgets()).field_value


@pytest.mark.parametrize("space", ["\xa0", "\u202f"])
def test_a_no_break_space_pasted_is_written_in_helvetica(space):
    doc = pymupdf.open()
    doc.new_page()
    args = overlay.check_text(doc, 0, 72, 72, f"10{space}km{space}!", "helv", 12, "#000000")
    overlay.insert_text(doc, **args)
    assert doc[0].get_text().split() == ["10", "km", "!"]
    (font,) = {f[3] for f in doc[0].get_fonts()}
    assert "Helvetica" in font


def _ends_of_scans(data: bytes) -> list[int]:
    """The end of the coded data of each scan, by a walk byte after byte (the one before step 97)."""
    ends, i = [], 2
    while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] != 0xD9:
        marker = data[i + 1]
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
        if marker == 0xDA:
            start = i
            while i + 1 < len(data) and not (data[i] == 0xFF and data[i + 1] not in (0x00, 0xFF)
                                             and not 0xD0 <= data[i + 1] <= 0xD7):
                i += 1
            while i > start and data[i - 1] == 0xFF:
                i -= 1
            ends.append(i)
            while data[i:i + 2] == bytes([0xFF, 0xFF]):
                i += 1
    return ends


def test_the_probe_of_a_jpeg_goes_to_the_same_places_as_before():
    samples = bytes((x * y + c * 40) % 256 for y in range(200) for x in range(300) for c in range(3))
    data = pymupdf.Pixmap(pymupdf.csRGB, 300, 200, samples, False).tobytes("jpeg")
    assert bytes([0xFF, 0x00]) in data, "precondition: a stuffed byte in the coded data"
    half = data[: len(data) // 2].rstrip(bytes([0xFF]))
    for blob in (data, data[:-2] + bytes([0xFF, 0xFF]) + data[-2:], half, half + data[-2:], data[:-1]):
        ends = _ends_of_scans(blob)
        assert ends
        wanted = b"".join(blob[a:b] + overlay._PROBE for a, b in zip([0, *ends], ends)) + blob[ends[-1]:]
        assert overlay._probed_jpeg(blob) == wanted
    overlay.release_image(overlay.load_image(data)["id"])
    with pytest.raises(DocumentError) as refused:
        overlay.load_image(half + data[-2:])
    assert refused.value.code == "not_image"
