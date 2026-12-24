/*
 * pages.js: tools of step 02, groups "Pages" and "Convertir".
 * Uses only the Editor API of core.js; its styles and dialogs are added here.
 * Error codes of /api/pages and /api/convert are translated by MESSAGES below.
 */
(function () {
  "use strict";

  const style = document.createElement("style");
  style.textContent = `
    .thumb.drop-before { box-shadow: 0 -4px 0 0 var(--accent); }
    .thumb.drop-after { box-shadow: 0 4px 0 0 var(--accent); }
    .thumb.dragged { opacity: .45; }
    /* The column scrolls: a thumbnail never shrinks below its whole page, and a
       page is drawn at most 110 px high so a few pages fit side by side. */
    #thumbnails .thumb { flex-shrink: 0; }
    #thumbnails .thumb img { max-height: 110px; }
    .pages-busy { color: var(--warn); background: var(--warn-bg);
      padding: 2px 8px; border-radius: 3px; }
    .pages-busy-stop { align-self: flex-start; }
    dialog fieldset.fr { padding: 0; margin: 4px 0 0; }
    dialog .choices label { margin: 0; }
  `;
  document.head.appendChild(style);

  const name = (d) => (d && d.name ? "« " + d.name + " »" : "Ce fichier");
  const MESSAGES = {
    share_busy: "Une autre copie est déjà en préparation\u00a0: attendez sa fin.",
    cannot_delete_all: "Un document garde au moins une page\u00a0: laissez-en une hors de la sélection.",
    bad_pages: "Les pages demandées n'existent pas dans le document.",
    bad_rotation: "Cet angle de rotation n'est pas possible.",
    bad_dpi: "Choisissez une résolution de 72, 150 ou 300 points par pouce.",
    bad_request: "Cette action n'a pas abouti. Réessayez.",
    stale_revision: "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez.",
    no_source: "Aucun fichier choisi.",
    not_pdf: (d) => name(d) + " n'est pas un PDF lisible.",
    not_image: (d) => name(d) + " n'est pas une image lisible\u00a0: choisissez une image JPEG ou PNG.",
    wrong_password: (d) => "Mot de passe incorrect pour " + name(d) + ".",
    bad_path: "Indiquez un nom de fichier.",
    wrong_extension: (d) => "Le nom du fichier doit se terminer par " + (d.extension || "") + ".",
    is_directory: "Ce chemin désigne un dossier\u00a0: indiquez un nom de fichier.",
    folder_not_found: "Le dossier de destination n'existe pas.",
    is_current_document: "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
    write_failed: "Le fichier n'a pas pu être écrit. Les fichiers existants sont intacts.",
    bad_name: "Ce nom de fichier est refusé par Windows\u00a0: retirez les caractères < >\u00a0: \" |\u00a0? * et gardez-le sous 255 caractères.",
    pdf_truncated: (d) => name(d) + " est incomplet\u00a0: sa fin manque, le fichier a sans doute été coupé pendant une copie ou un téléchargement.",
    partial_write: (d) => "L'écriture s'est arrêtée en cours de route. Fichiers déjà remplacés\u00a0: " +
      (d.replaced || []).join(", ") + "." +
      ((d.kept || []).length ? " Leur ancien contenu est gardé dans\u00a0: " + d.kept.join(", ") + "." : ""),
  };

  function messageOf(e) {
    const m = MESSAGES[e && e.code];
    if (typeof m === "function") return m((e && e.data) || {});
    return m || Editor.messageFor(e);
  }

  // Every call is quiet: this script shows its own French message.
  function call(path, opts) {
    return Editor.api(path, Object.assign({}, opts, { quiet: true }));
  }

  function fail(e) {
    Editor.notify("error", messageOf(e));
    // a page operation asked on a view the document left: the page reads the document of now
    if (e && e.code === "stale_revision") Editor.refresh().catch(() => {});
  }

  // The revision the page shows: a page operation names its pages by their numbers, which are
  // those of that view only (the server refuses another revision, stale_revision).
  function shown() {
    return Editor.state.doc ? Editor.state.doc.revision : null;
  }

  // ---- dialogs ------------------------------------------------------------

  // The window of the socle (step 09, .dlg of the mock-up): a header with its title and the
  // cross « Fermer », the fields, a footer with the main button and « Fermer ».
  function makeDialog(id, title, inner) {
    const dialog = document.createElement("dialog");
    dialog.id = id;
    dialog.className = "dlg";
    dialog.setAttribute("aria-labelledby", id + "-title");
    dialog.innerHTML = '<form method="dialog"><div class="dlg-h"><h2 id="' + id + '-title"></h2>' +
      '<button type="button" class="tb icon dlg-close" aria-label="Fermer" title="Fermer"></button></div>' +
      '<div class="dlg-c">' + inner + '</div>' +
      '<div class="actions dlg-f"><span class="grow"></span><button type="submit" class="btn lg primary" value="ok"></button>' +
      '<button type="submit" class="btn lg ghost" value="cancel" formnovalidate>Fermer</button></div></form>';
    dialog.querySelector("h2").textContent = title;
    dialog.querySelector(".dlg-close").appendChild(Editor.icon("x"));
    document.body.appendChild(dialog);
    return dialog;
  }

  function showDialog(dialog, focus) {
    return new Promise((resolve) => {
      dialog.addEventListener("close", function done() {
        dialog.removeEventListener("close", done);
        resolve(dialog.returnValue === "ok");
      });
      dialog.returnValue = "";
      dialog.showModal();
      if (focus) focus.focus();
    });
  }

  const pwDialog = makeDialog("pages-password-dialog", "PDF protégé",
    '<p id="pages-password-text"></p><p id="pages-password-error" class="error" hidden></p>' +
    '<label><span class="lb">Mot de passe du PDF</span> <input id="pages-password-input" class="in" type="password" autocomplete="off"></label>');
  pwDialog.querySelector('button[value="ok"]').textContent = "Valider le mot de passe";

  async function askPassword(data, wrong) {
    const input = pwDialog.querySelector("#pages-password-input");
    pwDialog.querySelector("#pages-password-text").textContent =
      "Le PDF " + name(data) + " est protégé. Saisissez son mot de passe.";
    const err = pwDialog.querySelector("#pages-password-error");
    err.textContent = "Mot de passe incorrect, réessayez.";
    err.hidden = !wrong;
    input.value = "";
    // emptied as soon as read, as the password of the opening (core.js, B01 of step 16)
    const ok = await showDialog(pwDialog, input);
    const value = input.value;
    input.value = "";
    return ok ? value : null;
  }

  const imgDialog = makeDialog("pages-images-dialog", "PDF vers images",
    '<label><span class="lb">Résolution</span> <select id="pages-dpi" class="in">' +
    '<option value="72">72 points par pouce</option>' +
    '<option value="150" selected>150 points par pouce</option>' +
    '<option value="300">300 points par pouce</option></select></label>' +
    '<fieldset class="fr"><legend class="lb">Pages à convertir</legend><div class="choices">' +
    '<label><input type="radio" name="pages-scope" value="selection" checked> Pages sélectionnées</label>' +
    '<label><input type="radio" name="pages-scope" value="all"> Tout le document</label></div></fieldset>');
  imgDialog.querySelector('button[value="ok"]').textContent = "Choisir le fichier";

  // ---- scope of a gesture: the whole document, the current page, the pages chosen, a range (step 53)

  // The one reading of a range is the engine's (pages.parse_range, POST /api/pages/range): the
  // page never parses a range itself, it words the refusal of the engine (reason) in French.
  function rangeMessage(e) {
    const d = (e && e.data) || {};
    if (!e || e.code !== "bad_range") return messageOf(e);
    if (d.reason === "empty") return "Indiquez les pages à prendre, par exemple 3, 2-5 ou 1,4,7-9.";
    if (d.reason === "zero") return "Les pages se comptent à partir de 1\u00a0: retirez le 0.";
    if (d.reason === "reversed") {
      const [a, b] = String(d.part || "").split("-");
      return "La plage " + d.part + " est à l'envers\u00a0: écrivez " + b + "-" + a + ".";
    }
    if (d.reason === "beyond") {
      return "La page " + d.page + " n'existe pas\u00a0: ce document en a " + d.count + ".";
    }
    // step 57 (53 B15): an empty item is a comma too many (« 1,3, », « 1,,3 »): the input of the
    // range is bounded to the length the engine reads, so no other refusal comes without an item
    if (d.reason === "unreadable" && !String(d.part || "").trim()) {
      return "Une virgule est en trop\u00a0: retirez-la, ou écrivez un numéro de page de chaque côté, par exemple 1,3.";
    }
    return "« " + (d.part || "") + " » n'est pas lisible\u00a0: écrivez des numéros de page séparés par des virgules, par exemple 1,4,7-9.";
  }

  // Pages (0 based, sorted) written as a range of the dialog: [0, 1, 2, 4] -> "1-3, 5".
  function writeRange(pages) {
    const parts = [];
    for (let i = 0; i < pages.length; i++) {
      let j = i;
      while (j + 1 < pages.length && pages[j + 1] === pages[j] + 1) j++;
      parts.push(j > i ? (pages[i] + 1) + "-" + (pages[j] + 1) : String(pages[i] + 1));
      i = j;
    }
    return parts.join(", ");
  }

  let scopeSeq = 0;
  const CHOOSE_AGAIN = "Le document a changé\u00a0: choisissez de nouveau les pages.";

  // The fieldset of the scopes, for « Imprimer », « PDF vers Word » and « Numéros et tampons ».
  // reset() checks « Tout le document » and writes the pages chosen in the range (reset({stale:
  // true}) asks the choice again after a refusal on a stale view, see below); read()
  // resolves to {all, pages} (0 based, in the order of the document), or null after writing the
  // refusal under the field (nothing prepared then). onChange(): a scope or the range changed.
  function scopeField(onChange) {
    const p = "scope-" + (++scopeSeq);
    const box = document.createElement("fieldset");
    box.className = "fr scope";
    box.innerHTML = '<legend class="lb">Pages</legend><div class="choices">' +
      '<label><input type="radio" name="' + p + '" value="all" checked> Tout le document</label>' +
      '<label><input type="radio" name="' + p + '" value="current"> <span class="scope-current">Page courante</span></label>' +
      '<label class="scope-selection"><input type="radio" name="' + p + '" value="selection"> <span class="scope-selection-text">Pages choisies</span></label>' +
      '<label><input type="radio" name="' + p + '" value="range"> Plage</label></div>' +
      '<label><span class="lb" id="' + p + '-range-label">Plage de pages</span> <input id="' + p + '-range" class="in" type="text" maxlength="1000" autocomplete="off" aria-describedby="' + p + '-range-hint ' + p + '-error"></label>' +
      '<small id="' + p + '-range-hint" class="lb">Par exemple 3, 2-5 ou 1,4,7-9</small>' +
      '<p id="' + p + '-error" class="error" role="alert" hidden></p>';
    const input = box.querySelector("#" + p + "-range");
    const error = box.querySelector("#" + p + "-error");
    const radio = (v) => box.querySelector('input[value="' + v + '"]');
    const changed = () => { error.hidden = true; if (onChange) onChange(); };
    box.addEventListener("change", changed);
    input.addEventListener("input", () => { radio("range").checked = true; changed(); });

    function chosen() {
      return Editor.state.selection.slice().sort((a, b) => a - b);
    }

    // The labels follow the document of now: number of the current page, pages chosen, the line
    // « Pages choisies » hidden when no other page is chosen.
    function labels() {
      const page = Editor.state.page;
      const sel = chosen();
      const other = sel.length > 1 || (sel.length === 1 && sel[0] !== page);
      box.querySelector(".scope-current").textContent = "Page courante (" + (page + 1) + ")";
      box.querySelector(".scope-selection").hidden = !other;
      box.querySelector(".scope-selection-text").textContent = "Pages choisies (" + writeRange(sel) + ")";
    }

    // A choice of pages made on a view the document left (stale_revision, B12 and B16): a page
    // number of the old document designates nothing sure in the new one, so every scope but
    // « Tout le document » is unchecked and the human chooses again; the range keeps its text.
    function askAgain() {
      box.querySelectorAll('input[name="' + p + '"]').forEach((r) => { r.checked = false; });
      error.textContent = CHOOSE_AGAIN;
      error.hidden = false;
      box.querySelector('input[name="' + p + '"]').focus();
    }

    // reset() at the opening: « Tout le document » checked, the range written from the pages
    // chosen. reset({ stale: true }) after a refusal on a stale view: the labels of now, and the
    // choice asked again unless « Tout le document » was checked (it still means the same).
    function reset(opts) {
      const doc = Editor.state.doc;
      const page = Editor.state.page;
      labels();
      if (opts && opts.stale) {
        if (value() !== "all") askAgain();
        return;
      }
      const sel = chosen();
      input.value = sel.length ? writeRange(sel) : String(page + 1);
      radio("all").checked = true;
      error.hidden = true;
      if (!doc) input.value = "";
    }

    // the scope checked, or null when the choice is asked again (nothing checked)
    function value() {
      const c = box.querySelector('input[name="' + p + '"]:checked');
      return c ? c.value : null;
    }

    // quiet: a reading no gesture asked (the preview of the stamps): no message, no focus moved.
    async function read(quiet) {
      const doc = Editor.state.doc;
      if (!doc) return null;
      const kind = value();
      if (!kind) {
        if (!quiet) askAgain();
        return null;
      }
      // step 65 (B17): each answer carries the revision its pages were read on
      const revision = shown();
      if (kind === "all") return { all: true, pages: doc.pages.map((_, i) => i), revision };
      if (kind === "current") return { all: false, pages: [Editor.state.page], revision };
      if (kind === "selection") return { all: false, pages: chosen(), revision };
      try {
        const got = await Editor.api("/api/pages/range", { json: { text: input.value, revision },
          quiet: true, background: !!quiet });
        return { all: false, pages: got.pages, revision };
      } catch (e) {
        if (quiet) return null;
        if (e && e.code === "stale_revision") {
          askAgain();
          Editor.refresh().then(labels).catch(() => {});
          return null;
        }
        error.textContent = rangeMessage(e);
        error.hidden = false;
        input.focus();
        return null;
      }
    }

    return { element: box, reset, read, value, input };
  }

  // A window that asks the scope alone (« Imprimer », « PDF vers Word »): « Tout le document »
  // checked and the main button focused, so Entrée does the gesture of before, Échap cancels.
  // ask() resolves to {all, pages}, or null when closed.
  function scopeDialog(id, title, okText) {
    const dialog = makeDialog(id, title, "");
    const ok = dialog.querySelector('button[value="ok"]');
    ok.textContent = okText;
    const field = scopeField();
    dialog.querySelector(".dlg-c").appendChild(field.element);
    let result = null;
    dialog.querySelector("form").addEventListener("submit", async (e) => {
      if (!e.submitter || e.submitter.value !== "ok") return;
      e.preventDefault();
      const got = await field.read();
      if (!got) return;
      result = got;
      dialog.close("ok");
    });
    return async function ask() {
      field.reset();
      result = null;
      const done = await showDialog(dialog, ok);
      return done ? result : null;
    };
  }

  Editor.pageScope = { field: scopeField, dialog: scopeDialog, message: rangeMessage, write: writeRange };

  // ---- helpers ----------------------------------------------------------------

  function selection() {
    return Editor.state.selection.slice().sort((a, b) => a - b);
  }

  function pagesText(n) {
    return n + (n > 1 ? " pages" : " page");
  }

  function suggested(suffix, ext) {
    const doc = Editor.state.doc;
    const base = (doc.path || doc.name || "document").replace(/\.pdf$/i, "");
    return base + suffix + ext;
  }

  // Sends the files picked (paths in the window, File objects in a browser),
  // asks the password of each protected source, and retries.
  async function sendSources(path, picked, options, onExtra) {
    const list = Array.isArray(picked) ? picked : [picked];
    const passwords = list.map(() => null);
    let wrong = false;
    for (;;) {
      const opts = Object.assign({}, options, { passwords });
      let init;
      if (typeof list[0] === "string") {
        init = { json: Object.assign({ paths: list }, opts) };
      } else {
        const form = new FormData();
        for (const f of list) form.append("files", f, f.name);
        form.append("options", JSON.stringify(opts));
        init = { form };
      }
      try {
        return await call(path, init);
      } catch (e) {
        if ((e.code === "password_required" || e.code === "wrong_password") && e.data.source !== undefined) {
          wrong = e.code === "wrong_password";
          if (wrong) Editor.notify("warning", messageOf(e));
          const pw = await askPassword(e.data, wrong);
          if (pw === null) {
            Editor.notify("info", "Opération annulée.");
            return null;
          }
          passwords[e.data.source] = pw;
          continue;
        }
        const next = onExtra ? await onExtra(e, options) : false;
        if (next === "stop") return null;
        if (next) continue;
        fail(e);
        return null;
      }
    }
  }

  // Writes a file apart: confirmation before replacing an existing file. `unprotectText`: the
  // question asked when the file written would lose the restrictions of the PDF. `working(on)`:
  // shows the state of a work in progress during each call only, never under a question (B78).
  async function writeApart(path, body, confirmText, unprotectText, working = () => {}) {
    for (;;) {
      let e;
      working(true);
      try {
        return await call(path, { json: body });
      } catch (err) {
        e = err;
      } finally {
        working(false);
      }
      if (e.code === "file_exists" && !body.overwrite) {
        if (!window.confirm(confirmText(e.data.path || body.path))) {
          Editor.notify("info", "Opération annulée.");
          return null;
        }
        body.overwrite = true;
        continue;
      }
      // The extract (app/engine/pages.py) of a PDF with restrictions of unknown owner
      // writes a file without them, and so do PDF to Word and PDF to images of a PDF whose
      // copy is forbidden (app/engine/convert.py): asked first. The save of the document keeps them.
      if (e.code === "would_remove_protection" && !body.confirm_unprotect) {
        if (!window.confirm(unprotectText || "Ce PDF porte des restrictions dont le mot de passe est inconnu\u00a0: le fichier extrait ne les aura plus. Continuer\u00a0?")) {
          Editor.notify("info", "Opération annulée.");
          return null;
        }
        body.confirm_unprotect = true;
        continue;
      }
      if (e.code === "share_cancelled") {
        Editor.notify("info", "Conversion arrêtée\u00a0: aucun fichier n'a été écrit.");
        return null;
      }
      fail(e);
      return null;
    }
  }

  let busy = false;
  const tools = [];
  const needDoc = [];

  function update() {
    const open = !!Editor.state.doc;
    for (const b of tools) b.disabled = busy || (needDoc.includes(b) && !open);
    allBox.disabled = busy || !open;
  }

  // A page operation changes the document: a « Texte » case kept on the page with an input in
  // progress is asked first (step 20, Editor.mayDropInput); with none, the operation starts at
  // once, in the gesture that asked (a file chooser needs it).
  async function guarded(fn) {
    if (busy) return;
    if (Editor.inputPending && Editor.inputPending() && !(await Editor.mayDropInput())) return;
    try { await fn(); } catch (e) { fail(e); }
  }

  function tool(id, label, group, onClick, requiresDoc = true) {
    const b = Editor.registerTool({ id, label, group, onClick: () => guarded(onClick) });
    tools.push(b);
    if (requiresDoc) needDoc.push(b);
    return b;
  }

  // ---- page operations -----------------------------------------------------------

  // `pages` given (menu of a thumbnail): those pages, whatever the box says.
  // Two quick clicks on « Tourner » turn twice (a half turn): each rotation waits for the one
  // before it, so that it carries the revision the page shows by then and is never refused as
  // asked on an older view.
  let turning = Promise.resolve();
  function rotate(delta, pages) {
    const run = turning.then(() => rotateNow(delta, pages));
    turning = run.catch(() => {});
    return run;
  }

  async function rotateNow(delta, pages) {
    const all = !pages && allBox.checked;
    const body = all ? { all: true, delta } : { pages: pages || selection(), delta };
    body.revision = shown();
    let info;
    try { info = await call("/api/pages/rotate", { json: body }); } catch (e) { return fail(e); }
    await Editor.refresh();
    const n = all ? info.page_count : body.pages.length;
    Editor.notify("success", (delta > 0 ? "Rotation à droite de " : "Rotation à gauche de ") +
      (all ? "tout le document (" + pagesText(n) + ")." : pagesText(n) + "."));
  }

  // One deletion at a time: a second gesture made while the first is on its way (double click,
  // Suppr pressed twice) would read the selection of before and delete the page that took the rank.
  let deleting = false;
  async function removePages(pages) {
    if (deleting) return;
    deleting = true;
    try {
      const sel = pages || selection();
      let info;
      try { info = await call("/api/pages/delete", { json: { pages: sel, revision: shown() } }); } catch (e) { return fail(e); }
      const first = Math.min(sel[0], info.page_count - 1);
      Editor.state.page = first;
      Editor.state.selection = [first];
      await Editor.refresh();
      Editor.notify("success", pagesText(sel.length) + (sel.length > 1 ? " supprimées." : " supprimée."));
    } finally {
      deleting = false;
    }
  }

  // After the displayed page (toolbar), or after `afterPage` (menu of a thumbnail).
  // Several files chosen in one gesture go in, in the order chosen, as one operation; one of
  // them refused, nothing is inserted (the engine opens every source before it changes anything).
  async function insertPdf(afterPage) {
    const picked = await Editor.pickFile({ accept: ".pdf,application/pdf", multiple: true });
    if (!picked || !picked.length) return;
    const several = picked.length > 1;
    const after = afterPage === undefined ? Editor.state.page : afterPage;
    const info = await sendSources("/api/pages/insert", picked, { after, revision: shown() });
    if (!info) return;
    Editor.state.page = after + 1;
    Editor.state.selection = [after + 1];
    await Editor.refresh();
    Editor.notify("success", pagesText(info.added) + " insérée" + (info.added > 1 ? "s" : "") +
      " après la page " + (after + 1) + (several ? " (" + picked.length + " fichiers)." : "."));
    Editor.notify("info", several ? "Les signets des PDF insérés ne sont pas repris."
      : "Les signets du PDF inséré ne sont pas repris.");
  }

  // "Sauvegarder dans un nouveau PDF": the pages written apart, the document unchanged.
  async function saveToNewPdf(pages) {
    const sel = pages || selection();
    const path = await Editor.pickSavePath({ suggested: suggested("_extrait", ".pdf"),
                                             title: "Enregistrer dans un nouveau PDF" });
    if (!path) return;
    // The native dialog of Windows already asked before overwriting.
    const info = await writeApart("/api/pages/extract", { pages: sel, path, overwrite: Editor.native },
      (p) => "Le fichier « " + p + " » existe déjà. Le remplacer\u00a0?");
    if (info) Editor.notify("success", "" + pagesText(info.page_count) +
      " enregistrée" + (info.page_count > 1 ? "s" : "") + " dans " + info.path);
  }

  // ---- drag and drop of thumbnails ---------------------------------------------------
  // Pointer events, not the native HTML5 drag: in the window, pywebview cancels any
  // dragstart whose target is an IMG (webview/js/customize.js), so a thumbnail
  // grabbed by its image never moved. The native drag is disabled on the thumbnails.

  const nav = document.getElementById("thumbnails");
  const DRAG_THRESHOLD = 5;   // px before a press becomes a drag; below, a click
  const EDGE = 32;            // px from the top or bottom of the column that scroll it
  const LONG_PRESS = 450;     // ms a finger stays on a thumbnail before its slide moves pages
  let press = null;           // {id, x, y, page, started, cancelled}
  let dragging = null;        // pages moved, once the drag started
  let dropBefore = null;      // page the moved pages go before (page_count: at the end)
  let swallowClick = false;
  let edgeTimer = null;       // the column goes on scrolling while the pointer stays at its edge
  const EDGE_MS = 40;

  const dragStyle = document.createElement("style");
  dragStyle.textContent = "#thumbnails .thumb, #thumbnails .thumb img { user-select: none; -webkit-user-drag: none; }";
  document.head.appendChild(dragStyle);

  function clearMarks() {
    for (const t of nav.querySelectorAll(".drop-before, .drop-after, .dragged")) {
      t.classList.remove("drop-before", "drop-after", "dragged");
    }
  }

  function markThumbs() {
    for (const t of nav.querySelectorAll(".thumb")) {
      t.draggable = false;
      for (const img of t.querySelectorAll("img")) img.draggable = false;
    }
  }

  // No native drag starts from the column (it would end the pointer with pointercancel).
  nav.addEventListener("dragstart", (e) => e.preventDefault());

  function endDrag() {
    if (press) {
      try { if (nav.hasPointerCapture(press.id)) nav.releasePointerCapture(press.id); } catch (err) { /* gone */ }
    }
    clearTimeout(edgeTimer);
    dragging = null;
    dropBefore = null;
    clearMarks();
  }

  function updateDrop(x, y) {
    clearTimeout(edgeTimer);
    const r = nav.getBoundingClientRect();
    const thumbs = Array.from(nav.querySelectorAll(".thumb"));
    for (const t of thumbs) t.classList.remove("drop-before", "drop-after");
    // Out of the column: nowhere to drop, released there nothing changes.
    if (x < r.left || x > r.right || y < r.top || y > r.bottom) {
      dropBefore = null;
      return;
    }
    const top = nav.scrollTop;
    if (y < r.top + EDGE) nav.scrollTop -= EDGE / 2;
    else if (y > r.bottom - EDGE) nav.scrollTop += EDGE / 2;
    // the pointer held still at the edge scrolls on, to the end of the column (08/B02)
    if (nav.scrollTop !== top) edgeTimer = setTimeout(() => { if (dragging) updateDrop(x, y); }, EDGE_MS);
    let before = thumbs.length;
    for (const t of thumbs) {
      const b = t.getBoundingClientRect();
      if (y < b.top + b.height / 2) { before = Number(t.dataset.page); break; }
    }
    dropBefore = before;
    if (before < thumbs.length) thumbs[before].classList.add("drop-before");
    else if (thumbs.length) thumbs[thumbs.length - 1].classList.add("drop-after");
  }

  // The pages the press moves (the selection it is part of, else its page), marked as taken.
  function takePages() {
    const sel = selection();
    const pages = sel.includes(press.page) ? sel : [press.page];
    for (const p of pages) {
      const t = nav.querySelector('.thumb[data-page="' + p + '"]');
      if (t) t.classList.add("dragged");
    }
    return pages;
  }

  nav.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || busy || press) return;
    const thumb = e.target.closest && e.target.closest(".thumb");
    if (!thumb || !nav.contains(thumb)) return;
    press = { id: e.pointerId, x: e.clientX, y: e.clientY, page: Number(thumb.dataset.page),
              started: false, cancelled: false, touch: e.pointerType === "touch", held: false };
    // Step 71, point 4: a finger moves pages after a long press only; before it, a slide is the
    // scroll of the column, as ever
    if (press.touch) {
      const p = press;
      setTimeout(() => {
        if (press !== p) return;
        p.held = true;
        takePages();  // the thumbnail shows that a slide now moves it (71/B02)
      }, LONG_PRESS);
    }
  });

  // the finger held long enough: its slide moves the pages, the column does not scroll
  nav.addEventListener("touchmove", (e) => {
    if (press && press.touch && press.held && e.cancelable) e.preventDefault();
  }, { passive: false });

  window.addEventListener("pointermove", (e) => {
    if (!press || e.pointerId !== press.id || press.cancelled) return;
    if (press.touch && !press.held) {
      // slid before the long press: the scroll of the column, which the browser does
      if (Math.hypot(e.clientX - press.x, e.clientY - press.y) >= DRAG_THRESHOLD) press = null;
      return;
    }
    if (!press.started) {
      if (Math.hypot(e.clientX - press.x, e.clientY - press.y) < DRAG_THRESHOLD) return;
      press.started = true;
      clearMarks();
      dragging = takePages();
      try { nav.setPointerCapture(press.id); } catch (err) { /* pointer already up */ }
    }
    e.preventDefault();
    updateDrop(e.clientX, e.clientY);
  });

  // The click that follows a drag (or a cancelled drag) is not a selection.
  window.addEventListener("click", (e) => {
    if (!swallowClick) return;
    swallowClick = false;
    e.preventDefault();
    e.stopPropagation();
  }, true);

  function finishPress(e, drop) {
    if (!press || e.pointerId !== press.id) return;
    const done = press;
    const moved = dragging;
    const before = dropBefore;
    endDrag();
    press = null;
    if (!done.started) return;
    swallowClick = true;
    setTimeout(() => { swallowClick = false; }, 0);
    if (!drop || done.cancelled || !moved || before === null) return;
    movePages(moved, before);
  }

  window.addEventListener("pointerup", (e) => finishPress(e, true));
  window.addEventListener("pointercancel", (e) => finishPress(e, false));

  // Escape during the drag cancels it; the pointer stays down until released.
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !press || !press.started || press.cancelled) return;
    e.preventDefault();
    e.stopPropagation();
    press.cancelled = true;
    endDrag();
  }, true);

  function movePages(moved, before) {
    return guarded(async () => {
      let info;
      try { info = await call("/api/pages/move", { json: { pages: moved, before, revision: shown() } }); } catch (err) { return fail(err); }
      if (!info.moved) return;
      const at = before - moved.filter((p) => p < before).length;
      Editor.state.page = at;
      Editor.state.selection = moved.map((_, i) => at + i);
      await Editor.refresh();
      Editor.notify("success", pagesText(moved.length) + " déplacée" + (moved.length > 1 ? "s" : "") +
        " en position " + (at + 1) + ".");
    });
  }

  // ---- menu of a thumbnail (right click) and the Delete key -----------------------------
  // The editor's own menu replaces the one of WebView2 on the thumbnails only. It aims
  // at the selection when the thumbnail clicked is part of it, otherwise at that page
  // alone, which it selects. Each entry calls the function of the toolbar tool.

  // Look: the .menu of the mock-up, in app.css (header .menu-h, items with an icon, key).

  const menu = document.createElement("div");
  menu.id = "thumb-menu";
  menu.className = "menu";
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", "Pages");
  menu.hidden = true;
  const menuHead = document.createElement("div");
  menuHead.className = "menu-h";
  menu.appendChild(menuHead);
  document.body.appendChild(menu);
  let menuTargets = null;   // pages aimed at by the open menu
  let menuThumb = 0;        // page whose thumbnail opened it
  let menuByMore = false;   // opened by the button « … » of that thumbnail (it gets the focus back)

  const ENTRIES = [
    { label: "Tourner à gauche", icon: "rotl", run: (t) => rotate(-90, t) },
    { label: "Tourner à droite", icon: "rotr", run: (t) => rotate(90, t) },
    { label: "Supprimer", icon: "trash", danger: true, key: "Suppr", run: (t) => removePages(t) },
    null,
    { label: "Enregistrer dans un nouveau PDF", icon: "extract", run: (t) => saveToNewPdf(t) },
    { label: "Insérer un PDF après cette page", icon: "insert", run: (t) => insertPdf(t[t.length - 1]) },
  ];
  const SVG_NS = "http://www.w3.org/2000/svg";
  function menuIcon(name) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "ic");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }
  for (const entry of ENTRIES) {
    if (!entry) { menu.appendChild(document.createElement("hr")).setAttribute("role", "separator"); continue; }
    const item = document.createElement("button");
    item.type = "button";
    item.setAttribute("role", "menuitem");
    item.tabIndex = -1;
    item.append(menuIcon(entry.icon), document.createTextNode(entry.label));
    if (entry.danger) item.classList.add("danger");
    if (entry.key) {
      // the key is shown, not read: the name of the item stays its label
      const key = document.createElement("kbd");
      key.textContent = entry.key;
      key.setAttribute("aria-hidden", "true");
      item.appendChild(key);
      item.setAttribute("aria-keyshortcuts", "Delete");
    }
    item.addEventListener("click", () => runEntry(entry));
    menu.appendChild(item);
  }
  const menuItems = () => Array.from(menu.querySelectorAll('[role="menuitem"]'));

  function closeMenu(refocus) {
    if (menu.hidden) return;
    menu.hidden = true;
    menuTargets = null;
    markMenuThumb();  // the menu hidden: no thumbnail marked, every « … » aria-expanded false
    if (refocus && menuByMore) {
      const more = nav.querySelector('.thumb[data-page="' + menuThumb + '"] .more');
      if (more) { focusMore(more); return; }
    }
    if (refocus) focusThumb(menuThumb);
  }

  function focusThumb(n) {
    const t = nav.querySelector('.thumb[data-page="' + n + '"]');
    if (t) t.focus({ preventScroll: true });
  }

  function runEntry(entry) {
    const targets = menuTargets;
    closeMenu(true);
    if (!targets || !Editor.state.doc) return;
    guarded(() => entry.run(targets));
  }

  function openMenu(thumb, x, y, byMore) {
    const n = Number(thumb.dataset.page);
    menuByMore = !!byMore;
    const sel = selection();
    if (!sel.includes(n)) thumb.click();   // the page alone, selected as a click does
    menuTargets = sel.includes(n) ? sel : [n];
    menuThumb = n;
    const numbers = menuTargets.map((p) => String(p + 1));
    menuHead.textContent = numbers.length > 1
      ? numbers.length + " pages sélectionnées\u00a0: " + numbers.slice(0, -1).join(", ") + " et " + numbers[numbers.length - 1]
      : "Page " + numbers[0];
    for (const item of menuItems()) item.disabled = busy;
    menu.hidden = false;
    // is-menu keeps the button « … » drawn while the menu is open (B.html .thumb.is-menu .more):
    // marked once the menu is shown, markMenuThumb marks nothing while it is hidden
    markMenuThumb();
    const w = menu.offsetWidth;
    const h = menu.offsetHeight;
    menu.style.left = Math.max(0, Math.min(x, window.innerWidth - w - 4)) + "px";
    menu.style.top = Math.max(0, Math.min(y, window.innerHeight - h - 4)) + "px";
    menuItems()[0].focus();
  }

  nav.addEventListener("contextmenu", (e) => {
    const thumb = e.target.closest && e.target.closest(".thumb");
    if (!thumb || !nav.contains(thumb) || !Editor.state.doc) return;
    e.preventDefault();
    if (press && press.touch && press.started) return;   // the finger that moved pages
    let x = e.clientX;
    let y = e.clientY;
    if (!x && !y) {   // menu key of the keyboard: under the thumbnail
      const r = thumb.getBoundingClientRect();
      x = r.left + 8;
      y = r.top + r.height / 2;
    }
    openMenu(thumb, x, y);
  });

  menu.addEventListener("contextmenu", (e) => e.preventDefault());

  // The button « … » of a thumbnail (B.html .thumb .more): shown on hover and on the keyboard
  // focus of its thumbnail, it opens the same menu as the right click, for the same pages, at
  // the place of the mock-up (18 px left of the right edge of the sheet, 34 px under its top).
  // The thumbnails are drawn again by the base after each change: the button is added to
  // each new one.
  function markMenuThumb() {
    for (const t of nav.querySelectorAll(".thumb")) {
      const on = !menu.hidden && Number(t.dataset.page) === menuThumb;
      t.classList.toggle("is-menu", on);
      const more = t.querySelector(".more");
      if (more) more.setAttribute("aria-expanded", on ? "true" : "false");
    }
  }

  // A hidden button takes no focus: it is shown (class kb) for as long as it holds it.
  function focusMore(more) {
    more.classList.add("kb");
    more.focus({ preventScroll: true });
  }

  function addMore(thumb) {
    if (thumb.querySelector(".more")) return;
    const n = Number(thumb.dataset.page);
    const more = document.createElement("button");
    more.type = "button";
    more.className = "more";
    more.setAttribute("aria-label", "Actions de la page " + (n + 1));
    more.title = "Actions de la page " + (n + 1);
    more.setAttribute("aria-haspopup", "menu");
    more.appendChild(Editor.icon("more"));
    // neither a selection of the thumbnail nor the start of a drag
    more.addEventListener("pointerdown", (e) => e.stopPropagation());
    more.addEventListener("click", (e) => {
      e.stopPropagation();
      // the press that started this click closed the menu this button had opened (B38):
      // the button closes its menu, as every menu button does, and does not open it again
      // (a click of the keyboard, detail 0, never comes from that press)
      if (closedByMore === more && e.detail !== 0) { closedByMore = null; return; }
      if (!Editor.state.doc) return;
      const box = thumb.querySelector(".sheet") || thumb;
      const s = box.getBoundingClientRect();
      openMenu(thumb, Math.round(s.right - 18), Math.round(s.top + 34), true);
    });
    more.addEventListener("blur", () => more.classList.remove("kb"));
    // Tab from the thumbnail goes to its button (the button is inside the thumbnail)
    thumb.addEventListener("keydown", (e) => {
      if (e.key !== "Tab" || e.shiftKey || e.target !== thumb) return;
      e.preventDefault();
      focusMore(more);
    });
    thumb.appendChild(more);
  }

  function addMoreButtons() {
    for (const t of nav.querySelectorAll(".thumb")) addMore(t);
    markMenuThumb();
  }
  new MutationObserver(addMoreButtons).observe(nav, { childList: true });
  addMoreButtons();

  menu.addEventListener("keydown", (e) => {
    const items = menuItems();
    const at = items.indexOf(document.activeElement);
    let next = null;
    if (e.key === "ArrowDown") next = (at + 1) % items.length;
    else if (e.key === "ArrowUp") next = (at - 1 + items.length) % items.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = items.length - 1;
    else if (e.key === "Escape") { closeMenu(true); }
    else if (e.key === "Tab") { closeMenu(false); }
    else if (e.key === "Enter" || e.key === " ") { if (at >= 0) items[at].click(); }
    else return;
    if (e.key !== "Tab") e.preventDefault();
    e.stopPropagation();
    if (next !== null) items[next].focus();
  });

  // A press anywhere else, a scroll of the column or a lost window closes it, changing nothing.
  // A press on the button « … » of the thumbnail whose menu is open (aria-expanded) is
  // remembered: its click then leaves the menu closed. The mark lives as long as that press
  // (B41 of step 09): a press released elsewhere gives no click, and the mark is gone once the
  // events of its release are dispatched, so a later Entrée on the button opens the menu.
  let closedByMore = null;
  window.addEventListener("pointerdown", (e) => {
    closedByMore = null;
    if (menu.hidden || menu.contains(e.target)) return;
    const more = e.target.closest && e.target.closest(".thumb .more");
    if (more && Number(more.closest(".thumb").dataset.page) === menuThumb) closedByMore = more;
    closeMenu(false);
  }, true);
  for (const type of ["pointerup", "pointercancel"]) {
    window.addEventListener(type, () => {
      if (closedByMore) setTimeout(() => { closedByMore = null; }, 0);
    }, true);
  }
  nav.addEventListener("scroll", () => closeMenu(false));
  window.addEventListener("resize", () => closeMenu(false));
  window.addEventListener("blur", () => closeMenu(false));

  // The thumbnails are drawn again after each change: the focus, when it was in the
  // column, goes back to the thumbnail of the displayed page (Delete works again).
  let focusInNav = false;
  document.addEventListener("focusin", (e) => { focusInNav = nav.contains(e.target); });
  document.addEventListener("pointerdown", (e) => {
    if (!menu.contains(e.target)) focusInNav = nav.contains(e.target);
  }, true);
  function keepFocus() {
    const lost = !document.activeElement || document.activeElement === document.body;
    if (focusInNav && lost && menu.hidden && !document.querySelector("dialog[open]")) focusThumb(Editor.state.page);
  }

  // Delete, the focus in the column of thumbnails: the selected pages, as "Supprimer".
  // Inert in a field, an editable zone or a dialog (the focus is then elsewhere).
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Delete" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
    if (document.querySelector("dialog[open]") || !menu.hidden) return;
    const t = e.target;
    if (!nav.contains(t) || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable) return;
    if (!Editor.state.doc || busy) return;
    e.preventDefault();
    if (e.repeat) return;   // a held key is one gesture: its repeats delete nothing more
    guarded(() => removePages());
  });

  // ---- conversions -------------------------------------------------------------------

  async function imagesToPdf() {
    const picked = await Editor.pickFile({ accept: ".png,.jpg,.jpeg,image/png,image/jpeg", multiple: true });
    if (!picked || !picked.length) return;
    const info = await sendSources("/api/convert/images-to-pdf", picked, { discard: false },
      async (e, options) => {
        if (e.code !== "unsaved_changes") return false;
        // A confirmation holds only for the document it was given on: one opened or
        // changed during the conversion is asked about again (e.data.changed).
        if (options.discard && !e.data.changed) return false;
        if (e.data.changed) await Editor.refresh();
        const asked = e.data.changed
          ? "Le document ouvert a changé pendant la conversion. Abandonner ses modifications non enregistrées et ouvrir le document converti\u00a0?"
          : "Le document courant a des modifications non enregistrées. Les abandonner et ouvrir l'autre document\u00a0?";
        if (!window.confirm(asked)) {
          Editor.notify("info", "Conversion annulée.");
          return "stop";
        }
        options.discard = true;
        // The state the human agreed to drop: the document the page shows now.
        options.revision = Editor.state.doc ? Editor.state.doc.revision : null;
        return true;
      });
    if (!info) return;
    Editor.state.page = 0;
    Editor.state.selection = [0];
    // another document: its column is shown from the top of its page 1 (step 12; the column
    // keeps the current page where the page shown was, here at the top)
    document.getElementById("viewer").scrollTop = 0;
    await Editor.refresh();
    Editor.notify("success", "Nouveau document de " + pagesText(info.page_count) +
      " créé à partir des images (non enregistré).");
  }

  // The question of a PDF whose copy is forbidden (02/B18), as the extract asks its own.
  const COPY_FORBIDDEN = {
    word: "Ce PDF interdit la copie de son contenu\u00a0: le document Word en contiendra le texte sans ces restrictions. Continuer\u00a0?",
    images: "Ce PDF interdit la copie de son contenu\u00a0: les images en contiendront les pages sans ces restrictions. Continuer\u00a0?",
  };

  async function pdfToImages() {
    const ok = await showDialog(imgDialog, imgDialog.querySelector("#pages-dpi"));
    if (!ok) return;
    const dpi = Number(imgDialog.querySelector("#pages-dpi").value);
    const all = imgDialog.querySelector('input[name="pages-scope"]:checked').value === "all";
    const path = await Editor.pickSavePath({ suggested: suggested("", ".png"), title: "Convertir en images PNG",
      hint: "Chaque page s'écrit dans son propre fichier\u00a0: le nom choisi reçoit _p001, _p002 et ainsi de suite (par exemple scan_p001.png)." });
    if (!path) return;
    // Never overwrite on the first try, even in the window: the names written
    // (<base>_p001.png...) are not the one the native dialog confirmed.
    const body = all ? { all: true, path, dpi } : { pages: selection(), path, dpi };
    const info = await writeApart("/api/convert/pdf-to-images", body,
      (p) => "Le fichier « " + p + " » existe déjà. Remplacer les fichiers existants\u00a0?", COPY_FORBIDDEN.images);
    if (info) Editor.notify("success", info.count + (info.count > 1 ? " fichiers PNG écrits" : " fichier PNG écrit") +
      " dans le dossier " + info.folder + ".");
  }

  const busyBox = document.createElement("span");
  busyBox.className = "pages-busy";
  busyBox.setAttribute("role", "status");
  busyBox.hidden = true;
  // 2026-12-23: the conversion says where it is and stops at once; the page stays free meanwhile
  const busyStop = document.createElement("button");
  busyStop.type = "button";
  busyStop.className = "btn sm pages-busy-stop";
  busyStop.textContent = "Arrêter la conversion";
  busyStop.hidden = true;
  busyStop.addEventListener("click", () => {
    busyStop.disabled = true;
    Editor.api("/api/partage/annuler", { json: {}, quiet: true, own: true }).catch(() => {});
  });
  let following = null;
  function followWord(on) {
    clearInterval(following);
    following = null;
    busyStop.hidden = !on;
    busyStop.disabled = false;
    if (!on) return;
    following = setInterval(async () => {
      const mine = following;
      let told = null;
      try {
        told = Editor.workTold && Editor.workTold(await Editor.api("/api/partage/avancement", { quiet: true, background: true }));
      } catch (e) { /* the conversion says what fails */ }
      if (told && following === mine) busyBox.textContent = "Conversion en Word en cours. " + told.text;
    }, 700);
  }

  // Step 53: « PDF vers Word » asks its pages first (askWordScope); pdfToWordNow() alone, without
  // pages, is the direct gesture of before (WORD_ASKS_SCOPE = false brings it back).
  const WORD_ASKS_SCOPE = true;
  let askWordScope = null;

  async function pdfToWord() {
    // step 58: « Demander quelles pages imprimer » unticked holds for « PDF vers Word » too
    if (!WORD_ASKS_SCOPE || (Editor.reglage && Editor.reglage("demander_portee") === false)) return pdfToWordNow();
    if (!askWordScope) askWordScope = scopeDialog("pages-word-dialog", "PDF vers Word", "Choisir le fichier");
    const scope = await askWordScope();
    if (!scope) return;
    return pdfToWordNow(scope.all ? undefined : scope.pages, scope.revision);
  }

  // step 65 (B17): pages chosen go with the revision they were read on (`revision`), so that a
  // document changed since refuses them (stale_revision) instead of converting other pages
  async function pdfToWordNow(pages, revision) {
    const path = await Editor.pickSavePath({ suggested: suggested("", ".docx"), title: "Convertir en Word" });
    if (!path) return;
    const working = (on) => {
      busy = on;
      busyBox.textContent = "Conversion en Word en cours…";
      busyBox.hidden = !on;
      followWord(on);
      update();
    };
    const body = { path, overwrite: Editor.native };
    if (pages) {
      body.pages = pages;
      body.revision = revision;
    }
    // B78: the question of a PDF whose copy is forbidden comes before any status of a work in
    // progress. The protection read first tells whether the engine will ask
    // (convert._ask_unprotect: copy forbidden, owner password unknown); its answer stays the
    // rule, writeApart still asks on would_remove_protection.
    let prot = null;
    try {
      prot = await call("/api/structure/protection");
    } catch (e) { /* unreadable: the engine asks */ }
    if (prot && prot.protected && !prot.owner_password_known && prot.permissions && !prot.permissions.copy) {
      if (!window.confirm(COPY_FORBIDDEN.word)) {
        Editor.notify("info", "Opération annulée.");
        return;
      }
      body.confirm_unprotect = true;
    }
    const info = await writeApart("/api/convert/pdf-to-word", body,
      (p) => "Le fichier « " + p + " » existe déjà. Le remplacer\u00a0?", COPY_FORBIDDEN.word, working);
    if (info) Editor.notify("success", "Document Word écrit\u00a0: " + info.path);
  }

  // ---- tools -----------------------------------------------------------------------

  tool("rotate-left", "Tourner à gauche", "Pages", () => rotate(-90));
  tool("rotate-right", "Tourner à droite", "Pages", () => rotate(90));
  const allLabel = document.createElement("label");
  allLabel.className = "pages-all";
  const allBox = document.createElement("input");
  allBox.type = "checkbox";
  allBox.id = "pages-rotate-all";
  // A command row of the mock-up (label.cmd): the switch in the icon box, the name in
  // bold and its sentence under it; the name of the check box is the label alone, the
  // sentence is its description.
  const allBoxWrap = document.createElement("span");
  allBoxWrap.className = "ci";
  allBoxWrap.appendChild(allBox);
  const allText = document.createElement("span");
  allText.className = "ct";
  const allName = document.createElement("b");
  allName.id = "pages-rotate-all-name";
  allName.textContent = "Tourner toutes les pages";
  const allHint = document.createElement("small");
  allHint.id = "pages-rotate-all-hint";
  allHint.textContent = "Activé, les deux boutons « Tourner » ci-dessus tournent tout le document, pas seulement les pages choisies";
  allText.append(allName, allHint);
  allBox.setAttribute("aria-labelledby", allName.id);
  allBox.setAttribute("aria-describedby", allHint.id);
  allLabel.append(allBoxWrap, allText);
  tools[1].after(allLabel);
  tool("delete-pages", "Supprimer", "Pages", removePages);
  tool("insert-pdf", "Insérer un PDF", "Pages", insertPdf);
  tool("images-to-pdf", "Images vers PDF", "Convertir", imagesToPdf, false);
  tool("pdf-to-images", "PDF vers images", "Convertir", pdfToImages);
  tool("pdf-to-word", "PDF vers Word", "Convertir", pdfToWord);
  tools[tools.length - 1].after(busyBox, busyStop);

  // step 58: « Imprimer une plage » in « Pages », made the first time « Demander quelles pages
  // imprimer » is unticked in « Options » and shown only while it is (the button and Ctrl+P then
  // print everything at once)
  let rangeTool = null;
  function showRangeTool() {
    const on = !!(Editor.reglage && Editor.reglage("demander_portee") === false && Editor.printRange);
    if (on && !rangeTool) {
      rangeTool = Editor.registerTool({ id: "print-range", label: "Imprimer une plage", group: "Pages",
        section: "Document", icon: "print", hint: "Choisir les pages à imprimer",
        onClick: () => Editor.printRange() });
      tools.push(rangeTool);
      needDoc.push(rangeTool);
      update();
    }
    if (rangeTool) rangeTool.hidden = !on;
  }
  window.addEventListener("editor-reglages", showRangeTool);

  Editor.on("change", () => { markThumbs(); update(); keepFocus(); });
  markThumbs();
  update();
})();
