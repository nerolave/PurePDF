"""Defect (security pass, step 02, turn 4): the confirmation given to "Images vers PDF"
for one document drops another one, opened and modified during the conversion.

``images_to_pdf`` checks the unsaved changes before converting, and the page sends
``discard: true`` once the human accepted to drop the current document X. The
conversion of large images takes seconds, outside the document lock, and the page
keeps "Ouvrir" and the page tools usable meanwhile (no busy state for this
conversion). If the human opens another PDF Y and changes it during that time, the
end of the conversion opens the new document with the stale ``discard`` and replaces
Y without any question: the changes of Y, never saved, are lost.

Expected (recipe, point 6): opening the converted document while the current one has
unsaved changes asks the same confirmation as "Ouvrir"; a confirmation given for X
does not drop Y. The conversion ends on ``unsaved_changes`` (409), Y still open.
"""

from __future__ import annotations

import threading

import httpx

from fixtures import e02_pdfs as f


def test_stale_discard_of_images_to_pdf_does_not_drop_a_document_changed_meanwhile(server):
    api = httpx.Client(base_url=server.url, headers=server.headers(), timeout=120)
    try:
        _scenario(server, api)
    finally:
        api.close()


def _scenario(server, api):
    # X open and changed: the first try of the conversion is refused (the page asks).
    r = api.post("/api/document/open-file", files={"file": ("x.pdf", f.other_pdf(), "application/pdf")})
    assert r.status_code == 200, r.text
    assert api.post("/api/pages/rotate", json={"pages": [0], "angle": 90}).status_code == 200
    big = f.png_image(4000, 4000)  # about 40 s to make: built once, sent six times
    images = [("files", (f"big{i}.png", big, "image/png")) for i in range(6)]
    r = api.post("/api/convert/images-to-pdf", files=images, data={"options": '{"discard": false}'})
    assert r.status_code == 409 and r.json().get("error") == "unsaved_changes", r.text

    # The human accepts to drop X: the page sends the conversion again with discard.
    result = {}

    def convert():
        result["r"] = httpx.post(f"{server.url}/api/convert/images-to-pdf", headers=server.headers(),
                                 files=images, data={"options": '{"discard": true}'}, timeout=120)

    worker = threading.Thread(target=convert)
    worker.start()
    # Meanwhile: "Ouvrir" Y (its own confirmation for X accepted), then a change on Y.
    r = api.post("/api/document/open-file", files={"file": ("y.pdf", f.words_pdf(), "application/pdf")},
                 data={"discard": "true"})
    assert r.status_code == 200, r.text
    assert api.post("/api/pages/rotate", json={"pages": [0], "angle": 90}).status_code == 200
    # Precondition, read apart: Y is open and modified, the conversion still running.
    state = api.get("/api/document").json()
    assert (state["name"], state["modified"]) == ("y.pdf", True), state
    assert worker.is_alive(), "precondition: the conversion ended before Y was changed; use larger images"

    worker.join(120)
    after = api.get("/api/document").json()
    assert after["name"] == "y.pdf" and after["modified"], (
        f"the conversion, confirmed for x.pdf, replaced y.pdf modified meanwhile without any "
        f"question (answer {result['r'].status_code}); the changes of y.pdf are lost: {after['name']}")
