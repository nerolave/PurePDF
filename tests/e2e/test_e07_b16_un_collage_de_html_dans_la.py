"""B16: HTML pasted into the editing zone of "Modifier le paragraphe" was inserted as HTML.

The zone is a contentEditable element: a paste of rich text (text/html on the
clipboard, as copying from a web page or a mail gives) put its elements into the zone
as they were. An <img> of the pasted HTML was loaded by the page, an outgoing network
request outside 127.0.0.1 (CLAUDE.md, convention 3: no outgoing network call), and its
bold text of 40 px showed in the zone without being what is written.

Expected: whatever enters the zone otherwise than by typing (paste by Ctrl+V,
Maj+Inser or the context menu, drag and drop) enters as plain text at the caret, in
the passage where it falls (it takes that passage's formatting), with no element nor
attribute of the clipboard; no request leaves 127.0.0.1; after « Valider » the pasted
text reads back from the PDF.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from fixtures import e07_pdfs

REMOTE = "http://192.0.2.10/pixel.png"  # TEST-NET-1: never routed, and aborted below
HTML = (f'<p>avant <img src="{REMOTE}" width="40" height="40" onerror="window.__pwned=1"> apres '
        f'<b style="font-size:40px">gros</b> <a href="http://192.0.2.10/">lien</a>'
        f'<script>window.__pwned=1</script><style>.e07-zone{{color:red}}</style></p>')
PLAIN = "avant apres gros lien"

# every element of the zone, with what marks it as foreign
FOREIGN = """() => {
    const zone = document.querySelector('.e07-zone');
    const out = [];
    for (const el of zone.querySelectorAll('*')) {
        const ok = (el.tagName === 'SPAN' && el.classList.contains('e07-span')) || el.tagName === 'BR';
        if (!ok) out.push(el.outerHTML.slice(0, 120));
        for (const a of el.attributes) {
            if (/^on/i.test(a.name)) out.push('attribute ' + a.name);
        }
        if (/40px/.test(el.getAttribute('style') || '')) out.push('style of the clipboard: ' + el.getAttribute('style'));
    }
    return out;
}"""


LAST_SPAN = """(() => { const all = document.querySelectorAll('.e07-zone .e07-span');
    const s = all[all.length - 1]; return {bold: s.dataset.bold, size: s.dataset.size}; })()"""


def _outside(page):
    return [u for u in page.requests if urlsplit(u).hostname not in ("127.0.0.1", "localhost")]


def _open_zone(page, ui):
    page.route("http://192.0.2.10/**", lambda route: route.abort())
    ui.open_bytes(page, "rapport.pdf", e07_pdfs.CASES["rapport"]["build"]())
    ui.wait_open(page, "rapport.pdf", 1)
    page.wait_for_function("document.getElementById('page-image').complete")
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    b = next(x for x in a["blocks"] if x["type"] == "paragraphe")
    ui.command(page, "Modifier le paragraphe").click()
    box = page.locator("#page-image").bounding_box()
    width = page.evaluate("Editor.state.doc.pages[Editor.state.page].width")
    s = box["width"] / width
    r = b["display_rect"]
    page.locator("#page-image").click(position={"x": (r[0] + r[2]) / 2 * s, "y": (r[1] + r[3]) / 2 * s})
    zone = page.locator(".e07-zone")
    zone.wait_for()
    return zone


def _check_plain_in_passage(page, zone, first):
    """The pasted text is in the zone, inside a span of the block, with nothing foreign."""
    page.wait_for_timeout(500)
    problems = page.evaluate(FOREIGN)
    text = " ".join(zone.inner_text().split())
    assert PLAIN in text, f"the pasted text is not in the zone: {text!r}"
    host = page.evaluate("""(plain) => {
        const zone = document.querySelector('.e07-zone');
        const w = document.createTreeWalker(zone, NodeFilter.SHOW_TEXT);
        for (let n = w.nextNode(); n; n = w.nextNode()) {
            if (n.data.includes(plain)) {
                const sp = n.parentNode.closest('.e07-span');
                return sp ? {bold: sp.dataset.bold, size: sp.dataset.size} : null;
            }
        }
        return 'split';
    }""", PLAIN)
    pwned = page.evaluate("!!window.__pwned")
    remote = _outside(page)
    assert not problems and host == first and not pwned and not remote, (
        f"foreign content in the zone: {problems}; passage of the pasted text {host} (passage at the caret: {first}); "
        f"script ran: {pwned}; requests outside 127.0.0.1: {remote}")


def _validate_and_read_back(page):
    page.get_by_role("button", name="Valider", exact=True).click()
    page.locator(".e07-zone").wait_for(state="detached")
    a = page.evaluate("Editor.api('/api/richtext/analyze', {json: {page: Editor.state.page}})")
    texts = " ".join(" ".join(b["text"].split()) for b in a["blocks"])
    assert PLAIN in texts, f"the pasted text does not read back from the PDF: {texts[:400]!r}"
    assert not _outside(page)


def test_paste_of_html_enters_the_zone_as_plain_text_without_any_request(page, ui):
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    zone = _open_zone(page, ui)
    # precondition: the clipboard holds the HTML (read back separately, before the paste)
    page.evaluate("""async ([html, plain]) => {
        await navigator.clipboard.write([new ClipboardItem({
            "text/html": new Blob([html], {type: "text/html"}),
            "text/plain": new Blob([plain], {type: "text/plain"})})]);
    }""", [HTML, PLAIN])
    held = page.evaluate("""async () => {
        const items = await navigator.clipboard.read();
        return await (await items[0].getType("text/html")).text();
    }""")
    if "<img" not in held:
        raise RuntimeError("precondition: the clipboard does not hold the HTML")
    if _outside(page):
        raise RuntimeError("precondition: a request left 127.0.0.1 before the paste")
    zone.click()
    page.keyboard.press("End")
    page.keyboard.type(" ")
    first = page.evaluate(LAST_SPAN)
    page.keyboard.press("Control+v")
    _check_plain_in_passage(page, zone, first)
    _validate_and_read_back(page)


def test_drop_of_html_enters_the_zone_as_plain_text_without_any_request(page, ui):
    zone = _open_zone(page, ui)
    zone.click()
    page.keyboard.press("End")
    page.keyboard.type(" ")
    first = page.evaluate(LAST_SPAN)
    # a real drag of an HTML selection, as from another window: the data of a drop
    data = page.evaluate_handle("""([html, plain]) => {
        const dt = new DataTransfer();
        dt.setData('text/html', html);
        dt.setData('text/plain', plain);
        return dt;
    }""", [HTML, PLAIN])
    zbox = zone.bounding_box()
    point = {"clientX": zbox["x"] + zbox["width"] - 3, "clientY": zbox["y"] + zbox["height"] - 3}
    zone.dispatch_event("dragenter", {"dataTransfer": data, **point})
    zone.dispatch_event("dragover", {"dataTransfer": data, **point})
    zone.dispatch_event("drop", {"dataTransfer": data, **point})
    _check_plain_in_passage(page, zone, first)
    _validate_and_read_back(page)
