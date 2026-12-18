/*
 * secours.js (step 52): the copies of rescue, « Enregistrer une copie », the name proposed, the
 * buttons of the journal and the warning of a truncated PDF.
 *
 * * At the launch, the page without a document (never a tab of app/static/onglets.js, whose
 *   fragment carries e34host) asks GET /api/secours; each copy left by a tab that ended badly is
 *   proposed in #secours-dialog with the name of its document and its time, « Reprendre » and
 *   « Jeter ». Nothing is taken nor thrown without that gesture; « Fermer » leaves them for the
 *   next launch. « Reprendre » closes the document shown first; a document changed (a copy taken
 *   a moment before, B06) is dropped only after a question that names it and the copy, and says
 *   « Annuler » then « Fermer » keeps it to be saved. Then POST /api/secours/take, asking the
 *   password of a protected PDF (Editor.askPassword).
 * * Editor.saveCopy(): writes the document elsewhere by POST /api/document/save {copy: true}; the
 *   tab stays on the document of origin. No button since 2026-12-10 (enregistrer_menu.js).
 * * Editor.suggestName(): the name GET /api/secours/name proposes, read by « Enregistrer sous » of
 *   core.js and by « Enregistrer une copie » for a document without a file.
 * * « Ouvrir le journal » and « Effacer le journal » in the section « Confidentialité » of
 *   « À Propos » (event editor:about-privacy of apropos.js).
 * * A PDF rebuilt at its reading (info().repaired) shows one warning per opening.
 */
