/*
 * tableaux.js: the icon of each table, under the tool « Sélectionner » (step 74).
 *
 * Over the top left corner of each table, a green tile followed by « Tableau », « Tableau, N
 * pages » or « Suite du tableau »; the tile alone when the text has no room, the tile in the
 * margin when nothing has room above. Pastel at rest; at the hover (or with the focus) the text
 * takes its full colour and the whole table is coloured, on all its pages, and stays so while
 * the menu is open. A click, or Entrée, opens the menu of the table. Nothing of this is printed
 * (the print view is apart) nor written in the PDF.
 *
 * The text layer, the tables, the menu and the copy are those of selection.js, shared by
 * Editor.selection. Once the tables of the pages seen are known, idle() asks, one call at a
 * time in the lane of the slow calls: the tables of the pictures of a page of text
 * (/api/tableaux/pictures/<n>, read by the OCR), then where each table goes on
 * (/api/tableaux/link/<n>). The whole table itself is asked at its copy only.
 */
(function () {
  "use strict";

  const sel = Editor.selection;
  const { hooks, tables, data } = sel;
  const viewer = document.getElementById("viewer");
  const SVG = "http://www.w3.org/2000/svg";
  const TILE = 34, TILE_MIN = 16;   // pixels
  const ACCENTS = ["cobalt", "glacier", "indigo", "rose", "orange", "framboise", "ambre"];

  // The page is white in both themes: the colours are those of the accent in the light theme.
  const style = document.createElement("style");
  style.textContent = `
.app{--tab-ac:var(--e56-clair-bleu-electrique);--tab-ink:var(--e56-clair-bleu-electrique-ink)}
${ACCENTS.map((a) => `.app[data-accent=${a}]{--tab-ac:var(--e56-clair-${a});--tab-ink:var(--e56-clair-${a}-ink)}`).join("\n")}
.tab-layer{position:relative;z-index:2;overflow:hidden;pointer-events:none}
#viewer:not(.sel-on) .tab-layer{display:none}
.tab-tag{position:absolute;display:flex;align-items:center;gap:.25em;min-height:0;margin:0;padding:0;border:0;border-radius:0;background:none;box-shadow:none;pointer-events:auto;cursor:pointer;user-select:none;-webkit-user-select:none;font-weight:600;line-height:1;white-space:nowrap;color:color-mix(in srgb,var(--tab-ac) 45%,white)}
.tab-tag:hover,.tab-tag:focus,.tab-tag:active{background:none;box-shadow:none;outline:none}
.tab-tag:hover,.tab-tag:focus-visible{color:var(--tab-ink)}
.tab-tag.on{color:var(--tab-ink)}
.tab-tag.wait{cursor:progress}
.tab-tag svg{flex:none;display:block}
.tab-hl{position:absolute;border:2px solid var(--tab-ac);border-radius:4px;background:color-mix(in srgb,var(--tab-ac) 16%,transparent);pointer-events:none}
.sel-reading.tab-note{bottom:104px}
.sel-reading.tab-note:not([hidden]){display:flex;align-items:center;gap:10px;pointer-events:auto}
.tab-note span{overflow:hidden;text-overflow:ellipsis}
.tab-note button{flex:none;min-height:0;padding:2px 10px;font-size:12px}
@media (forced-colors:active){.tab-tag{color:ButtonText}.tab-tag.on{color:Highlight}}
`;
  document.head.appendChild(style);

  const symbols = document.createElementNS(SVG, "svg");
  symbols.setAttribute("width", "0");
  symbols.setAttribute("height", "0");
  symbols.setAttribute("aria-hidden", "true");
  symbols.style.position = "absolute";
  symbols.innerHTML = '<symbol id="tab-tile" viewBox="0 0 36 36"><rect width="36" height="36" rx="8" fill="#107c41"/>' +
    '<rect x="7" y="8" width="22" height="20" rx="2.5" fill="#fff"/>' +
    '<path d="M7 10.5A2.5 2.5 0 0 1 9.5 8h17A2.5 2.5 0 0 1 29 10.5V14H7z" fill="#8fd3ae"/>' +
    '<path d="M7 14h22M7 21h22M14.3 8v20M21.7 8v20" stroke="#107c41" stroke-width="1.8" fill="none"/></symbol>';
  document.body.appendChild(symbols);

  // ---- what is known of the tables, at the revision of selection.js --------------------------

  const links = new Map();     // page -> {index, page, to} of the table that goes on, or null
  const waiting = new Set();   // pages whose link waits for the OCR of a scan, or could not be read
  const pictured = new Set();  // pages whose pictures are read, or could not be
  let hot = null;              // {page, index} of the icon under the mouse, with the focus or with its menu
  let menuOf = null;           // {page, index} of the icon whose menu is open

  hooks.reset = () => {
    links.clear();
    waiting.clear();
    pictured.clear();
    hot = menuOf = null;
  };
  hooks.read = () => waiting.clear();

  // Two rows with two filled cells at least (is_table of app/engine/tableaux.py): not a frame.
  function isTable(t) {
    return t.rows.filter((row) => row.filter((c) => c && (c.text || c.unread)).length >= 2).length >= 2;
  }

  // step 91: the cells of a scan that hold a writing which could not be read come out empty: said
  // after a copy or a save. When none could be read, the table is written by hand.
  function unreadOf(rowsList) {
    let lost = 0, read = 0;
    for (const rows of rowsList) for (const row of rows) for (const c of row) {
      if (c && c.unread) lost += 1;
      else if (c && c.text) read += 1;
    }
    if (!lost) return "";
    if (!read) return "ses cases sont vides, car l'écriture à la main ne peut pas être lue";
    return lost > 1 ? lost + " cases illisibles sont restées vides" : "1 case illisible est restée vide";
  }

  // The rows known here of the pieces of a table.
  function rowsOf(n, t) {
    return chainOf(n, t.index).pieces.map((p) => (tables.get(p.page) || []).find((x) => x.index === p.index)).filter(Boolean).map((x) => x.rows);
  }

  // The pieces of the table, first page first; ``complete``: nothing left to ask about its ends.
  function chainOf(page, index) {
    const pieces = [{ page, index }];
    let complete = true;
    for (;;) {
      const at = pieces[0];
      if (at.page === 0) break;
      if (!links.has(at.page - 1)) { complete = false; break; }
      const l = links.get(at.page - 1);
      if (!l || l.to !== at.index) break;
      pieces.unshift({ page: at.page - 1, index: l.index });
    }
    for (;;) {
      const at = pieces[pieces.length - 1];
      if (!links.has(at.page)) { complete = false; break; }
      const l = links.get(at.page);
      if (!l || l.index !== at.index) break;
      pieces.push({ page: l.page, index: l.to });
    }
    return { pieces, complete };
  }

  async function askLink(n, call) {
    const rev = sel.revision();
    try {
      const d = await call("/api/tableaux/link/" + n + "?rev=" + rev);
      if (rev !== sel.revision() || d.revision !== rev) return;
      if (d.pending || d.failed) waiting.add(n);
      else links.set(n, d.next);
    } catch (e) {
      // not known, which is not « the table stops there »: the copy asks the server
      if (rev === sel.revision()) waiting.add(n);
    }
  }

  // One call of the background for the pages seen, the nearest first: true when it made one.
  // selection.js calls it once their tables are known, and again after each call.
  let working = false;
  hooks.idle = async (pages) => {
    if (working) return false;
    const job = nextJob(pages);
    if (!job) return false;
    working = true;
    try {
      await sel.quiet();
      if (!sel.active()) return false;
      await job();
    } finally {
      working = false;
    }
    draw();
    return true;
  };

  function nextJob(pages) {
    const slow = (path) => sel.inLane("slow", path);
    for (const n of pages) {
      const d = data.get(n);
      if (pictured.has(n) || !d || d.scan || !tables.has(n)) continue;
      if (d.images.some((im) => im.bbox[2] - im.bbox[0] >= 20 && im.bbox[3] - im.bbox[1] >= 8)) return () => readPictures(n, slow);
      pictured.add(n);
    }
    const lacks = (n) => !links.has(n) && !waiting.has(n);
    for (const n of pages) {
      if (!(tables.get(n) || []).length) continue;
      if (lacks(n)) return () => askLink(n, slow);
      if (n > 0 && lacks(n - 1)) return () => askLink(n - 1, slow);
    }
    // then the far ends of the tables met, for « Tableau, N pages »
    for (const n of pages) {
      for (const t of tables.get(n) || []) {
        const { pieces, complete } = chainOf(n, t.index);
        if (complete || pieces.length === 1) continue;
        const end = pieces[pieces.length - 1].page, before = pieces[0].page - 1;
        if (lacks(end)) return () => askLink(end, slow);
        if (before >= 0 && lacks(before)) return () => askLink(before, slow);
      }
    }
    return null;
  }

  async function readPictures(n, call) {
    const rev = sel.revision();
    let d = null;
    try { d = await call("/api/tableaux/pictures/" + n + "?rev=" + rev); } catch (e) { /* no table read there */ }
    if (rev !== sel.revision()) return;
    pictured.add(n);
    if (d && d.revision === rev && !d.failed) sel.setTables(n, d.tables);
  }

  // ---- the icons -----------------------------------------------------------------------------

  // What the page shows beside the table: the boxes of its words, images and other tables.
  function boxesOf(d, t) {
    const boxes = d.words.map((w) => {
      const a = w[4] * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
      const xs = [0, c * w[2], -s * w[3], c * w[2] - s * w[3]], ys = [0, s * w[2], c * w[3], s * w[2] + c * w[3]];
      return [w[0] + Math.min(...xs), w[1] + Math.min(...ys), w[0] + Math.max(...xs), w[1] + Math.max(...ys)];
    });
    for (const { bbox: b } of d.images) {   // a background, or the scan itself, takes no place
      if ((b[2] - b[0]) * (b[3] - b[1]) < 0.9 * d.width * d.height) boxes.push(b);
    }
    for (const o of tables.get(d.page) || []) if (o !== t) boxes.push(o.bbox);
    return boxes;
  }

  // The bottom of what lies over the table between x0 and x1, in points of the page.
  function clearFrom(boxes, t, x0, x1) {
    let y = t.above || 0;
    const top = t.bbox[1];
    // the box of a big title goes a little under the top of the table (its descenders); that of a
    // background goes far under it
    for (const b of boxes) if (b[3] <= top + Math.max(2, Math.min(15, (b[3] - b[1]) / 2)) && b[0] < x1 && b[2] > x0) y = Math.max(y, Math.min(b[3], top));
    return y;
  }

  const measure = document.createElement("canvas").getContext("2d");
  const fontOf = (size) => Math.max(11, Math.round(size * 14 / TILE));
  function widthOf(text, size) {
    measure.font = "600 " + fontOf(size) + "px " + getComputedStyle(document.body).fontFamily;
    return size + 8 + measure.measureText(text).width + 4;
  }

  // Where the icon goes, in pixels of the slot: {x, y, size, text}.
  function placeOf(d, t, label, z) {
    const gap = 4;
    const x = Math.max(0, t.bbox[0] * z), top = t.bbox[1] * z;
    const full = Math.max(20, Math.min(TILE, TILE * z));
    const boxes = boxesOf(d, t);
    const room = (wide) => Math.min(full, top - clearFrom(boxes, t, t.bbox[0], (x + wide) / z) * z - gap - 1);
    // the icon of a table at the right, at the same height, is there too
    const beside = (wide) => (tables.get(d.page) || []).some((o) => o !== t && o.bbox[0] > t.bbox[0] &&
      o.bbox[0] * z - 22 - gap < x + wide && Math.abs(o.bbox[1] - t.bbox[1]) * z < full + gap);
    const withText = beside(widthOf(label, full)) ? 0 : room(widthOf(label, full));
    if (withText >= TILE_MIN + 2 && x + widthOf(label, withText) <= d.width * z) {
      return { x, y: top - gap - withText, size: withText, text: true };
    }
    const alone = room(full);
    if (alone >= TILE_MIN) return { x, y: top - gap - alone, size: alone, text: false };
    // no room over the table: beside it, at its left then at its right, where the page is empty;
    // else on its corner
    const right = t.bbox[2] * z + gap;
    for (const size of [Math.min(22, full), TILE_MIN]) {
      const y = Math.max(0, Math.min(top, d.height * z - size));
      const free = (left) => left >= 0 && left + size <= d.width * z &&
        !boxes.some((b) => b[0] * z < left + size && b[2] * z > left && b[1] * z < y + size && b[3] * z > y);
      for (const left of [x - size - gap, right]) if (free(left)) return { x: left, y, size, text: false };
    }
    return { x, y: Math.max(0, Math.min(top, d.height * z - TILE_MIN)), size: TILE_MIN, text: false };
  }

  function draw() {
    if (!sel.active()) return;
    const z = Editor.state.zoom;
    const lit = hot ? chainOf(hot.page, hot.index).pieces : [];
    const isLit = (page, index) => lit.some((p) => p.page === page && p.index === index);
    for (const slot of viewer.querySelectorAll(".page-slot")) {
      const n = Number(slot.dataset.page);
      const d = data.get(n);
      let layer = slot.querySelector(":scope > .tab-layer");
      // between two revisions or two images, the icons stay until the tables are known again
      if (!d || !tables.has(n) || !slot.querySelector(":scope > .sel-layer")) {
        if (layer && (!d || layer.dataset.rev !== String(d.revision))) layer.remove();
        continue;
      }
      const shown = [];
      for (const t of tables.get(n)) {
        const { pieces, complete } = chainOf(n, t.index);
        if (pieces.length === 1 && !isTable(t)) continue;
        const label = pieces[0].page !== n ? "Suite du tableau"
          : pieces.length > 1 && complete ? "Tableau, " + pieces.length + " pages" : "Tableau";
        shown.push({ t, label, at: placeOf(d, t, label, z), on: isLit(n, t.index) });
      }
      if (!shown.length) { if (layer) layer.remove(); continue; }
      if (!layer) {
        layer = document.createElement("div");
        layer.className = "tab-layer";
        // before the images, as the text layer: the reading image stays the last child (build)
        slot.insertBefore(layer, slot.firstChild);
      }
      const state = JSON.stringify([d.revision, z, shown.map((s) => [s.t.index, s.t.bbox, s.label, s.at, s.on])]);
      if (layer.tabState === state) continue;   // a write would call this again without end
      layer.tabState = state;
      layer.dataset.rev = String(d.revision);
      paint(layer, n, shown, z);
    }
  }
  hooks.draw = draw;

  function paint(layer, n, shown, z) {
    // an icon is kept from one drawing to the next: it may have the focus, or the mouse over it
    const old = new Map([...layer.querySelectorAll(".tab-tag")].map((b) => [b.dataset.index, b]));
    layer.querySelectorAll(".tab-hl").forEach((h) => h.remove());
    for (const { t, label, at, on } of shown) {
      const key = String(t.index);
      const tag = old.get(key) || makeTag(n, t.index);
      old.delete(key);
      tag.setAttribute("aria-label", label);
      tag.title = at.text ? "" : label;
      tag.classList.toggle("on", on);
      tag.style.cssText = "left:" + at.x.toFixed(1) + "px;top:" + at.y.toFixed(1) + "px;height:" + at.size.toFixed(1) +
        "px;font-size:" + fontOf(at.size) + "px;gap:" + Math.round(at.size * 8 / TILE) + "px";
      const svg = tag.firstChild, words = tag.lastChild;
      svg.setAttribute("width", at.size.toFixed(1));
      svg.setAttribute("height", at.size.toFixed(1));
      words.textContent = label;
      words.hidden = !at.text;
      if (!tag.isConnected) layer.appendChild(tag);
      if (on) {
        const hl = document.createElement("div");
        hl.className = "tab-hl";
        const [x0, y0, x1, y1] = t.bbox.map((v) => v * z);
        hl.style.cssText = "left:" + (x0 - 4) + "px;top:" + (y0 - 4) + "px;width:" + (x1 - x0 + 8) + "px;height:" + (y1 - y0 + 8) + "px";
        layer.insertBefore(hl, layer.firstChild);
      }
    }
    for (const gone of old.values()) gone.remove();
  }

  function makeTag(page, index) {
    const tag = document.createElement("button");
    tag.type = "button";
    tag.className = "tab-tag";
    tag.dataset.index = String(index);
    tag.setAttribute("aria-haspopup", "menu");
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(SVG, "use");
    use.setAttribute("href", "#tab-tile");
    svg.appendChild(use);
    tag.append(svg, document.createElement("span"));
    const light = () => { if (!menuOf && tag.matches(":hover, :focus-visible")) { hot = { page, index }; draw(); } };
    const leave = () => {
      if (menuOf || !hot || hot.page !== page || hot.index !== index) return;
      if (tag.matches(":hover, :focus-visible")) return;
      hot = null;
      draw();
    };
    tag.addEventListener("mouseenter", light);
    tag.addEventListener("focus", light);
    tag.addEventListener("mouseleave", () => setTimeout(leave, 0));
    tag.addEventListener("blur", () => setTimeout(leave, 0));
    // the icon is not the page: no selection starts there, no page becomes the current one
    for (const type of ["mousedown", "mouseup", "dblclick"]) tag.addEventListener(type, (e) => e.stopPropagation());
    let shut = false;   // this press has closed the menu of this very icon: its click opens nothing
    tag.addEventListener("mousedown", () => { shut = !!justClosed && justClosed.page === page && justClosed.index === index; });
    tag.addEventListener("contextmenu", (e) => {   // step 99: the right click opens the same menu
      e.preventDefault();
      e.stopPropagation();
      if (!menuOf || menuOf.page !== page || menuOf.index !== index) openMenu(tag, page, index).catch((err) => console.error(err));
    });
    tag.addEventListener("click", (e) => {
      e.stopPropagation();
      if (shut && e.detail) { shut = false; return; }
      openMenu(tag, page, index).catch((err) => console.error(err));
    });
    return tag;
  }

  // What stays coloured without a menu: the table of the icon under the mouse, or with the focus
  // of the keyboard (the focus that a click leaves there says nothing).
  function settle() {
    if (menuOf) return;
    const tag = sel.active() ? viewer.querySelector(".tab-tag:hover, .tab-tag:focus-visible") : null;
    hot = tag ? { page: Number(tag.closest(".page-slot").dataset.page), index: Number(tag.dataset.index) } : null;
    draw();
  }

  let justClosed = null;   // the icon whose menu the press under way has closed
  hooks.closed = () => {
    if (!menuOf) return;
    justClosed = menuOf;
    menuOf = null;
    // the focus goes back to the icon after this
    setTimeout(() => { justClosed = null; settle(); }, 0);
  };

  // The tool comes or goes: no mouse event says that a hidden icon is not under the mouse any more.
  hooks.tool = (on) => {
    if (on) { draw(); return; }
    hot = null;
    viewer.querySelectorAll(".tab-layer").forEach((layer) => layer.remove());
  };

  // ---- the menu ------------------------------------------------------------------------------

  const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  // Does the table hold on one page? Asks what is not known yet, ``wait`` ms at most. 1: it
  // does; 2: it has other pages; 0: not known in time (the copy finds it by itself).
  async function partsOf(n, t, wait) {
    const answer = () => {
      const { pieces, complete } = chainOf(n, t.index);
      return pieces.length > 1 ? 2 : complete ? 1 : 0;
    };
    if (answer()) return answer();
    const asks = [n, n - 1].filter((p) => p >= 0 && !links.has(p))
      .map((p) => askLink(p, (path) => Editor.api(path, { quiet: true, background: true })));  // may read pictures
    await Promise.race([Promise.all(asks), pause(wait)]);
    if (asks.length) draw();
    return answer();
  }

  async function openMenu(tag, page, index) {
    if (menuOf && menuOf.page === page && menuOf.index === index) { sel.closeMenu(true); return; }
    sel.closeMenu(false);
    const t = (tables.get(page) || []).find((x) => x.index === index);
    if (!t) return;
    const still = sel.ask();
    hot = { page, index };
    draw();
    tag.classList.add("wait");
    const parts = await partsOf(page, t, 1500);
    tag.classList.remove("wait");
    if (!still() || !sel.active() || !tag.isConnected) { settle(); return; }
    tag.focus({ preventScroll: true });   // where the focus comes back to
    sel.opening("Tableau");
    sel.entry("Copier le tableau entier", "form", () => copyWhole(page, t));
    if (parts === 2) sel.entry("Copier le tableau de cette page", "pages", () => copyPage(t));
    sel.entry("Copier le tableau en entier en texte", "text", () => copyWhole(page, t, true));
    sel.separator();
    sel.entry("Enregistrer pour Excel…", "save", () => saveWhole(page, t, "xlsx"));
    sel.entry("Enregistrer en CSV…", "save", () => saveWhole(page, t, "csv"));
    if (hooks.reread) hooks.reread(page, t);   // step 99, ia_tableau.js
    menuOf = hot = { page, index };   // the mouse may have gone over another icon meanwhile
    draw();
    const box = tag.getBoundingClientRect();
    sel.show(box.left, box.bottom + 4);
  }

  // ---- what the menu does --------------------------------------------------------------------

  const note = document.createElement("div");
  note.className = "sel-reading tab-note";
  note.setAttribute("role", "status");
  note.hidden = true;
  document.getElementById("zoom-pill").parentNode.appendChild(note);

  // step 91: the page being read, and « Arrêter », which ends the reading at once
  const noteText = document.createElement("span");
  const halt = document.createElement("button");
  halt.type = "button";
  halt.textContent = "Arrêter";
  halt.addEventListener("click", () => {
    halt.disabled = true;
    Editor.api("/api/tableaux/stop", { method: "POST", quiet: true, background: true }).catch(() => { halt.disabled = false; });
  });
  note.append(noteText, halt);
  const READING = "Lecture du tableau entier";

  const FAILED = "Le tableau n'a pas pu être lu en entier : réessayez dans un instant.";

  // A long work on the whole table, said after a moment.
  async function told(work) {
    let over = false;
    const timer = setTimeout(async () => {
      noteText.textContent = READING + "…";
      halt.disabled = false;
      note.hidden = false;
      while (!over) {
        try {
          const now = await Editor.api("/api/tableaux/progress", { quiet: true, background: true });
          if (!over && now.page !== null) noteText.textContent = READING + "\u00a0: page " + (now.page + 1) + "…";
        } catch (e) { /* the work itself says what fails */ }
        await pause(400);
      }
    }, 600);
    try {
      return await work();
    } catch (err) {
      if (err && err.code === "tables_stopped") {
        Editor.notify("info", "Lecture du tableau arrêtée.");
      }
      throw err;   // an ApiError: the menu says nothing more
    } finally {
      over = true;
      clearTimeout(timer);
      note.hidden = true;
      noteText.textContent = "";
    }
  }

  function fetchWhole(n, t) {
    return Editor.api("/api/tableaux/whole/" + n + "/" + t.index + "?rev=" + sel.revision(), { quiet: true, background: true });
  }

  const copied = (count, lost = "") => Editor.notify(lost ? "warning" : "success",
    (count > 1 ? "Tableau copié, " + count + " pages" : "Tableau copié") + (lost ? "\u00a0: " + lost + "." : "."));

  function copyWhole(n, t, textOnly = false) {
    const { pieces, complete } = chainOf(n, t.index);
    const payload = (table) => {
      const parts = sel.tableParts(table);
      return textOnly ? { text: parts.text } : parts;
    };
    if (complete && pieces.length === 1) return sel.copyPayload(payload(t)).then(() => copied(1, unreadOf([t.rows])));
    return told(async () => {
      // the clipboard is asked during the gesture, what it holds comes once the table is read
      const whole = fetchWhole(n, t);
      const parts = whole.then(payload);
      const blob = (key, type) => parts.then((p) => new Blob([p[key]], { type }));
      const kinds = { "text/plain": blob("text", "text/plain") };
      if (!textOnly) kinds["text/html"] = blob("html", "text/html");
      Object.values(kinds).forEach((p) => p.catch(() => {}));
      try {
        await sel.writeClipboard(kinds);
      } catch (e) {
        await sel.copyPayload(await parts);
      }
      const all = await whole;
      copied(all.pieces.length, unreadOf([all.rows]));
    }).catch((err) => {
      if (err && err.code === "tables_stopped") return;
      console.error(err);
      Editor.notify("error", FAILED);
    });
  }

  function copyPage(t) {
    return sel.copyPayload(sel.tableParts(t)).then(() => {
      const lost = unreadOf([t.rows]);
      Editor.notify(lost ? "warning" : "success", "Tableau de cette page copié" + (lost ? "\u00a0: " + lost + "." : "."));
    });
  }

  function saveWhole(n, t, format) {
    const first = chainOf(n, t.index).pieces[0];
    const name = data.get(n) ? data.get(n).name : "document";
    const rev = sel.revision();
    const suggested = name + "_page" + (first.page + 1) + "_tableau" + first.index + "." + format;
    return sel.saveAs(suggested, "/api/selection/save-table",
      { page: n, index: t.index, revision: rev, whole: true, format },
      "/api/tableaux/file/" + n + "/" + t.index + "." + format + "?rev=" + rev, "Tableau enregistré", told).then((done) => {
      const lost = done ? unreadOf(rowsOf(n, t)) : "";
      if (lost) Editor.notify("warning", "Dans le tableau enregistré, " + lost + ".");
    });
  }

  Object.assign(hooks, { parts: partsOf, copyWhole, copyPage, saveWhole });
  sel.placeSoon();
})();
