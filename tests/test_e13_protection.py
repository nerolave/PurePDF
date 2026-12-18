"""Step 13, engine and API of the task « Protection »: points 1, 4 to 10 and 12 of the recipe.

« Relu » (read back) is done by PyMuPDF in a new process, from the file written
(``reread``). This file is a negative control of the step: without
``structure.write_settings`` it fails, it never skips.
"""

from __future__ import annotations

import json
import logging
import math
import re
import os
import subprocess
import sys

import httpx
import numpy as np
import pymupdf
import pytest

from app.engine import document, structure
from fixtures import e06_pdfs

P = e06_pdfs
OPEN_PW = "Ouvrir-13"
OWNER_PW = "Droits-13"
ALL = {"print": True, "copy": True, "modify": True, "annotate": True}
FLAGS = {
    "print": pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ,
    "copy": pymupdf.PDF_PERM_COPY,
    "modify": pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ASSEMBLE,
    "annotate": pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM,
}
EIGHT = sum(FLAGS.values())
WM_TEXT = "Brouillon éèàçù œ €"
TEXTS = ["Première page du rapport", "Deuxième page, rien dessus", "Troisième page tournée"]


def rev() -> int:
    return document.info()["revision"]


def refused(code: str, fn, *args, **kwargs):
    with pytest.raises(document.DocumentError) as err:
        fn(*args, **kwargs)
    assert err.value.code == code, (err.value.code, err.value.detail)
    return err.value


def three_pages() -> bytes:
    """Three pages: a plain one, a cropped one, a turned one (90 degrees), each with a line."""
    doc = pymupdf.open()
    for n, text in enumerate(TEXTS):
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 100), text, fontsize=14, fontname="helv")
        if n == 1:
            page.set_cropbox(pymupdf.Rect(40, 60, 520, 780))
        if n == 2:
            page.set_rotation(90)
    data = doc.tobytes()
    doc.close()
    return data


def open_file(tmp_path, data: bytes, password: str | None = None, name: str = "doc.pdf") -> str:
    path = tmp_path / name
    path.write_bytes(data)
    document.open_path(str(path), password=password, discard=True)
    return str(path)


def settings(opening="none", password=None, permissions=None, owner=None, current=None,
             watermark=None) -> dict:
    return {
        "opening": {"mode": opening, "password": password, "confirmation": password},
        "permissions": dict(permissions or ALL),
        "owner": None if owner is None else {"password": owner, "confirmation": owner},
        "current_owner_password": current,
        "watermark": watermark,
    }


def watermark(**over) -> dict:
    base = {"text": WM_TEXT, "size": 48, "color": "#c81e1e", "opacity": 30, "angle": 45,
            "pages": "all"}
    base.update(over)
    return base


_REREAD = r"""
import json, re, sys, pymupdf
path, tries, pw = sys.argv[1], json.loads(sys.argv[2]), sys.argv[3] or None
out = {"tries": {}}
for t in tries:
    with pymupdf.open(path) as d:
        out["tries"][t] = d.authenticate(t)
d = pymupdf.open(path)
out["needs_pass"] = bool(d.needs_pass)
if pw is not None:
    out["auth"] = d.authenticate(pw)
out["encryption"] = (d.metadata or {}).get("encryption") if not d.is_encrypted else "?"
out["permissions"] = d.permissions
out["texts"], out["opacity"] = [], []
if not d.is_encrypted:
    for p in d:
        out["texts"].append(p.get_text())
        kind, val = d.xref_get_key(p.xref, "Resources/ExtGState")
        if kind == "xref":
            val = d.xref_object(int(val.split()[0]), compressed=True)
        states = [] if kind == "null" else [d.xref_object(int(x), compressed=True)
                                            for x in re.findall(r"(\d+) 0 R", val)]
        out["opacity"].append(states)
print(json.dumps(out))
"""


def reread(path, password: str | None = None, tries=()) -> dict:
    """Read back the file written, in a new process."""
    run = subprocess.run([sys.executable, "-c", _REREAD, str(path), json.dumps(list(tries)),
                          password or ""], capture_output=True, text=True, encoding="utf-8",
                         timeout=120)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


# ---- point 1: no cracking --------------------------------------------------------------

