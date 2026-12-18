"""The disabled command « Supprimer » keeps its red icon at full strength, the other disabled commands dim theirs.

Recette 09, points 4 and 11 (the commands of the task in the panel; the empty screen, where
the commands of Pages are shown disabled). app.css dims the icon of a disabled command
(``.cmd:disabled .ci{color:var(--line-strong);...}``), but the rule of the red icon
(``.cmd.danger .ci{color:var(--danger)}``), of the same weight and written after it, wins:
without a document, « Supprimer » shows a grey name beside an icon as red as when it can be
clicked (rgb(179, 38, 30) in the light theme, rgb(255, 130, 116) in the dark one), and its
key hint « Suppr » is not dimmed either, while « Tourner à gauche » and the others are grey
all over.

Expected: disabled, the icon of « Supprimer » has the colour of the icon of the other
disabled commands.
"""

from __future__ import annotations

from playwright.sync_api import expect

_ICON = "(b) => getComputedStyle(b.querySelector('.ci')).color"


def test_disabled_supprimer_dims_its_icon_like_the_other_disabled_commands(page):
    side = page.locator("#side")
    rotate = side.get_by_role("button", name="Tourner à gauche", exact=True)
    delete = side.get_by_role("button", name="Supprimer", exact=True)
    expect(rotate).to_be_visible()
    expect(rotate).to_be_disabled()  # the decor: no document, the commands of Pages are disabled
    expect(delete).to_be_disabled()

    dimmed, icon = rotate.evaluate(_ICON), delete.evaluate(_ICON)

    assert icon == dimmed, (
        f"the icon of the disabled « Supprimer » is {icon}, the icon of the disabled "
        f"« Tourner à gauche » is {dimmed}")
    key = delete.evaluate("(b) => b.querySelector('kbd') && getComputedStyle(b.querySelector('kbd')).color")
    assert key in (None, dimmed), f"the key hint of the disabled « Supprimer » is {key}, not {dimmed}"


def test_enabled_supprimer_keeps_its_red_icon(page, ui):
    """With a document, « Supprimer » can be clicked and its icon is red again (the danger colour)."""
    import test_e09_captures_aide as aide

    ui.open_bytes(page, "atelier.pdf", aide.atelier_pdf())
    ui.wait_open(page, "atelier.pdf", 6)
    ui.open_task(page, "Pages")
    side = page.locator("#side")
    delete = side.get_by_role("button", name="Supprimer", exact=True)
    expect(delete).to_be_enabled()
    red = delete.evaluate("(b) => { const s = document.createElement('span'); s.style.color = 'var(--danger)';"
                          " b.parentNode.append(s); const v = getComputedStyle(s).color; s.remove(); return v; }")

    assert delete.evaluate(_ICON) == red
