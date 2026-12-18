/*
 * caviarder.js: step 51, the marks of redaction drawn on the page and « Chercher et masquer ».
 *
 * A mark is a pending Redact annotation of the file (GET /api/structure/marks, read at every
 * revision): a layer of #viewer (.cav-layer, placed as the one of formulaire.js on each
 * .page-slot[data-page]) shows each mark of every page on its rectangle, given in points of
 * the UNROTATED page, turned into the page shown by the inverse of the derotation matrix of
 * the page, then scaled by the zoom. The layer is drawn again at each change (zoom, page,
 * revision) and on each resize of the column (two pages side by side).
 *
 * « Zone à masquer » (window.EditorCaviarder.draw(), a button of the section « Caviardages en
 * attente » of structure.js): the pill of the tool, then a rectangle drawn with the mouse on
 * any page; released, it becomes a mark (POST /api/structure/marks/add, gesture "draw").
 * Échap abandons the rectangle being drawn, a second Échap (or « Quitter ») leaves the tool.
 * A mark is chosen by a click (or the focus): dragged it moves, dragged by one of its four
 * handles it is resized (POST /api/structure/marks/change), Suppr or « Supprimer la zone »
 * deletes it (POST /api/structure/marks/delete). Each gesture is one step of the history of
 * the engine: Ctrl+Z undoes it. A mark of several zones (an occurrence cut by a line break)
 * is only deleted. The layer lets the mouse through while another tool is in use.
 *
 * « Chercher et masquer » (window.EditorCaviarder.find()): a view of the panel Structure with
 * the four patterns and a free text; « Chercher » (POST /api/structure/find, the values in the
 * body, never in an address) lists the occurrences page by page, each with its excerpt and a
 * box checked, and says how many pages hold no text (not read). « Marquer la sélection »
 * poses one mark per occurrence checked, in one step (gesture "selection"); nothing is ever
 * applied here: the button « Appliquer » of Structure does it. No value found is logged.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const frame = $("app-frame");
  if (!Editor || !viewer) return;

  const KINDS = [["iban", "IBAN"], ["nir", "Numéro de sécurité sociale"],
    ["email", "Adresse de courriel"], ["phone", "Numéro de téléphone"]];
  const KIND_NAMES = Object.assign({ text: "Texte cherché" }, Object.fromEntries(KINDS));
  const CODES = ["structure_bad_request", "structure_stale", "structure_bad_zone", "structure_no_such_page",
    "structure_no_such_mark", "structure_mark_not_editable", "structure_nothing_to_find",
    "structure_find_text_too_long"];
  const MIN_DRAG = 4;  // pixels: a press without a drag poses nothing
  // 57 point 10: a mark of several zones (an occurrence cut by a line break) is only deleted;
  // its tooltip says so, and so does a message when it is dragged
  const FIXED = "Zone sur plusieurs lignes\u00a0: elle ne se déplace pas et ne se redimensionne pas. Supprimez-la, puis tracez une autre zone si besoin.";

  const style = document.createElement("style");
  style.textContent = `
    .cav-layer { position: absolute; left: 0; top: 0; width: 0; height: 0; z-index: 7; }
    .cav-layer.cav-off, .cav-layer.cav-off * { pointer-events: none; }
    .cav-mark { position: absolute; box-sizing: border-box; background: rgba(0, 0, 0, .35);
      border: 2px dashed #c62828; cursor: move; outline: none; }
    .cav-mark.cav-fixed { cursor: default; }
    .cav-mark.cav-chosen { border-style: solid; box-shadow: 0 0 0 2px #fff, 0 0 0 4px #c62828; }
    .cav-mark:focus-visible { box-shadow: 0 0 0 2px #fff, 0 0 0 4px #1565c0; }
    .cav-mark.cav-multi { background: transparent; border: 0; box-shadow: none; pointer-events: none; }
    .cav-layer:not(.cav-off) .cav-multi > .cav-zone { pointer-events: auto; }
    .cav-zone { position: absolute; box-sizing: border-box; background: rgba(0, 0, 0, .35);
      border: 2px dashed #c62828; }
    .cav-multi.cav-chosen > .cav-zone { border-style: solid; box-shadow: 0 0 0 2px #fff, 0 0 0 4px #c62828; }
    .cav-multi:focus-visible > .cav-zone { box-shadow: 0 0 0 2px #fff, 0 0 0 4px #1565c0; }
    .cav-handle { position: absolute; width: 10px; height: 10px; margin: -6px 0 0 -6px; background: #fff;
      border: 2px solid #c62828; box-sizing: border-box; }
    .cav-handle[data-h="nw"], .cav-handle[data-h="se"] { cursor: nwse-resize; }
    .cav-handle[data-h="ne"], .cav-handle[data-h="sw"] { cursor: nesw-resize; }
    .cav-delete { position: absolute; transform: translateY(-100%); margin-top: -6px; white-space: nowrap; }
    /* 57 point 7: a control laid over the page never stands on the paper with the colours of the
       theme alone; it carries the surface of the floating controls of the theme, its text reads in
       the light and in the dark theme */
    .cav-layer .cav-delete { background: var(--float); color: var(--text); box-shadow: var(--float-shadow), inset 0 0 0 1px var(--line-strong); }
    .cav-layer .cav-delete:hover { background: var(--chrome-3); }
    .cav-rubber { position: absolute; box-sizing: border-box; border: 2px dashed #c62828;
      background: rgba(198, 40, 40, .15); pointer-events: none; }
    #viewer.cav-drawing, #viewer.cav-drawing * { cursor: crosshair; }
    .cav-find fieldset { border: 0; margin: 0 0 8px; padding: 0; }
    .cav-find legend { font-weight: 600; margin-bottom: 4px; }
    .cav-find label { display: flex; gap: 6px; align-items: center; margin: 3px 0; }
    .cav-find .cav-free { display: block; margin-top: 6px; }
    .cav-find .cav-free input { width: 100%; box-sizing: border-box; margin-top: 3px; }
    .cav-results h4 { margin: 10px 0 4px; }
    .cav-results ul { list-style: none; margin: 0; padding: 0; }
    .cav-results li label { align-items: flex-start; }
    .cav-results mark { background: #ffe082; color: inherit; }
    .cav-results small { display: block; opacity: .75; }
  `;
  document.head.appendChild(style);

  const layer = document.createElement("div");
  layer.className = "cav-layer";
  viewer.appendChild(layer);

  let marks = [];          // GET /api/structure/marks of the revision `marksRev`
  let marksRev = null;
  let reading = 0;
  let chosen = null;       // xref of the mark chosen
  let gesture = null;      // a drag under way: {kind, ...}
  let pill = null;         // the pill of « Zone à masquer » while the tool is on
  let sending = false;

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }

  function messages() {
    return (window.EditorStructure && window.EditorStructure.messages) || {};
  }

  async function call(path, json, extra) {
    try {
      return await Editor.api(path, Object.assign({ json, handle: CODES }, extra || {}));
    } catch (e) {
      const text = messages()[e.code];
      if (CODES.includes(e.code)) Editor.notify("error", text || "Cette action n'a pas abouti. Réessayez.");
      throw e;
    }
  }

  // ---- geometry -----------------------------------------------------------------------------

  function slotOf(n) {
    return viewer.querySelector('.page-slot[data-page="' + n + '"]');
  }

  function pageOf(n) {
    const doc = Editor.state.doc;
    return doc && doc.pages && doc.pages[n];
  }

  // a rectangle of the unrotated page -> [left, top, width, height] in pixels of the layer
  function toLayer(n, rect) {
    const page = pageOf(n), slot = slotOf(n);
    if (!page || !slot || !slot.offsetWidth) return null;
    const [a, b, c, d, e, f] = page.derotation;
    const det = a * d - b * c;
    const ia = d / det, ib = -b / det, ic = -c / det, id = a / det;
    const ie = (c * f - d * e) / det, iff = (b * e - a * f) / det;
    const xs = [], ys = [];
    for (const [x, y] of [[rect[0], rect[1]], [rect[2], rect[3]], [rect[0], rect[3]], [rect[2], rect[1]]]) {
      xs.push(ia * x + ic * y + ie);
      ys.push(ib * x + id * y + iff);
    }
    const s = slot.offsetWidth / page.width;
    return [slot.offsetLeft + Math.min(...xs) * s, slot.offsetTop + Math.min(...ys) * s,
      (Math.max(...xs) - Math.min(...xs)) * s, (Math.max(...ys) - Math.min(...ys)) * s];
  }

  // a box [left, top, width, height] in pixels of the layer -> rectangle of the unrotated page
  function toPage(n, box) {
    const page = pageOf(n), slot = slotOf(n);
    const [a, b, c, d, e, f] = page.derotation;
    const s = slot.offsetWidth / page.width;
    const pts = [[box[0], box[1]], [box[0] + box[2], box[1] + box[3]]].map(([lx, ly]) => {
      const x = (lx - slot.offsetLeft) / s, y = (ly - slot.offsetTop) / s;
      return [a * x + c * y + e, b * x + d * y + f];
    });
    return [Math.min(pts[0][0], pts[1][0]), Math.min(pts[0][1], pts[1][1]),
      Math.max(pts[0][0], pts[1][0]), Math.max(pts[0][1], pts[1][1])];
  }

  // the point of an event in pixels of the layer
  function layerPoint(ev) {
    const r = viewer.getBoundingClientRect();
    return [ev.clientX - r.left + viewer.scrollLeft - viewer.clientLeft - layer.offsetLeft,
      ev.clientY - r.top + viewer.scrollTop - viewer.clientTop - layer.offsetTop];
  }

  function slotBox(n) {
    const slot = slotOf(n);
    return [slot.offsetLeft, slot.offsetTop, slot.offsetWidth, slot.offsetHeight];
  }

  function clampBox(n, box) {
    const [sl, st, sw, sh] = slotBox(n);
    const w = Math.min(box[2], sw), h = Math.min(box[3], sh);
    return [Math.max(sl, Math.min(box[0], sl + sw - w)), Math.max(st, Math.min(box[1], st + sh - h)), w, h];
  }

  // ---- reading and drawing the marks --------------------------------------------------------

  async function read() {
    const doc = Editor.state.doc;
    const ticket = ++reading;
    if (!doc) {
      marks = [];
      marksRev = null;
      draw();
      return;
    }
    let answer = null;
    try {
      answer = await Editor.api("/api/structure/marks", { quiet: true, background: true });
    } catch (e) {
      answer = null;
    }
    if (ticket !== reading) return;
    if (!answer) { marksRev = null; return; }
    marks = answer.marks;
    marksRev = answer.revision;
    if (!marks.some((m) => m.xref === chosen)) chosen = null;
    draw();
  }

  function otherTool() {
    const shownPill = $("tool-pill");
    return (!!shownPill && !shownPill.hidden && !pill) || !!document.querySelector('.toolbar [aria-pressed="true"]')
      || frame.dataset.formulaire === "preparer";
  }

  function draw() {
    if (gesture) return;  // the mark dragged or the rectangle drawn stays as it is
    const focused = layer.contains(document.activeElement) && document.activeElement.dataset.xref;
    layer.textContent = "";
    layer.classList.toggle("cav-off", otherTool());
    // the marks of another revision are never shown, nor moved: a gesture on them would be refused
    const current = !!Editor.state.doc && Editor.state.doc.revision === marksRev;
    if (current) layer.dataset.revision = String(marksRev); else delete layer.dataset.revision;
    if (!current) return;
    for (const m of marks) {
      const box = toLayer(m.page, m.rect);
      if (!box) continue;
      const node = el("div", null, "cav-mark" + (m.editable ? "" : " cav-fixed") + (m.xref === chosen ? " cav-chosen" : ""));
      node.tabIndex = 0;
      node.setAttribute("role", "button");
      node.setAttribute("aria-label", "Zone à masquer, page " + (m.page + 1));
      node.dataset.xref = String(m.xref);
      node.dataset.page = String(m.page);
      if (!m.editable) node.title = FIXED;
      place(node, box);
      // B02: a mark with quads (several zones) is shown zone by zone, never on its /Rect (their
      // union): what the page shows covered is what « Appliquer » erases
      if (!m.editable && Array.isArray(m.zones) && m.zones.length) {
        node.classList.add("cav-multi");
        for (const z of m.zones) {
          const zbox = toLayer(m.page, z);
          if (!zbox) continue;
          const part = el("div", null, "cav-zone");
          place(part, [zbox[0] - box[0], zbox[1] - box[1], zbox[2], zbox[3]]);
          node.appendChild(part);
        }
      }
      node.cavMark = m;
      node.addEventListener("mousedown", (ev) => pressMark(ev, node));
      node.addEventListener("focus", () => choose(m.xref));
      node.addEventListener("keydown", (ev) => {
        if (ev.key === "Delete" && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
          ev.preventDefault();
          ev.stopPropagation();
          if (!ev.repeat) remove(m);
        } else if (ev.key === "Escape" && chosen !== null && !pill) {
          ev.preventDefault();
          choose(null);
          node.blur();
        }
      });
      layer.appendChild(node);
      if (m.xref === chosen) {
        if (m.editable) {
          for (const h of ["nw", "ne", "sw", "se"]) {
            const handle = el("div", null, "cav-handle");
            handle.dataset.h = h;
            handle.style.left = (h[1] === "w" ? 0 : 100) + "%";
            handle.style.top = (h[0] === "n" ? 0 : 100) + "%";
            handle.addEventListener("mousedown", (ev) => pressHandle(ev, node, h));
            node.appendChild(handle);
          }
        }
        const del = el("button", "Supprimer la zone", "btn sm cav-delete");
        del.type = "button";
        del.style.left = box[0] + "px";
        del.style.top = box[1] + "px";
        del.addEventListener("mousedown", (ev) => ev.stopPropagation());
        del.addEventListener("click", (ev) => { ev.stopPropagation(); remove(m); });
        layer.appendChild(del);
      }
      if (focused === String(m.xref)) node.focus({ preventScroll: true });
    }
  }

  function place(node, box) {
    node.style.left = box[0] + "px";
    node.style.top = box[1] + "px";
    node.style.width = box[2] + "px";
    node.style.height = box[3] + "px";
  }

  // a mark chosen shows its handles and its button; drawn once the event is over
  function choose(xref) {
    if (chosen === xref) return;
    chosen = xref;
    setTimeout(draw, 0);
  }

  function sync() {
    const doc = Editor.state.doc;
    const revision = doc ? doc.revision : null;
    draw();
    if (revision !== marksRev) read();
  }

  // ---- the gestures on a mark ---------------------------------------------------------------

  function startDrag(ev, node, kind, handle) {
    if (ev.button !== 0 || sending) return;
    ev.preventDefault();
    ev.stopPropagation();
    const m = node.cavMark;
    if (chosen !== m.xref) {
      chosen = m.xref;
      draw();
      node = layer.querySelector('.cav-mark[data-xref="' + m.xref + '"]');
    }
    if (!node) return;
    node.focus({ preventScroll: true });
    if (!m.editable) { sayFixed(ev); return; }
    const start = layerPoint(ev);
    const box = [node.offsetLeft, node.offsetTop, node.offsetWidth, node.offsetHeight];
    gesture = { kind, handle, m, node, start, box, now: box.slice(), moved: false };
    for (const extra of layer.querySelectorAll(".cav-delete")) extra.hidden = true;
  }

  // a drag tried on a mark that does not move: one message, once the pointer has really moved
  function sayFixed(ev) {
    const x = ev.clientX, y = ev.clientY;
    const watch = (e) => {
      if (Math.abs(e.clientX - x) + Math.abs(e.clientY - y) < MIN_DRAG) return;
      stop();
      Editor.notify("info", FIXED);
    };
    const stop = () => {
      window.removeEventListener("mousemove", watch);
      window.removeEventListener("mouseup", stop);
    };
    window.addEventListener("mousemove", watch);
    window.addEventListener("mouseup", stop);
  }

  function pressMark(ev, node) {
    if (ev.target.classList.contains("cav-handle")) return;
    startDrag(ev, node, "move");
  }

  function pressHandle(ev, node, handle) {
    startDrag(ev, node, "resize", handle);
  }

  function dragTo(ev) {
    const g = gesture;
    const [x, y] = layerPoint(ev);
    const dx = x - g.start[0], dy = y - g.start[1];
    if (Math.abs(dx) + Math.abs(dy) >= MIN_DRAG / 2) g.moved = true;
    let [l, t, w, h] = g.box;
    if (g.kind === "move") {
      g.now = clampBox(g.m.page, [l + dx, t + dy, w, h]);
    } else {
      let x0 = l, y0 = t, x1 = l + w, y1 = t + h;
      if (g.handle[1] === "w") x0 += dx; else x1 += dx;
      if (g.handle[0] === "n") y0 += dy; else y1 += dy;
      const [sl, st, sw, sh] = slotBox(g.m.page);
      x0 = Math.max(sl, Math.min(x0, sl + sw)); x1 = Math.max(sl, Math.min(x1, sl + sw));
      y0 = Math.max(st, Math.min(y0, st + sh)); y1 = Math.max(st, Math.min(y1, st + sh));
      g.now = [Math.min(x0, x1), Math.min(y0, y1), Math.abs(x1 - x0), Math.abs(y1 - y0)];
    }
    place(g.node, g.now);
  }

  async function dropMark() {
    const g = gesture;
    gesture = null;
    if (!g.moved || g.now[2] < 2 || g.now[3] < 2) { draw(); return; }
    const rect = toPage(g.m.page, g.now);
    await send("/api/structure/marks/change", { page: g.m.page, xref: g.m.xref, rect,
      gesture: g.kind, revision: marksRev },
    g.kind === "move" ? "Zone à masquer déplacée." : "Zone à masquer redimensionnée.");
  }

  async function remove(m) {
    if (sending) return;
    chosen = null;
    await send("/api/structure/marks/delete", { page: m.page, xref: m.xref, revision: marksRev },
      "Zone à masquer supprimée.");
  }

  // 57 point 8: every gesture on a mark goes through here and, done, says so in one short message
  async function send(path, json, done) {
    if (sending) return false;
    sending = true;
    try {
      await call(path, json);
      Editor.notify("success", done);
      return true;
    } catch (e) {
      return false;
    } finally {
      sending = false;
      await Editor.refresh();
      sync();
    }
  }

  // ---- the tool « Zone à masquer » ----------------------------------------------------------

  function slotUnder(ev) {
    for (const node of document.elementsFromPoint(ev.clientX, ev.clientY)) {
      if (node.classList && node.classList.contains("page-slot") && viewer.contains(node)) return node;
    }
    return null;
  }

  function onViewerDown(ev) {
    if (!pill || ev.button !== 0 || sending) return;
    if (ev.target.closest && ev.target.closest(".cav-mark, .cav-delete")) return;  // a mark: its own gestures
    const slot = slotUnder(ev);
    if (!slot) return;
    ev.preventDefault();
    ev.stopPropagation();
    const n = Number(slot.dataset.page);
    const start = layerPoint(ev);
    const rubber = el("div", null, "cav-rubber");
    layer.appendChild(rubber);
    gesture = { kind: "draw", page: n, start, now: [start[0], start[1], 0, 0], rubber };
    place(rubber, gesture.now);
  }

  function drawTo(ev) {
    const g = gesture;
    const [x, y] = layerPoint(ev);
    const [sl, st, sw, sh] = slotBox(g.page);
    const cx = Math.max(sl, Math.min(x, sl + sw)), cy = Math.max(st, Math.min(y, st + sh));
    g.now = [Math.min(g.start[0], cx), Math.min(g.start[1], cy), Math.abs(cx - g.start[0]), Math.abs(cy - g.start[1])];
    place(g.rubber, g.now);
  }

  function cancelDraw() {
    if (!gesture || gesture.kind !== "draw") return false;
    gesture.rubber.remove();
    gesture = null;
    return true;
  }

  async function dropDraw() {
    const g = gesture;
    gesture = null;
    g.rubber.remove();
    if (g.now[2] < MIN_DRAG || g.now[3] < MIN_DRAG) return;
    swallowClick();
    const rect = toPage(g.page, g.now);
    await send("/api/structure/marks/add", { marks: [{ page: g.page, rects: [rect] }], gesture: "draw",
      revision: Editor.state.doc.revision }, "Zone à masquer posée\u00a0: « Appliquer » la caviardera.");
  }

  // the click that ends a drag never reaches the page (Editor.onPageClick of another module).
  // 57 point 8: that click comes in the same task as the mouseup, or not at all (released over
  // another element): the guard ends with the task, never eating the next click of the user
  // (« Supprimer la zone » pressed just after a move was lost)
  function swallowClick() {
    const stop = (e) => { e.stopPropagation(); e.preventDefault(); };
    window.addEventListener("click", stop, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", stop, { capture: true }), 0);
  }

  viewer.addEventListener("mousedown", onViewerDown, true);
  window.addEventListener("mousemove", (ev) => {
    if (!gesture) return;
    if (gesture.kind === "draw") drawTo(ev); else dragTo(ev);
  });
  window.addEventListener("mouseup", (ev) => {
    if (!gesture || ev.button !== 0) return;
    // a gesture given up by the finger bridge (a second finger came, step 72): it ends with no
    // effect, nothing written nor said, the mark shown as before; no click follows to swallow
    if (ev.noTap) {
      if (gesture.kind === "draw") cancelDraw();
      else { gesture = null; draw(); }
      return;
    }
    if (gesture.kind === "draw") dropDraw(); else { if (gesture.moved) swallowClick(); dropMark(); }
  });
  // Échap: the rectangle being drawn first, then the tool (the pill is made with escape false)
  document.addEventListener("keydown", (ev) => {
    if (ev.key !== "Escape" || !pill || document.querySelector("dialog[open]")) return;
    ev.preventDefault();
    if (cancelDraw()) return;
    Editor.quitTool();
  }, true);

  function stopTool() {
    cancelDraw();
    pill = null;
    viewer.classList.remove("cav-drawing");
    draw();
  }

  function startTool() {
    if (!Editor.state.doc) return;
    if (pill) return;
    const shown = Editor.showToolPill({
      name: "Zone à masquer", icon: "redact", escape: false,
      hint: "Tracez un rectangle sur la page\u00a0: il devient une zone à masquer, appliquée seulement par « Appliquer ».",
      onQuit: stopTool,
    });
    pill = shown || true;
    viewer.classList.add("cav-drawing");
    draw();
  }

  // ---- « Chercher et masquer » --------------------------------------------------------------

  let view = null;
  let listed = false;      // the view open shows a list found

  // 57 point 9: a gesture of the base that ends the view (Ctrl+Z, Ctrl+Y, another page, another
  // tool) asks mayLeave() first; it may go, but a list found never vanishes without a word: once
  // the view has really ended, a message says its results no longer hold
  function leavingFind() {
    const v = view;
    if (v && listed) {
      setTimeout(() => {
        if (view === v) return;  // still open (a question kept it): nothing to say
        Editor.notify("info", "« Chercher et masquer » s'est fermé\u00a0: ses résultats ne valent plus, relancez la recherche.");
      }, 0);
    }
    return true;
  }

  // 57/B05: a click on a task of the rail ends the view without asking it (no askOnTask): it says
  // so the same way, once the view has really ended
  const rail = document.getElementById("rail");
  if (rail) rail.addEventListener("click", (e) => {
    if (view && e.target.closest && e.target.closest("button")) leavingFind();
  }, true);

  function openFind() {
    if (!Editor.state.doc) return;
    if (view) return;
    listed = false;
    const opened = Editor.showPanelView({
      task: "structure", title: "Chercher et masquer", back: "Structure",
      hint: "Trouve les données à masquer et pose une zone sur chacune\u00a0; rien n'est appliqué avant « Appliquer ».",
      onBack: () => { view = null; listed = false; },
      mayLeave: leavingFind,
      render: renderFind,
    });
    if (opened) view = opened;
  }

  function renderFind(body, footer) {
    body.classList.add("cav-find");
    const form = el("form");
    form.noValidate = true;
    const set = el("fieldset");
    set.append(el("legend", "Motifs"));
    const boxes = {};
    for (const [key, label] of KINDS) {
      const row = el("label");
      const box = el("input");
      box.type = "checkbox";
      box.id = "cav-kind-" + key;
      box.checked = true;
      boxes[key] = box;
      row.append(box, el("span", label));
      set.append(row);
    }
    const free = el("label", null, "cav-free");
    const input = el("input", null, "in");
    input.type = "text";
    input.id = "cav-free-text";
    input.autocomplete = "off";
    input.maxLength = 200;
    free.append(el("span", "Mot ou expression"), input);
    const go = el("button", "Chercher", "btn sm");
    go.type = "submit";
    form.append(set, free, go);
    const results = el("div", null, "cav-results");
    results.setAttribute("aria-live", "polite");
    body.append(form, results);
    const markButton = el("button", "Marquer la sélection", "btn sm");
    markButton.type = "button";
    markButton.disabled = true;
    footer.append(markButton);
    let found = null;
    const checks = [];

    function countChecked() {
      const n = checks.filter((c) => c.checked).length;
      markButton.disabled = !n;
      return n;
    }

    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      if (go.disabled) return;
      const kinds = KINDS.map(([k]) => k).filter((k) => boxes[k].checked);
      go.disabled = true;
      let answer = null;
      try {
        // a reading: own, so no input in progress is asked as before a change of the document
        answer = await call("/api/structure/find", { kinds, text: input.value }, { own: true });
      } catch (e) {
        answer = null;
      } finally {
        go.disabled = false;
      }
      if (!answer) return;
      found = answer;
      listed = true;
      showResults();
    });

    function showResults() {
      results.textContent = "";
      checks.length = 0;
      const occ = found.occurrences;
      const pages = new Set(occ.map((o) => o.page));
      const summary = el("p", !occ.length ? "Aucune occurrence trouvée."
        : occ.length + (occ.length > 1 ? " occurrences trouvées" : " occurrence trouvée") +
          (pages.size > 1 ? " sur " + pages.size + " pages." : " sur 1 page."));
      summary.className = "cav-summary";
      results.append(summary);
      if (found.truncated) {
        results.append(el("p", "La liste s'arrête aux " + occ.length + " premières occurrences\u00a0: précisez la recherche."));
      }
      if (found.unread) {
        const list = found.unread_pages.map((p) => p + 1).join(", ");
        const note = el("p", (found.unread > 1 ? found.unread + " pages sans texte n'ont pas été lues (pages "
          : "1 page sans texte n'a pas été lue (page ") + list +
          ")\u00a0: un scan doit d'abord être rendu cherchable (« Reconnaissance Textuelle du document (OCR) »).");
        note.className = "cav-unread";
        results.append(note);
      }
      let page = -1, ul = null;
      occ.forEach((o, i) => {
        if (o.page !== page) {
          page = o.page;
          results.append(el("h4", "Page " + (page + 1)));
          ul = el("ul");
          results.append(ul);
        }
        const li = el("li");
        const row = el("label");
        const box = el("input");
        box.type = "checkbox";
        box.checked = true;
        box.id = "cav-occ-" + i;
        box.cavOcc = o;
        box.addEventListener("change", countChecked);
        checks.push(box);
        const text = el("span");
        const mark = el("mark", o.excerpt.match);
        text.append(document.createTextNode(o.excerpt.before), mark, document.createTextNode(o.excerpt.after),
          el("small", KIND_NAMES[o.kind] || o.kind));
        row.append(box, text);
        li.append(row);
        ul.append(li);
      });
      countChecked();
    }

    markButton.addEventListener("click", async () => {
      const picked = checks.filter((c) => c.checked).map((c) => ({ page: c.cavOcc.page, rects: c.cavOcc.rects }));
      if (!picked.length || !found || markButton.disabled) return;
      markButton.disabled = true;
      let ok = false;
      try {
        await call("/api/structure/marks/add", { marks: picked, gesture: "selection", revision: found.revision });
        ok = true;
      } catch (e) {
        ok = false;
      }
      await Editor.refresh();
      sync();
      if (!ok) { countChecked(); return; }
      Editor.notify("success", picked.length + (picked.length > 1 ? " zones à masquer posées" : " zone à masquer posée") +
        "\u00a0: relisez-les, puis appliquez-les depuis « Caviardages en attente ».");
      const v = view;
      view = null;
      if (v) v.close();
    });
  }

  // ---- wiring -------------------------------------------------------------------------------

  window.EditorCaviarder = { draw: startTool, find: openFind };
  Editor.on("change", sync);
  if (Editor.on) Editor.on("open", () => { chosen = null; if (pill) Editor.quitTool(); });
  new MutationObserver(() => {
    const off = otherTool();
    if (layer.classList.contains("cav-off") !== off) layer.classList.toggle("cav-off", off);
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ["aria-pressed", "data-formulaire", "hidden"] });
  if (window.ResizeObserver) {
    const column = $("page-column");
    const watch = new ResizeObserver(() => { if (!gesture) draw(); });
    watch.observe(viewer);
    if (column) watch.observe(column);
  }
  window.addEventListener("resize", () => { if (!gesture) draw(); });
  document.addEventListener("mousedown", (ev) => {
    if (chosen !== null && !layer.contains(ev.target)) { chosen = null; draw(); }
  });
  sync();
})();
