"""Step 03 routes under /api/overlay/ (recette 03, point 18): token required, coded errors, no 500."""

from __future__ import annotations

import httpx
import pytest

from fixtures import e03_pdfs

ROUTES = [("GET", "/api/overlay/fonts", None), ("GET", "/api/overlay/fields", None),
          ("POST", "/api/overlay/text", {"page": 0, "x": 100, "y": 100, "text": "x",
                                         "font": "helv", "size": 12, "color": "#000000"}),
          ("POST", "/api/overlay/image-path", {"path": "C:/Windows/win.ini"}),
          ("POST", "/api/overlay/image", {"page": 0, "rect": [1, 1, 50, 50], "image": "x"}),
          ("POST", "/api/overlay/field", {"page": 0, "xref": 1, "value": "x"})]


def _open(server):
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post("/api/document/open-file",
                        files={"file": ("p.pdf", e03_pdfs.pages_pdf(), "application/pdf")})
        assert r.status_code == 200
        return r.json()["revision"]


def test_routes_refuse_without_token_and_change_nothing(server):
    revision = _open(server)
    with httpx.Client(base_url=server.url) as client:
        for method, path, body in ROUTES:
            assert client.request(method, path, json=body).status_code == 403, path
        r = client.post("/api/overlay/image-file", files={"file": ("s.png", e03_pdfs.png_alpha())})
        assert r.status_code == 403
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        info = client.get("/api/document").json()
    assert info["revision"] == revision and info["modified"] is False


@pytest.mark.parametrize("path, body, code", [
    ("/api/overlay/text", {"page": 9, "x": 1, "y": 1, "text": "x", "font": "helv", "size": 12,
                           "color": "#000000"}, "no_such_page"),
    ("/api/overlay/text", {"page": 0, "x": 1, "y": 1, "text": "x", "font": "helv", "size": 0,
                           "color": "#000000"}, "size_out_of_range"),
    ("/api/overlay/text", {"page": 0, "x": 1, "y": 1, "text": "x", "font": "helv", "size": 12,
                           "color": "rouge"}, "bad_color"),
    ("/api/overlay/text", {"page": 0, "x": 1, "y": 1, "text": "x", "font": "C:/Windows/Fonts/arial.ttf",
                           "size": 12, "color": "#000000"}, "unknown_font"),
    ("/api/overlay/text", {"page": [], "x": "a"}, "invalid_input"),
    ("/api/overlay/text", [1, 2], "invalid_input"),
    ("/api/overlay/text", None, "invalid_input"),
    ("/api/overlay/field", {"page": 0, "xref": 4242, "value": "x"}, "unknown_field"),
    ("/api/overlay/field", {"page": 0, "xref": "a", "value": "x"}, "invalid_input"),
    ("/api/overlay/image", {"page": 0, "rect": [1, 1, 50, 50], "image": "nope"}, "unknown_image"),
    ("/api/overlay/image", {"page": 0, "rect": "x", "image": "nope"}, "invalid_input"),
    ("/api/overlay/image-path", {"path": "C:/Windows/win.ini"}, "not_image"),
    ("/api/overlay/image-path", {"path": "C:/nulle/part.png"}, "file_not_found"),
    ("/api/overlay/image-path", {"path": 3}, "invalid_input"),
])
def test_invalid_inputs_get_a_coded_error(server, path, body, code):
    revision = _open(server)
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post(path, json=body)
        assert 400 <= r.status_code < 500, (r.status_code, r.text)
        assert r.json()["error"] == code
        info = client.get("/api/document").json()
    assert info["revision"] == revision and info["can_undo"] is False


def test_image_file_route_refuses_a_text_file(server):
    with httpx.Client(base_url=server.url, headers=server.headers()) as client:
        r = client.post("/api/overlay/image-file", files={"file": ("s.png", e03_pdfs.not_image())})
        assert r.status_code == 400 and r.json()["error"] == "not_image"
        r = client.post("/api/overlay/image-file", files={"file": ("s.png", e03_pdfs.png_alpha())})
        assert r.status_code == 200 and r.json()["width"] == 80
        assert r.json()["preview"].startswith("data:image/png;base64,")


def test_fonts_route_is_fast_and_hides_paths(server):
    with httpx.Client(base_url=server.url, headers=server.headers(), timeout=10) as client:
        r = client.get("/api/overlay/fonts")
    assert r.status_code == 200 and r.elapsed.total_seconds() < 2
    fonts = r.json()["fonts"]
    assert [f["name"] for f in fonts[:3]] == ["Helvetica", "Times", "Courier"]
    assert all("file" not in f and ":\\" not in f["id"] for f in fonts)
