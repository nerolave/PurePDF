/*
 * biffage.js: the window « Biffer le document » (step 92, mock-up dossiers/92/maquette.png).
 *
 * Editor.biffer({action, pages}) reads the document (POST /api/biffage/chercher, with the progress of
 * a share), then opens #biff: on the left the kinds to replace and where the replacements come from
 * (an index, or at random); on the right the values found, each with its box, its replacement to be
 * edited and its count, and « Ajouter une valeur ». Without `action`, « Créer la copie biffée » asks
 * where to write it; with one (« Partager »), the copy is handed over. Then #biff-done says what was
 * done and what stays to be checked by eye.
 *
 * It is opened by « Enregistrer une copie biffée… » (enregistrer_menu.js), by the
 * copy « Biffée » of « Partager » and by « Biffer le document » of Structure.
 *
 * A row is shown while its kind is ticked, and is replaced when it is shown and ticked: what is
 * replaced is always what the list shows. The values and the replacements live in this window and in
 * the engine only: none goes to the console, to a message or to an address.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;
  const NBSP = "\u00a0";

  const el = (tag, props, ...children) => {
    const n = document.createElement(tag);
    Object.assign(n, props || {});
    n.append(...children);
    return n;
  };

  const KINDS = [["nom", "Noms"], ["compte", "Comptes et RIB"], ["adresse", "Adresses"],
    ["naissance", "Dates de naissance"], ["conseiller", "Conseillers"], ["image", "Logos et signatures"],
    ["montant", "Montants"]];
  const GENRES = { nom: "Nom", conseiller: "Conseiller", compte: "Compte", iban: "IBAN", rib: "RIB", carte: "Carte",
    nir: "Sécurité sociale", adresse: "Adresse", courriel: "Courriel", telephone: "Téléphone", naissance: "Naissance",
    montant: "Montant", libre: "Autre" };
  const PICTURES = { image: "Image", logo: "Logo", signature: "Signature", code: "Code à scanner" };

  const style = document.createElement("style");
  style.textContent = [
    "#biff{width:980px;height:min(690px,calc(100vh - 32px))}",
    "#biff[open]{display:flex}#biff>form{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0;padding:0}",
    ".biff-sub{padding:0 22px 12px;margin:0;color:var(--muted)}",
    ".biff-b{display:grid;grid-template-columns:252px minmax(0,1fr);flex:1;min-height:0;border-top:1px solid var(--line)}",
    ".biff-l{padding:12px 16px;border-right:1px solid var(--line);overflow:auto;background:var(--rail)}",
    ".biff-r{display:flex;flex-direction:column;min-width:0;min-height:0;padding:12px 18px 10px}",
    ".biff-b h3{margin:0 0 6px;color:var(--muted);font:600 11px/1.3 var(--font);letter-spacing:.04em;text-transform:uppercase}",
    "dialog .biff-kind{display:flex;align-items:center;gap:9px;margin:0;min-height:30px}",
    ".biff-kind span{flex:1}.biff-kind small{color:var(--muted);font-size:12px}",
    ".biff-l .segb{margin:0 0 8px}.biff-l h3.biff-next{margin-top:16px}.biff-l .segb button{height:28px;font-size:12.5px}",
    ".biff-l select.in{width:100%;height:32px}",
    ".biff-idx{display:flex;flex-wrap:wrap;margin:6px 0 0 -5px}.biff-idx .btn{height:28px;padding:0 5px;font-size:12.5px;color:var(--accent-ink)}",
    ".biff-idx .btn:disabled{color:var(--muted);opacity:.55}",
    ".biff-l .hint{display:block;margin:8px 0 0;color:var(--muted);font-size:12px;line-height:1.4}",
    ".biff-t{flex:1;min-height:90px;overflow:auto;border:1px solid var(--line);border-radius:var(--r)}",
    ".biff-t table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:13px}",
    ".biff-t th{position:sticky;top:0;z-index:1;padding:7px 8px;background:var(--chrome-2);color:var(--muted);font-weight:600;font-size:12px;text-align:left;border-bottom:1px solid var(--line)}",
    ".biff-t td{padding:3px 8px;border-bottom:1px solid var(--line);vertical-align:middle;overflow-wrap:anywhere}",
    ".biff-t tr:last-child td{border-bottom:0}",
    ".biff-t .c0{width:36px;text-align:center;padding:0}.biff-t .c1{width:104px;color:var(--muted)}.biff-t .c4{width:52px;text-align:right}",
    ".biff-t .c0 input{width:16px;height:16px;margin:0;vertical-align:middle;accent-color:var(--accent)}",
    ".biff-t .in{width:100%;height:28px;font-weight:600;background:transparent}",
    ".biff-t .in:hover,.biff-t .in:focus{background:var(--chrome-2)}",
    ".biff-t tr.is-off td:not(.c0){opacity:.55}.biff-t tr.is-bad td{background:color-mix(in srgb,var(--danger) 12%,transparent)}",
    ".biff-t img{display:block;max-width:150px;max-height:44px;margin:3px 0;border:1px solid var(--line);background:var(--page)}",
    ".biff-t .none{padding:18px;text-align:center;color:var(--muted)}",
    ".biff-add{display:flex;align-items:center;gap:8px;padding:10px 0 0}.biff-add .in{flex:1;height:32px;min-width:0}",
    ".biff-note{margin:8px 0 0;color:var(--muted);font-size:12px}.biff-note.warn{color:var(--warn)}",
    "#biff .error{margin:8px 0 0}#biff .dlg-f{padding:12px 18px 14px;border-top:1px solid var(--line)}",
    "#biff .biff-look{flex:1;margin:0;color:var(--muted);font-size:12.5px}",
    "#biff-done ul{margin:0 0 10px;padding-left:18px}#biff-done li{margin:0 0 6px}#biff-done h3{margin:12px 0 6px;font:600 13px/1.3 var(--font)}",
    ".biff-ask .in{width:100%;height:34px;margin-top:4px}",
    ".biff-ask .btn.danger{background:var(--danger);color:var(--float)}",
    "@media (max-width:760px){.biff-b{grid-template-columns:1fr;overflow:auto}.biff-l{border-right:0;border-bottom:1px solid var(--line);overflow:visible}.biff-t{min-height:220px}.biff-r{min-height:360px}#biff .dlg-f{flex-wrap:wrap}#biff .biff-look{flex-basis:100%}}",
    "@media (pointer:coarse){dialog .biff-kind{min-height:40px}.biff-t .in{height:38px}.biff-t .c0 input{width:22px;height:22px}}",
  ].join("\n");
  document.head.appendChild(style);

  // ---- messages -------------------------------------------------------------------------------

  const genreOf = (d) => (GENRES[d.genre] || "Autre").toLowerCase();
  const ERRORS = {
    biffage_leak: (d) => "La copie n'a pas été livrée\u00a0: une valeur (" + genreOf(d) + ") s'y lit encore" +
      (typeof d.page === "number" ? " à la page " + (d.page + 1) : "") +
      ". Masquez-la d'abord avec « Zone à masquer », ou décochez sa ligne.",
    biffage_bad_replacement: () => "Ce remplacement est vide ou trop long.",
    biffage_replacement_is_real: () => "Ce remplacement est une vraie valeur du document\u00a0: choisissez-en un autre.",
    biffage_replacement_taken: () => "Ce remplacement sert déjà pour une autre valeur\u00a0: choisissez-en un autre.",
    biffage_value_absent: (d) => "PurePDF ne trouve pas cette valeur dans les pages."
      + (d.alphabet ? " Dans une image, il ne lit que les lettres latines\u00a0: regardez-la vous-même." : ""),
    biffage_value_held: () => "Cette valeur est déjà remplacée avec une autre ligne.",
    biffage_bad_value: () => "Saisissez une valeur de 2 à 200 caractères.",
    biffage_nothing: () => "Cochez au moins une ligne.",
    biffage_gone: () => "Ce biffage n'est plus en cours. Fermez la fenêtre et recommencez.",
    biffage_failed: () => "Les pages n'ont pas pu être traitées. Votre document est intact.",
    biffage_bad_request: () => "Cette action n'a pas abouti. Réessayez.",
    stale_revision: () => "Le document a changé depuis sa lecture. Fermez la fenêtre et recommencez.",
    biffage_index_missing: () => "Cet index n'existe plus.",
    biffage_index_unreadable: () => "Cette session Windows ne peut pas ouvrir cet index, ou il est abîmé.",
    biffage_index_newer: () => "Cet index vient d'une version plus récente de PurePDF.",
    biffage_index_failed: () => "L'index n'a pas pu être écrit\u00a0: la copie n'a pas été livrée.",
    biffage_index_changed: () => "Une autre fenêtre a complété cet index. Choisissez-le de nouveau, puis recommencez.",
    biffage_index_name: () => "Donnez un nom de 1 à 80 caractères.",
    biffage_index_exists: () => "Un index porte déjà ce nom.",
    biffage_index_locked: () => "Cet index demande son mot de passe.",
    biffage_index_wrong_password: () => "Ce n'est pas le mot de passe de cet index.",
    biffage_password_mismatch: () => "Les deux saisies du mot de passe diffèrent.",
    annoter_password_short: () => "Le mot de passe doit compter au moins 8 caractères.",
    annoter_password_long: () => "Le mot de passe est trop long\u00a0: 200 caractères au plus.",
    preferences_busy: () => "Une autre fenêtre écrit dans les index. Réessayez.",
    share_busy: () => "Une autre copie est déjà en préparation\u00a0: attendez sa fin.",
    share_failed: () => "La copie n'a pas pu être écrite. Votre document est intact.",
    write_failed: () => "La copie n'a pas pu être écrite. Votre document est intact.",
    is_current_document: () => "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
    share_refused: () => "La copie est prête, mais Windows n'a pas pu la remettre à l'autre logiciel. Réessayez, ou enregistrez une copie biffée.",
    share_no_mail: () => "Aucune messagerie de ce PC ne peut joindre un fichier. Choisissez « Copier le fichier » dans « Partager ».",
    share_no_pane: () => "Le partage de Windows n'est pas disponible. Choisissez « Copier le fichier » dans « Partager ».",
  };
  const told = (e) => (ERRORS[e.code] ? ERRORS[e.code](e.data || {}) : Editor.messageFor(e));
  const api = (path, json, more) => Editor.api("/api/biffage" + path, Object.assign(
    json ? { json, quiet: true, own: true } : { quiet: true, background: true }, more));

  // ---- the window -----------------------------------------------------------------------------

  let work = null;       // {id, action, revision, confirm}
  let rows = [];
  let indexes = [];
  let index = null;      // the id of the index in use, null at random
  let busy = false;       // the copy is being made
  let waiting = 0;
  let typed = false;     // something typed would be lost with the window
  let turn = Promise.resolve(); // the calls of the window go one after the other
  const off = new Set(); // the rows unticked
  const kindOn = {};

  const close = el("button", { type: "button", className: "tb icon", title: "Fermer" }, Editor.icon("x"));
  close.setAttribute("aria-label", "Fermer");
  const kindsBox = el("div");
  const boxes = {};
  for (const [kind, name] of KINDS) {
    const count = el("small");
    const box = el("input", { type: "checkbox", id: "biff-kind-" + kind });
    boxes[kind] = { box, count };
    box.addEventListener("change", () => { kindOn[kind] = box.checked; draw(); });
    kindsBox.append(el("label", { className: "biff-kind" }, box, el("span", { textContent: name }), count));
  }
  kindsBox.setAttribute("role", "group");
  kindsBox.setAttribute("aria-labelledby", "biff-h-kinds");

  const byIndex = el("button", { type: "button", id: "biff-index", textContent: "Index" });
  const byChance = el("button", { type: "button", id: "biff-chance", textContent: "Aléatoire" });
  const modes = el("div", { className: "segb" }, byIndex, byChance);
  modes.setAttribute("role", "group");
  modes.setAttribute("aria-labelledby", "biff-h-index");
  const list = el("select", { id: "biff-indexes", className: "in" });
  list.setAttribute("aria-label", "Index du dossier");
  const small = (id, text) => el("button", { type: "button", id, className: "btn ghost", textContent: text });
  const make = small("biff-new", "Nouveau…");
  const rename = small("biff-rename", "Renommer…");
  const erase = small("biff-delete", "Supprimer…");
  const indexBox = el("div", {}, list, el("div", { className: "biff-idx" }, make, rename, erase));
  const modeHint = el("small", { className: "hint", id: "biff-mode-hint" });

  const body = el("tbody");
  const head = el("thead", {}, el("tr", {}, ...[["c0", ""], ["c1", "Genre"], ["c2", "Vraie valeur"], ["c3", "Remplacée par"], ["c4", "Fois"]]
    .map(([name, text]) => {
      const th = el("th", { className: name, scope: "col" });
      if (text) th.textContent = text;
      else th.append(el("span", { className: "sr-only", textContent: "Remplacer" }));
      return th;
    })));
  const table = el("table", {}, head, body);
  table.setAttribute("aria-labelledby", "biff-h-found");
  const added = el("input", { type: "text", id: "biff-value", className: "in", maxLength: 200, autocomplete: "off", spellcheck: false });
  added.setAttribute("aria-label", "Valeur à remplacer");
  added.placeholder = "Valeur écrite comme dans le document";
  const addOpen = el("button", { type: "button", id: "biff-add", className: "btn sm", textContent: "+ Ajouter une valeur" });
  const addOk = el("button", { type: "button", id: "biff-add-ok", className: "btn sm", textContent: "Ajouter" });
  const addLine = el("div", { className: "biff-add" }, addOpen, added, addOk);
  const notes = el("div");
  const error = el("p", { id: "biff-error", className: "error", hidden: true });
  error.setAttribute("role", "alert");
  const ok = el("button", { type: "submit", value: "ok", id: "biff-ok", className: "btn lg primary" });
  const cancel = el("button", { type: "button", className: "btn lg ghost", id: "biff-cancel", textContent: "Annuler" });
  const sub = el("p", { id: "biff-sub", className: "biff-sub" });
  const dialog = el("dialog", { id: "biff", className: "dlg" }, el("form", { method: "dialog", noValidate: true },
    el("div", { className: "dlg-h" }, el("h2", { id: "biff-title", textContent: "Biffer le document" }), close),
    sub,
    el("div", { className: "biff-b" },
      el("div", { className: "biff-l" }, el("h3", { id: "biff-h-kinds", textContent: "À remplacer" }), kindsBox,
        el("h3", { id: "biff-h-index", className: "biff-next", textContent: "Correspondance" }), modes, indexBox, modeHint),
      el("div", { className: "biff-r" }, el("h3", { id: "biff-h-found", textContent: "Trouvé dans le document" }),
        el("div", { className: "biff-t" }, table), addLine, notes, error)),
    el("div", { className: "actions dlg-f" },
      el("p", { className: "biff-look", textContent: "Relisez les pages avant d'envoyer le fichier\u00a0: aucune détection ne trouve tout." }),
      cancel, ok)));
  dialog.setAttribute("aria-labelledby", "biff-title");
  dialog.setAttribute("aria-describedby", "biff-sub");
  document.body.appendChild(dialog);

  const shownRows = () => rows.filter((r) => kindOn[r.kind]);
  const ticked = () => shownRows().filter((r) => !off.has(r.id)).map((r) => r.id);

  function say(text, row) {
    error.textContent = text || "";
    error.hidden = !text;
    for (const tr of body.children) tr.classList.toggle("is-bad", !!row && tr.dataset.row === row);
    const bad = row && body.querySelector(".is-bad");
    if (bad) bad.scrollIntoView({ block: "nearest" });
    if (text) error.scrollIntoView({ block: "nearest" }); // a small window scrolls: the reason is seen
  }

  function line(row) {
    const tr = el("tr");
    tr.dataset.row = row.id;
    const name = row.kind === "image" ? PICTURES[row.what] || "Image" : GENRES[row.genre] || "Autre";
    const box = el("input", { type: "checkbox", checked: !off.has(row.id) });
    box.setAttribute("aria-label", "Remplacer\u00a0: " + (row.value || name));
    box.addEventListener("change", () => {
      if (box.checked) off.delete(row.id); else off.add(row.id);
      tr.classList.toggle("is-off", !box.checked);
      say("");
      totals();
    });
    tr.classList.toggle("is-off", off.has(row.id));
    const value = el("td", { className: "c2" });
    const out = el("td", { className: "c3" });
    if (row.kind === "image") {
      value.append(el("img", { src: "data:image/png;base64," + row.thumb, alt: name }));
      out.textContent = "Retirée de la copie";
    } else {
      value.textContent = row.value;
      const field = el("input", { type: "text", className: "in", value: row.out, maxLength: 200, autocomplete: "off", spellcheck: false });
      field.setAttribute("aria-label", "Remplacement de " + row.value);
      field.addEventListener("change", () => retype(row, field));
      field.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); field.blur(); field.focus(); }
        else if (e.key === "Escape" && field.value !== row.out) { e.preventDefault(); e.stopPropagation(); field.value = row.out; }
      });
      out.append(field);
    }
    tr.append(el("td", { className: "c0" }, box), el("td", { className: "c1", textContent: name }), value, out,
      el("td", { className: "c4", textContent: String(row.count) }));
    return tr;
  }

  function totals() {
    const n = ticked().length;
    ok.disabled = !n || busy;
    close.disabled = cancel.disabled = busy; // the progress has its own « Annuler »
    ok.textContent = work && work.action ? "Créer et partager" : "Créer la copie biffée";
  }

  function draw() {
    for (const [kind] of KINDS) {
      const n = rows.filter((r) => r.kind === kind).length;
      boxes[kind].box.checked = kindOn[kind];
      boxes[kind].count.textContent = n ? String(n) : "";
    }
    const some = shownRows();
    body.replaceChildren(...some.map(line));
    if (!some.length) {
      body.append(el("tr", {}, el("td", { className: "none", colSpan: 5, textContent: rows.length
        ? "Aucune valeur dans les genres cochés." : "Aucune valeur trouvée. Ajoutez à la main celles que vous voyez." })));
    }
    totals();
  }

  function drawIndex() {
    byIndex.classList.toggle("is-on", index !== null);
    byIndex.setAttribute("aria-pressed", String(index !== null));
    byChance.classList.toggle("is-on", index === null);
    byChance.setAttribute("aria-pressed", String(index === null));
    indexBox.hidden = index === null;
    list.replaceChildren(...indexes.map((i) => el("option", { value: i.id, disabled: !i.readable,
      textContent: (i.readable ? i.name : "Index illisible ici") + (i.locked ? " (mot de passe)" : "") })));
    if (index !== null) list.value = index;
    modeHint.textContent = index === null
      ? "Rien n'est gardé\u00a0: aucun autre document ne reprendra ces remplacements."
        + (indexes.some((i) => i.locked) ? " Un index a un mot de passe\u00a0: ouvrez-le avec « Index » pour retrouver les siens." : "")
      : "Les autres documents biffés avec cet index gardent les mêmes remplacements. Il reste sur ce PC, chiffré.";
  }

  // one call of the window after the other; its refusal is shown under the table
  function calling(call, row) {
    waiting += 1;
    const mine = turn.then(async () => {
      waiting -= 1;
      if (!work) return null;
      dialog.setAttribute("aria-busy", "true");
      try {
        const got = await call();
        say("");
        return got;
      } catch (e) {
        say(told(e), (e.data && e.data.row) || row);
        return null;
      } finally {
        dialog.removeAttribute("aria-busy");
      }
    });
    turn = mine;
    return mine;
  }

  async function retype(row, field) {
    const wanted = field.value;
    if (wanted === row.out) return;
    typed = true;
    const got = await calling(() => api("/remplacer", { work: work.id, row: row.id, new: wanted }), row.id);
    if (!got) { field.value = row.out; return; }
    // the words of a name are shared: the other rows follow. In place: the click under way on
    // another row is not lost, nor what is being typed there
    for (const now of got.rows) {
      const old = rows.find((r) => r.id === now.id);
      const input = body.querySelector('tr[data-row="' + now.id + '"] .in');
      if (input && (input === field ? input.value === wanted : input.value === old.out)) input.value = now.out;
      old.out = now.out;
    }
    if (got.latin) {
      field.value = rows.find((r) => r.id === row.id).out;
      say("PurePDF ne sait pas écrire ce remplacement dans une page\u00a0: il reste en lettres latines.", row.id);
    }
  }

  function adding(on) {
    addOpen.hidden = on;
    added.hidden = addOk.hidden = !on;
    if (on) added.focus();
  }
  async function add() {
    const value = added.value.trim();
    if (!value) { added.focus(); return false; }
    const got = await calling(() => api("/ajouter", { work: work.id, value }));
    if (!got) { added.focus(); added.select(); return false; }
    typed = true;
    rows = got.rows;
    off.delete(got.row);
    const row = rows.find((r) => r.id === got.row);
    kindOn[row.kind] = true;
    added.value = "";
    draw();
    const tr = body.querySelector('tr[data-row="' + got.row + '"]');
    if (tr) { tr.scrollIntoView({ block: "nearest" }); tr.querySelector(".in").focus({ preventScroll: true }); }
    adding(false);
    return true;
  }
  addOpen.addEventListener("click", () => adding(true));
  addOk.addEventListener("click", add);
  added.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); add(); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); added.value = ""; adding(false); say(""); addOpen.focus(); }
  });

  // ---- the index ------------------------------------------------------------------------------

  const ask = (() => {
    const heading = el("h2", { id: "biff-ask-title" });
    const text = el("p", { id: "biff-ask-text" });
    const field = (id, name, type) => {
      const input = el("input", { type, id, className: "in", autocomplete: type === "password" ? "new-password" : "off", maxLength: type === "password" ? 200 : 80 });
      return { input, box: el("label", {}, el("span", { textContent: name }), input) };
    };
    const name = field("biff-ask-name", "Nom de l'index", "text");
    const first = field("biff-ask-password", "Mot de passe de l'index", "password");
    const second = field("biff-ask-confirmation", "Confirmation du mot de passe", "password");
    const wrong = el("p", { id: "biff-ask-error", className: "error", hidden: true });
    wrong.setAttribute("role", "alert");
    const go = el("button", { type: "submit", value: "ok", className: "btn lg primary" });
    const no = el("button", { type: "submit", value: "cancel", className: "btn lg ghost", textContent: "Annuler" });
    const box = el("dialog", { id: "biff-ask", className: "dlg biff-ask" }, el("form", { method: "dialog", noValidate: true },
      el("div", { className: "dlg-h" }, heading),
      el("div", { className: "dlg-c" }, text, name.box, first.box, second.box, wrong),
      el("div", { className: "actions dlg-f" }, el("span", { className: "grow" }), go, no)));
    box.setAttribute("aria-labelledby", "biff-ask-title");
    box.setAttribute("aria-describedby", "biff-ask-text");
    document.body.appendChild(box);
    let answer = null;
    let send = null;
    box.querySelector("form").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (e.submitter && e.submitter.value === "cancel") { box.close(); return; }
      if (go.disabled) return;
      go.disabled = true;
      try {
        answer = await send({ name: name.input.value, password: first.input.value, confirmation: second.input.value });
        box.close();
      } catch (err) {
        wrong.textContent = told(err);
        wrong.hidden = false;
        (/password/.test(err.code || "") ? first : name).input.focus();
      } finally {
        go.disabled = false;
      }
    });
    // {title, text, ok, fields, value, send}: what `send` gives, or null when it is given up
    return (o) => new Promise((resolve) => {
      heading.textContent = o.title;
      text.textContent = o.text || "";
      text.hidden = !o.text;
      go.textContent = o.ok;
      go.classList.toggle("danger", !!o.danger);
      name.box.hidden = !o.fields.includes("name");
      first.box.hidden = !o.fields.includes("password");
      second.box.hidden = !o.fields.includes("confirmation");
      first.box.firstChild.textContent = second.box.hidden ? "Mot de passe de l'index" : "Mot de passe (facultatif)";
      name.input.value = o.value || "";
      wrong.hidden = true;
      answer = null;
      send = o.send;
      box.addEventListener("close", () => { first.input.value = second.input.value = name.input.value = ""; resolve(answer); }, { once: true });
      box.showModal();
      const start = [name, first].find((f) => !f.box.hidden);
      if (start) { start.input.focus(); start.input.select(); } else no.focus();
    });
  })();

  // step 93: the password of an index, asked the same way by « Retour à l'original »
  Editor.indexPassword = (name, send) => ask({ title: "Mot de passe de l'index", text: "Index « " + name + " »",
    ok: "Ouvrir", fields: ["password"], send: (v) => send(v.password) });

  // the replacements typed follow into an index, but where it has its own
  function left(n) {
    if (n) {
      say(n > 1 ? "L'index a déjà ses remplacements pour " + n + " valeurs que vous aviez modifiées\u00a0: il les garde."
        : "L'index a déjà son remplacement pour une valeur que vous aviez modifiée\u00a0: il le garde.");
    }
  }

  async function choose(id) {
    const chosen = indexes.find((i) => i.id === id);
    let got;
    if (chosen && chosen.locked) {
      got = await calling(() => api("/choisir", { work: work.id, index: id }).catch(async (e) => {
        if (e.code !== "biffage_index_locked") throw e;
        return Editor.indexPassword(chosen.name, (password) => api("/choisir", { work: work.id, index: id, password }));
      }));
    } else got = await calling(() => api("/choisir", { work: work.id, index: id }));
    if (got) {
      index = id;
      rows = got.rows;
      draw();
      left(got.left);
    }
    drawIndex();
    return !!got;
  }

  async function create() {
    const got = await ask({ title: "Nouvel index", ok: "Créer", fields: ["name", "password", "confirmation"],
      text: "Un index par dossier\u00a0: il garde la correspondance entre les vraies valeurs et leurs remplacements. Un mot de passe perdu ne se retrouve pas, et l'index devient illisible.",
      send: async (v) => {
        const made = await api("/index", { name: v.name, password: v.password || null, confirmation: v.confirmation || null });
        const taken = await api("/choisir", { work: work.id, index: made.id, password: v.password || null });
        return { made, taken };
      } });
    if (!got) return;
    indexes = got.made.indexes;
    index = got.made.id;
    rows = got.taken.rows;
    say("");
    draw();
    drawIndex();
    left(got.taken.left);
  }

  byChance.addEventListener("click", () => { if (index !== null) choose(null); });
  byIndex.addEventListener("click", () => {
    if (index !== null) return;
    const first = indexes.find((i) => i.readable);
    if (first) choose(first.id); else create();
  });
  list.addEventListener("change", () => choose(list.value));
  make.addEventListener("click", create);
  rename.addEventListener("click", async () => {
    const now = indexes.find((i) => i.id === index);
    const got = await ask({ title: "Renommer l'index", ok: "Renommer", fields: ["name"], value: now ? now.name : "",
      send: (v) => api("/index/renommer", { id: index, name: v.name }) });
    if (got) { indexes = got.indexes; drawIndex(); }
  });
  erase.addEventListener("click", async () => {
    const now = indexes.find((i) => i.id === index);
    const got = await ask({ title: "Supprimer l'index", ok: "Supprimer", fields: [], danger: true,
      text: "L'index « " + (now ? now.name : "") + " » sera effacé pour de bon. La correspondance entre les vraies valeurs et leurs remplacements sera perdue.",
      send: (_v) => api("/index/supprimer", { id: index }) });
    if (got) { indexes = got.indexes; await choose(null); byChance.focus(); }
  });

  // ---- the copy -------------------------------------------------------------------------------

  const done = (() => {
    const text = el("p", { id: "biff-done-text" });
    const what = el("ul");
    const see = el("h3", { textContent: "À vérifier vous-même" });
    const box = el("dialog", { id: "biff-done", className: "dlg" }, el("form", { method: "dialog" },
      el("div", { className: "dlg-h" }, el("h2", { id: "biff-done-title", textContent: "Copie biffée créée" })),
      el("div", { className: "dlg-c" }, text, see, what),
      el("div", { className: "actions dlg-f" }, el("span", { className: "grow" }),
        el("button", { type: "submit", value: "ok", className: "btn lg primary", id: "biff-open", textContent: "Ouvrir la copie" }),
        el("button", { type: "submit", value: "cancel", className: "btn lg ghost", textContent: "Fermer" }))));
    box.setAttribute("aria-labelledby", "biff-done-title");
    box.setAttribute("aria-describedby", "biff-done-text");
    document.body.appendChild(box);
    return { box, text, what };
  })();

  const partOf = (some) => (some.length > 1 ? "les pages " : "la page ") + Editor.pageScope.write(some);
  const pagesOf = (some) => (some.length > 1 ? "pages " : "page ") + Editor.pageScope.write(some);

  // what the reading of the copy could not verify, in the words of the user
  function doubts(report) {
    const out = [];
    if (report.unread.length) out.push("Aucun texte lu\u00a0: " + pagesOf(report.unread) + ". PurePDF n'y a rien remplacé.");
    if (report.blind.length) {
      out.push("Dans une image, PurePDF ne lit que les lettres latines. Un nom d'un autre alphabet peut rester visible\u00a0: "
        + pagesOf(report.blind) + ". Regardez.");
    }
    if (report.doubts.length) {
      out.push("Une valeur remplacée est peut-être encore lisible, collée à un autre mot ou à un autre nombre\u00a0: "
        + pagesOf(report.doubts.map((d) => d[0])) + ". Regardez.");
    }
    if (report.small.length) {
      out.push("Un remplacement trop long pour sa place est écrit en très petit\u00a0: " + pagesOf(report.small) + ". Un plus court se lirait mieux.");
    }
    if (report.pictures_left) {
      out.push(report.pictures_left > 1 ? "Des images restent dans " + report.pictures_left + " pages." : "Des images restent dans une page.");
    }
    if (report.as_images.length) out.push("Converties en image pour ne rien garder de caché\u00a0: " + pagesOf(report.as_images) + ".");
    if (report.pictures) out.push(report.pictures > 1 ? report.pictures + " images portaient une valeur\u00a0: elles sont retirées." : "Une image portait une valeur\u00a0: elle est retirée.");
    if (report.marks) out.push("Les zones à masquer en attente sont noircies dans la copie.");
    if (report.signature_lost) out.push("La signature numérique ne vaut plus sur cette copie.");
    out.push("PurePDF ne lit ni l'écriture à la main, ni les visages, ni les codes à scanner. Une valeur absente de la liste reste dans la copie.");
    return out;
  }
  function replaced(report) {
    const n = report.replaced;
    const images = report.removed;
    const out = [];
    if (n || !images) out.push(n > 1 ? n + " passages remplacés." : n + " passage remplacé.");
    if (images) out.push(images > 1 ? images + " images ou signatures retirées." : "Une image ou une signature retirée.");
    return out.join(" ");
  }

  async function makeCopy() {
    if (busy) return;
    busy = true;
    totals();
    try {
      await copyNow();
    } finally {
      busy = false;
      if (work) {
        totals();
        // a button disabled under the focus gives it back
        if (dialog.open && [null, document.body, dialog].includes(document.activeElement)) {
          (body.querySelector(".is-bad .in") || (ok.disabled ? boxes.nom.box : ok)).focus();
        }
      }
    }
  }

  async function copyNow() {
    // a replacement just typed is taken first; refused, nothing is made. A value typed but not yet
    // added is added, and its replacement seen before the copy
    if (dialog.getAttribute("aria-busy") || waiting) { if (!(await turn)) return; }
    if (added.value.trim()) {
      if (await add()) say("Valeur ajoutée\u00a0: vérifiez son remplacement, puis créez la copie.");
      return;
    }
    const wanted = ticked();
    if (!wanted.length) { say(ERRORS.biffage_nothing()); return; }
    const sent = { work: work.id, rows: wanted, confirm_unprotect: work.confirm };
    let path = "/partager";
    if (work.action) sent.action = work.action;
    else {
      path = "/enregistrer";
      const named = await calling(() => api("/nom", { work: work.id, rows: wanted }));
      if (!named) return;
      sent.path = await Editor.pickSavePath({ suggested: named.name, title: "Enregistrer la copie biffée" });
      if (!sent.path) return;
      sent.overwrite = !!Editor.native;
    }
    let stopped = false;
    const report = await calling(async () => {
      for (;;) {
        try {
          return await Editor.shareWatched(api(path, sent, { long: true, background: true }), "Création de la copie biffée");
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
    const action = work.action;
    const part = work.pages;
    dialog.close();
    done.text.textContent = action
      ? { mail: "Le message s'ouvre dans votre messagerie, la copie en pièce jointe. ", copier: "La copie est dans le presse-papiers\u00a0: collez-la (Ctrl+V). ",
        dossier: "Le dossier de la copie s'ouvre. PurePDF effacera cette copie à un prochain démarrage\u00a0: déplacez-la pour la garder. " }[action] || ""
      : report.path + "\n";
    done.text.style.whiteSpace = "pre-line";
    done.text.style.overflowWrap = "anywhere";
    done.text.append(replaced(report) + (part ? " La copie ne contient que " + partOf(part) + "." : ""));
    done.what.replaceChildren(...doubts(report).map((t) => el("li", { textContent: t })));
    document.getElementById("biff-open").hidden = !!action;
    done.box.returnValue = "";
    done.box.showModal();
    await new Promise((resolve) => done.box.addEventListener("close", resolve, { once: true }));
    if (done.box.returnValue === "ok" && !action) {
      if (Editor.tabs && Editor.tabs.openPath) Editor.tabs.openPath(report.path);
      else Editor._openPath(report.path);
    }
  }

  dialog.querySelector("form").addEventListener("submit", (e) => {
    e.preventDefault();
    if (e.submitter === ok) makeCopy().catch((err) => { console.error(err && err.code); say(ERRORS.biffage_failed()); });
  });
  function leave() {
    if (busy || !dialog.open) return;
    if ((typed || added.value.trim()) && !window.confirm("Fermer sans créer la copie\u00a0? Les remplacements et les valeurs que vous avez saisis seront perdus.")) return;
    dialog.close();
  }
  close.addEventListener("click", leave);
  cancel.addEventListener("click", leave);
  dialog.addEventListener("cancel", (e) => { e.preventDefault(); leave(); });
  // Enter on a box ticks it: it never makes the copy. Escape is taken here: Chrome closes a dialog
  // on the second one whatever its « cancel » event says
  dialog.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); setTimeout(leave); }
    if (e.key === "Enter" && e.target.type === "checkbox") { e.preventDefault(); e.target.click(); }
  });
  dialog.addEventListener("close", () => {
    // nothing found stays in the page once the window is closed
    work = null;
    rows = [];
    body.replaceChildren();
    added.value = "";
    api("/fermer", {}).catch(() => {});
  });

  // ---- opening --------------------------------------------------------------------------------

  let opening = false;
  Editor.biffer = async ({ action = null, pages = null } = {}) => {
    if (opening || dialog.open || !Editor.state.doc) return;
    opening = true;
    try {
      if (!(await Editor.mayApplyTexts(true)) || !Editor.state.doc) return;
      if (Editor.inputPending && Editor.inputPending() && !(await Editor.mayDropInput())) return;
      const asked = { revision: Editor.state.doc.revision, pages, confirm_unprotect: false };
      let found;
      for (;;) {
        try {
          found = await Editor.shareWatched(api("/chercher", asked, { long: true, background: true }), "Lecture du document");
          break;
        } catch (e) {
          if (e.code !== "would_remove_protection" || asked.confirm_unprotect) throw e;
          if (!window.confirm("Ce PDF a des restrictions que la copie biffée n'aura plus. Continuer\u00a0?")) return;
          asked.confirm_unprotect = true;
        }
      }
      work = { id: found.work, action, pages, confirm: asked.confirm_unprotect };
      typed = false;
      sub.textContent = "Les vraies valeurs sont remplacées dans une copie" + (pages ? " qui ne contient que " + partOf(pages) : "")
        + ". L'original ne change pas.";
      off.clear();
      for (const [kind] of KINDS) kindOn[kind] = kind !== "montant";
      indexes = (await api("/index")).indexes;
      index = found.suggested && indexes.some((i) => i.id === found.suggested) ? found.suggested : null;
      rows = (await api("/choisir", { work: work.id, index })).rows;
      notes.replaceChildren(...[
        found.signed && "Ce document est signé\u00a0: la copie biffée n'aura plus de signature numérique valable.",
        found.unread.length && "Aucun texte lu\u00a0: " + pagesOf(found.unread) + ". Regardez-les vous-même.",
      ].filter(Boolean).map((t) => el("p", { className: "biff-note warn", textContent: t })));
      adding(false);
      say("");
      dialog.returnValue = "";
      dialog.showModal();
      drawIndex();
      draw();
      boxes.nom.box.focus();
    } catch (e) {
      work = null;
      if (e.code === "share_cancelled") Editor.notify("info", "Lecture arrêtée\u00a0: aucune copie n'a été créée.");
      else Editor.notify("error", told(e));
    } finally {
      opening = false;
    }
  };
})();
