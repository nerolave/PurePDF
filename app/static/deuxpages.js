/* One page or two pages side by side (steps 36 and 95).
 *
 * The pages of #page-column flow in rows by themselves (app.css, core.js): as many side by side
 * as the width of #viewer holds at the zoom. This script adds:
 *
 * * the button « Deux pages côte à côte » of the zoom pill (#btn-two-pages, icon only): it sets
 *   the zoom where the current page and its neighbour of row (pages 1 and 2, 3 and 4, ...) fill
 *   the width of the page area, by Editor.setZoom, which keeps the current page on the screen.
 *   That zoom is no step of ZOOM_STEPS: « Zoom avant » and « Zoom arrière » go on from the
 *   step next to it. Disabled without a document and for a document of one page;
 * * the button « Une page » (#btn-one-page, step 95): the current page whole in the page area, one
 *   page per row whatever the width, until the next change of zoom (Editor.setZoom, onePage);
 * * the mark of the one of the two (aria-pressed) that says what is shown: the number of pages of
 *   the row of the current page, one or two; neither for three pages or more;
 * * Pg Suiv and Pg Préc on the page area, outside any input: the next or the previous row at the
 *   top of the view, its first page current (a row of one page is one page); while an input
 *   is in progress (Editor.inputPending) they keep the scroll of the browser.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;

  const button = document.getElementById("btn-two-pages");
  const oneButton = document.getElementById("btn-one-page");
  const viewer = document.getElementById("viewer");
  if (!button || !oneButton || !viewer) return;

  function slots() {
    return [...viewer.querySelectorAll("#page-column > .page-slot")];
  }

  // The width the pages of a row can take: that of « Ajuster à la largeur » (core.js fitWidth).
  function available() {
    const style = getComputedStyle(viewer);
    return viewer.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 2;
  }

  function neighbour(doc, i) {
    if (i % 2 === 0) return i + 1 < doc.page_count ? i + 1 : i - 1;
    return i - 1;
  }

  // The gap between the two pages and 4 px against the rounding of the widths of the places,
  // which would send the second page to the next row.
  function twoPagesZoom(doc, i) {
    const j = neighbour(doc, i);
    const gap = parseFloat(getComputedStyle(viewer).getPropertyValue("--page-gap")) || 0;
    return (available() - gap - 4) / (doc.pages[i].width + doc.pages[j].width);
  }

  function sideBySide(i, j) {
    const all = slots();
    return !!(all[i] && all[j]) && all[i].offsetTop === all[j].offsetTop;
  }

  function twoPages() {
    const doc = Editor.state.doc;
    if (!doc || doc.page_count < 2) return;
    const i = Editor.state.page;
    Editor.setZoom(twoPagesZoom(doc, i));
    // the vertical bar of #viewer that shows or goes at the new zoom changes the width: once more
    if (!sideBySide(i, neighbour(doc, i))) Editor.setZoom(twoPagesZoom(doc, i));
  }

  // The zoom where the page is whole between the bars laid over the top and the bottom of the area.
  function wholePageZoom(page) {
    const style = getComputedStyle(viewer);
    const height = viewer.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom) - 2;
    return Math.min(available() / page.width, height / page.height);
  }

  function onePage() {
    const doc = Editor.state.doc;
    if (!doc) return;
    const i = Editor.state.page;
    const zoom = wholePageZoom(doc.pages[i]);
    Editor.setZoom(zoom, true);
    // the vertical bar of #viewer that shows or goes at the new zoom, as in twoPages
    const again = wholePageZoom(doc.pages[i]);
    if (Math.abs(again - zoom) > 1e-6) Editor.setZoom(again, true);
    go(i);
  }

  // How many pages the rows show side by side: those of the row of the current page; the last row,
  // shorter than the others, counts as the row above it.
  function perRow() {
    const all = slots();
    const cur = all[Editor.state.page];
    if (!cur) return 0;
    const row = (top) => all.filter((s) => s.offsetTop === top);
    const own = row(cur.offsetTop);
    const before = all[all.indexOf(own[0]) - 1];
    if (own[own.length - 1] !== all[all.length - 1] || !before) return own.length;
    return Math.max(own.length, row(before.offsetTop).length);
  }

  function update() {
    const doc = Editor.state.doc;
    const shown = doc ? perRow() : 0;
    button.disabled = !(doc && doc.page_count > 1);
    oneButton.disabled = !doc;
    oneButton.setAttribute("aria-pressed", String(shown === 1));
    button.setAttribute("aria-pressed", String(shown === 2));
  }

  button.addEventListener("click", twoPages);
  oneButton.addEventListener("click", onePage);
  // the rows made again by another width of the page area (core.js tells it by this event)
  window.addEventListener("resize", update);
  Editor.on("change", update);
  Editor.on("open", update);
  update();

  // ---- Pg Suiv and Pg Préc by rows ------------------------------------------------------

  function topOf(slot) {
    return slot.offsetTop - (parseFloat(getComputedStyle(viewer).paddingTop) || 0);
  }

  function go(i) {
    const slot = slots()[i];
    if (slot) Editor.showAt(i, topOf(slot), null);
  }

  document.addEventListener("keydown", (e) => {
    if ((e.key !== "PageDown" && e.key !== "PageUp") || e.defaultPrevented) return;
    if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
    const doc = Editor.state.doc;
    // an input in progress (a « Texte » case) keeps its page: the keys keep their scroll by a screen
    if (!doc || document.querySelector("dialog[open]") || Editor.inputPending()) return;
    const t = e.target;
    // the key stays with an element that uses it: a text area, a list, a content editable element,
    // an input of text or value and a range slider; a check box, a radio button or a button has no
    // use for it and gives it to the pages
    if (/^(TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable) return;
    if (t.tagName === "INPUT" && !/^(checkbox|radio|button|submit|reset|image|file|color)$/.test(t.type)) return;
    // any other target (a button of the bar included) gives the keys to the pages, except an element
    // inside a container outside the page area (thumbnails, panel, navigation pane) that can still
    // scroll in the direction of the key: content left below for Pg Suiv, above for Pg Préc
    if (!viewer.contains(t)) {
      const down = e.key === "PageDown";
      for (let n = t; n && n !== document.body && n !== document.documentElement; n = n.parentElement) {
        if (!/^(auto|scroll)$/.test(getComputedStyle(n).overflowY)) continue;
        if (down ? n.scrollTop + n.clientHeight < n.scrollHeight - 1 : n.scrollTop > 0) return;
      }
    }
    const all = slots();
    const cur = all[Editor.state.page];
    if (!cur || all.length !== doc.page_count) return;
    e.preventDefault();
    const top = cur.offsetTop;
    if (e.key === "PageDown") {
      const next = all.findIndex((s) => s.offsetTop > top);
      if (next >= 0) go(next);
      else viewer.scrollTop = viewer.scrollHeight;
      return;
    }
    // Pg Préc: the top of the current row first when the view starts below it, else the row above
    if (viewer.scrollTop > topOf(cur) + 1) {
      let first = Editor.state.page;
      while (first > 0 && all[first - 1].offsetTop === top) first--;
      go(first);
      return;
    }
    let prev = -1;
    for (let k = all.length - 1; k >= 0; k--) if (all[k].offsetTop < top) { prev = k; break; }
    if (prev < 0) { viewer.scrollTop = 0; return; }
    const above = all[prev].offsetTop;
    while (prev > 0 && all[prev - 1].offsetTop === above) prev--;
    go(prev);
  });
})();
