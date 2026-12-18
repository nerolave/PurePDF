/*
 * formjson.js: step 63, « Données du formulaire » in the task « Convertir », after « Exporter ».
 *
 * A small window with two choices, « Exporter en JSON » and « Importer un JSON », plus
 * « Annuler » (Échap closes it, nothing done). The export writes the values of the fields shown
 * (a field being typed is written first) by the save dialog of Windows, name proposed
 * <name>_donnees.json (POST /api/formjson/export). The import reads a .json chosen by the open
 * dialog (POST /api/formjson/import-path in the window, /import-file in a browser) and fills the
 * form in one step of the history: one Ctrl+Z undoes it. The message counts the fields filled
 * and names the fields skipped with their reason. A PDF without any field says so before any
 * dialog of files; a PDF whose protection forbids to fill its form refuses the import.
 */
(function () {
  "use strict";

  const PROTECTED = "La protection de ce PDF interdit de modifier son formulaire. Retirez-la dans « Protection » avec le mot de passe des droits, puis recommencez.";
  const NO_FORM = "Ce PDF ne contient aucun champ de formulaire\u00a0: il n'y a aucune donnée à exporter ni à importer.";
  const MESSAGES = {
    formjson_no_form: NO_FORM,
    formjson_protected: PROTECTED,
    formjson_not_json: "Ce fichier n'est pas un fichier JSON lisible. Le formulaire n'a pas changé.",
    formjson_no_fields: "Ce fichier JSON ne contient pas de liste « champs ». Le formulaire n'a pas changé.",
    formjson_too_big: "Ce fichier dépasse 5 Mo\u00a0: il n'est pas lu. Le formulaire n'a pas changé.",
    file_not_found: "Ce fichier est introuvable.",
    file_unreadable: "Ce fichier n'a pas pu être lu.",
    bad_request: "Cette action n'a pas abouti. Réessayez.",
    bad_path: "Indiquez un nom de fichier.",
    wrong_extension: "Le nom du fichier doit se terminer par .json.",
    is_directory: "Ce chemin désigne un dossier\u00a0: indiquez un nom de fichier.",
    folder_not_found: "Le dossier de destination n'existe pas.",
    is_current_document: "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
    write_failed: "Le fichier n'a pas pu être écrit. Les fichiers existants sont intacts.",
    bad_name: "Ce nom de fichier est refusé par Windows\u00a0: retirez les caractères < >\u00a0: \" |\u00a0? * et gardez-le sous 255 caractères.",
  };

  function messageOf(e) {
    return MESSAGES[e && e.code] || Editor.messageFor(e);
  }

  function plural(n, one, many) {
    return n + " " + (n > 1 ? many : one);
  }

  // ---- the window of two choices (the window of the socle, as exporter.js makes it) ----------

  const dialog = document.createElement("dialog");
  dialog.id = "formjson-dialog";
  dialog.className = "dlg";
  dialog.setAttribute("aria-labelledby", "formjson-dialog-title");
  dialog.innerHTML = '<form method="dialog"><div class="dlg-h"><h2 id="formjson-dialog-title">Données du formulaire</h2>' +
    '<button type="button" class="tb icon dlg-close" aria-label="Fermer" title="Fermer"></button></div>' +
    '<div class="dlg-c"><p class="hint">Les valeurs des champs, dans un fichier JSON.</p></div>' +
    '<div class="actions dlg-f"><span class="grow"></span>' +
    '<button type="submit" class="btn lg primary" value="export">Exporter en JSON</button>' +
    '<button type="submit" class="btn lg" value="import">Importer un JSON</button>' +
    '<button type="submit" class="btn lg ghost" value="cancel" formnovalidate>Annuler</button></div></form>';
  const cross = dialog.querySelector(".dlg-close");
  cross.appendChild(Editor.icon("x"));
  cross.addEventListener("click", () => dialog.close("cancel"));
  document.body.appendChild(dialog);

  function askChoice() {
    return new Promise((resolve) => {
      dialog.addEventListener("close", function done() {
        dialog.removeEventListener("close", done);
        resolve(dialog.returnValue === "export" || dialog.returnValue === "import" ? dialog.returnValue : null);
      });
      dialog.returnValue = "";
      dialog.showModal();
      dialog.querySelector('button[value="export"]').focus();
    });
  }

  // ---- the gestures ---------------------------------------------------------------------------

  let busy = false;

  function suggested() {
    const doc = Editor.state.doc;
    return (doc.path || doc.name || "document").replace(/\.pdf$/i, "") + "_donnees.json";
  }

  async function exportData() {
    const path = await Editor.pickSavePath({ suggested: suggested(), title: "Exporter les données du formulaire" });
    if (!path) return;
    const body = { path, overwrite: Editor.native };
    for (;;) {
      try {
        const out = await Editor.api("/api/formjson/export", { json: body, quiet: true });
        Editor.notify("success", "Données du formulaire exportées\u00a0: " + plural(out.fields, "champ", "champs") +
          " dans " + out.path + ".");
        return;
      } catch (e) {
        if (e.code === "file_exists" && !body.overwrite) {
          if (!window.confirm("Le fichier « " + ((e.data && e.data.path) || path) + " » existe déjà. Le remplacer\u00a0?")) {
            Editor.notify("info", "Opération annulée.");
            return;
          }
          body.overwrite = true;
          continue;
        }
        throw e;
      }
    }
  }

  function importMessage(out) {
    const skipped = out.skipped || [];
    let text = "Formulaire rempli depuis le fichier\u00a0: " + plural(out.filled, "champ rempli", "champs remplis") + ".";
    if (skipped.length) {
      text += " " + plural(skipped.length, "champ sauté", "champs sautés") + "\u00a0: " +
        skipped.map((s) => "« " + (s.nom || "sans nom") + " » (" + s.raison + ")").join("\u00a0; ") + ".";
    }
    if (out.filled) text += " Ctrl+Z annule l'import.";
    Editor.notify(skipped.length ? "warning" : "success", text);
  }

  async function importData() {
    const picked = await Editor.pickFile({ accept: ".json,application/json" });
    if (!picked) return;
    let out;
    if (typeof picked === "string") {
      out = await Editor.api("/api/formjson/import-path", { json: { path: picked }, quiet: true });
    } else {
      const form = new FormData();
      form.append("file", picked, picked.name);
      out = await Editor.api("/api/formjson/import-file", { form, quiet: true });
    }
    await Editor.refresh();
    importMessage(out);
  }

  async function run() {
    if (busy || !Editor.state.doc) return;
    // a field being typed is written first: the export carries the values shown
    if (Editor.mayApplyTexts && !(await Editor.mayApplyTexts())) return;
    const choice = await askChoice();
    if (!choice) return;
    busy = true;
    update();
    try {
      const summary = await Editor.api("/api/formjson/summary", { quiet: true });
      if (!summary.fields) {
        Editor.notify("info", NO_FORM);
        return;
      }
      if (choice === "import" && summary.protected) {
        Editor.notify("error", PROTECTED);
        return;
      }
      if (choice === "export") await exportData();
      else await importData();
    } catch (e) {
      if (e && e.code === "input_kept") return;
      Editor.notify(e && e.code === "formjson_no_form" ? "info" : "error", messageOf(e));
    } finally {
      busy = false;
      update();
    }
  }

  const button = Editor.registerTool({
    id: "formjson", label: "Données du formulaire", group: "Convertir", section: "Exporter ce PDF", icon: "convert",
    hint: "Les valeurs des champs en JSON, ou un JSON vers les champs",
    onClick: () => { run().catch((e) => Editor.notify("error", messageOf(e))); },
  });

  function update() {
    button.disabled = busy || !Editor.state.doc;
  }

  Editor.on("change", update);
  update();
})();