def count_authenticate(monkeypatch) -> list:
    calls = []
    real = pymupdf.Document.authenticate

    def spy(self, password):
        calls.append(password)
        return real(self, password)

    monkeypatch.setattr(pymupdf.Document, "authenticate", spy)
    return calls


def test_unknown_opening_password_never_opens(tmp_path):
    path = tmp_path / "d.pdf"
    path.write_bytes(P.encrypted_distinct_pdf())
    refused("password_required", document.open_path, str(path))
    refused("wrong_password", document.open_path, str(path), password="faux")


def test_owner_password_needed_once_and_checked_against_the_file(tmp_path, monkeypatch):
    path = open_file(tmp_path, P.encrypted_distinct_pdf(), P.USER_PASSWORD)
    data = open(path, "rb").read()
    prot = structure.protection()
    assert prot["owner_password_needed"] and not prot["owner_password_known"]
    target = str(tmp_path / "out.pdf")
    refused("structure_owner_password_required", structure.write_settings,
            settings(), target, False, rev())
    calls = count_authenticate(monkeypatch)
    refused("structure_wrong_owner_password", structure.write_settings,
            settings(current="pas-le-bon"), target, False, rev())
    assert calls == ["pas-le-bon"]  # one try, the given one, never another
    assert not os.path.exists(target) and open(path, "rb").read() == data
    assert os.listdir(tmp_path) == ["doc.pdf"]
    calls.clear()
    structure.write_settings(settings(current=P.OWNER_PASSWORD), target, False, rev())
    assert P.OWNER_PASSWORD in calls[:1]
    back = reread(target)
    assert not back["needs_pass"] and back["encryption"] is None


def test_restrictions_only_unprotected_with_its_owner_password(tmp_path):
    path = open_file(tmp_path, P.restricted_pdf())
    prot = structure.protection()
    assert prot["restrictions_only"] and prot["owner_password_needed"]
    assert prot["permissions"] == {"print": True, "copy": False, "modify": False, "annotate": False}
    refused("structure_wrong_owner_password", structure.write_settings,
            settings(current="faux"), path, False, rev())
    structure.write_settings(settings(current=P.OWNER_PASSWORD), path, False, rev())
    back = reread(path)
    assert back["encryption"] is None and back["permissions"] & EIGHT == EIGHT
    assert structure.protection()["protected"] is False


def test_owner_opened_still_needs_the_current_password(tmp_path):
    # step 13, B02: the application knows the single password, it is asked all the same
    path = open_file(tmp_path, P.encrypted_same_pdf(), P.SAME_PASSWORD)
    assert not structure.protection()["owner_password_needed"]
    refused("structure_owner_password_required", structure.write_settings,
            settings(), path, False, rev())
    structure.write_settings(settings(current=P.SAME_PASSWORD), path, False, rev())
    assert reread(path)["encryption"] is None


# ---- point 4: the opening password -------------------------------------------------------

