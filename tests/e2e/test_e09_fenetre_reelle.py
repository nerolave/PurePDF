"""Step 09, recipe points 12 and 15 in the real pywebview window (WebView2), driven by CDP.

Skipped unless EDITOR_TEST_REAL_WINDOW=1: it opens a real window on the desktop.

For every state of point 15 already built, in the two themes, at 1440 and 1024 px wide
(900 and 720 px high, the heights of the captures of the mock-up), the real window and
the mock-up (B-principal.html in the Chromium of Playwright, same size, same device
pixel ratio, same state, theme by ``&theme=``) are captured; the zones bar, rail, panel,
thumbnails and pills are cut out (the content of the PDF page is left out) and written
to ``EDITEUR_PDF_CAPTURES`` (a temporary folder without it):
``<etat>-<theme>-<largeur>-app.png``, ``-maquette.png``, ``-cote.png`` (side by side)
and per zone ``-<zone>-diff.png`` (absolute difference, amplified). The dominant colour
of each zone must equal that of the mock-up within 3 per component.

The width is set by CDP: ``Browser.setWindowBounds`` on the window of the target when
WebView2 accepts it and the page then has the wanted inner size, otherwise
``Emulation.setDeviceMetricsOverride`` (the method used is written to
``methode-largeur.txt`` in the captures folder).

States the mock-up does not show (empty screen, banner of a signed PDF, password window)
are compared on the bar and the rail with the state of the mock-up that has the same
surroundings (#principal, or #signature for a window over a scrim). Lot B2 added the
Signature window (three tabs, white drawing frame), the window « PDF vers images », the pill
of Cocher and the button « … » of a hovered thumbnail, each built by the gestures of a user.

The theme chosen is read again after the window is closed and started again
(``EDITEUR_PDF_PREFERENCES`` on one file of the test for the two starts).

The document is made by the test: six pages, page 1 with paragraphs, page 3 with fields.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

import test_e09_captures_aide as aide
from fixtures import e01_pdfs
from fixtures.e08_fenetre import COPY, _wait_target, back_to_saved, close_windows_of, editor_page, family, free_port

pytestmark = pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                                reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")

SIZES = [(1440, 900), (1024, 720)]
THEMES = ["clair", "sombre"]

APP_ZONES = {"barre": "#toolbar", "rail": "#rail", "panneau": "#side", "vignettes": ".thumbs",
             "pastilles": "#zoom-pill", "pastille-outil": "#tool-pill", "fenetre": "dialog[open]",
             "cadre": "dialog[open] .pad", "plus": ".thumb:hover .more"}
MOCK_ZONES = {"barre": ".top", "rail": ".rail", "panneau": ".panel", "vignettes": ".thumbs",
              "pastilles": ".zoom", "pastille-outil": ".ctx:not([hidden])", "fenetre": ".scrim .dlg",
              "cadre": ".scrim .dlg .pad", "plus": ".thumb.is-menu .more"}
BASE_ZONES = ["barre", "rail", "panneau", "vignettes", "pastilles"]

# state of the application -> (anchor of the mock-up, zones compared)
STATES = {
    "principal": ("principal&mode=corriger", BASE_ZONES),
    "formulaire": ("formulaire", BASE_ZONES),
    "menu": ("menu", BASE_ZONES),
    "structure": ("structure", BASE_ZONES),
    # lot B1: the formatting in the panel (Modifier le paragraphe on a paragraph of page 1)
    # and the chosen word (Corriger le texte), each with the pill of its tool at the top
    "edition": ("edition", BASE_ZONES + ["pastille-outil"]),
    "mot": ("mot", BASE_ZONES + ["pastille-outil"]),
    # lot B2: the Signature window over its scrim (Dessiner, the tab of the mock-up). The panel
    # and the zoom pill are left out: at 1024 px the window covers half of the panel (the two
    # colours tie and the dominant one flips on a few rows) and the pill, translucent, shows the
    # page behind it (page 3 at 100 % in the application, at 125 % and scrolled in the mock-up)
    "signature": ("signature", ["barre", "rail", "vignettes", "fenetre", "cadre"]),
    # the window « PDF vers images » is not drawn in the mock-up: the window of #signature
    "pdf-vers-images": ("signature", ["barre", "rail", "fenetre"]),
    # the pill of Cocher is not drawn either: the pill of #edition
    "cocher": ("edition", ["barre", "rail", "vignettes", "pastille-outil"]),
    # the button « … » of a hovered thumbnail: the mock-up shows it on the thumbnail of #menu
    "plus": ("menu", ["barre", "rail", "vignettes", "plus"]),
}
ALONE = {  # states without a capture of the mock-up: compared on the surroundings
    "vide": ("principal", ["barre", "rail"]),
    "signe": ("principal", ["barre", "rail"]),
    "mot-de-passe": ("signature", ["barre", "rail"]),
}
ETATS_A_VENIR: dict[str, str] = {}  # every state of point 15 is built since lot B2


# Step 96: the window « Signature » holds two frames side by side (mock-up of that step, validated by
# the human on 2026-12-22): 1024 px wide, it covers the thumbnails and a part of the rail.
COVERED = {("signature", 1024): ("rail", "vignettes")}


def _captures_dir(tmp_path) -> Path:
    target = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    target.mkdir(parents=True, exist_ok=True)
    return target


@contextlib.contextmanager
def _window(args, tmp_path, browser_type, ready: str):
    """Start ``python -P -m app <args>``; yield the page once ``ready`` (JS) is true; close and
    check that no process of the family is left (tests/fixtures/e08_fenetre.py, without the
    wait for a document, which the empty screen and the password window do not have)."""
    import psutil

    port = free_port()
    run_dir = Path(tempfile.mkdtemp(dir=tmp_path, prefix="cwd"))
    env = dict(os.environ, EDITOR_CDP_PORT=str(port), EDITOR_CDP_USER_DATA=str(run_dir / "wv2"),
               PYTHONPATH=str(COPY))
    proc = subprocess.Popen([sys.executable, "-P", "-m", "app", *map(str, args)], cwd=run_dir, env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    seen: dict[int, psutil.Process] = {}
    try:
        _wait_target(proc, port)
        browser = browser_type.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=20000)
        page = editor_page(browser)
        page.set_default_timeout(15000)
        # Editor.ready settles once the opening is done: not while the password is asked
        page.wait_for_function("window.Editor && document.readyState === 'complete'", timeout=20000)
        page.wait_for_function(ready, timeout=20000)
        try:
            yield page, browser
        finally:
            for member in family(proc.pid):
                seen[member.pid] = member
            with contextlib.suppress(Exception):
                page.keyboard.press("Escape")
            with contextlib.suppress(Exception):
                back_to_saved(page)
            browser.close()
        for member in family(proc.pid):
            seen[member.pid] = member
        assert close_windows_of(set(seen)) >= 1, "no window of the application to close"
        assert proc.wait(timeout=30) == 0
    finally:
        for member in family(proc.pid):
            seen[member.pid] = member
        if proc.poll() is None:
            for member in seen.values():
                with contextlib.suppress(psutil.NoSuchProcess):
                    member.terminate()
        _gone, alive = psutil.wait_procs(list(seen.values()), timeout=20)
        for member in alive:
            with contextlib.suppress(psutil.NoSuchProcess):
                member.kill()
        assert not alive, f"processes of the application left after the test: {[m.pid for m in alive]}"


def _set_size(page, browser, size, captures) -> None:
    """1440 or 1024 px wide: the window bounds when WebView2 takes them, else an emulation."""
    width, height = size
    method = None
    cdp = page.context.new_cdp_session(page)
    try:
        target = cdp.send("Target.getTargetInfo")["targetInfo"]["targetId"]
        session = browser.new_browser_cdp_session()
        win = session.send("Browser.getWindowForTarget", {"targetId": target})
        inner = page.evaluate("[innerWidth, innerHeight]")
        outer = session.send("Browser.getWindowBounds", {"windowId": win["windowId"]})["bounds"]
        session.send("Browser.setWindowBounds", {"windowId": win["windowId"], "bounds": {
            "width": outer["width"] - inner[0] + width, "height": outer["height"] - inner[1] + height}})
        page.wait_for_timeout(300)
        if page.evaluate("[innerWidth, innerHeight]") == [width, height]:
            method = "Browser.setWindowBounds"
    except Exception as exc:  # noqa: BLE001 (WebView2 may refuse the Browser domain)
        method = None
        reason = str(exc).splitlines()[0]
    else:
        reason = "inner size not reached"
    if method is None:
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": width, "height": height,
                                                        "deviceScaleFactor": 0, "mobile": False})
        page.wait_for_timeout(300)
        method = f"Emulation.setDeviceMetricsOverride (Browser.setWindowBounds: {reason})"
    assert page.evaluate("[innerWidth, innerHeight]") == [width, height]
    with open(captures / "methode-largeur.txt", "a", encoding="utf-8") as out:
        out.write(f"{width}x{height}: {method}\n")


def _click(page, selector, **options):
    box = page.locator(selector).first.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, **options)


def _task(page, name):
    _click(page, f'#rail button[data-task="{name}"]')
    page.wait_for_function("(n) => document.querySelector('#rail button[data-task=\"' + n + '\"]')"
                           ".getAttribute('aria-pressed') === 'true'", arg=name)


def _thumb(page, n, **options):
    _click(page, f'.thumb[data-page="{n - 1}"] .sheet', **options)


def _settle(page):
    page.mouse.move(2, 400)
    page.wait_for_function("""Array.from(document.querySelectorAll('.thumb img'))
        .filter((i) => i.getBoundingClientRect().top < innerHeight)
        .every((i) => i.complete && i.naturalHeight > 0)""")
    page.wait_for_timeout(400)


def _leave_tools(page):
    """Ends what a state left running: the view of the panel by its Annuler, then the tool by
    « Quitter » of its pill (the gestures of the user, not a reset of the page)."""
    for _ in range(4):
        if page.locator("#panel-slot:not([hidden]) .pfoot .btn:not(.primary)").count():
            _click(page, "#panel-slot:not([hidden]) .pfoot .btn:not(.primary)")
        elif page.locator("#tool-pill:not([hidden])").count():
            # « Quitter », never the first button of the pill (Cocher puts « Écrire les marques » there)
            _click(page, '#tool-pill [aria-label="Quitter"]')
        else:
            return
        page.wait_for_timeout(200)


def _on_page(page, x, y, **options):
    """A click on the page image at (x, y) in points of the A4 page of the document."""
    box = page.locator("#page-image").bounding_box()
    page.mouse.click(box["x"] + box["width"] * x / 595, box["y"] + box["height"] * y / 842, **options)


def _set_state(page, state):
    page.keyboard.press("Escape")
    _leave_tools(page)
    if state == "principal":
        _thumb(page, 1)
        _task(page, "corriger")
    elif state == "formulaire":
        _thumb(page, 3)
        _task(page, "formulaire")
    elif state == "structure":
        _thumb(page, 1)
        _task(page, "structure")
    elif state == "menu":
        _task(page, "pages")
        _thumb(page, 1)
        page.keyboard.down("Control")
        _thumb(page, 3)
        page.keyboard.up("Control")
        _thumb(page, 3, button="right")
        page.wait_for_selector("#thumb-menu:not([hidden])")
    elif state == "edition":
        _thumb(page, 1)
        _task(page, "corriger")
        _click(page, "#tool-richtext-paragraph")
        page.wait_for_selector("#tool-pill:not([hidden])")
        page.wait_for_function("document.getElementById('page-image').complete")
        _on_page(page, 200, 150)  # the first paragraph of page 1
        page.wait_for_selector(".e07-zone")
        page.wait_for_selector("#panel-slot[role=toolbar]:not([hidden])")
    elif state == "mot":
        _thumb(page, 1)
        _task(page, "corriger")
        _click(page, "#tool-textedit")
        page.wait_for_selector("#tool-pill:not([hidden])")
        page.wait_for_function("document.getElementById('page-image').complete")
        _on_page(page, 90, 83)  # « Dossier », the first word of the title of page 1
        page.wait_for_selector("#panel-slot:not([hidden]) .ph .back")
    elif state == "signature":
        _thumb(page, 3)
        _task(page, "ajouter")
        _click(page, "#tool-signature")
        page.wait_for_selector("dialog.sig-dlg[open]")
    elif state == "pdf-vers-images":
        _thumb(page, 1)
        _task(page, "convertir")
        _click(page, "#tool-pdf-to-images")
        page.wait_for_selector("#pages-images-dialog[open]")
    elif state == "cocher":
        _thumb(page, 1)
        _task(page, "ajouter")
        _click(page, "#tool-cocher")
        page.wait_for_selector("#tool-pill:not([hidden])")
    elif state == "plus":
        _thumb(page, 1)
        _task(page, "pages")
    _settle(page)
    if state == "plus":  # the pointer over the second thumbnail: its button « … » shows
        box = page.locator('.thumb[data-page="1"] .sheet').bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.wait_for_selector('.thumb[data-page="1"] .more', state="visible")
        page.wait_for_timeout(300)


def _theme(page, theme):
    if page.evaluate("document.documentElement.dataset.theme") != theme:
        _click(page, "#btn-theme")
    page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)


# parts of a zone left out of its dominant colour: the miniatures of the pages (PDF content)
HOLES = {"vignettes": ".sheet"}


def _boxes(page, zones):
    """Per zone its box and the boxes of its holes, relative to the zone."""
    return page.evaluate("""([zones, holes]) => Object.fromEntries(Object.entries(zones).map(([k, sel]) => {
        const el = document.querySelector(sel);
        const r = el && el.getClientRects().length ? el.getBoundingClientRect() : null;
        if (!r) return [k, null];
        const inner = holes[k] ? Array.from(el.querySelectorAll(holes[k])).map((h) => {
            const b = h.getBoundingClientRect();
            return {x: b.x - r.x, y: b.y - r.y, width: b.width, height: b.height};
        }) : [];
        return [k, {x: r.x, y: r.y, width: r.width, height: r.height, holes: inner}];
    }))""", [zones, HOLES])


class _Bench:
    """The mock-up page of Playwright, and the list of gaps of the whole test."""

    def __init__(self, browser, captures):
        self.browser = browser
        self.captures = captures
        self.gaps: list[str] = []
        self.summary: list[dict] = []
        self.refused: list[str] = []
        self.context = None

    def mockup(self, anchor, theme, size, scale):
        if self.context is None or self.context_key != (size, scale):
            if self.context:
                self.context.close()
            self.context = self.browser.new_context(viewport={"width": size[0], "height": size[1]},
                                                    device_scale_factor=scale, reduced_motion="reduce")
            self.refused += aide.guard_mockup(self.context)
            self.context_key = (size, scale)
            self.page = self.context.new_page()
        self.page.goto("about:blank")
        self.page.goto(aide.mockup_url(anchor.split("&")[0], theme) + "".join(
            "&" + p for p in anchor.split("&")[1:]))
        self.page.wait_for_function("document.documentElement.dataset.ready === '1'")
        self.page.mouse.move(2, 400)
        self.page.wait_for_timeout(200)
        return self.page

    def compare(self, app_page, state, anchor, zones, theme, size):
        scale = app_page.evaluate("devicePixelRatio")
        stem = f"{state}-{theme}-{size[0]}"
        shot_app = aide.pixmap(app_page.screenshot())
        mock = self.mockup(anchor, theme, size, scale)
        shot_mock = aide.pixmap(mock.screenshot())
        shot_app.save(str(self.captures / f"{stem}-app.png"))
        shot_mock.save(str(self.captures / f"{stem}-maquette.png"))
        aide.side_by_side(shot_app, shot_mock).save(str(self.captures / f"{stem}-cote.png"))
        app_boxes = _boxes(app_page, {z: APP_ZONES[z] for z in zones})
        mock_boxes = _boxes(mock, {z: MOCK_ZONES[z] for z in zones})
        for zone in zones:
            a, m = app_boxes[zone], mock_boxes[zone]
            if not a or not m:
                self.gaps.append(f"{stem} {zone}: zone missing (app {bool(a)}, mock-up {bool(m)})")
                continue
            za, zm = aide.crop(shot_app, a, scale), aide.crop(shot_mock, m, scale)
            aide.diff(za, zm).save(str(self.captures / f"{stem}-{zone}-diff.png"))
            da = aide.dominant(za, a["holes"], scale)
            dm = aide.dominant(zm, m["holes"], scale)
            ok = aide.close_enough(da, dm)
            self.summary.append({"capture": stem, "zone": zone, "app": da, "maquette": dm, "ok": ok})
            if not ok:
                self.gaps.append(f"{stem} {zone}: dominant colour app {da}, mock-up {dm}")

    def close(self):
        if self.context:
            self.context.close()
        (self.captures / "resume.json").write_text(json.dumps(self.summary, indent=1), encoding="utf-8")


@pytest.fixture
def bench(browser, tmp_path):
    item = _Bench(browser, _captures_dir(tmp_path))
    yield item
    item.close()


def test_states_match_the_mockup_and_the_theme_is_kept(browser, tmp_path, bench, _preferences_file):
    pdf = tmp_path / "dossier-inscription-2026.pdf"
    pdf.write_bytes(aide.atelier_pdf())
    ready = "Editor.state.doc && document.querySelectorAll('.thumb').length === 6"
    with _window([pdf], tmp_path, browser.browser_type, ready) as (page, cdp_browser):
        assert page.evaluate("document.documentElement.dataset.theme") == "clair", "clair at the first start"
        for theme in THEMES:
            _theme(page, theme)
            for size in SIZES:
                _set_size(page, cdp_browser, size, bench.captures)
                for state, (anchor, zones) in STATES.items():
                    _set_state(page, state)
                    covered = COVERED.get((state, size[0]), ())
                    bench.compare(page, state, anchor, [z for z in zones if z not in covered], theme, size)
                page.keyboard.press("Escape")
    assert json.loads(_preferences_file.read_text(encoding="utf-8"))["theme"] == "sombre"
    with _window([pdf], tmp_path, browser.browser_type, ready) as (page, _cdp):
        assert page.evaluate("document.documentElement.dataset.theme") == "sombre", \
            "the theme chosen before the restart is not the one shown"
    assert not bench.refused, f"the mock-up made requests: {bench.refused}"
    assert not bench.gaps, f"{len(bench.gaps)} zones differ from the mock-up:\n" + "\n".join(bench.gaps)


@pytest.mark.parametrize("state", list(ALONE))
def test_states_without_mockup_capture_match_their_surroundings(browser, tmp_path, bench, state,
                                                               _preferences_file):
    if state == "vide":
        args, ready = [], "!Editor.state.doc && !document.getElementById('empty-state').hidden"
    elif state == "signe":
        pdf = tmp_path / "signe.pdf"
        pdf.write_bytes(e01_pdfs.signed_pdf())
        args, ready = [pdf], "Editor.state.doc && !document.getElementById('signature-warning').hidden"
    else:
        pdf = tmp_path / "protege.pdf"
        pdf.write_bytes(e01_pdfs.encrypted_pdf())
        args, ready = [pdf], "document.getElementById('password-dialog').open"
    anchor, zones = ALONE[state]
    # one start per theme, the preference written before it as the route writes it: the theme
    # button of the password state sits under the scrim of the open dialog
    for theme in THEMES:
        _preferences_file.parent.mkdir(parents=True, exist_ok=True)
        _preferences_file.write_text(json.dumps({"theme": theme}), encoding="utf-8")
        with _window(args, tmp_path, browser.browser_type, ready) as (page, cdp_browser):
            page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
            for size in SIZES:
                _set_size(page, cdp_browser, size, bench.captures)
                _settle(page)
                bench.compare(page, state, anchor, zones, theme, size)
            if state == "mot-de-passe":
                page.keyboard.press("Escape")
    assert not bench.refused, f"the mock-up made requests: {bench.refused}"
    assert not bench.gaps, f"{len(bench.gaps)} zones differ from the mock-up:\n" + "\n".join(bench.gaps)


def test_no_state_is_left_to_build():
    assert not ETATS_A_VENIR, f"states of point 15 not built: {sorted(ETATS_A_VENIR)}"
