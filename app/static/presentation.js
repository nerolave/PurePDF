/*
 * presentation.js: the mode « Présentation » (step 81), the PDF full screen on black, to read only.
 *
 * F5, or the command « Présentation » of « Pages » (section « Document »), shows the pages of the
 * document alone on a black background over the whole window: no bar, no panel, no zoom pill. The
 * window goes full screen (toggle_full_screen of app/window.py, as F11 does) unless it already is,
 * and comes back as it was at the end. The view is #viewer itself, the class e81-on of <html> laying
 * #stage over the window: the pages are those of the editor, the changes not saved yet (a case of
 * « Texte » in progress included) are shown as they are, and nothing is reloaded nor sent.
 *
 *   Read only: while the mode is on, every key, click, drag, drop and Ctrl+wheel is stopped at the
 *   window, before the modules of the page (they listen on the document or below); the wheel and a
 *   finger still scroll. A question of the editor (a <dialog>) keeps its keys.
 *   Keys: → ↓ Pg Suiv Espace Entrée the next page (the next row of pages), ← ↑ Pg Préc Retour arrière
 *   the previous one, Début and Fin the first and the last; 1 to 4 the pages side by side (one: the
 *   page across the width, a page wider than high fitting the screen; the number is kept by the
 *   page, localStorage); Échap gives the editor back at its page, zoom and scroll of before.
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
html.e81-on #stage{position:fixed!important;inset:0!important;z-index:2147483000;background:#000;container-type:normal}
html.e81-on #viewer{padding:0!important;background:#000;scrollbar-width:none;outline:none}
html.e81-on #viewer::-webkit-scrollbar{display:none}
html.e81-on #stage > :not(#viewer):not(#stuck-banner):not(#e81-hint){display:none!important}
html.e81-on #stage.e81-idle, html.e81-on #stage.e81-idle *{cursor:none!important}
html.e81-on .tab-layer, html.e81-on #form-layer .e69-fx{display:none!important}
html.e81-host #e34-bar{display:none!important}
html.e81-host body{padding-top:0!important}
html.e81-host #e34-frames{top:0!important}
#e81-hint{position:absolute;z-index:20;left:50%;bottom:24px;transform:translateX(-50%);max-width:calc(100% - 48px);
  padding:8px 16px;border-radius:8px;background:rgba(32,32,32,.88);color:#fff;font-size:14px;line-height:1.4;
  text-align:center;pointer-events:none;opacity:1;transition:opacity .6s}
#e81-hint.e81-gone{opacity:0}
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
  stage.appendChild(hint);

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
      try { await api.toggle_full_screen(); } catch (e) { mode.toggled = false; return; }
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

  function show(r) {
    const all = rows();
    const row = all[Math.max(0, Math.min(r, all.length - 1))];
    if (!row) return;
    const top = targetOf(row);
    // the first page of the row becomes current (its number, the page given back by Échap is the
    // former one); an input in progress keeps its page, the view only scrolls
    if (!Editor.inputPending()) Editor.showAt(row.pages[0], top, null);
    else viewer.scrollTop = top;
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
    // 4 px against the rounding of the widths, which would send the last page to the next row
    const widest = Math.max(...doc.pages.map((p) => p.width));
    let zoom = (viewer.clientWidth - (count - 1) * gap - 4) / (count * widest);
    // at one page per row, a page wider than high (a slide) also fits the height of the screen
    if (count === 1) {
      for (const p of doc.pages) if (p.width > p.height) zoom = Math.min(zoom, (viewer.clientHeight - 2) / p.height);
    }
    return zoom;
  }

  let applied = null;
  function apply() {
    if (!active || !Editor.state.doc) return;
    const page = Editor.state.page;
    Editor.setZoom(zoomFor(perRow));
    applied = { w: viewer.clientWidth, h: viewer.clientHeight };
    show(rowOf(rows(), page));
  }

  // the window changes size (its full screen, the bar of the tabs hidden): the zoom follows
  let pending = 0;
  if (window.ResizeObserver) new ResizeObserver(() => {
    if (!active || !applied || (applied.w === viewer.clientWidth && applied.h === viewer.clientHeight)) return;
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(apply);
  }).observe(viewer);

  // ---- the hint and the pointer ------------------------------------------------------------

  let hintTimer = 0;
  function say(text) {
    clearTimeout(hintTimer);
    hint.textContent = text;
    hint.hidden = false;
    hint.classList.remove("e81-gone");
    hintTimer = setTimeout(() => hint.classList.add("e81-gone"), 3500);
  }

  let idleTimer = 0;
  function awake() {
    stage.classList.remove("e81-idle");
    clearTimeout(idleTimer);
    if (active) idleTimer = setTimeout(() => stage.classList.add("e81-idle"), 2500);
  }
  window.addEventListener("mousemove", () => { if (active) awake(); }, true);

  // ---- enter and leave --------------------------------------------------------------------

  function tellHost(on) {
    if (inFrame) window.parent.postMessage({ protocol: PROTOCOL, type: on ? "on" : "off" }, hostOrigin);
  }

  function enter() {
    const doc = Editor.state.doc;
    if (active || !doc || dialogOpen()) return;
    active = { zoom: Editor.state.zoom, onePage: Editor.state.onePage, top: viewer.scrollTop, left: viewer.scrollLeft, page: Editor.state.page,
               toggled: false, fullSize: null, domFull: false };
    const mode = active;
    root.classList.add("e81-on");
    tellHost(true);
    apply();
    say(HINT);
    awake();
    goFull(mode).then(() => { if (active === mode) apply(); });
  }

  function leave() {
    if (!active) return;
    const mode = active;
    active = null;
    applied = null;
    root.classList.remove("e81-on");
    stage.classList.remove("e81-idle");
    clearTimeout(hintTimer);
    clearTimeout(idleTimer);
    hint.hidden = true;
    tellHost(false);
    backFromFull(mode);
    const doc = Editor.state.doc;
    if (!doc) return;
    Editor.setZoom(mode.zoom, mode.onePage);
    if (!Editor.inputPending() && mode.page < doc.page_count) Editor.showAt(mode.page, mode.top, mode.left);
    else {
      viewer.scrollTop = mode.top;
      viewer.scrollLeft = mode.left;
    }
  }

  function setPerRow(n) {
    perRow = n;
    try { localStorage.setItem(KEY_PER_ROW, String(n)); } catch (e) { /* kept for this page only */ }
    apply();
    say(n === 1 ? "Une page en largeur" : n + " pages côte à côte");
  }

  // the document closed or replaced under the mode (Ctrl+W of a tab): the mode ends
  Editor.on("open", () => { if (active) leave(); });
  Editor.on("change", () => { if (active && !Editor.state.doc) leave(); });

  // ---- the keys ---------------------------------------------------------------------------

  const NEXT = new Set(["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"]);
  const PREVIOUS = new Set(["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]);

  window.addEventListener("keydown", (e) => {
    if (!active) {
      if (e.key !== "F5" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || !Editor.state.doc || dialogOpen()) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (!e.repeat) enter();
      return;
    }
    if (dialogOpen() || e.key === "F11") return;   // a question keeps its keys; F11 stays the full screen
    e.preventDefault();
    e.stopImmediatePropagation();
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.key === "Escape") leave();
    else if (e.shiftKey && e.key === " ") step(-1);
    else if (e.shiftKey) return;
    else if (NEXT.has(e.key)) step(1);
    else if (PREVIOUS.has(e.key)) step(-1);
    else if (e.key === "Home") show(0);
    else if (e.key === "End") show(rows().length - 1);
    else if (/^[1-4]$/.test(e.key) && !e.repeat) setPerRow(Number(e.key));
  }, true);

  for (const type of ["keyup", "keypress", "beforeinput", "paste", "cut"]) {
    window.addEventListener(type, (e) => {
      if (!active || dialogOpen()) return;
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
      e.preventDefault();
      e.stopImmediatePropagation();
      if (type === "pointerdown") awake();
    }, true);
  }
  window.addEventListener("wheel", (e) => {
    if (!active || !e.ctrlKey) return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, { capture: true, passive: false });
  // two fingers would pinch the zoom (finition.js): one finger still scrolls
  window.addEventListener("touchmove", (e) => {
    if (!active || e.touches.length < 2) return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, { capture: true, passive: false });

  // ---- the command of « Pages » ------------------------------------------------------------

  const command = Editor.registerTool({
    id: "presentation", label: "Présentation", group: "Pages", task: "pages", section: "Document",
    icon: "present", hint: "Plein écran sur fond noir, en lecture seule (F5)",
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
  Editor.presentation = { enter, leave, active: () => !!active, perRow: () => perRow };
})();