(function () {
  "use strict";

  const params = new URLSearchParams(location.hash.slice(1));
  const inFrame = params.has("e34host");
  const SAY = {
    secours_gone: "Cette copie de secours a déjà été reprise ou jetée.",
    secours_taken: "Cette copie de secours est déjà reprise dans un autre onglet.",
    secours_unreadable: "Cette copie de secours est illisible\u00a0: jetez-la.",
    copy_is_document: "Une copie ne remplace jamais le fichier du document\u00a0: choisissez un autre nom.",
    journal_failed: "Le journal n'a pas pu être atteint.",
  };

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function when(text) {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(text || "");
    return m ? "le " + m[3] + "/" + m[2] + "/" + m[1] + " à " + m[4] + ":" + m[5] : "à une heure inconnue";
  }

  // ---- the name proposed ---------------------------------------------------------------

  Editor.suggestName = async function () {
    const doc = Editor.state.doc;
    try {
      return (await Editor.api("/api/secours/name", { quiet: true })).name;
    } catch (e) {
      return doc ? doc.name : "";
    }
  };

  // ---- « Enregistrer une copie » ----------------------------------------------------------

  // 2026-12-10: no button in the bar any more (decision of the human: one button « Enregistrer »
  // and its menu, enregistrer_menu.js, without the copy); Editor.saveCopy stays for the engine route.

  let copying = false;
  async function saveCopy() {
    if (copying || !Editor.state.doc) return false;
    copying = true;
    try {
      if (!(await Editor.mayApplyTexts(false)) || !Editor.state.doc) return false;
      const doc = Editor.state.doc;
      const path = await Editor.pickSavePath({
        suggested: doc.path || (await Editor.suggestName()),
        title: "Enregistrer une copie",
        hint: "Le document ouvert reste le même\u00a0: seule la copie est écrite à cet endroit.",
      });
      if (!path) return false;
      const body = { path, overwrite: Editor.native, copy: true };
      for (;;) {
        try {
          await Editor.api("/api/document/save", {
            json: body, handle: ["file_exists", "would_invalidate_signature", "copy_is_document"] });
        } catch (e) {
          if (e.code === "file_exists") {
            if (!window.confirm("Le fichier « " + path + " » existe déjà. Le remplacer\u00a0?")) return false;
            body.overwrite = true;
            continue;
          }
          if (e.code === "would_invalidate_signature") {
            if (!window.confirm("Ce PDF porte une signature numérique\u00a0: écrire la copie dans son fichier d'origine invalidera la signature. Continuer\u00a0?")) return false;
            body.confirm_invalidate_signature = true;
            continue;
          }
          if (e.code === "copy_is_document") Editor.notify("error", SAY.copy_is_document);
          return false;
        }
        Editor.notify("success", "Copie enregistrée\u00a0: " + path + ". L'onglet reste sur « " + doc.name + " ».");
        return true;
      }
    } finally {
      copying = false;
    }
  }
  Editor.saveCopy = saveCopy;

  // ---- the warning of a truncated PDF -------------------------------------------------------

  Editor.on("open", () => {
    const doc = Editor.state.doc;
    if (doc && doc.repaired) {
      Editor.notify("warning", "Ce PDF était abîmé (coupé avant sa fin) et a été reconstruit\u00a0: " +
        "des pages peuvent manquer. « Enregistrer » remplacerait l'original par cette version reconstruite.");
    }
  });

  // ---- the journal in « À Propos » --------------------------------------------------------

  document.addEventListener("editor:about-privacy", (event) => {
    const box = event.detail;
    if (!box) return;
    const row = el("div", "actions about-journal");
    const openJournal = el("button", "btn", "Ouvrir le journal");
    openJournal.type = "button";
    const clearJournal = el("button", "btn", "Effacer le journal");
    clearJournal.type = "button";
    openJournal.addEventListener("click", async () => {
      try {
        await Editor.api("/api/journal/open", { method: "POST", json: {}, own: true, handle: ["journal_failed"] });
        Editor.notify("info", "Le journal des erreurs s'ouvre dans le Bloc-notes.");
      } catch (e) {
        if (e.code === "journal_failed") Editor.notify("error", SAY.journal_failed);
      }
    });
    clearJournal.addEventListener("click", async () => {
      if (!window.confirm("Effacer le journal des erreurs\u00a0? Ses lignes seront perdues.")) return;
      try {
        await Editor.api("/api/journal/clear", { method: "POST", json: {}, own: true, handle: ["journal_failed"] });
        Editor.notify("success", "Journal effacé.");
      } catch (e) {
        if (e.code === "journal_failed") Editor.notify("error", SAY.journal_failed);
      }
    });
    row.append(openJournal, clearJournal);
    box.appendChild(row);
  });

  // ---- the copies left, proposed at the launch ------------------------------------------------

  let dialog = null;

  function ensureDialog() {
    if (dialog) return dialog;
    dialog = el("dialog", "dlg");
    dialog.id = "secours-dialog";
    dialog.setAttribute("aria-labelledby", "secours-title");
    const head = el("div", "dlg-h");
    const title = el("h2", "", "Copies de secours");
    title.id = "secours-title";
    head.appendChild(title);
    const body = el("div", "dlg-c");
    body.appendChild(el("p", "", "PurePDF s'est arrêté sans que ces documents soient enregistrés. " +
      "Une copie de secours de chacun est gardée."));
    const list = el("ul", "secours-list");
    list.setAttribute("aria-label", "Copies de secours");
    body.appendChild(list);
    body.appendChild(el("p", "", "« Fermer » les garde pour le prochain lancement."));
    const foot = el("div", "actions dlg-f");
    foot.appendChild(el("span", "grow"));
    const close = el("button", "btn lg ghost secours-close", "Fermer");
    close.type = "button";
    close.addEventListener("click", () => dialog.close());
    foot.appendChild(close);
    dialog.append(head, body, foot);
    // « Fermer », Échap, the last copy gone: the focus never stays on <body> (B03)
    dialog.addEventListener("close", () => setTimeout(() => {
      const at = document.activeElement;
      if (!at || at === document.body || dialog.contains(at)) focusOutside();
    }, 0));
    document.body.appendChild(dialog);
    return dialog;
  }

  // The focus once the proposal is closed: the page shown, else « Ouvrir un PDF » of the empty screen.
  function focusOutside() {
    if (Editor.state.doc && Editor.focusViewer) {
      Editor.focusViewer();
      return;
    }
    const empty = document.getElementById("btn-open-empty");
    if (empty && empty.offsetParent !== null) empty.focus({ preventScroll: true });
  }

  // The focus in the proposal after a gesture (B03): the first button of the copy at ``index``
  // (the next one once a copy is gone, the last when it was the last), else « Fermer ».
  function focusIn(index) {
    if (!dialog || !dialog.open) return;
    const items = dialog.querySelectorAll(".secours-copy");
    const item = items.length ? items[Math.min(Math.max(index, 0), items.length - 1)] : null;
    const target = (item && item.querySelector("button")) || dialog.querySelector(".secours-close");
    if (target) target.focus({ preventScroll: true });
  }

  function indexOf(copy) {
    if (!dialog) return 0;
    const items = Array.from(dialog.querySelectorAll(".secours-copy"));
    const at = items.findIndex((item) => item.dataset.id === copy.id);
    return at < 0 ? 0 : at;
  }

  function show(copies) {
    if (!copies.length) {
      if (dialog && dialog.open) dialog.close();
      return;
    }
    const box = ensureDialog();
    const list = box.querySelector(".secours-list");
    list.textContent = "";
    for (const copy of copies) {
      const item = el("li", "secours-copy");
      item.dataset.id = copy.id;
      const name = copy.readable ? copy.name : "Copie illisible" + (copy.name ? " (" + copy.name + ")" : "");
      const label = el("p", "secours-name");
      label.append(el("strong", "", name), " ", el("span", "secours-time", "copie " + when(copy.time)));
      item.appendChild(label);
      const actions = el("div", "actions");
      if (copy.readable) {
        const take = el("button", "btn primary", "Reprendre");
        take.type = "button";
        take.setAttribute("aria-label", "Reprendre " + name);
        take.addEventListener("click", () => takeCopy(copy, name));
        actions.appendChild(take);
      }
      const drop = el("button", "btn", "Jeter");
      drop.type = "button";
      drop.setAttribute("aria-label", "Jeter " + name);
      drop.addEventListener("click", () => throwCopy(copy, name));
      actions.appendChild(drop);
      item.appendChild(actions);
      list.appendChild(item);
    }
    if (!box.open) box.showModal();
  }

  async function reload() {
    try {
      show((await Editor.api("/api/secours", { quiet: true, background: true })).copies || []);
    } catch (e) {
      /* nothing to propose */
    }
  }

  async function throwCopy(copy, name) {
    const at = indexOf(copy);
    if (!window.confirm("Jeter la copie de secours de « " + name + " »\u00a0? Ses modifications seront perdues.")) {
      focusIn(at);
      return;
    }
    try {
      const reply = await Editor.api("/api/secours/throw", {
        json: { id: copy.id }, own: true, handle: ["secours_gone", "secours_taken"] });
      Editor.notify("info", "Copie de secours jetée.");
      show(reply.copies || []);
    } catch (e) {
      if (SAY[e.code]) Editor.notify("warning", SAY[e.code]);
      await reload();
    }
    focusIn(at);  // the next copy, or « Fermer »; the page once the proposal is closed
  }

  // The question before a taking drops a document changed (B06): it names that document (often
  // a copy taken a moment before) and gives the way out without loss, « Annuler » then « Fermer ».
  function mayDropShown(name) {
    const shown = Editor.state.doc;
    return window.confirm("« " + (shown ? shown.name : "Le document ouvert") + " » a des modifications non enregistrées\u00a0: " +
      "reprendre « " + name + " » les perdra définitivement. Les abandonner\u00a0?\n\n" +
      "Pour les garder, choisissez « Annuler », puis « Fermer »\u00a0: vous pourrez enregistrer « " +
      (shown ? shown.name : "le document") + " », et les autres copies de secours seront proposées au prochain lancement.");
  }

  let taking = false;
  async function takeCopy(copy, name) {
    if (taking) return false;
    taking = true;
    const at = indexOf(copy);
    let taken = false;
    try {
      let password = null;
      let discard = false;
      if (Editor.state.doc) {
        // the texts in progress of « Texte » first, as every replacing of the document (core.js)
        if (!(await Editor.mayApplyTexts(true))) return false;
        if (Editor.state.doc && Editor.state.doc.modified) {
          // never the question of core.js, which names neither the document nor the copy
          if (!mayDropShown(name)) return false;
          discard = true;
        } else if (Editor.state.doc && !(await Editor.closeDocument())) {
          return false;
        }
      }
      for (;;) {
        try {
          await Editor.api("/api/secours/take", {
            json: { id: copy.id, password, discard },
            handle: ["unsaved_changes", "password_required", "wrong_password", "secours_gone",
              "secours_taken", "secours_unreadable"],
          });
          break;
        } catch (e) {
          if (e.code === "unsaved_changes") {
            // changed since the question: asked again on what it is now
            await Editor.refresh();
            if (!mayDropShown(name)) return false;
            discard = true;
            continue;
          }
          if (e.code === "password_required" || e.code === "wrong_password") {
            password = await Editor.askPassword(e.code === "wrong_password");
            if (password === null) return false;
            continue;
          }
          if (SAY[e.code]) Editor.notify("warning", SAY[e.code]);
          await reload();
          return false;
        }
      }
      password = null;
      await Editor.refresh();
      Editor.notify("success", "Copie de secours reprise\u00a0: « " + Editor.state.doc.name +
        " ». Elle n'est pas encore enregistrée.");
      await reload();
      taken = true;
      if (dialog && dialog.open) focusIn(at);
      else focusOutside();  // the page shown, as after an opening (B03)
      return true;
    } finally {
      taking = false;
      if (!taken) focusIn(at);  // a refused taking: back on the copy, never <body>
    }
  }

  if (!inFrame) {
    Editor.ready.then(() => { if (!Editor.state.doc) reload(); });
  }
})();
