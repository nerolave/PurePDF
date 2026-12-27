"""Fix of 2026-12-27: what the Content-Security-Policy of the page stops, and what it lets work.

Code slipped into the page (inline script, handler of an attribute, script of another origin) does
not run, and nothing goes out by an image or a request; the editor itself meets no refusal.
The other origin is a server of the test on 127.0.0.1: another port is another origin.
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pymupdf
import pytest

WATCH = """window.__refused = [];
document.addEventListener('securitypolicyviolation',
  (e) => window.__refused.push(e.effectiveDirective + ' ' + e.blockedURI));"""


@pytest.fixture
def outside():
    """Another origin that says yes to all, and the paths it was asked."""
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", "text/javascript")
            self.end_headers()
            self.wfile.write(b"window.__ran = 'outside';")

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", asked
    server.shutdown()
    server.server_close()


def _refused(page, directive: str) -> None:
    page.wait_for_function("(d) => window.__refused.some((r) => r.startsWith(d))", arg=directive, timeout=5000)


def test_an_inline_script_or_handler_does_not_run(page):
    page.evaluate(WATCH)
    page.evaluate("""() => {
      const s = document.createElement('script'); s.textContent = "window.__ran = 'inline'"; document.body.append(s);
      const d = document.createElement('div'); d.innerHTML = '<img src="/static/none.png" onerror="window.__ran=1">';
      document.body.append(d); }""")
    _refused(page, "script-src-elem")
    _refused(page, "script-src-attr")
    assert page.evaluate("window.__ran === undefined")


def test_nothing_is_loaded_from_nor_sent_to_another_origin(page, outside):
    address, asked = outside
    page.evaluate(WATCH)
    page.evaluate("""(a) => {
      const s = document.createElement('script'); s.src = a + '/script'; document.body.append(s);
      new Image().src = a + '/image?secret';
      fetch(a + '/fetch?secret').catch(() => {});
      navigator.sendBeacon(a + '/beacon', 'secret'); }""", address)
    for directive in ("script-src-elem", "img-src", "connect-src"):
        _refused(page, directive)
    page.wait_for_timeout(300)
    assert asked == [] and page.evaluate("window.__ran === undefined")


def test_the_editor_itself_meets_no_refusal(page, ui):
    page.add_init_script(WATCH)
    page.reload()
    page.wait_for_function("window.Editor && Editor.ready")
    page.evaluate("Editor.ready")
    doc = pymupdf.open()
    for n in range(2):
        doc.new_page().insert_text((72, 72), f"Bonjour {n}")
    ui.open_bytes(page, "csp.pdf", doc.tobytes())
    ui.wait_open(page, "csp.pdf", 2)
    page.wait_for_function("""() => { const i = document.querySelector('#viewer img[src*="/api/document/page/"]');
                                      return !!(i && i.complete && i.naturalWidth > 0); }""")
    for task in ("Pages", "Annoter", "Ajouter", "Corriger", "Formulaire", "Structure", "Protection", "Convertir"):
        ui.open_task(page, task)
    page.wait_for_timeout(500)
    assert page.evaluate("window.__refused") == []
