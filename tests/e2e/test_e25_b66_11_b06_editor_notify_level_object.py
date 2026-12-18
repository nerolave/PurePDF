"""Step 25, B66 (11/B06): Editor.notify(level, Object.create(null)) raises a TypeError.

Defect: notify of app/static/core.js turned its text into a string by String(text), which
raises « Cannot convert object to primitive value » for an object without prototype (and for
any object whose conversion throws), while every other non string (undefined, null, number,
object, list, Symbol, DOM element) is shown as text.

Expected: no error and no markup injected for a text that is not a string: a line is shown,
as text.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e01_pdfs


def test_notify_of_a_text_that_cannot_be_converted_shows_a_line(page, ui):
    ui.open_bytes(page, "simple.pdf", e01_pdfs.simple_pdf())
    ui.wait_open(page, "simple.pdf", 1)
    got = page.evaluate("""() => {
        const out = [];
        const texts = [Object.create(null),
                       {toString() { throw new Error('no'); }},
                       {[Symbol.toPrimitive]() { return {}; }},
                       Object.assign(Object.create(null), {html: '<img src=x onerror=window.__hit=1>'})];
        for (const t of texts) {
            try {
                const line = Editor.notify('info', t);
                out.push(line ? line.textContent : 'no line');
            } catch (e) { out.push('raised ' + e.name + ': ' + e.message); }
        }
        return out;
    }""")
    assert not [g for g in got if g.startswith("raised") or g == "no line"], got
    expect(page.locator("#messages .message img")).to_have_count(0)
    assert page.evaluate("window.__hit") is None
