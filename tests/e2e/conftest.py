"""End-to-end fixtures: the local uvicorn server on 127.0.0.1 and a Chromium page on it.

The factories (make_server, make_page, fake_extension) live in tests/conftest.py,
shared with tests/test_e01_extensions.py.

Since step 09 the commands live in the panel of a task of the rail (Pages, Ajouter,
Corriger, Formulaire, Structure, Convertir), one task shown at a time. Helpers, as
functions and through the `ui` fixture:

* ``open_task(page, "Pages")`` clicks the rail button of the task (exact name, in
  the navigation "Tâches") and waits until it is marked chosen (aria-pressed="true").
* ``click_command(page, "Tourner à gauche")`` finds the task that holds the command
  of that exact name, opens it as above, then clicks the command by its role and
  exact name, the way a user does. ``task_of_command`` gives that task's name.
* ``command(page, "Texte")`` opens that task the same way and gives the command's
  locator, for a test that reads its state (disabled, aria-pressed) or clicks it later.

Every test keeps its preferences (the theme) in a temporary file: the autouse fixture
``_preferences_file`` sets ``EDITEUR_PDF_PREFERENCES``, so the real file
(``%APPDATA%/EditeurPDF/preferences.json``) is never written by a test.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

# echantillons/ is ignored by git: in a step worktree (tmp/<step>) it lives in the
# main copy, so the first one found above the project is used.
_ROOT = Path(__file__).resolve().parents[2]
SAMPLES_DIR = next((p / "echantillons" for p in [_ROOT, *_ROOT.parents]
                    if (p / "echantillons").is_dir()), _ROOT / "echantillons")


@pytest.fixture(autouse=True)
def _preferences_file(tmp_path_factory):
    """The preferences of the user (theme, step 09) go to a file of the test, never the real one.

    Its own MonkeyPatch: ``monkeypatch.undo()`` in a test must not bring the real file back.
    Its own folder, outside ``tmp_path``: the list of recent files (step 47) is written next to
    the preferences at every opening, and a test that lists ``tmp_path`` must not find it there."""
    target = tmp_path_factory.mktemp("preferences") / "preferences.json"
    with pytest.MonkeyPatch.context() as own:
        own.setenv("EDITEUR_PDF_PREFERENCES", str(target))
        yield target


@pytest.fixture
def server(make_server):
    """The real application, nothing added."""
    return make_server()


@pytest.fixture
def page(make_page, server):
    """The page opened with its token, Editor.ready awaited."""
    return make_page(server)


@pytest.fixture
def ext_page(make_page, fake_server):
    """The page on a server with the fake extension (gives operations to undo and save)."""
    return make_page(fake_server)


def sample_pdfs() -> list[Path]:
    """PDF of the human in echantillons/ (ignored by git); the test skips when there is none."""
    files = sorted(SAMPLES_DIR.glob("*.pdf")) if SAMPLES_DIR.is_dir() else []
    if not files:
        pytest.skip("echantillons/ is empty")
    return files


def open_bytes_in_page(page, name: str, data: bytes) -> None:
    """Open a PDF the way a user does in a browser: Ouvrir, then the file chooser."""
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="Ouvrir", exact=True).click()
    chooser.value.set_files(files=[{"name": name, "mimeType": "application/pdf", "buffer": data}])


def wait_open(page, name: str, pages: int) -> None:
    from playwright.sync_api import expect

    expect(page.locator("#doc-name")).to_have_text(name)
    expect(page.locator("#doc-pages")).to_have_text(f"{pages} page" + ("s" if pages > 1 else ""))


def open_task(page, name: str) -> None:
    """Choose the task `name` of the rail, as a click does, and wait until it is shown."""
    from playwright.sync_api import expect

    button = page.get_by_role("navigation", name="Tâches").get_by_role("button", name=name, exact=True)
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")


def open_section(page, name: str) -> None:
    """Open the task Structure, then unfold its section `name` by a click on its header button
    when it is folded (Protection, Signets, Polices and Objets are folded at opening, as in the
    mock-up); an unfolded section is left as it is."""
    from playwright.sync_api import expect

    open_task(page, "Structure")
    head = page.locator("#panel-structure .acc-h").filter(
        has_text=re.compile(r"^\s*" + re.escape(name) + r"\s*$"))
    expect(head).to_have_count(1)
    if head.get_attribute("aria-expanded") != "true":
        head.click()
    expect(head).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#" + head.get_attribute("aria-controls"))).to_be_visible()


_TASK_OF_COMMAND = """(name) => {
  const found = Array.from(document.querySelectorAll('#extra-tools .cmd, #panels button, #panel-slot [data-task] button'))
    .find((b) => (b.getAttribute('aria-label') || b.textContent.trim()) === name);
  const holder = found && found.closest('[data-task]');
  const rail = holder && document.querySelector('#rail button[data-task="' + holder.dataset.task + '"]');
  return rail ? rail.textContent.trim() : null;
}"""


def task_of_command(page, name: str) -> str | None:
    """The name of the rail task whose panel holds the command `name` (exact), or None."""
    return page.evaluate(_TASK_OF_COMMAND, name)


def click_command(page, name: str, **click_options) -> None:
    """Open the task that holds the command `name`, then click it by its exact name."""
    task = task_of_command(page, name)
    assert task, f"no task of the rail holds the command {name!r}"
    open_task(page, task)
    page.locator("#side").get_by_role("button", name=name, exact=True).click(**click_options)


def command(page, name: str):
    """Open the task that holds the command `name`, as a click on the rail does, and give the
    command (role button, exact name, in the panel), to click it or to read its state."""
    task = task_of_command(page, name)
    assert task, f"no task of the rail holds the command {name!r}"
    open_task(page, task)
    return page.locator("#side").get_by_role("button", name=name, exact=True)


def signature_tab(page, way: str, *, opened: bool = False):
    """Open the window « Signature » by its command of Ajouter (or take the window already opened,
    by EditorSignature.open, when `opened`), choose its tab `way` (« Image », « Dessiner »,
    « Saisir son nom », role tab) and give the window. Step 09 put the three ways of the menu of
    step 08 in these tabs."""
    from playwright.sync_api import expect

    if not opened:
        command(page, "Signature").click()
    dialog = page.get_by_role("dialog", name="Signature")
    expect(dialog).to_be_visible()
    expect(dialog).to_have_attribute("data-ready", "true")
    tab = dialog.get_by_role("tab", name=way, exact=True)
    if not tab.is_visible():  # step 96: a kept signature is shown first, « Nouvelle » gives the tabs
        dialog.get_by_role("button", name="Nouvelle").click()
    tab.click()
    expect(tab).to_have_attribute("aria-selected", "true")
    return dialog


def keep_date(page, days_ago: int = 0) -> None:
    """Step 96: a handwritten date kept beforehand, written `days_ago` (0: of the day), as the window
    keeps it: an image 80 x 40 whose middle is of the shade 200, 90 points wide."""
    import base64
    import datetime

    import pymupdf

    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 40), True)
    pix.set_rect(pix.irect, (255, 255, 255, 0))
    pix.set_rect(pymupdf.IRect(10, 10, 70, 30), (200, 30, 90, 255))
    day = datetime.date.today() - datetime.timedelta(days=days_ago)
    page.evaluate("(json) => Editor.api('/api/signature-gardee/date', {json})",
                  {"day": day.isoformat(), "width": 90, "height": 45,
                   "png": "data:image/png;base64," + base64.b64encode(pix.tobytes("png")).decode("ascii")})


class _Ui:
    signature_tab = staticmethod(signature_tab)
    keep_date = staticmethod(keep_date)
    open_bytes = staticmethod(open_bytes_in_page)
    wait_open = staticmethod(wait_open)
    sample_pdfs = staticmethod(sample_pdfs)
    open_task = staticmethod(open_task)
    open_section = staticmethod(open_section)
    click_command = staticmethod(click_command)
    task_of_command = staticmethod(task_of_command)
    command = staticmethod(command)


@pytest.fixture
def ui():
    """Helpers of the end-to-end tests (a fixture, since conftest is not importable)."""
    return _Ui
