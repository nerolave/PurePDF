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
 *
 * Step 99-notes (mock-up accepted on 2026-12-25):
 *   - the same cards in the window of the editor, asked by the bar of the bottom (vue_commentaires.js):
 *     the margins are then the side padding of #viewer, that every fit to the width already leaves out;
 *     the page gives way once (relay()) and takes its zoom back when they are hidden;
 *   - a card has the colour of its author (Editor.annoter.hueOf), his initial, an importance;
 *   - it is dragged up, down or to the other margin, its line following (hold()); its place is kept in
 *     the file: {side, points of the page below the height it would have}. A card placed by hand keeps
 *     its height, the others go around it (around());
 *   - its text is changed inside it (edit()), its menu is Editor.annoter.noteMenu.
 * They are shown or not in the editor and in « Présentation » alike: one setting, commentaires_affiches
 * (options.js), kept from a start to the next and told to the other tabs. While « Présenter » is the mode
 * of the presentation, no card changes (refusal(), menuFor()).
 * In « Présentation » presentation.js catches every event: owns() and ownsKey() tell it those of this
 * file, key() the keys of a card. The changes go by Editor.annoter.act, which counts them there.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const viewer = document.getElementById("viewer");
  if (!Editor || !Editor.presentation || !viewer) return;

  const SETTING = "commentaires_affiches";
  const PAGE_LEFT = 480;    // the page area keeps this between two margins, else the right one alone
  const PAGE_LEAST = 220;   // and this when a card was put in the left one by hand
  const STEP = 24;          // Alt and an arrow, in pixels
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
html.e81-on #page-column{padding-left:var(--marge,0px);padding-right:var(--marge,0px)}
html:not(.e81-on) .marge-doc #viewer{padding-left:var(--marge-g);padding-right:var(--marge-d)}
.marge-on .annot-margin{display:none}
html.e81-on #sel-menu{z-index:2147483600}
html.e81-on #stage:not(.e89-laser-on):not(.e89-mark-on):not(.e89-comment-on) #viewer .annot-pin{pointer-events:auto}
html.e81-on #stage:not(.e81-idle):not(.e89-drag) #viewer :is(.marge-card,.marge-card *),.marge-card{cursor:grab!important}
html.e81-on #stage:not(.e89-edit):not(.e81-idle):not(.e89-drag) #viewer :is(.marge-card,.marge-card *){cursor:pointer!important}
#stage:not(.e81-idle) #viewer .marge-card.is-held{cursor:grabbing!important}
#stage:not(.e81-idle) #viewer .marge-edit textarea{cursor:text!important}
#stage:not(.e81-idle) #viewer .marge-edit button{cursor:pointer!important}
html.e81-on #stage:not(.e81-idle):not(.e89-drag):not(.e89-laser-on):not(.e89-mark-on):not(.e89-comment-on) #viewer :is(.annot-pin,.annot-pin *){cursor:pointer!important}
.marge-layer{position:absolute;left:0;top:0;width:0;height:0;z-index:3;text-align:left;
  --marge-fond:var(--chrome-2);--marge-texte:var(--text);--marge-gris:var(--muted);--marge-bord:var(--line);--marge-trait:var(--accent-ink);--marge-halo:var(--accent-soft);--marge-ombre:var(--e89-halo-noir)}
.e89-noir .marge-layer{--marge-fond:var(--e89-fond);--marge-texte:var(--e89-encre);--marge-gris:color-mix(in srgb,var(--e89-encre) 72%,var(--e89-fond));--marge-bord:var(--e89-bord);--marge-trait:var(--annot-blue);--marge-halo:color-mix(in srgb,var(--annot-blue) 30%,transparent)}
.marge-card{position:absolute;display:block;height:auto;min-height:0;padding:9px 12px 11px;border:0;border-radius:var(--r-lg);background:var(--marge-fond);color:var(--marge-texte);
  box-shadow:inset 0 0 0 1px var(--marge-bord);font-size:13.5px;line-height:1.45;text-align:left;white-space:normal;user-select:none;box-sizing:border-box}
