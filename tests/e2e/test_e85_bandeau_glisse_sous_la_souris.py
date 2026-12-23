"""Step 85, ergonomics: a new message makes the banners slide under the mouse, and the click on the
cross of one closes another, an error not read (recipe points 3 and 4).

Defect: three banners, the mouse on the cross of the second one. A fourth message comes: the first
banner is removed at once and the others go up by one place, so the cross under the mouse is now
the one of the third banner, an error. The click meant for the second banner closes that error,
which the user has not read; the banner aimed at is still there.

Expected: while the mouse is on a banner none moves under it, as core.js says of its clock (« so
that none moves under the mouse »): the click closes the banner aimed at, and the error stays.
"""

from __future__ import annotations

import test_e09_captures_aide as aide

BANNER = "#toast-slot .toast:not(.toast-leaving)"


def _notify(page, level, text):
    page.evaluate("([l, t]) => { Editor.notify(l, t); }", [level, text])


def test_the_click_closes_the_banner_aimed_at_when_another_message_comes(page, ui):
    ui.open_bytes(page, "dossier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "dossier.pdf", 6)
    page.evaluate("document.querySelectorAll('#toast-slot .toast').forEach((b) => b.remove())")
    _notify(page, "info", "Premier")
    _notify(page, "info", "Deuxième")
    _notify(page, "error", "Une erreur non lue")
    banners = page.locator(BANNER)
    if banners.all_inner_texts() != ["Premier", "Deuxième", "Une erreur non lue"]:
        raise RuntimeError(f"unexpected decor: {banners.all_inner_texts()}")
    cross = banners.nth(1).locator(".toast-x").bounding_box()
    page.mouse.move(cross["x"] + cross["width"] / 2, cross["y"] + cross["height"] / 2)
    page.wait_for_timeout(100)
    if not banners.nth(1).evaluate("b => b.matches(':hover')"):
        raise RuntimeError("the mouse is not on the second banner")
    _notify(page, "success", "Quatrième")
    page.wait_for_timeout(100)
    page.mouse.down()
    page.mouse.up()
    page.wait_for_timeout(400)
    left = banners.all_inner_texts()
    assert "Une erreur non lue" in left and "Deuxième" not in left, left
