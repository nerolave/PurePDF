/*
 * recherche.js: the bar « Rechercher dans le document » (step 49), opened by Ctrl+F.
 *
 * Ctrl+F opens the bar #find-bar at the top right of the page area, the caret in its field, the
 * text selected on the page put in it (the words of the layer of selection.js, else the text of
 * the selection of the page). Ctrl+F replaces the search of the browser and of WebView2
 * (preventDefault), except where a control keeps its keys: an event whose default is already
 * prevented, a composition, a dialog open, a text area or a content editable element (the cases
 * of « Texte », the editor of rich text). Échap in the bar closes it and gives the focus back to
 * where it was; its default is prevented, so the pill of a tool does not leave (core.js).
 *
 * The search: GET /api/recherche (app/engine/recherche.py), in slices the server cuts by time;
 * the page asks the next slice until the last, each a call in the background (step 31). A new
 * search (a letter typed, « Respecter la casse », the document changed) drops the one before:
 * its replies are ignored and the server abandons it. Each occurrence is highlighted on its page
 * in a .find-layer of the slot (pointer-events none, the page in points scaled by the zoom, as
 * the .sel-layer of selection.js), the current one in another colour; Entrée and Maj+Entrée go
 * to the next and the previous, looping, the page scrolled by Editor.showAt to show it. The
 * counter #find-count says « 3 sur 17 » or « Aucun résultat »; #find-note tells the pages
 * without any text, which are not searched (no OCR is started). Nothing is written in the PDF.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const column = $("page-column");
  const DEBOUNCE_MS = 150;

  const style = document.createElement("style");
  style.textContent = [
    "#find-bar{top:12px;right:12px;left:auto;transform:none;gap:6px;padding:5px 6px 5px 12px;border-radius:var(--r-lg);z-index:7;flex-wrap:wrap;max-width:calc(100% - 24px)}",
    "#find-bar[hidden]{display:none}",
    "#find-bar.find-low{top:auto}",
    "#find-input{width:220px;height:30px;padding:0 9px;border:0;border-radius:var(--r);background:var(--chrome-2);color:var(--text);box-shadow:inset 0 0 0 1px var(--line-strong);font-size:13px}",
    "#find-input:focus{outline:0;box-shadow:inset 0 0 0 2px var(--accent)}",
    "#find-bar label{display:inline-flex;align-items:center;gap:5px;color:var(--muted);font-size:12.5px;white-space:nowrap}",
    "#find-bar input[type=checkbox]{accent-color:var(--accent)}",
    "#find-count{min-width:84px;color:var(--text);font-size:12.5px;white-space:nowrap}",
    "#find-note{flex-basis:100%;color:var(--warn);font-size:12px;padding:0 4px 2px 0}",
    "#find-note:empty{display:none}",
    ".find-layer{grid-area:1/1;width:100%;height:100%;position:relative;z-index:1;overflow:hidden;pointer-events:none;mix-blend-mode:multiply}",
    ".find-inner{position:absolute;left:0;top:0;transform-origin:0 0}",
    ".find-hit{position:absolute;background:var(--doc-sel);border-radius:1px}",
    ".find-hit.find-cur{background:var(--doc-accent)}",
  ].join("\n");
  document.head.appendChild(style);

  function el(tag, props) {
    const n = document.createElement(tag);
    Object.assign(n, props || {});
    return n;
  }

  // ---- the bar --------------------------------------------------------------------------------

  const bar = el("div", { id: "find-bar", className: "float ctx", hidden: true });
  bar.setAttribute("role", "search");
  bar.setAttribute("aria-label", "Rechercher dans le document");
  const input = el("input", { id: "find-input", type: "text", autocomplete: "off", spellcheck: false });
  input.setAttribute("aria-label", "Texte à rechercher");
  input.placeholder = "Rechercher";
  const caseBox = el("input", { id: "find-case", type: "checkbox" });
  const caseLabel = el("label");
  caseLabel.append(caseBox, document.createTextNode("Respecter la casse"));
  const count = el("span", { id: "find-count" });
  count.setAttribute("role", "status");
  count.setAttribute("aria-live", "polite");
  const prevBtn = el("button", { type: "button", id: "find-prev", className: "btn sm ghost", textContent: "Précédent" });
  prevBtn.title = "Occurrence précédente (Maj+Entrée)";
  const nextBtn = el("button", { type: "button", id: "find-next", className: "btn sm ghost", textContent: "Suivant" });
  nextBtn.title = "Occurrence suivante (Entrée)";
  const closeBtn = el("button", { type: "button", id: "find-close", className: "btn sm ghost", textContent: "Fermer" });
  closeBtn.title = "Fermer la recherche (Échap)";
  const note = el("div", { id: "find-note" });
  bar.append(input, caseLabel, count, prevBtn, nextBtn, closeBtn, note);
  $("stage").appendChild(bar);

  let back = null;      // the element that had the focus before the bar opened

  // The text selected on the page: the words of the text layer of selection.js the range covers
  // (sliced at its ends), else the text of the selection, on one line.
  function selectedText() {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return "";
    const range = sel.getRangeAt(0);
    const words = [];
    for (const span of viewer.querySelectorAll(".sel-layer .sel-w")) {
      if (!range.intersectsNode(span)) continue;
      const node = span.firstChild;
      const text = span.textContent;
      const from = range.startContainer === node ? range.startOffset : 0;
      const to = range.endContainer === node ? range.endOffset : text.length;
      if (text.slice(from, to)) words.push(text.slice(from, to));
    }
    const text = (words.length ? words.join(" ") : sel.toString()).replace(/\s+/g, " ").trim();
    return text.length <= 200 ? text : "";
  }

  function openBar() {
    const at = document.activeElement;
    if (!bar.contains(at)) back = at;
    const picked = selectedText();
    bar.hidden = false;
    if (picked && picked !== input.value) {
      input.value = picked;
      restart();
    } else if (!searched && input.value) {
      restart();   // closed, the bar keeps its text, not its results
    }
    placeBar(bar.classList.contains("find-low"));
    input.focus();
    input.select();
    place();
  }

  function closeBar() {
    bar.hidden = true;
    placeBar(false);   // opened again, the bar is back at the top
    stop();
    hits = [];
    textless = [];
    cur = -1;
    searched = null;
    clearLayers();
    const to = back;
    back = null;
    if (to && to.isConnected && to !== document.body && typeof to.focus === "function") to.focus();
    else { viewer.tabIndex = -1; viewer.focus({ preventScroll: true }); }
  }

  // Ctrl+F and Ctrl+K stay with a control that keeps its keys (point 9).
  function keepsKeys(e) {
    if (e.defaultPrevented || e.isComposing) return true;
    if (document.querySelector("dialog[open]")) return true;
    const t = e.target;
    return !!(t && t.tagName && (t.tagName === "TEXTAREA" || t.isContentEditable));
  }

  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "f") return;
    if (keepsKeys(e)) return;
    e.preventDefault();
    openBar();
  });

  // 57 point 25: the field of the bar holds no text of the document to zoom on, so the keys of
  // the zoom (Ctrl and plus, minus, 0, as core.js reads them) do what their button of the header
  // does, the caret staying in the bar; a button disabled (no step left) does nothing
  function zoomButtonOf(e) {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return null;
    const key = e.key.toLowerCase();
    if (key === "+" || key === "=" || e.code === "NumpadAdd") return "btn-zoom-in";
    if (key === "-" || e.code === "NumpadSubtract") return "btn-zoom-out";
    if (key === "0" && !e.shiftKey) return "btn-zoom-reset";
    return null;
  }

  input.addEventListener("keydown", (e) => {
    const zoomButton = zoomButtonOf(e);
    if (zoomButton) {
      e.preventDefault();
      const b = $(zoomButton);
      if (b && !b.disabled) b.click();
      return;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      closeBar();
    } else if (e.key === "Enter" && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      if (timer) { clearTimeout(timer); timer = 0; restart(); }
      step(e.shiftKey ? -1 : 1);
    }
  });
  bar.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && e.target !== input) { e.preventDefault(); e.stopPropagation(); closeBar(); }
  });
  let timer = 0;
  input.addEventListener("input", () => {
    stop();   // the search of the text before goes no further
    clearTimeout(timer);
    timer = setTimeout(() => { timer = 0; restart(); }, DEBOUNCE_MS);
  });
  caseBox.addEventListener("change", () => restart());
  prevBtn.addEventListener("click", () => step(-1));
  nextBtn.addEventListener("click", () => step(1));
  closeBtn.addEventListener("click", closeBar);

  // ---- the search -----------------------------------------------------------------------------

  let seq = 0;          // number of the search of the page; a reply of another is ignored
  let hits = [];        // [{page, rects}] in the order of the document
  let textless = [];
  let cur = -1;
  let running = false;
  let searched = null;  // {q, case, revision} of the search shown

  function stop() {
    seq++;
    running = false;
  }

  function restart(keepPage) {
    stop();
    const q = input.value.replace(/\s+/g, " ").trim();
    const doc = Editor.state.doc;
    const wanted = keepPage !== undefined ? keepPage : null;
    hits = [];
    textless = [];
    cur = -1;
    searched = doc && q ? { q, case: caseBox.checked, revision: doc.revision } : null;
    if (!searched) { show(); return; }
    running = true;
    show();
    run(seq, searched, 0, null, wanted);
  }

  async function run(mine, s, start, id, wanted) {
    let path = "/api/recherche?q=" + encodeURIComponent(s.q) + "&case=" + (s.case ? "true" : "false") +
      "&rev=" + s.revision + "&start=" + start;
    if (id !== null) path += "&search=" + id;
    let reply;
    try {
      reply = await Editor.api(path, { quiet: true, background: true });
    } catch (e) {
      if (mine !== seq) return;
      running = false;
      // the document changed meanwhile: the change listener starts the search again
      if (e && e.code === "stale_revision") return;
      show(true);
      return;
    }
    if (mine !== seq || reply.abandoned) return;
    const had = hits.length;
    hits.push(...reply.hits);
    textless.push(...reply.textless);
    if (cur < 0 && hits.length) {
      // the first occurrence at the page kept (a change of the document), else the first one
      const at = wanted === null ? 0 : hits.findIndex((h) => h.page >= wanted);
      // after a change of the document the view stays where it is, unless the bar hides it (B12)
      if (at >= 0) { cur = at; show(); reveal(wanted !== null); }
      else if (reply.next === null) { cur = 0; show(); reveal(true); }
    }
    if (reply.next === null) running = false;
    if (hits.length !== had || !running) show();
    if (reply.next !== null) run(mine, s, reply.next, reply.search, wanted);
  }

  function step(dir) {
    if (!hits.length) return;
    cur = cur < 0 ? 0 : (cur + dir + hits.length) % hits.length;
    show();
    reveal();
  }

  function show(failed) {
    if (!searched) count.textContent = "";
    else if (failed) count.textContent = "La recherche a échoué.";
    else if (!hits.length) count.textContent = running ? "Recherche…" : "Aucun résultat";
    // occurrences found before the page searched from, none current yet: never « 0 sur N »
    else if (cur < 0) count.textContent = running ? "Recherche…" : "1 sur " + hits.length;
    else count.textContent = (cur + 1) + " sur " + hits.length + (running ? "…" : "");
    const n = textless.length;
    note.textContent = !searched || running || !n ? "" : (n === 1
      ? "1 page sans texte n'est pas cherchée."
      : n + " pages sans texte ne sont pas cherchées.") + " La reconnaissance du texte les rend cherchables.";
    prevBtn.disabled = nextBtn.disabled = hits.length === 0;
    place();
  }

  // The bar at the top right of the page area (its default), or low, when it would cover an
  // occurrence no scroll can bring out (B10): then above every floating thing of the bottom it
  // would meet, the zoom pill and the bubble of the last message, measured now (B11). The column
  // of the pages never moves. At the top, the bar goes under the pill of the tool in use when it
  // would cover it, so that « Quitter » stays visible and reachable (64/B26).
  function placeBar(low) {
    bar.classList.toggle("find-low", low);
    bar.style.bottom = "";
    bar.style.top = "";
    if (!low) {
      const pill = $("tool-pill");
      if (bar.hidden || !pill || pill.hidden || !pill.getClientRects().length) return;
      const br = bar.getBoundingClientRect(), pr = pill.getBoundingClientRect();
      if (pr.right <= br.left || pr.left >= br.right || pr.bottom <= br.top || pr.top >= br.bottom) return;
      bar.style.top = (pill.offsetTop + pill.offsetHeight + 8) + "px";
      return;
    }
    const stage = $("stage");
    if (!stage) return;
    const sb = stage.getBoundingClientRect().bottom;
    const br = bar.getBoundingClientRect();
    let gap = 12;
    for (const f of [$("zoom-pill"), ...document.querySelectorAll("#toast-slot .toast")]) {
      if (!f || f.hidden || !f.getClientRects().length) continue;
      const fr = f.getBoundingClientRect();
      if (!fr.height || fr.right <= br.left || fr.left >= br.right) continue;
      gap = Math.max(gap, sb - fr.top + 8);
    }
    bar.style.bottom = gap + "px";
  }

  // The current occurrence brought into view, when it is not wholly in it already, and never
  // under the bar. Quiet (a search made again, the zoom, a bubble come or gone): the bar alone is
  // placed again; the view, the current page, the selection and the focus never change.
  function reveal(quiet) {
    const h = hits[cur];
    const slot = h && column.querySelector('.page-slot[data-page="' + h.page + '"]');
    if (!slot) return;
    const z = Editor.state.zoom;
    const vr = viewer.getBoundingClientRect();
    const sr = slot.getBoundingClientRect();
    const x0 = Math.min(...h.rects.map((r) => r[0])), y0 = Math.min(...h.rects.map((r) => r[1]));
    const x1 = Math.max(...h.rects.map((r) => r[2])), y1 = Math.max(...h.rects.map((r) => r[3]));
    // place of the occurrence in the scrolled content of #viewer
    const top = sr.top - vr.top + viewer.scrollTop + y0 * z, bottom = sr.top - vr.top + viewer.scrollTop + y1 * z;
    const left = sr.left - vr.left + viewer.scrollLeft + x0 * z, right = sr.left - vr.left + viewer.scrollLeft + x1 * z;
    const pad = parseFloat(getComputedStyle(viewer).paddingTop) || 0;
    // quiet, an occurrence out of the view is not brought to it: the bar only goes back to the top
    if (quiet && (bottom <= viewer.scrollTop || top >= viewer.scrollTop + viewer.clientHeight ||
        right <= viewer.scrollLeft || left >= viewer.scrollLeft + viewer.clientWidth)) {
      placeBar(false);
      return;
    }
    // The part of the view the bar leaves free, the bar at the top or low, measured now (it wraps
    // on two lines or more in a narrow window, its note shown or not).
    const free = (low) => {
      placeBar(low);
      const br = bar.getBoundingClientRect();
      let a = pad, b = viewer.clientHeight;
      if (!low && br.bottom > vr.top) a = Math.max(a, br.bottom - vr.top + 6);
      if (low && br.top < vr.top + b) b = Math.min(b, br.top - vr.top - 6);
      return [a, b];
    };
    // quiet, nothing scrolls and no page becomes current (B14): the bar stays at the top unless
    // the occurrence, where it is now, comes out from under it only with the bar low
    if (quiet) {
      if (bar.hidden) return;
      const fits = ([a, b]) => top >= viewer.scrollTop + a - 0.5 && bottom <= viewer.scrollTop + b + 0.5;
      if (!fits(free(false)) && !fits(free(true))) placeBar(false);
      return;
    }
    // the scroll that shows the occurrence in [a, b], kept when it is there already, centred
    // otherwise, within the range #viewer can scroll; ok when the occurrence is then wholly free
    const most = Math.max(0, viewer.scrollHeight - viewer.clientHeight);
    const plan = ([a, b]) => {
      const now = viewer.scrollTop;
      const inY = top >= now + a && bottom <= now + b;
      const to = inY ? now : Math.min(most, Math.max(0, (top + bottom) / 2 - (a + b) / 2));
      return { inY, to, ok: top >= to + a - 0.5 && bottom <= to + b + 0.5 };
    };
    // the bar stays at the top unless no scroll brings the occurrence out from under it there
    // (the header of the first page at scrollTop 0): then it goes low, and back up when it can
    let p = plan(bar.hidden ? [pad, viewer.clientHeight] : free(false));
    if (!bar.hidden && !p.ok) {
      const q = plan(free(true));
      if (q.ok) p = q;
      else placeBar(false);
    }
    const inX = left >= viewer.scrollLeft && right <= viewer.scrollLeft + viewer.clientWidth;
    if (p.inY && inX && h.page === Editor.state.page) return;
    const toTop = p.to;
    const toLeft = inX ? null : Math.max(0, (left + right) / 2 - viewer.clientWidth / 2);
    if (typeof Editor.showAt === "function") Editor.showAt(h.page, toTop, toLeft);
    else { viewer.scrollTop = toTop; if (toLeft !== null) viewer.scrollLeft = toLeft; }
  }

  // ---- the highlights -------------------------------------------------------------------------

  function clearLayers() {
    for (const layer of column.querySelectorAll(".find-layer")) layer.remove();
  }

  function place() {
    const doc = Editor.state.doc;
    if (bar.hidden || !doc || !searched || searched.revision !== doc.revision) { clearLayers(); return; }
    const byPage = new Map();
    hits.forEach((h, i) => {
      if (!byPage.has(h.page)) byPage.set(h.page, []);
      byPage.get(h.page).push(i);
    });
    const z = String(Editor.state.zoom);
    for (const slot of column.querySelectorAll(".page-slot[data-page]")) {
      const n = Number(slot.dataset.page);
      let layer = slot.querySelector(":scope > .find-layer");
      const list = byPage.get(n);
      const info = doc.pages[n];
      if (!list || !info) { if (layer) layer.remove(); continue; }
      const key = seq + ":" + list.length + ":" + (list.includes(cur) ? cur : -1) + ":" + info.width + "x" + info.height;
      if (!layer || layer.dataset.key !== key) {
        if (layer) layer.remove();
        layer = el("div", { className: "find-layer" });
        layer.dataset.key = key;
        layer.dataset.page = String(n);
        layer.setAttribute("aria-hidden", "true");
        const inner = el("div", { className: "find-inner" });
        inner.style.width = info.width + "px";
        inner.style.height = info.height + "px";
        for (const i of list) {
          for (const r of hits[i].rects) {
            const box = el("div", { className: i === cur ? "find-hit find-cur" : "find-hit" });
            box.dataset.hit = String(i);
            box.style.cssText = "left:" + r[0] + "px;top:" + r[1] + "px;width:" + (r[2] - r[0]) + "px;height:" + (r[3] - r[1]) + "px";
            inner.appendChild(box);
          }
        }
        layer.appendChild(inner);
        slot.insertBefore(layer, slot.firstChild);
      }
      const inner = layer.firstChild;
      if (inner.dataset.zoom !== z) {
        inner.style.transform = "scale(" + z + ")";
        inner.dataset.zoom = z;
      }
    }
  }

  let frame = 0;
  function placeSoon() {
    if (frame) return;
    frame = requestAnimationFrame(() => { frame = 0; place(); });
  }

  Editor.on("change", (state) => {
    const doc = state.doc;
    if (!doc) {
      if (searched || hits.length) { stop(); hits = []; textless = []; cur = -1; searched = null; show(); }
      return;
    }
    // an operation changed the document: the search is made again on it, from the page shown
    if (!bar.hidden && searched && searched.revision !== doc.revision) {
      const h = hits[cur];
      restart(h ? h.page : state.page);
      return;
    }
    if (state.zoom !== zoomSeen) { zoomSeen = state.zoom; refitSoon(); }
    placeSoon();
  });
  window.addEventListener("resize", placeSoon);
  new MutationObserver(placeSoon).observe(column, { childList: true, subtree: true });

  // The bar placed again, without stealing the focus, when what it must not cover moves: the zoom
  // (the occurrence moves) and the bubble of a message come or gone (B11, B12).
  let zoomSeen = Editor.state.zoom;
  let refitFrame = 0;
  function refitSoon() {
    if (refitFrame) return;
    refitFrame = requestAnimationFrame(() => {
      refitFrame = 0;
      if (!bar.hidden && hits[cur]) reveal(true);
    });
  }
  const toastSlot = $("toast-slot");
  if (toastSlot) new MutationObserver(refitSoon).observe(toastSlot, { childList: true });
  // the room of the page area changed (the panel opened or closed, the window resized): the bar
  // gone low comes back to the top as soon as it no longer covers the occurrence there (B13)
  new ResizeObserver(refitSoon).observe(viewer);
  // the pill of a tool shown, hidden or changed while the bar is at the top: the bar placed again.
  // Each new tool puts a new pill element in the place of the previous one (core.js
  // showToolPill): the pill watched is the one in place, taken again at each change of its parent
  // (65/B30, the tool chosen with the bar already open)
  const replaceTop = () => { if (!bar.hidden && !bar.classList.contains("find-low")) placeBar(false); };
  const pillChanged = new MutationObserver(replaceTop), pillSized = new ResizeObserver(replaceTop);
  let watched = null;
  const watchPill = () => {
    const toolPill = $("tool-pill");
    if (toolPill && toolPill !== watched) {
      watched = toolPill;
      pillChanged.disconnect();
      pillSized.disconnect();
      pillChanged.observe(toolPill, { attributes: true, childList: true, subtree: true });
      pillSized.observe(toolPill);
    }
    replaceTop();
  };
  watchPill();
  if (watched && watched.parentNode) new MutationObserver(watchPill).observe(watched.parentNode, { childList: true });
  window.addEventListener("resize", replaceTop);
})();
