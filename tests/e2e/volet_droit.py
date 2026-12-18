"""Step 67: the panel of the right is folded by its arrow and opened again by its tab.

Until step 67 a test hid and showed the panel by the button #btn-side of the rail, now gone. Its
click becomes ``toggle_panel(page)``: the arrow « Fermer le panneau » of the panel shown when the
panel is open, the tab « Rouvrir le panneau » at the right edge of the page area when it is folded.
``PanelToggle(page)`` stands for the old locator in a test that kept it in a variable.
"""

from __future__ import annotations


def toggle_panel(page, timeout: float | None = None) -> None:
    kwargs = {} if timeout is None else {"timeout": timeout}
    if page.locator("#app-frame").get_attribute("data-volet", **kwargs) == "ferme":
        page.locator("#volet-droite-languette").click(**kwargs)
    else:
        page.locator("#side .panel-close:visible").first.click(**kwargs)


class PanelToggle:
    def __init__(self, page) -> None:
        self.page = page

    def click(self, timeout: float | None = None) -> None:
        toggle_panel(self.page, timeout)
