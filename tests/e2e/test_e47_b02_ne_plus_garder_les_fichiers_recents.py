"""Step 47, defect B02: « Ne plus garder les fichiers récents » hidden under the floating zoom bar at 1024 x 600.

Recipe point 9 offers a button « Ne plus garder les fichiers récents »; the home screen must hold
in a window 1024 px wide with more than twenty rows. Observed: in a window of 1024 x 600 with a
full list, the button sits exactly under the floating zoom bar of the empty screen (#empty-state
does not scroll: its content fits, the bar is laid over it), so the user can neither see nor click
it. It is reachable from 640 px of height. Expected: the button can be brought into view and
clicked (nothing laid over it once scrolled into view).
"""

from __future__ import annotations

import httpx
from playwright.sync_api import expect

from fixtures import e01_pdfs
from test_e47_garde_preferences import never_the_real_preferences  # noqa: F401 - autouse: never the real folder of the preferences


def test_no_longer_keep_is_reachable_in_a_window_of_1024_by_600(page, server, tmp_path):
    folder = tmp_path / "dossier"
    folder.mkdir()
    for i in range(22):
        target = folder / f"doc {i:02d}.pdf"
        target.write_bytes(e01_pdfs.simple_pdf())
        reply = httpx.post(server.url + "/api/recents/open", json={"path": str(target)}, timeout=20,
                           headers=server.headers())
        assert reply.status_code == 200, reply.text
    page.set_viewport_size({"width": 1024, "height": 600})
    page.evaluate("Editor.recents.refresh()")
    expect(page.locator("#rc-home .rc-row")).to_have_count(20)  # precondition: a full list

    forget = page.get_by_role("button", name="Ne plus garder les fichiers récents")
    expect(forget).to_have_count(1)
    forget.scroll_into_view_if_needed()
    hit = page.evaluate("""() => {
      const f = document.getElementById('rc-forget');
      const b = f.getBoundingClientRect();
      const at = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
      return {on: !!at && (at === f || f.contains(at)), what: at ? String(at.className || at.tagName) : null,
              top: b.top, bottom: b.bottom, height: innerHeight};
    }""")
    assert hit["on"], f"« Ne plus garder les fichiers récents » is under another element: {hit}"


HIT = """(id) => {
  const f = document.getElementById(id);
  const b = f.getBoundingClientRect();
  const at = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
  const box = document.getElementById('empty-state').getBoundingClientRect();
  return {on: !!at && (at === f || f.contains(at)), what: at ? String(at.className || at.tagName) : null,
          inside: b.top >= box.top && b.bottom <= box.bottom};
}"""


def test_every_command_of_the_home_screen_is_clear_of_the_floats_at_every_height(page, server, tmp_path):
    """Every command of the home screen (both buttons of #empty-state, the rows, « Effacer la
    liste », « Ne plus garder ») can be brought into view and clicked, nothing laid over it, from
    600 px of height, in both themes; a focus that arrives by Tab shows it clear of the floats."""
    folder = tmp_path / "dossier"
    folder.mkdir()
    for i in range(22):
        target = folder / f"doc {i:02d}.pdf"
        target.write_bytes(e01_pdfs.simple_pdf())
        reply = httpx.post(server.url + "/api/recents/open", json={"path": str(target)}, timeout=20,
                           headers=server.headers())
        assert reply.status_code == 200, reply.text
    page.evaluate("Editor.recents.refresh()")
    expect(page.locator("#rc-home .rc-row")).to_have_count(20)
    page.evaluate("""() => document.querySelectorAll('#empty-state button')
        .forEach((b, i) => { if (!b.id) b.id = 'probe-' + i; })""")
    ids = page.evaluate("[...document.querySelectorAll('#empty-state button')].map(b => b.id)")
    for needed in ("btn-open-empty", "btn-new-empty", "rc-clear", "rc-forget"):
        assert needed in ids, ids
    gaps = []
    for theme in ("clair", "sombre"):
        if page.evaluate("document.documentElement.dataset.theme") != theme:
            page.locator("#btn-theme").click()
        page.wait_for_function("(t) => document.documentElement.dataset.theme === t", arg=theme)
        for width, height in ((1024, 600), (1024, 640), (1280, 720), (1024, 768)):
            page.set_viewport_size({"width": width, "height": height})
            page.wait_for_timeout(50)
            for ident in ids:
                page.locator("#" + ident).scroll_into_view_if_needed()
                hit = page.evaluate(HIT, ident)
                if not (hit["on"] and hit["inside"]):
                    gaps.append(f"{theme} {width}x{height} scrolled, {ident}: {hit}")
            # by the keyboard: from the first button, Tab up to « Ne plus garder »
            page.evaluate("document.getElementById('empty-state').scrollTop = 0")
            page.locator("#btn-open-empty").focus()
            for _ in range(80):
                if page.evaluate("document.activeElement && document.activeElement.id") == "rc-forget":
                    break
                page.keyboard.press("Tab")
            else:
                gaps.append(f"{theme} {width}x{height}: Tab never reached rc-forget")
                continue
            page.wait_for_timeout(50)
            hit = page.evaluate(HIT, "rc-forget")
            if not (hit["on"] and hit["inside"]):
                gaps.append(f"{theme} {width}x{height} by Tab, rc-forget: {hit}")
    assert not gaps, "\n".join(gaps)