def test_new_opening_password(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.write_settings(settings("new", OPEN_PW), path, False, rev())
    back = reread(path, OPEN_PW, tries=["faux", OPEN_PW])
    assert back["needs_pass"] and back["tries"]["faux"] == 0 and back["tries"][OPEN_PW] == 6
    assert back["texts"][0].startswith(TEXTS[0])
    assert structure.protection()["has_opening_password"]


def test_none_and_keep(tmp_path):
    path = open_file(tmp_path, P.encrypted_same_pdf(), P.SAME_PASSWORD)
    other = str(tmp_path / "garde.pdf")
    structure.write_settings(settings("keep", current=P.SAME_PASSWORD), other, False, rev())
    back = reread(other, P.SAME_PASSWORD, tries=[P.SAME_PASSWORD])
    assert back["needs_pass"] and back["tries"][P.SAME_PASSWORD] == 6
    structure.write_settings(settings("none", current=P.SAME_PASSWORD), path, True, rev())
    assert reread(path)["needs_pass"] is False


def test_keep_refused_when_the_opening_password_is_unknown(tmp_path):
    open_file(tmp_path, P.encrypted_distinct_pdf(), P.OWNER_PASSWORD)
    assert not structure.protection()["user_password_known"]
    refused("structure_opening_unknown", structure.write_settings, settings("keep"),
            str(tmp_path / "x.pdf"), False, rev())


@pytest.mark.parametrize("pw,confirmation,code", [
    ("", "", "structure_bad_password"),
    ("a" * 41, "a" * 41, "structure_bad_password"),
    ("éèà", "éèà", "structure_bad_password"),
    ("abc", "abd", "structure_password_mismatch"),
])
def test_bad_new_password_refused_without_writing(tmp_path, pw, confirmation, code):
    path = open_file(tmp_path, three_pages())
    data = open(path, "rb").read()
    s = settings("new", pw)
    s["opening"]["confirmation"] = confirmation
    refused(code, structure.write_settings, s, path, False, rev())
    assert open(path, "rb").read() == data and os.listdir(tmp_path) == ["doc.pdf"]


def test_no_password_in_replies_nor_logs(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    path = open_file(tmp_path, three_pages())
    info = structure.write_settings(settings("new", OPEN_PW, {**ALL, "copy": False}, OWNER_PW),
                                    path, False, rev())
    text = json.dumps([info, structure.describe(), structure.protection(), document.info()],
                      ensure_ascii=False)
    assert OPEN_PW not in text and OWNER_PW not in text
    e = refused("structure_wrong_owner_password", lambda: (
        document.open_path(path, password=OPEN_PW, discard=True),
        structure.write_settings(settings("keep", current="Zz-faux-99"), path, False, rev())))
    assert "Zz-faux-99" not in e.detail
    assert OPEN_PW not in caplog.text and OWNER_PW not in caplog.text and "Zz-faux" not in caplog.text


# ---- points 5 and 6: the permissions and the owner password -----------------------------

@pytest.mark.parametrize("unchecked", [["print"], ["copy"], ["modify"], ["annotate"],
                                       ["print", "copy"], ["print", "copy", "modify", "annotate"]])
@pytest.mark.parametrize("opening", [OPEN_PW, None])
def test_permissions_written_exactly(tmp_path, unchecked, opening):
    path = open_file(tmp_path, three_pages())
    boxes = {k: k not in unchecked for k in ALL}
    mode = "new" if opening else "none"
    structure.write_settings(settings(mode, opening, boxes, OWNER_PW), path, False, rev())
    expected = sum(f for k, f in FLAGS.items() if boxes[k])
    back = reread(path, opening, tries=[OWNER_PW] + ([opening] if opening else []))
    assert back["needs_pass"] is bool(opening)
    assert back["permissions"] & EIGHT == expected
    assert back["permissions"] & pymupdf.PDF_PERM_ACCESSIBILITY
    assert back["tries"][OWNER_PW] & 4
    if opening:
        assert not back["tries"][opening] & 4
    assert structure.protection()["permissions"] == boxes


def test_owner_password_rules(tmp_path):
    path = open_file(tmp_path, three_pages())
    data = open(path, "rb").read()
    boxes = {**ALL, "print": False}
    refused("structure_owner_password_missing", structure.write_settings,
            settings("new", OPEN_PW, boxes), path, False, rev())
    refused("structure_owner_same", structure.write_settings,
            settings("new", OPEN_PW, boxes, OPEN_PW), path, False, rev())
    refused("structure_bad_password", structure.write_settings,
            settings("new", OPEN_PW, boxes, "é"), path, False, rev())
    assert open(path, "rb").read() == data


def test_all_checked_no_owner_password_asked(tmp_path):
    path = open_file(tmp_path, three_pages())
    # an owner password sent with every box checked is ignored: one password, as today
    structure.write_settings(settings("new", OPEN_PW, ALL, OWNER_PW), path, False, rev())
    back = reread(path, OPEN_PW, tries=[OPEN_PW, OWNER_PW])
    assert back["tries"][OPEN_PW] == 6 and back["tries"][OWNER_PW] == 0
    structure.write_settings(settings("none", current=OPEN_PW), path, False, rev())
    back = reread(path)
    assert back["needs_pass"] is False and back["encryption"] is None


# ---- points 7 and 8: the watermark ---------------------------------------------------------

def shown_spans(path, password=None):
    """Per page: the spans of the watermark text, their centre and direction as shown."""
    doc = pymupdf.open(path)
    if password:
        doc.authenticate(password)
    out = []
    for page in doc:
        found = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(s["text"] for s in line["spans"])
                if text.strip() == WM_TEXT:
                    quad = pymupdf.Rect(line["bbox"]).quad * page.rotation_matrix
                    centre = (quad.rect.x0 + quad.rect.x1) / 2, (quad.rect.y0 + quad.rect.y1) / 2
                    d = pymupdf.Point(line["dir"]) * pymupdf.Matrix(page.rotation_matrix.a,
                                                                     page.rotation_matrix.b,
                                                                     page.rotation_matrix.c,
                                                                     page.rotation_matrix.d, 0, 0)
                    found.append({"centre": centre, "angle": math.degrees(math.atan2(-d.y, d.x))})
        out.append({"rect": tuple(page.rect), "spans": found})
    doc.close()
    return out


def test_watermark_on_chosen_pages_centred_turned_and_tinted(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.write_settings(settings(watermark=watermark(pages="1, 3")), path, False, rev())
    back = reread(path)
    assert WM_TEXT in back["texts"][0] and WM_TEXT in back["texts"][2]
    assert WM_TEXT not in back["texts"][1]
    for n, text in enumerate(TEXTS):
        assert text in back["texts"][n]  # the original text stays extractable, exactly
    for n in (0, 2):
        assert any(re.search(r"/ca 0?\.3\b", v) for v in back["opacity"][n]), back["opacity"][n]
    spans = shown_spans(path)
    for n in (0, 2):
        rect = pymupdf.Rect(spans[n]["rect"])
        (s,) = spans[n]["spans"]
        tol = 0.02 * max(rect.width, rect.height)
        assert abs(s["centre"][0] - (rect.x0 + rect.x1) / 2) <= tol, (n, s, rect)
        assert abs(s["centre"][1] - (rect.y0 + rect.y1) / 2) <= tol, (n, s, rect)
        assert abs(s["angle"] - 45) <= 1, (n, s)
    # the colour read in the rendering: red at 30 % over white
    with pymupdf.open(path) as doc:
        pix = doc[0].get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, 3).astype(int)
    expected = np.array([0xc8, 0x1e, 0x1e]) * 0.3 + 255 * 0.7
    close = np.all(np.abs(img - expected) <= 6, axis=2)
    assert close.sum() > 500, close.sum()


def test_watermark_centre_on_cropped_page_and_negative_angle(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.write_settings(settings(watermark=watermark(pages="2", angle=-30, size=20)), path,
                             False, rev())
    spans = shown_spans(path)
    rect = pymupdf.Rect(spans[1]["rect"])
    (s,) = spans[1]["spans"]
    tol = 0.02 * max(rect.width, rect.height)
    assert abs(s["centre"][0] - (rect.x0 + rect.x1) / 2) <= tol, (s, rect)
    assert abs(s["centre"][1] - (rect.y0 + rect.y1) / 2) <= tol, (s, rect)
    assert abs(s["angle"] + 30) <= 1, s
    assert spans[0]["spans"] == [] and spans[2]["spans"] == []


def test_watermark_with_protection_and_the_open_document_is_the_file(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.write_settings(settings("new", OPEN_PW, {**ALL, "print": False, "copy": False},
                                      OWNER_PW, watermark=watermark()), path, False, rev())
    back = reread(path, OPEN_PW)
    assert all(WM_TEXT in t for t in back["texts"])
    with document.locked() as doc:
        assert WM_TEXT in doc[1].get_text()


def test_password_or_permissions_alone_add_no_watermark(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.write_settings(settings("new", OPEN_PW, {**ALL, "copy": False}, OWNER_PW), path,
                             False, rev())
    back = reread(path, OPEN_PW)
    assert len(back["texts"]) == 3 and all(WM_TEXT not in t for t in back["texts"])
    assert all(v == [] for v in back["opacity"])


@pytest.mark.parametrize("over,code", [
    ({"text": ""}, "structure_watermark_text"),
    ({"text": "x" * 61}, "structure_watermark_text"),
    ({"text": "a\tb"}, "structure_watermark_text"),
    ({"size": 7.9}, "structure_watermark_size"),
    ({"size": 201}, "structure_watermark_size"),
    ({"size": "48"}, "structure_watermark_size"),
    ({"color": "red"}, "structure_watermark_color"),
    ({"opacity": 4}, "structure_watermark_opacity"),
    ({"opacity": 101}, "structure_watermark_opacity"),
    ({"angle": 181}, "structure_watermark_angle"),
    ({"angle": -181}, "structure_watermark_angle"),
    ({"pages": "0"}, "structure_watermark_pages"),
    ({"pages": "4"}, "structure_watermark_pages"),
    ({"pages": "3-1"}, "structure_watermark_pages"),
    ({"pages": "1,,2"}, "structure_watermark_pages"),
    ({"pages": "a"}, "structure_watermark_pages"),
    ({"pages": ""}, "structure_watermark_pages"),
    ({"text": "汉字"}, "structure_watermark_glyph"),
])
def test_watermark_out_of_bounds_refused_without_writing(tmp_path, over, code):
    path = open_file(tmp_path, three_pages())
    data = open(path, "rb").read()
    refused(code, structure.write_settings, settings(watermark=watermark(**over)), path, False, rev())
    assert open(path, "rb").read() == data and os.listdir(tmp_path) == ["doc.pdf"]


def test_watermark_bounds_accepted(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.write_settings(settings(watermark=watermark(size=8, opacity=5, angle=-180,
                                                          pages="1-3", text="é" * 60)),
                             path, False, rev())
    structure.write_settings(settings(watermark=watermark(size=200, opacity=100, angle=180,
                                                          pages="2")), path, False, rev())
    assert structure.parse_pages(" 1-3, 5 ", 6) == [0, 1, 2, 4]


# ---- point 9: temporary file then replace --------------------------------------------------

def test_failed_write_leaves_the_target_intact(tmp_path, monkeypatch):
    path = open_file(tmp_path, three_pages())
    data = open(path, "rb").read()

    def boom(self, *a, **k):
        raise RuntimeError("disk full " + OPEN_PW)

    monkeypatch.setattr(pymupdf.Document, "save", boom)
    e = refused("structure_write_failed", structure.write_settings,
                settings("new", OPEN_PW, watermark=watermark()), path, False, rev())
    assert OPEN_PW not in e.detail
    assert os.listdir(tmp_path) == ["doc.pdf"] and open(path, "rb").read() == data


def test_existing_other_target_needs_overwrite(tmp_path):
    open_file(tmp_path, three_pages())
    other = tmp_path / "autre.pdf"
    other.write_bytes(b"autre")
    refused("structure_file_exists", structure.write_settings, settings("new", OPEN_PW),
            str(other), False, rev())
    assert other.read_bytes() == b"autre"
    structure.write_settings(settings("new", OPEN_PW), str(other), True, rev())
    assert document.info()["path"] == str(other) and reread(other)["needs_pass"]


def test_refusals_of_the_document_state(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.set_metadata({**{k: "" for k in structure.FIELDS}, "title": "changé"}, rev())
    refused("structure_unsaved_changes", structure.write_settings, settings(), path, False, rev())
    refused("structure_stale", structure.write_settings, settings(), path, False, rev() - 1)
    signed = tmp_path / "signe.pdf"
    signed.write_bytes(P.CASES["signed"]())
    document.open_path(str(signed), discard=True)
    refused("structure_signed", structure.write_settings, settings(), str(signed), False, rev())


# ---- point 10: what a later save keeps -------------------------------------------------------

def test_a_later_save_keeps_both_passwords_and_the_permissions(tmp_path):
    path = open_file(tmp_path, three_pages())
    boxes = {**ALL, "print": False, "copy": False}
    structure.write_settings(settings("new", OPEN_PW, boxes, OWNER_PW), path, False, rev())
    prot = structure.protection()
    assert prot["permissions"] == boxes and prot["has_opening_password"] and prot["passwords_differ"]
    assert not prot["owner_password_needed"]
    structure.set_metadata({**{k: "" for k in structure.FIELDS}, "title": "Après"}, rev())
    document.save()

    def check():
        back = reread(path, OPEN_PW, tries=[OPEN_PW, OWNER_PW])
        assert back["tries"][OPEN_PW] == 2 and back["tries"][OWNER_PW] == 4, back["tries"]
        assert back["permissions"] & EIGHT == FLAGS["modify"] | FLAGS["annotate"]

    check()
    # reopened later by its opening password, the owner password given in the task
    document.open_path(path, password=OPEN_PW, discard=True)
    assert structure.protection()["owner_password_needed"]
    assert structure.protection()["permissions"] == boxes
    structure.write_settings(settings("keep", permissions=boxes, owner=OWNER_PW, current=OWNER_PW),
                             path, False, rev())
    check()
    structure.set_metadata({**{k: "" for k in structure.FIELDS}, "title": "Encore"}, rev())
    document.save()
    check()


def test_restrictions_only_written_then_saved(tmp_path):
    path = open_file(tmp_path, three_pages())
    structure.write_settings(settings("none", None, {**ALL, "modify": False}, OWNER_PW), path,
                             False, rev())
    prot = structure.protection()
    assert prot["restrictions_only"] and not prot["owner_password_needed"]
    structure.set_metadata({**{k: "" for k in structure.FIELDS}, "title": "R"}, rev())
    document.save()  # no would_remove_protection: the owner password is known
    back = reread(path, tries=[OWNER_PW])
    assert not back["needs_pass"] and back["tries"][OWNER_PW] & 4
    assert back["permissions"] & EIGHT == EIGHT & ~FLAGS["modify"]


# ---- point 12: the routes ----------------------------------------------------------------------

@pytest.fixture
def api(make_server):
    server = make_server()

    def call(path, body=None, content=None):
        headers = server.headers()
        if content is not None:
            return httpx.post(f"{server.url}{path}", content=content, timeout=60,
                              headers={**headers, "Content-Type": "application/json"})
        return httpx.post(f"{server.url}{path}", json=body, headers=headers, timeout=60)

    return call


def test_api_write_route(api, tmp_path):
    path = open_file(tmp_path, three_pages())
    r = api("/api/structure/write", content=b"[]")
    assert r.status_code == 422 and r.json()["error"] == "structure_bad_request"
    body = {**settings("new", OPEN_PW, {**ALL, "copy": False}, OWNER_PW, watermark=watermark()),
            "path": path, "revision": rev()}
    r = api("/api/structure/write", body)
    assert r.status_code == 200, r.text
    assert OPEN_PW not in r.text and OWNER_PW not in r.text and r.json()["encrypted"]
    body = {**settings(watermark=watermark(opacity=0)), "path": path, "revision": rev()}
    r = api("/api/structure/write", body)
    assert r.status_code == 400 and r.json()["error"] == "structure_watermark_opacity"
    document.open_path(path, password=OPEN_PW, discard=True)
    body = {**settings("keep", current="faux-faux"), "path": path, "revision": rev()}
    r = api("/api/structure/write", body)
    assert r.status_code == 403 and r.json()["error"] == "structure_wrong_owner_password"
    assert "faux-faux" not in r.text


def test_legacy_routes_keep_their_shape(api, tmp_path):
    path = open_file(tmp_path, three_pages())
    r = api("/api/structure/protect", {"password": "Ab1", "confirmation": "Ab1", "path": path,
                                       "revision": rev()})
    assert r.status_code == 200 and r.json()["encrypted"]
    back = reread(path, "Ab1", tries=["Ab1"])
    assert back["tries"]["Ab1"] == 6 and back["permissions"] & EIGHT == EIGHT
    # step 20 (B12): the owner password of the protection of the session is given again
    r = api("/api/structure/unprotect", {"path": path, "revision": rev(),
                                         "current_owner_password": "Ab1"})
    assert r.status_code == 200 and not reread(path)["needs_pass"]


def test_every_refusal_code_is_translated_in_the_page():
    here = os.path.dirname(os.path.abspath(__file__))
    page = open(os.path.join(here, "..", "app", "static", "protection.js"), encoding="utf-8").read()
    source = open(structure.__file__, encoding="utf-8").read()
    # the refusals of a write of the task: the protection section, the revision and the body
    protection = source[source.index("# ---- protection"):]
    codes = set(re.findall(r'"(structure_[a-z_]+)"', protection)) | {"structure_stale",
                                                                     "structure_bad_request"}
    assert len(codes) >= 25, codes
    missing = [c for c in sorted(codes) if c + ":" not in page and f'"{c}"' not in page]
    assert not missing, missing


def test_heads_of_core_and_structure_state_the_contract():
    """Point 12: core.js names the task « protection », structure.py describes /write (B09)."""
    from test_e13_b09_point_12_tenu_en_partie_aucun import (check_core_contract,
                                                            check_structure_contract)

    check_core_contract()
    check_structure_contract()
