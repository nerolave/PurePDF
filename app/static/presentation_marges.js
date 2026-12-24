/*
 * presentation_marges.js: the comments in the margins of « Présentation » (F5), the version A of the
 * mock-up chosen by the user on 2026-12-24.
 *
 * presentation.js owns the mode, its bar and its gestures; this file draws, once the button « Afficher
 * les commentaires » or V asks for them:
 *   - one card per comment beside its row of pages, at the height of its place, on the side of its page
 *     (two pages) or the nearest side (one page). Cards of one side never overlap: a full side slides
 *     up along its row, then runs past its bottom, beyond the widest page so that it covers none;
 *   - one line per card, plain in the margin, dotted over the page, whole for the card chosen or under
 *     the mouse; it stands for the icon annoter.js puts in the margin of a commented passage.
 * room() tells presentation.js the width the zoom and the padding of the pages leave on each side.
 *
 * The texts come from annoter.js (Editor.annoter), with its event « editor-annotations » at each
 * reading; between two readings the last cards stay. A private note shows its text only once its card
 * is pressed in this presentation, even unlocked before in the editor: others may look at the screen.
 * Nothing here changes the document.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const viewer = document.getElementById("viewer");
  if (!Editor || !Editor.presentation || !viewer) return;

  const KEY = "marges-commentaires";
  const LINE = 30;          // the width of the line between a card and the page
  const EDGE = 14;          // between a card and the edge of the screen
  const GAP = 10;           // between two cards
  const HEAD = 20;          // where the line leaves the card, from its top
  const TOP = 40;           // the top and the bottom of the screen a place shown stays out of: the bar
  const BOTTOM = 100;
  const PER_PAGE = 200;     // as the icons of annoter.js: a file of anyone may hold thousands
  const TEXT = 4000;        // characters of a comment shown, as its card in the editor
  const SVG_NS = "http://www.w3.org/2000/svg";

  const style = document.createElement("style");
  style.textContent = `
html:not(.e81-on) .marge-layer{display:none}
html.e81-on #page-column{padding-left:var(--marge,0px);padding-right:var(--marge,0px)}
html.e81-on .marge-on .annot-margin{display:none}
html.e81-on #stage:not(.e89-laser-on):not(.e89-mark-on):not(.e89-comment-on) #viewer .annot-pin{pointer-events:auto}
html.e81-on #stage:not(.e81-idle):not(.e89-drag) #viewer :is(.marge-card,.marge-card *){cursor:pointer!important}
html.e81-on #stage:not(.e81-idle):not(.e89-drag):not(.e89-laser-on):not(.e89-mark-on):not(.e89-comment-on) #viewer :is(.annot-pin,.annot-pin *){cursor:pointer!important}
.marge-layer{position:absolute;left:0;top:0;width:0;height:0;z-index:3;text-align:left;
  --marge-fond:var(--chrome-2);--marge-texte:var(--text);--marge-gris:var(--muted);--marge-bord:var(--line);--marge-trait:var(--accent-ink);--marge-halo:var(--accent-soft)}
.e89-noir .marge-layer{--marge-fond:var(--e89-fond);--marge-texte:var(--e89-encre);--marge-gris:color-mix(in srgb,var(--e89-encre) 72%,var(--e89-fond));--marge-bord:var(--e89-bord);--marge-trait:var(--annot-blue);--marge-halo:color-mix(in srgb,var(--annot-blue) 30%,transparent)}
.marge-card{position:absolute;display:block;height:auto;min-height:0;padding:9px 12px 11px;border:0;border-radius:var(--r-lg);background:var(--marge-fond);color:var(--marge-texte);
  box-shadow:inset 0 0 0 1px var(--marge-bord);font-size:13.5px;line-height:1.45;text-align:left;white-space:normal}
.marge-card:hover{background:var(--marge-fond);box-shadow:inset 0 0 0 1px var(--marge-trait)}
.marge-card.is-on{box-shadow:inset 0 0 0 1.5px var(--marge-trait),0 0 0 3px var(--marge-halo)}
.marge-card:focus-visible{outline:2px solid var(--marge-trait);outline-offset:2px}
.marge-head{display:flex;align-items:center;gap:6px;margin-bottom:3px;font-size:12px;color:var(--marge-gris)}
.marge-head .ic{flex:none;width:15px;height:15px}
.marge-head span{min-width:0;overflow-wrap:anywhere}
.marge-text{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;overflow:hidden;overflow-wrap:anywhere;white-space:pre-wrap}
.marge-card.is-on .marge-text{display:block}
.marge-shut{font-style:italic;color:var(--marge-gris)}
.marge-more{position:absolute;font-size:12.5px;line-height:1.4;color:var(--marge-gris)}
.marge-foot{position:absolute;left:0;width:1px;height:1px}
.marge-lines{position:absolute;left:0;top:0;width:1px;height:1px;overflow:visible;pointer-events:none}
.marge-lines path{fill:none;stroke:var(--marge-trait);stroke-width:1.5;opacity:.8}
.marge-lines .marge-over{stroke:var(--annot-note);stroke-dasharray:3 4;opacity:.45}
.marge-lines circle{fill:var(--annot-note);opacity:.8}
.marge-lines .is-on path{stroke-width:2.25;stroke-dasharray:none;opacity:1}
.marge-lines .is-on circle{opacity:1}
.marge-count{position:absolute;top:-3px;right:-4px;min-width:16px;height:16px;padding:0 4px;border-radius:8px;background:var(--annot-note);color:var(--e89-encre);
  font-size:11px;font-weight:600;line-height:16px;text-align:center;box-sizing:border-box}
#e89-bar .e89-b[data-act=notes]{position:relative}
`;
  document.head.appendChild(style);

  const layer = document.createElement("div");
  layer.className = "marge-layer";
  const lines = document.createElementNS(SVG_NS, "svg");
  lines.setAttribute("class", "marge-lines");
  lines.setAttribute("aria-hidden", "true");
  const foot = document.createElement("i");   // the room below the last card, when it ends under the last page
  foot.className = "marge-foot";
  foot.hidden = true;
  layer.append(lines, foot);
  viewer.appendChild(layer);

  let wanted = false;
  try { wanted = localStorage.getItem(KEY) === "1"; } catch (e) { /* no storage: hidden */ }
  let list = [];             // the last comments read, those shown
  let source = null;         // what annoter.js gave it from: the same array until its next reading
  let built = null;          // the list the cards were built from
  let cards = new Map();     // id -> {it, node, text}
  let extra = new Map();     // page -> the line that tells the comments left out
  let chosen = null;         // id of the card chosen
  let asked = new Set();     // the private notes pressed during this presentation
  let rows = [];             // the rows of pages of the last placing

  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };

  // the comments of the revision shown; while they are read again, those known before
  function read() {
    const now = Editor.annoter && Editor.annoter.items();
    if (now && now !== source) { source = now; list = now.filter((it) => it.comment); }
    return list;
  }

  const shown = () => wanted && Editor.presentation.active() && read().length > 0;
  const widthOfCard = () => Math.round(Math.min(316, Math.max(136, viewer.clientWidth * 0.19 - EDGE)));
  const room = () => (shown() ? widthOfCard() + LINE + EDGE : 0);

  // ---- the cards ----------------------------------------------------------------------------

  function write(card) {
    const { it, text } = card;
    const known = it.private && !asked.has(it.id) ? null : Editor.annoter.textOf(it);
    text.classList.toggle("marge-shut", known === null);
    text.textContent = known === null ? "Note privée\u00a0: cliquez pour la lire"
      : (known.length > TEXT ? known.slice(0, TEXT) + "…" : known) || "(sans texte)";
  }

  function build() {
    if (built === list) return;
    const focus = document.activeElement && layer.contains(document.activeElement) ? document.activeElement.dataset.id : null;
    for (const { node } of cards.values()) node.remove();
    for (const node of extra.values()) node.remove();
    cards = new Map();
    extra = new Map();
    const count = new Map();
    for (const it of list) {
      const n = (count.get(it.page) || 0) + 1;
      count.set(it.page, n);
      if (n > PER_PAGE) continue;
      const node = el("button", "marge-card");
      node.type = "button";
      node.dataset.id = it.id;
      const head = el("span", "marge-head");
      const by = [it.author, Editor.annoter.dateOf(it.modified || it.created)].filter(Boolean).join(", ");
      const who = el("span", "", by || "Page " + (it.page + 1));
      who.dir = "auto";
      head.append(Editor.icon(it.private ? "lock" : "comment"));
      if (by) head.append(el("span", "sr-only", "Page " + (it.page + 1) + ", "));
      head.append(who);
      const text = el("span", "marge-text");
      text.dir = "auto";
      node.append(head, text);
      if (it.id === chosen) { node.classList.add("is-on"); node.setAttribute("aria-current", "true"); }
      const card = { it, node, text };
      write(card);
      cards.set(it.id, card);
      layer.appendChild(node);
    }
    for (const [page, n] of count) {
      if (n <= PER_PAGE) continue;
      const left = n - PER_PAGE;
      const node = el("p", "marge-more", left + (left > 1 ? " autres commentaires" : " autre commentaire") + " sur cette page\u00a0: la tâche « Annoter » les montre tous");
      extra.set(page, node);
      layer.appendChild(node);
    }
    built = list;
    if (chosen && !cards.has(chosen)) chosen = null;
    if (focus && cards.has(focus)) cards.get(focus).node.focus({ preventScroll: true });
  }

  function clear() {
    for (const { node } of cards.values()) node.remove();
    for (const node of extra.values()) node.remove();
    layer.querySelectorAll(".annot-flash").forEach((n) => n.remove());
    lines.replaceChildren();
    foot.hidden = true;
    cards = new Map();
    extra = new Map();
    built = null;
  }

  // ---- where they go ------------------------------------------------------------------------

  // the pages in the layer, which scrolls with them: {left, top, width, height, s: pixels per point}
  function pagesNow() {
    const o = layer.getBoundingClientRect();
    return [...viewer.querySelectorAll("#page-column > .page-slot")].map((slot, n) => {
      const r = slot.getBoundingClientRect();
      return { left: r.left - o.left, top: r.top - o.top, width: r.width, height: r.height, s: r.width / Editor.state.doc.pages[n].width };
    });
  }

  // the first line of a commented passage, else the whole mark, in points: [x0, y0, x1, y1]
  function firstLine(it) {
    const flat = (it.boxes || []).filter((b) => Math.abs(b[4] % 360) < 1);
    if (!flat.length || flat.length !== it.boxes.length) return it.rect;
    const top = flat.reduce((a, b) => (b[1] < a[1] ? b : a));
    const line = flat.filter((b) => Math.abs(b[1] - top[1]) < top[3] / 2);
    return [Math.min(...line.map((b) => b[0])), top[1], Math.max(...line.map((b) => b[0] + b[2])), top[1] + top[3]];
  }

  // the place of a comment, in pixels of the layer; `y` is where its line arrives
  function spot(it, page) {
    const passage = it.kind !== "note" && !!(it.boxes && it.boxes.length);
    const [x0, y0, x1, y1] = passage ? firstLine(it) : it.rect;
    const air = it.kind === "note" ? 7 : 0;
    return { x0: page.left + x0 * page.s - air, x1: page.left + x1 * page.s + air,
             y: page.top + (passage ? y1 : (y0 + y1) / 2) * page.s };
  }

  // the tops of the cards of one side of a row, in the order of their places: none over another one,
  // each as near as it can be to its place, the last ones past the bottom only when the side is full
  function stack(pile, from, to) {
    let next = from;
    for (const c of pile) { c.top = Math.max(c.at.y - HEAD, next); next = c.top + c.height + GAP; }
    let limit = to + GAP;
    for (const c of [...pile].reverse()) { c.top = Math.min(c.top, limit - c.height - GAP); limit = c.top; }
    next = from;
    for (const c of pile) { c.top = Math.max(c.top, next); next = c.top + c.height + GAP; }
    const on = pile.find((c) => c.it.id === chosen);
    return on ? nearIts(on, pile, from, next) : next;
  }

  // The card chosen, too far down a full side to be on the screen with its place, goes beside it: the
  // others run around it until another one is chosen.
  function nearIts(on, pile, from, end) {
    if (on.top - on.at.y + Math.min(on.height, viewer.clientHeight / 2) < viewer.clientHeight - TOP - BOTTOM) return end;
    on.top = Math.max(from, on.at.y - HEAD);
    const under = on.top + on.height + GAP;
    let next = from;
    for (const c of pile) {
      if (c === on) continue;
      c.top = Math.max(c.at.y - HEAD, next);
      if (c.top < under && c.top + c.height + GAP > on.top) c.top = under;
      next = c.top + c.height + GAP;
    }
    return Math.max(next, under);
  }

  function place(all) {
    if (all) layer.querySelectorAll(".annot-flash").forEach((n) => n.remove());   // the pages moved under it
    rows = all || rows;
    document.getElementById("stage").classList.toggle("marge-on", shown());
    if (!shown()) { clear(); return; }
    build();
    const pages = pagesNow();
    if (pages.length !== Editor.state.doc.pages.length) return;   // the pages come back with a next change
    const width = widthOfCard();
    for (const { node } of cards.values()) node.style.width = width + "px";
    for (const node of extra.values()) node.style.width = width + "px";
    // every height is read at once, then every place written: one layout for all the cards
    const byPage = new Map();
    for (const card of cards.values()) {
      const page = pages[card.it.page];
      if (!page) continue;
      card.height = card.node.offsetHeight;
      card.at = spot(card.it, page);
      if (!byPage.has(card.it.page)) byPage.set(card.it.page, []);
      byPage.get(card.it.page).push(card);
    }
    const low = { left: -Infinity, right: -Infinity };   // the bottom of the last card of each side
    const ends = { left: Math.min(...pages.map((p) => p.left)), right: Math.max(...pages.map((p) => p.left + p.width)) };
    for (const row of rows) {
      const first = pages[row.pages[0]], last = pages[row.pages[row.pages.length - 1]];
      if (!first || !last) continue;
      const bottom = Math.max(...row.pages.map((n) => pages[n].top + pages[n].height));
      const piles = { left: [], right: [] };
      const middle = (Editor.presentation.columns() - 1) / 2;
      row.pages.forEach((n, i) => {
        for (const card of byPage.get(n) || []) {
          const centre = ((card.at.x0 + card.at.x1) / 2 - pages[n].left) / pages[n].width;
          card.side = i < middle || (i === middle && centre <= 0.55) ? "left" : "right";
          piles[card.side].push(card);
        }
      });
      for (const side of ["left", "right"]) {
        const pile = piles[side].sort((a, b) => a.at.y - b.at.y);
        if (!pile.length) continue;
        low[side] = stack(pile, Math.max(low[side], first.top), bottom);
        const x = side === "left" ? ends.left - LINE - width : ends.right + LINE;
        for (const card of pile) {
          card.edge = ends[side];
          card.border = side === "left" ? first.left : last.left + last.width;
          card.node.style.left = x + "px";
          card.node.style.top = card.top + "px";
        }
      }
      for (const n of row.pages) {
        const more = extra.get(n);
        if (!more) continue;
        const side = low.left > low.right ? "left" : "right";
        more.style.left = (side === "left" ? ends.left - LINE - width : ends.right + LINE) + "px";
        more.style.top = low[side] + "px";
        low[side] += more.offsetHeight + GAP;
      }
    }
    // the last card can be read above the bar, like the last page
    const lowest = Math.max(low.left, low.right);
    foot.style.top = Math.max(0, lowest + BOTTOM - GAP) + "px";
    foot.hidden = lowest + BOTTOM - GAP <= Math.max(...pages.map((p) => p.top + p.height));
    draw();
  }

  function draw() {
    const all = [];
    for (const card of cards.values()) {
      if (card.side === undefined) continue;
      const left = card.side === "left";
      const width = card.node.offsetWidth, x = card.node.offsetLeft + (left ? width : 0), y = card.top + HEAD;
      const at = left ? card.at.x0 : card.at.x1, half = (x + card.edge) / 2;
      const g = document.createElementNS(SVG_NS, "g");
      g.dataset.id = card.it.id;
      const margin = document.createElementNS(SVG_NS, "path");
      margin.setAttribute("d", "M" + x + " " + y + "C" + half + " " + y + " " + half + " " + card.at.y + " " + card.edge + " " + card.at.y + "H" + card.border);
      const over = document.createElementNS(SVG_NS, "path");
      over.setAttribute("class", "marge-over");
      over.setAttribute("d", "M" + card.border + " " + card.at.y + "H" + at);
      const end = document.createElementNS(SVG_NS, "circle");
      end.setAttribute("cx", at);
      end.setAttribute("cy", card.at.y);
      end.setAttribute("r", "3.5");
      g.append(margin, over, end);
      all.push(g);
    }
    lines.replaceChildren(...all);
    light(chosen);
  }

  function light(id) {
    for (const g of lines.children) g.classList.toggle("is-on", g.dataset.id === id);
  }

  // ---- from a card to its place, and back ---------------------------------------------------

  // the card chosen shows its whole text: those below it move
  function mark(id) {
    chosen = id;
    for (const { it, node } of cards.values()) {
      node.classList.toggle("is-on", it.id === id);
      if (it.id === id) node.setAttribute("aria-current", "true"); else node.removeAttribute("aria-current");
    }
    place();
  }

  // the place shown on the screen, above the bar, and ringed for a moment
  function goTo(card) {
    const page = pagesNow()[card.it.page];
    if (!page) return;
    const [x0, y0, x1, y1] = card.it.rect.map((v) => v * page.s);
    const top = page.top + y0, bottom = page.top + y1, left = page.left + x0, right = page.left + x1;
    const to = {}, seen = viewer.clientHeight - TOP - BOTTOM;
    // the place and its card, or its first lines when it is longer than the screen
    const from = Math.min(top, card.top), end = Math.max(bottom, Math.min(card.top + card.height, from + seen));
    const both = end - from <= seen, low = both ? end : bottom, high = both ? from : top;
    if (high < viewer.scrollTop + TOP || low > viewer.scrollTop + viewer.clientHeight - BOTTOM) {
      to.top = Math.max(0, Math.min(high - TOP, Math.max(top - viewer.clientHeight / 3, low - viewer.clientHeight + BOTTOM)));
    }
    if (left < viewer.scrollLeft || right > viewer.scrollLeft + viewer.clientWidth) to.left = Math.max(0, (left + right - viewer.clientWidth) / 2);
    if ("top" in to || "left" in to) {
      viewer.scrollTo({ ...to, behavior: matchMedia("(prefers-reduced-motion:reduce)").matches ? "auto" : "smooth" });
    }
    layer.querySelectorAll(".annot-flash").forEach((n) => n.remove());
    const ring = el("div", "annot-flash");
    ring.style.cssText = "left:" + (left - 4) + "px;top:" + (top - 4) + "px;width:" + (right - left + 8) + "px;height:" + (bottom - top + 8) + "px";
    layer.appendChild(ring);
    setTimeout(() => ring.remove(), 2200);
  }

  async function press(node) {
    const card = cards.get(node.dataset.id);
    if (!card) return;
    const { it } = card;
    if (it.private) {
      if (Editor.annoter.textOf(it) === null) await Editor.annoter.unlock();
      if (!shown()) return;   // the mode ended behind the question
      // the password may have opened other notes only: this one is asked again at the next press
      if (Editor.annoter.textOf(it) === null) return;
      asked.add(it.id);
    }
    const now = cards.get(it.id);   // built again meanwhile
    if (!now) return;
    write(now);
    mark(it.id);
    goTo(now);
  }

  // the comment under a point of the screen: its bubble, else its passage
  function at(x, y) {
    if (!Editor.state.doc) return null;
    for (const pin of viewer.querySelectorAll(".annot-pin")) {
      const r = pin.getBoundingClientRect();
      if (r.width && x >= r.left - 4 && x <= r.right + 4 && y >= r.top - 4 && y <= r.bottom + 4) return pin.dataset.id;
    }
    const o = layer.getBoundingClientRect(), pages = pagesNow();
    let best = null, least = Infinity;   // a passage inside another one: the smallest
    for (const it of read()) {
      const page = pages[it.page];
      if (it.kind === "note" || !page) continue;
      const px = (x - o.left - page.left) / page.s, py = (y - o.top - page.top) / page.s;
      const flat = (it.boxes || []).length && it.boxes.every((b) => Math.abs(b[4] % 360) < 1);
      const zones = flat ? it.boxes.map((b) => [b[0], b[1], b[0] + b[2], b[1] + b[3]]) : [it.rect];
      if (zones.some(([x0, y0, x1, y1]) => px >= x0 && px <= x1 && py >= y0 && py <= y1)) {
        const area = zones.reduce((sum, [x0, y0, x1, y1]) => sum + (x1 - x0) * (y1 - y0), 0);
        if (area < least) { least = area; best = it.id; }
      }
    }
    return best;
  }

  // the card of a comment, brought on the screen (a full side sends it far from its place)
  function choose(id) {
    if (!cards.has(id)) return;
    mark(id);
    cards.get(id).node.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  layer.addEventListener("mouseover", (e) => {
    const card = e.target.closest(".marge-card");
    if (card) light(card.dataset.id);
  });
  layer.addEventListener("mouseout", () => light(chosen));

  Editor.on("open", () => { list = []; source = null; chosen = null; asked = new Set(); clear(); });

  Editor.presentation.margins = {
    room, place, press, at, choose,
    wanted: () => wanted,
    count: () => read().length,
    cardOf: (node) => (node && node.closest ? node.closest(".marge-card") : null),
    // in the order of the screen: the one the keyboard follows
    cards: () => [...cards.values()].sort((a, b) => a.top - b.top).map((c) => c.node),
    want(on) {
      wanted = on;
      try { localStorage.setItem(KEY, on ? "1" : "0"); } catch (e) { /* kept for this page only */ }
      if (!on) chosen = null;
    },
    drop: () => { if (chosen) mark(null); },
    // the end of the mode: no text of a comment stays, a private note is asked again
    leave() { chosen = null; asked = new Set(); clear(); document.getElementById("stage").classList.remove("marge-on"); },
  };
})();
