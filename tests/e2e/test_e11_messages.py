"""Step 11, recipe points 1 to 7: the messages written in the box « Messages » of the panel.

Points 1 and 2, changed by the human on 2026-12-23: the box left the screen, #messages is the
history a screen reader alone finds. Point 3: a line .message.<level>, the icon of
its level in its colour, the text, the time HH:MM; the most recent at the top and last in the
document; the textContent of a line is its text alone. Point 4: a repetition replaces its line
by a new one at the top with its count (« ×5 »), accessible name included. Point 5: no line
leaves by itself; the box keeps 50 lines. Point 6, changed by step 85 (test_e85_bandeau.py): the
panel open or closed, each message also has its banner (.toast, never .message) at the top of the
page area. Point 7: captures of the real WebView2 window (skipped without EDITOR_TEST_REAL_WINDOW=1).
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

import test_e09_captures_aide as aide
from volet_droit import toggle_panel

CLICK = "Cliquez sur un paragraphe, un titre ou un élément de liste."
ERROR = "L'opération « Remplacer » a échoué."
LEVELS = {"info": "accent", "success": "ok", "warning": "warn", "error": "danger"}


def _open(page, ui):
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)


def _notify(page, level, text):
    page.evaluate("([l, t]) => Editor.notify(l, t)", [level, text])


def _lines(page):
    return page.locator("#messages .message")


def _rect(page, selector):
    return page.evaluate("(s) => { const r = document.querySelector(s).getBoundingClientRect();"
                         " return {top: r.top, bottom: r.bottom, left: r.left, right: r.right,"
                         " height: r.height, width: r.width}; }", selector)


def test_the_history_is_out_of_sight_and_the_panel_takes_its_room(page, ui):
    """Decision of the human, 2026-12-23: the banners of the top say every message."""
    _open(page, ui)
    history = page.locator("#messages")
    expect(history).to_have_count(1)
    assert page.evaluate("!!document.querySelector('#side #messages')")
    _notify(page, "info", "Un message de plus")
    box = _rect(page, "#msgbox")
    assert box["width"] <= 1 and box["height"] <= 1, box
    assert page.evaluate("getComputedStyle(document.getElementById('msgbox')).clipPath") == "inset(50%)"
    # the content of the task goes down to the bottom of the panel
    body, side = _rect(page, "#side > .pview:not([hidden])"), _rect(page, "#side")
    assert abs(side["bottom"] - body["bottom"]) <= 2, (body, side)
    # nothing in it takes the focus
    assert page.locator("#msgbox").evaluate("e => e.querySelectorAll('button, a, input, [tabindex]').length") == 0
    expect(page.locator(".toast").last).to_have_text("Un message de plus")


def test_a_line_has_its_level_icon_text_and_time_the_most_recent_at_the_top(page, ui):
    _open(page, ui)
    before = time.strftime("%H:%M")
    for level in LEVELS:
        _notify(page, level, f"Message de niveau {level}")
    after = time.strftime("%H:%M")
    gaps = []
    for level, var in LEVELS.items():
        line = page.locator(f"#messages .message.{level}", has_text=f"Message de niveau {level}")
        expect(line).to_have_count(1)
        expect(line).to_have_text(f"Message de niveau {level}")  # time and count out of the text
        got = line.evaluate("""(e, v) => {
          const probe = document.createElement('span'); probe.style.color = 'var(--' + v + ')';
          document.body.appendChild(probe); const want = getComputedStyle(probe).color; probe.remove();
          const meta = e.querySelector('.msg-meta');
          return {icon: getComputedStyle(e.querySelector('svg.ic')).color, want,
                  href: e.querySelector('svg.ic use').getAttribute('href'),
                  time: getComputedStyle(meta, '::after').content};
        }""", var)
        if got["icon"] != got["want"]:
            gaps.append(f"{level}: icon {got['icon']}, variable --{var} {got['want']}")
        if not re.fullmatch(r'"\d\d:\d\d"', got["time"]) or got["time"].strip('"') not in (before, after):
            gaps.append(f"{level}: time shown {got['time']}, clock {before} to {after}")
    assert not gaps, gaps
    # the most recent: last in the document, first on screen
    expect(_lines(page).last).to_have_text("Message de niveau error")
    tops = _lines(page).evaluate_all("els => els.map((e) => e.getBoundingClientRect().top)")
    assert tops == sorted(tops, reverse=True), tops


def test_five_identical_calls_make_one_line_counting_five(page, ui):
    _open(page, ui)
    for _ in range(5):
        _notify(page, "info", CLICK)
    lines = page.locator("#messages .message.info", has_text=CLICK)
    expect(lines).to_have_count(1)
    expect(lines).to_have_text(CLICK)
    expect(lines).to_have_attribute("data-count", "5")
    shown = lines.evaluate("e => getComputedStyle(e.querySelector('.msg-meta'), '::before').content")
    assert shown == '"×5"', shown
    expect(lines).to_have_accessible_name(re.compile(r"×5"))
    expect(lines).to_have_accessible_name(re.compile(re.escape(CLICK)))
    # another message between: the repetition comes back at the top, a new element
    lines.evaluate("e => e.dataset.seen = '1'")
    _notify(page, "error", ERROR)
    _notify(page, "info", CLICK)
    expect(lines).to_have_count(1)
    expect(page.locator("#messages .message.info:not([data-seen])", has_text=CLICK)).to_have_count(1)
    expect(_lines(page).last).to_have_text(CLICK)
    expect(_lines(page).last).to_have_attribute("data-count", "6")
    # same text, other level: a line of its own
    _notify(page, "warning", CLICK)
    expect(page.locator("#messages .message", has_text=CLICK)).to_have_count(2)


def test_no_line_leaves_by_itself_and_fifty_are_kept(page, ui):
    _open(page, ui)
    _notify(page, "error", ERROR)
    page.wait_for_timeout(9000)  # past the life of the bubble
    expect(page.locator("#messages .message.error")).to_have_text(ERROR)
    for i in range(60):
        _notify(page, "info", f"Message numéro {i}")
    expect(_lines(page)).to_have_count(50)
    expect(_lines(page).last).to_have_text("Message numéro 59")
    expect(_lines(page).first).to_have_text("Message numéro 10")
    expect(page.locator("#messages .message.error")).to_have_count(0)


def test_a_banner_with_the_panel_open_or_closed_and_the_lines_in_the_box(page, ui):
    _open(page, ui)
    banners = page.locator(".toast")
    expect(banners).to_have_text(["Document ouvert\u00a0: dossier.pdf"])  # step 85: the panel is open
    _notify(page, "error", ERROR)
    expect(banners.last).to_have_text(ERROR)
    assert banners.last.evaluate("e => !e.classList.contains('message') && !e.querySelector('.message')")
    toggle_panel(page)
    expect(page.locator("#side")).to_be_hidden()
    _notify(page, "info", "Un message neuf")
    expect(banners.last).to_have_text("Un message neuf")
    stage, banner = _rect(page, "#stage"), banners.first.bounding_box()
    assert banner["y"] < stage["top"] + stage["height"] * 0.2
    # the lines were written in the history; the banners stay when the panel opens again
    toggle_panel(page)
    expect(page.locator("#messages .message.error")).to_have_text(ERROR)
    expect(_lines(page).last).to_have_text("Un message neuf")
    expect(banners.filter(has_text=ERROR)).to_have_count(1)


# ---- point 7: captures of the real window -------------------------------------------------

def _captures_dir(tmp_path) -> Path:
    target = Path(os.environ.get("EDITEUR_PDF_CAPTURES") or tmp_path / "captures")
    target.mkdir(parents=True, exist_ok=True)
    return target


@pytest.mark.skipif(os.environ.get("EDITOR_TEST_REAL_WINDOW") != "1",
                    reason="set EDITOR_TEST_REAL_WINDOW=1 to drive the real window")
def test_captures_of_the_real_window(browser, tmp_path):
    from fixtures.e08_fenetre import real_window
    from test_e09_fenetre_reelle import _set_size

    captures = _captures_dir(tmp_path)
    pdf = tmp_path / "dossier-inscription-2026.pdf"
    pdf.write_bytes(aide.atelier_pdf())
    written = []
    with real_window(pdf, tmp_path, browser.browser_type, ready_pages=6) as page:
        cdp_browser = page.context.browser
        for _ in range(5):
            _notify(page, "info", CLICK)
        _notify(page, "error", ERROR)
        expect(page.locator("#messages .message.info", has_text=CLICK)).to_have_attribute("data-count", "5")
        for width, height in ((1440, 900), (1024, 720)):
            _set_size(page, cdp_browser, (width, height), captures)
            for theme in ("clair", "sombre"):
                if page.evaluate("document.documentElement.dataset.theme") != theme:
                    page.locator("#btn-theme").click()
                    page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
                page.mouse.move(2, 400)
                page.wait_for_timeout(400)
                target = captures / f"messages-{theme}-{width}.png"
                page.screenshot(path=str(target))
                written.append(target)
        toggle_panel(page)
        expect(page.locator("#side")).to_be_hidden()
        _notify(page, "success", "Document enregistré\u00a0: dossier-inscription-2026.pdf")
        expect(page.locator(".toast.success", has_text="Document enregistré")).to_have_count(1)
        target = captures / "messages-bulle-panneau-ferme.png"
        page.screenshot(path=str(target))
        written.append(target)
        toggle_panel(page)
    assert all(p.stat().st_size > 10000 for p in written), written
