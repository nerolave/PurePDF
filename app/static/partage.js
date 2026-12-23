/*
 * partage.js: the menu « Partager » of the top bar (step 86).
 *
 * #btn-share opens #share-panel under it: what to do of the document (« Avec une application »,
 * « Envoyer par mail », « Copier le fichier », then Word, Excel and the folder), and two choices
 * for the file given: its pages (all, the current one, those chosen, a range) and its copy (as it
 * is, lighter, protected by a password). A named group of buttons and fields, not an ARIA menu: it
 * holds lists and fields. The arrows go through the buttons, Tab through everything, Échap closes
 * and gives the focus back to #btn-share; a click elsewhere closes it; a window that loses the
 * focus does not (a password may be fetched in another program).
 *
 * A choice is one call, POST /api/partage: the server writes a temporary copy with the changes in
 * progress and hands it to Windows; the document and its file never change, and PurePDF sends
 * nothing. The texts and the input in progress are asked first, as before an export. A copy longer
 * than PROGRESS_AFTER_MS shows its progress with « Annuler ». GET /api/partage, read at each
 * opening, tells what this PC cannot do: the entry says so, and its click explains it and proposes
 * « Copier le fichier ». The passwords live in their fields only, emptied when the menu closes.
 *
 * step 92: the copy « Biffée » opens the window of biffage.js (Editor.biffer), which hands it over;
 * Editor.shareWatched(work, title) shows the progress of any work the server counts as a share.
 */
