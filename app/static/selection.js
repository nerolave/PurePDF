/*
 * selection.js: the tool « Sélectionner » (step 33), active whenever no other tool is.
 *
 * The button #btn-select of the bar (index.html) is pressed (aria-pressed="true") while the tool
 * is active: a document is open and no other tool is in use. Another tool is in use while the
 * pill of a tool is shown (#tool-pill), while a command of a task is pressed
 * (.toolbar [aria-pressed="true"], the rule of formulaire.js) or while « Préparer » of the task
 * Formulaire is chosen (#app-frame[data-formulaire="preparer"]). A click on the button makes
 * the tool in use leave (Editor.quitTool, « Remplir » for « Préparer »).
 *
 * The text layer: in each .page-slot whose page image has loaded, a .sel-layer (a grid item
 * of the slot, positioned, under the layers of the other modules) holds one transparent span
 * per word of GET /api/selection/page/<n>, placed in points on the displayed page and scaled
 * by the zoom. It is asked after the image of its page, never before it (point 12). The
 * layer takes the mouse only on its words, and only while the tool is active. A plain click on
 * a word is given to the page image at the same point: a click on a text of « Texte » opens
 * its case as in step 19 (point 3), but a drag over it selects its words and moves nothing
 * (decision of the human, 2026-11-25, B08): its move stays with the tool « Texte ».
 *
 * Copy: Ctrl+C and « Copier » build the text from the words of the engine (a space between
 * words, a new line between lines, an empty line between pages); a selection over cells of a
 * table (GET /api/selection/tables/<n>) also gives a table: tabs and new lines in text/plain,
 * a <table> in text/html. Ctrl+A selects the words of the page shown.
 *
 * The menu of the right click (#sel-menu, role menu): « Copier » on a selection, « Copier le
 * tableau » and « Enregistrer le tableau en CSV… » in a table (the whole table, when it goes on
 * over several pages, and then « Copier le tableau de cette page »: step 74, tableaux.js, which
 * draws the icon of each table by Editor.selection, at the end of this file), « Copier l'image » and
 * « Enregistrer l'image sous… » on an image (the image drawn on top first, the next one under
 * it by a new right click at the same place), and always « Copier tout le texte du document ».
 * Arrows, Home, End and Entrée walk it; Échap, a click elsewhere or a scroll closes it.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const frame = $("app-frame");
  const button = $("btn-select");
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  const BUSY = '.toolbar [aria-pressed="true"]';
  const TABLES_IDLE_MS = 300;
  const hooks = {};   // of tableaux.js (step 74): draw(), idle(), read(), reset(), closed(), parts()...

  // ---- the tool -----------------------------------------------------------------------------

  let active = false;

  function busy() {
    const pill = $("tool-pill");
    // step 88: the tools of annoter.js work on a selection, their pill (data-selects) leaves this one on
    return (!!pill && !pill.hidden && !pill.dataset.selects) || !!document.querySelector(BUSY) || frame.dataset.formulaire === "preparer";
  }

  function sync() {
    const open = !!Editor.state.doc;
    const now = open && !busy();
    // written only when they change: a write of the same value is a mutation too, which would
    // call this function again without end (the observer below)
    if (button.hidden !== !open) button.hidden = !open;
    const pressed = now ? "true" : "false";
    if (button.getAttribute("aria-pressed") !== pressed) button.setAttribute("aria-pressed", pressed);
    if (now === active) return;
    active = now;
    viewer.classList.toggle("sel-on", active);
    if (!active) {
      closeMenu(false);
      const sel = window.getSelection();
      if (sel && sel.rangeCount && wordsOf(sel.getRangeAt(0)).length) sel.removeAllRanges();
    }
    if (hooks.tool) hooks.tool(active);
  }

  new MutationObserver(sync).observe(document.body,
    { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-pressed", "data-formulaire", "hidden"] });

  // Makes the tool in use leave: its pill (Editor.quitTool), or « Préparer » by « Remplir ».
  function takeOver() {
    Editor.quitTool();
    if (frame.dataset.formulaire === "preparer") {
      const fill = [...document.querySelectorAll(".panel-lead button")].find((b) => b.textContent.trim() === "Remplir");
      if (fill) fill.click();
    }
    sync();
  }

  button.addEventListener("click", () => { if (Editor.state.doc) takeOver(); });
  // a document opened (or a new one, or closed): the tool is « Sélectionner » again (point 2)
  Editor.on("open", takeOver);

  // ---- the text layer -----------------------------------------------------------------------

  const data = new Map();     // page -> reply of /api/selection/page at the current revision
  const tables = new Map();   // page -> tables of /api/selection/tables at the current revision
  const asked = new Set();    // pages whose layer is being asked
  const tablesAsked = new Map();  // page -> promise of its tables
  let revision = null;
  const measure = document.createElement("canvas").getContext("2d");

  // The calls of this module that no gesture asked for (the layers, the scans, their reading,
  // the tables) go one at a time in their lane: « layer » for the layers and the list of the
  // scans, quick; « slow » for the OCR and the tables, which run in a child process of the
  // server and may take long, so that a layer never waits behind them. A browser opens six
  // connections at most to the server; two lanes leave the others to the calls of the human.
  // A call of a lane leaves only once no call of the human waits for its reply
  // (Editor.callsAnswered): it never takes a connection, nor the lock of the document, before
  // them (B27). They are calls in the background for the banner of step 31: the page answers
  // while they run (B26).
  const lanes = new Map();   // lane -> promise of its last call
  function inLane(lane, path) {
    const call = (lanes.get(lane) || Promise.resolve())
      .then(() => Editor.callsAnswered())
      .then(() => Editor.api(path, { quiet: true, background: true }));
    lanes.set(lane, call.catch(() => {}));
    return call;
  }

  // A gesture of the user (the menu of the right click, Ctrl+A) asks by itself, at once, a call
  // watched by the banner like any call of the user: it never waits behind a lane (B28).
  function byGesture(path) {
    return Editor.api(path, { quiet: true });
  }

  // Every request the page renews by itself (a layer, the tables of a page) that fails, or
  // answers another revision, is kept here for the revision: it is asked again only after a
  // spaced delay, and never more than RETRY_MS.length times (a route that keeps failing is not
  // asked every frame or every 300 ms without end). The scans and their reading are asked once
  // per revision (startReading); a gesture (Ctrl+A, the menu, a copy) asks again once.
  const RETRY_MS = [1000, 3000];
  const failures = new Map();   // "page:<n>" | "tables:<n>" -> {count, until}

  function mayAsk(key) {
    const f = failures.get(key);
    return !f || (f.count <= RETRY_MS.length && performance.now() >= f.until);
  }

  function failed(key, retry) {
    const f = failures.get(key) || { count: 0, until: 0 };
    f.count++;
    const wait = RETRY_MS[f.count - 1];
    f.until = wait === undefined ? Infinity : performance.now() + wait;
    failures.set(key, f);
    if (wait !== undefined) setTimeout(retry, wait);
  }

  function current() {
    const doc = Editor.state.doc;
    if (!doc) return false;
    if (doc.revision !== revision) {
      revision = doc.revision;
      data.clear();
      tables.clear();
      asked.clear();
      tablesAsked.clear();
      failures.clear();
      toRead.clear();
      reading = null;
      showReading(null);
      if (hooks.reset) hooks.reset();
      closeMenu(true);   // step 64 (33 B15): a menu tells what lay under it at its revision, never at a later one
    }
    return true;
  }

  function slotOf(n) {
    return viewer.querySelector('.page-slot[data-page="' + n + '"]');
  }

  function imageOf(slot) {
    return slot.querySelector(":scope > #page-image, :scope > img.page-read");
  }

  function build(slot, d) {
    let layer = slot.querySelector(":scope > .sel-layer");
    if (layer && layer.selData === d) return layer;
    if (layer) layer.remove();
    layer = document.createElement("div");
    layer.className = "sel-layer";
    layer.dataset.rev = String(d.revision);
    layer.selData = d;
    layer.dataset.page = String(d.page);
    const inner = document.createElement("div");
    inner.className = "sel-inner";
    inner.style.width = d.width + "px";
    inner.style.height = d.height + "px";
    const all = document.createDocumentFragment();
    d.words.forEach((w, i) => {
      const [x, y, width, height, angle, text, , editor] = w;
      const span = document.createElement("span");
      span.className = editor ? "sel-w sel-ed" : "sel-w";
      span.dataset.i = String(i);
      span.textContent = text;
      measure.font = height + "px sans-serif";
      const natural = measure.measureText(text).width || 1;
      span.style.cssText = "left:" + x + "px;top:" + y + "px;font-size:" + height + "px;height:" + height +
        "px;transform:rotate(" + angle + "deg) scaleX(" + (width / natural).toFixed(4) + ")";
      all.appendChild(span);
    });
    inner.appendChild(all);
    layer.appendChild(inner);
    // first in the slot, above the images by its z-index: the reading image that covers the slot
    // while #page-image loads stays its last child, never moved (core.js, coverUntilLoaded), so
    // that a press on it keeps its target and its click
    slot.insertBefore(layer, slot.firstChild);
    return layer;
  }

  function scale(slot, layer) {
    const inner = layer.firstChild;
    const z = String(Editor.state.zoom);
    if (inner.dataset.zoom !== z) {
      inner.style.transform = "scale(" + z + ")";
      inner.dataset.zoom = z;
    }
  }

  // gesture: asked by a gesture of the user, at once, even while the background asks the same
  // layer in its lane (B28)
  async function ask(n, gesture = false) {
    if (data.has(n)) return data.get(n);
    if (!gesture && asked.has(n)) return data.get(n);
    if (!gesture) asked.add(n);
    const rev = revision;
    try {
      const path = "/api/selection/page/" + n + "?rev=" + rev;
      const d = await (gesture ? byGesture(path) : inLane("layer", path));
      if (rev === revision && Editor.state.doc && d.revision === revision) data.set(n, d);
      else if (rev === revision) failed("page:" + n, placeSoon);
      return data.get(n);
    } catch (e) {
      if (rev === revision) failed("page:" + n, placeSoon);
      return null;
    } finally {
      if (!gesture && rev === revision) asked.delete(n);
      placeSoon();
    }
  }

  // A page image still loading: the layers are asked once none is, so that their reading never
  // delays an image (recette, point 12).
  function imagesLoading() {
    return [...viewer.querySelectorAll(".page-slot")]
      .some((slot) => { const img = imageOf(slot); return img && img.getAttribute("src") && !img.complete; });
  }

  // Each slot whose image has loaded gets its layer; a layer of a slot without image goes.
  function place() {
    if (!current()) return;
    const loading = imagesLoading();
    for (const slot of viewer.querySelectorAll(".page-slot")) {
      const n = Number(slot.dataset.page);
      const img = imageOf(slot);
      const shown = img && img.getAttribute("src") && img.complete && img.naturalWidth;
      const d = data.get(n);
      const old = slot.querySelector(":scope > .sel-layer");
      if (!shown) {
        if (img && img.getAttribute("src") && !img.complete) img.addEventListener("load", placeSoon, { once: true });
        if (old && (!d || old.dataset.rev !== String(revision)) && n !== Editor.state.page) old.remove();
        continue;
      }
      if (!d) { if (!loading && mayAsk("page:" + n)) ask(n); continue; }
      scale(slot, build(slot, d));
      if (d.scan === "pending") startReading();
    }
    if (hooks.draw) hooks.draw();
    tablesSoon();
  }

  let placeFrame = 0;
  function placeSoon() {
    if (placeFrame) return;
    placeFrame = requestAnimationFrame(() => { placeFrame = 0; place(); });
  }

  Editor.on("change", () => { sync(); placeSoon(); });
  window.addEventListener("resize", placeSoon);
  viewer.addEventListener("load", placeSoon, true);
  let lastScroll = 0;
  viewer.addEventListener("scroll", () => { lastScroll = performance.now(); closeMenu(false, false); placeSoon(); tablesSoon(); }, { passive: true });
  new MutationObserver(placeSoon).observe($("page-column"), { childList: true, subtree: true, attributeFilter: ["src"] });

  // ---- the scans, read by the OCR without a gesture (recette 6 bis) -------------------------
  //
  // A page whose layer says scan "pending" (an image, no text) starts the reading of every scan
  // of the document: the page shown first, then the nearest ones, one at a time, by GET
  // /api/selection/read/<n> (the OCR of step 05 in a child process of the server; nothing
  // written in the PDF). The words of a page read become its layer, its tables are found again.
  // « Lecture du texte de la page N… » says it meanwhile, in a corner of the page area.

  const toRead = new Set();
  let reading = null;   // {rev, promise} of the reading of the current revision
  const readingNote = document.createElement("div");
  readingNote.id = "sel-reading";
  readingNote.className = "sel-reading";
  readingNote.setAttribute("role", "status");
  readingNote.hidden = true;
  $("zoom-pill").parentNode.appendChild(readingNote);

  function showReading(n) {
    if (n === null || n === undefined) {
      readingNote.hidden = true;
      readingNote.textContent = "";
      return;
    }
    readingNote.textContent = "Lecture du texte de la page " + (n + 1) + "…";
    readingNote.hidden = false;
  }

  // The reading of a page starts when the viewer is quiet: no scroll for 300 ms and every page
  // image asked loaded, so that the OCR never delays an image the user is waiting for.
  function quiet() {
    return new Promise((resolve) => {
      const check = () => {
        const busy = performance.now() - lastScroll < 300 || imagesLoading();
        if (busy) setTimeout(check, 100); else resolve();
      };
      check();
    });
  }

  function startReading() {
    if (reading && reading.rev === revision) return;
    const rev = revision;
    const run = { rev, promise: null };
    reading = run;
    run.promise = (async () => {
      try {
        const s = await inLane("layer", "/api/selection/scans?rev=" + rev);
        if (rev !== revision) return;
        s.pages.forEach((n) => toRead.add(n));
        while (rev === revision && toRead.size) {
          await quiet();
          if (rev !== revision) return;
          const shown = Editor.state.page;
          const n = toRead.has(shown) ? shown
            : [...toRead].sort((a, b) => Math.abs(a - shown) - Math.abs(b - shown) || a - b)[0];
          showReading(n);
          try {
            const d = await inLane("slow", "/api/selection/read/" + n + "?rev=" + rev);
            if (rev === revision && d.revision === rev) {
              data.set(n, d);
              tables.delete(n);
              if (hooks.read) hooks.read(n);
              placeSoon();
            }
          } catch (e) {
            if (rev !== revision) return;   // a page the OCR cannot read keeps no text
          }
          toRead.delete(n);
        }
      } catch (e) {
        /* no list of the scans: nothing is read */
      } finally {
        if (reading === run) showReading(null);
      }
    })();
  }

  // The tables of the pages with a layer, once the scroll rests: one page at a time, never
  // in the way of the page images (the tables of a page without lines take a while).
  let tablesTimer = 0;
  function tablesSoon() {
    clearTimeout(tablesTimer);
    tablesTimer = setTimeout(async () => {
      const page = Editor.state.page;
      const pagesWithLayer = [...data.keys()].sort((a, b) => Math.abs(a - page) - Math.abs(b - page));
      for (const n of pagesWithLayer) {
        if (!tables.has(n) && mayAsk("tables:" + n)) { await tablesOf(n); return tablesSoon(); }
      }
      // step 74: the tables of the pictures, and those that go on over the next pages
      if (active && hooks.idle && await hooks.idle(pagesWithLayer)) tablesSoon();
    }, TABLES_IDLE_MS);
  }

  function setTables(n, list) {
    tables.set(n, list);
    if (hooks.draw) hooks.draw();
  }

  // gesture: as for ask, the tables asked at once by the menu of the right click (B28)
  function tablesOf(n, gesture = false) {
    if (tables.has(n)) return Promise.resolve(tables.get(n));
    if (!gesture && tablesAsked.has(n)) return tablesAsked.get(n);
    const rev = revision;
    const path = "/api/selection/tables/" + n + "?rev=" + rev;
    const promise = (gesture ? byGesture(path) : inLane("slow", path))
      .then((d) => {
        if (rev === revision && d.revision === revision && d.failed) {
          // the search failed or was too late in the server (which keeps nothing of it): not
          // kept here either, and not asked again by the page itself, each try being a slow
          // search; the next gesture that needs the tables (the menu, a copy) asks again
          failures.set("tables:" + n, { count: RETRY_MS.length + 1, until: Infinity });
        } else if (rev === revision && d.revision === revision) setTables(n, d.tables);
        else if (rev === revision) failed("tables:" + n, tablesSoon);
        return tables.get(n) || [];
      })
      .catch(() => { if (rev === revision) failed("tables:" + n, tablesSoon); return []; })
      .finally(() => { if (rev === revision && tablesAsked.get(n) === promise) tablesAsked.delete(n); });
    if (!gesture) tablesAsked.set(n, promise);
    return promise;
  }

  // ---- the selection by the mouse ----------------------------------------------------------
  //
  // The words take no pointer (app.css): the page image keeps every click, hover and press, as
  // before the layer existed (the tools, a reading page made current, core.js). A press on a
  // word starts the selection here instead, by the caret under the point (caretRangeFromPoint,
  // the words taking the pointer for that one reading only); a drag extends it, Maj+clic too,
  // a double click takes the word. A press or a drag off the words, on the page, puts its end
  // at an edge of the nearest word (caretAt, B20), never inside it. On a text of « Texte » (.sel-ed) the press is kept from the
  // drag of step 19 (overlay.js, on the document), and the click that ends a drag over it
  // opens no case; a click without a move still opens it (point 3).

  // The word under the point, if the point is on one: the topmost element there, the words
  // taking the pointer for that one reading only. A form field or a case laid over a word
  // keeps the point: no word.
  function wordUnder(x, y) {
    viewer.classList.add("sel-hit");
    try {
      const el = document.elementFromPoint(x, y);
      const word = el && el.closest(".sel-w");
      return word && viewer.contains(word) ? word : null;
    } finally {
      viewer.classList.remove("sel-hit");
    }
  }

  // An end of the selection at the point (x, y): {node, offset, word, on}.
  // On a word (on = true), the caret under the point (caretRangeFromPoint). Off every word
  // (past the end of a line, before its start, between two lines, under the last one, above
  // the first, in a margin, between two columns, between two pages) the end goes to an edge
  // of the nearest word, never inside it (B20): caretRangeFromPoint there gives a character
  // of a word chosen by the browser, often in the middle of the last word of the line.
  // ``inSlot``: the slot of a press, whose layer only is looked at; else the nearest slot
  // with a layer.
  function caretAt(x, y, inSlot) {
    const word = wordUnder(x, y);
    if (word) {
      viewer.classList.add("sel-hit");
      try {
        const r = document.caretRangeFromPoint ? document.caretRangeFromPoint(x, y) : null;
        const node = r && r.startContainer;
        if (node && node.nodeType === 3 && node.parentElement === word) return { node, offset: r.startOffset, word, on: true };
      } finally {
        viewer.classList.remove("sel-hit");
      }
      const near = edgeIn(word.closest(".sel-layer"), x, y, word);
      return near && { ...near, on: true };
    }
    let layer = null;
    if (inSlot) {
      layer = inSlot.querySelector(":scope > .sel-layer");
    } else {
      let best = Infinity;
      for (const l of viewer.querySelectorAll(".page-slot > .sel-layer")) {
        const b = l.parentElement.getBoundingClientRect();
        const dist = Math.hypot(Math.max(0, b.left - x, x - b.right), Math.max(0, b.top - y, y - b.bottom));
        if (dist < best) { best = dist; layer = l; }
      }
    }
    const near = edgeIn(layer, x, y, null);
    return near && { ...near, on: false };
  }

  // The rule of an end off a word (B20), in the frame of the nearest word N (u along its
  // line, v across it, y going down): on the band of its line (0 <= v <= height) the end is
  // the start of N when the point is before its middle, its end after; above the band the
  // end is the start of the line of N, under it the end of that line, so that a point
  // between two lines, above the first or under the last falls between lines in the order
  // of reading. With ``only``, the point is on that word but the browser gave no caret in
  // it: the character at the point along the word. The nearest word is the nearest by a
  // distance across the lines counted ACROSS times the distance along them: a point in the
  // margin of a line belongs to that line, as for a reader, not to a word of a table below.
  const ACROSS = 4;
  function edgeIn(layer, x, y, only) {
    const d = layer && layer.selData;
    if (!d || !d.words.length || !layer.firstChild) return null;
    const box = layer.firstChild.getBoundingClientRect();
    const z = Editor.state.zoom || 1;
    const px = (x - box.left) / z, py = (y - box.top) / z;
    const spans = layer.firstChild.children;
    const frame = (w) => {
      const a = w[4] * Math.PI / 180, dx = px - w[0], dy = py - w[1];
      return [dx * Math.cos(a) + dy * Math.sin(a), -dx * Math.sin(a) + dy * Math.cos(a)];
    };
    let n = only ? Number(only.dataset.i) : -1;
    if (n < 0) {
      let best = Infinity;
      d.words.forEach((w, i) => {
        const [u, v] = frame(w);
        const dist = Math.hypot(Math.max(0, -u, u - w[2]), ACROSS * Math.max(0, -v, v - w[3]));
        if (dist < best) { best = dist; n = i; }
      });
    }
    const w = d.words[n];
    const [u, v] = frame(w);
    if (only) {
      const node = only.firstChild;
      if (!node) return null;
      const offset = Math.max(0, Math.min(node.length, Math.round(u / (w[2] || 1) * node.length)));
      return { node, offset, word: only };
    }
    const at = (i, end) => {
      const node = spans[i] && spans[i].firstChild;
      return node ? { node, offset: end ? node.length : 0, word: spans[i] } : null;
    };
    if (v < 0 || v > w[3]) {
      // off the band of the line of N: an edge of that line
      const step = v < 0 ? -1 : 1;
      let i = n;
      while (d.words[i + step] && d.words[i + step][6] === w[6]) i += step;
      return at(i, step > 0);
    }
    return at(n, u > w[2] / 2);
  }

  // The move of the focus that a press of the mouse makes by default (B21): to the nearest
  // focusable element around the target, else out of whatever had it. The rule holds for
  // every press this tool takes, on a word or off the words.
  const FOCUSABLE = "a[href], button, input, select, textarea, [tabindex], [contenteditable]:not([contenteditable='false'])";
  function focusAsPress(target) {
    const host = target && target.closest ? target.closest(FOCUSABLE) : null;
    if (host && !host.disabled) {
      if (document.activeElement !== host) host.focus({ preventScroll: true });
      if (document.activeElement === host) return;
    }
    const at = document.activeElement;
    if (at && at !== document.body && at.blur) at.blur();
  }

  let dragFrom = null;   // {node, offset} of a press on a word, while the button is down
  let edPress = null;    // {x, y} of a press on a text of « Texte », while the button is down
  // the selection at a press this tool took ({anchor, focus} or null if none), while the button
  // is down: a gesture given up by the finger bridge (a second finger came, step 72) gives it back
  let selBefore;
  let eatClick = false;  // the click that ends a drag over a text of « Texte » opens nothing

  viewer.addEventListener("mousedown", (e) => {
    if (!active || e.button !== 0 || !Editor.state.doc) return;
    // a press off the words starts a selection only on the page itself (its image, its slot,
    // its layer), never on what lies over it (a form field, a case of « Texte », a mark)
    const slot = e.target.closest ? e.target.closest(".page-slot") : null;
    const onPage = !!slot && viewer.contains(slot) &&
      (e.target === slot || e.target === imageOf(slot) || !!e.target.closest(".sel-layer"));
    let at = caretAt(e.clientX, e.clientY, slot);
    if (at && !at.on && !onPage) at = null;
    // step 71, point 7: a finger selects from a word; off the words, its slide scrolls the page
    if (at && !at.on && e.byFinger) at = null;
    const sel = window.getSelection();
    if (!at) {
      dragFrom = null;
      return;
    }
    // No drag of the image and no caret of the browser over the selection set here: the page
    // still gets the event itself (mousedown, then mouseup and click as ever). preventDefault
    // also keeps the browser from moving the focus, which the rest of the editor expects (a
    // field of a form or a check box left by a click on the page, so that Ctrl+Z undoes the
    // document, B21): the focus moves here as the browser would have moved it.
    e.preventDefault();
    selBefore = sel.rangeCount ? { an: sel.anchorNode, ao: sel.anchorOffset, fn: sel.focusNode, fo: sel.focusOffset } : null;
    focusAsPress(e.target);
    edPress = null;
    if (at.on && at.word.classList.contains("sel-ed")) {
      e.stopPropagation();  // the drag of the text by step 19 does not start: the tool selects
      edPress = { x: e.clientX, y: e.clientY };
    }
    if (e.detail >= 2 && at.on) {   // a double click on a word: the word
      dragFrom = null;
      const text = at.word.firstChild;
      if (text) sel.setBaseAndExtent(text, 0, text, text.length);
      return;
    }
    // Maj+clic goes on from the selection, or from the point of the last click (33/B10)
    const from = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    if (e.shiftKey && sel.rangeCount && (wordsOf(sel.getRangeAt(0)).length || (from && from.closest(".sel-layer")))) {
      sel.extend(at.node, at.offset);
      dragFrom = { node: sel.anchorNode, offset: sel.anchorOffset };
      return;
    }
    dragFrom = { node: at.node, offset: at.offset };
    sel.setBaseAndExtent(at.node, at.offset, at.node, at.offset);
  });

  document.addEventListener("mousemove", (e) => {
    if (!dragFrom) return;
    if (!(e.buttons & 1)) { dragFrom = null; return; }
    // near an edge of the page area, the page scrolls on (a selection over several pages)
    const box = viewer.getBoundingClientRect();
    if (e.clientY < box.top + 24) viewer.scrollTop -= 24;
    else if (e.clientY > box.bottom - 24) viewer.scrollTop += 24;
    const at = caretAt(e.clientX, e.clientY, null);
    if (at) window.getSelection().setBaseAndExtent(dragFrom.node, dragFrom.offset, at.node, at.offset);
  });

  document.addEventListener("mouseup", (e) => {
    dragFrom = null;
    const press = edPress;
    edPress = null;
    const kept = selBefore;
    selBefore = undefined;
    // a gesture given up by the finger bridge (a second finger came, step 72): the selection of
    // before the press comes back, and no click follows to swallow
    if (e.noTap) {
      if (kept === undefined) return;
      const sel = window.getSelection();
      if (kept && kept.an.isConnected && kept.fn.isConnected) sel.setBaseAndExtent(kept.an, kept.ao, kept.fn, kept.fo);
      else sel.removeAllRanges();
      return;
    }
    // more than 3 pixels, the rule of the drag of step 19: a drag, not a click
    if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 3) {
      eatClick = true;
      setTimeout(() => { eatClick = false; }, 0);
    }
  });
  window.addEventListener("click", (e) => {
    if (!eatClick) return;
    eatClick = false;
    e.stopImmediatePropagation();
    e.preventDefault();
  }, true);

  // ---- what a selection copies --------------------------------------------------------------

  // The words a range covers, in the order of the document: {page, word, text, span}.
  function wordsOf(range) {
    const out = [];
    for (const layer of viewer.querySelectorAll(".sel-layer")) {
      if (!range.intersectsNode(layer)) continue;
      const d = data.get(Number(layer.dataset.page));
      if (!d || String(d.revision) !== layer.dataset.rev) continue;
      for (const span of layer.firstChild.children) {
        if (!range.intersectsNode(span)) continue;
        const w = d.words[Number(span.dataset.i)];
        const node = span.firstChild;
        const from = range.startContainer === node ? range.startOffset : 0;
        const to = range.endContainer === node ? range.endOffset : w[5].length;
        const text = w[5].slice(from, to);
        if (text) out.push({ page: d.page, word: w, text, span });
      }
    }
    return out;
  }

  function center(w) {
    const [x, y, width, height, angle] = w;
    const a = angle * Math.PI / 180;
    return [x + Math.cos(a) * width / 2 - Math.sin(a) * height / 2, y + Math.sin(a) * width / 2 + Math.cos(a) * height / 2];
  }

  function inBox(b, p) {
    return b && p[0] >= b[0] && p[0] <= b[2] && p[1] >= b[1] && p[1] <= b[3];
  }

  // The cell of a point of the page: {table, r, c} of the cell that holds it (a merged cell by
  // its first place), or null.
  function cellAt(list, p) {
    for (const t of list || []) {
      if (!inBox(t.bbox, p)) continue;
      for (let r = 0; r < t.cells.length; r++) {
        for (let c = 0; c < t.cells[r].length; c++) {
          if (t.rows[r] && t.rows[r][c] && inBox(t.cells[r][c], p)) return { table: t, r, c };
        }
      }
      return null;
    }
    return null;
  }

  function escapeHtml(s) {
    return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  // What Excel would compute once pasted: the rule of the CSV (_FORMULA and _SIGNED of
  // app/engine/tableaux.py, step 97), for the text comes from a PDF anyone may have written. A
  // signed number is none.
  const FORMULA = /^(?:[\s\x00-\x1f]*[=+\-@\uff1d\uff0b\uff0d\uff20]|[\t\r])/;
  const SIGNED = /^[+\-](?:\s?(?:[€$£]\s?)?[\d.,][\d\s.,'’]*(?:[eE][+\-]?\d+\s*)?(?:[%‰€$£]|EUR|USD|GBP|CHF)?)?$/;
  const isFormula = (text) => FORMULA.test(text) && !SIGNED.test(text);

  // Rows r0..r1 and columns c0..c1 of a table: text with tabs (a new line inside a cell becomes a
  // space, an empty or covered place stays) and HTML (a merged cell once, with its spans).
  function tableParts(t, r0 = 0, r1 = t.rows.length - 1, c0 = 0, c1 = t.rows[0].length - 1) {
    const owner = {};
    t.rows.forEach((row, r) => row.forEach((cell, c) => {
      if (!cell) return;
      for (let rr = r; rr < r + cell.rs; rr++) for (let cc = c; cc < c + cell.cs; cc++) owner[rr + ":" + cc] = [r, c];
    }));
    const lines = [], html = [];
    for (let r = r0; r <= r1; r++) {
      const cells = [], tds = [];
      for (let c = c0; c <= c1; c++) {
        const cell = t.rows[r][c];
        const flat = cell ? cell.text.replace(/\s*\n\s*/g, " ") : "";
        const formula = isFormula(flat);
        cells.push(formula ? "'" + flat : flat);
        if (cell) {
          const cs = Math.min(cell.cs, c1 - c + 1), rs = Math.min(cell.rs, r1 - r + 1);
          tds.push("<td" + (cs > 1 ? ' colspan="' + cs + '"' : "") + (rs > 1 ? ' rowspan="' + rs + '"' : "") +
            (formula ? " style=\"mso-number-format:'\\@'\"" : "") + ">" +   // Excel keeps it as a text
            escapeHtml(cell.text).replace(/\n/g, "<br>") + "</td>");
        } else {
          const o = owner[r + ":" + c];
          if (!o || o[0] < r0 || o[1] < c0) tds.push("<td></td>");  // its cell is outside: the place stays
        }
      }
      lines.push(cells.join("\t"));
      html.push("<tr>" + tds.join("") + "</tr>");
    }
    return { text: lines.join("\n"), html: '<table border="1" style="border-collapse:collapse">' + html.join("") + "</table>" };
  }

  // The text (and the HTML when a table is in it) of words in the order of the document.
  // A selection that stays inside one cell copies its words, never the whole cell: framed boxes
  // side by side (a form, an invoice) are found as the cells of a table, and a word chosen in
  // one of them must not bring the whole box.
  function payloadOf(words) {
    const runs = [];   // {page, table, cells, items}: the words of a table that follow each other
    const cellOf = new Map();
    for (const item of words) {
      const cell = cellAt(tables.get(item.page), center(item.word));
      cellOf.set(item, cell);
      const last = runs[runs.length - 1];
      if (cell && last && last.table === cell.table && last.page === item.page) {
        last.cells.add(cell.r + ":" + cell.c);
        last.items.push(item);
      } else if (cell) {
        runs.push({ page: item.page, table: cell.table, cells: new Set([cell.r + ":" + cell.c]), items: [item] });
      } else {
        runs.push({ page: item.page, table: null, items: [item] });
      }
    }
    const parts = [];   // {page, kind: "line"|"table", ...}
    for (const run of runs) {
      const asTable = run.table && run.cells.size > 1;
      for (const item of run.items) {
        const cell = cellOf.get(item);
        const last = parts[parts.length - 1];
        if (asTable) {
          if (last && last.kind === "table" && last.table === cell.table && last.page === item.page) {
            last.r0 = Math.min(last.r0, cell.r); last.r1 = Math.max(last.r1, cell.r);
            last.c0 = Math.min(last.c0, cell.c); last.c1 = Math.max(last.c1, cell.c);
          } else {
            parts.push({ kind: "table", page: item.page, table: cell.table, r0: cell.r, r1: cell.r, c0: cell.c, c1: cell.c });
          }
        } else if (last && last.kind === "line" && last.page === item.page && last.line === item.word[6]) {
          last.words.push(item.text);
        } else {
          parts.push({ kind: "line", page: item.page, line: item.word[6], words: [item.text] });
        }
      }
    }
    let text = "", html = "", withTable = false, prev = null;
    for (const p of parts) {
      if (prev) text += prev.page !== p.page ? "\n\n" : "\n";
      if (p.kind === "table") {
        // a merged cell whose place is selected brings the places it covers
        const t = p.table;
        let { r0, r1, c0, c1 } = p;
        const cell = t.rows[r1][c1];
        if (cell) { r1 = Math.min(t.rows.length - 1, r1 + cell.rs - 1); c1 = Math.min(t.rows[0].length - 1, c1 + cell.cs - 1); }
        const part = tableParts(t, r0, r1, c0, c1);
        text += part.text;
        html += part.html;
        withTable = true;
      } else {
        const line = p.words.join(" ");
        text += line;
        html += "<p>" + escapeHtml(line) + "</p>";
      }
      prev = p;
    }
    return { text, html: withTable ? html : null };
  }

  function selectionPayload() {
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount || sel.isCollapsed) return null;
    const words = wordsOf(sel.getRangeAt(0));
    if (!words.length) return null;
    const pagesWithout = [...new Set(words.map((w) => w.page))].filter((n) => !tables.has(n));
    return { ...payloadOf(words), words, pagesWithout };
  }

  // The copy of a payload: by the copy event (Ctrl+C, or execCommand for a command of the menu),
  // the text and its table written by this file, never the text of the spans.
  let pending = null;
  document.addEventListener("copy", (e) => {
    const payload = pending || (active ? selectionPayload() : null);
    if (!payload) return;
    e.clipboardData.setData("text/plain", payload.text);
    if (payload.html) e.clipboardData.setData("text/html", payload.html);
    e.preventDefault();
    if (!pending && payload.pagesWithout && payload.pagesWithout.length) {
      // the tables of a page not read yet: once read, a selection over a table is copied again
      // asked by the gesture of the copy, at once (B29: never map(tablesOf), whose index
      // would be taken for the argument gesture)
      Promise.all(payload.pagesWithout.map((n) => tablesOf(n, true))).then(() => {
        const again = payloadOf(payload.words);
        if (again.html) writeClipboard({ "text/plain": again.text, "text/html": again.html }).catch(() => {});
      });
    }
  });

  function copyPayload(payload) {
    pending = payload;
    let done = false;
    try { done = document.execCommand("copy"); } catch (e) { done = false; } finally { pending = null; }
    if (done) return Promise.resolve();
    const items = { "text/plain": payload.text };
    if (payload.html) items["text/html"] = payload.html;
    return writeClipboard(items);
  }

  // items: type -> string, Blob or a promise of a Blob
  function writeClipboard(items) {
    const blobs = {};
    for (const [type, value] of Object.entries(items)) {
      blobs[type] = typeof value === "string" ? new Blob([value], { type }) : value;
    }
    return navigator.clipboard.write([new ClipboardItem(blobs)]);
  }

  // Ctrl+A selects every word of the page shown (its layer asked when it is not there yet).
  document.addEventListener("keydown", async (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "a") return;
    if (!active || document.querySelector("dialog[open]")) return;
    const t = e.target;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable) return;
    e.preventDefault();
    if (!current()) return;
    const n = Editor.state.page;
    await ask(n, true);
    place();
    const slot = slotOf(n);
    const layer = slot && slot.querySelector(":scope > .sel-layer");
    const spans = layer ? layer.firstChild.children : [];
    const sel = window.getSelection();
    sel.removeAllRanges();
    if (!spans.length) return;
    const range = document.createRange();
    range.setStartBefore(spans[0]);
    range.setEndAfter(spans[spans.length - 1]);
    sel.addRange(range);
  });

  // ---- the menu of the right click ----------------------------------------------------------

  const menu = document.createElement("div");
  menu.id = "sel-menu";
  menu.className = "menu";
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", "Copier");
  menu.hidden = true;
  document.body.appendChild(menu);
  let lastImage = null;   // {page, x, y, rev, at}: the image the last menu aimed at, for the next one
  let menuFocus = null;   // the element that had the focus before the menu

  const items = () => [...menu.querySelectorAll('[role="menuitem"]')];

  // A menu still waiting for its page (layer, tables) when the menu is closed, or another press
  // comes, never opens later over what that press opened (the menu of a thumbnail, a field).
  let menuAsk = 0;

  function closeMenu(refocus, pending = true) {
    if (pending) menuAsk++;
    if (menu.hidden) return;
    menu.hidden = true;
    menu.textContent = "";
    if (hooks.closed) hooks.closed();
    if (refocus && menuFocus && menuFocus.isConnected) menuFocus.focus({ preventScroll: true });
    menuFocus = null;
  }

  function entry(label, iconName, run) {
    const item = document.createElement("button");
    item.type = "button";
    item.setAttribute("role", "menuitem");
    item.tabIndex = -1;
    item.append(Editor.icon(iconName), document.createTextNode(label));
    item.addEventListener("click", () => {
      closeMenu(true);
      Promise.resolve().then(run).catch((err) => {
        if (!(err instanceof Editor.ApiError)) Editor.notify("error", "La copie a échoué\u00a0: " + (err && err.message ? err.message : err));
      });
    });
    menu.appendChild(item);
  }

  function separator() {
    const hr = document.createElement("hr");
    hr.setAttribute("role", "separator");
    menu.appendChild(hr);
  }

  // ``long``: a save that may take long and go on well (a whole table, step 74) runs inside it:
  // it says so, and the call is not one the banner of a document that hangs watches.
  async function saveAs(suggested, route, body, downloadPath, what, long = null) {
    const run = long || ((work) => work());
    if (Editor.native) {
      const path = await Editor.pickSavePath({ suggested });
      if (!path) return;
      const reply = await run(() => Editor.api(route, { json: { ...body, path }, background: !!long, handle: ["tables_stopped"] }));
      Editor.notify("success", what + "\u00a0: " + reply.path);
      return true;
    }
    // in a browser: a download of the file read with the token in its header (the server takes
    // the token from the address for the page images only)
    const file = await run(async () => {
      const reply = await fetch(downloadPath, { headers: { "X-Editor-Token": token } });
      if (!reply.ok) {
        const data = await reply.json().catch(() => null);
        if (data && data.error === "tables_stopped") throw new Editor.ApiError(reply.status, data);   // step 91
        throw new Error("HTTP " + reply.status);
      }
      return reply.blob();
    });
    const url = URL.createObjectURL(file);
    const a = document.createElement("a");
    a.href = url;
    a.download = suggested;
    a.hidden = true;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
    return true;
  }

  function copyAllText() {
    const rev = revision;
    // the scans being read by the OCR first: their text is part of the document (6 bis)
    const blob = (reading && reading.rev === rev ? reading.promise : Promise.resolve())
      .then(() => Editor.api("/api/selection/text?rev=" + rev))
      .then((d) => new Blob([d.text], { type: "text/plain" }));
    return writeClipboard({ "text/plain": blob })
      .catch(async () => copyPayload({ text: await (await blob).text() }))
      .then(() => Editor.notify("success", "Tout le texte du document est copié."));
  }

  async function copyImage(page, im, rev) {
    const url = "/api/selection/image/" + page + "/" + im.index + ".png?rev=" + rev;
    const png = fetch(url, { headers: { "X-Editor-Token": token } }).then((r) => {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.blob();
    });
    await writeClipboard({ "image/png": png });
    Editor.notify("success", "Image copiée.");
  }

  function show(x, y) {
    menu.hidden = false;
    const w = menu.offsetWidth, h = menu.offsetHeight;
    menu.style.left = Math.max(0, Math.min(x, window.innerWidth - w - 4)) + "px";
    menu.style.top = Math.max(0, Math.min(y, window.innerHeight - h - 4)) + "px";
    const first = items()[0];
    if (first) first.focus({ preventScroll: true });
  }

  async function openMenu(slot, clientX, clientY) {
    if (!current()) return;
    const mine = ++menuAsk;
    const n = Number(slot.dataset.page);
    const rev = revision;
    const box = slot.getBoundingClientRect();
    const z = Editor.state.zoom;
    const p = [(clientX - box.left) / z, (clientY - box.top) / z];
    const payload = selectionPayload();
    const d = data.get(n) || await ask(n, true);
    const list = await tablesOf(n, true);
    const cell = cellAt(list, p);
    // step 74: does the table go on over other pages? Waited for a moment only
    const over = cell && hooks.parts ? await hooks.parts(n, cell.table, 800) : 1;
    if (rev !== revision || !active || mine !== menuAsk) return;
    const under = d ? d.images.filter((im) => inBox(im.bbox, p)).reverse() : [];
    let k = 0;
    if (under.length > 1 && lastImage && lastImage.page === n && lastImage.rev === rev &&
        Math.abs(lastImage.x - clientX) < 6 && Math.abs(lastImage.y - clientY) < 6) {
      k = (lastImage.k + 1) % under.length;
    }
    lastImage = under.length ? { page: n, rev, x: clientX, y: clientY, k } : null;
    menuFocus = document.activeElement;
    menu.textContent = "";
    menu.setAttribute("aria-label", "Copier");
    const head = document.createElement("div");
    head.className = "menu-h";
    head.textContent = "Page " + (n + 1);
    menu.appendChild(head);
    const base = d ? d.name : "document";
    let groups = 0;
    if (payload) {
      entry("Copier", "pages", () => copyPayload(payload).then(() => Editor.notify("success", "Texte copié.")));
      groups++;
    }
    if (hooks.annotate && payload) {   // step 88, annoter.js: the entries on the passage chosen
      separator();
      hooks.annotate();
    }
    if (cell) {
      if (groups++) separator();
      const t = cell.table;
      if (over !== 1) {
        entry("Copier le tableau", "form", () => hooks.copyWhole(n, t));
        if (over) entry("Copier le tableau de cette page", "pages", () => hooks.copyPage(t));
        entry("Enregistrer le tableau en CSV…", "save", () => hooks.saveWhole(n, t, "csv"));
      } else {
        entry("Copier le tableau", "form", () => copyPayload(tableParts(t)).then(() => Editor.notify("success", "Tableau copié.")));
        entry("Enregistrer le tableau en CSV…", "save", () => saveAs(base + "_page" + (n + 1) + "_tableau" + t.index + ".csv",
          "/api/selection/save-table", { page: n, index: t.index, revision: rev },
          "/api/selection/table/" + n + "/" + t.index + ".csv?rev=" + rev, "Tableau enregistré"));
      }
      if (hooks.reread) hooks.reread(n, t);   // step 99, ia_tableau.js
    }
    if (under.length) {
      if (groups++) separator();
      const im = under[k];
      entry("Copier l'image", "image", () => copyImage(n, im, rev));
      entry("Enregistrer l'image sous…", "save", () => saveAs(base + "_page" + (n + 1) + "_image" + im.index + im.ext,
        "/api/selection/save-image", { page: n, index: im.index, revision: rev },
        "/api/selection/image/" + n + "/" + im.index + "/file?rev=" + rev, "Image enregistrée"));
      if (under.length > 1) {
        const note = document.createElement("div");
        note.className = "sel-note";
        note.setAttribute("role", "none");
        note.textContent = "Image " + (k + 1) + " sur " + under.length + " à cet endroit\u00a0: un autre clic droit passe à la suivante.";
        menu.appendChild(note);
      }
    }
    if (groups) separator();
    entry("Copier tout le texte du document", "file", copyAllText);
    show(clientX, clientY);
  }

  // the menu key and Maj+F10 with the focus on the pages, on no one in particular: the page shown
  document.addEventListener("keydown", (e) => {
    if (e.key !== "ContextMenu" && !(e.key === "F10" && e.shiftKey)) return;
    const at = document.activeElement;
    if (e.defaultPrevented || !active || !Editor.state.doc || (at && at !== document.body && at !== viewer)) return;
    const slot = document.getElementById("page-image").closest(".page-slot");
    if (!slot) return;
    e.preventDefault();
    const r = slot.getBoundingClientRect(), v = viewer.getBoundingClientRect();
    openMenu(slot, Math.max(r.left, v.left) + 16, Math.max(r.top, v.top) + 16).catch((err) => console.error(err));
  });
  viewer.addEventListener("contextmenu", (e) => {
    const slot = e.target.closest && e.target.closest(".page-slot");
    if (!slot || !active || !Editor.state.doc) return;
    e.preventDefault();
    let x = e.clientX, y = e.clientY;
    if (!x && !y) {   // the menu key of the keyboard: at the top left of the page
      const r = slot.getBoundingClientRect();
      x = r.left + 16;
      y = r.top + 16;
    }
    openMenu(slot, x, y).catch((err) => console.error(err));
  });

  menu.addEventListener("contextmenu", (e) => e.preventDefault());
  menu.addEventListener("keydown", (e) => {
    const list = items();
    const i = list.indexOf(document.activeElement);
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeMenu(true); return; }
    if (e.key === "Tab") { e.preventDefault(); closeMenu(true); return; }
    let next = null;
    if (e.key === "ArrowDown") next = (i + 1) % list.length;
    else if (e.key === "ArrowUp") next = (i - 1 + list.length) % list.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = list.length - 1;
    if (next === null) return;
    e.preventDefault();
    list[next].focus();
  });
  document.addEventListener("mousedown", (e) => { if (!menu.contains(e.target)) closeMenu(false); }, true);
  window.addEventListener("resize", () => closeMenu(false, false));  // core.js sends one when a page becomes current
  viewer.addEventListener("wheel", () => closeMenu(false), { passive: true });

  // What tableaux.js (step 74) shares with this file: one text layer, one menu, one way to copy.
  Editor.selection = {
    hooks, tables, data, setTables, slotOf, inLane, byGesture, quiet, placeSoon,
    tableParts, copyPayload, writeClipboard, saveAs, entry, separator, closeMenu, show, menu,
    revision: () => revision,
    active: () => active && current(),
    // a menu about to open at a gesture: false from still() once another gesture came meanwhile
    ask: () => { const mine = ++menuAsk; return () => mine === menuAsk; },
    opening: (label) => { menuFocus = document.activeElement; menu.textContent = ""; menu.setAttribute("aria-label", label); },
  };

  sync();
  placeSoon();
})();
