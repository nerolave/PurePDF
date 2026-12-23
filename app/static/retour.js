/*
 * retour.js: the window « Retour à l'original » (step 93, mock-up dossiers/93/maquette.png).
 *
 * Editor.retour() opens #back. « Document ouvert » reads the document (POST /api/retour/lire, with
 * the progress of a share) and writes a copy with the true values; « Texte collé » takes the answer
 * of an AI and gives it back converted, to be copied. The index chosen says what is found: one row
 * each, with its true value and its count. A row the engine is not sure of comes unticked, « À
 * vérifier », with its reason. Two rows of the same `place` are two values for one place: ticking one
 * unticks the other.
 *
 * It is opened by « Retour à l'original… » (enregistrer_menu.js, also in the palette, there without a
 * document too) and by the button of Structure. The values live in this window and in the engine
 * only: none goes to the console, to a message nor to an address, and none stays once it is closed.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;

  const el = (tag, props, ...children) => {
    const n = document.createElement(tag);
    Object.assign(n, props || {});
    n.append(...children);
    return n;
  };

  const style = document.createElement("style");
  style.textContent = [
    "#back{width:800px;max-height:calc(100vh - 32px)}",
    "#back[open]{display:flex}#back>form{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0;padding:0}",
    "#back .back-sub{padding:0 22px 12px;margin:0;color:var(--muted)}",
    ".back-c{display:flex;flex-direction:column;min-height:0;padding:0 22px;overflow:auto}",
    ".back-top{display:flex;flex-wrap:wrap;gap:12px 40px;flex:none}.back-top>div{flex:1 1 240px;min-width:0}",
    ".back-c h3{margin:0 0 6px;color:var(--muted);font:600 11px/1.3 var(--font);letter-spacing:.04em;text-transform:uppercase}",
    ".back-top .segb button{height:32px;font-size:13px}.back-top select.in{width:100%;height:36px}",
    "#back-text{flex:none;width:100%;height:120px;margin:14px 0 0;padding:8px 10px;resize:vertical;font:13px/1.45 var(--font)}",
    ".back-c h3.back-found{margin-top:16px}",
    ".back-t{flex:0 1 auto;scroll-padding-top:40px;min-height:120px;max-height:340px;overflow:auto;border:1px solid var(--line);border-radius:var(--r)}",
    ".back-t table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:13px}",
    ".back-t th{position:sticky;top:0;z-index:1;padding:7px 8px;background:var(--chrome-2);color:var(--muted);font-weight:600;font-size:12px;text-align:left;border-bottom:1px solid var(--line)}",
    ".back-t td{padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:middle;overflow-wrap:anywhere}",
    ".back-t tr:last-child td{border-bottom:0}",
    ".back-t .c0{width:40px;text-align:center;padding:0}.back-t .c3{width:52px;text-align:right}.back-t .c4{width:104px}",
    ".back-t td.c2{font-weight:600}.back-t td.c1 small{display:block;margin-top:2px;color:var(--muted);font-size:12px}",
    ".back-t .c0 input{width:16px;height:16px;margin:0;vertical-align:middle;accent-color:var(--accent)}",
    ".back-t tr.is-off:not(.is-why) td.c2{font-weight:400;opacity:.7}",
    ".back-t .none{padding:22px;text-align:center;color:var(--muted)}.back-t .none .btn{margin-top:10px}",
    ".back-tag{display:inline-block;padding:2px 8px;border-radius:var(--r);background:var(--warn-bg);color:var(--warn);font-size:12px;white-space:nowrap}",
    ".back-note{margin:8px 0 0;color:var(--muted);font-size:12.5px}.back-note.warn{color:var(--warn)}",
    ".back-note .btn{margin-left:8px}",
    "#back .btn.primary:disabled{background:var(--chrome-3);color:var(--muted);cursor:default}",
    "#back .error{margin:8px 0 0}#back .dlg-f{padding:14px 22px 18px}",
    "#back .back-look{flex:1;margin:0;color:var(--muted);font-size:12.5px}",
    "#back-done ul{margin:0 0 10px;padding-left:18px}#back-done li{margin:0 0 6px}#back-done h3{margin:12px 0 6px;font:600 13px/1.3 var(--font)}",
    "#back-done-text{white-space:pre-line;overflow-wrap:anywhere}",
    "#back-given{width:720px}#back-result{width:100%;padding:8px 10px;height:min(360px,50vh);resize:vertical;font:13px/1.45 var(--font)}",
    "#back-copied{flex:1;margin:0;color:var(--muted);font-size:12.5px}",
    "@media (max-width:640px){#back .dlg-f{flex-wrap:wrap}#back .back-look{flex-basis:100%}.back-t .c4{width:86px}.back-t .c0{width:32px}}",
    "@media (max-height:560px){#back .back-sub{padding-bottom:8px}#back-text{height:52px;margin-top:8px}.back-c h3.back-found{margin-top:8px}}",
    "@media (pointer:coarse){.back-t .c0 input{width:22px;height:22px}.back-t td{padding:10px 8px}}",
  ].join("\n");
  document.head.appendChild(style);

  // ---- messages -------------------------------------------------------------------------------

  // why a row comes unticked, under what was found
  const WHY = {
    near: "Lu dans une image, à un caractère près",
    word: "Peut être un mot ordinaire",
    two: "Correspond à plusieurs vraies valeurs",
    mixed: "Mélange deux noms de l'index",
    written: "Écrit autrement que dans l'index",
    initial: "L'initiale est peut-être celle d'une autre personne",
    count: "Peut être un nombre de titres",
    index: "Vient peut-être d'un autre index",
    script: "PurePDF ne sait pas écrire cet alphabet dans une page. Passez par «\u00a0Texte collé\u00a0»",
  };
  const ERRORS = {
    biffage_gone: () => "Cette lecture n'est plus en cours. Fermez la fenêtre et recommencez.",
    biffage_failed: () => "Les pages n'ont pas pu être traitées. Votre document est intact.",
    biffage_bad_request: () => "Cette action n'a pas abouti. Réessayez.",
    biffage_nothing: () => "Cochez au moins une ligne.",
    stale_revision: () => "Le document a changé depuis sa lecture. Lisez-le de nouveau.",
    retour_no_text: () => "Collez d'abord un texte.",
    retour_long_text: () => "Ce texte est trop long\u00a0: 300\u202f000 caractères au plus. Convertissez-le en plusieurs fois.",
    retour_script: () => "PurePDF ne sait pas écrire cet alphabet dans une page. Passez par «\u00a0Texte collé\u00a0».",
    retour_two_values: () => "Deux vraies valeurs sont cochées pour la même place\u00a0: gardez la bonne.",
    retour_unwritten: (d) => "La copie n'a pas été livrée\u00a0: une vraie valeur n'a pas pu être écrite" +
      (typeof d.page === "number" ? " à la page " + (d.page + 1) : "") + ". Décochez les lignes de cette page, une à une, et recommencez.",
    biffage_index_missing: () => "Cet index n'existe plus.",
    biffage_index_unreadable: () => "Cette session Windows ne peut pas ouvrir cet index, ou il est abîmé.",
    biffage_index_newer: () => "Cet index vient d'une version plus récente de PurePDF.",
    biffage_index_locked: () => "Cet index demande son mot de passe.",
    preferences_busy: () => "Une autre fenêtre écrit dans les index. Réessayez.",
    share_busy: () => "Une autre copie est déjà en préparation\u00a0: attendez sa fin.",
    write_failed: () => "La copie n'a pas pu être écrite. Votre document est intact.",
    is_current_document: () => "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
  };
  const told = (e) => (ERRORS[e.code] ? ERRORS[e.code](e.data || {}) : Editor.messageFor(e));
  const api = (path, json, more) => Editor.api("/api/retour" + path, Object.assign({ json, quiet: true, own: true }, more));
  const pagesOf = (some) => (some.length > 1 ? "pages " : "page ") + Editor.pageScope.write(some);

  // ---- the window -----------------------------------------------------------------------------

  // what each of the two sides holds: {id, index, rows, on, fit, better, more, unread, signed, confirm, asked,
  // last, picked}: `picked`, the rows the user ticked or unticked, by what they say, in the text `last`
  const blank = () => ({ id: null, index: null, rows: [], on: new Set(), fit: "ok", better: null, more: 0,
    unread: [], signed: false, confirm: false, asked: "", last: "", picked: new Map(), stopped: false });
  const said = (index, row) => JSON.stringify([index, row.found, row.value, row.why]);
  let sides = { document: blank(), texte: blank() };
  let mode = "document";
  let indexes = [];
  let busy = false;             // reading, or making the copy
  let calls = 0;                // calls under way
  let turn = Promise.resolve(); // they go one after the other
  let opened = 0;               // an answer that comes once the window is closed is dropped
  let timer = 0;

  const close = el("button", { type: "button", className: "tb icon", title: "Fermer" }, Editor.icon("x"));
  close.setAttribute("aria-label", "Fermer");
  const byDocument = el("button", { type: "button", id: "back-document", textContent: "Document ouvert" });
  const byText = el("button", { type: "button", id: "back-pasted", textContent: "Texte collé" });
  const modes = el("div", { className: "segb" }, byDocument, byText);
  modes.setAttribute("role", "group");
  modes.setAttribute("aria-labelledby", "back-h-what");
  const list = el("select", { id: "back-indexes", className: "in" });
  list.setAttribute("aria-labelledby", "back-h-index");
  const area = el("textarea", { id: "back-text", className: "in", spellcheck: false,
    placeholder: "Collez ici le texte à convertir, par exemple la réponse d'une IA" });
  area.setAttribute("aria-label", "Texte à convertir");
  area.setAttribute("autocomplete", "off");

  const body = el("tbody");
  const head = el("thead", {}, el("tr", {}, ...[["c0", "Convertir", true], ["c1", "Dans le document"], ["c2", "Vraie valeur"],
    ["c3", "Fois"], ["c4", "Remarque", true]].map(([name, text, unseen]) =>
    el("th", { className: name, scope: "col" }, unseen ? el("span", { className: "sr-only", textContent: text }) : text))));
  const where = head.querySelector(".c1");
  const found = el("h3", { id: "back-h-found", className: "back-found" });
  const table = el("table", {}, head, body);
  table.setAttribute("aria-labelledby", "back-h-found");
  const heard = el("p", { id: "back-heard", className: "sr-only" });
  heard.setAttribute("role", "status");
  const notes = el("div");
  notes.setAttribute("role", "status");
  const error = el("p", { id: "back-error", className: "error", hidden: true });
  error.setAttribute("role", "alert");
  const cancel = el("button", { type: "button", id: "back-cancel", className: "btn lg ghost", textContent: "Annuler" });
  const ok = el("button", { type: "submit", value: "ok", id: "back-ok", className: "btn lg primary" });
  const sub = el("p", { id: "back-sub", className: "back-sub" });
  const dialog = el("dialog", { id: "back", className: "dlg" }, el("form", { method: "dialog", noValidate: true },
    el("div", { className: "dlg-h" }, el("h2", { id: "back-title", textContent: "Retour à l'original" }), close),
    sub,
    el("div", { className: "back-c" },
      el("div", { className: "back-top" },
        el("div", {}, el("h3", { id: "back-h-what", textContent: "À convertir" }), modes),
        el("div", {}, el("h3", { id: "back-h-index", textContent: "Index" }), list)),
      area, found, el("div", { className: "back-t" }, table), heard, notes, error),
    el("div", { className: "actions dlg-f" }, el("p", { className: "back-look" }), cancel, ok)));
  const look = dialog.querySelector(".back-look");
  dialog.setAttribute("aria-labelledby", "back-title");
  dialog.setAttribute("aria-describedby", "back-sub");
  document.body.appendChild(dialog);

  function say(text) {
    error.textContent = text || "";
    error.hidden = !text;
    if (text) error.scrollIntoView({ block: "nearest" });
  }

  function line(side, row) {
    const box = el("input", { type: "checkbox", checked: side.on.has(row.id), disabled: row.why === "script" });
    box.setAttribute("aria-label", "Convertir\u00a0: " + row.found + " en " + row.value
      + (row.why === "script" ? ", impossible dans une page" : row.why ? ", à vérifier" : ""));
    const tr = el("tr", {}, el("td", { className: "c0" }, box), el("td", { className: "c1" }, row.found),
      el("td", { className: "c2", textContent: row.value }), el("td", { className: "c3", textContent: String(row.count) }),
      el("td", { className: "c4" }));
    tr.dataset.row = row.id;
    tr.classList.toggle("is-off", !box.checked);
    tr.classList.toggle("is-why", !!row.why); // its true value is there to be compared: never pale
    if (row.why) {
      tr.querySelector(".c1").append(el("small", { textContent: WHY[row.why] || "" }));
      tr.lastChild.append(el("span", { className: "back-tag", textContent: row.why === "script" ? "Impossible" : "À vérifier" }));
    }
    box.addEventListener("change", () => {
      if (box.checked) side.on.add(row.id); else side.on.delete(row.id);
      side.picked.set(said(side.index, row), box.checked);
      tr.classList.toggle("is-off", !box.checked);
      for (const other of box.checked ? side.rows.filter((r) => r.place === row.place && r.id !== row.id) : []) {
        side.on.delete(other.id);
        side.picked.set(said(side.index, other), false);
        const twin = body.querySelector('tr[data-row="' + other.id + '"]');
        twin.classList.add("is-off");
        twin.querySelector("input").checked = false;
      }
      say("");
      buttons();
    });
    return tr;
  }

  function buttons() {
    const side = sides[mode];
    ok.disabled = busy || calls > 0 || !!timer || !side.on.size;
    close.disabled = cancel.disabled = busy; // the progress has its own « Annuler »
    byDocument.disabled = busy || !Editor.state.doc;
    byText.disabled = list.disabled = busy;
    if (!readable()) list.disabled = true;
    ok.textContent = mode === "document" ? "Créer la copie" : "Convertir le texte";
  }

  // what the table says when it has no row
  const readable = () => indexes.some((i) => i.readable);
  function nothing(side) {
    if (!indexes.length) {
      return "Aucun index sur ce PC. Le retour à l'original demande l'index qui a servi à biffer\u00a0: un biffage aléatoire n'en garde pas.";
    }
    if (!readable()) return "Aucun index ne s'ouvre ici\u00a0: ils viennent d'une autre session Windows, ou ils sont abîmés.";
    if (mode === "document" && busy) return "Lecture en cours…";
    if (mode === "document" && !side.id) return side.stopped ? "Lecture arrêtée." : "Le document n'est pas encore lu.";
    if (mode === "texte" && !area.value.trim()) return "Collez un texte pour voir les valeurs retrouvées.";
    if (calls || timer) return "Recherche en cours…";
    if (mode === "texte" && !side.id) return "Ce texte n'a pas été lu.";
    if (!side.index) return "Choisissez l'index qui a servi à biffer.";
    if (side.fit === "other") return "Cet index n'est pas celui de ce " + (mode === "document" ? "document" : "texte") + ".";
    return "Aucune valeur de cet index dans ce " + (mode === "document" ? "document" : "texte") + ". Il vient peut-être d'un autre dossier.";
  }

  function draw() {
    const side = sides[mode];
    for (const [button, name] of [[byDocument, "document"], [byText, "texte"]]) {
      button.classList.toggle("is-on", mode === name);
      button.setAttribute("aria-pressed", String(mode === name));
    }
    area.hidden = mode !== "texte";
    const what = mode === "document" ? "le document" : "le texte";
    found.textContent = "Retrouvé dans " + what;
    where.textContent = "Dans " + what;
    sub.textContent = mode === "document"
      ? "Les valeurs d'exemple redeviennent les vraies, dans une copie. Le document ouvert ne change pas."
      : "Les valeurs d'exemple redeviennent les vraies, dans un texte à copier.";
    look.textContent = (mode === "document" ? "La copie contiendra" : "Le résultat contiendra") + " de vraies données\u00a0: ne le donnez pas à une IA.";
    if (mode === "document") look.textContent = look.textContent.replace("ne le", "ne la");

    list.replaceChildren(el("option", { value: "", disabled: true, textContent: indexes.length ? "Choisir un index…" : "Aucun index" }),
      ...indexes.map((i) => el("option", { value: i.id, disabled: !i.readable,
        textContent: (i.readable ? i.name : "Index illisible ici") + (i.locked ? " (mot de passe)" : "") })));
    list.value = side.index || "";

    body.replaceChildren(...side.rows.map((row) => line(side, row)));
    if (!side.rows.length) {
      const cell = el("td", { className: "none", colSpan: 5, textContent: nothing(side) });
      if (mode === "document" && !side.id && !busy && readable()) {
        const again = el("button", { type: "button", id: "back-read", className: "btn sm", textContent: "Lire le document" });
        again.addEventListener("click", read);
        cell.append(el("br"), again);
      }
      body.append(el("tr", {}, cell));
    }

    // said to who does not see the table, once the search is over
    const unsure = side.rows.filter((r) => r.why && r.why !== "script").length;
    heard.textContent = calls || timer || busy ? "" : !side.rows.length ? nothing(side)
      : (side.rows.length > 1 ? side.rows.length + " valeurs retrouvées" : "Une valeur retrouvée")
        + (unsure ? ", dont " + unsure + " à vérifier." : ".");

    const more = [];
    const note = (text, warn) => { more.push(el("p", { className: "back-note" + (warn ? " warn" : ""), textContent: text })); return more.at(-1); };
    if (side.fit === "other") {
      const better = indexes.find((i) => i.id === side.better);
      if (better) {
        const take = el("button", { type: "button", id: "back-better", className: "btn sm", textContent: "Choisir cet index" });
        take.addEventListener("click", async () => { await choose(better.id); list.focus(); });
        note("L'index « " + better.name + " » correspond.").append(take);
      }
    }
    if (side.fit === "unsure") note("Rien ne prouve que cet index est le bon\u00a0: comparez avec l'original avant de cocher.", true);
    if (side.rows.some((r) => r.why)) note("« À vérifier »\u00a0: cochez la ligne si la vraie valeur est la bonne.");
    if (side.more) note("Les " + side.rows.length + " premières lignes sont affichées\u00a0: les autres valeurs ne seront pas converties.", true);
    if (mode === "document" && side.unread.length) note("Aucun texte lu\u00a0: " + pagesOf(side.unread) + ".", true);
    if (mode === "document" && side.signed) note("Ce document est signé\u00a0: la copie n'aura plus de signature numérique valable.", true);
    notes.replaceChildren(...more);
    buttons();
  }

  // one call after the other; its refusal is shown under the table. What is given is null when it
  // is refused, or when the window was closed meanwhile
  function calling(call) {
    const mine = opened;
    calls += 1;
    const next = turn.then(async () => {
      try {
        if (mine !== opened) return null;
        dialog.setAttribute("aria-busy", "true");
        const got = await call();
        if (mine !== opened) return null;
        say("");
        return got;
      } catch (e) {
        if (mine !== opened) return null;
        if (e.code === "stale_revision" || (e.code === "biffage_gone" && mode === "document")) sides.document = blank();
        say(told(e));
        return null;
      } finally {
        calls -= 1;
        dialog.removeAttribute("aria-busy");
      }
    });
    turn = next;
    return next;
  }

  async function choose(id, name = mode) {
    const chosen = indexes.find((i) => i.id === id);
    const side = sides[name];
    if (!chosen) return;
    if (!side.id) { side.index = id; draw(); return; } // looked for once there is something read
    const sent = { work: side.id, index: id };
    const asking = calling(() => api("/choisir", sent).catch((e) => {
      if (e.code !== "biffage_index_locked") throw e;
      return Editor.indexPassword(chosen.name, (password) => api("/choisir", { ...sent, password }));
    }));
    draw();
    const got = await asking;
    if (got && sides[name] === side && side.id === sent.work) {
      Object.assign(side, { index: id, rows: got.rows, fit: got.fit, better: got.better, more: got.more,
        on: new Set(got.rows.filter((r) => side.picked.get(said(id, r)) ?? !r.why).map((r) => r.id)) });
    } else if (!got && sides[name] === side && side.index === id && !side.rows.length) side.index = null; // refused, or its password given up
    if (dialog.open) draw();
  }

  // ---- the document ---------------------------------------------------------------------------

  async function read() {
    if (busy || !Editor.state.doc) return;
    busy = true;
    const side = blank();
    side.index = sides.document.index;
    sides.document = side;
    draw();
    const got = await calling(async () => {
      const asked = { revision: Editor.state.doc.revision, confirm_unprotect: false };
      for (;;) {
        try {
          return await Editor.shareWatched(api("/lire", asked, { long: true, background: true }), "Lecture du document");
        } catch (e) {
          if (e.code === "share_cancelled") { side.stopped = true; return null; }
          if (e.code !== "would_remove_protection" || asked.confirm_unprotect) throw e;
          if (!window.confirm("Ce PDF a des restrictions que la copie n'aura plus. Continuer\u00a0?")) return null;
          asked.confirm_unprotect = side.confirm = true;
        }
      }
    });
    busy = false;
    if (got) {
      Object.assign(side, { id: got.work, unread: got.unread, signed: got.signed });
      const index = side.index || got.suggested;
      if (index) await choose(index, "document");
    }
    if (!dialog.open) return;
    draw();
    if ([null, document.body, dialog].includes(document.activeElement)) (document.getElementById("back-read") || (ok.disabled ? list : ok)).focus();
  }

  function setMode(next) {
    if (busy || mode === next) return;
    mode = next;
    say("");
    draw();
    if (next === "texte") area.focus();
    else if (!sides.document.id && !sides.document.stopped && readable()) read();
  }
  byDocument.addEventListener("click", () => setMode("document"));
  byText.addEventListener("click", () => setMode("texte"));
  list.addEventListener("change", async () => { await choose(list.value); list.focus(); });

  // ---- the pasted text ------------------------------------------------------------------------

  async function analyse() {
    const side = sides.texte;
    const text = area.value;
    timer = 0;
    if (text === side.asked) { draw(); return; }
    side.asked = text;
    // a text completed keeps every choice; of another one, only what the user refused
    if (!text.includes(side.last)) for (const [key, on] of side.picked) if (on) side.picked.delete(key);
    side.last = text;
    Object.assign(side, { id: null, rows: [], on: new Set(), fit: "ok", better: null, more: 0 });
    if (!text.trim() || !readable()) { say(""); draw(); return; }
    const asking = calling(() => api("/coller", { text }));
    draw();
    const got = await asking;
    if (area.value !== text || !dialog.open) return; // typed meanwhile: its own turn comes
    if (got) {
      side.id = got.work;
      const index = side.index || got.suggested;
      if (index) { await choose(index, "texte"); return; }
    }
    draw();
  }
  area.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(analyse, 350);
    // the rows of the former text say nothing of this one
    Object.assign(sides.texte, { id: null, rows: [], on: new Set(), fit: "ok", better: null, more: 0, asked: "" });
    draw();
  });

  const given = (() => {
    const text = el("textarea", { id: "back-result", className: "in", readOnly: true, spellcheck: false });
    text.setAttribute("aria-label", "Texte converti");
    const count = el("p", { id: "back-given-text" });
    const state = el("p", { id: "back-copied" });
    state.setAttribute("role", "status");
    const copy = el("button", { type: "button", id: "back-copy", className: "btn lg primary", textContent: "Copier" });
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(text.value);
        state.textContent = "Texte copié.";
      } catch (e) {
        text.focus();
        text.select();
        state.textContent = "Le presse-papiers est occupé. Réessayez, ou faites Ctrl+C\u00a0: le texte est sélectionné.";
      }
    });
    const box = el("dialog", { id: "back-given", className: "dlg" }, el("form", { method: "dialog" },
      el("div", { className: "dlg-h" }, el("h2", { id: "back-given-title", textContent: "Texte converti" })),
      el("div", { className: "dlg-c" }, count, text),
      el("div", { className: "actions dlg-f" }, state,
        el("button", { type: "submit", value: "cancel", className: "btn lg ghost", textContent: "Fermer" }), copy)));
    copy.style.order = 2;
    box.setAttribute("aria-labelledby", "back-given-title");
    box.setAttribute("aria-describedby", "back-given-text");
    box.addEventListener("close", () => { text.value = ""; if (dialog.open) ok.focus(); });
    document.body.appendChild(box);
    return (got) => {
      count.textContent = passages(got.replaced) + " Ce texte contient de vraies données\u00a0: ne le donnez pas à une IA.";
      text.value = got.text;
      state.textContent = "";
      box.showModal();
      text.scrollTop = 0;
      copy.focus();
    };
  })();

  async function convert() {
    const side = sides.texte;
    const asking = calling(() => api("/convertir", { work: side.id, rows: [...side.on] }));
    buttons();
    const got = await asking;
    buttons();
    if (got) given(got);
  }

  // ---- the copy -------------------------------------------------------------------------------

  const passages = (n) => (n > 1 ? n + " passages convertis." : n + " passage converti.");

  const done = (() => {
    const text = el("p", { id: "back-done-text" });
    const what = el("ul");
    const see = el("h3", { textContent: "À vérifier vous-même" });
    const box = el("dialog", { id: "back-done", className: "dlg" }, el("form", { method: "dialog" },
      el("div", { className: "dlg-h" }, el("h2", { id: "back-done-title", textContent: "Copie créée" })),
      el("div", { className: "dlg-c" }, text, see, what),
      el("div", { className: "actions dlg-f" }, el("span", { className: "grow" }),
        el("button", { type: "submit", value: "ok", className: "btn lg primary", id: "back-open", textContent: "Ouvrir la copie" }),
        el("button", { type: "submit", value: "cancel", className: "btn lg ghost", textContent: "Fermer" }))));
    box.setAttribute("aria-labelledby", "back-done-title");
    box.setAttribute("aria-describedby", "back-done-text");
    document.body.appendChild(box);
    return { box, text, see, what };
  })();

  function doubts(report, unticked) {
    const out = [];
    if (unticked) out.push(unticked > 1 ? unticked + " lignes décochées gardent leur valeur d'exemple." : "Une ligne décochée garde sa valeur d'exemple.");
    if (report.left.length) out.push("Une valeur d'exemple cochée est encore lisible\u00a0: " + pagesOf(report.left) + ".");
    if (report.unread.length) out.push("Aucun texte lu\u00a0: " + pagesOf(report.unread) + ". PurePDF n'y a rien converti.");
    if (report.small.length) out.push("Une vraie valeur trop longue pour sa place est écrite en très petit\u00a0: " + pagesOf(report.small) + ".");
    if (report.as_images.length) out.push("Converties en image\u00a0: " + pagesOf(report.as_images) + ".");
    if (report.marks) out.push("Les zones à masquer en attente sont noircies dans la copie.");
    if (report.lost) out.push("Les notes et les pièces jointes du document ne sont pas reprises dans la copie.");
    if (report.signature_lost) out.push("La signature numérique ne vaut plus sur cette copie.");
    return out;
  }

  async function copyNow() {
    const side = sides.document;
    const named = await calling(() => api("/nom", { work: side.id }));
    if (!named) return;
    const path = await Editor.pickSavePath({ suggested: named.name, title: "Enregistrer la copie avec les vraies valeurs" });
    if (!path) return;
    const sent = { work: side.id, rows: [...side.on], path, overwrite: !!Editor.native, confirm_unprotect: side.confirm };
    let stopped = false;
    const report = await calling(async () => {
      for (;;) {
        try {
          return await Editor.shareWatched(api("/enregistrer", sent, { long: true, background: true }), "Création de la copie");
        } catch (e) {
          if (e.code === "share_cancelled") { stopped = true; return null; }
          if (e.code !== "file_exists" || sent.overwrite) throw e;
          if (!window.confirm("Le fichier « " + sent.path + " » existe déjà. Le remplacer\u00a0?")) return null;
          sent.overwrite = true;
        }
      }
    });
    if (stopped) say("Création arrêtée\u00a0: aucune copie n'a été créée.");
    if (!report) return;
    const unticked = new Set(side.rows.map((r) => r.place)).size - new Set(side.rows.filter((r) => side.on.has(r.id)).map((r) => r.place)).size;
    busy = false;
    dialog.close();
    done.text.textContent = report.path + "\n" + passages(report.replaced)
      + " Cette copie contient de vraies données\u00a0: ne la donnez pas à une IA.";
    const some = doubts(report, unticked);
    done.what.replaceChildren(...some.map((t) => el("li", { textContent: t })));
    done.see.hidden = !some.length;
    done.box.returnValue = "";
    done.box.showModal();
    await new Promise((resolve) => done.box.addEventListener("close", resolve, { once: true }));
    if (done.box.returnValue === "ok") {
      if (Editor.tabs && Editor.tabs.openPath) Editor.tabs.openPath(report.path);
      else Editor._openPath(report.path);
    }
  }

  async function makeCopy() {
    busy = true;
    buttons();
    try {
      await copyNow();
    } finally {
      busy = false;
      if (dialog.open) {
        draw();
        if ([null, document.body, dialog].includes(document.activeElement)) (ok.disabled ? list : ok).focus();
      }
    }
  }

  dialog.querySelector("form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (e.submitter !== ok || ok.disabled) return;
    (mode === "document" ? makeCopy() : convert()).catch((err) => { console.error(err && err.code); say(ERRORS.biffage_failed()); });
  });
  function leave() {
    if (!busy && dialog.open) dialog.close();
  }
  close.addEventListener("click", leave);
  cancel.addEventListener("click", leave);
  dialog.addEventListener("cancel", (e) => { if (e.target === dialog) { e.preventDefault(); leave(); } });
  // Enter on a box ticks it: it never makes the copy. Escape is taken here, as in biffage.js
  dialog.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); setTimeout(leave); }
    if (e.key === "Enter" && e.target.type === "checkbox") { e.preventDefault(); e.target.click(); }
  });
  // while it reads its buttons are disabled, so the focus is on no part of it: Escape pressed again
  // would close it from outside, and the reading would go on unseen
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && dialog.open && busy && !(e.target.closest && e.target.closest("dialog"))) e.preventDefault();
  }, true);
  dialog.addEventListener("close", () => {
    // nothing found nor pasted stays in the page once the window is closed
    opened += 1;
    clearTimeout(timer);
    timer = 0;
    sides = { document: blank(), texte: blank() };
    body.replaceChildren();
    notes.replaceChildren();
    list.replaceChildren();
    area.value = "";
    // after the call under way, or what it reads would stay in the engine
    turn = turn.then(() => api("/fermer", {})).catch(() => {});
  });

  // ---- opening --------------------------------------------------------------------------------

  let opening = false;
  Editor.retour = async () => {
    if (opening || dialog.open) return;
    opening = true;
    try {
      if (Editor.state.doc) {
        if (!(await Editor.mayApplyTexts(true))) return;
        if (Editor.inputPending && Editor.inputPending() && !(await Editor.mayDropInput())) return;
      }
      indexes = (await Editor.api("/api/biffage/index", { quiet: true, background: true })).indexes;
      mode = Editor.state.doc ? "document" : "texte";
      say("");
      dialog.returnValue = "";
      dialog.showModal();
      draw();
      if (mode === "texte") area.focus();
      else if (readable()) read();
    } catch (e) {
      Editor.notify("error", told(e));
    } finally {
      opening = false;
    }
  };
})();
