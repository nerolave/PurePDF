"""Step 37, recipe point 7 (geste 19 of the test sheet), validator t2: on a Mac, Cmd+P prints an empty page.

Defect: in the window of pywebview on macOS (pywebview 6.2.1, pinned in requirements/mac.txt), the page's
``window.print`` is replaced by pywebview itself (webview/js/customize.js, platform "cocoa"):
``window.print = function () { window.webkit.messageHandlers.browserDelegate.postMessage('print') }``.
The message reaches Python later (cocoa.py, ``userContentController_didReceiveScriptMessage_``), which
runs ``print_webview``: an NSPrintOperation on the web view, shown as a sheet. So ``window.print()``
returns at once. print.js (step 17) removes its print view (#print-view, the images of the pages) as
soon as ``window.print()`` returns (``finally { finish(); }``), which on Windows is after the dialog.
On a Mac the print operation renders the page after that removal: under ``@media print`` every child
of body but #print-view is hidden (app.css), and #print-view is gone, so the preview of geste 19
(« la fenêtre d'impression du Mac, avec l'aperçu des pages ») shows blank sheets.

The test makes the page a Mac page (navigator.platform "MacIntel", as test_e37_cmd.py does) and puts
in place of window.print what pywebview's cocoa platform puts there: a message to the native side,
handled after the script that sent it. When that handler runs, it reads what a print would render.

Expected: when the native print of the window runs, the print view still holds one printed page per
page of the document (any fix that keeps it until the print is done, or that prints otherwise
through the bridge, passes).
Not confirmed on a real Mac (none here): deduced from the code of pywebview 6.2.1 that the kit ships.
"""

from __future__ import annotations

from playwright.sync_api import expect

from fixtures import e02_pdfs as f2
from fixtures import e08_pdfs as f8

MAC = "Object.defineProperty(Navigator.prototype, 'platform', { get: () => 'MacIntel' });"
# What webview/js/customize.js of pywebview 6.2.1 does on the platform "cocoa" (main frame), and the
# native side that handles the message after the script that posted it (cocoa.py, print_webview).
COCOA_PRINT = """
if (window.top === window) {
  window.__e37_prints = [];
  window.print = function () {
    // window.webkit.messageHandlers.browserDelegate.postMessage('print'): handled by Python later
    setTimeout(() => {
      const view = document.getElementById('print-view');
      window.__e37_prints.push(view ? view.querySelectorAll('.print-page').length : 0);
    }, 0);
  };
}
"""


def test_cmd_p_on_a_mac_prints_the_pages_not_an_empty_sheet(browser, server):
    context = browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    try:
        context.add_init_script(MAC)
        context.add_init_script(COCOA_PRINT)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        assert page.evaluate("Editor.mac === true")
        f2.open_doc(page, f8.named_pages_pdf(2), "logiciel.pdf")
        expect(page.locator("#page-image")).to_be_visible()

        page.locator("#viewer").click(position={"x": 20, "y": 20})
        page.keyboard.press("Meta+p")
        page.locator("#print-scope-dialog button[value=ok]").click()  # step 53: confirm the scope window
        page.wait_for_function("window.__e37_prints.length > 0")
        page.wait_for_timeout(300)
        printed = page.evaluate("window.__e37_prints")
        assert printed == [2], (
            f"pages in the print view when the native print of the Mac runs: {printed} (expected [2]); "
            "print.js removed its view as soon as window.print() returned")
    finally:
        context.close()
