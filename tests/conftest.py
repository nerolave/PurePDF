"""Shared test set up: import paths, local server and browser factories, fake extension."""

from __future__ import annotations

import logging
import os
import sys
import textwrap
import traceback
import uuid
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
for _p in (str(TESTS_DIR), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _find_venv_site_packages() -> Path | None:
    for folder in [ROOT, *ROOT.parents]:
        candidate = folder / ".venv" / "Lib" / "site-packages"
        if candidate.is_dir():
            return candidate
    return None


# The proof of the step runs this suite with the Python of the .venv; the negative
# control of `etat.py clore` and `bugs.py vert` run it with the Python of the
# machine, which has no PyMuPDF. In that case the site-packages of the first .venv
# found above this file go first in sys.path (same Python version, 3.12).
_SITE = _find_venv_site_packages()
if _SITE is not None and Path(sys.prefix).resolve() != _SITE.parent.parent.resolve():
    if str(_SITE) not in sys.path:
        sys.path.insert(0, str(_SITE))
    if hasattr(os, "add_dll_directory"):
        for sub in ("pymupdf", "pywin32_system32"):
            if (_SITE / sub).is_dir():
                os.add_dll_directory(str(_SITE / sub))

# The start window (step 76) would show on the screen of the user in every test that calls
# app.window.run or starts the application; the tests of step 76 ask for it themselves.
os.environ["EDITOR_SPLASH"] = "0"

# No test may reach a printer of the user: without any printer to talk to, « Imprimer » goes by
# window.print(), which the tests replace. The tests of the window « Imprimer » bring
# printers of their own (tests/fixtures/imprimantes.py).
os.environ["EDITEUR_PDF_IMPRIMANTES"] = "aucune"

from app.engine import document  # noqa: E402
from app.server import create_app  # noqa: E402
from app.window import bind_local_socket, start_server  # noqa: E402


class _BridgeRefusalAsWarning(logging.Filter):
    """pywebview logs at ERROR a bridge call to a name it does not expose; tests send such names
    on purpose (B10), so the record is kept but shown as WARNING, and a passing run carries no
    line that opens on ERROR (bugs.py vert reads it as a failure)."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno == logging.ERROR and str(record.msg).startswith("Function %s() does not exist"):
            record.levelno, record.levelname = logging.WARNING, "WARNING"
        return True


logging.getLogger("pywebview").addFilter(_BridgeRefusalAsWarning())


def end_to_end_last(args: list) -> list:
    """The same paths, those of tests/e2e after the others, each group in its own order."""
    def end_to_end(arg) -> bool:
        return "/tests/e2e" in "/" + str(arg).split("::")[0].replace("\\", "/")
    return sorted(args, key=end_to_end)


def pytest_configure(config):
    """A command that names a file of tests/ between two of tests/e2e made pytest lose the fixtures
    of tests/e2e/conftest.py for the second one (« fixture 'page' not found » on a sound code)."""
    config.args[:] = end_to_end_last(config.args)


@pytest.fixture(autouse=True)
def an_address_of_the_window_per_run(monkeypatch):
    """Runs of the tests at the same time share the copy, so the address of its open window too: a test
    that calls ``window.run()`` handed its file to the window of another run and ended there."""
    from app import window

    address = window.instance_address
    monkeypatch.setattr(window, "instance_address", lambda: f"{address()}-{os.getpid()}")


@pytest.fixture(autouse=True)
def _fresh_document():
    """Each test starts and ends with no document open."""
    document.close()
    yield
    document.close()


@pytest.fixture(autouse=True)
def _own_preferences_folder(tmp_path_factory):
    """A route that keeps something next to the preferences (recent files, kept signature) must never
    write in the real folder of the user during a test (tests/e2e sets its own file).

    Its own MonkeyPatch, not the one of the test: a test that calls ``monkeypatch.undo()`` to
    bring a real function back must not bring the real folder back with it. Its own folder,
    outside ``tmp_path``: a test that lists ``tmp_path`` must not find the recent files there."""
    with pytest.MonkeyPatch.context() as own:
        own.setenv("EDITEUR_PDF_PREFERENCES",
                   str(tmp_path_factory.mktemp("preferences-own") / "preferences.json"))
        yield


@pytest.fixture(autouse=True)
def opened_outside():
    """What a test asked Windows to open (an address, a file, a program), recorded and never opened.

    The test of step 20 sends five bodies to every route: from version 1.47 on, the one of the gift
    opened the page of PayPal in the browser of the user five times a run (2026-12-24)."""
    import webbrowser

    opened = []
    with pytest.MonkeyPatch.context() as own:
        own.setattr(os, "startfile", lambda target, *args, **kwargs: opened.append(str(target)), raising=False)
        for name in ("open", "open_new", "open_new_tab"):
            own.setattr(webbrowser, name, lambda url, *args, **kwargs: opened.append(str(url)) or True)
        yield opened


@pytest.fixture(autouse=True)
def _engine_errors():
    """The errors the engine journals during a test are printed at its end, with their trace: a
    test that fails on a page which only says « n'a pas pu être lue » then shows the cause (proof
    of step 76, 2026-12-17, a failure whose journal was already gone)."""
    from app.engine import journal

    seen = []
    real = journal.record

    def record(exc, method="", route=""):
        seen.append(f"engine error, {method} {route}\n" + "".join(traceback.format_exception(exc)))
        return real(exc, method, route)

    with pytest.MonkeyPatch.context() as own:
        own.setattr(journal, "record", record)
        yield
    for text in seen:
        print(text)


class LiveServer:
    def __init__(self, url: str, token: str, port: int):
        self.url = url
        self.token = token
        self.port = port

    @property
    def page_url(self) -> str:
        return f"{self.url}/#token={self.token}"

    def headers(self) -> dict:
        return {"X-Editor-Token": self.token}


@pytest.fixture
def make_server():
    """Factory: start uvicorn on 127.0.0.1 and a free port with create_app(**kwargs)."""
    running = []

    def factory(**kwargs) -> LiveServer:
        sock = bind_local_socket()
        port = sock.getsockname()[1]
        token = uuid.uuid4().hex
        server, thread = start_server(create_app(token=token, port=port, **kwargs), sock)
        running.append((server, thread))
        return LiveServer(f"http://127.0.0.1:{port}", token, port)

    yield factory
    for server, thread in running:
        server.should_exit = True
        thread.join(timeout=10)


FALLBACK_NOTE = ("chrome-headless-shell could not be launched ({error}): "
                 "the full Chromium of the same Playwright revision is used (channel=chromium)")
_fallback_said = False


def launch_chromium(browser_type, say=None, **kwargs):
    """Launch Chromium as browser_type.launch(**kwargs) does; when that launch fails (Smart App
    Control blocking chrome-headless-shell.exe, say), launch the full Chromium build of the same
    Playwright revision instead (channel="chromium") and say it once in the output. A launch that
    names its own channel or executable has no fallback."""
    global _fallback_said
    try:
        return browser_type.launch(**kwargs)
    except Exception as error:  # noqa: BLE001 - any failure of the first launch takes the fallback
        if kwargs.get("channel") or kwargs.get("executable_path"):
            raise
        text = str(error).strip()
        first = text.splitlines()[0] if text else type(error).__name__
        launched = browser_type.launch(channel="chromium", **kwargs)
        if not _fallback_said:
            _fallback_said = True
            (say or (lambda line: print(line, file=sys.__stderr__, flush=True)))(
                FALLBACK_NOTE.format(error=first))
        return launched


@pytest.fixture(scope="session")
def chromium_launcher(pytestconfig):
    """launch_chromium for the fixture `browser` and for a test that launches its own Chromium."""
    reporter = pytestconfig.pluginmanager.get_plugin("terminalreporter")
    say = (lambda line: reporter.write_line(line)) if reporter is not None else None
    return lambda browser_type, **kwargs: launch_chromium(browser_type, say=say, **kwargs)


@pytest.fixture(scope="session")
def browser(chromium_launcher):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        chromium = chromium_launcher(pw.chromium)
        yield chromium
        chromium.close()


@pytest.fixture
def make_page(browser):
    """Factory: a new Chromium page on a server, every request recorded in page.requests."""
    contexts = []

    def factory(server: LiveServer, wait_ready: bool = True):
        context = browser.new_context(viewport={"width": 1280, "height": 900},
                                      reduced_motion="reduce")
        contexts.append(context)
        page = context.new_page()
        page.requests = []
        page.on("request", lambda request: page.requests.append(request.url))
        page.dialogs = []
        page.set_default_timeout(10000)
        page.goto(server.page_url)
        if wait_ready:
            page.wait_for_function("window.Editor && Editor.ready")
            page.evaluate("Editor.ready")
        return page

    yield factory
    for context in contexts:
        context.close()


FAKE_ROUTES = '''
"""Fake extension module of the tests: one route per point of the contract."""
from fastapi import APIRouter
import pymupdf
from app.engine import document

router = APIRouter(prefix="/api/fake")
saved_titles = []


def _hook(doc):
    # Runs on the copy that is written, never on the open document.
    saved_titles.append(doc.metadata.get("title", ""))
    doc.set_metadata({**doc.metadata, "keywords": "fake-before-save"})


unregister_hook = document.before_save(_hook)


@router.post("/stamp")
def stamp(body: dict):
    page = int(body.get("page", 0))
    text = str(body.get("text", "STAMP"))
    document.apply("stamp", lambda d: d[page].insert_text((72, 72), text, fontsize=14),
                   label="Tampon")
    return document.info()


@router.post("/add-page")
def add_page():
    document.apply("add-page", lambda d: d.new_page())
    return document.info()


@router.post("/fail")
def fail():
    def broken(d):
        d.new_page()
        d[0].insert_text((72, 100), "HALF DONE")
        raise RuntimeError("fake failure")
    document.apply("broken", broken)
    return document.info()


@router.post("/fail-labelled")
def fail_labelled():
    def broken(d):
        raise RuntimeError("fake failure")
    document.apply("broken", broken, label="Tampon raté")
    return document.info()
'''

FAKE_SCRIPT = '''
// Fake module of the tests, loaded after core.js.
window.fakeLog = { loadedAfterCore: typeof window.Editor === "object", changes: [], clicks: [], panelRendered: false };
Editor.on("change", (state) => window.fakeLog.changes.push({ page: state.page, selection: state.selection.slice(), zoom: state.zoom }));
Editor.onPageClick((point) => window.fakeLog.clicks.push(point));
Editor.registerTool({ id: "fake-stamp", label: "Tamponner", group: "essai", onClick: async () => {
  try {
    await Editor.api("/api/fake/stamp", { json: { page: Editor.state.page, text: "STAMP" } });
  } catch (e) { return; }
  await Editor.refresh();
}});
Editor.registerTool({ id: "fake-fail", label: "Opération en échec", group: "essai", onClick: async () => {
  try { await Editor.api("/api/fake/fail", { json: {} }); } catch (e) { /* message shown by Editor.api */ }
  await Editor.refresh();
}});
Editor.registerPanel({ id: "fake", title: "Panneau factice", render: (container) => {
  container.textContent = "Contenu du panneau factice";
  window.fakeLog.panelRendered = true;
}});
'''


@pytest.fixture(scope="session")
def fake_extension(tmp_path_factory):
    """A fake extension outside app/: a package of routes and a folder of scripts."""
    root = tmp_path_factory.mktemp("fake_ext")
    package = f"fake_ext_{uuid.uuid4().hex[:8]}"
    (root / package).mkdir()
    (root / package / "__init__.py").write_text("", encoding="utf-8")
    (root / package / "fake.py").write_text(textwrap.dedent(FAKE_ROUTES), encoding="utf-8")
    scripts = root / "static"
    scripts.mkdir()
    (scripts / "fake.js").write_text(FAKE_SCRIPT, encoding="utf-8")
    sys.path.insert(0, str(root))
    yield {"route_packages": (package,), "static_dirs": (str(scripts),), "package": package}
    module = sys.modules.get(f"{package}.fake")
    if module is not None:
        module.unregister_hook()
    sys.path.remove(str(root))


@pytest.fixture
def fake_server(make_server, fake_extension):
    return make_server(route_packages=fake_extension["route_packages"],
                       static_dirs=fake_extension["static_dirs"])
