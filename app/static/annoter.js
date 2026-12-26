/*
 * annoter.js: the highlighter, the strike-out, the comments and the private notes (step 88).
 *
 * The task « Annoter » of the rail holds the pane « Commentaires » (Editor.registerPanel, id
 * "annoter"): the commands « Surligner » and « Raturer », the comments as cards, « Nouveau
 * commentaire », the highlights, « Imprimer les commentaires », the names of the colours.
 *
 * Three ways to annotate:
 * - a passage already selected: the command, its shortcut or the menu of the right click
 *   (hooks.annotate of selection.js) marks it at once;
 * - no passage: the command arms the tool (its pill, Editor.showToolPill, marked data-selects so
 *   that « Sélectionner » stays on): every passage selected then, by the mouse or a finger, is
 *   marked at the release, until « Quitter » or Échap. The comment also takes a click on a point;
 * - by the keyboard, the tool armed: the arrows walk the words, Maj extends, Entrée marks.
 * A click on a mark of the page opens its menu, a click on the icon of a comment its card.
 *
 * GET /api/annoter/list is read again at each revision; its boxes are in points of the page shown.
 * A text of an annotation comes from a file of anyone: it only goes through textContent, title or
 * a text area, never through innerHTML.
 *
 * Private notes: `vault` holds the passwords and the texts they opened, in the memory of the page
 * only, each text with the seal of the note it was read from, so that it is shown for that writing
 * only; « Verrouiller », another document or a closed one empties it. Neither ever goes to a
 * message, an address, a tooltip or the printed pages.
 *
 * Step 99-notes: a comment has the colour of its author (hueOf: the one written in the file, else one
 * given here), an importance and the place of its block in the margins (presentation_marges.js). Its
 * menu, noteMenu, is the one of the right click on its block, its bubble or its passage, here and in
 * « Présentation »: there the changes go by presentation.js, which counts them (change()).
 *
 * Editor.annoter, for the other scripts: arm(tool, color), quit(), armed(), mark(tool, color),
 * passage(), items(), forPrint(pages) (print.js), start(tool), noteMenu(it, x, y), act(path, json).
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  if (!Editor || !viewer) return;

  const TONES = [["yellow", "Jaune"], ["green", "Vert"], ["pink", "Rose"], ["blue", "Bleu"]];
  const TONE_WORDS = { yellow: "en jaune", green: "en vert", pink: "en rose", blue: "en bleu" };
  const NAMES = { yellow: "À retenir", green: "Définition", pink: "À revoir" };
  const HUES = [["violet", "Violet"], ["teal", "Turquoise"], ["orange", "Orange"], ["fuchsia", "Fuchsia"], ["green", "Vert"], ["slate", "Ardoise"]];
  const LEVELS = [["", "Note simple"], ["done", "Réglé"], ["review", "À revoir"], ["important", "Important"]];
  const KINDS = { highlight: "Surlignage", strikeout: "Rature", underline: "Soulignement", squiggly: "Soulignement ondulé" };
  const TOOLS = {
    highlight: { name: "Surligneur", icon: "highlight", key: "H", hint: "Sélectionnez un passage\u00a0: il est surligné dès que vous relâchez." },
    strike: { name: "Rature", icon: "strike", key: "X", hint: "Sélectionnez un passage\u00a0: il est raturé dès que vous relâchez." },
    comment: { name: "Commentaire", icon: "comment", key: "M", hint: "Sélectionnez un passage, ou cliquez à l'endroit à commenter." },
  };
  const MAX_TEXT = 10000, MIN_PASSWORD = 8, MAX_PASSWORD = 200, SHOWN = 200;
  const PINS = 200;        // icons in the margin of one page: a file of anyone may hold thousands of comments
  const CARD_TEXT = 4000;  // characters of a comment shown in its card, all of them in its window
  const ICON = 18;         // points: the side of the icon of a note, as in the engine
  const MESSAGES = {
    annoter_forbidden: "Ce PDF est protégé\u00a0: son auteur interdit de l'annoter.",
    annoter_unknown: "Cette annotation n'est plus dans le document.",
    annoter_locked: "Ce PDF interdit de changer cette annotation.",
    annoter_empty_text: "Écrivez d'abord le commentaire.",
    annoter_text_too_long: "Ce commentaire est trop long\u00a0: 10\u00a0000 caractères au plus.",
    annoter_password_required: "Saisissez le mot de passe.",
    annoter_password_short: "Ce mot de passe est trop court\u00a0: 8 caractères au moins.",
    annoter_password_long: "Ce mot de passe est trop long\u00a0: 200 caractères au plus.",
    annoter_wrong_password: "Mot de passe incorrect.",
    annoter_too_long: "Ce passage est trop long pour être marqué d'un coup. Marquez-le en plusieurs fois.",
    annoter_fixed_text: "Ce texte a été écrit sur la page par un autre logiciel\u00a0: il ne se modifie pas ici.",
    annoter_no_private: "Ce document n'a pas de note privée.",
    annoter_private_damaged: "Cette note privée est abîmée\u00a0: son texte ne peut plus être lu.",
    annoter_settings_failed: "Ce réglage n'a pas pu être enregistré.",
    stale_revision: "Le document vient de changer. Recommencez.",
    invalid_input: "Cette annotation n'a pas pu être faite. Recommencez.",
  };
  const CODES = Object.keys(MESSAGES);

  let list = { revision: null, allowed: true, items: [] };
  let reading = 0;
  let settings = { author: "", names: { ...NAMES } };
  let armed = null;          // "highlight", "strike" or "comment" while its pill is shown
  let tone = "yellow";       // the last colour chosen
  let chosen = null;         // id of the item whose card is chosen
  let printing = false;      // « Imprimer les commentaires »
  let kept = "";             // the text of a comment given up, proposed again at the next one
  // id -> password; id -> {text, seal}, the seal null for what was just written here, until it is
  // read again; `turn` counts the lockings: a text that comes back after one is not kept
  const vault = { passwords: new Map(), texts: new Map(), last: null, turn: 0 };
  const more = { comments: SHOWN, marks: SHOWN };

  // ---- small helpers ------------------------------------------------------------------------

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function push(cls, text, run, label) {
    const b = el("button", cls, text);
    b.type = "button";
    if (label) b.setAttribute("aria-label", label);
    b.addEventListener("click", run);
    return b;
  }

  const live = el("div", "sr-only");
  live.id = "annot-live";
  live.setAttribute("aria-live", "polite");
  document.body.appendChild(live);
  const say = (text) => { live.textContent = text; };

  const call = (path, json, extra) =>
    Editor.api("/api/annoter/" + path, { json, handle: CODES, ...(extra || {}) });
  const wordsFor = (e) => MESSAGES[e && e.code] || (e instanceof Editor.ApiError ? Editor.messageFor(e) : MESSAGES.invalid_input);
  // the codes of this file only: the others have their message shown by Editor.api
  const complain = (e) => { if (e && CODES.includes(e.code)) Editor.notify("error", MESSAGES[e.code]); else if (!(e instanceof Editor.ApiError)) console.error(e); };

  const revision = () => (Editor.state.doc ? Editor.state.doc.revision : null);
  const current = () => Editor.state.doc && list.revision === revision();
  const itemOf = (id) => list.items.find((it) => it.id === id);
  const comments = () => list.items.filter((it) => it.comment);
  const nameOf = (key) => (settings.names[key] ? settings.names[key] : "");
  const label = (key, word) => word + (nameOf(key) ? "\u00a0: " + nameOf(key) : "");
  const plural = (n, one, many) => n + " " + (n > 1 ? many : one);

  // The colour of the author of a comment: the one written with it, else that of his other comments of
  // this document, else mine when I chose one, else the first one free, in the order of the document.
  // Null for a private note and a comment without a name: they have none.
  let hues = { of: null, mine: null, map: new Map() };
  function hueOf(it) {
    if (it.private || !it.author.trim()) return null;
    if (it.hue) return it.hue;
    if (hues.of !== list || hues.mine !== settings) {
      const map = new Map();
      for (const o of list.items) if (o.hue && o.author && !map.has(o.author)) map.set(o.author, o.hue);
      if (settings.author && settings.hue && !map.has(settings.author)) map.set(settings.author, settings.hue);
      for (const o of list.items) {
        if (!o.comment || o.private || !o.author || map.has(o.author)) continue;
        const used = new Set(map.values());
        map.set(o.author, (HUES.find(([key]) => !used.has(key)) || HUES[map.size % HUES.length])[0]);
      }
      hues = { of: list, mine: settings, map };
    }
    return hues.map.get(it.author) || null;
  }
  const levelOf = (it) => (it.level ? LEVELS.find(([key]) => key === it.level)[1] : "");

  function dateOf(iso) {
    const d = iso ? new Date(iso) : null;
    if (!d || isNaN(d)) return "";
    return d.toLocaleDateString("fr-FR") + " à " + d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  }

  function textOf(it) {
    if (!it.private) return it.text;
    const held = vault.texts.get(it.id);
    // written a moment ago, its seal not read yet: any seal but the one it replaced (an undo)
    return held && (held.seal === null ? held.was !== it.seal : held.seal === it.seal) ? held.text : null;
  }

  function mayAnnotate() {
    if (!Editor.state.doc) { Editor.notify("warning", "Ouvrez d'abord un PDF."); return false; }
    if (current() && !list.allowed) { Editor.notify("warning", MESSAGES.annoter_forbidden); return false; }
    return true;
  }

  // ---- the passage selected -----------------------------------------------------------------

  const measure = document.createElement("canvas").getContext("2d");

  // the part of a word from one character to another, by the widths of the letters of its layer
  function cut(w, from, to) {
    const [x, y, width, height, angle, text] = w;
    if (from <= 0 && to >= text.length) return [x, y, width, height, angle];
    measure.font = height + "px sans-serif";
    const all = measure.measureText(text).width || 1;
    const a = measure.measureText(text.slice(0, from)).width / all * width;
    const b = measure.measureText(text.slice(0, to)).width / all * width;
    const r = angle * Math.PI / 180;
    return [x + Math.cos(r) * a, y + Math.sin(r) * a, b - a, height, angle];
  }

  // what selection.js read of page n at the revision shown: its words are those of its layer
  // After a mark of this file the layer is read again, which takes a moment: an annotation moves
  // no word, so those known before it (`before`) serve until then, and no passage is lost.
  let known = { revision: null, words: new Map() };
  function textOfPage(n) {
    const d = Editor.selection && Editor.selection.data.get(n);
    if (d && d.revision === revision()) return d;
    return known.revision === revision() ? known.words.get(n) || null : null;
  }

  function wordsNow() {
    const words = new Map();
    for (const layer of viewer.querySelectorAll(".sel-layer")) {
      const n = Number(layer.dataset.page), d = textOfPage(n);
      if (d) words.set(n, d);
    }
    return words;
  }

  // [{page, box, text}] of the words selected on the pages, each cut where the selection cuts it
  function picked() {
    const s = window.getSelection();
    if (!s || !s.rangeCount || s.isCollapsed || !Editor.state.doc) return [];
    const range = s.getRangeAt(0);
    const out = [];
    for (const layer of viewer.querySelectorAll(".sel-layer")) {
      const d = textOfPage(Number(layer.dataset.page));
      if (!d || !range.intersectsNode(layer)) continue;
      for (const span of layer.querySelectorAll(".sel-w")) {
        const node = span.firstChild;
        if (!node || !range.intersectsNode(span)) continue;
        const starts = range.startContainer === node, ends = range.endContainer === node;
        // an end that only touches the word (a triple click ends at the start of the next one)
        if ((!starts && range.comparePoint(node, 0) < 0) || (!ends && range.comparePoint(node, node.length) > 0)) continue;
        const from = starts ? range.startOffset : 0;
        const to = ends ? range.endOffset : node.length;
        if (to <= from) continue;
        const box = cut(d.words[Number(span.dataset.i)], from, to);
        if (box[2] > 0) out.push({ page: d.page, box, text: node.data.slice(from, to) });
      }
    }
    return out;
  }

  // the same, as the routes take it: [{page, boxes}], or null
  function passage() {
    const parts = new Map();
    for (const w of picked()) {
      if (!parts.has(w.page)) parts.set(w.page, { page: w.page, boxes: [] });
      parts.get(w.page).boxes.push(w.box);
    }
    return parts.size ? [...parts.values()] : null;
  }

  // the layers hold no space between two words: String(getSelection()) would glue them
  const wording = () => picked().map((w) => w.text).join(" ");

  function unselect() {
    const s = window.getSelection();
    if (s) s.removeAllRanges();
  }

  // ---- the gestures -------------------------------------------------------------------------

  // One gesture after the other: a second passage marked before the first one is written waits
  // for it, then goes with the revision of that moment (an annotation moves no word).
  let line = Promise.resolve();
  let working = 0;     // a call of this file is under way
  let moved = 0;       // changes of the document by anything else, another document included
  let seen = null;     // the last revision shown

  function inLine(fn) {
    const mine = line.then(fn);
    line = mine.catch(() => {});
    return mine;
  }

  // A call that changes the document, in its line, with the revision of its moment. `since`: the
  // value of `moved` when the gesture was made; a passage of a page turned or of another document
  // since then is refused here.
  function send(path, json, extra, since = moved) {
    return inLine(async () => {
      if (since !== moved || !Editor.state.doc) throw new Editor.ApiError(409, { error: "stale_revision", detail: "changed meanwhile" });
      const words = wordsNow(), before = revision();
      let reply = null;
      working += 1;
      try {
        reply = await call(path, { ...json, revision: revision() }, extra);
      } finally {
        await Editor.refresh().catch(() => {});
        if (revision() !== (reply ? reply.revision : before)) moved += 1;   // something else changed it too
        else if (reply) known = { revision: reply.revision, words };
        working -= 1;
      }
      return reply;
    });
  }

  // Highlights or strikes out a passage; true once done. No banner: the page shows it.
  // The selection goes at once, not at the reply: the next one may have begun by then.
  async function mark(tool, color, parts = passage()) {
    if (!parts || !mayAnnotate()) return false;
    unselect();
    try {
      await (tool === "strike" ? send("strike", { parts }) : send("highlight", { parts, color: color || tone }));
      say(tool === "strike" ? "Passage raturé." : "Passage surligné " + (TONE_WORDS[color || tone] || "") + ".");
      return true;
    } catch (e) {
      complain(e);
      return false;
    }
  }

  async function change(path, json, done) {
    if (!mayAnnotate()) return false;
    try {
      await send(path, json);
      if (done) Editor.notify("success", done);
      return true;
    } catch (e) {
      complain(e);
      return false;
    }
  }

  // A change of a comment, from the editor or from « Présentation », whose end may take it back.
  const showing = () => !!Editor.presentation && Editor.presentation.active();
  const act = (path, json, done) => (showing() ? Editor.presentation.change(path, json, done) : change(path, json, done));

  // The command of a tool: on the passage selected at once, else the tool armed.
  function start(tool, byKeys) {
    if (!mayAnnotate()) return;
    const parts = passage();
    if (parts && tool === "comment") { write({ parts }); return; }
    if (parts) { mark(tool, tone, parts); return; }
    if (armed === tool) { Editor.quitTool(); return; }
    arm(tool);
    if (armed && byKeys) {
      Editor.focusViewer();
      firstWord();
    }
  }

  // ---- the tool armed -----------------------------------------------------------------------

  function swatch(key, word, run) {
    const b = push("annot-sw", "", run, label(key, word));
    b.dataset.tone = key;
    b.title = label(key, word);
    return b;
  }

  function arm(tool, color) {
    if (!TOOLS[tool] || !Editor.state.doc) return false;
    if (color) setTone(color);
    const def = TOOLS[tool];
    const colors = tool !== "highlight" ? [] : TONES.map(([key, word]) => swatch(key, word, () => {
      setTone(key);
      showTone();
      say("Couleur\u00a0: " + label(key, word));
    }));
    let pill = null;
    pill = Editor.showToolPill({ name: def.name, hint: def.hint, icon: def.icon, content: colors, onQuit: () => { if (armed === tool) disarm(); } });
    if (!pill || !pill.isConnected || pill.hidden) return false;   // the tool in use did not leave
    pill.dataset.selects = "1";
    armed = tool;
    viewer.classList.add("annot-armed");
    viewer.classList.toggle("annot-point", tool === "comment");
    showTone();
    showArmed();
    return true;
  }

  function disarm() {
    armed = null;
    cursor = anchor = null;
    viewer.classList.remove("annot-armed", "annot-point");
    // the pill of the next tool is a copy of this one (showToolPill): it must turn the selection off
    delete $("tool-pill").dataset.selects;
    showArmed();
  }

  function setTone(key) {
    tone = key;
    window.dispatchEvent(new Event("editor-annoter-armed"));
  }

  function showTone() {
    for (const b of document.querySelectorAll("#tool-pill .annot-sw")) b.setAttribute("aria-pressed", String(b.dataset.tone === tone));
  }

  function showArmed() {
    for (const [tool, b] of Object.entries(buttons)) b.setAttribute("aria-pressed", String(armed === tool));
    window.dispatchEvent(new Event("editor-annoter-armed"));   // the bar of the bottom (vue_commentaires.js)
  }

  let press = null;   // {x, y, slot} of a press on the page while a tool is armed

  const slotAt = (e) => (e.target instanceof Element ? e.target.closest(".page-slot") : null);

  window.addEventListener("mousedown", (e) => {
    press = null;
    if (!armed || e.button !== 0) return;
    const slot = slotAt(e);
    if (slot && viewer.contains(slot)) press = { x: e.clientX, y: e.clientY };
  }, true);

  // the point of the page shown under the pointer: {page, x, y} in points
  function pointAt(x, y) {
    for (const slot of viewer.querySelectorAll(".page-slot")) {
      const r = slot.getBoundingClientRect();
      if (x < r.left || x > r.right || y < r.top || y > r.bottom) continue;
      const page = Number(slot.dataset.page);
      const s = r.width / Editor.state.doc.pages[page].width;
      return { page, x: (x - r.left) / s, y: (y - r.top) / s };
    }
    return null;
  }

  document.addEventListener("mouseup", (e) => {
    const p = press;
    press = null;
    if (!p || !armed || e.button !== 0) return;
    // the click that follows is this tool's: it opens no text, no case of the page
    const eat = (c) => { c.stopImmediatePropagation(); c.preventDefault(); };
    window.addEventListener("click", eat, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", eat, { capture: true }), 0);
    if (e.noTap) return;   // a finger that scrolled or pinched (main.js)
    const parts = passage();
    if (parts) {
      if (armed === "comment") write({ parts }); else mark(armed, tone, parts);
    } else if (armed === "comment" && Math.hypot(e.clientX - p.x, e.clientY - p.y) <= 3) {
      const at = pointAt(e.clientX, e.clientY);
      if (at) write({ point: at });
    }
  });

  // ---- the words by the keyboard ------------------------------------------------------------

  let cursor = null, anchor = null;   // {page, i} of the word reached and of the word it started from

  function wordsOf(page) {
    const slot = Editor.selection && Editor.selection.slotOf(page);
    const layer = slot && slot.querySelector(":scope > .sel-layer");
    const d = layer && textOfPage(page);
    return d ? { spans: layer.querySelectorAll(".sel-w"), words: d.words } : { spans: [], words: [] };
  }

  const before = (a, b) => a.page < b.page || (a.page === b.page && a.i <= b.i);

  function pick() {
    const a = wordsOf(anchor.page).spans[anchor.i], c = wordsOf(cursor.page).spans[cursor.i];
    if (!a || !c || !a.firstChild || !c.firstChild) return;
    const forward = before(anchor, cursor);
    window.getSelection().setBaseAndExtent(a.firstChild, forward ? 0 : a.firstChild.length,
      c.firstChild, forward ? c.firstChild.length : 0);
    const r = c.getBoundingClientRect(), v = viewer.getBoundingClientRect();
    if (r.top < v.top + 70) viewer.scrollTop -= v.top + 70 - r.top;
    else if (r.bottom > v.bottom - 70) viewer.scrollTop += r.bottom - v.bottom + 70;
    const words = picked();
    say(words.length > 30 ? words.length + " mots choisis" : words.map((w) => w.text).join(" "));
  }

  // the first word in view of the page shown
  function firstWord() {
    const page = Editor.state.page;
    const { spans, words } = wordsOf(page);
    if (!words.length) {
      if (armed !== "comment") Editor.notify("info", "Cette page n'a pas de texte à choisir.");
      return;
    }
    const top = viewer.getBoundingClientRect().top + 60;
    let i = [...spans].findIndex((s) => s.getBoundingClientRect().top >= top);
    if (i < 0) i = 0;
    cursor = anchor = { page, i };
    pick();
  }

  // the word one step away: along the text, or the nearest one of the line above or below
  function step(from, key) {
    const { words } = wordsOf(from.page);
    const w = words[from.i];
    if (!w) return null;
    const way = key === "ArrowLeft" || key === "ArrowUp" ? -1 : 1;
    if (key === "ArrowLeft" || key === "ArrowRight") {
      if (words[from.i + way]) return { page: from.page, i: from.i + way };
    } else if (key === "Home" || key === "End") {
      let i = from.i;
      const go = key === "Home" ? -1 : 1;
      while (words[i + go] && words[i + go][6] === w[6]) i += go;
      return { page: from.page, i };
    } else {
      let i = from.i;
      while (words[i] && words[i][6] === w[6]) i += way;
      if (words[i]) {
        const line = words[i][6];
        const mid = (b) => Math.hypot(b[0] - w[0], (b[1] - w[1]) / 4);
        let best = i;
        for (; words[i] && words[i][6] === line; i += way) if (mid(words[i]) < mid(words[best])) best = i;
        return { page: from.page, i: best };
      }
    }
    for (let page = from.page + way; page >= 0 && page < Editor.state.doc.page_count; page += way) {
      const next = wordsOf(page).words.length;
      if (next) return { page, i: way > 0 ? 0 : next - 1 };
    }
    return null;
  }

  // the ends of a selection made by the mouse, to go on with the keyboard
  function fromSelection() {
    const s = window.getSelection();
    const end = (node) => {
      const span = node && node.parentElement && node.parentElement.closest(".sel-w");
      const layer = span && span.closest(".sel-layer");
      return layer ? { page: Number(layer.dataset.page), i: Number(span.dataset.i) } : null;
    };
    if (!s || !s.rangeCount) return;
    const a = end(s.anchorNode), c = end(s.focusNode);
    if (a && c) { anchor = a; cursor = c; }
  }

  const TYPING = "input, textarea, select, [contenteditable]:not([contenteditable='false'])";
  const elsewhere = (e) => (e.target instanceof Element && e.target.closest(TYPING)) || !!document.querySelector("dialog[open]");

  document.addEventListener("keydown", (e) => {
    if (e.defaultPrevented || elsewhere(e)) return;
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && !e.altKey) {
      const tool = Object.keys(TOOLS).find((t) => TOOLS[t].key === e.key.toUpperCase());
      // under another tool these keys are its own: they strike and highlight the text typed
      if (!tool || e.repeat || !(armed || (Editor.selection && Editor.selection.active()) || !Editor.state.doc)) return;
      e.preventDefault();
      start(tool, true);
      return;
    }
    if (!armed || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target instanceof Element && e.target.closest("button, a[href], [role=menu], #side, #toolbar, #rail")) return;
    if (e.key === "Enter") {
      const parts = passage();
      if (!parts && armed !== "comment") return;
      e.preventDefault();
      if (armed === "comment") write(parts ? { parts } : { point: { page: Editor.state.page, x: Editor.state.doc.pages[Editor.state.page].width - ICON, y: ICON } });
      else mark(armed, tone, parts);
      return;
    }
    if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    e.stopPropagation();
    if (passage()) fromSelection();
    if (!cursor || !wordsOf(cursor.page).words[cursor.i]) { firstWord(); return; }
    if (!passage()) { anchor = cursor; pick(); return; }   // back where the last passage ended
    const next = step(cursor, e.key);
    if (!next) return;
    cursor = next;
    if (!e.shiftKey) anchor = next;
    pick();
  }, true);

  // ---- the menus ----------------------------------------------------------------------------

  // the colours as one row of the menu of selection.js, walked by its arrows as its other entries
  function colorRow(word, now, run) {
    const row = el("div", "annot-row");
    row.setAttribute("role", "none");
    row.appendChild(el("span", "annot-row-l", word));
    for (const [key, name] of TONES) {
      const b = swatch(key, name, () => { Editor.selection.closeMenu(true); run(key); });
      b.setAttribute("role", "menuitem");
      b.setAttribute("aria-label", word + " " + TONE_WORDS[key] + (nameOf(key) ? "\u00a0: " + nameOf(key) : "") + (now === key ? " (couleur actuelle)" : ""));
      b.tabIndex = -1;
      if (now === key) b.classList.add("is-on");
      row.appendChild(b);
    }
    Editor.selection.menu.appendChild(row);
  }

  // the same row for the colours of an author or the importances; the name of the one pointed under it
  function choiceRow(word, attribute, choices, now, run) {
    const row = el("div", "annot-row");
    row.setAttribute("role", "none");
    const text = el("span", "annot-row-l");
    const name = el("span", "annot-row-n");
    const said = (key) => { name.textContent = (choices.find(([k]) => k === key) || ["", ""])[1]; };
    text.append(words("", word), name);
    row.appendChild(text);
    said(now);
    for (const [key, title] of choices) {
      const b = push("annot-sw", "", () => { Editor.selection.closeMenu(true); if (key !== now) run(key); },
        word + "\u00a0: " + title + (now === key ? " (actuel)" : ""));
      b.dataset[attribute] = key;
      b.title = title;
      b.setAttribute("role", "menuitem");
      b.tabIndex = -1;
      if (now === key) b.classList.add("is-on");
      for (const type of ["mouseenter", "focus"]) b.addEventListener(type, () => said(key));
      for (const type of ["mouseleave", "blur"]) b.addEventListener(type, () => said(now));
      row.appendChild(b);
    }
    Editor.selection.menu.appendChild(row);
  }

  const short = (name) => (name.length > 24 ? name.slice(0, 24) + "…" : name);
  const of = (name) => (/^[aeiouàâäéèêëîïôöùûüœæ]/i.test(name) ? "d'" : "de ") + short(name);

  // The menu of a comment, whatever was pressed: its block, its bubble, its passage.
  function noteMenu(it, x, y) {
    const S = Editor.selection, cards = Editor.presentation && Editor.presentation.margins;
    const title = (it.private ? "Note privée" : it.author ? "Commentaire " + of(it.author) : "Commentaire") + ", page " + (it.page + 1);
    S.opening(title);
    const head = words("menu-h", title);
    head.setAttribute("role", "none");
    S.menu.appendChild(head);
    const shut = !list.allowed ? "Ce PDF interdit d'annoter" : it.locked ? "Ce PDF interdit de changer cette annotation" : "";
    if (shut) { S.entry(shut, "lock", () => {}); S.show(x, y); return; }
    const key = (word) => { const k = el("kbd", "", word); k.setAttribute("aria-hidden", "true"); S.menu.lastElementChild.appendChild(k); };
    if (!it.fixed) { S.entry("Modifier…", "pencil", () => (cards ? cards.edit(it.id) : edit(it))); key("F2"); }
    choiceRow("Importance", "level", LEVELS, it.level || "", (value) => act("level", { id: it.id, level: value }));
    const hue = hueOf(it);
    if (hue) choiceRow("Couleur " + of(it.author), "hue", HUES, hue, (value) => act("paint", { author: it.author, hue: value }).then((ok) => { if (ok) readSettings(); }));
    if (it.kind === "highlight" && it.made_as !== "comment") colorRow("Surlignage", it.tone, (value) => act("change", { id: it.id, color: value }));
    if (cards && cards.shown()) {
      S.separator();
      S.entry("Passer dans l'autre marge", "swap", () => cards.other(it.id));
      if (it.place) S.entry("Remettre à sa place", "undo", () => cards.home(it.id));
    }
    S.separator();
    S.entry("Supprimer", "trash", () => dropNote(it));
    key("Suppr");
    S.menu.lastElementChild.classList.add("danger");
    S.show(x, y);
  }

  const dropNote = (it) => act("remove", { ids: [it.id], comment_only: true }, it.private ? "Note privée supprimée." : "Commentaire supprimé.");

  // the colour of the highlighter, from the bar of the bottom: the passage selected, else the tool
  function toneMenu(x, y, above) {
    if (!mayAnnotate()) return;
    const S = Editor.selection, parts = passage();
    S.opening("Couleur du surligneur");
    S.menu.appendChild(el("div", "menu-h", parts ? "Surligner le passage choisi" : "Couleur du surligneur"));
    colorRow("Surligner", tone, (key) => { setTone(key); if (parts) mark("highlight", key, parts); else arm("highlight", key); });
    S.show(x, y);
    if (above) S.menu.style.top = Math.max(4, y - S.menu.offsetHeight) + "px";   // over the bar of the bottom
  }

  // the entries of the right click (selection.js) on the passage selected
  function menuEntries() {
    const { entry } = Editor.selection;
    const parts = passage();
    if (!parts) return;
    colorRow("Surligner", null, (key) => { setTone(key); return mark("highlight", key, parts); });
    entry("Raturer", "strike", () => mark("strike", null, parts));
    entry("Commenter…", "comment", () => { if (mayAnnotate()) write({ parts }); });
  }

  // The mark under a point of the page shown, the smallest first (a word inside a passage).
  function hit(at) {
    if (!at || !current()) return null;
    const inside = (b) => {
      const r = b[4] * Math.PI / 180, dx = at.x - b[0], dy = at.y - b[1];
      const u = dx * Math.cos(r) + dy * Math.sin(r), v = -dx * Math.sin(r) + dy * Math.cos(r);
      return u >= 0 && u <= b[2] && v >= 0 && v <= b[3];
    };
    const size = (it) => it.boxes.reduce((s, b) => s + b[2] * b[3], 0);
    return list.items.filter((it) => it.page === at.page && it.boxes.some(inside)).sort((a, b) => size(a) - size(b))[0] || null;
  }

  function markMenu(it, x, y) {
    if (it.comment) { noteMenu(it, x, y); return; }
    const S = Editor.selection;
    const kind = KINDS[it.kind] || "Annotation";
    S.opening(kind + ", page " + (it.page + 1));
    S.menu.appendChild(el("div", "menu-h", kind + ", page " + (it.page + 1)));
    if (it.locked) {
      S.entry("Ce PDF interdit de changer cette annotation", "lock", () => {});
    } else {
      if (it.kind === "highlight") colorRow("Couleur", it.tone, (key) => change("change", { id: it.id, color: key }));
      S.entry("Commenter…", "comment", () => { if (mayAnnotate()) edit(it); });
      S.entry(it.kind === "strikeout" ? "Supprimer la rature" : it.kind === "highlight" ? "Supprimer le surlignage" : "Supprimer l'annotation",
        "trash", () => change("remove", { ids: [it.id] }));
    }
    S.show(x, y);
  }

  // A plain click on a mark, « Sélectionner » in use and nothing selected. A text of « Texte »
  // under the point keeps its click. The menu waits for the time of a second click, which selects
  // the word as anywhere else.
  let waiting = 0;
  document.addEventListener("mousedown", () => clearTimeout(waiting), true);
  viewer.addEventListener("click", (e) => {
    if (e.button !== 0 || e.defaultPrevented || armed || e.detail > 1 || e.ctrlKey || e.shiftKey) return;
    if (!Editor.selection || !Editor.selection.active() || passage()) return;
    if (!(e.target instanceof Element) || !e.target.closest(".page-slot") || e.target.closest("a, button, input, textarea, select")) return;
    const at = pointAt(e.clientX, e.clientY);
    const it = hit(at);
    if (!it || onText(at)) return;
    waiting = setTimeout(() => {
      if (armed || !itemOf(it.id) || !Editor.selection.active() || passage()) return;
      const cards = Editor.presentation && Editor.presentation.margins;
      if (it.comment && cards && cards.shown()) cards.choose(it.id); else markMenu(it, e.clientX, e.clientY);
    }, 260);
  });

  function onText(at) {
    const { words } = wordsOf(at.page);
    return words.some((w) => w[7] && at.x >= w[0] && at.x <= w[0] + w[2] && at.y >= w[1] && at.y <= w[1] + w[3]);
  }

  let hover = 0;
  viewer.addEventListener("mousemove", (e) => {
    if (hover || e.buttons) return;
    hover = requestAnimationFrame(() => {
      hover = 0;
      const on = !armed && list.items.length && Editor.selection && Editor.selection.active() && !!hit(pointAt(e.clientX, e.clientY));
      viewer.classList.toggle("annot-hover", !!on);
    });
  }, { passive: true });

  // ---- the marks laid over the page ---------------------------------------------------------
  //
  // One button on the icon of each note, and one in the right margin for each mark that carries a
  // comment (its icon is not in the file, so no other reader shows it twice). They lead to the
  // card; the list gives the same by the keyboard, so they take no stop of Tab.

  const layer = el("div", "annot-layer");
  viewer.appendChild(layer);

  // where a page lies in the layer, which scrolls with the pages: {left, top, s: pixels per point}
  function placeOf(n) {
    const slot = viewer.querySelector('.page-slot[data-page="' + n + '"]');
    const page = Editor.state.doc && Editor.state.doc.pages[n];
    if (!slot || !slot.offsetWidth || !page) return null;
    const r = slot.getBoundingClientRect(), o = layer.getBoundingClientRect();
    return { left: r.left - o.left, top: r.top - o.top, s: r.width / page.width };
  }

  function draw() {
    layer.querySelectorAll(".annot-pin").forEach((n) => n.remove());
    if (!current()) return;
    const places = new Map();   // page -> tops already taken in the margin
    const at = new Map();
    for (const it of comments()) {
      if (!at.has(it.page)) at.set(it.page, placeOf(it.page));
      const where = at.get(it.page);
      if (!where) continue;
      const page = Editor.state.doc.pages[it.page], s = where.s;
      const note = it.kind === "note";
      let x = it.rect[0], y = it.rect[1];
      if (!note) {
        x = page.width - ICON - 6;
        const taken = places.get(it.page) || places.set(it.page, list.items.filter((o) => o.page === it.page && o.kind === "note" && o.rect[2] > x).map((o) => o.rect[1])).get(it.page);
        if (taken.length >= PINS) continue;
        for (let t = taken.find((v) => Math.abs(v - y) < ICON); t !== undefined; t = taken.find((v) => Math.abs(v - y) < ICON)) y = t + ICON;
        taken.push(y);
      }
      const b = push("annot-pin" + (note ? "" : " annot-margin"), "", () => {
        const cards = Editor.presentation && Editor.presentation.margins;
        if (cards && cards.shown()) cards.choose(it.id); else choose(it.id, true);
      });
      const hue = hueOf(it);
      if (hue) b.dataset.hue = hue;
      b.tabIndex = -1;
      b.dataset.id = it.id;
      const text = it.private ? "Note privée" : it.text;
      b.title = text.length > 300 ? text.slice(0, 300) + "…" : text;
      b.setAttribute("aria-label", (it.private ? "Note privée" : "Commentaire") + " de la page " + (it.page + 1));
      if (!note) b.appendChild(Editor.icon("comment"));
      const side = note ? Math.max(12, (it.rect[2] - it.rect[0]) * s) : Math.max(16, ICON * s);
      b.style.cssText = "left:" + (where.left + x * s) + "px;top:" + (where.top + y * s) + "px;width:" + side + "px;height:" + side + "px";
      layer.appendChild(b);
    }
  }

  // the place of an item, ringed for a moment
  function flash(it) {
    layer.querySelectorAll(".annot-flash").forEach((n) => n.remove());
    const at = placeOf(it.page);
    if (!at) return;
    const s = at.s;
    const [x0, y0, x1, y1] = it.rect;
    const ring = el("div", "annot-flash");
    ring.style.cssText = "left:" + (at.left + x0 * s - 4) + "px;top:" + (at.top + y0 * s - 4) +
      "px;width:" + ((x1 - x0) * s + 8) + "px;height:" + ((y1 - y0) * s + 8) + "px";
    layer.appendChild(ring);
    setTimeout(() => ring.remove(), 2200);
  }

  function goTo(it) {
    const at = placeOf(it.page);
    if (!at) return;
    const top = at.top + it.rect[1] * at.s, bottom = at.top + it.rect[3] * at.s;
    const seen = top >= viewer.scrollTop + 60 && bottom <= viewer.scrollTop + viewer.clientHeight - 60;
    if (!seen || it.page !== Editor.state.page) {
      Editor.showAt(it.page, seen ? viewer.scrollTop : Math.max(0, top - viewer.clientHeight / 3), null);
    }
    flash(it);
  }

  // The card of an item chosen: from the page (`show`: the pane opens on it) or from the list.
  function choose(id, show) {
    chosen = id;
    if (show) {
      Editor.openTask("annoter");
      const i = comments().findIndex((it) => it.id === id);
      if (i >= more.comments) { more.comments = i + SHOWN; render(); }
    }
    for (const li of panel.querySelectorAll("[data-id]")) {
      const on = li.dataset.id === id;
      li.classList.toggle("is-on", on);
      if (on) li.setAttribute("aria-current", "true"); else li.removeAttribute("aria-current");
      if (on && show) {
        li.scrollIntoView({ block: "nearest" });
        const go = li.querySelector(".annot-go");
        if (go) go.focus({ preventScroll: true });
      }
    }
  }

  // ---- the window of a comment --------------------------------------------------------------

  function dialogOf(id, title, okText) {
    const dialog = el("dialog", "dlg");
    dialog.id = id;
    dialog.setAttribute("aria-labelledby", id + "-title");
    const form = el("form");
    form.method = "dialog";
    form.noValidate = true;
    const head = el("div", "dlg-h");
    const h2 = el("h2", "", title);
    h2.id = id + "-title";
    const close = push("tb icon dlg-close", "", () => dialog.close(""), "Fermer");
    close.title = "Fermer";
    close.appendChild(Editor.icon("x"));
    head.append(h2, close);
    const body = el("div", "dlg-c");
    const error = el("p", "error");
    error.id = id + "-error";
    error.setAttribute("role", "alert");
    error.hidden = true;
    const foot = el("div", "actions dlg-f");
    const ok = el("button", "btn lg primary", okText);
    ok.type = "submit";
    ok.value = "ok";
    const cancel = el("button", "btn lg ghost", "Annuler");
    cancel.type = "submit";
    cancel.value = "cancel";
    foot.append(el("span", "grow"), ok, cancel);
    form.append(head, body, foot);
    dialog.appendChild(form);
    document.body.appendChild(dialog);
    const fail = (text, field) => {
      error.textContent = text;
      error.hidden = !text;
      if (text && field) field.focus();
    };
    return { dialog, form, h2, body, error, ok, fail };
  }

  function field(id, text, tag, type) {
    const wrap = el("label", "annot-f");
    const input = el(tag || "input", "in");
    input.id = id;
    if (type) input.type = type;
    wrap.append(el("span", "lb", text), input);
    return { wrap, input };
  }

  // Shows a window and answers `submit()` until it says true; resolves to true, or false given up.
  function run(win, focus, submit) {
    return new Promise((resolve) => {
      let done = false, pending = null;
      const send = async () => {
        win.fail("");
        win.ok.disabled = true;
        try { done = await submit(); } catch (err) { win.fail(wordsFor(err)); } finally { win.ok.disabled = false; }
        pending = null;
        if (done && win.dialog.open) win.dialog.close("ok");
      };
      const onSubmit = (e) => {
        if (!e.submitter || e.submitter.value === "cancel") return;
        e.preventDefault();
        if (!pending) pending = send();
      };
      win.form.addEventListener("submit", onSubmit);
      // Échap while the note is being written: what was sent is awaited, the page then shows it
      win.dialog.addEventListener("close", async () => {
        win.form.removeEventListener("submit", onSubmit);
        await pending;
        resolve(done);
      }, { once: true });
      win.fail("");
      win.ok.disabled = false;
      win.dialog.showModal();
      focus.focus();
    });
  }

  const win = dialogOf("annot-dialog", "Nouveau commentaire", "Ajouter");
  const where = el("p", "annot-where");
  const text = field("annot-text", "Commentaire", "textarea");
  text.input.rows = 5;
  text.input.maxLength = MAX_TEXT;
  const secretRow = el("label", "annot-check");
  const secret = el("input");
  secret.type = "checkbox";
  secret.id = "annot-private";
  secretRow.append(secret, el("span", "", "Note privée, lisible seulement avec un mot de passe"));
  const lockBox = el("div", "annot-secret");
  const warn = el("p", "annot-warn");
  warn.id = "annot-warn";
  warn.append(Editor.icon("alert"), el("span", "", "Retenez bien ce mot de passe\u00a0: personne ne peut le retrouver, pas même PurePDF. S'il est perdu, le texte de la note l'est aussi."));
  const same = el("p", "annot-same");
  const sameText = el("span", "", "Le mot de passe de vos notes ouvertes sera repris. ");
  const other = push("annot-link", "En choisir un autre", () => { vaultReuse = false; showSecret(); pass.input.focus(); });
  same.append(sameText, other);
  const pass = field("annot-pass", "Mot de passe (8 caractères au moins)", "input", "password");
  const again = field("annot-pass2", "Le même mot de passe, une seconde fois", "input", "password");
  for (const f of [pass, again]) { f.input.autocomplete = "new-password"; f.input.maxLength = MAX_PASSWORD; }
  pass.input.setAttribute("aria-describedby", "annot-warn");
  lockBox.append(warn, same, pass.wrap, again.wrap);
  win.body.append(where, text.wrap, secretRow, lockBox, win.error);
  let vaultReuse = false;

  function showSecret() {
    lockBox.hidden = !secret.checked;
    same.hidden = !vaultReuse;
    pass.wrap.hidden = again.wrap.hidden = vaultReuse;
  }
  secret.addEventListener("change", () => {
    vaultReuse = secret.checked && !!vault.last;
    showSecret();
    if (secret.checked && !vaultReuse) pass.input.focus();
  });
  // Ctrl+Entrée adds, Entrée alone goes to the next line
  text.input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); win.form.requestSubmit(win.ok); }
  });

  function emptyFields() {
    text.input.value = "";
    pass.input.value = "";
    again.input.value = "";
  }

  const quote = (s) => "« " + (s.length > 90 ? s.slice(0, 90) + "…" : s) + " »";

  // A new comment on `at`: {parts} (a passage) or {point}.
  async function write(at) {
    if (win.dialog.open) return;
    const page = at.parts ? at.parts[0].page : at.point.page;
    const chosenText = at.parts ? wording() : "";
    win.h2.textContent = "Nouveau commentaire";
    win.ok.textContent = "Ajouter";
    where.textContent = "Page " + (page + 1) + (chosenText ? ", sur " + quote(chosenText) : "");
    text.input.value = kept;
    secret.checked = false;
    secretRow.hidden = false;
    vaultReuse = false;
    showSecret();
    let made = null;
    const since = moved, turn = vault.turn;
    const done = await run(win, text.input, async () => {
      const body = text.input.value;
      if (!body.trim()) { win.fail(MESSAGES.annoter_empty_text, text.input); return false; }
      let password;
      if (secret.checked) {
        password = vaultReuse ? vault.last : pass.input.value;
        if (!vaultReuse) {
          if (!password) { win.fail(MESSAGES.annoter_password_required, pass.input); return false; }
          if ([...password].length < MIN_PASSWORD) { win.fail(MESSAGES.annoter_password_short, pass.input); return false; }
          if (password !== again.input.value) { win.fail("Les deux mots de passe sont différents.", again.input); return false; }
        }
      }
      const json = { text: body, password };
      if (at.parts) json.parts = at.parts;
      else json.point = { page, x: Math.max(0, at.point.x - ICON / 2), y: Math.max(0, at.point.y - ICON / 2) };
      made = (await send("comment", json, { own: true, quiet: true }, since)).created[0];
      if (password !== undefined && turn === vault.turn) {
        vault.passwords.set(made, password);
        vault.texts.set(made, { text: body, seal: null });
        vault.last = password;
      }
      return true;
    });
    // given up, the text comes back at the next comment, unless it was meant to be private
    kept = done || secret.checked || turn !== vault.turn ? "" : text.input.value;
    emptyFields();
    if (!done || turn !== vault.turn) return;   // given up, or another document since
    unselect();
    chosen = made;
    await read();
    const cards = Editor.presentation && Editor.presentation.margins;
    if (cards && cards.shown()) cards.choose(made);
    else Editor.openTask("annoter");
    choose(made, false);
    const card = panel.querySelector(".annot-card.is-on");
    if (card) card.scrollIntoView({ block: "nearest" });
    say("Commentaire ajouté.");
  }

  async function edit(it) {
    if (win.dialog.open) return;
    if (it.locked) { Editor.notify("warning", MESSAGES.annoter_locked); return; }
    const since = moved;
    if (it.private && textOf(it) === null && !(await unlock())) return;
    const old = textOf(it);
    if (old === null) { Editor.notify("warning", "Ce mot de passe n'ouvre pas cette note privée."); return; }
    win.h2.textContent = it.private ? "Modifier la note privée" : old ? "Modifier le commentaire" : "Nouveau commentaire";
    win.ok.textContent = old ? "Modifier" : "Ajouter";
    where.textContent = "Page " + (it.page + 1) + (it.excerpt ? ", sur " + quote(it.excerpt) : "");
    text.input.value = old;
    secret.checked = false;
    secretRow.hidden = true;
    showSecret();
    const turn = vault.turn;
    const done = await run(win, text.input, async () => {
      const body = text.input.value;
      if (!body.trim()) { win.fail(MESSAGES.annoter_empty_text, text.input); return false; }
      if (body === old) return true;
      const json = { id: it.id, text: body };
      if (it.private) json.password = vault.passwords.get(it.id);
      await send("change", json, { own: true, quiet: true }, since);
      if (it.private && turn === vault.turn) vault.texts.set(it.id, { text: body, seal: null, was: it.seal });
      return true;
    });
    emptyFields();
    if (!done || turn !== vault.turn) return;
    chosen = it.id;
    say("Commentaire modifié.");
  }

  // ---- the private notes --------------------------------------------------------------------

  const door = dialogOf("annot-unlock", "Ouvrir les notes privées", "Ouvrir");
  const key = field("annot-unlock-pass", "Mot de passe des notes privées", "input", "password");
  key.input.autocomplete = "off";
  door.body.append(el("p", "", "Leur texte sera lisible jusqu'à ce que vous les verrouilliez ou fermiez le document. Il reste chiffré dans le PDF."),
    key.wrap, door.error);

  // `ids`: those notes only (each one costs a derivation of its key). The server answers after some
  // seconds with the notes it had no time for (`left`): asked again while `goesOn` says so.
  async function openWith(password, ids, goesOn = () => true) {
    const turn = vault.turn;
    const all = { opened: 0, damaged: 0 };
    let next = ids;
    do {
      let got = null;
      try {
        got = await call("private/open", { password, ids: next }, { own: true, quiet: true });
      } catch (e) {
        if (!all.opened) throw e;   // the last batch may hold none of this password
        break;
      }
      if (turn !== vault.turn) return all;   // locked, or another document, meanwhile
      for (const [id, words] of Object.entries(got.texts)) {
        vault.texts.set(id, { text: words, seal: got.seals[id] });
        vault.passwords.set(id, password);
        all.opened += 1;
      }
      if (all.opened) vault.last = password;
      all.damaged += got.damaged.length;
      next = got.left;
    } while (next.length && goesOn());
    return all;
  }

  async function unlock() {
    let got = null;
    const done = await run(door, key.input, async () => {
      if (!key.input.value) { door.fail(MESSAGES.annoter_password_required, key.input); return false; }
      try {
        got = await openWith(key.input.value, undefined, () => door.dialog.open);
        if (!got.opened) return false;   // given up before the end
      } catch (e) {
        door.fail(wordsFor(e), key.input);
        key.input.select();
        return false;
      }
      return true;
    });
    key.input.value = "";
    if (done) {
      if (got.damaged) Editor.notify("warning", "Une note privée au moins est abîmée\u00a0: son texte ne peut plus être lu.");
      render();
      if (!panel.contains(document.activeElement) && !ui.lock.hidden) ui.lock.focus({ preventScroll: true });
      say("Notes privées ouvertes.");
    }
    return done;
  }

  function lock() {
    vault.passwords.clear();
    vault.texts.clear();
    vault.last = null;
    vault.turn += 1;
  }

  // The texts opened follow the document: after « Annuler », « Rétablir » or a change, a note whose
  // seal is not the one of the text held is opened again by the password that had opened it.
  async function follow() {
    const again = new Map();   // password -> ids
    for (const it of list.items) {
      const password = it.private && vault.passwords.get(it.id);
      if (!password || (vault.texts.get(it.id) || {}).seal === it.seal) continue;
      again.set(password, [...(again.get(password) || []), it.id]);
    }
    for (const [password, ids] of again) {
      try { await openWith(password, ids); } catch (e) { /* it stays closed */ }
    }
    if (again.size) render();
  }

  // ---- the pane -----------------------------------------------------------------------------

  const buttons = {};
  let panel = null;
  const ui = {};

  function build(body) {
    panel = body;
    body.classList.add("annot");
    ui.note = el("p", "annot-note");
    ui.note.hidden = true;
    body.appendChild(ui.note);
    const add = (id, tool, words, hint) => {
      const b = Editor.registerTool({ id, label: words, hint, icon: TOOLS[tool].icon, task: "annoter",
        onClick: (e) => start(tool, e.detail === 0) });
      b.title = words + " (Ctrl+Maj+" + TOOLS[tool].key + ")";
      b.setAttribute("aria-keyshortcuts", "Control+Shift+" + TOOLS[tool].key);
      b.setAttribute("aria-pressed", "false");
      buttons[tool] = b;
      return b;
    };
    ui.list = el("ul", "annot-list");
    ui.list.setAttribute("aria-label", "Commentaires");
    ui.empty = el("p", "annot-empty", "Sélectionnez un passage ou choisissez un point de la page, puis écrivez ce que vous voulez y retrouver.");
    const fresh = add("comment", "comment", "Nouveau commentaire", "");
    fresh.classList.add("btn", "primary", "annot-new");
    fresh.querySelector(".ci").replaceChildren(Editor.icon("plus"));
    ui.keys = el("p", "annot-keys");
    ui.open = push("btn sm", "Ouvrir les notes privées", () => { unlock(); });
    ui.lock = push("btn sm", "Verrouiller les notes privées", () => { lock(); render(); say("Notes privées verrouillées."); ui.open.focus(); });
    ui.keys.append(ui.open, ui.lock);
    ui.marksTitle = el("h3", "cap annot-h", "Surlignages et ratures");
    ui.marks = el("ul", "annot-marks");
    ui.marks.setAttribute("aria-label", "Surlignages et ratures");
    body.append(add("highlight", "highlight", "Surligner", "En jaune, vert, rose ou bleu"),
      add("strike", "strike", "Raturer", "Barre un passage sans l'effacer"),
      ui.list, ui.empty, fresh, ui.keys, ui.marksTitle, ui.marks);
    body.appendChild(el("h3", "cap annot-h", "Impression"));
    const row = el("label", "annot-check");
    ui.print = el("input");
    ui.print.type = "checkbox";
    ui.print.id = "annot-print";
    ui.print.addEventListener("change", () => { printing = ui.print.checked; });
    row.append(ui.print, el("span", "", "Imprimer les commentaires"));
    body.append(row, names());
  }

  // « Couleurs et auteur »: what each colour means, and the name written on what is added
  function names() {
    const box = el("details", "annot-names");
    box.appendChild(el("summary", "", "Couleurs et auteur"));
    ui.names = {};
    for (const [id, word] of TONES) {
      if (!NAMES[id]) continue;
      const f = field("annot-name-" + id, word, "input", "text");
      const dot = el("i", "annot-dot");
      dot.dataset.tone = id;
      f.wrap.prepend(dot);
      f.input.maxLength = 40;
      f.input.autocomplete = "off";
      f.input.addEventListener("change", () => keep({ names: { [id]: f.input.value } }));
      ui.names[id] = f.input;
      box.appendChild(f.wrap);
    }
    const f = field("annot-author", "Auteur de vos annotations", "input", "text");
    f.input.maxLength = 80;
    f.input.autocomplete = "off";
    f.input.addEventListener("change", () => keep({ author: f.input.value }));
    ui.author = f.input;
    box.append(f.wrap, el("p", "annot-empty", "Ce nom s'écrit dans le PDF avec vos surlignages et vos commentaires, jamais avec une note privée. Laissez-le vide pour ne rien écrire."));
    return box;
  }

  // `sent`: what was just written; a field being typed in is left alone, but for its own reply. A
  // field that only keeps the focus, its text as last shown, follows (a name given by another tab)
  const lastShown = new WeakMap();
  function showSettings(sent = {}) {
    const show = (input, value, was) => {
      if (document.activeElement === input && input.value !== was && input.value !== lastShown.get(input)) return;
      if (input.value !== value) input.value = value;
      lastShown.set(input, input.value);
    };
    for (const [id, input] of Object.entries(ui.names)) show(input, nameOf(id), (sent.names || {})[id]);
    show(ui.author, settings.author, sent.author);
  }

  // in the line of the gestures: a passage marked right after carries the name just typed
  const keep = (values) => inLine(() => sendKeep(values));

  async function sendKeep(values) {
    try {
      settings = await call("settings", values, { method: "PUT", own: true });
      window.dispatchEvent(new Event("editor-annoter-kept"));   // options.js tells the other tabs
    } catch (e) {
      complain(e);
    }
    showSettings(values);
    render();
  }

  // The text of a page is of anyone: bidirectional marks and the like stay inside its own block.
  function words(cls, s) {
    const node = el("span", cls, s);
    node.dir = "auto";
    return node;
  }

  function card(it) {
    const li = el("li", "annot-card");
    li.dataset.id = it.id;
    const page = "page " + (it.page + 1);
    const head = el("div", "annot-top");
    const hue = hueOf(it);
    if (hue) li.dataset.hue = hue;
    head.append(Editor.icon(it.private ? "lock" : "comment"),
      el("span", "annot-page", page + (it.private ? ", note privée" : it.reply ? ", réponse" : "")));
    if (it.level) { const level = el("span", "annot-level", levelOf(it)); level.dataset.level = it.level; head.appendChild(level); }
    const what = (it.private ? "la note privée" : "le commentaire") + " de la page " + (it.page + 1);
    if (!it.locked) {
      const acts = el("span", "annot-acts");
      if (!it.fixed) acts.append(push("annot-link", "modifier", () => edit(it), "Modifier " + what), el("i", "", "·"));
      acts.append(push("annot-link", "supprimer", () => drop(it, true), "Supprimer " + what));
      head.appendChild(acts);
    }
    const go = push("annot-go", "", () => { choose(it.id, false); goTo(it); });
    if (it.excerpt) go.appendChild(words("annot-quote", quote(it.excerpt)));
    const said = textOf(it);
    go.appendChild(said === null ? el("span", "annot-shut", "Texte verrouillé") : words("annot-said", (said.length > CARD_TEXT ? said.slice(0, CARD_TEXT) + "…" : said) || "(sans texte)"));
    const by = [it.author, dateOf(it.modified || it.created)].filter(Boolean).join(", ");
    if (by) go.appendChild(words("annot-by", by));
    li.append(head, go);
    return li;
  }

  function markRow(it) {
    const li = el("li", "annot-mark");
    li.dataset.id = it.id;
    const go = push("annot-go", "", () => { choose(it.id, false); goTo(it); });
    const dot = el("i", "annot-dot");
    if (it.kind === "highlight" && it.tone !== "other") dot.dataset.tone = it.tone;
    else if (/^#[0-9a-f]{6}$/i.test(it.color || "")) dot.style.background = it.color;
    if (it.kind !== "highlight") dot.classList.add("annot-line");
    const tones = Object.fromEntries(TONES);
    const kind = it.kind !== "highlight" ? KINDS[it.kind] : it.tone === "other" ? "Autre couleur" : nameOf(it.tone) || tones[it.tone];
    const body = el("span", "annot-mark-t");
    body.append(words("annot-said", it.excerpt || "(sans texte)"), el("span", "annot-by", kind + ", page " + (it.page + 1)));
    go.append(dot, body);
    li.appendChild(go);
    if (!it.locked) {
      const b = push("tb icon annot-x", "", () => drop(it, false), "Supprimer " + (it.kind === "highlight" ? "le surlignage" : it.kind === "strikeout" ? "la rature" : "le soulignement") + " de la page " + (it.page + 1));
      b.title = "Supprimer";
      b.appendChild(Editor.icon("x"));
      li.appendChild(b);
    }
    return li;
  }

  async function drop(it, commentOnly) {
    // the focus goes to the next line of the same list, never lost with the button pressed
    const row = panel.querySelector('[data-id="' + CSS.escape(it.id) + '"]');
    const rows = row ? [...row.parentNode.children] : [];
    const near = row && (rows[rows.indexOf(row) + 1] || rows[rows.indexOf(row) - 1]);
    const next = near && near.dataset.id;
    const ok = await change("remove", { ids: [it.id], comment_only: commentOnly },
      commentOnly ? (it.private ? "Note privée supprimée." : "Commentaire supprimé.") : it.kind === "highlight" ? "Surlignage supprimé." : "Annotation supprimée.");
    if (!ok) return;
    await read();
    const to = next && panel.querySelector('[data-id="' + CSS.escape(next) + '"] .annot-go');
    (to || buttons.comment).focus({ preventScroll: true });
  }

  function fill(ul, items, make, key) {
    ul.replaceChildren(...items.slice(0, more[key]).map(make));
    if (items.length > more[key]) {
      const li = el("li");
      li.appendChild(push("btn sm", "Afficher la suite (" + (items.length - more[key]) + ")", () => {
        const from = more[key];
        more[key] += SHOWN;
        render();
        const go = ul.querySelectorAll(".annot-go")[from];
        if (go) go.focus();
      }));
      ul.appendChild(li);
    }
    ul.hidden = !items.length;
  }

  function render() {
    const open = !!Editor.state.doc;
    const all = open ? comments() : [];
    const marks = open ? list.items.filter((it) => KINDS[it.kind] && !(it.comment && it.made_as === "comment")) : [];
    const held = document.activeElement && panel.contains(document.activeElement)
      ? { id: (document.activeElement.closest("[data-id]") || { dataset: {} }).dataset.id, cls: document.activeElement.className } : null;
    const hint = panel.parentNode.querySelector(".ph p");
    if (hint) hint.textContent = !open ? "Aucun document ouvert" : all.length ? plural(all.length, "commentaire", "commentaires") + " dans ce document" : "Aucun commentaire dans ce document";
    for (const b of Object.values(buttons)) b.disabled = !open;
    ui.note.hidden = !(open && !list.allowed);
    ui.note.textContent = MESSAGES.annoter_forbidden;
    fill(ui.list, all, card, "comments");
    ui.empty.hidden = !open || !!all.length;
    fill(ui.marks, marks, markRow, "marks");
    ui.marksTitle.hidden = !marks.length;
    const secrets = all.filter((it) => it.private);
    const opened = secrets.filter((it) => textOf(it) !== null).length;
    ui.keys.hidden = !secrets.length;
    ui.open.hidden = opened === secrets.length;
    ui.lock.hidden = !opened;
    Editor.setTaskBadge("annoter", all.length);
    if (chosen && !itemOf(chosen)) chosen = null;
    if (chosen) choose(chosen, false);
    if (held && held.id && !panel.contains(document.activeElement)) {
      const li = panel.querySelector('[data-id="' + CSS.escape(held.id) + '"]');
      const back = li && [...li.querySelectorAll("button")].find((b) => b.className === held.cls);
      if (back) back.focus({ preventScroll: true });
    }
    window.dispatchEvent(new Event("editor-annotations"));   // presentation.js shows them in its margins
  }

  // ---- reading ------------------------------------------------------------------------------

  let asked = null;   // {revision, promise} of the reading under way
  function read() {
    const rev = revision();
    if (rev === null || list.revision === rev) return Promise.resolve();
    if (asked && asked.revision === rev) return asked.promise;
    const mine = ++reading;
    const promise = (async () => {
      let got = null;
      try {
        got = await Editor.api("/api/annoter/list?rev=" + rev, { quiet: true, background: true });
      } catch (e) {
        got = null;
      }
      if (mine !== reading || rev !== revision()) return;
      asked = null;
      if (!got) return;
      list = got;
      render();
      draw();
      follow();
    })();
    asked = { revision: rev, promise };
    return promise;
  }

  function sync() {
    const doc = Editor.state.doc;
    if (revision() !== seen) {
      seen = revision();
      if (!working) moved += 1;
    }
    if (!doc && list.revision !== null) {
      list = { revision: null, allowed: true, items: [] };
      render();
    }
    draw();
    read();
  }

  // another document, or none: nothing of the previous one stays
  function forget() {
    lock();
    moved += 1;
    known = { revision: null, words: new Map() };
    chosen = null;
    kept = "";
    printing = false;
    more.comments = more.marks = SHOWN;
    list = { revision: null, allowed: true, items: [] };
    asked = null;
    reading++;
    if (ui.print) ui.print.checked = false;
    if (win.dialog.open) { emptyFields(); win.dialog.close(""); }
    if (door.dialog.open) door.dialog.close("");
    render();
    sync();
  }

  // ---- printing (print.js) ------------------------------------------------------------------

  // What the printing of `pages` needs: {url(page), marks(page), sheet()}. Without the comments, a
  // page that holds notes is drawn without their icons (a page whose list could not be read too);
  // with them, each one carries a number that the last sheets give with its text.
  async function forPrint(pages) {
    const withNotes = printing;
    await read();
    const known = current();
    const all = known ? comments().filter((it) => pages.includes(it.page)) : [];
    const number = new Map(all.map((it, i) => [it.id, i + 1]));
    const held = new Set(all.filter((it) => it.kind === "note").map((it) => it.page));
    const plain = (i, url) => url.replace("/page/" + i + ".png?", "/page/" + i + "/print.png?");
    return {
      url: (i, url) => (!withNotes && (!known || held.has(i)) ? plain(i, url) : url),
      marks: (i) => (!withNotes ? [] : all.filter((it) => it.page === i).map((it) => {
        const page = Editor.state.doc.pages[i];
        const tag = el("b", "print-note", String(number.get(it.id)));
        const [x, y] = it.kind === "note" ? [it.rect[2], it.rect[1]] : [it.rect[2], it.rect[1]];
        tag.style.left = Math.min(97, x / page.width * 100) + "%";
        tag.style.top = Math.max(0, y / page.height * 100) + "%";
        return tag;
      })),
      sheet: () => {
        if (!withNotes || !all.length) return null;
        const box = el("section", "print-comments");
        box.appendChild(el("h1", "", "Commentaires"));
        const ol = el("ol");
        for (const it of all) {
          const li = el("li");
          const by = ["Page " + (it.page + 1), it.author, dateOf(it.modified || it.created)].filter(Boolean).join(", ");
          li.appendChild(words("print-by", by));
          if (it.excerpt) li.appendChild(words("print-quote", quote(it.excerpt)));
          li.appendChild(words("print-text", it.private ? "Note privée (texte non imprimé)" : it.text));
          ol.appendChild(li);
        }
        box.appendChild(ol);
        return box;
      },
    };
  }

  // ---- wiring -------------------------------------------------------------------------------

  Editor.registerPanel({ id: "annoter", title: "Commentaires", task: "annoter", render: build });
  render();

  Editor.annoter = {
    arm, mark, passage, forPrint, start, act, edit, say, dropNote, hueOf, levelOf, noteMenu, toneMenu,
    allowed: () => list.allowed,
    printing: () => printing,   // « Imprimer les commentaires », for imprimer.js
    locked: MESSAGES.annoter_locked, forbidden: MESSAGES.annoter_forbidden, empty: MESSAGES.annoter_empty_text,
    maxText: MAX_TEXT,
    tone: () => tone,
    quit: () => { if (armed) Editor.quitTool(); },
    armed: () => armed,
    items: () => (current() ? list.items : null),
    textOf, dateOf, unlock,   // presentation_marges.js
  };

  Editor.ready.then(() => { if (Editor.selection) Editor.selection.hooks.annotate = menuEntries; });
  const readSettings = () => Editor.api("/api/annoter/settings", { quiet: true, background: true })
    .then((got) => { settings = got; showSettings(); render(); }, () => showSettings());
  readSettings();
  // step 98: another tab renamed a colour or changed the author (in the line of the writes of this one)
  window.addEventListener("editor-e58-told", () => { inLine(readSettings); });

  Editor.on("open", () => { if (armed) Editor.quitTool(); forget(); });
  Editor.on("change", sync);
  window.addEventListener("resize", draw);
  if (window.ResizeObserver) {
    const watch = new ResizeObserver(draw);
    watch.observe(viewer);
    watch.observe($("page-column"));
  }
  sync();
})();
