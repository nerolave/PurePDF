"""Step 85: the banners of the messages lie at the top of the page area for some seconds.

A test that clicks the page there closes them first, by their crosses, as a user does.
"""

from __future__ import annotations


def close_banners(page) -> None:
    cross = page.locator("#toast-slot .toast:not(.toast-leaving) .toast-x")
    while cross.count():
        cross.first.click()
