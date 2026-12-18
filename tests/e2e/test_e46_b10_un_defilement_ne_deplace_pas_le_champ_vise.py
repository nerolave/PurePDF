"""Step 46, B10, the category: a scroll never moves what the human aims at with the pointer.

Recette 46, points 1 and 2 ask only the twin (the other side) to be brought into view. The side where
the field is clicked is already in sight: scrolling it at the press of the mouse makes the release
land beside the control, and a check box or a radio button stays unchosen. That side is brought into
view only when the caret comes to it by the keyboard (Tab), so that a field reached by Tab is not
left under a sticky head of the panel or under the floating bar of the zoom.

Two cases beside the radio button of the panel (test_e46_b10_un_clic_sur_un_bouton_radio.py): a
check box of the page partly under the bar of the zoom, clicked where it is seen, is checked and the
page does not move; a row of the panel reached by Tab under the sticky heads is brought into view.
"""

from __future__ import annotations

import pymupdf

from fixtures import e08_formulaires_pdfs as f

PANEL = "#panel-form"


def _settle(page):
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")


def _open(page, ui, data):
    page.set_viewport_size({"width": 1280, "height": 800})
    ui.open_bytes(page, "e46.pdf", data)
    ui.wait_open(page, "e46.pdf", 1)
    page.wait_for_function("document.querySelectorAll('#form-layer [data-key]').length > 0")
    ui.open_task(page, "Formulaire")
    page.wait_for_function("document.querySelectorAll('#panel-form [data-key]').length > 0")
    page.wait_for_timeout(300)


def _box_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, "haut", (200, 40, 400, 60), field_value="")
    f._widget(page, pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "case", (240, 400, 360, 440), field_value=False)
    data = doc.tobytes()
    doc.close()
    return data


# Scroll the page so that the bar of the zoom covers the lower part of the check box `key`, then tell
# the point of the box seen above the bar and what is seen there.
UNDER_PILL_JS = """(key) => {
  const c = document.querySelector('#form-layer [data-key="' + key + '"]');
  const pill = document.getElementById('zoom-pill').getBoundingClientRect();
  let sc = c.parentElement;
  while (sc && !(sc.scrollHeight > sc.clientHeight && /auto|scroll/.test(getComputedStyle(sc).overflowY))) sc = sc.parentElement;
  const b0 = c.getBoundingClientRect();
  sc.scrollLeft += (b0.left + b0.right) / 2 - (pill.left + pill.right) / 2;
  sc.scrollTop += b0.bottom - (pill.top + 12);
  const r = c.getBoundingClientRect();
  const x = Math.max(r.left + 4, Math.min(r.right - 4, (pill.left + pill.right) / 2));
  const y = (r.top + Math.min(r.bottom, pill.top)) / 2;
  const hit = document.elementFromPoint(x, y);
  return {x, y, box: [r.left, r.top, r.right, r.bottom], pill: [pill.left, pill.top, pill.right, pill.bottom],
          seen: hit === c || c.contains(hit), checked: c.checked, scrollTop: sc.scrollTop};
}"""


def test_a_check_box_of_the_page_partly_under_the_bar_of_the_zoom_is_checked_by_a_click(page, ui):
    _open(page, ui, _box_pdf())
    while page.locator("#zoom-factor").inner_text() != "300 %":
        page.locator("#btn-zoom-in").click()
    page.wait_for_function("document.getElementById('page-image').complete")
    page.wait_for_timeout(300)
    key = page.locator("#form-layer").get_by_label("case", exact=True).get_attribute("data-key")
    page.evaluate(UNDER_PILL_JS, key)
    got = page.evaluate(UNDER_PILL_JS, key)
    # preconditions: the bar crosses the box and covers its lower part, the box is seen above it
    assert got["pill"][0] < got["box"][2] and got["pill"][2] > got["box"][0], got
    assert got["box"][1] < got["pill"][1] < got["box"][3], got
    assert got["seen"] is True and got["checked"] is False, got
    page.mouse.click(got["x"], got["y"])
    page.wait_for_timeout(600)
    after = page.evaluate("""(k) => {
      const c = document.querySelector('#form-layer [data-key="' + k + '"]');
      let sc = c.parentElement;
      while (sc && !(sc.scrollHeight > sc.clientHeight && /auto|scroll/.test(getComputedStyle(sc).overflowY))) sc = sc.parentElement;
      return {checked: c.checked, scrollTop: sc.scrollTop};
    }""", key)
    assert after == {"checked": True, "scrollTop": got["scrollTop"]}, (
        f"the check box clicked where it is seen moved or is not checked: before {got}, after {after}")


def _rows_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for i in range(30):
        y = 30 + i * 26
        f._widget(page, pymupdf.PDF_WIDGET_TYPE_TEXT, f"ligne{i + 1:02d}", (60, y, 300, y + 20), field_value="")
    data = doc.tobytes()
    doc.close()
    return data


# Scroll the list so that the top of the row of `key` lies `dy` px above the bottom of the sticky heads.
PLACE_JS = """([key, dy]) => {
  const sc = document.getElementById('task-body');
  const row = document.querySelector('#panel-form [data-key="' + key + '"]').closest('.fr');
  const heads = () => {
    let b = sc.getBoundingClientRect().top;
    for (const s of sc.querySelectorAll('*')) {
      if (getComputedStyle(s).position === 'sticky' && s.offsetHeight) b = Math.max(b, s.getBoundingClientRect().bottom);
    }
    return b;
  };
  sc.scrollTop += row.getBoundingClientRect().top - heads() + dy;
  return {heads: heads(), rowTop: row.getBoundingClientRect().top};
}"""


def test_a_row_of_the_panel_reached_by_shift_tab_under_the_heads_is_brought_into_view(page, ui):
    _open(page, ui, _rows_pdf())
    form = page.locator(PANEL)
    k10 = page.locator("#form-layer").get_by_label("ligne10", exact=True).get_attribute("data-key")
    k11 = page.locator("#form-layer").get_by_label("ligne11", exact=True).get_attribute("data-key")
    form.locator(f'[data-key="{k11}"]').click()
    _settle(page)
    # the row of ligne10 lies partly under the heads, the caret in ligne11 just below it
    page.evaluate(PLACE_JS, [k10, 10])
    got = page.evaluate(PLACE_JS, [k10, 10])
    assert got["rowTop"] < got["heads"], got
    page.keyboard.press("Shift+Tab")
    _settle(page)
    page.wait_for_timeout(200)
    assert page.evaluate("document.activeElement.dataset.key") == k10
    after = page.evaluate("""(key) => {
      const sc = document.getElementById('task-body');
      const row = document.querySelector('#panel-form [data-key="' + key + '"]').closest('.fr');
      let b = sc.getBoundingClientRect().top;
      for (const s of sc.querySelectorAll('*')) {
        if (getComputedStyle(s).position === 'sticky' && s.offsetHeight) b = Math.max(b, s.getBoundingClientRect().bottom);
      }
      return {heads: b, rowTop: row.getBoundingClientRect().top};
    }""", k10)
    assert after["rowTop"] >= after["heads"], f"the row reached by Shift+Tab stays under the heads: {after}"