(function () {
  "use strict";

  const PROGRESS_AFTER_MS = 1200;
  const POLL_MS = 400;
  const MAX_PASSWORD = 40;
  const button = document.getElementById("btn-share");
  if (!button) return;

  const el = (tag, props, ...children) => {
    const n = document.createElement(tag);
    Object.assign(n, props || {});
    n.append(...children);
    return n;
  };
  const NBSP = "\u00a0";

  const style = document.createElement("style");
  style.textContent = [
    ".share-panel{position:fixed;z-index:20;width:330px;max-width:calc(100vw - 16px);max-height:calc(100vh - 64px);overflow:auto;padding:6px;background:var(--float);color:var(--text);border-radius:12px;box-shadow:var(--float-shadow)}",
    ".share-panel[hidden]{display:none}",
    ".share-panel h2{margin:0;padding:7px 10px 6px;color:var(--muted);font:600 11px/1.3 var(--font);letter-spacing:.04em;text-transform:uppercase;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}",
    ".share-act{display:flex;align-items:center;justify-content:flex-start;gap:12px;width:100%;min-height:38px;padding:5px 10px;border-radius:var(--r);background:none;box-shadow:none;color:inherit;text-align:left;font-size:13px}",
    ".share-act:hover{background:var(--chrome-3)}",
    ".share-act:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}",
    ".share-act .ic{width:18px;height:18px;flex:none;color:var(--muted)}",
    ".share-act span{min-width:0}",
    ".share-act small{display:block;color:var(--muted);font-size:12px;line-height:1.35}",
    ".share-panel hr{border:0;border-top:1px solid var(--line);margin:5px 4px}",
    ".share-line{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:4px 10px;font-size:13px}",
    ".share-line .in{width:190px;max-width:62%;height:32px}",
    ".share-more{padding:0 10px 4px}",
    ".share-more .share-line{padding:4px 0}",
    ".share-more .in{width:150px}",
    ".share-more[hidden],.share-line[hidden]{display:none}",
    ".share-more .hint{display:block;color:var(--muted);font-size:12px}",
    ".share-panel .error{margin:4px 10px;font-size:12.5px}",
    "@media (pointer:coarse){.share-act{min-height:44px}.share-line .in{height:40px}}",
  ].join("\n");
  document.head.appendChild(style);

  // ---- the entries ----------------------------------------------------------------------------

  const ENTRIES = [
    { action: "application", label: "Avec une application…", sub: "WhatsApp, Outlook, Partage de proximité", icon: "apps",
      off: "Le partage de Windows n'est pas disponible" },
    { action: "mail", label: "Envoyer par mail", sub: "Le PDF est joint au message", icon: "mail",
      off: "Aucune messagerie ne peut joindre un fichier" },
    { action: "copier", label: "Copier le fichier", sub: "À coller où vous voulez", icon: "copy" },
    null,
    { action: "word", label: "Ouvrir dans Word", icon: "pdf2word", off: "Aucun logiciel n'ouvre les fichiers Word" },
    { action: "excel", label: "Tableaux vers Excel", icon: "table", off: "Aucun logiciel n'ouvre les fichiers Excel" },
    { action: "dossier", label: "Afficher dans le dossier", icon: "folder" },
    null,
  ];
  // drawn here: the set of symbols of the page is closed
  const DRAWN = {
    apps: '<rect x="4" y="4" width="6.500" height="6.500" rx="1.500"/><rect x="13.500" y="4" width="6.500" height="6.500" rx="1.500"/><rect x="4" y="13.500" width="6.500" height="6.500" rx="1.500"/><path d="M16.750 13.500v6.500M13.500 16.750h6.500"/>',
    mail: '<rect x="3.500" y="5.500" width="17" height="13" rx="2"/><path d="M4 7l8 6 8-6"/>',
    copy: '<rect x="8.500" y="8.500" width="11" height="11.500" rx="1.800"/><path d="M15.500 8.500V6A1.800 1.800 0 0 0 13.700 4.200H6A1.800 1.800 0 0 0 4.200 6v8A1.800 1.800 0 0 0 6 15.800h2.500"/>',
    table: '<rect x="3.500" y="4.500" width="17" height="15" rx="1.800"/><path d="M3.500 9.500h17M3.500 14.500h17M9.500 4.500v15"/>',
    folder: '<path d="M3.500 7A1.500 1.500 0 0 1 5 5.500h4.200l2 2.500H19a1.500 1.500 0 0 1 1.500 1.500v8A1.500 1.500 0 0 1 19 19H5a1.500 1.500 0 0 1-1.500-1.500z"/>',
  };
  function iconOf(name) {
    if (!DRAWN[name]) return Editor.icon(name);
    const holder = el("span");
    holder.innerHTML = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' + DRAWN[name] + "</svg>";
    return holder.firstChild;
  }

  const title = el("h2", { id: "share-title", textContent: "Partager" });
  const panel = el("div", { id: "share-panel", className: "share-panel", hidden: true }, title);
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-labelledby", "share-title");
  const acts = [];
  for (const e of ENTRIES) {
    if (!e) { panel.append(el("hr")); continue; }
    const small = el("small");
    const act = el("button", { type: "button", className: "share-act", id: "share-" + e.action },
      iconOf(e.icon), el("span", {}, e.label, small));
    act.addEventListener("click", () => choose(e));
    e.button = act;
    e.small = small;
    acts.push(act);
    panel.append(act);
  }

  const pages = el("select", { id: "share-pages", className: "in" });
  const range = el("input", { id: "share-range", className: "in", type: "text", maxLength: 1000, autocomplete: "off" });
  range.setAttribute("aria-describedby", "share-range-hint share-error");
  const rangeBox = el("div", { className: "share-more", hidden: true },
    el("label", { className: "share-line" }, el("span", { textContent: "Plage de pages" }), range),
    el("small", { id: "share-range-hint", className: "hint", textContent: "Par exemple 3, 2-5 ou 1,4,7-9" }));
  const copies = el("select", { id: "share-copy", className: "in" });
  for (const [value, text] of [["telle", "Telle quelle"], ["allegee", "Allégée"], ["protegee", "Avec mot de passe"],
    ["biffee", "Biffée"] /* step 92 */]) {
    copies.append(el("option", { value, textContent: text }));
  }
  copies.setAttribute("aria-describedby", "share-copy-hint");
  const copyHint = el("small", { id: "share-copy-hint", className: "hint share-more", hidden: true });
  const password = el("input", { id: "share-password", className: "in", type: "password", autocomplete: "new-password", maxLength: MAX_PASSWORD });
  const confirmation = el("input", { id: "share-confirmation", className: "in", type: "password", autocomplete: "new-password", maxLength: MAX_PASSWORD });
  const passwordBox = el("div", { className: "share-more", hidden: true },
    el("label", { className: "share-line" }, el("span", { textContent: "Mot de passe de la copie" }), password),
    el("label", { className: "share-line" }, el("span", { textContent: "Confirmation" }), confirmation));
  const error = el("p", { id: "share-error", className: "error", hidden: true });
  error.setAttribute("role", "alert");
  panel.append(
    el("label", { className: "share-line" }, el("span", { textContent: "Pages" }), pages), rangeBox,
    el("label", { className: "share-line" }, el("span", { textContent: "Copie" }), copies), copyHint, passwordBox, error);
  document.body.appendChild(panel);

  // ---- opening and closing --------------------------------------------------------------------

  let able = {};      // what this PC can do, as GET /api/partage says; until then everything
  let busy = false;

  function place() {
    const r = button.getBoundingClientRect();
    panel.style.top = r.bottom + 6 + "px";
    panel.style.left = Math.max(8, Math.min(r.right, window.innerWidth - 8) - panel.offsetWidth) + "px";
  }

  function subtitles() {
    for (const e of ENTRIES) {
      if (!e) continue;
      const off = able[e.action] === false;
      const bare = copies.value === "protegee" && (e.action === "word" || e.action === "excel") ? "Sans mot de passe" : "";
      e.small.textContent = off ? e.off : e.sub || bare;
      e.small.hidden = !e.small.textContent;
    }
  }

  function choices() {
    rangeBox.hidden = pages.value !== "range";
    passwordBox.hidden = copies.value !== "protegee";
    copyHint.textContent = copies.value === "allegee" ? "Les images sont réduites pour que le fichier pèse moins."
      : copies.value === "biffee" ? "Les données personnelles sont remplacées\u00a0: une fenêtre les montre d'abord." : ""; // step 92
    copyHint.hidden = !copyHint.textContent;
    error.hidden = true;
    subtitles();
    place();
  }

  function pageChoices() {
    const doc = Editor.state.doc, page = Editor.state.page;
    const chosen = Editor.state.selection.slice().sort((a, b) => a - b);
    const other = chosen.length > 1 || (chosen.length === 1 && chosen[0] !== page);
    pages.replaceChildren(el("option", { value: "all", textContent: "Tout le document" }),
      el("option", { value: "current", textContent: "Page courante (" + (page + 1) + ")" }),
      ...(other ? [el("option", { value: "selection", textContent: "Pages choisies (" + Editor.pageScope.write(chosen) + ")" })] : []),
      el("option", { value: "range", textContent: "Plage de pages" }));
    pages.value = "all";
    range.value = chosen.length ? Editor.pageScope.write(chosen) : String(page + 1);
    pages.disabled = doc.page_count === 1;
  }

  async function open(focusFirst) {
    if (button.disabled || !panel.hidden) return;
    title.textContent = "Partager « " + (Editor.state.doc.name || "document") + " »";
    pageChoices();
    copies.value = "telle";
    panel.hidden = false;
    button.setAttribute("aria-expanded", "true");
    choices();
    if (focusFirst) acts[0].focus({ preventScroll: true });
    try {
      able = await Editor.api("/api/partage", { quiet: true, background: true });
    } catch (e) {
      able = {};
    }
    subtitles();
    if (!panel.hidden) place();
  }

  function close(refocus) {
    if (panel.hidden) return;
    panel.hidden = true;
    password.value = confirmation.value = "";
    button.setAttribute("aria-expanded", "false");
    if (refocus) button.focus({ preventScroll: true });
  }

  pages.addEventListener("change", () => { choices(); if (pages.value === "range") { range.focus(); range.select(); } });
  copies.addEventListener("change", () => { choices(); if (copies.value === "protegee") password.focus(); });
  for (const field of [range, password, confirmation]) field.addEventListener("input", () => { error.hidden = true; });

  // the keys that open it from the keyboard go to its first entry; a click leaves the focus here
  // (detail counts the presses of a pointer: 0 for a key, or for « Partager » in « Rechercher »)
  button.addEventListener("click", (e) => (panel.hidden ? open(e.detail === 0) : close(false)));
  button.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (panel.hidden) open(true);
      else acts[0].focus({ preventScroll: true });
    } else if (e.key === "Escape" && !panel.hidden) { e.preventDefault(); e.stopPropagation(); close(true); }
    else if (e.key === "Tab" && !e.shiftKey && !panel.hidden) { e.preventDefault(); acts[0].focus({ preventScroll: true }); }
  });

  panel.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); return; }
    const at = acts.indexOf(document.activeElement);
    if (at >= 0 && ["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) {
      e.preventDefault();
      const next = e.key === "Home" ? 0 : e.key === "End" ? acts.length - 1
        : (at + (e.key === "ArrowDown" ? 1 : -1) + acts.length) % acts.length;
      acts[next].focus();
    } else if (e.key === "Tab") {
      // the panel stands at the end of the page: Tab at its ends goes back to its button
      const stops = [...panel.querySelectorAll("button, select, input")].filter((n) => !n.disabled && n.getClientRects().length);
      const edge = e.shiftKey ? stops[0] : stops[stops.length - 1];
      if (document.activeElement === edge) { e.preventDefault(); close(true); }
    } else if (e.key === "Enter" && e.target.tagName === "INPUT") {
      e.preventDefault();
      acts[0].focus();
    }
  });
  document.addEventListener("pointerdown", (e) => {
    if (!panel.hidden && !panel.contains(e.target) && !button.contains(e.target)) close(false);
  }, true);
  window.addEventListener("resize", () => { if (!panel.hidden) place(); });

  // ---- dialogs --------------------------------------------------------------------------------

  function makeDialog(id, okText, otherText) {
    const heading = el("h2", { id: id + "-title" });
    const text = el("p", { id: id + "-text" });
    const ok = el("button", { type: "submit", className: "btn lg primary", value: "ok", textContent: okText });
    const foot = el("div", { className: "actions dlg-f" }, el("span", { className: "grow" }), ok);
    if (otherText) foot.append(el("button", { type: "submit", className: "btn lg ghost", value: "cancel", textContent: otherText }));
    const body = el("div", { className: "dlg-c" }, text);
    const form = el("form", { method: "dialog" }, el("div", { className: "dlg-h" }, heading), body, foot);
    const dialog = el("dialog", { id, className: "dlg" }, form);
    dialog.setAttribute("aria-labelledby", heading.id);
    dialog.setAttribute("aria-describedby", text.id);
    document.body.appendChild(dialog);
    return { dialog, form, heading, text, ok, body };
  }

  const refusal = makeDialog("share-refusal", "Copier le fichier", "Fermer");
  const REFUSALS = {
    share_no_mail: ["Aucune messagerie ne peut joindre le fichier",
      "Sur ce PC, aucune messagerie installée n'accepte un fichier venu d'un autre logiciel. C'est le cas du nouvel Outlook " +
      "et des messageries ouvertes dans un navigateur. Copiez le fichier, puis collez-le dans votre message. " +
      "Le nouvel Outlook se trouve aussi dans « Avec une application »."],
    share_no_word: ["Word n'est pas installé",
      "Aucun logiciel de ce PC n'ouvre les fichiers Word (.docx). Vous pouvez copier le PDF et le coller où vous voulez."],
    share_no_excel: ["Excel n'est pas installé",
      "Aucun logiciel de ce PC n'ouvre les fichiers Excel (.xlsx). Vous pouvez copier le PDF et le coller où vous voulez."],
    share_no_pane: ["Le partage de Windows n'est pas disponible",
      "Ce PC n'a pas le panneau de partage de Windows. Copiez le fichier, puis collez-le dans l'application de votre choix."],
    share_refused: ["Windows n'a pas pris le fichier",
      "Le fichier est prêt, mais Windows n'a pas pu le remettre à l'autre logiciel. Copiez le fichier, puis collez-le où vous voulez."],
  };
  const NOT_HERE = { application: "share_no_pane", mail: "share_no_mail", word: "share_no_word", excel: "share_no_excel" };
  function askCopy(code) {
    [refusal.heading.textContent, refusal.text.textContent] = REFUSALS[code];
    return new Promise((resolve) => {
      refusal.dialog.addEventListener("close", () => resolve(refusal.dialog.returnValue === "ok"), { once: true });
      refusal.dialog.returnValue = "";
      refusal.dialog.showModal();
      refusal.ok.focus();
    });
  }

  const progress = makeDialog("share-progress", "Annuler");
  progress.ok.classList.remove("primary");
  const PREPARED = "Préparation du fichier";
  progress.heading.textContent = PREPARED;
  progress.text.setAttribute("role", "status");
  const bar = el("progress", { max: 1 });
  bar.style.width = "100%";
  progress.body.append(bar);
  let stopping = false;
  function askStop(e) {
    e.preventDefault();
    if (stopping) return;
    stopping = true;
    progress.ok.disabled = true;
    progress.text.textContent = "Arrêt en cours…";
    Editor.api("/api/partage/annuler", { json: {}, quiet: true, own: true }).catch(() => {});
  }
  progress.form.addEventListener("submit", askStop);
  progress.dialog.addEventListener("cancel", askStop);

  // The conversion to Word goes through four phases (app/engine/word.py), whose shares of the time
  // were measured on a form of 27 pages (2026-12-23).
  const PHASES = {
    lecture: ["lecture des pages", 0, 0.65],
    analyse: ["repérage des colonnes", 0.65, 0.1],
    mise_en_page: ["repérage des paragraphes et des tableaux", 0.75, 0.1],
    ecriture: ["écriture du fichier Word", 0.85, 0.15],
  };
  // step 92: the phases of a biffed copy (app/engine/biffage_copie.py), the share of the time of each
  const BIFFED = {
    biffage_lecture: ["Lecture des pages", 0, 1],
    biffage_ecriture: ["Écriture de la copie", 0, 0.4],
    biffage_relecture: ["Vérification de la copie", 0.4, 0.6],
  };
  // {text, part} of what GET /api/partage/avancement answers, part from 0 to 1; null without a count
  Editor.workTold = (now) => {
    if (!now || !now.total) return null;
    const biffed = BIFFED[now.phase];
    if (biffed) {
      const part = biffed[1] + biffed[2] * (now.done / now.total);
      const percent = Math.floor(part * 100) + "\u00a0%";
      return { part, percent, text: biffed[0] + "\u00a0: page " + Math.min(now.done + 1, now.total) + " sur " + now.total + " (" + percent + ")" };
    }
    const phase = PHASES[now.phase];
    if (!phase && now.total < 2) return null;
    const whole = now.done / now.total;
    const part = phase ? phase[1] + phase[2] * whole : whole;
    const page = "page " + Math.min(now.done + 1, now.total) + " sur " + now.total;
    const percent = Math.floor(part * 100) + "\u00a0%";
    return { part, percent, text: phase
      ? "Étape " + (Object.keys(PHASES).indexOf(now.phase) + 1) + " sur 4\u00a0: " + phase[0] + ", " + page + " (" + percent + ")"
      : "Recherche des tableaux\u00a0: " + page + " (" + percent + ")" };
  };

  // the window of the progress of `work`, once it has lasted PROGRESS_AFTER_MS
  async function watched(work, title) {
    progress.heading.textContent = title || PREPARED;
    let over = false;
    stopping = false;
    progress.ok.disabled = false;
    progress.text.textContent = title ? "PurePDF lit les pages." : "La copie à partager est en préparation.";
    bar.removeAttribute("value");
    (async () => {
      await new Promise((r) => setTimeout(r, PROGRESS_AFTER_MS));
      if (over) return;
      progress.dialog.showModal();
      progress.ok.focus();
      while (!over) {
        try {
          const now = await Editor.api("/api/partage/avancement", { quiet: true, background: true });
          if (over || stopping) break;
          const told = Editor.workTold(now);
          if (told) {
            bar.value = told.part;
            progress.text.textContent = told.text;
          }
        } catch (e) { /* the call that works says what fails */ }
        await new Promise((r) => setTimeout(r, POLL_MS));
      }
    })();
    try {
      return await work;
    } finally {
      over = true;
      if (progress.dialog.open) progress.dialog.close();
    }
  }

  Editor.shareWatched = watched; // step 92

  // ---- the gesture ----------------------------------------------------------------------------

  const COPY_FORBIDDEN = {
    word: "Ce PDF interdit la copie de son contenu\u00a0: le fichier Word en contiendra le texte sans ces restrictions. Continuer\u00a0?",
    excel: "Ce PDF interdit la copie de son contenu\u00a0: le classeur Excel en contiendra les tableaux sans ces restrictions. Continuer\u00a0?",
    other: "Ce PDF a des restrictions que la copie de ces pages n'aura plus. Continuer\u00a0?",
  };
  const BAD_PASSWORD = "Le mot de passe doit compter de 1 à 40 caractères, lettres sans accent, chiffres, espaces ou signes du clavier.";
  const MISMATCH = "Les deux saisies du mot de passe diffèrent.";
  const ERRORS = {
    share_no_table: (d) => (d.empty ? "Aucun tableau avec des valeurs dans ces pages." : "Aucun tableau trouvé dans ces pages.") +   // step 91
      (d.empty ? " " + emptied(d.empty) : "") + (d.unread ? " " + unread(d.unread) : ""),
    share_busy: () => "Un partage est déjà en préparation\u00a0: attendez sa fin.",
    share_failed: () => "Le fichier à partager n'a pas pu être écrit. Votre document est intact.",
    share_already_protected: () => "Ce PDF a déjà une protection dont le mot de passe des droits est inconnu. Partagez-le tel quel\u00a0: il la garde.",
    share_bad_request: () => "Cette action n'a pas abouti. Réessayez.",
    bad_pages: () => "Les pages demandées n'existent pas dans le document.",
    stale_revision: () => "Le document a changé pendant la préparation. Recommencez.",
    write_failed: () => "Le fichier à partager n'a pas pu être écrit. Votre document est intact.",
    structure_bad_password: () => BAD_PASSWORD,
    structure_password_mismatch: () => MISMATCH,
  };
  const messageOf = (e) => (ERRORS[e.code] ? ERRORS[e.code](e.data || {}) : Editor.messageFor(e));

  function unread(n) {
    return (n > 1 ? n + " pages scannées n'ont pas été lues" : "1 page scannée n'a pas été lue") +
      "\u00a0: lancez d'abord « Reconnaissance Textuelle du document (OCR) ».";
  }

  // step 91: a header alone, or an empty grid, is told and not sent
  function emptied(n) {
    return n > 1 ? n + " tableaux sans valeur lisible n'ont pas été mis dans le classeur."
      : "1 tableau sans valeur lisible n'a pas été mis dans le classeur.";
  }

  function weight(bytes) {
    const [value, unit] = bytes >= 1e6 ? [bytes / 1e6, "Mo"] : [Math.max(1, bytes / 1e3), "Ko"];
    return value.toLocaleString("fr-FR", { maximumFractionDigits: value < 10 ? 1 : 0 }) + NBSP + unit;
  }

  function refuse(text, field) {
    error.textContent = text;
    error.hidden = false;
    place();
    error.scrollIntoView({ block: "nearest" });
    field.focus();
    return null;
  }

  // the choices of the panel as the body of the call, or null once their refusal is shown
  async function read(entry) {
    const doc = Editor.state.doc;
    const body = { action: entry.action, revision: doc.revision };
    if (pages.value === "current") body.pages = [Editor.state.page];
    else if (pages.value === "selection") body.pages = Editor.state.selection.slice().sort((a, b) => a - b);
    else if (pages.value === "range") {
      try {
        body.pages = (await Editor.api("/api/pages/range", { json: { text: range.value, revision: doc.revision }, quiet: true, own: true })).pages;
      } catch (e) {
        return refuse(e.code === "stale_revision" ? ERRORS.stale_revision() : Editor.pageScope.message(e), range);
      }
    }
    if (entry.action === "word" || entry.action === "excel") return body;
    body.copy_as = copies.value;
    if (copies.value === "protegee") {
      if (!/^[\x20-\x7e]{1,40}$/.test(password.value)) return refuse(BAD_PASSWORD, password);
      if (password.value !== confirmation.value) return refuse(MISMATCH, confirmation);
      body.password = password.value;
      body.confirmation = confirmation.value;
    }
    return body;
  }

  async function choose(entry) {
    if (busy || !Editor.state.doc) return;
    // step 92: Word and Excel would take the document as it is; never without a word
    if (copies.value === "biffee" && (entry.action === "word" || entry.action === "excel")) {
      refuse("La copie biffée est un PDF\u00a0: choisissez une autre ligne, ou une autre copie.", copies);
      return;
    }
    busy = true;
    try {
      // impossible on this PC: the PDF may be copied instead, with the copy chosen (a password asked
      // for is never dropped without a word)
      const off = able[entry.action] === false;
      const bare = copies.value === "telle";
      const body = await read(off ? { action: "copier" } : entry);
      if (!body) return;
      const biffed = copies.value === "biffee"; // step 92
      close(true);
      if (off && !(await askCopy(NOT_HERE[entry.action]))) return;
      if (biffed) { await Editor.biffer({ action: body.action, pages: body.pages || null }); return; } // step 92
      // what is being typed on the page goes in the copy, or is left out, as before an export
      if (!(await Editor.mayApplyTexts(true)) || !Editor.state.doc) return;
      if (Editor.inputPending && Editor.inputPending() && !(await Editor.mayDropInput())) return;
      body.revision = Editor.state.doc.revision;
      await send(body, bare);
    } catch (e) {
      console.error(e);
      Editor.notify("error", "Cette action n'a pas abouti. Réessayez.");
    } finally {
      busy = false;
    }
  }

  // ---- the copies of the menu « Enregistrer » (enregistrer_menu.js, 2026-12-23) -----------------

  const lock = makeDialog("copy-lock", "Choisir le dossier", "Annuler");
  lock.heading.textContent = "Copie protégée par un mot de passe";
  lock.text.textContent = "Ce mot de passe sera demandé à chaque ouverture de la copie. Notez-le\u00a0: sans lui, elle ne s'ouvre plus. " +
    "Votre document ne change pas.";
  const secret = (id) => el("input", { id, className: "in", type: "password", autocomplete: "new-password", maxLength: MAX_PASSWORD });
  const first = secret("copy-password");
  const second = secret("copy-confirmation");
  const wrong = el("p", { id: "copy-lock-error", className: "error", hidden: true });
  wrong.setAttribute("role", "alert");
  lock.body.append(
    el("label", { className: "share-line" }, el("span", { textContent: "Mot de passe de la copie" }), first),
    el("label", { className: "share-line" }, el("span", { textContent: "Confirmation" }), second), wrong);
  for (const field of [first, second]) {
    field.setAttribute("aria-describedby", "copy-lock-error");
    field.addEventListener("input", () => { wrong.hidden = true; });
  }
  lock.form.addEventListener("submit", (e) => {
    if (e.submitter && e.submitter.value === "cancel") return;
    const bad = !/^[\x20-\x7e]{1,40}$/.test(first.value) ? [BAD_PASSWORD, first]
      : first.value !== second.value ? [MISMATCH, second] : null;
    if (!bad) return;
    e.preventDefault();
    wrong.textContent = bad[0];
    wrong.hidden = false;
    bad[1].focus();
  });
  function askSecret() {
    return new Promise((resolve) => {
      lock.dialog.addEventListener("close", () => {
        const got = lock.dialog.returnValue === "ok" ? { password: first.value, confirmation: second.value } : null;
        first.value = second.value = "";
        resolve(got);
      }, { once: true });
      lock.dialog.returnValue = "";
      wrong.hidden = true;
      lock.dialog.showModal();
      first.focus();
    });
  }

  const COPIES = {
    allegee: { suffix: " (allégé).pdf", title: "Enregistrer une copie allégée" },
    protegee: { suffix: " (protégé).pdf", title: "Enregistrer une copie protégée" },
  };
  const savedAs = (kind, done) => (kind === "protegee" ? "Copie protégée enregistrée\u00a0: " + done.path
    : done.lighter ? "Copie allégée enregistrée (" + weight(done.size) + " au lieu de " + weight(done.size_before) + ")\u00a0: " + done.path
      : "Ce document est déjà aussi léger que possible\u00a0: la copie pèse autant que lui. Elle est enregistrée\u00a0: " + done.path) +
    (done.signature_lost ? " Sa signature numérique n'est plus valable." : "");

  Editor.saveKind = async (kind) => {
    if (busy || !Editor.state.doc) return;
    busy = true;
    try {
      if (!(await Editor.mayApplyTexts(true)) || !Editor.state.doc) return;
      if (Editor.inputPending && Editor.inputPending() && !(await Editor.mayDropInput())) return;
      const body = { copy_as: kind, overwrite: !!Editor.native };
      if (kind === "protegee") {
        const got = await askSecret();
        if (!got) return;
        Object.assign(body, got);
      }
      if (!Editor.state.doc) return;
      const stem = (Editor.state.doc.name || "document.pdf").replace(/\.pdf$/i, "");
      body.path = await Editor.pickSavePath({ suggested: stem + COPIES[kind].suffix, title: COPIES[kind].title });
      if (!body.path || !Editor.state.doc) return;
      body.revision = Editor.state.doc.revision;
      for (;;) {
        try {
          const done = await watched(Editor.api("/api/partage/enregistrer", { json: body, quiet: true, own: true, long: true, background: true }));
          Editor.notify(done.signature_lost ? "warning" : "success", savedAs(kind, done));
          return;
        } catch (e) {
          if (e.code === "file_exists" && !body.overwrite) {
            if (!window.confirm("Le fichier « " + body.path + " » existe déjà. Le remplacer\u00a0?")) return;
            body.overwrite = true;
          } else if (e.code === "would_remove_protection" && !body.confirm_unprotect) {
            if (!window.confirm(COPY_FORBIDDEN.other)) return;
            body.confirm_unprotect = true;
          } else {
            Editor.notify(e.code === "share_cancelled" ? "info" : "error", e.code === "share_cancelled"
              ? "Copie arrêtée\u00a0: aucun fichier n'a été écrit." : SAVE_ERRORS[e.code] || messageOf(e));
            return;
          }
        }
      }
    } catch (e) {
      console.error(e);
      Editor.notify("error", "Cette action n'a pas abouti. Réessayez.");
    } finally {
      busy = false;
    }
  };
  const SAVE_ERRORS = {
    is_current_document: "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
    share_busy: "Une autre copie est déjà en préparation\u00a0: attendez sa fin.",
    share_failed: "La copie n'a pas pu être écrite. Votre document est intact.",
    write_failed: "La copie n'a pas pu être écrite. Votre document est intact.",
    share_already_protected: "Ce PDF a déjà une protection dont le mot de passe des droits est inconnu\u00a0: cette copie n'est pas possible.",
  };

  async function send(body, bare) {
    for (;;) {
      let done;
      try {
        done = await watched(Editor.api("/api/partage", { json: body, quiet: true, own: true, long: true, background: true }));
      } catch (e) {
        if (e.code === "would_remove_protection" && !body.confirm_unprotect) {
          if (!window.confirm(COPY_FORBIDDEN[body.action] || COPY_FORBIDDEN.other)) return;
          body.confirm_unprotect = true;
          continue;
        }
        if (e.code === "share_cancelled") { Editor.notify("info", "Partage annulé."); return; }
        if (REFUSALS[e.code] && body.action !== "copier" && body.action !== "dossier") {
          if (body.copy_as || bare) {
            if (!(await askCopy(e.code))) return;
            body.action = "copier";
            continue;
          }
          Editor.notify("error", REFUSALS[e.code][0] + ".");
          return;
        }
        Editor.notify("error", e.code === "share_refused"
          ? (body.action === "copier" ? "Le presse-papiers de Windows est occupé. Réessayez." : "Le dossier n'a pas pu s'ouvrir. Réessayez.")
          : messageOf(e));
        return;
      }
      tell(body, done);
      return;
    }
  }

  function tell(body, done) {
    const name = "« " + done.name + " »";
    let kind = "success";
    let text = {
      application: "",
      mail: "Le message s'ouvre dans votre messagerie, " + name + " en pièce jointe.",
      copier: name + " est copié. Collez-le dans un message ou un dossier (Ctrl+V).",
      word: name + " s'ouvre. Pour le garder, enregistrez-le dans un de vos dossiers.",
      excel: name + " s'ouvre avec " + (done.tables > 1 ? done.tables + " tableaux, un par feuille" : "1 tableau") +
        ". Pour le garder, enregistrez-le dans un de vos dossiers.",
      dossier: done.own ? "" : "Le dossier de la copie s'ouvre. PurePDF effacera cette copie à un prochain démarrage\u00a0: déplacez-la pour la garder.",
    }[body.action];
    const more = [];
    if (body.copy_as === "allegee") {
      more.push(done.lighter ? "Copie allégée\u00a0: " + weight(done.size) + " au lieu de " + weight(done.size_before) + "."
        : "Ce document ne peut pas être allégé\u00a0: la copie est telle quelle.");
    }
    if (done.signature_lost) { more.push("La signature numérique ne vaut plus sur cette copie."); kind = "warning"; }
    if (done.unread) { more.push(unread(done.unread)); kind = "warning"; }
    if (done.failed) {
      more.push(done.failed > 1 ? "Les tableaux de " + done.failed + " pages n'ont pas pu être lus." : "Les tableaux d'une page n'ont pas pu être lus.");
      kind = "warning";
    }
    if (done.empty) { more.push(emptied(done.empty)); kind = "warning"; }   // step 91
    if (done.illegible) {   // step 91: the cells of a scan whose writing could not be read
      more.push(done.illegible > 1 ? done.illegible + " cases illisibles sont restées vides." : "1 case illisible est restée vide.");
      kind = "warning";
    }
    text = [text, ...more].filter(Boolean).join(" ");
    if (text) Editor.notify(kind, text);
  }

  function update() {
    button.disabled = !Editor.state.doc;
    if (button.disabled) close(false);
  }
  Editor.on("change", update);
  update();
})();
