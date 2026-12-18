/*
 * exporter.js: step 62, « Exporter » in the task « Convertir ».
 *
 * The gesture of « PDF vers Word » (pages.js): the scope first, by Editor.pageScope.dialog (not
 * asked when « Demander quelles pages imprimer » is unticked in « Options »), then the format
 * (Texte, Markdown, HTML), then the name by Editor.pickSavePath (the native dialog asks before
 * replacing a file; in a browser the server refuses with file_exists and the page asks). A PDF whose
 * copy is forbidden asks first, as « PDF vers Word ». The export runs on the server in a thread
 * (POST /api/exporter/start), followed every POLL_MS (GET /api/exporter/progress) in a window
 * with its progress and « Annuler » (POST /api/exporter/cancel: no file written). The page, the
 * zoom and the selection never move.
 */
(function () {
  "use strict";

  const POLL_MS = 200;
  const SHOW_AFTER_MS = 300;  // a short export ends before its window would flash
  const FORMATS = [
    { key: "txt", ext: ".txt", label: "Texte (.txt)", hint: "Le texte seul, dans l'ordre de lecture, page par page." },
    { key: "md", ext: ".md", label: "Markdown (.md)", hint: "Titres, gras, listes et tableaux\u00a0; les images dans un dossier voisin." },
    { key: "html", ext: ".html", label: "HTML (.html)", hint: "Une seule page lisible dans un navigateur, images comprises." },
  ];
  const COPY_FORBIDDEN = "Ce PDF interdit la copie de son contenu\u00a0: le fichier exporté en contiendra le texte sans ces restrictions. Continuer\u00a0?";
  const MESSAGES = {
    bad_pages: "Les pages demandées n'existent pas dans le document.",
    bad_request: "Cette action n'a pas abouti. Réessayez.",
    bad_path: "Indiquez un nom de fichier.",
    wrong_extension: (d) => "Le nom du fichier doit se terminer par " + (d.extension || "") + ".",
    is_directory: "Ce chemin désigne un dossier\u00a0: indiquez un nom de fichier.",
    folder_not_found: "Le dossier de destination n'existe pas.",
    is_current_document: "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
    write_failed: "Le fichier n'a pas pu être écrit. Les fichiers existants sont intacts.",
    bad_name: "Ce nom de fichier est refusé par Windows\u00a0: retirez les caractères < >\u00a0: \" |\u00a0? * et gardez-le sous 255 caractères.",
    export_bad_format: "Choisissez le format Texte, Markdown ou HTML.",
    export_busy: "Une exportation est déjà en cours\u00a0: attendez sa fin.",
    export_failed: "L'exportation n'a pas abouti. Aucun fichier n'a été écrit.",
    export_images_taken: (d) => "Le dossier des images « " + (d.folder || "") + " » existe déjà et contient d'autres fichiers\u00a0: choisissez un autre nom.",
  };

  function messageOf(e) {
    const m = MESSAGES[e && e.code];
    if (typeof m === "function") return m((e && e.data) || {});
    return m || Editor.messageFor(e);
  }

  function plural(n, one, many) {
    return n + " " + (n > 1 ? many : one);
  }

  // ---- dialogs (the window of the socle, as pages.js makes it) ------------------------------

  function makeDialog(id, title, inner, okText) {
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
    dialog.querySelector('button[value="ok"]').textContent = okText;
    const cross = dialog.querySelector(".dlg-close");
    cross.appendChild(Editor.icon("x"));
    cross.addEventListener("click", () => dialog.close("cancel"));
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

  const formatDialog = makeDialog("export-format-dialog", "Exporter\u00a0: format",
    '<fieldset class="fr"><legend class="lb">Format du fichier</legend><div class="choices">' +
    FORMATS.map((f) => '<label><input type="radio" name="export-format" value="' + f.key + '"' +
      (f.key === "txt" ? " checked" : "") + "> " + f.label + "</label>").join("") +
    '</div></fieldset><p id="export-format-hint" class="hint"></p>', "Choisir le fichier");
  const hint = formatDialog.querySelector("#export-format-hint");
  function chosenFormat() {
    const key = formatDialog.querySelector('input[name="export-format"]:checked').value;
    return FORMATS.find((f) => f.key === key);
  }
  formatDialog.addEventListener("change", () => { hint.textContent = chosenFormat().hint; });

  async function askFormat() {
    hint.textContent = chosenFormat().hint;
    const ok = await showDialog(formatDialog, formatDialog.querySelector('button[value="ok"]'));
    return ok ? chosenFormat() : null;
  }

  const progressDialog = makeDialog("export-progress-dialog", "Exportation en cours",
    '<p id="export-progress-text" role="status"></p><progress id="export-progress-bar" max="1" value="0" style="width:100%"></progress>',
    "Annuler");
  const progressText = progressDialog.querySelector("#export-progress-text");
  const progressBar = progressDialog.querySelector("#export-progress-bar");
  // the window has a single command: « Annuler » (its main button), Échap and the cross cancel too
  progressDialog.querySelector('button[value="cancel"]').hidden = true;
  progressDialog.querySelector(".dlg-close").hidden = true;
  const cancelButton = progressDialog.querySelector('button[value="ok"]');
  cancelButton.classList.remove("primary");
  let stopping = false;
  function askStop() {
    if (stopping) return;
    stopping = true;
    cancelButton.disabled = true;
    progressText.textContent = "Arrêt de l'exportation…";
    Editor.api("/api/exporter/cancel", { json: {}, quiet: true }).catch(() => {});
  }
  progressDialog.querySelector("form").addEventListener("submit", (e) => { e.preventDefault(); askStop(); });
  progressDialog.addEventListener("cancel", (e) => { e.preventDefault(); askStop(); });

  function showProgress(p) {
    progressBar.max = Math.max(1, p.total || 1);
    progressBar.value = p.done || 0;
    if (!stopping) {
      progressText.textContent = "Page " + Math.min((p.done || 0) + 1, p.total || 1) + " sur " + (p.total || 1) + "…";
    }
  }

  // ---- the gesture --------------------------------------------------------------------------

  let busy = false;
  let askScope = null;

  function suggested(ext) {
    const doc = Editor.state.doc;
    return (doc.path || doc.name || "document").replace(/\.pdf$/i, "") + ext;
  }

  async function scope() {
    // step 58: « Demander quelles pages imprimer » unticked holds here too, as for « PDF vers Word »
    if (Editor.reglage && Editor.reglage("demander_portee") === false) return { all: true };
    if (!askScope) askScope = Editor.pageScope.dialog("export-scope-dialog", "Exporter", "Continuer");
    return askScope();
  }

  async function start(body) {
    for (;;) {
      try {
        return await Editor.api("/api/exporter/start", { json: body, quiet: true });
      } catch (e) {
        if (e.code === "file_exists" && !body.overwrite) {
          if (!window.confirm("Le fichier « " + ((e.data && e.data.path) || body.path) + " » existe déjà. Le remplacer\u00a0?")) {
            Editor.notify("info", "Opération annulée.");
            return null;
          }
          body.overwrite = true;
          continue;
        }
        if (e.code === "would_remove_protection" && !body.confirm_unprotect) {
          if (!window.confirm(COPY_FORBIDDEN)) {
            Editor.notify("info", "Opération annulée.");
            return null;
          }
          body.confirm_unprotect = true;
          continue;
        }
        Editor.notify("error", messageOf(e));
        return null;
      }
    }
  }

  async function follow() {
    stopping = false;
    cancelButton.disabled = false;
    const timer = setTimeout(() => { if (!progressDialog.open) progressDialog.showModal(); cancelButton.focus(); }, SHOW_AFTER_MS);
    let last = null;
    let errors = 0;
    try {
      for (;;) {
        await new Promise((r) => setTimeout(r, POLL_MS));
        try {
          last = await Editor.api("/api/exporter/progress", { quiet: true });
          errors = 0;
        } catch (e) {
          if (++errors < 20) continue;
          Editor.api("/api/exporter/cancel", { json: {}, quiet: true }).catch(() => {});
          return { state: "lost" };
        }
        if (last.state !== "running") return last;
        showProgress(last);
      }
    } finally {
      clearTimeout(timer);
      if (progressDialog.open) progressDialog.close("done");
    }
  }

  function success(result) {
    let text = "Fichier exporté\u00a0: " + result.path + ".";
    if (result.images) {
      text += " " + plural(result.images, "image écrite", "images écrites") + " dans le dossier " + result.images_folder + ".";
    }
    const empty = result.empty_pages || [];
    if (empty.length) {
      text += " " + plural(empty.length, "page sans texte (page scannée)", "pages sans texte (pages scannées)") +
        "\u00a0: « Reconnaissance Textuelle du document (OCR) » les rend lisibles avant un nouvel export.";
    }
    Editor.notify(empty.length ? "warning" : "success", text);
  }

  async function exportDocument() {
    if (busy || !Editor.state.doc) return;
    // a « Texte » case with an input in progress is asked first, as for « PDF vers Word » (step 20)
    if (Editor.inputPending && Editor.inputPending() && !(await Editor.mayDropInput())) return;
    const pages = await scope();
    if (!pages) return;
    const format = await askFormat();
    if (!format) return;
    const path = await Editor.pickSavePath({ suggested: suggested(format.ext), title: "Exporter en " + format.label });
    if (!path) return;
    const body = { path, format: format.key, overwrite: Editor.native };
    if (!pages.all) body.pages = pages.pages;
    // the question of a PDF whose copy is forbidden comes before any work starts (as 02/B78)
    let prot = null;
    try {
      prot = await Editor.api("/api/structure/protection", { quiet: true });
    } catch (e) { /* unreadable: the engine asks */ }
    if (prot && prot.protected && !prot.owner_password_known && prot.permissions && !prot.permissions.copy) {
      if (!window.confirm(COPY_FORBIDDEN)) {
        Editor.notify("info", "Opération annulée.");
        return;
      }
      body.confirm_unprotect = true;
    }
    busy = true;
    update();
    try {
      const started = await start(body);
      if (!started) return;
      const end = await follow();
      if (end.state === "done") success(end.result);
      else if (end.state === "cancelled") Editor.notify("info", "Exportation annulée\u00a0: aucun fichier écrit.");
      else if (end.state === "lost") Editor.notify("error", "Le suivi de l'exportation a été perdu\u00a0: elle a été arrêtée. Relancez-la.");
      else Editor.notify("error", messageOf({ code: end.error && end.error.error, data: end.error || {} }));
    } finally {
      busy = false;
      update();
    }
  }

  const button = Editor.registerTool({
    id: "export", label: "Exporter", group: "Convertir", section: "Exporter ce PDF", icon: "convert",
    hint: "En texte, Markdown ou HTML", onClick: () => { exportDocument().catch((e) => Editor.notify("error", messageOf(e))); },
  });

  function update() {
    button.disabled = busy || !Editor.state.doc;
  }

  Editor.on("change", update);
  update();
})();
