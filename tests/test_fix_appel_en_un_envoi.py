"""Fix of 2026-11-29: ``e43_pdfs.call`` lost its answer, once in a suite, on ConnectionResetError
(``test_e43_b02[annuler_retablir]``, on ``/api/document/undo``, 2026-11-28).

Cause: ``http.client`` sends the headers of a request, then its body, in two sends, and urllib
asks for ``Connection: close``. A route that reads no body (undo, redo) answers on the headers
alone, and uvicorn closes the connection after the answer. When the thread of the test gets the
processor back only after that close, its body reaches a closed socket: Windows answers by a
reset, which throws away the answer already received (WinError 10054 at the reading of the
status line). No defect of the application: the page keeps its connections open.

Expected: the helper gets the answer of a route that reads no body, even from a client that is
slow between its headers and its body. The slowness is played here by a pause before every send
of a connection but its first one.
"""

from __future__ import annotations

import http.client
import time

from app.engine import document
from fixtures import e03_pdfs, e43_pdfs


def test_a_route_that_reads_no_body_answers_a_client_slow_before_its_body(make_server, monkeypatch):
    real_send = http.client.HTTPConnection.send
    sends = []

    def slow_send(self, data):
        if getattr(self, "_e43_sent", False):
            time.sleep(0.5)  # the server answers and closes meanwhile
        self._e43_sent = True
        sends.append(len(data))
        return real_send(self, data)

    monkeypatch.setattr(http.client.HTTPConnection, "send", slow_send)
    server = make_server()
    document.open_bytes(e03_pdfs.pages_pdf(), name="pages.pdf")
    status, body = e43_pdfs.call(server, "/api/document/undo", {})
    assert sends, "the helper no longer goes through http.client: this test proves nothing"
    assert status == 409 and body["error"] == "nothing_to_undo", (status, body)  # nothing was done yet
