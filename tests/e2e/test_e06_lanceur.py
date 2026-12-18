"""B04 (decision of the human, 2026-11-14): the editor delivered on this PC by the pythonw launcher.

Windows blocks the unsigned EditeurPDF.exe here; the shortcut and the "Open with"
entry posed by packaging/installer.ps1 start ``<root>\\.venv\\Scripts\\pythonw.exe``
(signed by the Python Software Foundation) instead. Acceptance, in the real window
driven by CDP (helpers of tests/fixtures/e06_exe_aides.py):

* the command of the shortcut (``pythonw.exe -m app``, working folder the root) on
  a PDF: a page turned, "Enregistrer", the file read back carries the rotation;
* the same command on a small scan: "Reconnaissance Textuelle du document (OCR)", "Enregistrer", the
  words of the scan in the file read back (what B01 asked of the exe);
* the command of the "Open with" entry (``pythonw.exe packaging\\launcher.py "%1"``)
  started in another folder: the PDF opens, the app runs from the root;
* only 127.0.0.1 listens, no debugging port but the one the test sets, the window
  closes cleanly and no process is left.

Each test makes a throwaway root under ``<main repository>/tmp/lanceur-e06/``: the
``app`` and ``packaging/launcher.py`` of the copy under test and a ``tessdata``
folder with the two languages copied from ``<main repository>/tessdata`` (where the
real launcher finds them, app/engine/ocr.py). installer.ps1 of the copy under test
is run on it with a fake desktop and a fake registry root (removed at the end), and
the commands are read back from the shortcut and from the registry, then started
as written, with a cleaned environment (no EDITEUR_PDF_TESSDATA, no Python in PATH).
Runs only when EDITEUR_PDF_TEST_EXE=1; then it fails, never skips, when anything lacks.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import subprocess
import time
import winreg
from pathlib import Path

import psutil
import pymupdf
import pytest
from playwright.sync_api import expect

from fixtures import e06_exe_aides as aides
from fixtures import e01_pdfs, e05_pdfs

pytestmark = aides.exe_only

MAIN = aides._main_root()
WORK = MAIN / "tmp" / "lanceur-e06"
PYTHONW = MAIN / ".venv" / "Scripts" / "pythonw.exe"
TESSDATA = MAIN / "tessdata"
LANGUAGES = ("fra.traineddata", "eng.traineddata")
PYTHON_NAMES = ("pythonw.exe", "python.exe")


def _rmtree(folder: Path) -> None:
    for _ in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.5)


def _delete_tree(path: str) -> None:
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_ALL_ACCESS)
    except FileNotFoundError:
        return
    with key:
        while True:
            try:
                child = winreg.EnumKey(key, 0)
            except OSError:
                break
            _delete_tree(path + "\\" + child)
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)


def _powershell(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    done = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=120, env=env)
    assert done.returncode == 0, done.stdout + done.stderr
    return done


@pytest.fixture
def installed():
    """A throwaway root installed by installer.ps1: its commands, read back as written."""
    assert PYTHONW.is_file(), f"no pythonw.exe in the .venv of the main repository: {PYTHONW}"
    assert all((TESSDATA / n).is_file() for n in LANGUAGES), f"languages missing in {TESSDATA}"
    run = WORK / ("run-" + secrets.token_hex(4))
    # A space but no accent: Tesseract cannot read its languages from a path that has
    # one (MuPDF: "Tesseract language initialisation failed"), seen on 2026-11-14 and
    # reported apart; the root of the repository on this PC has none.
    root = run / "editeur depot"
    shutil.copytree(aides.COPY / "app", root / "app",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (root / "packaging").mkdir()
    shutil.copy2(aides.COPY / "packaging" / "launcher.py", root / "packaging" / "launcher.py")
    (root / "tessdata").mkdir()
    for name in LANGUAGES:
        shutil.copy2(TESSDATA / name, root / "tessdata" / name)
    desk = run / "bureau"
    desk.mkdir()
    base = "Software\\EditeurPDF-Essai-" + secrets.token_hex(6)
    classes = base + "\\Classes"
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, classes).Close()
    args = ["-Racine", str(root), "-Python", str(PYTHONW), "-Bureau", str(desk),
            "-RacineRegistre", "HKCU:\\" + classes]
    try:
        _powershell("-File", str(aides.COPY / "packaging" / "installer.ps1"), *args)
        read = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
                "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:E06_LINK); "
                "@{target=$s.TargetPath; args=$s.Arguments; workdir=$s.WorkingDirectory} | ConvertTo-Json")
        shortcut = json.loads(_powershell("-Command", read, env={
            **os.environ, "E06_LINK": str(desk / "PurePDF.lnk")}).stdout)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            classes + "\\EditeurPDF.Document\\shell\\open\\command") as key:
            open_with = winreg.QueryValueEx(key, "")[0]
        yield {"run": run, "root": root, "shortcut": shortcut, "open_with": open_with}
        _powershell("-File", str(aides.COPY / "packaging" / "desinstaller.ps1"), *args)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, classes) as key:
            assert winreg.QueryInfoKey(key)[:2] == (0, 0), "the uninstaller left keys"
        assert list(desk.iterdir()) == []
    finally:
        _delete_tree(base)
        _rmtree(run)


def _shortcut_command(installed: dict, pdf: Path) -> tuple[list[str], Path]:
    s = installed["shortcut"]
    assert (Path(s["target"]), s["args"], Path(s["workdir"])) == (PYTHONW, "-m app", installed["root"]), s
    return [s["target"], *s["args"].split(), str(pdf)], Path(s["workdir"])


def _left(members: list[psutil.Process]) -> list:
    _gone, alive = psutil.wait_procs(members, timeout=30)
    return [(p.pid, p.name()) for p in alive if p.is_running()]


def _pythons(members: list[psutil.Process]) -> list[psutil.Process]:
    return [p for p in members if p.name().lower() in PYTHON_NAMES]


def _drive(command, cwd: Path, browser, data: Path, act) -> None:
    """Start ``command`` with a debugging port, run ``act(page, proc, ports)`` in its window,
    check the listening sockets, close the window, and require that no process is left."""
    cdp_port = aides.free_port()
    proc = aides.start(command, cwd, cdp_port=cdp_port, data=data)
    members: list[psutil.Process] = []
    try:
        with aides.window(proc, browser.browser_type, cdp_port) as page:
            members = aides.family(proc)
            # The command started is the Python of the .venv, the window is of its Python child.
            assert Path(members[0].exe()) == PYTHONW, members[0].exe()
            server_port = int(re.match(r"http://127\.0\.0\.1:(\d+)/", page.url).group(1))
            act(page, members)
            listening = aides.listening(proc)
            assert listening and all(ip == "127.0.0.1" for ip, _port, _name in listening), listening
            assert {port for _ip, port, _name in listening} == {server_port, cdp_port}, listening
            assert aides.outgoing(proc, PYTHON_NAMES) == []
            members = aides.family(proc)
        aides.close(proc)
    finally:
        if proc.poll() is None:
            aides.kill(proc)
    assert not _left(members), _left(members)


def _ocr_folder(page) -> Path:
    ocr = page.evaluate("Editor.api('/api/ocr/status')")
    assert ocr["available"] is True and ocr["missing"] == [] and ocr["variable"] is None, ocr
    return Path(ocr["folder"]).resolve()


def test_shortcut_command_opens_turns_and_saves_a_pdf(installed, browser):
    pdf = installed["run"] / "doc.pdf"
    pdf.write_bytes(e01_pdfs.multi_page_pdf())
    command, cwd = _shortcut_command(installed, pdf)

    def act(page, _members):
        expect(page.locator("#doc-name")).to_have_text("doc.pdf", timeout=20000)
        expect(page.locator("#doc-pages")).to_have_text("3 pages")
        # The app runs from the throwaway root: its languages are the root's tessdata.
        assert _ocr_folder(page) == (installed["root"] / "tessdata").resolve()
        page.get_by_role("button", name="Tourner à droite", exact=True).click()
        expect(page.locator(".messages")).to_contain_text("Rotation à droite", timeout=20000)
        expect(page.locator("#doc-modified")).to_be_visible()
        page.locator("#btn-save-menu").click()
        page.locator("#btn-save").click()
        expect(page.locator("#doc-modified")).to_be_hidden(timeout=20000)

    _drive(command, cwd, browser, installed["run"] / "wv2", act)
    with pymupdf.open(pdf) as doc:
        assert [p.rotation for p in doc] == [90, 0, 0]


def test_shortcut_command_recognises_a_scan_and_saves_its_text(installed, browser, ui):
    pdf = installed["run"] / "scan.pdf"
    pdf.write_bytes(e05_pdfs.gray_png_pdf())
    # Precondition, read apart: the scan has no text before the OCR.
    with pymupdf.open(pdf) as doc:
        if doc[0].get_text().strip():
            raise RuntimeError("precondition: the scan already holds text")
    command, cwd = _shortcut_command(installed, pdf)

    def act(page, _members):
        expect(page.locator("#doc-name")).to_have_text("scan.pdf", timeout=20000)
        # step 09: the command sits in the task Corriger of the rail, closed at start;
        # ui.command opens that task, then gives the button by its exact name
        button = ui.command(page, "Reconnaissance Textuelle du document (OCR)")
        expect(button).to_be_enabled(timeout=20000)
        button.click()
        try:
            expect(page.locator(".message.success").last).to_contain_text("1 page reconnue",
                                                                         timeout=120000)
        except AssertionError as exc:
            raise AssertionError(f"messages: {page.locator('.messages').inner_text()!r}") from exc
        expect(page.locator("#doc-modified")).to_be_visible()
        page.locator("#btn-save-menu").click()
        page.locator("#btn-save").click()
        expect(page.locator("#doc-modified")).to_be_hidden(timeout=20000)

    _drive(command, cwd, browser, installed["run"] / "wv2", act)
    with pymupdf.open(pdf) as doc:
        text = doc[0].get_text()
    missing = [w for w in e05_pdfs.EXPECTED["gray_png"] if w not in text]
    assert not missing, (missing, text)


def test_open_with_command_opens_the_pdf_from_another_folder(installed, browser):
    elsewhere = installed["run"] / "Mes documents"
    elsewhere.mkdir()
    pdf = elsewhere / "facture é.pdf"
    pdf.write_bytes(e01_pdfs.multi_page_pdf())
    root = installed["root"]
    expected = f'"{PYTHONW}" "{root / "packaging" / "launcher.py"}" "%1"'
    assert installed["open_with"] == expected
    # The command of the registry, given as is to CreateProcess, as Windows does.
    command = installed["open_with"].replace("%1", str(pdf))

    def act(page, members):
        expect(page.locator("#doc-name")).to_have_text("facture é.pdf", timeout=20000)
        expect(page.locator("#doc-pages")).to_have_text("3 pages")
        assert _ocr_folder(page) == (root / "tessdata").resolve()
        # Started in the folder of the PDF, the app works in the root.
        assert root.resolve() in {Path(p.cwd()).resolve() for p in _pythons(members)}

    _drive(command, elsewhere, browser, installed["run"] / "wv2", act)