.marge-card[data-hue]{--marge-fond:var(--hue-fond);--marge-bord:color-mix(in srgb,var(--hue-ink) 50%,var(--hue-fond));--marge-trait:var(--hue-ink);--marge-halo:color-mix(in srgb,var(--hue-ink) 28%,transparent)}
.marge-card:hover{background:var(--marge-fond);box-shadow:inset 0 0 0 1px var(--marge-trait)}
.marge-card.is-on{box-shadow:inset 0 0 0 1.5px var(--marge-trait),0 0 0 3px var(--marge-halo)}
.marge-card:focus-visible{outline:2px solid var(--marge-trait);outline-offset:2px}
.marge-card.is-held{z-index:2;box-shadow:inset 0 0 0 1.5px var(--marge-trait),0 10px 26px var(--marge-ombre)}
.marge-layer.is-moving .marge-card:not(.is-held){transition:top .14s,left .14s}
@media (prefers-reduced-motion:reduce){.marge-layer.is-moving .marge-card:not(.is-held){transition:none}}
.marge-head{display:flex;flex-wrap:wrap;align-items:center;gap:2px 7px;margin-bottom:4px;font-size:12px;color:var(--marge-gris)}
.marge-head .ic{flex:none;width:15px;height:15px}
.marge-head span,.marge-head b{min-width:0;overflow-wrap:anywhere}
.marge-badge{flex:none;width:20px;height:20px;border-radius:50%;background:var(--hue);color:var(--e89-encre);font-size:10.5px;font-style:normal;font-weight:600;line-height:20px;text-align:center;overflow:hidden}
.marge-who{font-weight:600;color:var(--marge-trait)}
.annot-level{padding:1px 7px;border-radius:8px;background:var(--level);color:var(--annot-dark);font-size:11px;font-weight:600;white-space:nowrap}
.marge-head .annot-level{margin-left:auto}
.marge-card.is-edit .marge-text{display:none!important}
.marge-edit{display:block}
.marge-edit textarea{display:block;width:100%;min-height:62px;max-height:40vh;padding:5px 7px;border:1px solid var(--marge-bord);border-radius:6px;background:var(--bg);color:var(--text);font:inherit;resize:none;field-sizing:content;user-select:text;box-sizing:border-box}
.marge-edit textarea:focus-visible{outline:2px solid var(--marge-trait);outline-offset:0}
.marge-edit p{margin:5px 0 0;font-size:12px;color:var(--marge-texte);font-weight:600}
.marge-edit div{display:flex;flex-wrap:wrap;gap:6px;margin-top:7px}
.marge-edit button{min-height:0;height:28px;padding:0 11px;font-size:12.5px}
.marge-text{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:5;overflow:hidden;overflow-wrap:anywhere;white-space:pre-wrap}
.marge-card.is-on .marge-text{display:block}
.marge-shut{font-style:italic;color:var(--marge-gris)}
.marge-more{position:absolute;font-size:12.5px;line-height:1.4;color:var(--marge-gris)}
.marge-foot{position:absolute;left:0;width:1px;height:1px}
.marge-lines{position:absolute;left:0;top:0;width:1px;height:1px;overflow:visible;pointer-events:none}
.marge-lines [data-hue]{--marge-trait:var(--hue-ink)}
.marge-lines [data-hue] .marge-over{stroke:var(--hue)}
.marge-lines [data-hue] circle{fill:var(--hue)}
.marge-lines path{fill:none;stroke:var(--marge-trait);stroke-width:1.5;opacity:.8}
.marge-lines .marge-over{stroke:var(--annot-note);stroke-dasharray:3 4;opacity:.45}
.marge-lines circle{fill:var(--annot-note);opacity:.8}
.marge-lines .is-on path{stroke-width:2.25;stroke-dasharray:none;opacity:1}
.marge-lines .is-on circle{opacity:1}
.marge-count{position:absolute;top:-3px;right:-4px;z-index:1;min-width:16px;height:16px;padding:0 4px;border-radius:8px;background:var(--annot-note);color:var(--e89-encre);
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

  const mode = () => (Editor.presentation.active() ? "f5" : "doc");
  let wanted = !!Editor.reglage && Editor.reglage(SETTING);
  let writing = 0;           // the choices being written: their answers, late, change nothing here
  let list = [];             // the last comments read, those shown
  let source = null;         // what annoter.js gave it from: the same array until its next reading
  let built = null;          // the list the cards were built from
  let cards = new Map();     // id -> {it, node, text}
  let extra = new Map();     // page -> the line that tells the comments left out
  let chosen = null;         // id of the card chosen
  let asked = new Set();     // the private notes pressed during this presentation
  let rows = [];             // the rows of pages of the last placing
  let drawnFor = null;       // the mode the cards were built for
  let held = null;           // the card under the mouse: {id, x, y, dx, dy, px, py, moved, side, left, top}
  let editing = null;        // the text being changed: {id, box, area, error, old, sending}
  let nudged = null;         // the card moved by the keyboard, sent once the keys rest: {id, was, timer}
  let moving = 0;            // the cards glide to their place while one is moved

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

  const shown = () => wanted && !!Editor.state.doc && read().length > 0;
  const widthOfCard = () => Math.round(Math.min(316, Math.max(136, viewer.clientWidth * 0.19 - EDGE)));
  const room = () => (shown() ? widthOfCard() + LINE + EDGE : 0);
  const itemOf = (id) => read().find((it) => it.id === id);

  // ---- the cards ----------------------------------------------------------------------------

  function write(card) {
    const { it, text } = card;
    const known = it.private && mode() === "f5" && !asked.has(it.id) ? null : Editor.annoter.textOf(it);
    text.classList.toggle("marge-shut", known === null);
    text.textContent = known === null ? "Note privée\u00a0: cliquez pour la lire"
      : (known.length > TEXT ? known.slice(0, TEXT) + "…" : known) || "(sans texte)";
  }

  // the head of a card: who, when or the importance; the icon of a comment without a name
  function headOf(it, hue) {
    const head = el("span", "marge-head");
    const when = Editor.annoter.dateOf(it.modified || it.created);
    if (hue) {   // a colour goes with a name that is not blank (hueOf)
      const badge = el("i", "marge-badge", [...it.author.trim()][0].toUpperCase());
      badge.setAttribute("aria-hidden", "true");
      head.append(badge);
    } else head.append(Editor.icon(it.private ? "lock" : "comment"));
    head.append(el("span", "sr-only", "Page " + (it.page + 1) + ", "));
    if (it.author && !it.private) {
      const who = el("b", "marge-who", it.author);
      who.dir = "auto";
      head.append(who);
    }
    if (it.level) {
      const level = el("span", "annot-level", Editor.annoter.levelOf(it));
      level.dataset.level = it.level;
      head.append(level);
      if (when) head.title = when;
    } else if (when) {   // the day alone in the narrow margins of the editor
      head.append(el("span", "marge-when", mode() === "doc" ? when.split(" ")[0] : when));
      head.title = when;
    }
    else if (!it.author) head.append(el("span", "", "Page " + (it.page + 1)));
    return head;
  }

  function build() {
    if (built === list && drawnFor === mode()) return;
    drawnFor = mode();
    const active = document.activeElement;
    const focus = active && layer.contains(active) && active.dataset.id ? active.dataset.id : null;
    const order = focus ? [...cards.values()].sort((a, b) => a.top - b.top).map((c) => c.it.id) : [];
    // the text being written goes from the old card to the new one, with its cursor
    const typing = editing && editing.box.contains(active) ? active : null;
    if (editing) { editing.kept = true; editing.box.remove(); }
    for (const { node } of cards.values()) node.remove();
    for (const node of extra.values()) node.remove();
    cards = new Map();
    extra = new Map();
    const count = new Map();
    for (const it of list) {
      const n = (count.get(it.page) || 0) + 1;
      count.set(it.page, n);
      if (n > PER_PAGE) continue;
      const node = el("div", "marge-card");
      node.setAttribute("role", "button");
      node.setAttribute("aria-haspopup", "menu");
      node.tabIndex = 0;
      node.dataset.id = it.id;
      const hue = Editor.annoter.hueOf(it);
      if (hue) node.dataset.hue = hue;
      const text = el("span", "marge-text");
      text.dir = "auto";
      node.append(headOf(it, hue), text);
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
    if (held && !cards.has(held.id)) held = null;
    if (editing) {
      if (cards.has(editing.id)) {
        openBox();
        if (typing) typing.focus({ preventScroll: true });
        editing.kept = false;
      } else editing = null;
    }
    if (focus) {   // the card deleted gives the focus to the next one
      const next = [focus, ...order.slice(order.indexOf(focus) + 1), ...order.reverse()].find((id) => cards.has(id));
      if (next) cards.get(next).node.focus({ preventScroll: true });
    }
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
    held = editing = null;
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
    if (pile.some((c) => c.fixed)) return around(pile, from, to);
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

  // The same with cards placed by hand: those first, at their height inside the row, then the one
  // chosen, then the others, each in the free room nearest to its place. A side too full for that
  // runs past its bottom.
  function around(pile, from, to) {
    const taken = [];   // {top, end} of the cards placed, in the order of the screen
    const rank = (c) => (held && held.id === c.it.id ? 0 : nudged && nudged.id === c.it.id ? 1 : c.fixed ? 2 : c.it.id === chosen ? 3 : 4);
    for (const c of [...pile].sort((a, b) => rank(a) - rank(b) || a.wish - b.wish)) {
      const wish = Math.max(from, Math.min(c.wish, to - c.height));
      let best = null, least = Infinity, at = taken.length, start = from;
      for (let i = 0; i <= taken.length; i++) {
        const end = i < taken.length ? taken[i].top - GAP : Math.max(to, start + c.height);
        if (end - start >= c.height) {
          const top = Math.max(start, Math.min(wish, end - c.height)), far = Math.abs(top - wish);
          if (far < least) { least = far; best = top; at = i; }
        }
        if (i < taken.length) start = taken[i].end + GAP;
      }
      c.top = best;
      taken.splice(at, 0, { top: best, end: best + c.height });
    }
    return taken[taken.length - 1].end + GAP;
  }

  // the side of a card: under the mouse, the one it was put in, else the nearest one to its place
  function sideOf(card, natural) {
    const side = held && held.moved && held.id === card.it.id ? held.side : card.it.place ? card.it.place[0] : natural;
    return mode() === "doc" && !docRoom().left && !(held && held.moved) ? "right" : side;
  }

  function place(all) {
    if (all) layer.querySelectorAll(".annot-flash").forEach((n) => n.remove());   // the pages moved under it
    rows = all || rows;
    document.getElementById("stage").classList.toggle("marge-on", shown());
    if (!shown()) { clear(); return; }
    build();
    const pages = pagesNow();
    if (pages.length !== Editor.state.doc.pages.length) return;   // the pages come back with a next change
    const doc = mode() === "doc", origin = held && held.moved ? layer.getBoundingClientRect() : null;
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
      card.scale = page.s;
      const off = card.it.place ? card.it.place[1] * page.s : 0;
      card.fixed = Math.abs(off) >= 1;
      card.wish = card.at.y - HEAD + off;
      if (origin && held.id === card.it.id) {
        held.left = held.px - origin.left - held.dx;
        held.top = held.py - origin.top - held.dy;
        card.fixed = true;
        card.wish = held.top;
      }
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
      // the last row of the editor is centred: its own middle, not the one of the columns
      const middle = ((doc ? row.pages.length : Editor.presentation.columns()) - 1) / 2;
      if (origin) held.side = held.left + width / 2 < (first.left + last.left + last.width) / 2 ? "left" : "right";
      row.pages.forEach((n, i) => {
        for (const card of byPage.get(n) || []) {
          const centre = ((card.at.x0 + card.at.x1) / 2 - pages[n].left) / pages[n].width;
          card.side = sideOf(card, i < middle || (i === middle && centre <= 0.55) ? "left" : "right");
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
          card.x = x;
          card.land = card.top;   // where the card under the mouse goes once let go
          if (origin && held.id === card.it.id) { card.x = held.left; card.top = held.top; }
          card.node.style.left = card.x + "px";
          card.node.style.top = card.top + "px";
        }
      }
      for (const n of row.pages) {
        const more = extra.get(n);
        if (!more) continue;
        const side = low.left > low.right && !(doc && !docRoom().left) ? "left" : "right";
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
      const width = widthOfCard(), x = card.x + (left ? width : 0), y = card.top + HEAD;
      const at = left ? card.at.x0 : card.at.x1, half = (x + card.edge) / 2;
      const g = document.createElementNS(SVG_NS, "g");
      g.dataset.id = card.it.id;
      if (card.node.dataset.hue) g.dataset.hue = card.node.dataset.hue;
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
    if (editing && editing.id === it.id) return;
    const now = cards.get(it.id);   // built again meanwhile
    if (!now) return;
    write(now);
    mark(it.id);
    goTo(now);
  }

  // the comment whose bubble is under a point of the screen
  function bubble(x, y) {
    for (const pin of viewer.querySelectorAll(".annot-pin")) {
      const r = pin.getBoundingClientRect();
      if (r.width && x >= r.left - 4 && x <= r.right + 4 && y >= r.top - 4 && y <= r.bottom + 4) return pin.dataset.id;
    }
    return null;
  }

  // the comment under a point of the screen: its bubble, else its passage
  function at(x, y) {
    if (!Editor.state.doc) return null;
    const pin = bubble(x, y);
    if (pin) return pin;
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

  // ---- step 99-notes: the margins of the window of the editor ------------------------------

  let kept = null;           // the zoom to give back: {zoom, onePage, now: the one the margins gave}
  let given = "";            // the paddings written
  let fitting = false;       // setZoom called by relay()
  let lastZoom = 0;
  let fresh = false;         // a document just opened: its first zoom (options.js) is no choice made here
  const stage = document.getElementById("stage");

  function docRoom() {
    const each = shown() ? widthOfCard() + LINE + EDGE : 0;
    if (!each) return { left: 0, right: 0 };
    const free = viewer.clientWidth - 2 * each;
    const asked = held && held.moved ? held.wasLeft : read().some((it) => it.place && it.place[0] === "left");
    return { left: free >= PAGE_LEFT || (asked && free >= PAGE_LEAST) ? each : 0, right: each };
  }

  function docRows() {
    const out = [];
    viewer.querySelectorAll("#page-column > .page-slot").forEach((slot, i) => {
      const last = out[out.length - 1];
      if (last && Math.abs(last.top - slot.offsetTop) < 1) last.pages.push(i);
      else out.push({ top: slot.offsetTop, pages: [i] });
    });
    return out;
  }

  // The page gives way to the margins, or takes its zoom back; then the cards are placed.
  let fitted = { room: "", ok: true };   // the widths of the last time, and whether all was in sight
  function relay() {
    if (mode() !== "doc") return;
    const doc = Editor.state.doc, r = docRoom(), want = r.right ? r.left + "," + r.right : "";
    if (doc && kept && Math.abs(Editor.state.zoom - kept.now) > 1e-6) kept = fresh ? { ...kept, zoom: Editor.state.zoom, onePage: Editor.state.onePage } : null;
    const widest = doc ? Math.max(...doc.pages.map((p) => p.width)) : 0, room = viewer.clientWidth + "," + widest;
    const less = r.right > 0 && fitted.ok && fitted.room !== room;
    if (doc && (want !== given || kept || fresh || less)) {
      const base = kept || { zoom: Editor.state.zoom, onePage: Editor.state.onePage, cols: 1 };
      if (!kept && r.right && !base.onePage) {
        const row = docRows().find((o) => o.pages.includes(Editor.state.page));
        base.cols = row ? row.pages.length : 1;
      }
      padding(want, r);
      let zoom = base.zoom;
      if (r.right) {
        const style = getComputedStyle(viewer), gap = parseFloat(style.getPropertyValue("--page-gap")) || 0;
        const free = viewer.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 2;
        zoom = Math.min(zoom, (free - (base.cols - 1) * gap - 4) / (base.cols * widest));
      }
      if (Math.abs(zoom - Editor.state.zoom) > 1e-6) {
        fitting = true;
        try { Editor.setZoom(zoom, base.onePage); } finally { fitting = false; }
      }
      kept = zoom < base.zoom - 1e-6 ? { ...base, now: Editor.state.zoom } : null;
    } else if (want !== given) padding(want, r);
    lastZoom = Editor.state.zoom;
    fitted = { room, ok: !doc || !r.right || viewer.scrollWidth <= viewer.clientWidth + 1 };
    if (shown()) place(docRows()); else if (cards.size || stage.classList.contains("marge-on")) place([]);
  }

  function padding(want, r) {
    given = want;
    stage.classList.toggle("marge-doc", !!want);
    // the usual 24 px of the page area on the side without a card
    stage.style.setProperty("--marge-g", Math.max(24, r.left) + "px");
    stage.style.setProperty("--marge-d", Math.max(24, r.right) + "px");
  }

  let soon = 0;
  const relaySoon = () => { if (!soon) soon = requestAnimationFrame(() => { soon = 0; relay(); }); };
  Editor.on("change", () => { if (!fitting) relay(); });
  window.addEventListener("editor-annotations", () => {
    // « Verrouiller les notes privées » changes no comment: their texts go away from the blocks too
    for (const card of cards.values()) if (card.it.private) write(card);
    if (mode() === "doc") { relay(); tellBar(); }
  });
  if (window.ResizeObserver) {
    const watch = new ResizeObserver(() => { if (mode() === "doc" && (shown() || given)) relaySoon(); });
    watch.observe(viewer);
    watch.observe(document.getElementById("page-column"));
  }
  for (const type of ["pointerdown", "wheel", "keydown"]) window.addEventListener(type, () => { fresh = false; }, { capture: true, passive: true });
  const tellBar = () => window.dispatchEvent(new Event("editor-marges"));

  // ---- step 99-notes: a card moved ----------------------------------------------------------

  const tell = (text) => (mode() === "f5" ? Editor.presentation.say(text) : Editor.notify("warning", text + "."));
  // why a comment cannot change, or ""
  const looking = () => mode() === "f5" && !Editor.presentation.editing();
  const LOOKING = "Pour changer un commentaire, passez en « Modifier » (M)";
  const refusal = (it) => (looking() ? LOOKING : !Editor.annoter.allowed() ? Editor.annoter.forbidden : it.locked ? Editor.annoter.locked : "").replace(/\.$/, "");
  const cardAt = (target) => (target instanceof Element ? target.closest(".marge-card") : null);

  function glide() {
    layer.classList.add("is-moving");
    clearTimeout(moving);
    moving = setTimeout(() => layer.classList.remove("is-moving"), 260);
  }

  function hold(e, node) {
    const r = node.getBoundingClientRect();
    held = { id: node.dataset.id, x: e.clientX, y: e.clientY, px: e.clientX, py: e.clientY, dx: e.clientX - r.left, dy: e.clientY - r.top, moved: false,
             finger: !!e.byFinger, wasLeft: docRoom().left > 0 };
  }

  let frame = 0;
  function follow() {
    frame = 0;
    if (!held || !held.moved) return;
    // near the top or the bottom of the screen, the pages scroll on under the card
    const box = viewer.getBoundingClientRect(), y = held.py - box.top;
    const way = y < 28 ? -1 : y > viewer.clientHeight - 28 ? 1 : 0, was = viewer.scrollTop;
    if (way) viewer.scrollTop += 12 * way;
    place();
    if (way && viewer.scrollTop !== was) frame = requestAnimationFrame(follow);
  }

  function drag(e) {
    if (!held) return;
    if (!held.finger && !(e.buttons & 1)) { letGo(true); return; }   // released outside the window
    held.px = e.clientX;
    held.py = e.clientY;
    if (!held.moved) {
      if (Math.hypot(held.px - held.x, held.py - held.y) < 4) return;
      const card = cards.get(held.id), why = card ? refusal(card.it) : "";
      if (!card || why) { if (why) tell(why); held = null; swallow = true; return; }
      settle(true);
      held.moved = true;
      card.node.classList.add("is-held");
      layer.classList.add("is-moving");
      clearTimeout(moving);
    }
    if (!frame) frame = requestAnimationFrame(follow);
  }

  let swallow = false;   // the click that ends a drag opens nothing
  function letGo(keep) {
    const h = held;
    if (!h) return;
    if (!h.moved) { held = null; return; }
    swallow = true;
    place();   // the last move of the mouse
    const card = cards.get(h.id);
    held = null;
    card.node.classList.remove("is-held");
    glide();
    if (!keep) { place(); return; }
    put(card, h.side, (card.land - (card.at.y - HEAD)) / card.scale);
  }

  // A card at another place: shown at once, then written; taken back when the document refuses.
  function put(card, side, dy) {
    const { it } = card, was = it.place, now = side ? [side, Math.round(dy * 10) / 10] : null;
    if (now ? card.side === side && was && was[0] === side && Math.abs(was[1] - now[1]) < 0.5 : !was) { place(); return; }
    it.place = now;
    chosen = it.id;
    mark(it.id);
    if (mode() === "doc") relay();
    if (noLeft(it, side, was)) return;
    send(it, was);
  }
  // The window of the editor may be too narrow for two margins: a block sent to the left would stay
  // where it is. Nothing is written, and the reason is told.
  function noLeft(it, side, was) {
    const card = cards.get(it.id);
    if (side !== "left" || mode() !== "doc" || !card || card.side === "left") return false;
    it.place = was;
    relay();
    tell("La fenêtre est trop étroite pour une marge à gauche");
    return true;
  }
  let placing = 0, placed = Promise.resolve();   // the places being written
  function send(it, was) {
    const [side, dy] = it.place || [null, 0];
    placing++;
    placed = Editor.annoter.act("place", side ? { id: it.id, side, dy } : { id: it.id, side: null }).then((ok) => {
      placing--;
      if (ok) return;
      it.place = was;
      if (mode() === "doc") relay(); else place();
    });
  }

  // Alt and an arrow: the card goes with each press, one step of the history once the keys rest
  function nudge(card, name) {
    const why = refusal(card.it);
    if (why) { tell(why); return; }
    if (nudged && nudged.id !== card.it.id) rest();
    if (!nudged) nudged = { id: card.it.id, was: card.it.place, timer: 0 };
    let side = card.side, top = card.top;
    if (name === "ArrowLeft") side = "left";
    else if (name === "ArrowRight") side = "right";
    else top += name === "ArrowUp" ? -STEP : STEP;
    card.it.place = [side, Math.round((top - (card.at.y - HEAD)) / card.scale * 10) / 10];
    mark(card.it.id);
    if (mode() === "doc") relay();
    if (noLeft(card.it, name === "ArrowLeft" ? side : "", nudged.was)) { clearTimeout(nudged.timer); nudged = null; return; }
    const now = cards.get(card.it.id);
    // the height it really has: a press more at the end of the row adds nothing
    if (now) { now.it.place = [side, Math.round((now.top - (now.at.y - HEAD)) / now.scale * 10) / 10]; now.node.scrollIntoView({ block: "nearest" }); }
    clearTimeout(nudged.timer);
    nudged.timer = setTimeout(rest, 500);
  }
  function rest() {
    const n = nudged;
    if (!n) return;
    clearTimeout(n.timer);
    nudged = null;
    const card = cards.get(n.id);
    if (!card || !card.it.place) return;
    const now = card.it.place;
    if (n.was ? n.was[0] === now[0] && Math.abs(n.was[1] - now[1]) < 0.5 : false) return;
    send(card.it, n.was);
  }

  // ---- step 99-notes: its text changed inside it --------------------------------------------

  function openBox() {
    const card = cards.get(editing.id);
    card.node.classList.add("is-edit");
    card.node.setAttribute("role", "group");
    card.node.appendChild(editing.box);
  }

  // A private note keeps its window, which asks its password; so does a comment whose card is hidden.
  function edit(id) {
    const it = itemOf(id);
    if (!it) return;
    const why = refusal(it) || (it.fixed ? "Ce texte a été écrit sur la page par un autre logiciel\u00a0: il ne se modifie pas ici" : "");
    if (why) { tell(why); return; }
    if (it.private || !shown() || !cards.has(id)) {
      const run = () => Editor.annoter.edit(it);
      if (mode() === "f5") Editor.presentation.through(run); else run();
      return;
    }
    if (editing) { if (editing.id === id) { editing.area.focus(); return; } settle(true); }
    rest();
    const byKeys = cardAt(document.activeElement) === cards.get(id).node;
    const box = el("div", "marge-edit"), area = el("textarea"), error = el("p"), row = el("div");
    area.value = it.text;
    area.maxLength = Editor.annoter.maxText;
    area.dir = "auto";
    area.setAttribute("aria-label", "Texte du commentaire");
    error.setAttribute("role", "alert");
    error.hidden = true;
    const ok = el("button", "btn sm primary", "Valider"), no = el("button", "btn sm", "Annuler");
    ok.type = no.type = "button";
    ok.title = "Valider (Ctrl+Entrée)";
    no.title = "Annuler (Échap)";
    ok.addEventListener("click", () => commit());
    no.addEventListener("click", () => close(true));
    row.append(ok, no);
    box.append(area, error, row);
    editing = { id, box, area, error, old: it.text, sending: null, kept: false, byKeys };
    area.addEventListener("input", () => { error.hidden = true; place(); });
    box.addEventListener("keydown", (e) => {
      if (e.key === "Escape") close(true);
      else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) commit();
      else {
        if (!(e.ctrlKey || e.metaKey) || e.altKey || WRITES.test(e.key)) e.stopPropagation();   // Ctrl+S, Ctrl+W: the editor
        return;
      }
      e.preventDefault();
      e.stopPropagation();
    });
    // the focus gone elsewhere in the page keeps what was written, as the other texts of the editor
    const mine = editing;
    box.addEventListener("focusout", (e) => {
      if (editing !== mine || mine.kept || !document.hasFocus() || box.contains(e.relatedTarget)) return;
      setTimeout(() => { if (editing === mine && !mine.kept && !box.contains(document.activeElement)) settle(true); }, 0);
    });
    openBox();
    mark(id);
    area.focus({ preventScroll: true });
    area.setSelectionRange(area.value.length, area.value.length);
    cards.get(id).node.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  function close(back) {
    const e = editing;
    if (!e) return;
    editing = null;
    const card = cards.get(e.id);
    const focused = e.box.contains(document.activeElement);
    e.box.remove();
    if (!card) return;
    card.node.classList.remove("is-edit");
    card.node.setAttribute("role", "button");
    // in the presentation a click leaves no focus; the keyboard finds its block again
    if (back && focused) { if (mode() === "doc" || e.byKeys) card.node.focus({ preventScroll: true }); else document.activeElement.blur(); }
    if (shown()) place();
  }

  // Resolves to true once the text is in the document (or did not change), to false when it is refused.
  async function commit() {
    const e = editing;
    if (!e) return true;
    if (e.sending) return e.sending;
    const text = e.area.value;
    if (!text.trim()) { fail(e, Editor.annoter.empty); return false; }
    if (text === e.old) { close(true); return true; }
    e.sending = sendText(e, text);
    return e.sending;
  }
  async function sendText(e, text) {
    const ok = await Editor.annoter.act("change", { id: e.id, text });
    e.sending = null;
    if (editing !== e) return !!ok;
    if (!ok) { fail(e, "Ce texte n'a pas pu être enregistré. Réessayez."); return false; }
    const card = cards.get(e.id);
    if (card && card.it.text !== text) card.text.textContent = text;   // until the comments are read again
    close(true);
    return true;
  }
  function fail(e, why) {
    e.error.textContent = why;
    e.error.hidden = false;
    place();
    e.area.focus({ preventScroll: true });
  }

  // A text or a place not in the document yet: saving, printing, undoing, closing and « Présentation »
  // wait for it.
  const waiting = () => !!editing || !!nudged || placing > 0;
  async function flush() {
    let ok = true;
    if (editing) { if (editing.area.value.trim()) ok = await commit(); else close(false); }
    rest();
    await placed;
    return ok;
  }
  if (window.EditorFormWrites) window.EditorFormWrites.hold({ pending: waiting, write: flush });
  if (Editor.holdTexts) Editor.holdTexts({ ask: flush, pending: () => !!editing && editing.area.value !== editing.old });

  // What is in progress ends: a text emptied is given up, a text changed is kept; `texts` only: a
  // card under the mouse stays there.
  function settle(texts) {
    if (editing && !editing.sending) { if (editing.area.value.trim()) commit(); else close(false); }
    if (texts) return;
    if (held) letGo(false);
    rest();
  }

  // ---- step 99-notes: the menu, the keys, the mouse -----------------------------------------

  const menuOpen = () => !!Editor.selection && !Editor.selection.menu.hidden;

  function menuFor(id, x, y) {
    const it = itemOf(id);
    if (!it) return;
    settle(true);
    rest();
    if (cards.has(id)) mark(id);
    if (looking()) { tell(LOOKING); return; }
    if (x === undefined) {
      const r = cards.has(id) ? cards.get(id).node.getBoundingClientRect() : viewer.getBoundingClientRect();
      x = r.left + 16;
      y = r.top + 28;
    }
    Editor.annoter.noteMenu(it, x, y);
  }

  function menuAt(x, y) {
    if (menuOpen()) return true;   // the key « Menu »: its keydown opened it already
    const id = at(x, y);
    if (id) menuFor(id, x, y);
    return !!id;
  }

  // the keys of the card with the focus, else of the one chosen; true once taken
  function key(e) {
    if (menuOpen() || (editing && editing.box.contains(document.activeElement))) return true;
    if (held && held.moved) { if (e.key === "Escape") letGo(false); return true; }
    const node = cardAt(document.activeElement), card = shown() && cards.get(node ? node.dataset.id : chosen);
    if (!card) return false;
    if (e.altKey && !e.ctrlKey && !e.metaKey && /^Arrow/.test(e.key)) { nudge(card, e.key); return true; }
    if (e.ctrlKey || e.altKey || e.metaKey) return false;
    const id = card.it.id;
    if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) { menuFor(id); return true; }
    if (e.shiftKey) return false;
    if (e.key === "F2") { edit(id); return true; }
    if (e.key === "Delete") {
      if (e.repeat) return true;
      const why = refusal(card.it);
      if (why) tell(why); else Editor.annoter.dropNote(card.it);
      return true;
    }
    return false;
  }

  // in the window of the editor, before its other keys: Suppr on a card never deletes a page
  window.addEventListener("keydown", (e) => {
    if (mode() !== "doc" || document.querySelector("dialog[open]")) return;
    if (held && held.moved && e.key === "Escape") letGo(false);
    else {
      const node = cardAt(document.activeElement);
      if (!node || node !== document.activeElement) return;
      if ((e.key === "Enter" || e.key === " ") && !e.ctrlKey && !e.altKey) { if (!e.repeat) press(node); }
      else if (!key(e)) return;
    }
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);

  // The keys of the menu and of the text: the only ones « Présentation » lets go.
  const WRITES = /^(a|c|v|x|y|z|enter|backspace|delete|home|end|arrow.*|control|shift)$/i;
  function ownsKey(e) {
    if (menuOpen()) return !e.key || /^(Arrow|Home|End|Enter|Escape|Tab| )/.test(e.key);
    if (!editing || !editing.box.contains(document.activeElement)) return false;
    if (!e.key) return true;
    if (e.altKey && !e.ctrlKey) return false;
    return (e.ctrlKey && !e.altKey) || e.metaKey ? WRITES.test(e.key) : !/^F\d+$/.test(e.key);
  }

  // the gestures of the mouse and the finger that « Présentation » leaves to this file
  function owns(e) {
    if (menuOpen()) {
      if (Editor.selection.menu.contains(e.target)) return true;
      if (e.type === "pointerdown") Editor.selection.closeMenu(false);
    } else if (Editor.selection && Editor.selection.menu.contains(e.target)) return true;   // the end of its click
    if (held) return true;
    const node = cardAt(e.target);
    if (e.type === "pointerdown" && editing && !editing.box.contains(e.target)) settle(true);
    // with a tool in use a card is only pressed: it takes no mark, and stays
    return !!node;
  }

  layer.addEventListener("mousedown", (e) => {
    const node = cardAt(e.target);
    swallow = false;
    if (!node || e.button !== 0 || (editing && editing.box.contains(e.target))) return;
    e.preventDefault();   // no selection of its text; the finger is told by main.js
    if (editing) settle(true);
    if (mode() === "doc") node.focus({ preventScroll: true });
    hold(e, node);
  });
  window.addEventListener("mousemove", (e) => { if (held) drag(e); }, true);
  window.addEventListener("mouseup", (e) => { if (held && e.button === 0) { held.px = e.clientX; held.py = e.clientY; letGo(true); } }, true);
  window.addEventListener("blur", () => { if (held) letGo(false); });
  layer.addEventListener("click", (e) => {
    const node = cardAt(e.target);
    if (!node || (editing && editing.box.contains(e.target))) return;
    if (swallow) { swallow = false; return; }
    if (e.detail < 2) press(node);
  });
  layer.addEventListener("dblclick", (e) => {
    const node = cardAt(e.target);
    if (node && !(editing && editing.box.contains(e.target))) edit(node.dataset.id);
  });
  layer.addEventListener("contextmenu", (e) => {
    const node = cardAt(e.target);
    if (!node || (editing && editing.box.contains(e.target))) return;
    e.preventDefault();
    e.stopPropagation();
    if (menuOpen()) return;
    if (e.button === 2) menuFor(node.dataset.id, e.clientX, e.clientY); else menuFor(node.dataset.id);
  });
  // the bubble and the passage of a comment, in the window of the editor: with no other tool in use
  // and nothing selected, whose menu is the one of selection.js
  window.addEventListener("contextmenu", (e) => {
    if (mode() !== "doc" || !Editor.state.doc || e.button !== 2 || !Editor.selection || !Editor.selection.active()) return;
    if (!(e.target instanceof Element) || !e.target.closest("#viewer .page-slot, .annot-pin") || Editor.annoter.passage()) return;
    if (!menuAt(e.clientX, e.clientY)) return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);

  layer.addEventListener("mouseover", (e) => {
    const card = e.target.closest(".marge-card");
    if (card) light(card.dataset.id);
  });
  layer.addEventListener("mouseout", () => light(chosen));

  Editor.on("open", () => {
    list = [];
    source = null;
    // the zoom taken for the blocks of the document before is given back to this one
    if (kept && mode() === "doc" && Math.abs(Editor.state.zoom - kept.now) < 1e-6) {
      const back = kept;
      kept = null;
      fitting = true;
      try {
        if (Editor.state.doc) Editor.setZoom(back.zoom, back.onePage);
        else { Editor.state.zoom = back.zoom; Editor.state.onePage = back.onePage; }
      } finally { fitting = false; }
    }
    chosen = nudged = kept = null;
    asked = new Set();
    fresh = true;
    clear();
    if (mode() === "doc") relay();
    tellBar();
  });

  function apply(on) {
    if (!on) settle();
    wanted = on;
    if (!on) chosen = null;
    if (mode() === "doc") { fresh = false; relay(); }
    tellBar();   // presentation.js makes room, the bar of the editor shows the state
  }
  // the setting read at the start, or changed by another tab
  function heed() {
    if (!writing && Editor.reglage(SETTING) !== wanted) apply(!wanted);
  }
  window.addEventListener("editor-reglages", heed);

  Editor.presentation.margins = {
    waiting, flush, room, place, press, at, bubble, choose, shown, edit, key, owns, ownsKey, menuAt, settle,
    busy: () => !!held || !!editing || menuOpen(),
    wanted: () => wanted,
    // the other margin, or the place the card would have by itself
    other(id) { const card = cards.get(id); if (card) { rest(); put(card, card.side === "left" ? "right" : "left", card.it.place ? card.it.place[1] : 0); } },
    home(id) { const card = cards.get(id); if (card) { rest(); put(card, null, 0); } },
    count: () => read().length,
    cardOf: (node) => (node && node.closest ? node.closest(".marge-card") : null),
    // in the order of the screen: the one the keyboard follows
    cards: () => [...cards.values()].sort((a, b) => a.top - b.top).map((c) => c.node),
    want(on) {
      apply(on);
      if (!Editor.setReglages) return;
      writing++;
      Editor.setReglages({ [SETTING]: on }).finally(() => { writing--; heed(); });
    },
    drop: () => { if (chosen) mark(null); },
    // the end of the mode: no text of a comment stays, a private note is asked again
    leave() {
      chosen = null;
      asked = new Set();
      clear();
      stage.classList.remove("marge-on");
      const r = docRoom();   // the margins of the editor are back before its zoom and its scroll
      padding(r.right ? r.left + "," + r.right : "", r);
    },
  };
})();
