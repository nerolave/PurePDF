/*
 * presentation_remplir.js: step 99-remplir, « Remplir » in the mode « Présentation » (E).
 *
 * Off at each entry: the presentation stays read only until the user asks for it. On:
 *
 *   A field of the form is filled where it is: the controls of formulaire.js, which write as in the
 *   editor (one write per value, the scripts of the PDF under the same rules). Tab and Maj+Tab go from
 *   field to field through all the pages, a group of radio buttons being one stop; past the last one
 *   Tab goes to the bar. A box clicked gives the focus back: the arrows keep turning the pages.
 *   A box only drawn is ticked by a click on it (within NEAR points of its edge, not the 15 of the
 *   tool « Cocher », whose marks are moved before they are written): /api/cocher/write, once.
 *   Elsewhere on the page a click opens a small text, written by /api/textlayer/add in the style of the
 *   tool « Texte », its first line across the point clicked. A text of the editor clicked is opened
 *   again; emptied, it is removed. A click that leaves a field only leaves it.
 *
 *   Letters, digits and signs run no command of the presentation meanwhile: typed with nothing open,
 *   they say to click first (« Camille » would turn on the highlighter, « 3 » lay three pages).
 *   Échap ends the typing, then « Remplir », then the presentation. A typing in progress is written
 *   before any of these, before a click elsewhere, before the window closes (Editor.holdTexts): a text
 *   the engine refuses stays open, and says why.
 *   Each change is a step of the presentation (Editor.presentation.through): Ctrl+Z takes it back.
 *   What is filled is kept at the end without a question.
 *
 * presentation.js catches every event of the mode: owns() and ownsKey() tell it those of a control or
 * of the text, key() the keys of this file, click() a click on a page.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const viewer = document.getElementById("viewer");
  const layer = document.getElementById("form-layer");
  if (!Editor || !Editor.presentation || !viewer || !layer) return;
  const stand = Editor.presentation;

  const NEAR = 4;      // points between a click and the edge of the box it ticks
  const HELLO = "Remplir\u00a0: cliquez dans un champ, sur une case, ou sur la page pour y écrire. Échap pour terminer";
  const LOCKED = "Ce champ est verrouillé par le PDF";
  const FIELDS_ONLY = "Remplir\u00a0: les restrictions de ce PDF ne permettent que ses champs, pas d'écrire sur la page";
  const FORBIDDEN = "Les restrictions de ce PDF interdisent de le remplir";
  const TOLD = {
    textlayer_off_page: "Ce texte sort de la page\u00a0: raccourcissez-le ou passez à la ligne",
    unsupported_chars: "La police choisie ne sait pas écrire un de ces caractères",
    text_too_long: "Ce texte est trop long",
    richtext_text_too_long: "Ce texte est trop long",
    input_kept: "Non écrit\u00a0: une saisie est en cours dans l'éditeur",
  };

  let on = false;
  let rights = { fields: true, page: true };
  let area = null;     // the text being typed: {el, page, x, y, size, step, edit, sending}: x, y displayed points
  let last = null;     // the key of the field left last: Tab goes on from it
  let list = [];       // the stops of Tab: one entry per field to fill, in the order of the pages
  let going = false;   // the next field is on a page being shown
  let clicked = null;      // the list the mouse or the finger went into
  let early = null;    // {text, over}: typed between a click and the text it opens; over: left already

  // ---- geometry: the unrotated page and the page displayed ------------------------------------

  function toPage(page, x, y) {
    const [a, b, c, d, e, f] = page.derotation;
    return [a * x + c * y + e, b * x + d * y + f];
  }
  function toShown(page, x, y) {
    const [a, b, c, d, e, f] = page.derotation, det = a * d - b * c, u = x - e, v = y - f;
    return [(d * u - c * v) / det, (a * v - b * u) / det];
  }
  function shownRect(page, r) {
    const [ax, ay] = toShown(page, r[0], r[1]), [bx, by] = toShown(page, r[2], r[3]);
    return [Math.min(ax, bx), Math.min(ay, by), Math.max(ax, bx), Math.max(ay, by)];
  }
  const inside = (r, x, y, room) => x >= r[0] - room && x <= r[2] + room && y >= r[1] - room && y <= r[3] + room;

  // ---- on and off -------------------------------------------------------------------------------

  // Resolves to true once on. The mark of the presentation is taken first: what is filled from here
  // on is what Ctrl+Z may take back.
  async function start() {
    try {
      rights = await Editor.api("/api/remplir/droits", { quiet: true });
    } catch (e) { return false; }
    if (!rights.fields && !rights.page) { stand.say(FORBIDDEN); return false; }
    if (!await stand.through(async () => {}) || !stand.active()) return false;
    try { await window.EditorTexte.ready(); } catch (e) { return false; }
    on = true;
    last = null;
    readList();
    stand.say(rights.page ? HELLO : FIELDS_ONLY);
    return true;
  }

  function stop() {
    settle();
    on = false;
    going = false;
  }

  // ---- the fields -------------------------------------------------------------------------------

  const keyOf = (f) => f.page + ":" + f.xref;
  const isBox = (el) => el.type === "checkbox" || el.type === "radio";
  const isText = (el) => el.tagName === "TEXTAREA" || (el.tagName === "INPUT" && !isBox(el));
  function control() {
    const el = document.activeElement;
    return on && el && el.classList && el.classList.contains("e08f-field") && layer.contains(el) ? el : null;
  }

  // one stop per field: the chosen button of a radio group, else its first one
  async function readList() {
    const doc = Editor.state.doc;
    if (!on || !doc || !window.EditorFormFields) return;
    let reply;
    try { reply = await window.EditorFormFields.read(); } catch (e) { return; }
    if (!on || Editor.state.doc !== doc) return;
    const groups = new Map();
    list = [];
    for (const f of [...reply.fields].sort((a, b) => a.page - b.page || a.tab - b.tab)) {
      if (f.readonly) continue;
      const id = f.kind === "radio" ? f.page + ":" + f.name : null;
      if (id && groups.has(id)) {
        const stop_ = groups.get(id);
        stop_.keys.push(keyOf(f));
        if (f.value) stop_.field = f;
        continue;
      }
      const stop_ = { field: f, keys: [keyOf(f)] };
      if (id) groups.set(id, stop_);
      list.push(stop_);
    }
  }
  Editor.on("change", () => { if (on) readList(); });

  const drawn = (key) => layer.querySelector('.e08f-field[data-key="' + key + '"]');

  // Tab: the field after the one left last, else the first one of the page shown. False when there is
  // none that way: the focus goes to the bar.
  function toField(way) {
    let at = last ? list.findIndex((s) => s.keys.includes(last)) : -1;
    if (at >= 0) at += way;
    else {
      const page = stand.page();
      at = list.findIndex((s) => s.field.page >= page);
      if (way < 0) at = (at < 0 ? list.length : at) - 1;
    }
    return goTo(at);
  }
  function goTo(at) {
    const stop_ = list[at];
    if (!stop_) { last = null; return false; }
    const f = stop_.field, page = Editor.state.doc.pages[f.page];
    last = keyOf(f);
    stand.reveal(f.page, shownRect(page, f.rect));
    const el = drawn(last);
    if (el) { take(el); return true; }
    // the controls of a page come into sight with it, a moment later: the keys wait meanwhile
    going = true;
    const until = performance.now() + 2000, key = last;
    const look = () => {
      if (!going) return;
      const found = drawn(key);
      if (found) { going = false; take(found); }
      else if (on && performance.now() < until) requestAnimationFrame(look);
      else going = false;
    };
    requestAnimationFrame(look);
    return true;
  }
  function take(el) {
    clicked = null;
    el.focus({ preventScroll: true });
    if (isText(el)) el.select();
  }

  // ---- the boxes only drawn, the texts: what a click on a page does -------------------------------

  // the mark a tick already there draws: small, in the middle of the box, never a rectangle
  function ticked(box, drawings) {
    return drawings.some((d) => {
      const w = Math.max(d.rect[2] - d.rect[0], d.rect[3] - d.rect[1]);
      return !d.kind && d.ops.length && d.ops.every((op) => op === "l" || op === "c")
        && w > 0.3 * box.side && w < 1.3 * box.side && inside(box.rect, d.center[0], d.center[1], 0);
    });
  }

  // one of three squares or more that touch, in one row as it is read: a postal code, a date, one
  // character in each. Boxes with a blank between them, one under the other or in a table are ticked
  function inGrid(box, shapes, turned) {
    if (box.kind === "circle") return false;
    const along = turned ? 1 : 0, across = 1 - along, slack = 0.06 * box.side;
    const long = (s, k) => s.rect[k + 2] - s.rect[k];
    const like = shapes.filter((s) => [0, 1].every((k) => Math.abs(long(s, k) - long(box, k)) <= 2 * slack));
    const beside = (from, k, way) => like.find((s) => Math.abs(s.center[1 - k] - from.center[1 - k]) <= slack
      && Math.abs(s.center[k] - from.center[k] - way * long(box, k)) <= slack);
    if (beside(box, across, 1) || beside(box, across, -1)) return false;
    let count = 1;
    for (const way of [1, -1]) for (let s = box; (s = beside(s, along, way)) && count < 3;) count++;
    return count >= 3;
  }

  // one write, counted as a step of the presentation; true once done, else its reason is told
  function write(path, json, done) {
    return stand.through(async () => {
      try {
        await Editor.api(path, { json, quiet: true, own: true });
      } catch (e) {
        tell(TOLD[e.code] || "Non écrit\u00a0: réessayez");
        return false;
      }
      if (done) tell(done, true);
      return true;
    }, false);
  }
  function tell(text, good) {
    if (stand.active()) stand.say(text);
    else if (!good) Editor.notify("error", text);
  }

  // One click after the other, each to its end: a box clicked is ticked even when the next press, Échap
  // or the end of the presentation comes before the page told what is under it.
  let clicks = Promise.resolve(), reading = 0, opened = 0;
  Editor.on("open", () => { opened++; });
  function click(spot) {
    if (!on || !spot || !Editor.state.doc) return;
    if (!rights.page) { stand.say(FIELDS_ONLY); return; }
    const mine = early = { text: "", over: false }, before = clicks, doc = opened;
    const spotted = toPage(Editor.state.doc.pages[spot.page], spot.x, spot.y);
    reading++;
    clicks = before.then(() => (doc === opened ? at(spot, spotted, mine, doc) : null)).catch(console.error).finally(() => { reading--; });
  }
  async function at(spot, [x, y], mine, doc) {
    let boxes, texts;
    try {
      await stand.idle();   // the text just left is written first
      [boxes, texts] = await Promise.all([Editor.api("/api/cocher/drawings/" + spot.page, { quiet: true }),
        Editor.api("/api/textlayer/list", { json: { page: spot.page }, quiet: true })]);
    } catch (e) {
      if (early === mine) early = null;
      tell("Cette page n'a pas pu être lue");
      return;
    }
    if (early === mine) early = null;
    const typed = mine.text;
    if (!Editor.state.doc || doc !== opened) return;
    // for a text: left meanwhile with nothing typed, or a text refused that came back
    const late = mine.over ? !typed.trim() : !on || (area && !area.sending);
    const text = texts.objects.find((o) => o.editable && inside(o.rect, x, y, 0));
    if (text) { if (late) return; reopen(text, typed); if (mine.over) commit(); return; }
    const gap = (s) => Math.hypot(s.center[0] - x, s.center[1] - y);
    const box = boxes.shapes.filter((s) => inside(s.rect, x, y, NEAR)).sort((a, b) => gap(a) - gap(b))[0];
    if (!box || inGrid(box, boxes.shapes, Editor.state.doc.pages[spot.page].rotation % 180 !== 0)) { if (late) return; type(spot, typed); if (mine.over) commit(); return; }
    if (ticked(box, boxes.drawings) || boxes.written.some((c) => inside(box.rect, c[0], c[1], 0))) { stand.say("Case déjà cochée"); return; }
    await write("/api/cocher/write", { page: spot.page, marks: [{ x: box.center[0], y: box.center[1], side: box.side,
      mark: box.kind === "circle" ? "point" : "coche" }] }, "Case cochée (Ctrl+Z pour revenir en arrière)");
  }

  // ---- the text typed on the page -----------------------------------------------------------------

  // its look is the one the engine writes: the font, the size, the step between two lines
  function open(page, x, y, look, edit, typed) {
    const el = document.createElement("textarea");
    el.className = "remplir-text";
    el.rows = 1;
    el.spellcheck = false;
    el.setAttribute("aria-label", edit ? "Texte à modifier" : "Texte à écrire sur la page");
    el.classList.toggle("is-old", !!edit);
    el.value = typed || (edit ? edit.settings.text : "");
    const type_ = window.EditorTexte.face(look);
    Object.assign(el.style, { fontFamily: type_.family, lineHeight: String(type_.step), color: look.color,
      fontWeight: look.bold ? "700" : "400", fontStyle: look.italic ? "italic" : "normal",
      textDecoration: [look.underline ? "underline" : "", look.strike ? "line-through" : ""].join(" ").trim() || "none" });
    area = { el, page, x, y, size: Number(look.size), look, edit, sending: false };
    el.addEventListener("input", fit);
    viewer.appendChild(el);
    place();
    el.focus({ preventScroll: true });
    if (edit && !typed) el.select();
  }

  function type(spot, typed) {
    const look = { ...window.EditorTexte.choice }, size = Number(look.size), page = Editor.state.doc.pages[spot.page];
    const step = window.EditorTexte.face(look).step * size;
    open(spot.page, spot.x, Math.max(0, Math.min(spot.y - step / 2, page.height - step)), look, null, typed);
  }

  function reopen(o, typed) {
    const s = o.settings, page = Editor.state.doc.pages[o.page];
    if (s.runs.length > 1 || o.missing_font || s.rotation !== page.rotation) {
      stand.say("Ce texte a une mise en forme particulière\u00a0: il se modifie dans l'éditeur");
      return;
    }
    const [x, y] = toShown(page, s.x, s.y);
    open(o.page, x, y, { ...s, ...s.runs[0], lineHeight: s.line_height }, o, typed);
  }

  function place() {
    if (!area) return;
    const slot = viewer.querySelector('.page-slot[data-page="' + area.page + '"]');
    if (!slot) return;
    const z = Editor.state.zoom;
    area.el.style.fontSize = area.size * z + "px";
    area.el.style.left = slot.offsetLeft + area.x * z + "px";
    area.el.style.top = slot.offsetTop + area.y * z + "px";
    fit();
  }
  // as wide and as high as its text, whatever the browser
  function fit() {
    if (!area) return;
    const el = area.el;
    el.style.width = el.style.height = "0";
    el.style.width = el.scrollWidth + 8 + "px";
    el.style.height = el.scrollHeight + "px";
  }

  function close(a) {
    if (area === a) area = null;
    a.el.remove();
  }

  // Resolves to true when nothing is left to write; refused, the text stays open to be corrected.
  async function commit() {
    const a = area;
    if (!a) return true;
    if (a.sending) return a.sending;
    if (!Editor.state.doc) { close(a); return true; }
    const text = a.el.value.replace(/\s+$/, ""), was = a.edit && a.edit.settings;
    if (was ? text === was.text : !text.trim()) { close(a); return true; }
    const { look } = a, page = Editor.state.doc.pages[a.page];
    let path = "/api/textlayer/add", json, done = "Texte écrit (Ctrl+Z pour revenir en arrière)";
    if (was) {
      path = text.trim() ? "/api/textlayer/edit" : "/api/textlayer/delete";
      json = { page: a.page, id: a.edit.id, text };
      if (!text.trim()) { delete json.text; done = "Texte retiré (Ctrl+Z pour revenir en arrière)"; }
    } else {
      const [x, y] = toPage(page, a.x, a.y);
      json = { page: a.page, x, y, text, font: look.font, size: a.size, color: look.color, bold: !!look.bold,
               italic: !!look.italic, underline: !!look.underline, strike: false, highlight: null, align: look.align,
               line_height: Number(look.lineHeight) || 1, rotation: page.rotation || 0 };
    }
    a.el.readOnly = true;
    if (document.activeElement === a.el) a.el.blur();
    a.sending = write(path, json, done).then((ok) => {
      a.sending = false;
      if (ok || !a.el.isConnected) { close(a); return true; }
      a.el.readOnly = false;
      if (on && stand.active() && (!area || area === a)) { area = a; a.el.focus({ preventScroll: true }); return false; }
      // the presentation is over, or another text open: the one refused is told whole, to be typed again
      Editor.notify("warning", "Texte non écrit sur la page " + (a.page + 1) + "\u00a0: «\u00a0" + text + "\u00a0»");
      close(a);
      return true;
    });
    return a.sending;
  }

  // the typing in progress, of a field or of a text, is written and left
  function settle() {
    if (early) { early.over = true; early = null; }
    const el = control();
    if (el) { last = el.dataset.key; el.blur(); }
    if (area) commit();
    return !!el;
  }

  if (Editor.holdTexts) Editor.holdTexts({ ask: async () => { await clicks; return commit(); }, pending: () => reading > 0 || (!!area && !!area.el.value.trim()) });

  // ---- what presentation.js asks ------------------------------------------------------------------

  const typing = () => !!area && document.activeElement === area.el;
  const WRITES = /^(a|c|v|x|y|z|enter|backspace|delete|home|end|arrow.*|control|shift)$/i;

  // the keys the control or the text takes itself; e.key is missing for a paste or a cut
  function ownsKey(e) {
    const el = control();
    if (!el && !typing()) return false;
    if (!e.key) return !el || isText(el);
    if (/^(Escape|Tab|F\d+)$/.test(e.key)) return false;
    if (el && el.tagName === "SELECT") return !e.ctrlKey && !e.metaKey && (!e.altKey || /^Arrow(Up|Down)$/.test(e.key));
    if (e.altKey && !e.ctrlKey) return false;
    if (el && isBox(el)) return !e.ctrlKey && !e.metaKey && (e.key === " " || (el.type === "radio" && /^Arrow/.test(e.key)));
    if (!el && e.ctrlKey && e.key === "Enter") return false;
    return (e.ctrlKey && !e.altKey) || e.metaKey ? WRITES.test(e.key) : true;
  }

  // the keys of this file; true: taken
  function key(e) {
    if (!on) return false;
    if (going) { if (e.key === "Escape") going = false; return true; }
    // Ctrl+Z right after a click: the presentation takes back what this click does
    if (early && !early.text && e.ctrlKey && !e.altKey && !e.shiftKey && /^z$/i.test(e.key)) return false;
    if (early && e.key !== "Tab") {
      if (e.key === "Escape" || (e.key === "Enter" && e.ctrlKey)) settle();
      else if (e.key === "Enter") early.text += "\n";
      else if (e.key === "Backspace") early.text = early.text.slice(0, -1);
      else if (e.key.length === 1 && e.ctrlKey === e.altKey && !e.metaKey) early.text += e.key;
      return true;
    }
    // back from the bar, entered past the last field: that field again
    if (e.key === "Tab" && e.shiftKey && !e.ctrlKey && !e.altKey && list.length
        && document.activeElement === document.querySelector("#e89-bar button")) return goTo(list.length - 1);
    const el = control(), busy = !!el || typing();
    if (busy && (e.key === "Escape" || (e.key === "Enter" && e.ctrlKey))) { settle(); return true; }
    if (e.key === "Tab" && !e.ctrlKey && !e.altKey && (busy || document.activeElement === document.body
        || !document.activeElement)) {
      if (el) last = el.dataset.key;
      const there = toField(e.shiftKey ? -1 : 1);
      if (!there) settle(); else if (area) commit();
      return there;
    }
    // a command key while typing (Ctrl+S, F5) runs nothing of the presentation
    if (busy && (!el || !isBox(el) || e.key === "F5")) return true;
    const free = !document.activeElement || document.activeElement === document.body || busy;
    if (!free || e.key.length !== 1 || e.key === " " || e.ctrlKey !== e.altKey || e.metaKey) return false;
    stand.say("Cliquez d'abord dans un champ, ou sur la page à l'endroit où écrire. Échap pour terminer");
    return true;
  }

  // the gestures left to a control, to the text; a box the PDF cannot tick is a box only drawn
  function owns(e) {
    if (!on || !e.target || !e.target.closest) return false;
    if (/^(drag|drop|contextmenu)/.test(e.type)) return false;
    if (area && area.el === e.target) return true;
    if (!layer.contains(e.target) || e.target === layer || e.target.closest(".e08f-noap")) return false;
    if (e.target.closest(".e08f-other")) {
      if (e.type === "click") {
        stand.say(e.target.closest(".e08f-sig") ? "Signez dans l'éditeur, après la présentation"
          : "Ce bouton du PDF est sans effet ici");
      }
      return false;
    }
    if (e.type === "pointerdown") {
      const shut = e.target.closest(".e08f-field");
      if (shut && shut.disabled) stand.say(LOCKED);
      if (early) { early.over = true; early = null; }
      if (area) commit();
      clicked = e.target.closest("select");
    }
    // a box ticked by the mouse or the finger leaves the keys to the pages
    if (e.type === "click" && e.detail > 0 && isBox(e.target)) {
      const el = e.target;
      last = el.dataset.key;
      setTimeout(() => el.blur(), 0);
    }
    return true;
  }

  // a press out of the controls: what was typed is written
  function press() { if (on) settle(); }

  // a choice made in a list by the mouse or the finger leaves the keys to the pages, as a box does;
  // the keyboard, that came by Tab, keeps its list
  layer.addEventListener("change", (e) => {
    if (!on || e.target !== clicked) return;
    last = clicked.dataset.key;
    setTimeout(() => { if (clicked === e.target) { clicked = null; e.target.blur(); } }, 0);
  });

  // what the editor says of a write (a value refused, a message of the PDF) is behind the presentation
  const notify = Editor.notify;
  Editor.notify = function (kind, text) {
    if (on && stand.active() && typeof text === "string") stand.say(text);
    return notify.apply(this, arguments);
  };

  // a value written is a step of the presentation, whoever wrote it
  if (Editor.watchCalls) Editor.watchCalls({ after: (path) => { if (on && path === "/api/overlay/field") stand.counted(); } });

  stand.filler = { start, stop, settle, press, click, owns, ownsKey, key, place, on: () => on, typing,
    reading: () => reading > 0, done: () => clicks };
})();
