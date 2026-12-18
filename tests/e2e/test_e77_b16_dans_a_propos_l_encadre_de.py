"""Step 77, B16: in « À propos », the box of the update came before the logo.

Defect (full proof of the pilot on 9cb2077, tests/e2e/test_e76_logo.py::test_about_opens_on_the_logo):
apropos.js sent editor:about-top before it drew the logo, and mise_a_jour.js prepended its box, so
the box, even hidden, was the first child of the view and the logo the second.
Expected: the logo stays at the head of the view (step 76); the box of the update comes right after it.
"""

from __future__ import annotations

from playwright.sync_api import expect


def test_the_logo_stays_first_and_the_box_follows_it(make_server, make_page):
    page = make_page(make_server())
    page.evaluate("document.getElementById('btn-about').click()")
    logo = page.locator("#panel-slot .about-logo")
    expect(logo).to_have_count(1)
    page.wait_for_function("document.getElementById('e77-box') !== null")
    assert logo.evaluate("i => i === i.parentElement.firstElementChild")
    assert page.evaluate(
        "document.getElementById('e77-box').previousElementSibling.classList.contains('about-logo')")
