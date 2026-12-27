/*
 * presentation.js: the mode « Présentation » (steps 81 and 89), the PDF full screen, to read only.
 *
 * F5, or the command « Présentation » of « Pages » (section « Document »), shows the pages of the
 * document alone over the whole window, on the background of the theme or on black (setting
 * fond_presentation of « Options », step 89): no bar of the editor, no panel, no zoom pill. The
 * window goes full screen (toggle_full_screen of app/window.py, as F11 does) unless it already is,
 * and comes back as it was at the end. The view is #viewer itself, the class e81-on of <html> laying
 * #stage over the window: the pages are those of the editor, the changes not saved yet (a case of
 * « Texte » in progress included) are shown as they are, and nothing is reloaded nor sent.
 *
 *   Read only: while the mode is on, every key, click, drag and drop is stopped at the window,
 *   before the modules of the page (they listen on the document or below); the wheel, a finger and a
 *   drag of the mouse still scroll. A question of the editor (a <dialog>) keeps its keys.
 *   Keys: → ↓ Pg Suiv Espace Entrée the next page (the next row of pages), ← ↑ Pg Préc Retour arrière
 *   the previous one, Début and Fin the first and the last; 1 to 4 the pages side by side (one: the
 *   page across the width, a page wider than high fitting the screen; the number is kept by the
 *   page, localStorage); Échap leaves the tool in use, then gives the editor back at its
 *   page, zoom and scroll of before.
 *   Two modes (the user, 2026-12-27), by the first two buttons of the bar: « Présenter » (P), the hand,
 *   on at each entry, where no gesture changes the document, and « Modifier » (M), the pencil, which
 *   brings the tools and starts with « Remplir ». The key of a tool goes to its mode; Échap goes back to
 *   « Présenter », then to the editor. The pages and the comments are the same in both.
 *   What « Corriger » holds in the editor is written before the mode (unsettled()), and the frames of its
 *   tools stay out: the presentation is the same whatever the tool in use before.
 *   Step 89, the bar #e89-bar at the bottom: zoom, one page, two pages, laser, number of the page,
 *   exit. It fades 2.5 s after the last gesture, never under the mouse nor with the keyboard focus
 *   in it, and comes back with the mouse, a finger or a key. Tab enters it and leaves it by its ends.
 *   Zoom: + and -, 0 for the size of the start, Ctrl+wheel and the pinch of finition.js, which run
 *   as in the editor. The number of pages of a row holds at any zoom (a grid of --e89-cols columns);
 *   a row lower than the screen stays in its middle (--e89-top and --e89-bottom, the room above the
 *   first row and below the last). Maj+arrows and a drag move a page larger than the screen.
 *   Marks (point 6): S highlights in the colour chosen, R strikes out, C comments, with the
 *   annotations of step 88 (/api/annoter/); Ctrl+Z takes the last one back. Alt+arrows choose
 *   the words by the keyboard, Maj extends, Entrée marks. They are the only change
 *   the mode makes. At its end, with new ones, « Garder les annotations ? »: « Non » drops them all.
 *   Comments: V, or the button after « Commenter », shows them as cards in the margins, the page making
 *   room (presentation_marges.js); a click on a bubble or a commented passage opens its card.
 *   Step 99-notes: the cards take their own gestures (moved, edited, the menu of the right click). Each
 *   change is a step of this presentation (change()): Ctrl+Z takes it back, and the question at the end
 *   counts it.
 *   Step 99-remplir: « Remplir » (E), a tool too, lets the form be filled and the page written on
 *   (presentation_remplir.js), with the drag and the arrows of the pages kept; Échap leaves the typing
 *   first.
 *   « Corriger » (T), a tool too: a click on a paragraph opens it, its text is changed in place
 *   (presentation_corriger.js), with the drag, the zoom and the arrows of the pages kept.
 *   Laser: a point drawn by the page over the PDF, on the pages only, never written in the document.
 *   In a tab (frame of onglets.js), the host hides its bar of tabs while the frame presents: the
 *   frame tells it by postMessage {protocol: "e81", type: "on" | "off"}; the host trusts only one of
 *   its iframes at a local origin, and stops the mode (type "stop") of a frame that is no longer shown.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;

  const root = document.documentElement;
  const stage = document.getElementById("stage");
  const viewer = document.getElementById("viewer");
  if (!stage || !viewer) return;

  const PROTOCOL = "e81";
  const LOCAL = /^http:\/\/127\.0\.0\.1:\d+$/;
  const hostOrigin = new URLSearchParams(location.hash.slice(1)).get("e34host");
  const inFrame = window.parent !== window && !!hostOrigin && LOCAL.test(hostOrigin);
  const MAX_PER_ROW = 4;
  const KEY_PER_ROW = "e81-pages-par-ligne";
  const HINT = "Présentation : ← → page précédente ou suivante, 1 à 4 pages côte à côte, Échap pour revenir";

  const style = document.createElement("style");
  style.textContent = `
html.e81-on #stage{position:fixed!important;inset:0!important;z-index:2147483000;container-type:normal}
html.e81-on #viewer{padding:0!important;scrollbar-width:none;outline:none}
html.e81-on #viewer::-webkit-scrollbar{display:none}
html.e81-on #stage > :not(#viewer):not(#stuck-banner):not(#e89-dock):not(#e89-laser){display:none!important}
html.e81-on .tab-layer, html.e81-on #form-layer .e69-fx, html.e81-on :is(.e07-frame,.word-frame){display:none!important}
html.e81-host #e34-bar{display:none!important}
html.e81-host body{padding-top:0!important}
html.e81-host #e34-frames{top:0!important}
`;
  document.head.appendChild(style);

  // the icon of the command: a screen on its foot
  const sprite = document.getElementById("icons");
  if (sprite && !document.getElementById("i-present")) {
    const symbol = document.createElementNS("http://www.w3.org/2000/svg", "symbol");
    symbol.id = "i-present";
    symbol.setAttribute("viewBox", "0 0 24 24");
    symbol.innerHTML = '<rect x="3" y="4" width="18" height="12" rx="1.500"/><path d="M12 16v4M8 20h8"/><path d="M10 8l4 2-4 2z"/>';
    sprite.appendChild(symbol);
  }

  const hint = document.createElement("div");
  hint.id = "e81-hint";
  hint.setAttribute("role", "status");
  hint.setAttribute("aria-live", "polite");
  hint.hidden = true;

  // ---- step 89: the bar and the laser (their look: the block « step 89 » of app.css) ----------

  const column = document.getElementById("page-column");
  const zoomIn = document.getElementById("btn-zoom-in");
  const zoomOut = document.getElementById("btn-zoom-out");
  const dock = document.createElement("div");
  dock.id = "e89-dock";
  const bar = document.createElement("div");
  bar.id = "e89-bar";
  bar.setAttribute("role", "group");
  bar.setAttribute("aria-label", "Barre de la présentation");
  const icon = (name) => '<svg class="ic" aria-hidden="true" focusable="false"><use href="#i-' + name + '"/></svg>';
  const LASER = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="3"/>' +
    '<path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2.100 2.100M16.300 16.300l2.100 2.100M5.600 18.400l2.100-2.100M16.300 7.700l2.100-2.100"/></svg>';
  const buttons = {};
  function add(act, label, title, keys, drawing) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "e89-b";
    b.dataset.act = act;
    b.setAttribute("aria-label", label);
    b.title = title;
    b.setAttribute("aria-keyshortcuts", keys);
    b.innerHTML = drawing;
    buttons[act] = b;
    bar.appendChild(b);
  }
  function piece(tag, id, cls) {
    const node = document.createElement(tag);
    if (id) node.id = id;
    node.className = cls;
    bar.appendChild(node);
    return node;
  }
  const modes = piece("span", null, "e89-modes");
  const named = (name, word) => icon(name) + '<span class="e89-word" aria-hidden="true">' + word + "</span>";
  add("look", "Présenter", "Présenter, sans rien modifier (P)", "P", named("hand", "Présenter"));
  add("edit", "Modifier", "Modifier\u00a0: remplir, corriger, surligner, raturer, commenter (M)", "M", named("pencil", "Modifier"));
  modes.append(buttons.look, buttons.edit);
  piece("span", null, "e89-sep");
  add("out", "Zoom arrière", "Zoom arrière (touche moins)", "-", icon("minus"));
  const factor = piece("span", "e89-zoom", "e89-v");
  add("in", "Zoom avant", "Zoom avant (touche plus)", "+", icon("plus"));
  piece("span", null, "e89-sep");
  add("one", "Une page", "Une page (1)", "1", icon("onepage"));
  add("two", "Deux pages côte à côte", "Deux pages côte à côte (2)", "2", icon("twopages"));
  piece("span", null, "e89-sep");
  add("fill", "Remplir", "Remplir le document et cocher ses cases (E)", "E", '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<rect x="4" y="3.500" width="16" height="17" rx="2.200"/><path d="M8 8h8"/><rect x="8" y="11" width="8" height="3.200" rx=".800"/>' +
    '<path d="M8 17.300h4.500"/></svg><span class="e89-word" aria-hidden="true">Remplir</span>');
  add("correct", "Corriger", "Corriger le texte d'un paragraphe (T)", "T", named("para", "Corriger"));
  const filled = piece("span", null, "e89-sep");
  add("highlight", "Surligneur", "Surligneur (S)", "S", '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<path d="M9 13.500l7.500-9 3.500 3-7.500 9-4 .500z"/><path d="M8.500 17L6 19.500h4M4 21.500h16"/></svg>');
  for (const [name, label] of [["yellow", "jaune"], ["green", "vert"], ["pink", "rose"], ["blue", "bleu"]]) {
    add("tone-" + name, "Surligner en " + label, "Surligner en " + label, "", '<span class="e89-dot" data-tone="' + name + '"></span>');
    buttons["tone-" + name].removeAttribute("aria-keyshortcuts");
  }
  add("strike", "Raturer", "Raturer (R)", "R", '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<path d="M4 12h16M16.500 7.500C16 5.500 14.300 4.500 12 4.500c-2.700 0-4.500 1.400-4.500 3.300M7.500 16.200c.400 2.100 2.200 3.300 4.600 3.300 2.800 0 4.600-1.500 4.600-3.500 0-.600-.200-1.100-.500-1.500"/></svg>');
  add("comment", "Commenter", "Commenter (C)", "C", '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<path d="M4 5h16v11h-9l-4 4v-4H4z"/></svg>');
  // the comments in the margins: a page between the lines of two cards, and their number
  add("notes", "Afficher les commentaires", "Afficher les commentaires (V)", "V", '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<rect x="8" y="3.500" width="8" height="17" rx="1"/><path d="M1.800 7.500h3.700M1.800 10.500h3.700M18.500 13.500h3.700M18.500 16.500h3.700"/></svg>' +
    '<span class="marge-count" aria-hidden="true" hidden></span>');
  add("laser", "Pointeur laser", "Pointeur laser (L)", "L", LASER);
  piece("span", null, "e89-sep");
  const where = piece("span", "e89-where", "e89-v");
  add("quit", "Quitter la présentation", "Quitter la présentation (Échap)", "Escape", icon("x"));
  const heard = document.createElement("span");   // the page shown, told once the view is at rest
  heard.id = "e89-said";
  heard.className = "sr-only";
  heard.setAttribute("role", "status");
  dock.append(hint, bar, heard);
  const dot = document.createElement("div");
  dot.id = "e89-laser";
  dot.setAttribute("aria-hidden", "true");
  dot.hidden = true;
  stage.append(dot, dock);

  // black at the choice of the user, else the background of the theme
  const background = () => root.classList.toggle("e89-noir", !!Editor.reglage && Editor.reglage("fond_presentation") === "noir");
  window.addEventListener("editor-reglages", background);
  background();

  let perRow = 1;
  try {
    const kept = Number(localStorage.getItem(KEY_PER_ROW));
    if (Number.isInteger(kept) && kept >= 1 && kept <= MAX_PER_ROW) perRow = kept;
  } catch (e) { /* no storage: one page */ }

  // the mode in progress: what the editor showed before, given back by leave()
  let active = null;

  const dialogOpen = () => !!document.querySelector("dialog[open]");
  const native = () => window.pywebview && window.pywebview.api
    && typeof window.pywebview.api.toggle_full_screen === "function" ? window.pywebview.api : null;

  // ---- the full screen ---------------------------------------------------------------------

  // the window covers its screen: the full screen of F11 or of a former presentation
  function coversScreen() {
    return screen.width - window.outerWidth <= 2 && screen.height - window.outerHeight <= 2;
  }

  function size() {
    return { w: window.innerWidth, h: window.innerHeight };
  }

  function afterResize(ms) {
    return new Promise((resolve) => {
      const done = () => { window.removeEventListener("resize", done); clearTimeout(timer); resolve(); };
      const timer = setTimeout(done, ms);
      window.addEventListener("resize", done);
    });
  }

  async function goFull(mode) {
    const api = native();
    if (api) {
      if (coversScreen()) return;
      const before = size();
      mode.toggled = true;
      // named, so that a window closed during the mode opens again as it was before (app/window.py)
      try { await api.toggle_full_screen("presentation"); } catch (e) { mode.toggled = false; return; }
      await afterResize(1500);
      const after = size();
      // the window was full screen already (a measure that missed it): it is put back at once
      if (after.w * after.h < before.w * before.h) {
        mode.toggled = false;
        try { await api.toggle_full_screen(); } catch (e) { /* the window keeps its size */ }
        return;
      }
      mode.fullSize = after;
      return;
    }
    if (inFrame || !document.fullscreenEnabled || document.fullscreenElement) return;
    try {
      await root.requestFullscreen();
      mode.domFull = true;
    } catch (e) { /* refused by the browser: the mode stays in the window */ }
  }

  function backFromFull(mode) {
    const api = native();
    if (api && mode.toggled) {
      // F11 pressed during the mode already gave the window back: nothing more
      const now = size();
      if (!mode.fullSize || (Math.abs(now.w - mode.fullSize.w) <= 40 && Math.abs(now.h - mode.fullSize.h) <= 40)) {
        Promise.resolve(api.toggle_full_screen()).catch(() => {});
      }
    }
    if (mode.domFull && document.fullscreenElement) document.exitFullscreen().catch(() => {});
  }

  // the browser left its full screen by itself (its own Échap): the mode ends with it
  document.addEventListener("fullscreenchange", () => {
    if (active && active.domFull && !document.fullscreenElement) leave();
  });

  // ---- the rows of pages and the zoom -----------------------------------------------------

  function slots() {
    return [...viewer.querySelectorAll("#page-column > .page-slot")];
  }

  function rows() {
    const out = [];
    slots().forEach((slot, i) => {
      const last = out[out.length - 1];
      if (last && Math.abs(last.top - slot.offsetTop) < 1) {
        last.pages.push(i);
        last.height = Math.max(last.height, slot.offsetHeight);
      } else {
        out.push({ top: slot.offsetTop, height: slot.offsetHeight, pages: [i] });
      }
    });
    return out;
  }

  // the scroll that shows a row: its middle at the middle of the screen when it is lower than it,
  // its top at the top else; never past the end of the scroll
  function targetOf(row) {
    const free = viewer.clientHeight - row.height;
    const top = row.top - (free > 0 ? free / 2 : 0);
    return Math.max(0, Math.min(top, viewer.scrollHeight - viewer.clientHeight));
  }

  function rowOf(all, page) {
    return Math.max(0, all.findIndex((r) => r.pages.includes(page)));
  }

  // the row at the middle of the screen, else the nearest to it: the one the bar counts
  function middleRow(all) {
    const mid = viewer.scrollTop + viewer.clientHeight / 2;
    let best = 0, gap = Infinity;
    all.forEach((row, r) => {
      const d = mid < row.top ? row.top - mid : Math.max(0, mid - row.top - row.height);
      if (d < gap) { gap = d; best = r; }
    });
    return best;
  }

  function show(r) {
    const all = rows();
    const row = all[Math.max(0, Math.min(r, all.length - 1))];
    if (!row) return;
    const top = targetOf(row);
    // the first page of the row becomes current (its number, the page given back by Échap is the
    // former one); an input in progress keeps its page, the view only scrolls
    if (!Editor.inputPending() && !correcting()) Editor.showAt(row.pages[0], top, null);
    else viewer.scrollTop = top;
  }

  // a part of a page brought into sight: rect [x0, y0, x1, y1] in points of the displayed page; the
  // bar takes the bottom of the screen
  function reveal(page, rect) {
    const slot = slots()[page], z = Editor.state.zoom;
    if (!slot) return;
    const seen = (from, to, start, size, low, high) => (from < start + low ? from - low - start
      : to > start + size - high ? Math.min(to - size + high, from - low) - start : 0);
    const all = rows(), row = all[rowOf(all, page)];
    if (row.height <= viewer.clientHeight) { if (Math.abs(viewer.scrollTop - targetOf(row)) > 2) show(rowOf(all, page)); }
    else viewer.scrollTop += seen(slot.offsetTop + rect[1] * z, slot.offsetTop + rect[3] * z, viewer.scrollTop, viewer.clientHeight, 60, 110);
    viewer.scrollLeft += seen(slot.offsetLeft + rect[0] * z, slot.offsetLeft + rect[2] * z, viewer.scrollLeft, viewer.clientWidth, 40, 40);
  }

  function step(direction) {
    const all = rows();
    if (!all.length) return;
    const now = viewer.scrollTop;
    const targets = all.map(targetOf);
    let r = -1;
    if (direction > 0) r = targets.findIndex((t) => t > now + 2);
    else for (let k = targets.length - 1; k >= 0; k--) if (targets[k] < now - 2) { r = k; break; }
    if (r >= 0) show(r);
  }

  function zoomFor(n) {
    const doc = Editor.state.doc;
    const count = Math.max(1, Math.min(n, doc.page_count));
    const gap = parseFloat(getComputedStyle(viewer).getPropertyValue("--page-gap")) || 0;
    // One zoom serves every page: it fits the widest page of the document, so that no page of a mixed
    // document (B01: a landscape page among portrait ones) runs past the edge of the screen.
    // 4 px against the rounding of the widths, so that nothing runs past the screen
    const widest = Math.max(...doc.pages.map((p) => p.width));
    let zoom = (viewer.clientWidth - 2 * side() - (count - 1) * gap - 4) / (count * widest);
    // at one page per row, a page wider than high (a slide) also fits the height of the screen
    if (count === 1) {
      for (const p of doc.pages) if (p.width > p.height) zoom = Math.min(zoom, (viewer.clientHeight - 2) / p.height);
    }
    return zoom;
  }

  let applied = null;
  function apply() {
    if (!active || !Editor.state.doc) return;
    givenUp = null;
    const page = Editor.state.page;
    fitting = true;
    try { Editor.setZoom(zoomFor(perRow)); } finally { fitting = false; }
    lastZoom = Editor.state.zoom;
    fitted = true;
    layout();
    applied = { w: viewer.clientWidth, h: viewer.clientHeight };
    show(rowOf(rows(), page));
    refresh();
  }

  // ---- step 89: the zoom of the user, the place of the rows, what the bar says ---------------

  let fitting = false;    // setZoom called by apply()
  let fitted = true;      // the zoom is the one of apply(), not one chosen by the user
  let lastZoom = 0;
  let shown = 0;          // the first page of the row at the middle of the screen

  // the comments in the margins (presentation_marges.js), and the width they take on each side
  const margins = () => Editor.presentation.margins;
  const side = () => (margins() ? margins().room() : 0);
  // « Remplir » (presentation_remplir.js)
  const filler = () => Editor.presentation.filler;
  // « Corriger » (presentation_corriger.js), and whether a paragraph is open
  const corrector = () => Editor.presentation.corrector;
  const correcting = () => !!corrector() && corrector().open();
  let taken = 0;          // the one the pages leave now

  const columns = () => Math.max(1, Math.min(perRow, Editor.state.doc.page_count));

  // the columns of the grid, and the room that lets the first and the last row reach the middle
  function layout() {
    column.style.setProperty("--e89-cols", String(columns()));
    taken = side();
    column.style.setProperty("--marge", taken + "px");
    const all = rows();
    if (!all.length) return;
    const room = (row) => Math.max(0, Math.floor((viewer.clientHeight - row.height) / 2)) + "px";
    column.style.setProperty("--e89-top", room(all[0]));
    column.style.setProperty("--e89-bottom", room(all[all.length - 1]));
    if (margins()) margins().place(all);
    if (filler()) filler().place();
    if (corrector()) corrector().place();
  }

  // The margins open or close: the page makes room or takes it back, the point at the middle of the
  // screen staying there. A zoom chosen by the user holds as long as the page still fits, and comes
  // back with the width.
  let givenUp = null;     // the zoom chosen that left no room for the margins, and the place on the page
  function makeRoom() {
    const slot = slots()[shown];
    if (!active || !slot) return;
    if (side() === taken) { layout(); refresh(); return; }
    const middle = viewer.clientHeight / 2;
    let at = (viewer.scrollTop + middle - slot.offsetTop) / slot.offsetHeight;
    const across = () => { const r = slot.getBoundingClientRect(); return { left: r.left - viewer.getBoundingClientRect().left, width: r.width }; };
    const was = across(), wide = viewer.clientWidth / 2;
    let x = (wide - was.left) / was.width;
    const page = shown, fit = zoomFor(perRow);
    let zoom = fitted ? fit : Editor.state.zoom;
    if (side() && !fitted && fit < zoom) {
      givenUp = { zoom, x, at, page, top: null };
      fitted = true;
      zoom = fit;
    } else if (!side() && givenUp) {
      ({ zoom, x } = givenUp);
      // not scrolled meanwhile: the very place it was at, which a page lower than the screen loses
      if (givenUp.page === page && Math.abs(viewer.scrollTop - givenUp.top) < 2) at = givenUp.at;
      givenUp = null;
      fitted = false;
    }
    fitting = true;
    try { Editor.setZoom(zoom); } finally { fitting = false; }
    lastZoom = Editor.state.zoom;
    layout();
    applied = { w: viewer.clientWidth, h: viewer.clientHeight };
    const now = across();
    viewer.scrollLeft += now.left + x * now.width - wide;
    viewer.scrollTop = slot.offsetTop + at * slot.offsetHeight - middle;
    centre(page);
    if (givenUp) givenUp.top = viewer.scrollTop;
    // the page held by the mouse meanwhile goes on from here
    if (pan && mouseAt) pan = { x: mouseAt.x, y: mouseAt.y, left: viewer.scrollLeft, top: viewer.scrollTop };
    refresh();
  }
  for (const type of ["editor-annotations", "editor-marges"]) window.addEventListener(type, () => { if (active) makeRoom(); });

  function toggleNotes() {
    const m = margins();
    if (!m) return;
    m.want(!m.wanted());
    const n = m.count();
    say(!m.wanted() ? "Commentaires cachés (V pour les afficher)"
      : !n ? "Aucun commentaire pour l'instant\u00a0: les prochains s'afficheront dans les marges"
        : n === 1 ? "Un commentaire affiché (V pour le cacher)" : n + " commentaires affichés (V pour les cacher)");
  }

  // a click without a tool on a bubble or a commented passage opens its card, elsewhere it leaves it
  function openNote(x, y) {
    const m = margins();
    const id = m && m.at(x, y);
    if (!id) { if (m) m.drop(); return; }
    if (!m.wanted()) toggleNotes();
    m.choose(id);
  }

  // a row lower than the screen goes to its middle; a higher one keeps the scroll
  function centre(page) {
    const all = rows();
    const row = all[rowOf(all, page)];
    if (row && row.height <= viewer.clientHeight) viewer.scrollTop = targetOf(row);
  }

  // any change of zoom: the buttons, Ctrl+wheel, the pinch. The module that zooms sets its scroll
  // after setZoom (finition.js keeps the point under the mouse): the row is centred after it.
  Editor.on("change", () => {
    if (!active || !Editor.state.doc || fitting) return;
    const page = shown;
    const zoomed = Math.abs(Editor.state.zoom - lastZoom) > 1e-9;
    layout();
    if (!zoomed) { refresh(); return; }
    lastZoom = Editor.state.zoom;
    fitted = false;
    givenUp = null;
    awake(true);
    queueMicrotask(() => {
      if (!active) return;
      centre(page);
      refresh();
      point();
    });
  });

  // one step of the editor (its own buttons), the point at the middle of the screen staying there
  function zoomBy(direction) {
    const button = direction > 0 ? zoomIn : zoomOut;
    if (!button || button.disabled) return;
    const slot = slots()[shown];
    if (!slot) return;
    const box = viewer.getBoundingClientRect();
    const x = box.left + viewer.clientWidth / 2, y = box.top + viewer.clientHeight / 2;
    const was = slot.getBoundingClientRect();
    const fx = (x - was.left) / was.width, fy = (y - was.top) / was.height;
    button.click();
    const now = slot.getBoundingClientRect();
    viewer.scrollLeft += now.left + fx * now.width - x;
    // a page higher than the screen still fills it: the next arrow goes to the next page
    const top = viewer.scrollTop + now.top + fy * now.height - y;
    const end = slot.offsetTop + slot.offsetHeight - viewer.clientHeight;
    viewer.scrollTop = Math.min(Math.max(top, slot.offsetTop), Math.max(end, slot.offsetTop));
  }

  let saidTimer = 0, told = "";
  function refresh() {
    const doc = Editor.state.doc;
    if (!active || !doc) return;
    const all = rows();
    const row = all[middleRow(all)];
    if (!row) return;
    const first = row.pages[0] + 1, last = row.pages[row.pages.length - 1] + 1;
    shown = first - 1;
    const pages = first === last ? String(first) : first + (last - first === 1 ? " et " : " à ") + last;
    where.textContent = pages + " / " + doc.page_count;
    // the width of the longest text (« 17 et 18 / 18 »): the buttons stay under the mouse
    const digits = String(doc.page_count).length;
    where.style.setProperty("--e89-ch", String(columns() > 1 ? 3 * digits + 6 : 2 * digits + 3));
    factor.textContent = Math.round(Editor.state.zoom * 100) + "\u00a0%";
    const off = (b, value) => b.setAttribute("aria-disabled", String(!!value));   // the focus stays on it
    off(buttons.out, zoomOut.disabled);
    off(buttons.in, zoomIn.disabled);
    off(buttons.two, doc.page_count < 2);
    buttons.one.setAttribute("aria-pressed", String(columns() === 1));
    buttons.two.setAttribute("aria-pressed", String(columns() === 2));
    for (const name of ["laser", "highlight", "strike", "comment", "fill", "correct"]) buttons[name].setAttribute("aria-pressed", String(tool === name));
    buttons.look.setAttribute("aria-pressed", String(!editing));
    buttons.edit.setAttribute("aria-pressed", String(editing));
    for (const node of [buttons.fill, buttons.correct, filled, buttons.highlight, ...TONES.map((name) => buttons["tone-" + name]), buttons.strike, buttons.comment]) node.hidden = !editing;
    buttons.laser.hidden = editing;
    if (margins()) {
      const n = margins().count(), on = margins().wanted(), badge = buttons.notes.querySelector(".marge-count");
      buttons.notes.setAttribute("aria-pressed", String(on));
      buttons.notes.title = (on ? "Cacher" : "Afficher") + " les commentaires (V)";
      badge.hidden = !n;
      badge.textContent = n > 99 ? "99+" : String(n);
    }
    for (const name of TONES) buttons["tone-" + name].setAttribute("aria-pressed", String(tone === name));
    stage.classList.toggle("e89-wide", viewer.scrollWidth > viewer.clientWidth + 1);
    const text = (first === last ? "Page " : "Pages ") + pages + " sur " + doc.page_count;
    clearTimeout(saidTimer);
    if (told !== text) saidTimer = setTimeout(() => { heard.textContent = told = text; }, 500);
  }

  let scrolled = 0;
  viewer.addEventListener("scroll", () => {
    if (!active || scrolled) return;
    scrolled = requestAnimationFrame(() => { scrolled = 0; refresh(); point(); });
  }, { passive: true });

  // ---- step 89: the tool in use, the laser --------------------------------------------------

  let tool = null;        // null, "laser", "highlight", "strike", "comment", "fill" or "correct"
  let mouseAt = null;     // the last place of the mouse {x, y}; null once a finger is used
  let laserAt = null;     // where the laser points: the mouse, or the finger while it is down

  let editing = false;    // « Modifier », else « Présenter »
  const LOOK = "Présenter\u00a0: la page se regarde et se déplace, rien ne se modifie";

  const GUIDE = {
    highlight: "Surligneur\u00a0: faites glisser sur le texte, Échap pour le ranger",
    strike: "Rature\u00a0: faites glisser sur le texte, Échap pour la ranger",
    comment: "Commentaire\u00a0: cliquez sur la page ou faites glisser sur le texte, Échap pour le ranger",
  };
  // a tool that takes the presses on the pages: « Remplir » and « Corriger » leave them the drag and the scroll
  const pressing = () => !!tool && tool !== "fill" && tool !== "correct";
  // a tool whose word is chosen by Alt and an arrow
  const choosing = () => !!MARKERS[tool] || tool === "correct";
  function setTool(name) {
    if (tool === "fill" && name !== "fill") filler().stop();
    if (tool === "correct" && name !== "correct") corrector().stop();
    tool = name;
    if (tool) { starting = null; edit(tool !== "laser"); }
    dropPick();
    stage.classList.toggle("e89-fill-on", tool === "fill");
    stage.classList.toggle("e89-correct-on", tool === "correct");
    stage.classList.toggle("e89-laser-on", tool === "laser");
    stage.classList.toggle("e89-mark-on", !!MARKERS[tool] && tool !== "comment");
    stage.classList.toggle("e89-comment-on", tool === "comment");
    if (GUIDE[name]) say(GUIDE[name]);
    if (name === "correct") corrector().start();
    laserAt = tool === "laser" ? mouseAt : null;
    point();
    refresh();
  }

  function edit(on) {
    if (editing && !on && margins()) margins().settle();   // a comment being changed is kept
    editing = on;
    stage.classList.toggle("e89-edit", on);
  }
  function setMode(on) {
    if (on === editing) return;
    starting = null;
    edit(on);
    setTool(null);
    if (on) toggleFill(); else say(LOOK);
  }

  // the point shows over a page only; elsewhere the mouse keeps its cursor
  function point() {
    const under = laserAt && tool === "laser" ? document.elementFromPoint(laserAt.x, laserAt.y) : null;
    const over = !!(under && under.closest("#viewer .page-slot"));
    dot.hidden = !over;
    if (over) dot.style.transform = "translate(" + laserAt.x + "px," + laserAt.y + "px)";
  }

  // on once the document said what it allows; given up when the user took a tool or a mode, or left,
  // meanwhile: « Remplir » pressed again then starts anew
  let starting = null;   // the start of « Remplir » going on: a double click is one
  async function toggleFill() {
    if (tool === "fill") { setTool(null); return; }
    if (starting) return;
    setTool(null);
    const mine = starting = {};
    try {
      if (await filler().start()) {
        if (starting === mine) setTool("fill"); else if (tool !== "fill") filler().stop();
      }
    } finally { if (starting === mine) starting = null; }
  }

  function act(b) {
    if (b.getAttribute("aria-disabled") === "true") return;
    // the paragraph open is written first; refused, it stays and the button does nothing
    if (correcting()) { corrector().settle().then((ok) => { if (ok && active) act(b); }); return; }
    const name = b.dataset.act;
    if (name === "in") zoomBy(1);
    else if (name === "out") zoomBy(-1);
    else if (name === "one") setPerRow(1);
    else if (name === "two") setPerRow(2);
    else if (name === "laser" || name === "correct" || MARKERS[name]) setTool(tool === name ? null : name);
    else if (name.startsWith("tone-")) {
      tone = name.slice(5);
      if (tool !== "highlight") setTool("highlight");
      else { refresh(); if (caret) drawCaret(); }
    }
    else if (name === "notes") toggleNotes();
    else if (name === "fill") toggleFill();
    else if (name === "look" || name === "edit") setMode(name === "edit");
    else if (name === "quit") leave();
  }

  // ---- step 89, point 6: highlight, strike out, comment (the annotations of step 88) --------
  //
  // A drag over the text takes whole words, in the order of reading, over several pages too; a
  // click takes one word, or puts a comment at its place. The words are those of the text layer of
  // selection.js, the boxes those app/engine/annoter.py asks for. Each mark is one call, one after
  // the other; Ctrl+Z takes the last one back. leave() asks « Garder les annotations ? ».

  const TONES = ["yellow", "green", "pink", "blue"];
  const MARKERS = { highlight: true, strike: true, comment: true };
  const TOLD = {
    annoter_forbidden: "Les restrictions de ce PDF interdisent les annotations",
    annoter_text_too_long: "Ce commentaire est trop long",
    annoter_locked: "Ce PDF interdit de changer cette annotation",
    annoter_fixed_text: "Ce texte a été écrit sur la page par un autre logiciel\u00a0: il ne se modifie pas ici",
    annoter_unknown: "Ce commentaire n'est plus dans le document",
    input_kept: "Annotation non faite\u00a0: la saisie en cours est gardée",
  };
  let tone = "yellow";
  let pick = null;        // the gesture in progress: {kind, x, y, from, to, moved}
  let session = null;     // what this presentation annotated: {mark, made: [[ids], ...],
                          // reading: the gestures not turned into a call yet, over: document replaced}
  let work = Promise.resolve();   // the calls, one at a time

  // the place of the screen on a page: {page, x, y} in points of the displayed page; ``near`` takes
  // the nearest page when the point is on none
  function spotAt(x, y, near) {
    let best = null, gap = near ? Infinity : 1;
    slots().forEach((slot, page) => {
      const r = slot.getBoundingClientRect();
      const d = Math.hypot(Math.max(0, r.left - x, x - r.right), Math.max(0, r.top - y, y - r.bottom));
      if (d < gap) { gap = d; best = { page, r }; }
    });
    if (!best) return null;
    const size = Editor.state.doc.pages[best.page], z = Editor.state.zoom;
    const inside = (v, max) => Math.max(0, Math.min(v, max));
    return { page: best.page, x: inside((x - best.r.left) / z, size.width), y: inside((y - best.r.top) / z, size.height) };
  }

  const layers = new Map();   // page -> reply of /api/selection/page being asked
  function known(page) {
    const kept = Editor.selection && Editor.selection.data.get(page);
    return kept && kept.revision === Editor.state.doc.revision ? kept : null;
  }
  function layerOf(page) {
    const kept = known(page);
    if (kept) return Promise.resolve(kept);
    const key = page + "@" + Editor.state.doc.revision;
    if (!layers.has(key)) {
      const call = Editor.api("/api/selection/page/" + page, { quiet: true });
      layers.set(key, call);
      call.catch(() => {}).then(() => layers.delete(key));
    }
    return layers.get(key);
  }

  // The words a point stands for, [from, to[ in the order of reading: the word under it, else none,
  // at the edge of the nearest one (the rule of selection.js, with some room above and below a line).
  function spanAt(words, spot) {
    let best = -1, gap = Infinity, at = null;
    words.forEach((w, i) => {
      const a = w[4] * Math.PI / 180, dx = spot.x - w[0], dy = spot.y - w[1];
      const u = dx * Math.cos(a) + dy * Math.sin(a), v = dy * Math.cos(a) - dx * Math.sin(a);
      const d = Math.hypot(Math.max(0, -u, u - w[2]), Math.max(0, -v, v - w[3]));
      if (d < gap) { gap = d; best = i; at = { u, v }; }
    });
    if (best < 0) return [0, 0];
    const w = words[best], room = 0.4 * w[3];
    if (at.v < -room || at.v > w[3] + room) {   // off the line: its start above it, its end below
      const way = at.v < 0 ? -1 : 1;
      let i = best;
      while (words[i + way] && words[i + way][6] === w[6]) i += way;
      return way < 0 ? [i, i] : [i + 1, i + 1];
    }
    if (at.u < 0) return [best, best];
    return at.u > w[2] ? [best + 1, best + 1] : [best, best + 1];
  }

  // [{page, boxes}] of a gesture on the pages whose words are given
  function partsOf(p, wordsOf) {
    const [a, b] = p.from.page <= p.to.page ? [p.from, p.to] : [p.to, p.from];
    const parts = [];
    for (let page = a.page; page <= b.page; page++) {
      const words = wordsOf(page);
      if (!words) continue;
      const ends = [];
      if (page === a.page) ends.push(spanAt(words, a)); else ends.push([0, 0]);
      if (page === b.page) ends.push(spanAt(words, b)); else ends.push([words.length, words.length]);
      const boxes = words.slice(Math.min(ends[0][0], ends[1][0]), Math.max(ends[0][1], ends[1][1])).map((w) => w.slice(0, 5));
      if (boxes.length) parts.push({ page, boxes });
    }
    return parts;
  }

  function wipe() {
    for (const node of viewer.querySelectorAll(".e89-pick")) node.remove();
  }

  // the words the gesture takes so far, over the page
  function preview() {
    wipe();
    if (!pick || !pick.moved) return;
    const parts = partsOf(pick, (page) => {
      const d = known(page);
      if (!d) layerOf(page).then(() => { if (pick) preview(); }, () => {});
      return d && d.words;
    });
    draw(pick.kind, parts);
  }

  function draw(kind, parts) {
    const z = Editor.state.zoom;
    for (const part of parts) {
      const slot = slots()[part.page];
      const over = document.createElement("div");
      over.className = "e89-pick";
      over.dataset.kind = kind;
      over.dataset.tone = kind === "comment" || kind === "correct" ? "blue" : tone;
      for (const [x, y, w, h, angle] of part.boxes) {
        const box = document.createElement("i");
        box.style.cssText = "left:" + x * z + "px;top:" + y * z + "px;width:" + w * z + "px;height:" + h * z + "px;transform:rotate(" + angle + "deg)";
        over.appendChild(box);
      }
      slot.appendChild(over);
    }
  }

  function drawTo(x, y) {
    if (Math.hypot(x - pick.x, y - pick.y) > 4) pick.moved = true;
    if (!pick.moved) return;
    // near the top or the bottom of the screen, a page higher than it scrolls on
    if (viewer.querySelector(".page-slot").offsetHeight > viewer.clientHeight) {
      if (y < 24) viewer.scrollTop -= 24;
      else if (y > viewer.clientHeight - 24) viewer.scrollTop += 24;
    }
    pick.to = spotAt(x, y, true);
    preview();
  }

  function dropPick() {
    pick = caret = null;
    wipe();
  }

  // The keyboard alone: Alt and an arrow choose a word of the page shown (or the first word of the
  // line above or below), Maj extends to several, Entrée marks them with the tool in use; « Corriger »
  // takes one word, whose paragraph Entrée opens.
  let caret = null;       // {page, from, to}: the word it started at, the word it is on
  async function moveCaret(name, extend) {
    const kind = tool, page = shown, mine = session;
    let d = null;
    try { d = await layerOf(page); } catch (e) { return; }
    if (!active || tool !== kind || pick || session !== mine || !Editor.state.doc) return;
    const words = d.words;
    if (!words.length) { say(kind === "correct" ? "Aucun texte à corriger sur cette page" : "Aucun texte à marquer sur cette page"); return; }
    if (!caret || caret.page !== page) caret = { page, from: 0, to: 0 };
    else {
      const way = name === "ArrowLeft" || name === "ArrowUp" ? -1 : 1;
      let i = caret.to + way;
      if (name === "ArrowUp" || name === "ArrowDown") {
        i = caret.to;
        while (words[i] && words[i][6] === words[caret.to][6]) i += way;
        while (way < 0 && words[i - 1] && words[i - 1][6] === words[i][6]) i -= 1;
      }
      if (words[i]) caret.to = i;
      if (!extend || kind === "correct") caret.from = caret.to;
    }
    // Entrée marks from here on: the button of the tool, pressed by it, or a card keeps the focus no more
    if (bar.contains(document.activeElement) || (margins() && margins().cardOf(document.activeElement))) document.activeElement.blur();
    drawCaret();
    const box = viewer.querySelector(".e89-pick i:" + (caret.to < caret.from ? "first" : "last") + "-child").getBoundingClientRect();
    if (box.top < 40) viewer.scrollTop += box.top - 40;
    else if (box.bottom > viewer.clientHeight - 100) viewer.scrollTop += box.bottom - viewer.clientHeight + 100;
    heard.textContent = words.slice(Math.min(caret.from, caret.to), Math.max(caret.from, caret.to) + 1).map((w) => w[5]).join(" ");
  }
  function caretParts() {
    const d = caret && known(caret.page);
    if (!d) return [];
    const boxes = d.words.slice(Math.min(caret.from, caret.to), Math.max(caret.from, caret.to) + 1).map((w) => w.slice(0, 5));
    return [{ page: caret.page, boxes }];
  }
  function drawCaret() {
    wipe();
    draw(tool, caretParts());
  }
  function markCaret() {
    const parts = caretParts();
    if (tool === "correct") {
      dropPick();
      if (!parts.length || !parts[0].boxes.length) return;
      const [x, y, w, h, angle] = parts[0].boxes[0], a = angle * Math.PI / 180;
      corrector().press();
      corrector().click({ page: parts[0].page, x: x + (w * Math.cos(a) - h * Math.sin(a)) / 2, y: y + (w * Math.sin(a) + h * Math.cos(a)) / 2 });
      return;
    }
    caret = null;
    if (parts.length) session.reading = Promise.all([session.reading, put(tool, parts, null, session)]);
  }

  // a gesture ended just before the mode still marks: the question at the end counts it
  async function finish(p, mine) {
    const passage = p.moved || p.kind !== "comment";
    let parts = null;
    if (passage) {
      const words = new Map();
      try {
        for (let n = Math.min(p.from.page, p.to.page); n <= Math.max(p.from.page, p.to.page); n++) {
          const d = await layerOf(n);
          if (d.scan === "pending" && !d.words.length) { say("Le texte de cette page est encore en cours de lecture"); wipe(); return; }
          words.set(n, d.words);
        }
      } catch (e) { say("Annotation non faite"); wipe(); return; }
      if (mine.over) { wipe(); return; }
      parts = partsOf(p, (n) => words.get(n));
      if (!parts.length) { wipe(); say("Aucun texte à cet endroit"); return; }
    }
    await put(p.kind, parts, p.from, mine);
  }

  // the mark itself; a comment asks its text first, and goes to ``point`` when it has no passage
  async function put(kind, parts, point, mine) {
    if (kind !== "comment") {
      annotate(mine, kind, kind === "highlight" ? { parts, color: tone } : { parts });
      return;
    }
    const text = await askText();
    if (!text || mine.over) { wipe(); return; }
    annotate(mine, "comment", parts ? { text, parts } : { text, point });
  }

  // one call after the other, the revision read when its turn comes
  function inTurn(mine, run) {
    work = work.then(async () => {
      if (mine.over) return;
      try {
        if (mine.mark === null) mine.mark = (await Editor.api("/api/annoter/mark", { method: "POST", quiet: true })).mark;
        await run(mine);
        await Editor.refresh();
      } catch (e) {
        if (active) say(TOLD[e.code] || "Annotation non faite");
      } finally {
        if (caret) drawCaret(); else if (!pick) wipe();
      }
    });
    return work;
  }

  function annotate(mine, kind, body) {
    return inTurn(mine, async () => {
      const done = await Editor.api("/api/annoter/" + kind, { json: { ...body, revision: Editor.state.doc.revision }, quiet: true });
      mine.made.push(done.created);
      heard.textContent = { highlight: "Passage surligné", strike: "Passage raturé", comment: "Commentaire ajouté" }[kind];
      if (kind === "comment" && active && margins() && !margins().wanted()) say("Commentaire ajouté\u00a0: V pour l'afficher");
    });
  }

  // Step 99-notes: any gesture on the comments, ``run`` changing the document of one step at most
  // (none when nothing changed); true once done.
  // ``notes``: whether the step is one of the comments, told by the question at the end.
  async function through(run, notes = true) {
    const mine = session;
    let ok = false;
    await inTurn(mine, async () => {
      const before = Editor.state.doc.revision;
      ok = await run() !== false;
      await Editor.refresh();
      if (Editor.state.doc && Editor.state.doc.revision !== before) mine.made.push(Object.assign([], { notes }));
    });
    return ok;
  }
  function change(path, json, done) {
    return through(async () => {
      await Editor.api("/api/annoter/" + path, { json: { ...json, revision: Editor.state.doc.revision }, quiet: true });
      if (done && active) say(done.replace(/\.$/, "") + " (Ctrl+Z pour revenir en arrière)");
    });
  }

  // Everything this presentation changed is one step of the history each, the last ones: undone as such,
  // whatever it was (an annotation, a comment moved, its colour, a field filled). The engine counts the
  // steps done since the mark of the presentation: what was done before it is never undone here.
  function takeBack() {
    const mine = session;
    if (margins()) margins().settle();   // a block moved a moment ago is the last change
    if (filler() && filler().reading()) { filler().done().then(takeBack); return; }   // so is a box just clicked
    inTurn(mine, async () => {
      await window.EditorFormWrites.idle();
      const { steps } = await Editor.api("/api/annoter/mark/" + mine.mark, { quiet: true });
      if (steps === null ? !mine.made.length : !steps) return;
      const note = (mine.made[mine.made.length - 1] || []).length;
      await Editor.api("/api/document/undo", { method: "POST", quiet: true });
      mine.made.pop();
      say(note ? "Dernière annotation retirée" : "Dernier changement annulé");
    });
  }

  function question(id, title, inner, actions) {
    const dialog = document.createElement("dialog");
    dialog.id = id;
    dialog.className = "dlg";
    dialog.setAttribute("aria-labelledby", id + "-title");
    dialog.innerHTML = '<form method="dialog"><div class="dlg-h"><h2 id="' + id + '-title">' + title + '</h2></div>' +
      '<div class="dlg-c">' + inner + '</div><div class="actions dlg-f"><span class="grow"></span>' + actions + "</div></form>";
    document.body.appendChild(dialog);
    return dialog;
  }
  function answer(dialog, first) {
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => resolve(dialog.returnValue), { once: true });
      dialog.returnValue = "";
      dialog.showModal();
      first.focus();
    });
  }

  const textDialog = question("e89-comment", "Commentaire",
    '<label class="lb" for="e89-comment-text">Texte du commentaire</label><textarea id="e89-comment-text" rows="4" maxlength="10000" aria-describedby="e89-comment-help"></textarea>' +
    '<p id="e89-comment-help" class="lb">Ctrl+Entrée pour ajouter, Échap pour annuler.</p>',
    '<button type="submit" class="btn lg primary" value="ok">Ajouter</button><button type="submit" class="btn lg ghost" value="cancel">Annuler</button>');
  const field = textDialog.querySelector("textarea");
  const submit = textDialog.querySelector('[value="ok"]');
  field.addEventListener("input", () => { submit.disabled = !field.value.trim(); });
  textDialog.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.ctrlKey && !submit.disabled) { e.preventDefault(); textDialog.close("ok"); }
  });
  async function askText() {
    field.value = "";
    submit.disabled = true;
    const ok = await answer(textDialog, field) === "ok";
    awake();
    return ok ? field.value.trim() : "";
  }

  const keepDialog = question("e89-garder", "Garder les annotations\u00a0?", '<p id="e89-garder-text"></p>',
    '<button type="submit" class="btn lg primary" value="yes">Oui</button><button type="submit" class="btn lg" value="no">Non</button>');
  keepDialog.setAttribute("aria-describedby", "e89-garder-text");

  // At the end of the presentation, in the editor given back. Échap keeps them, as « Oui ».
  async function askKeep(mine) {
    await mine.reading;
    await window.EditorFormWrites.idle();
    await work;
    if (mine.mark === null || mine.over) return;
    const path = "/api/annoter/mark/" + mine.mark;
    try {
      const now = await Editor.api(path), count = now.ids.length;
      const also = mine.made.some((ids) => ids.notes) ? " et modifié des commentaires" : "";
      if (!count && !(now.changed && mine.made.length)) return;
      document.getElementById("e89-garder-text").textContent = !count
        ? "Vous avez modifié des commentaires pendant la présentation. « Non » les remet comme avant."
        : count === 1
          ? "Vous avez fait une annotation" + also + " pendant la présentation. « Non » la retire du document" + (also ? " et remet les commentaires comme avant." : ".")
          : "Vous avez fait " + count + " annotations" + also + " pendant la présentation. « Non » les retire toutes du document" + (also ? " et remet les commentaires comme avant." : ".");
      if (await answer(keepDialog, keepDialog.querySelector('[value="yes"]')) !== "no") return;
      if (mine.over) return;
      await Editor.api(path + "/drop", { json: { revision: Editor.state.doc.revision } });
      await Editor.refresh();
    } catch (e) { /* Editor.api said why; the annotations stay, « Annuler » takes them back */ }
  }

  // Tab: into the bar, along its buttons, and out of it past its ends
  function tabTo(direction) {
    const all = [...Object.values(buttons).filter((b) => !b.hidden), ...(margins() ? margins().cards() : [])];
    const at = all.indexOf(document.activeElement);
    const next = at < 0 ? (direction > 0 ? 0 : all.length - 1) : at + direction;
    if (all[next]) all[next].focus();
    else all[at].blur();
  }

  // the window changes size (its full screen, the bar of the tabs hidden): the zoom follows
  let pending = 0;
  if (window.ResizeObserver) new ResizeObserver(() => {
    if (!active || !applied || (applied.w === viewer.clientWidth && applied.h === viewer.clientHeight)) return;
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(() => {
      if (fitted) {
        const kept = givenUp;   // the zoom to give back outlives another size of the window
        apply();
        givenUp = kept;
        return;
      }
      if (!active) return;
      const page = shown;
      applied = { w: viewer.clientWidth, h: viewer.clientHeight };
      layout();
      centre(page);
      refresh();
    });
  }).observe(viewer);

  // ---- the hint and the pointer ------------------------------------------------------------

  let hintTimer = 0;
  // ``stay``: in sight, the bar with it (held()), until the next message or hush()
  function say(text, stay) {
    clearTimeout(hintTimer);
    hint.textContent = text;
    hint.hidden = false;
    hint.classList.remove("e81-gone");
    if (stay) awake(true); else hintTimer = setTimeout(hush, 3500);
  }
  function hush() {
    clearTimeout(hintTimer);
    hint.classList.add("e81-gone");
  }

  let idleTimer = 0;
  // the bar stays while the mouse is on it, the keyboard in it or the page dragged
  const held = () => !!pan || !!pick || !!(corrector() && corrector().held()) || !!(margins() && margins().busy()) || !!bar.querySelector(":focus-visible")
    || !!(mouseAt && bar.matches(":hover"));
  function rest() {
    if (!active) return;
    if (held()) { idleTimer = setTimeout(rest, 500); return; }
    stage.classList.add("e81-idle");
    dock.classList.add("e89-away");
  }
  // a gesture shows the bar; only the mouse shows its cursor again
  function awake(byKey) {
    if (!byKey) stage.classList.remove("e81-idle");
    dock.classList.remove("e89-away");
    clearTimeout(idleTimer);
    if (active) idleTimer = setTimeout(rest, 2500);
  }
  // the browser sends a mousemove without move when the page scrolls under a still mouse
  let moved = "";
  window.addEventListener("mousemove", (e) => {
    const now = [e.clientX, e.clientY, e.screenX, e.screenY].join();
    if (active && now !== moved) awake();
    moved = now;
  }, true);
  bar.addEventListener("focusin", () => { if (active) awake(true); });

  let pan = null;         // the page dragged by the mouse: {x, y, left, top}
  window.addEventListener("pointermove", (e) => {
    if (e.pointerType === "mouse") mouseAt = { x: e.clientX, y: e.clientY };
    if (!active) return;
    if (pan && !(e.buttons & 1)) endPan();
    if (pick && e.isPrimary) {
      if (e.buttons & 1) drawTo(e.clientX, e.clientY); else dropPick();
    }
    if (pan) {
      viewer.scrollLeft = pan.left - (e.clientX - pan.x);
      viewer.scrollTop = pan.top - (e.clientY - pan.y);
    }
    if (tool === "laser" && (e.pointerType === "mouse" || (e.isPrimary && laserAt))) {
      laserAt = { x: e.clientX, y: e.clientY };
      point();
    }
  }, true);
  root.addEventListener("mouseleave", () => {
    mouseAt = laserAt = null;
    if (active) point();
  });
  function endPan() {
    pan = null;
    stage.classList.remove("e89-drag");
  }
  let pressed = null;     // where the last press began: a click that dragged the page opens no comment
  function press(e) {
    awake();
    pressed = { x: e.clientX, y: e.clientY };
    if (filler()) filler().press();
    if (corrector()) corrector().press();
    if (bar.contains(e.target)) return;
    if (tool === "correct") dropPick();   // the word chosen by the keyboard
    const card = margins() && margins().cardOf(document.activeElement);
    if (card || bar.contains(document.activeElement)) document.activeElement.blur();
    if (margins() && margins().cardOf(e.target)) return;
    const touch = e.pointerType !== "mouse";
    if (touch) mouseAt = null;
    if (tool === "laser") {
      // a second finger pinches: no point under it
      laserAt = e.isPrimary ? { x: e.clientX, y: e.clientY } : null;
      point();
    } else if (pressing()) {
      // a second finger pinches: the gesture of the first one marks nothing
      const spot = e.isPrimary && e.button === 0 ? spotAt(e.clientX, e.clientY, false) : null;
      dropPick();
      if (spot) pick = { kind: tool, x: e.clientX, y: e.clientY, from: spot, to: spot, moved: false };
    } else if (!touch && e.button === 0) {
      pan = { x: e.clientX, y: e.clientY, left: viewer.scrollLeft, top: viewer.scrollTop };
      stage.classList.add("e89-drag");
    }
  }
  function lift(e) {
    endPan();
    if (e.pointerType !== "mouse") { laserAt = null; point(); }
    if (!pick || !e.isPrimary || e.button !== 0) return;
    const p = pick;
    pick = null;   // its preview stays until the page comes back with the mark
    session.reading = Promise.all([session.reading, finish(p, session)]);
  }
  window.addEventListener("pointercancel", (e) => { if (active) { dropPick(); lift(e); } }, true);

  // ---- enter and leave --------------------------------------------------------------------

  function tellHost(on) {
    if (inFrame) window.parent.postMessage({ protocol: PROTOCOL, type: on ? "on" : "off" }, hostOrigin);
  }

  // What a tool of « Corriger » holds is written first, its panel being out of sight: null when none does,
  // else a promise, false when it is refused (it stays open in the editor, which says why).
  function unsettled() {
    for (const held of [window.RichTextZone, window.EditorWord, window.EditorOcr]) {
      const done = held && held.settle ? held.settle() : true;
      if (done !== true) return done;
    }
    return null;
  }

  let settling = false;
  function enter() {
    const doc = Editor.state.doc;
    if (active || settling || !doc || dialogOpen()) return;
    const waited = unsettled();
    if (waited) {
      settling = true;
      waited.catch(() => false).then((ok) => { settling = false; if (ok) enter(); });
      return;
    }
    // step 99-notes: the text being changed in a block goes in the document first; refused, it stays
    if (margins() && margins().waiting()) {
      margins().flush().then((ok) => { if (ok && !margins().waiting()) enter(); });
      return;
    }
    active = { zoom: Editor.state.zoom, onePage: Editor.state.onePage, top: viewer.scrollTop, left: viewer.scrollLeft, page: Editor.state.page,
               toggled: false, fullSize: null, domFull: false, focus: document.activeElement };
    const mode = active;
    shown = Editor.state.page;
    heard.textContent = told = "";
    session = { mark: null, made: [], reading: null, over: false };
    root.classList.add("e81-on");
    tellHost(true);
    apply();
    say(HINT);
    awake();
    goFull(mode).then(() => { if (active === mode) apply(); });
  }

  function leave() {
    if (!active) return;
    if (margins()) margins().settle();   // a text being written, a card being moved: kept
    const mode = active, mine = session;
    const inText = correcting();   // the mode ends under a paragraph: it is written on its page meanwhile
    starting = null;
    setTool(null);
    edit(false);
    endPan();
    if (textDialog.open) textDialog.close("cancel");
    const inBar = bar.contains(document.activeElement) || !!(margins() && margins().cardOf(document.activeElement));
    active = null;
    applied = null;
    root.classList.remove("e81-on");
    stage.classList.remove("e81-idle", "e89-wide");
    dock.classList.remove("e89-away");
    clearTimeout(saidTimer);
    for (const name of ["--e89-cols", "--e89-top", "--e89-bottom", "--marge"]) column.style.removeProperty(name);
    if (inBar) {
      if (document.activeElement) document.activeElement.blur();
      if (mode.focus && mode.focus.isConnected) mode.focus.focus({ preventScroll: true });
    }
    if (margins()) margins().leave();
    clearTimeout(hintTimer);
    clearTimeout(idleTimer);
    hint.hidden = true;
    tellHost(false);
    backFromFull(mode);
    const doc = Editor.state.doc;
    if (!doc) return;
    Editor.setZoom(mode.zoom, mode.onePage);
    if (!Editor.inputPending() && !inText && mode.page < doc.page_count) Editor.showAt(mode.page, mode.top, mode.left);
    else {
      viewer.scrollTop = mode.top;
      viewer.scrollLeft = mode.left;
    }
    askKeep(mine);
  }

  function setPerRow(n) {
    perRow = n;
    try { localStorage.setItem(KEY_PER_ROW, String(n)); } catch (e) { /* kept for this page only */ }
    apply();
    say(n === 1 ? "Une page en largeur" : n + " pages côte à côte");
  }

  // the document closed or replaced under the mode (Ctrl+W of a tab): the mode ends
  Editor.on("open", () => {
    if (session) session.over = true;
    if (active && correcting()) window.RichTextZone.drop();   // it was of the document before
    if (active) leave();
  });
  Editor.on("change", () => { if (active && !Editor.state.doc) leave(); });

  // ---- the keys ---------------------------------------------------------------------------

  const NEXT = new Set(["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"]);
  const PREVIOUS = new Set(["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]);
  const TOOL_KEYS = { l: "laser", s: "highlight", r: "strike", c: "comment", v: "notes", e: "fill", t: "correct", p: "look", m: "edit" };
  // Maj and an arrow: the view moves over a page larger than the screen
  const PAN = { ArrowLeft: [-120, 0], ArrowRight: [120, 0], ArrowUp: [0, -120], ArrowDown: [0, 120] };

  // a key of the control, of the text or of the paragraph being typed in
  const typed = (e) => [filler(), corrector()].some((one) => !!one && one.ownsKey(e));

  window.addEventListener("keydown", (e) => {
    if (!active) {
      if (e.key !== "F5" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || !Editor.state.doc || dialogOpen()) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (!e.repeat) enter();
      return;
    }
    if (dialogOpen() || e.key === "F11") return;   // a question keeps its keys; F11 stays the full screen
    if (margins() && margins().ownsKey(e)) { awake(true); return; }   // the menu of a comment, its text
    if (typed(e)) return;   // typed in a field or a paragraph: the bar stays away from it
    e.preventDefault();
    e.stopImmediatePropagation();
    if (filler() && filler().key(e)) return;
    if (corrector() && corrector().key(e)) return;
    awake(true);
    const card = margins() && margins().cardOf(document.activeElement);
    // step 99-notes: the keys of the card with the focus, or of the one chosen; with a tool in use Alt
    // and an arrow choose a word
    if (margins() && (card || !pressing()) && !(e.altKey && choosing()) && margins().key(e)) return;
    if (e.altKey || e.metaKey) {
      if (e.altKey && !e.ctrlKey && choosing() && PAN[e.key]) moveCaret(e.key, e.shiftKey);
      return;
    }
    // step 89: + (also = , the same key without Maj), - and 0, with Ctrl or without, as in the editor
    if (e.key === "+" || e.key === "=" || e.code === "NumpadAdd") { zoomBy(1); return; }
    if (e.key === "-" || e.code === "NumpadSubtract") { zoomBy(-1); return; }
    if (e.key === "0" || e.code === "Digit0") { if (!e.repeat) apply(); return; }
    if (e.ctrlKey) {
      if (/^z$/i.test(e.key) && !e.shiftKey && !e.repeat) takeBack();
      return;
    }
    // the row of digits of a French keyboard gives them with Maj only: the key counts, not its sign
    const digit = /^[1-4]$/.test(e.key) ? e.key : (/^Digit([1-4])$/.exec(e.code) || [])[1];
    const focused = bar.contains(document.activeElement) ? document.activeElement : card;
    if (e.key === "Escape") { if (editing) setMode(false); else if (tool) setTool(null); else leave(); }
    else if (e.key === "Tab") tabTo(e.shiftKey ? -1 : 1);
    else if (focused && (e.key === "Enter" || e.key === " ")) { if (!e.repeat) { if (card) margins().press(card); else act(focused); } }
    else if (caret && e.key === "Enter") { if (!e.repeat) markCaret(); }
    else if (digit) { if (!e.repeat) setPerRow(Number(digit)); }
    else if (TOOL_KEYS[e.key.toLowerCase()]) { if (!e.repeat) act(buttons[TOOL_KEYS[e.key.toLowerCase()]]); }
    else if (e.shiftKey && e.key === " ") step(-1);
    else if (e.shiftKey && PAN[e.key]) viewer.scrollBy(PAN[e.key][0], PAN[e.key][1]);
    else if (e.shiftKey) return;
    else if (NEXT.has(e.key)) step(1);
    else if (PREVIOUS.has(e.key)) step(-1);
    else if (e.key === "Home") show(0);
    else if (e.key === "End") show(rows().length - 1);
  }, true);

  for (const type of ["keyup", "keypress", "beforeinput", "paste", "cut"]) {
    window.addEventListener(type, (e) => {
      if (!active || dialogOpen()) return;
      if (margins() && margins().ownsKey(e)) return;
      if (typed(e)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
    }, true);
  }

  // ---- the pointer: it scrolls, it changes nothing ----------------------------------------

  const POINTER = ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "dblclick", "auxclick",
                   "contextmenu", "selectstart", "dragstart", "dragenter", "dragover", "drop"];
  for (const type of POINTER) {
    window.addEventListener(type, (e) => {
      if (!active) return;
      const box = e.target && e.target.closest && e.target.closest("dialog[open]");
      if (box) return;
      // the zoom of the editor, clicked by zoomBy() and finition.js: hidden in the mode, out of reach
      if (type === "click" && !e.isTrusted && (e.target === zoomIn || e.target === zoomOut)) return;
      // step 99-notes: a card, its text, its menu take their own gestures
      if (margins() && margins().owns(e)) {
        if (type === "pointerdown") {
          awake();
          if (corrector()) corrector().press();
          pressed = null;
          if (e.pointerType !== "mouse") mouseAt = null;
          if (bar.contains(document.activeElement)) document.activeElement.blur();
        }
        return;
      }
      // step 99-remplir: a field, a text being typed on the page; « Corriger »: the paragraph open
      if ([filler(), corrector()].some((one) => !!one && one.owns(e))) {
        if (type === "pointerdown") {
          awake();
          if (margins()) margins().drop();   // the keys of a card are no longer its own
          pressed = null;
          if (e.pointerType !== "mouse") mouseAt = null;
        }
        return;
      }
      e.stopImmediatePropagation();
      // the press of a finger told by main.js: cancelled, the finger would no longer scroll. A
      // tool takes it: the finger then points or marks, and scrolls nothing.
      if (type === "mousedown" && e.byFinger && !pressing()) return;
      e.preventDefault();
      if (type === "pointerdown") press(e);
      else if (type === "pointerup") lift(e);
      else if (type === "contextmenu") {
        if (!pressing() && !correcting() && margins() && !dock.contains(e.target)) margins().menuAt(e.clientX, e.clientY);
      } else if (type === "click") {
        const b = e.target && e.target.closest && e.target.closest("#e89-bar button");
        if (!b) {
          if (!pressing() && pressed && !dock.contains(e.target)
                   && Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) <= 4) {
            // « Remplir », « Corriger »: a bubble opens its comment, elsewhere the click writes or opens
            if (!tool || (margins() && margins().bubble(e.clientX, e.clientY))) openNote(e.clientX, e.clientY);
            else {
              if (margins()) margins().drop();
              (tool === "correct" ? corrector() : filler()).click(spotAt(e.clientX, e.clientY, false));
            }
          }
          return;
        }
        // a click leaves no focus: Entrée and Espace keep turning the pages
        if (e.detail > 0 && bar.contains(document.activeElement)) document.activeElement.blur();
        act(b);
      }
    }, true);
  }

  // ---- the command of « Pages » ------------------------------------------------------------

  const command = Editor.registerTool({
    id: "presentation", label: "Présentation", group: "Pages", task: "pages", section: "Document",
    icon: "present", hint: "Plein écran, sans les barres de l'éditeur (F5)",
    onClick: () => enter(),
  });
  if (command) {
    command.setAttribute("aria-keyshortcuts", "F5");
    const update = () => { command.disabled = !Editor.state.doc; };
    Editor.on("change", update);
    Editor.on("open", update);
    update();
  }

  // ---- the host of the tabs: its bar hidden while a frame presents -----------------------

  if (!inFrame) {
    let presenter = null;
    const frames = () => document.getElementById("e34-frames");
    const unhost = () => { presenter = null; root.classList.remove("e81-host"); };
    const shown = (frame) => frame.isConnected && frame.classList.contains("e34-active")
      && !!frames() && frames().classList.contains("e34-show");
    const check = () => {
      if (!presenter || shown(presenter)) return;
      const left = presenter;
      unhost();
      try { left.contentWindow.postMessage({ protocol: PROTOCOL, type: "stop" }, new URL(left.src).origin); } catch (e) { /* gone */ }
    };
    let watching = null;
    window.addEventListener("message", (event) => {
      const m = event.data;
      if (!m || m.protocol !== PROTOCOL || !LOCAL.test(event.origin)) return;
      const box = frames();
      const frame = box && [...box.querySelectorAll("iframe")].find((f) => f.contentWindow === event.source);
      if (!frame || new URL(frame.src).origin !== event.origin) return;
      if (m.type === "on" && shown(frame)) {
        presenter = frame;
        root.classList.add("e81-host");
        if (!watching) {
          watching = new MutationObserver(check);
          watching.observe(box, { attributes: true, childList: true, subtree: true, attributeFilter: ["class"] });
        }
      } else if (m.type === "off" && presenter === frame) {
        unhost();
      }
    });
  } else {
    window.addEventListener("message", (event) => {
      const m = event.data;
      if (event.source !== window.parent || event.origin !== hostOrigin || !m || m.protocol !== PROTOCOL) return;
      if (m.type === "stop" && active) leave();
    });
  }

  // the tests and the other modules
  Editor.presentation = { enter, leave, active: () => !!active, perRow: () => perRow, columns, tool: () => tool, editing: () => editing,
    change, through, say, hush, awake, reveal, page: () => shown, idle: () => work,
    counted: () => { if (session && active) session.made.push([]); }, showNotes: () => { if (margins() && !margins().wanted()) toggleNotes(); } };
})();
