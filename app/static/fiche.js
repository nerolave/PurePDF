/*
 * fiche.js: the revision sheet made of the highlighted passages (step 90).
 *
 * The command « Fiche de révision » of the task « Annoter » shows the pane « Fiche » in the place
 * of « Commentaires »; « Commentaires », in its header, or any task of the rail brings that one back.
 *
 * The engine reads the document and gives the passages clean, under their title and with the
 * meaning of their colour (GET /api/fiche, asked again while « complete » is false). This page
 * holds what the user makes of them: « Par titre » or « Par couleur », the order inside a group,
 * the passages set aside. These choices last while the document is open; « Rétablir l'ordre »
 * drops them. The copy and the files are made by the engine from the ids, in their order.
 *
 * Every text of the document is written by textContent, never as HTML.
 */
(function () {
  "use strict";

  const SHOWN = 200;       // passages shown at once, then « Afficher la suite »
  const COMMENT = 600;     // characters of a comment shown in the pane; whole in the copy
  const MODES = [["title", "Par titre"], ["color", "Par couleur"]];
  const TONES = ["yellow", "green", "pink", "blue", "other"];
  const FORMATS = [["md", "Markdown (.md)", "pages"], ["docx", "Word (.docx)", "convert"], ["pdf", "PDF (.pdf)", "pages"]];
  const COPY_FORBIDDEN = "Ce PDF interdit la copie de son contenu\u00a0: la fiche en contiendra des passages sans ces restrictions. Continuer\u00a0?";
  const MESSAGES = {
    stale_revision: "Le document vient de changer\u00a0: la fiche se met à jour. Recommencez.",
    fiche_empty: "La fiche ne contient aucun passage.",
    fiche_too_long: "Ce document est trop long à lire\u00a0: la fiche n'a pas été faite.",
    invalid_input: "Cette action n'a pas abouti. Réessayez.",
    bad_path: "Indiquez un nom de fichier.",
    wrong_extension: (d) => "Le nom du fichier doit se terminer par " + (d.extension || "") + ".",
    is_directory: "Ce chemin désigne un dossier\u00a0: indiquez un nom de fichier.",
    folder_not_found: "Le dossier de destination n'existe pas.",
    is_current_document: "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
    write_failed: "Le fichier n'a pas pu être écrit. Les fichiers existants sont intacts.",
    bad_name: "Ce nom de fichier est refusé par Windows\u00a0: retirez les caractères < >\u00a0: \" |\u00a0? * et gardez-le sous 255 caractères.",
  };

  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const ui = {};
  let shown = false;             // the pane is in the place of « Commentaires »
  let by = "title";
  let sheet = null;              // the last answer of the engine
  let failed = false;
  let limit = SHOWN;
  let mine = { title: null, color: null };   // the ids in the order chosen, by mode
  let aside = new Set();         // ids set aside
  let scan = false;              // the pages are images without a text the OCR has read
  let canRead = false;           // the OCR is installed

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function push(cls, text, run) {
    const b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", run);
    return b;
  }

  const live = el("div", "sr-only");
  live.id = "fiche-live";
  live.setAttribute("aria-live", "polite");
  document.body.appendChild(live);
  const say = (text) => { live.textContent = text; };

  const revision = () => (Editor.state.doc ? Editor.state.doc.revision : null);
  const current = () => !!sheet && sheet.revision === revision();
  const plural = (n, one, many) => n + " " + (n > 1 ? many : one);
  const start = (p) => (p.text.length > 60 ? p.text.slice(0, 60) + "…" : p.text) || "passage sans texte";

  function messageOf(e) {
    const m = MESSAGES[e && e.code];
    if (typeof m === "function") return m((e && e.data) || {});
    return m || (e instanceof Editor.ApiError ? Editor.messageFor(e) : MESSAGES.invalid_input);
  }

  // ---- the passages, in the order chosen ----------------------------------------------------

  const natural = (mode) => (mode === "title" ? sheet.passages
    : TONES.flatMap((t) => sheet.passages.filter((p) => p.tone === t)));

  // The order chosen, a passage highlighted since put after the one it follows in the document.
  function ordered(mode) {
    const all = natural(mode);
    if (!mine[mode]) return all;
    const known = new Map(all.map((p) => [p.id, p]));
    const ids = mine[mode].filter((id) => known.has(id));
    if (ids.length < all.length) {
      const held = new Set(ids);
      const after = new Map();     // id -> the ids to put after it
      let last = null;
      for (const p of all) {
        if (held.has(p.id)) last = p.id;
        else after.set(last, [...(after.get(last) || []), p.id]);
      }
      return [...(after.get(null) || []), ...ids.flatMap((id) => [id, ...(after.get(id) || [])])].map((id) => known.get(id));
    }
    return ids.map((id) => known.get(id));
  }

  // [{title, items}] as the pane, the copy and the files give them
  function groups() {
    const out = new Map();
    const key = (p) => (by === "title" ? p.section : p.tone);
    for (const p of natural(by)) if (!out.has(key(p))) out.set(key(p), { title: by === "title" ? p.section_title : p.tone_title, items: [] });
    for (const p of ordered(by)) if (!aside.has(p.id)) out.get(key(p)).items.push(p);
    return [...out.values()].filter((g) => g.items.length);
  }

  const kept = () => groups().flatMap((g) => g.items);
  const moved = (mode) => !!mine[mode] && ordered(mode).some((p, i) => p !== natural(mode)[i]);
  const changed = () => !!sheet && (sheet.passages.some((p) => aside.has(p.id)) || MODES.some(([mode]) => moved(mode)));

  // Put the passage `id` at the place `to` of its group (0 for the first)
  function move(id, to) {
    const group = groups().find((g) => g.items.some((p) => p.id === id));
    if (!group) return;
    const ids = group.items.map((p) => p.id);
    const from = ids.indexOf(id);
    const place = Math.max(0, Math.min(ids.length - 1, to));
    if (place === from) {
      say(from === 0 ? "Premier passage de ce groupe." : "Dernier passage de ce groupe.");
      return;
    }
    ids.splice(place, 0, ids.splice(from, 1)[0]);
    const seats = new Set(ids);
    let next = 0;
    mine[by] = ordered(by).map((p) => (seats.has(p.id) ? ids[next++] : p.id));
    const seat = kept().findIndex((p) => p.id === id);
    while (seat >= limit) limit += SHOWN;
    render();
    say("Passage déplacé\u00a0: " + (place + 1) + " sur " + ids.length + ".");
    const li = cardOf(id);
    if (li) li.scrollIntoView({ block: "nearest" });
  }

  function setAside(id) {
    const list = kept();
    const i = list.findIndex((p) => p.id === id);
    const near = list[i + 1] || list[i - 1];
    aside.add(id);
    render();
    say("Passage écarté de la fiche. Son surlignage reste dans le document.");
    const to = (near && cardOf(near.id) && cardOf(near.id).querySelector(".fiche-x")) || ui.reset;
    to.focus({ preventScroll: true });
  }

  function reset() {
    aside = new Set();
    mine = { title: null, color: null };
    render();
    say("Ordre du document rétabli, tous les passages sont dans la fiche.");
    ui.modes[by].focus({ preventScroll: true });
  }

  // ---- from a passage to its page -------------------------------------------------------------

  function placeOf(n, layer) {
    const slot = viewer.querySelector('.page-slot[data-page="' + n + '"]');
    const page = Editor.state.doc && Editor.state.doc.pages[n];
    if (!slot || !slot.offsetWidth || !page || !layer) return null;
    const r = slot.getBoundingClientRect(), o = layer.getBoundingClientRect();
    return { left: r.left - o.left, top: r.top - o.top, s: r.width / page.width };
  }

  // The same move and the same ring as a comment of the pane « Commentaires » (annoter.js)
  function goTo(p) {
    if (!current()) return;
    const layer = viewer.querySelector(".annot-layer");
    let at = placeOf(p.page, layer);
    if (!at) return;
    const [x0, y0, x1, y1] = p.rect;
    const top = at.top + y0 * at.s, bottom = at.top + y1 * at.s;
    const seen = top >= viewer.scrollTop + 60 && bottom <= viewer.scrollTop + viewer.clientHeight - 60;
    if (!seen || p.page !== Editor.state.page) {
      Editor.showAt(p.page, seen ? viewer.scrollTop : Math.max(0, top - viewer.clientHeight / 3), null);
      at = placeOf(p.page, layer) || at;
    }
    layer.querySelectorAll(".annot-flash").forEach((n) => n.remove());
    const ring = el("div", "annot-flash");
    ring.style.cssText = "left:" + (at.left + x0 * at.s - 4) + "px;top:" + (at.top + y0 * at.s - 4) +
      "px;width:" + ((x1 - x0) * at.s + 8) + "px;height:" + ((y1 - y0) * at.s + 8) + "px";
    layer.appendChild(ring);
    setTimeout(() => ring.remove(), 2200);
    say("Page " + (p.page + 1) + " affichée.");
  }

  // ---- the list ---------------------------------------------------------------------------------

  const cardOf = (id) => ui.list.querySelector('[data-id="' + CSS.escape(id) + '"]');

  function said(cls, text) {
    const node = el("span", cls, text);
    node.dir = "auto";
    return node;
  }

  function card(p, count) {
    const li = el("li", "fiche-card");
    li.dataset.id = p.id;
    li.dataset.tone = p.tone;
    if (p.tone === "other" && /^#[0-9a-f]{6}$/i.test(p.color || "")) li.style.setProperty("--fiche-tone", p.color);
    const go = push("fiche-go", "", () => goTo(p));
    go.title = "Aller au passage";
    go.append(el("span", "fiche-where", p.where), said("fiche-text", p.text || "(passage sans texte reconnu)"));
    for (const c of p.comments) {
      go.appendChild(said("fiche-said", c.length > COMMENT ? c.slice(0, COMMENT) + "…" : c));
    }
    const acts = el("span", "fiche-acts");
    // the second click of a double one falls on the next passage, which has come up
    const x = push("tb icon fiche-x", "", (e) => { if (e.detail < 2) setAside(p.id); });
    x.title = "Écarter de la fiche";
    x.setAttribute("aria-label", "Écarter de la fiche\u00a0: " + start(p));
    x.appendChild(Editor.icon("x"));
    acts.appendChild(x);
    if (count > 1) {
      const grip = push("tb icon fiche-grip", "", () => {});
      grip.title = "Déplacer\u00a0: glissez, ou flèches Haut et Bas";
      grip.setAttribute("aria-label", "Déplacer\u00a0: " + start(p));
      grip.setAttribute("aria-describedby", "fiche-move");
      grip.appendChild(Editor.icon("grip"));
      grip.addEventListener("keydown", (e) => keys(e, p.id));
      grip.addEventListener("pointerdown", (e) => take(e, li, grip));
      acts.prepend(grip);
    }
    li.append(go, acts);
    return li;
  }

  function keys(e, id) {
    const steps = { ArrowUp: -1, ArrowDown: 1, Home: -Infinity, End: Infinity };
    if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || !(e.key in steps)) return;
    e.preventDefault();
    e.stopPropagation();
    const group = groups().find((g) => g.items.some((p) => p.id === id));
    move(id, group.items.findIndex((p) => p.id === id) + steps[e.key]);
    const grip = cardOf(id) && cardOf(id).querySelector(".fiche-grip");
    if (grip) grip.focus({ preventScroll: true });
  }

  // The drag by the grip, by the mouse, the pen or a finger; Échap gives it up
  let drag = null;

  function take(e, li, grip) {
    if (e.button !== 0 || drag) return;
    const box = li.closest(".pb, #panels, .xpanel") || ui.list;
    drag = { li, grip, id: e.pointerId, y: e.clientY, from: e.clientY, going: false, to: null, box: scroller(box) };
    grip.setPointerCapture(e.pointerId);
    grip.addEventListener("pointermove", slide);
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) grip.addEventListener(type, drop);
    window.addEventListener("keydown", giveUp, true);
  }

  function scroller(node) {
    for (let n = node; n && n !== document.body; n = n.parentElement) {
      if (n.scrollHeight > n.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(n).overflowY)) return n;
    }
    return null;
  }

  function slide(e) {
    if (!drag || e.pointerId !== drag.id) return;
    drag.y = e.clientY;
    if (!drag.going) {
      if (Math.abs(drag.y - drag.from) < 5) return;
      drag.going = true;
      drag.li.classList.add("is-moving");
      requestAnimationFrame(follow);
    }
    aim();
  }

  // The place under the pointer: before the first card whose middle is below it
  function aim() {
    const cards = [...drag.li.parentNode.children];
    let to = cards.findIndex((c) => { const r = c.getBoundingClientRect(); return drag.y < r.top + r.height / 2; });
    if (to < 0) to = cards.length;
    drag.to = to;
    cards.forEach((c, i) => {
      c.classList.toggle("fiche-before", i === to);
      c.classList.toggle("fiche-after", to === cards.length && i === to - 1);
    });
  }

  // A pointer held near an edge of the list makes it scroll
  function follow() {
    if (!drag || !drag.going) return;
    if (!drag.li.isConnected) { stop(); return; }   // the list was made again under the drag
    if (drag.box) {
      const r = drag.box.getBoundingClientRect();
      const pull = drag.y < r.top + 44 ? drag.y - r.top - 44 : drag.y > r.bottom - 44 ? drag.y - r.bottom + 44 : 0;
      if (pull) { drag.box.scrollTop += Math.max(-14, Math.min(14, pull / 3)); aim(); }
    }
    requestAnimationFrame(follow);
  }

  function stop() {
    const was = drag;
    drag = null;
    if (!was) return;
    was.grip.removeEventListener("pointermove", slide);
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) was.grip.removeEventListener(type, drop);
    window.removeEventListener("keydown", giveUp, true);
    was.li.classList.remove("is-moving");
    ui.list.querySelectorAll(".fiche-before,.fiche-after").forEach((c) => c.classList.remove("fiche-before", "fiche-after"));
  }

  function drop(e) {
    if (!drag || e.pointerId !== drag.id) return;
    const { li, to, going } = drag;
    stop();
    if (e.type !== "pointerup") return;
    if (!going) {   // a press without a move: how it works
      say("Glissez cette poignée pour déplacer le passage, ou utilisez les flèches Haut et Bas.");
      return;
    }
    if (to === null || !li.isConnected) return;
    const from = [...li.parentNode.children].indexOf(li);
    const place = to > from ? to - 1 : to;
    if (place !== from) move(li.dataset.id, place);
  }

  function giveUp(e) {
    if (e.key !== "Escape" || !drag) return;
    e.preventDefault();
    e.stopPropagation();
    stop();
    say("Déplacement annulé.");
  }

  // ---- what the pane shows ------------------------------------------------------------------------

  function draw() {
    const all = groups();
    const total = all.reduce((n, g) => n + g.items.length, 0);
    const parts = [];
    let left = limit;
    all.forEach((g, i) => {
      if (left <= 0) return;
      const title = el("h3", "cap fiche-h", g.title);
      title.dir = "auto";
      title.id = "fiche-group-" + i;
      const ul = el("ul", "fiche-group");
      ul.setAttribute("aria-labelledby", title.id);
      ul.append(...g.items.slice(0, left).map((p) => card(p, g.items.length)));
      left -= g.items.length;
      parts.push(title, ul);
    });
    if (total > limit) {
      parts.push(push("btn sm", "Afficher la suite (" + (total - limit) + ")", () => {
        const from = limit;
        limit += SHOWN;
        render();
        const next = ui.list.querySelectorAll(".fiche-go")[from];
        if (next) next.focus();
      }));
    }
    ui.list.replaceChildren(...parts);
    return total;
  }

  function hintFor(n, out) {
    if (!Editor.state.doc) return "Aucun document ouvert";
    if (!sheet) return failed ? "La fiche n'a pas pu être lue" : "Lecture du document…";
    if (!n) return "Aucun passage surligné";
    return plural(n, "passage surligné", "passages surlignés") + (out ? ", " + plural(out, "écarté", "écartés") : "");
  }

  function render() {
    ui.command.disabled = !Editor.state.doc;
    if (!shown) return;
    const now = document.activeElement;
    const held = now && ui.pane.contains(now)
      ? { id: (now.closest("[data-id]") || { dataset: {} }).dataset.id, cls: now.className } : null;
    if (drag) stop();
    const n = sheet ? sheet.passages.length : 0;
    const out = sheet ? sheet.passages.filter((p) => aside.has(p.id)).length : 0;
    ui.hint.textContent = hintFor(n, out);
    const total = sheet ? draw() : (ui.list.replaceChildren(), 0);
    ui.lead.hidden = !n;
    for (const [mode] of MODES) ui.modes[mode].setAttribute("aria-pressed", String(by === mode));
    ui.pages.hidden = !(n && by === "title" && !sheet.titles);
    ui.none.hidden = !(n && !total);
    ui.reset.hidden = !changed();
    ui.foot.hidden = !total;
    // nothing highlighted, or a scan whose text nobody has read
    const blind = scan && !!sheet && sheet.textless === true;
    ui.empty.hidden = !(sheet && (!n || blind));
    if (!ui.empty.hidden) {
      ui.why.textContent = blind
        ? (n ? "Les passages surlignés n'ont pas de texte" : "Ce document est un scan sans texte") + "\u00a0: ses pages sont des images." +
          (canRead ? " Reconnaissez le texte, " + (n ? "la fiche se remplira." : "puis surlignez ce que vous voulez retenir.") : " La reconnaissance du texte n'est pas installée.")
        : sheet.allowed ? "Surlignez ce que vous voulez retenir\u00a0: chaque passage se range ici, avec sa page et le sens de sa couleur."
          : "Ce PDF interdit les annotations\u00a0: on ne peut pas y surligner de passage.";
      ui.read.hidden = !(blind && canRead);
      ui.mark.hidden = blind || !sheet.allowed;
    }
    ui.retry.hidden = !failed;
    // a button that has just been hidden still has the focus here, and loses it to nothing after
    const active = document.activeElement;
    if (held && !(ui.pane.contains(active) && active.getClientRects().length)) {
      const li = held.id && cardOf(held.id);
      const back = li && [...li.querySelectorAll("button")].find((b) => b.className === held.cls);
      (back || ui.title).focus({ preventScroll: true });
    }
  }

  // ---- reading ------------------------------------------------------------------------------------

  let reading = null;   // {revision, promise} of the reading under way
  let turn = 0;

  // The sheet of the document as it is now; resolves once it is there, or could not be read
  function read(again) {
    const rev = revision();
    if (rev === null || (!again && current())) return Promise.resolve();
    if (!again && reading && reading.revision === rev) return reading.promise;
    const number = ++turn;
    const goesOn = () => number === turn && rev === revision();
    const promise = (async () => {
      let got = null;
      try {
        do {
          got = await Editor.api("/api/fiche?rev=" + rev, { quiet: true, background: true });
        } while (goesOn() && !got.complete);
        if (goesOn() && got.textless) await lookForScan();
      } catch (e) {
        got = null;
      }
      if (!goesOn()) return;
      reading = null;
      failed = !got;
      if (got) sheet = got;
      render();
    })();
    reading = { revision: rev, promise };
    return promise;
  }

  async function lookForScan() {
    scan = canRead = false;
    scan = (await Editor.api("/api/ocr/opening", { quiet: true, background: true })).propose === true;
    canRead = scan && !!window.EditorOcr && await window.EditorOcr.available();
  }

  function forget() {
    turn += 1;
    reading = null;
    sheet = null;
    failed = scan = canRead = false;
    limit = SHOWN;
    aside = new Set();
    mine = { title: null, color: null };
  }

  let seen = null;   // the document the pane was last drawn for: « change » also tells a page turned
  function sync() {
    if (seen === revision() && current() === !!sheet) return;
    seen = revision();
    if (!Editor.state.doc) forget();
    if (shown && !current()) read();
    render();
  }

  // ---- the copy and the files --------------------------------------------------------------------

  const wanted = () => ({ by, order: kept().map((p) => p.id), revision: sheet.revision });

  // the sheet as it is now, whatever changed since it was shown
  async function ready() {
    await read();
    if (!current()) throw new Editor.ApiError(0, { error: "stale_revision", detail: "the sheet could not be read" });
    if (!kept().length) throw new Editor.ApiError(0, { error: "fiche_empty", detail: "no passage" });
    return wanted();
  }

  let busy = false;

  async function once(run) {
    if (busy || !sheet) return;
    busy = true;
    ui.pane.setAttribute("aria-busy", "true");
    try {
      await run();
    } catch (e) {
      if (!(e instanceof Editor.ApiError)) console.error(e);
      Editor.notify("error", e instanceof Editor.ApiError ? messageOf(e) : "La copie a échoué\u00a0: le presse-papiers est refusé.");
      if (e.code === "stale_revision") read();
    } finally {
      busy = false;
      ui.pane.removeAttribute("aria-busy");
    }
  }

  // The clipboard is asked during the gesture, its content comes once the engine has made it
  function copy() {
    return once(async () => {
      let count = 0;
      const made = ready().then((json) => {
        count = json.order.length;
        return Editor.api("/api/fiche/copy", { json, own: true, quiet: true, background: true });
      });
      const blob = (key, type) => made.then((d) => new Blob([d[key]], { type }));
      const kinds = { "text/plain": blob("text", "text/plain"), "text/html": blob("html", "text/html") };
      Object.values(kinds).forEach((p) => p.catch(() => {}));
      try {
        await Editor.selection.writeClipboard(kinds);
      } catch (e) {
        await Editor.selection.copyPayload(await made);
      }
      Editor.notify("success", "Fiche copiée, " + plural(count, "passage", "passages") + "\u00a0: collez-la dans Word ou dans une IA.");
    });
  }

  function save(format) {
    return once(async () => {
      await ready();
      const doc = Editor.state.doc;
      const path = await Editor.pickSavePath({ title: "Exporter la fiche",
        suggested: (doc.path || doc.name || "document").replace(/\.pdf$/i, "") + "_fiche." + format });
      if (!path) return;
      const body = { ...(await ready()), path, format, overwrite: Editor.native, confirm_unprotect: false };
      for (;;) {
        try {
          const done = await Editor.api("/api/fiche/export", { json: body, own: true, quiet: true, background: true });
          Editor.notify("success", "Fiche exportée\u00a0: " + done.path);
          return;
        } catch (e) {
          const asks = e.code === "file_exists" && !body.overwrite ? "overwrite"
            : e.code === "would_remove_protection" && !body.confirm_unprotect ? "confirm_unprotect" : null;
          if (!asks) throw e;
          const question = asks === "overwrite"
            ? "Le fichier « " + ((e.data && e.data.path) || path) + " » existe déjà. Le remplacer\u00a0?" : COPY_FORBIDDEN;
          if (!window.confirm(question)) { Editor.notify("info", "Opération annulée."); return; }
          body[asks] = true;
        }
      }
    });
  }

  function formats() {
    const sel = Editor.selection;
    if (busy) return;
    if (!sel.menu.hidden && sel.menu.getAttribute("aria-label") === "Exporter la fiche") { sel.closeMenu(true); return; }
    sel.opening("Exporter la fiche");
    for (const [format, words, icon] of FORMATS) sel.entry(words, icon, () => save(format));
    const r = ui.save.getBoundingClientRect();
    sel.show(r.left, r.bottom + 4);
  }

  // ---- the pane --------------------------------------------------------------------------------------

  function show(on) {
    if (shown === on) return;
    shown = on;
    $("panels").classList.toggle("fiche-on", on);
    if (!on) { if (drag) stop(); return; }
    if (!current()) read();
    render();
  }

  function open() {
    if (!Editor.state.doc) { Editor.notify("warning", "Ouvrez d'abord un PDF."); return; }
    Editor.openTask("annoter");
    show(true);
    ui.pane.parentNode.scrollTop = 0;
    ui.title.focus({ preventScroll: true });
  }

  // The highlighter as its command gives it: from the keyboard, a cursor on the words of the page
  function highlight(e) {
    if (Editor.annoter.armed() === "highlight" && !Editor.annoter.passage()) {
      if (e.detail === 0) Editor.focusViewer();
      return;
    }
    $("tool-highlight").dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, detail: e.detail }));
  }

  function build(body) {
    ui.pane = body.parentNode;
    body.classList.add("fiche");
    const head = el("header", "ph");
    const box = el("div");
    ui.title = el("h2", "", "Fiche");
    ui.title.id = "fiche-title";
    ui.title.tabIndex = -1;
    ui.hint = el("p");
    ui.hint.setAttribute("role", "status");
    box.append(ui.title, ui.hint);
    const back = push("back", "", () => {
      Editor.openTask("annoter");
      ui.command.focus({ preventScroll: true });
    });
    back.append(Editor.icon("chevr"), document.createTextNode("Commentaires"));
    // as in the header of every pane: core.js folds the pane at a click on it
    const close = push("tb icon panel-close", "", () => {});
    close.title = "Fermer le panneau";
    close.setAttribute("aria-label", "Fermer le panneau");
    close.appendChild(Editor.icon("chevr"));
    head.append(box, back, close);

    ui.lead = el("div", "segb fiche-by");
    ui.lead.setAttribute("role", "group");
    ui.lead.setAttribute("aria-label", "Rangement de la fiche");
    ui.modes = {};
    for (const [mode, words] of MODES) {
      ui.modes[mode] = push("", words, () => { by = mode; limit = SHOWN; render(); });
      ui.lead.appendChild(ui.modes[mode]);
    }
    ui.pages = el("p", "fiche-note", "Aucun titre reconnu dans ce document\u00a0: les passages sont rangés par page.");
    ui.reset = push("btn sm fiche-reset", "Rétablir l'ordre", reset);
    ui.reset.title = "Remet l'ordre du document et les passages écartés";
    ui.list = el("div", "fiche-list");
    ui.none = el("p", "fiche-note", "Tous les passages sont écartés de la fiche.");

    ui.empty = el("div", "fiche-empty");
    ui.why = el("p", "fiche-note");
    ui.mark = push("btn primary", "", highlight);
    ui.mark.append(Editor.icon("highlight"), document.createTextNode("Surligner un passage"));
    ui.read = push("btn primary", "", () => window.EditorOcr.recognise());
    ui.read.append(Editor.icon("ocr"), document.createTextNode("Reconnaître le texte"));
    ui.empty.append(ui.why, ui.mark, ui.read);
    ui.retry = push("btn", "Réessayer", () => { failed = false; render(); read(true); ui.title.focus({ preventScroll: true }); });

    ui.foot = el("div", "fiche-foot");
    ui.copy = push("btn primary", "Copier la fiche", copy);
    ui.save = push("btn", "Exporter", formats);
    ui.save.setAttribute("aria-haspopup", "menu");
    ui.foot.append(ui.copy, ui.save,
      el("p", "fiche-note", "La copie est prête à coller dans Word ou dans l'IA de votre choix. PurePDF n'envoie rien."));
    const help = el("p", "sr-only", "Flèches Haut et Bas pour déplacer ce passage dans son groupe.");
    help.id = "fiche-move";
    body.append(head, ui.lead, ui.pages, ui.empty, ui.list, ui.none, ui.reset, ui.retry, ui.foot, help);

    ui.command = Editor.registerTool({ id: "fiche", label: "Fiche de révision", hint: "Vos passages surlignés, rangés et prêts à copier",
      icon: "bookmark", task: "annoter", onClick: open });
    // under the two tools whose marks it gathers (annoter.js holds its commands in its panel)
    $("tool-strike").after(ui.command);
  }

  Editor.registerPanel({ id: "fiche", title: "Fiche", task: "annoter", render: build });
  // the title seen in the header names the pane: the hidden one of the panel would say it twice
  $("panel-title-fiche").remove();
  $("panel-fiche").setAttribute("aria-labelledby", "fiche-title");
  render();

  Editor.on("task", () => show(false));
  Editor.on("open", () => { forget(); if (shown) read(); render(); });
  Editor.on("change", sync);
  // the names of the colours are chosen in the pane « Commentaires »
  Editor.watchCalls({ after: (path, opts) => {
    if (path === "/api/annoter/settings" && opts.method === "PUT") { sheet = null; if (shown) read(true); }
  } });
})();
