"""Step 46, ergonomics, tour 3: a click on a radio button of the panel whose row lies partly under
the sticky head of the panel focuses the button but does not choose it.

Recette 46, point 7: the highlight changes neither the value nor anything of the form; point 1 and
2: the side that scrolls is brought into view « sans voler le curseur ». formulaire.js (tour 3,
`reveal(el)`) now scrolls the row of the field aimed at whenever its top lies under the sticky heads
(.ph, .frm-h), including the row the human is clicking in the panel itself. The press of the mouse
focuses the radio button, the panel scrolls the row down by the hidden part plus 8 px, and the
release lands beside the button: no click reaches it, the choice is lost while the button keeps
the caret and the amber highlight. Before tour 3 (`scrollIntoView({block: "nearest"})`), a row
inside the box of the scroller did not move.

Expected: a mouse click on a radio button that is seen (elementFromPoint is the button) chooses it.
"""

from __future__ import annotations

import os

import pymupdf

from fixtures import e08_formulaires_pdfs as f

# Validator only: serve an older formulaire.js to compare (unset in normal runs).
OLD_JS = os.environ.get("E46_T3_OLD_FORMULAIRE_JS")


def _pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    y = 30
    for i in range(12):
        f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"texte{i:02d}", (60, y, 300, y + 20), field_value="")
        y += 26
        for j, state in enumerate(("Oui", "Non", "Peut")):
            f._widget(page, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON, f"choix{i:02d}",
                      (60 + j * 40, y, 74 + j * 40, y + 14), field_value=state)
        y += 30
    f._radios_off(doc)
    data = doc.tobytes()
    doc.close()
    return data


# Scroll the list so that the top of the row of `key` lies `dy` px under the bottom of the sticky
# heads, then tell where the button is and what is seen at its centre.
PLACE_JS = """([key, dy]) => {
  const sc = document.getElementById('task-body');
  const c = document.querySelector('#panel-form [data-key="' + key + '"]');
  const row = c.closest('.fr');
  const heads = () => {
    let b = sc.getBoundingClientRect().top;
    for (const s of sc.querySelectorAll('*')) {
      if (getComputedStyle(s).position === 'sticky' && s.offsetHeight) b = Math.max(b, s.getBoundingClientRect().bottom);
    }
    return b;
  };
  sc.scrollTop += row.getBoundingClientRect().top - heads() + dy;
  const r = c.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const hit = document.elementFromPoint(x, y);
  return {x, y, heads: heads(), rowTop: row.getBoundingClientRect().top, button: [r.top, r.bottom],
          seen: hit === c, checked: c.checked, scrollTop: sc.scrollTop};
}"""


def test_a_radio_button_seen_and_clicked_in_the_panel_is_chosen(page, ui, server):
    if OLD_JS:
        with open(OLD_JS, "rb") as fh:
            body = fh.read()
        page.route("**/formulaire.js*", lambda route: route.fulfill(
            status=200, body=body, content_type="application/javascript"))
        page.goto("about:blank")
        page.goto(server.page_url)
        page.wait_for_function("window.Editor && Editor.ready")
        page.evaluate("Editor.ready")
        assert page.evaluate("fetch('/static/formulaire.js').then((r) => r.text())").count("scrollIntoView") == 2
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "e46.pdf", _pdf())
    ui.wait_open(page, "e46.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    page.wait_for_timeout(300)
    # the last button of the group choix04, in the panel
    key = page.evaluate("""() => {
      for (const set of document.querySelectorAll('#panel-form fieldset.fr')) {
        if (set.querySelector('legend').textContent.trim() === 'choix04') {
          const b = set.querySelectorAll('input[type="radio"]');
          return b[b.length - 1].dataset.key;
        }
      }
      return null;
    }""")
    assert key
    # twice: the head of the page of the list sticks only once the list is scrolled
    page.evaluate(PLACE_JS, [key, 12])
    got = page.evaluate(PLACE_JS, [key, 12])
    page.wait_for_timeout(200)
    # preconditions: the top of its row lies under the heads, the button itself is seen, not chosen
    assert got["rowTop"] < got["heads"] < got["button"][0], got
    assert got["seen"] is True and got["checked"] is False, got
    page.mouse.click(got["x"], got["y"])
    page.wait_for_timeout(600)
    after = page.evaluate("""(k) => {
      const c = document.querySelector('#panel-form [data-key="' + k + '"]');
      return {checked: c.checked, focused: document.activeElement === c,
              scrollTop: document.getElementById('task-body').scrollTop};
    }""", key)
    assert after["checked"] is True, (
        f"the radio button seen and clicked is not chosen: before {got}, after {after}")
