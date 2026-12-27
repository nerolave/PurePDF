/*
 * scanedit.js: step 35, a scan made editable by the text tools.
 *
 * The scanned pages are looked for (GET /api/scanedit/analysis) once per revision of the document,
 * and only once the panel « Corriger » is shown or a text tool is used on a page (known()): a PDF
 * only read, searched or selected costs nothing of it. The server reads the page shown first, then
 * the others one by one in the background; the page can be worked on meanwhile. While the panel
 * « Corriger » is shown, a thin strip at the top of the page area (#scanedit-analysis) says the
 * share done and the time left; it is hidden in the other tasks, where the search goes on.
 * When there are scanned pages, the head of the panel « Corriger »
 * (Editor.panelLead("corriger")) says « Ce PDF contient N pages scannées. » with the button
 * « Rendre le texte modifiable »; a PDF of a program shows nothing more.
 *
 * « Rendre le texte modifiable » asks, in a window, for the displayed page or every scanned
 * page, then starts the conversion (POST /api/scanedit/start) and follows it every
 * POLL_MS (GET /api/scanedit/progress): page k of N in the head of the panel, with
 * « Arrêter » (POST /api/scanedit/cancel: nothing of it reaches the document). The editor is
 * not frozen meanwhile (the server converts a copy, off the lock): the page scrolls and zooms;
 * a gesture that would change the document is held with a message (Editor.watchCalls), and
 * opening another document stops the conversion first. At the end, one message says how
 * many words became text and how many stayed in the image (« Corriger le scan » for those).
 *
 * As long as the conversion is the last change, the panel « Corriger » holds the card
 * #scanedit-after: « Annuler la conversion » gives the scan back, « Essayer une IA locale… » asks for
 * one of the two readers of step 99 (Editor.ia), then undoes the conversion and does it again, the
 * page read by that one. The first window offers the same readers.
 *
 * window.EditorScanEdit, for the text tools (richtext.js, textedit.js):
 *   isScan(page)          true when that page is a scanned page (as last read);
 *   known(page)           a promise of the scanned pages found so far, ``page`` read for sure;
 *                         without a page, every page read;
 *   propose(point, again) the question of point 2 of the recipe: « Cette page est un scan.
 *                         Rendre son texte modifiable ? », with « Corriger le scan » for one
 *                         word. Converted, again(point) is called (the tool opens at the same
 *                         place); « Corriger le scan » hands the point to window.EditorOcr.
 * The style of this step lives in the <style> element of this script (recipe, point 12).
 */
(function () {
  "use strict";

  const POLL_MS = 250;
  const STEP = "Rendre le texte modifiable";  // the conversion in the history (scanedit.LABEL)
  const LOST_AFTER = 20;  // progress answers in error in a row (5 s) that end the following
  const MESSAGES = {
    scanedit_bad_request: "La conversion n'a pas pu démarrer. Réessayez.",
    scanedit_busy: "Une conversion est déjà en cours\u00a0: attendez sa fin.",
    scanedit_not_scan: "Cette page n'est pas un scan\u00a0: ses outils de texte la modifient déjà.",
    scanedit_no_scan: "Ce PDF ne contient aucune page scannée.",
    scanedit_pending_redaction: "Une page à convertir porte une zone à masquer non appliquée\u00a0: appliquez-la ou retirez-la d'abord.",
    scanedit_failed: "La conversion n'a pas abouti\u00a0: le document n'a pas changé.",
    ia_not_installed: "Cette lecture par IA n'est pas installée. Installez-la, puis réessayez.",
    ia_damaged: "Des fichiers de cette lecture par IA sont abîmés. Désinstallez-la dans les options, puis installez-la de nouveau.",
    ia_busy: "Une autre lecture par IA est en cours. Réessayez dans un instant.",
    ia_unavailable: "La lecture par IA n'est pas disponible sur ce PC.",
    ia_engine_stopped: "La lecture par IA s'est arrêtée avant la fin\u00a0: le document n'a pas changé. Réessayez.",
    ia_engine_frozen: "La lecture par IA n'avançait plus\u00a0: elle a été arrêtée, le document n'a pas changé. Réessayez.",
    ia_engine_refused: "La lecture par IA n'a pas pu démarrer sur ce PC. Essayez l'autre lecture.",
  };
  const CODES = Object.keys(MESSAGES).concat(["ocr_unavailable"]);

  const style = document.createElement("style");
  style.textContent = `
    #scanedit-lead, #scanedit-after { margin: 0 0 10px; padding: 10px 12px; border-radius: var(--r-lg, 10px);
      background: var(--chrome-2); box-shadow: inset 0 0 0 1px var(--line); display: grid; gap: 8px; }
    #scanedit-lead[hidden], #scanedit-after[hidden] { display: none; }
    #scanedit-lead p, #scanedit-after p { margin: 0; }
    #scanedit-after .e35-row { display: flex; gap: 8px; flex-wrap: wrap; }
    #scanedit-lead .e35-what, #scanedit-after .e35-what { color: var(--muted); font-size: 12px; }
    #scanedit-lead .e35-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    #scanedit-lead progress { flex: 1; min-width: 120px; height: 8px; accent-color: var(--accent); }
    #scanedit-analysis { position: absolute; inset: 0 0 auto; z-index: 4; height: 26px; display: flex;
      align-items: center; justify-content: center; padding: 0 12px; pointer-events: none;
      font-size: 12px; color: var(--text); background: linear-gradient(90deg,
        var(--accent-soft) var(--e35-share, 0%), transparent var(--e35-share, 0%)) var(--chrome-2);
      box-shadow: inset 0 -1px 0 var(--line); }
    #scanedit-analysis[hidden] { display: none; }
    #scanedit-analysis span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    #stage.e35-analysing .ctx { margin-top: 26px; }
    .e35-choices { display: grid; gap: 10px; margin: 4px 0 0; }
    .e35-choice { display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; align-items: start;
      padding: 10px 12px; border-radius: var(--r-lg, 10px); box-shadow: inset 0 0 0 1px var(--line-strong); }
    dialog .e35-choice { margin: 0; }
    .e35-choice input { margin-top: 2px; }
    .e35-choice b { font-weight: 600; }
    .e35-choice span { grid-column: 2; color: var(--muted); font-size: 12.5px; }
    .e35-choices[hidden], .e35-choice[hidden], .e35-group[hidden] { display: none; }
    dialog p.e35-group { margin: 14px 0 0; font-weight: 600; }
    .e35-reader { display: grid; gap: 4px; }
    .e35-reader .ia-mode { min-height: 0; padding: 0 12px 4px 36px; }
    .e35-reader .ia-mode[hidden], .e35-reader .ia-mode .e59-left { display: none; }
    #scanedit-dialog .btn:disabled, #scanedit-dialog .btn:disabled:hover { opacity: .5; cursor: default; }
    .e35-ways { display: grid; gap: 10px; }
    .e35-way { display: grid; gap: 3px; justify-items: start; }
    .e35-way p { margin: 0; color: var(--muted); font-size: 12.5px; }
  `;
  document.head.appendChild(style);

  const NONE = { revision: null, pages: [], read: [], done: 0, total: 0 };
  const STRIP_AFTER = 300;  // ms of search before the strip shows: a short one shows nothing
  const STRIP_LEAST = 800;  // ms the strip stays once shown, never a flash
  let scans = NONE;       // the last answer about the current revision
  let sure = new Set();   // the pages asked for and read in that revision
  let following = null;   // the search followed: {revision, began, from, promise}
  let job = null;         // the conversion followed: {pages, done, total, page}
  let stopping = false;

  function plural(n, one, many) { return n + " " + (n > 1 ? many : one); }

  function messageOf(e) {
    if (e && e.code === "ocr_unavailable") {
      return "La reconnaissance du texte n'est pas disponible\u00a0: il manque les fichiers de langue. " +
        "« Rendre le texte modifiable » en a besoin pour lire une page qui n'a pas encore été reconnue.";
    }
    return (e && MESSAGES[e.code]) || Editor.messageFor(e);
  }

  // ---- the scanned pages ----------------------------------------------------------

  function known(page) {
    const doc = Editor.state.doc;
    if (!doc) { scans = NONE; return Promise.resolve(scans); }
    if (complete() || (page != null && scans.revision === doc.revision && sure.has(page))) return Promise.resolve(scans);
    const all = follow();
    return page == null ? all : read(page).then(() => scans, () => scans);
  }

  function complete() {
    const doc = Editor.state.doc;
    return !!doc && scans.revision === doc.revision && scans.done >= scans.total;
  }

  async function read(page) {
    const found = await Editor.api("/api/scanedit/analysis?page=" + page, { quiet: true });
    const doc = Editor.state.doc;
    if (!doc || doc.revision !== found.revision) return;
    if (scans.revision !== found.revision) { sure = new Set(); scans = NONE; }
    sure.add(page);
    if (found.done >= scans.done) scans = found;  // two answers may come in the other order
    update();
  }

  // Asks how far the search is until its end, whatever the task shown; a new revision of the
  // document ends it (sync starts the next one when « Corriger » is shown).
  function follow() {
    const revision = Editor.state.doc.revision;
    if (following && following.revision === revision) return following.promise;
    const mine = { revision, began: performance.now(), from: null, promise: null };
    const current = () => Editor.state.doc && Editor.state.doc.revision === revision;
    following = mine;
    mine.promise = (async () => {
      try {
        while (current()) {
          await read(Editor.state.page);
          if (mine.from === null) mine.from = scans.done;
          if (complete()) break;
          await sleep(POLL_MS);
        }
      } catch (e) { /* asked again at the next change, task or click */ }
      if (following === mine) following = null;
      update();
      return scans;
    })();
    return mine.promise;
  }

  function isScan(page) {
    const doc = Editor.state.doc;
    return !!doc && scans.revision === doc.revision && scans.pages.includes(page);
  }

  // ---- the strip of the search ---------------------------------------------------------

  const frame = document.getElementById("app-frame");
  const stage = document.getElementById("stage");
  const strip = document.createElement("div");
  strip.id = "scanedit-analysis";
  strip.setAttribute("role", "progressbar");
  strip.setAttribute("aria-label", "Préparation du document pour l'édition");
  strip.setAttribute("aria-valuemin", "0");
  strip.setAttribute("aria-valuemax", "100");
  strip.hidden = true;
  const stripText = document.createElement("span");
  strip.appendChild(stripText);
  stage.prepend(strip);
  let stripSince = 0;
  let stripTimer = null;

  function editing() { return Editor.currentTask() === "corriger" && frame.dataset.volet !== "ferme"; }

  function drawStrip() {
    clearTimeout(stripTimer);
    stripTimer = null;
    const now = performance.now();
    const again = (ms) => { stripTimer = setTimeout(drawStrip, ms + 5); };
    let show = false;
    if (editing() && Editor.state.doc) {
      if (following) {
        const wait = following.began + STRIP_AFTER - now;
        show = !strip.hidden || wait <= 0;
        if (!show) again(wait);
      } else if (!strip.hidden && complete() && now - stripSince < STRIP_LEAST) {
        show = true;
        again(STRIP_LEAST - (now - stripSince));
      }
    }
    if (show && strip.hidden) stripSince = now;
    strip.hidden = !show;
    stage.classList.toggle("e35-analysing", show);
    if (!show) return;
    const told = scans.revision === Editor.state.doc.revision && scans.total > 0;
    const share = told ? Math.floor(100 * scans.done / scans.total) : 0;
    strip.setAttribute("aria-valuenow", String(share));
    strip.style.setProperty("--e35-share", share + "%");
    let text = "Préparation du document pour l'édition\u00a0: " + share + "\u00a0%";
    if (told) {
      text += ", " + scans.done + " " + (scans.done > 1 ? "pages" : "page") + " sur " + scans.total;
      const since = following && following.from !== null ? scans.done - following.from : 0;
      if (since > 0 && scans.done < scans.total) {
        const left = (now - following.began) / since * (scans.total - scans.done) / 1000;
        text += left >= 90 ? ", encore " + Math.round(left / 60) + " min environ"
          : ", encore " + Math.max(1, Math.round(left)) + " s environ";
      }
    }
    stripText.textContent = text + ".";
  }

  // ---- the head of the panel « Corriger » ------------------------------------------------

  const lead = document.createElement("section");
  lead.id = "scanedit-lead";
  lead.setAttribute("aria-label", "Pages scannées");
  lead.hidden = true;
  const count = document.createElement("p");
  count.id = "scanedit-count";
  const what = document.createElement("p");
  what.className = "e35-what";
  const row = document.createElement("div");
  row.className = "e35-row";
  const convertButton = document.createElement("button");
  convertButton.type = "button";
  convertButton.id = "scanedit-convert";
  convertButton.className = "btn primary";
  convertButton.textContent = "Rendre le texte modifiable";
  convertButton.addEventListener("click", () => chooseAndConvert());
  const status = document.createElement("p");
  status.id = "scanedit-status";
  status.setAttribute("role", "status");
  status.hidden = true;
  const bar = document.createElement("progress");
  bar.id = "scanedit-progress";
  bar.hidden = true;
  const stopButton = document.createElement("button");
  stopButton.type = "button";
  stopButton.id = "scanedit-stop";
  stopButton.className = "btn";
  stopButton.textContent = "Arrêter";
  stopButton.hidden = true;
  stopButton.addEventListener("click", () => stop());
  row.append(convertButton, bar, stopButton);
  lead.append(count, what, status, row);

  // ---- the card of a conversion just done, there until the document changes again ------------

  const after = document.createElement("section");
  after.id = "scanedit-after";
  after.setAttribute("aria-label", "Conversion terminée");
  after.hidden = true;
  after.innerHTML = '<p id="scanedit-after-text"></p><p class="e35-what">Pour changer un mot, prenez ' +
    '« Corriger le texte ».</p><div class="e35-row"><button type="button" class="btn" id="scanedit-undo">Annuler la conversion' +
    '</button><button type="button" class="btn" id="scanedit-ia">Essayer une IA locale…</button></div>';
  const undoButton = after.querySelector("#scanedit-undo");
  const iaButton = after.querySelector("#scanedit-ia");
  undoButton.addEventListener("click", async () => {
    if (!(await undoLast())) return;
    Editor.notify("info", "Conversion annulée\u00a0: le scan est revenu comme avant." +
      (readers() ? " « Rendre le texte modifiable » propose aussi deux lectures par IA." : ""));
    Editor.focusViewer();
  });
  iaButton.addEventListener("click", () => chooseReader());
  let last = null;  // the conversion just done: {revision, name, scope, page, reader}

  function isLast() {
    const doc = Editor.state.doc;
    return !!last && !!doc && doc.revision === last.revision && doc.name === last.name && doc.undo_label === STEP;
  }

  function drawAfter() {
    if (last && !job && !isLast()) last = null;
    after.hidden = !last || !!job;
    if (after.hidden) return;
    const now = readers();
    iaButton.hidden = !now;
    after.querySelector("#scanedit-after-text").textContent = "Texte rendu modifiable" +
      (last.reader ? " par « " + READERS[last.reader].name + " »" : "") + ". Si la conversion ne vous convient pas, " +
      (!now ? "annulez-la." : last.reader ? "annulez-la, ou essayez l'autre IA locale."
        : "annulez-la, ou essayez l'une des deux IA locales.");
  }

  // The conversion undone, true once the scan is back; a text being typed is asked about first.
  async function undoLast() {
    if (job || !isLast() || !(await Editor.mayDropInput()) || !isLast()) return false;
    try { await Editor.api("/api/document/undo", { json: {} }); } catch (e) { return false; }
    last = null;
    await Editor.refresh();
    return true;
  }

  // At the head of the list of « Corriger », above its sections: the task has no main panel, so
  // Editor.panelLead("corriger") would hold it out of the page; the list is the holder of the
  // commands of the task (data-task="corriger"), found once every module is in.
  function placeLead() {
    const any = document.getElementById("tool-ocr-fix") || document.getElementById("tool-textedit");
    const holder = any && any.closest('[data-task="corriger"]');
    if (holder && lead.parentElement !== holder) holder.prepend(lead, after);
    else if (!holder && !lead.parentElement) Editor.panelLead("corriger").append(lead, after);
  }
  placeLead();
  Promise.resolve(Editor.ready).then(placeLead);

  // A recognised page can be searched and copied, and stays an image: said, since the button that
  // converts it stays too (2026-12-27).
  function describe(n, read) {
    const one = n === 1;
    if (!read) {
      return (one ? "Son" : "Leur") + " texte n'est qu'une image\u00a0: les outils de texte le modifient une fois rendu modifiable.";
    }
    if (read < n) {
      return "Une partie est déjà reconnue, pour rechercher et copier son texte, mais toutes restent des images\u00a0: " +
        "rendez leur texte modifiable pour le corriger.";
    }
    return (one ? "Son" : "Leur") + " texte est reconnu, pour le rechercher et le copier, mais " +
      (one ? "la page reste une image" : "les pages restent des images") + "\u00a0: rendez-le modifiable pour le corriger.";
  }

  function update() {
    const doc = Editor.state.doc;
    const n = doc && scans.revision === doc.revision ? scans.pages.length : 0;
    lead.hidden = !(n || job);
    count.textContent = !n ? "" : complete()
      ? "Ce PDF contient " + plural(n, "page scannée", "pages scannées") + "."
      : plural(n, "page scannée trouvée", "pages scannées trouvées") + " pour l'instant.";
    count.hidden = !n;
    what.hidden = !n || !!job;
    if (n) what.textContent = describe(n, scans.read.length);
    convertButton.hidden = !!job;
    convertButton.disabled = !n;
    bar.hidden = stopButton.hidden = status.hidden = !job;
    stopButton.disabled = stopping;
    if (job) {
      bar.max = Math.max(job.total, 1);
      bar.value = job.done + (job.share || 0);
      status.textContent = stopping ? "Arrêt de la conversion…" :
        "Conversion de la page " + ((job.page == null ? 0 : job.page) + 1) + " (" +
        Math.min(job.done + 1, job.total) + " sur " + job.total + ")…";
    }
    drawAfter();
    drawStrip();
  }

  // ---- the readers of a page ------------------------------------------------------

  const READERS = {
    rapide: { name: "Lecture rapide", about: "IA locale. Lit mieux les codes et les petits caractères. " +
      "Environ 10 secondes par page, 0,1\u00a0Go à installer." },
    poussee: { name: "Analyse poussée", about: "IA locale, la plus fidèle. Environ une minute par page avec une carte " +
      "graphique, bien plus sans, 1,4\u00a0Go à installer." },
  };

  // the state of the two readers, null where they do not exist (outside Windows) or is not known yet
  function readers() {
    const now = Editor.ia && Editor.ia.status();
    return now && now.available ? now : null;
  }

  // ---- dialogs ------------------------------------------------------------------

  function makeDialog(id, title, inner, ok) {
    const dialog = document.createElement("dialog");
    dialog.id = id;
    dialog.className = "dlg";
    dialog.setAttribute("aria-labelledby", id + "-title");
    dialog.innerHTML = '<form method="dialog"><div class="dlg-h"><h2 id="' + id + '-title"></h2>' +
      '<button type="button" class="tb icon dlg-close" aria-label="Fermer" title="Fermer"></button></div>' +
      '<div class="dlg-c">' + inner + '</div>' +
      '<div class="actions dlg-f"><span class="grow"></span>' +
      (ok ? '<button type="submit" class="btn lg primary" value="ok"></button>' : "") +
      '<button type="submit" class="btn lg ghost" value="cancel" formnovalidate>Fermer</button></div></form>';
    dialog.querySelector("h2").textContent = title;
    const cross = dialog.querySelector(".dlg-close");
    if (Editor.icon) cross.appendChild(Editor.icon("x"));
    cross.addEventListener("click", () => dialog.close("cancel"));
    if (ok) dialog.querySelector('button[value="ok"]').textContent = ok;
    document.body.appendChild(dialog);
    return dialog;
  }

  function show(dialog, focus) {
    return new Promise((resolve) => {
      dialog.addEventListener("close", function done() {
        dialog.removeEventListener("close", done);
        resolve(dialog.returnValue);
      });
      dialog.returnValue = "";
      dialog.showModal();
      if (focus) focus.focus();
    });
  }

  const SAYS = "Le texte de l'image devient du vrai texte, au même endroit et dans sa couleur, que " +
    "« Corriger le texte », « Modifier la ligne », « Modifier le paragraphe » et « Sélectionner » " +
    "modifient. Il prend une police de remplacement proche (Arial, Times New Roman ou Courier New)\u00a0; " +
    "photos, signatures et tampons restent dans l'image. Un mot mal lu reste dans l'image. " +
    "« Annuler » défait toute la conversion d'un coup.";

  const scopeDialog = makeDialog("scanedit-dialog", "Rendre le texte modifiable",
    '<p id="scanedit-dialog-text"></p><div class="e35-choices" role="radiogroup" aria-label="Pages à convertir">' +
    '<label class="e35-choice"><input type="radio" name="scanedit-scope" value="page" id="scanedit-scope-page">' +
    '<b id="scanedit-scope-page-label"></b><span id="scanedit-scope-page-note"></span></label>' +
    '<label class="e35-choice"><input type="radio" name="scanedit-scope" value="all" id="scanedit-scope-all">' +
    '<b id="scanedit-scope-all-label"></b><span>Chaque page scannée du PDF, l\'une après l\'autre.</span></label></div>' +
    '<p class="e35-group" id="scanedit-readers-title">Lecture du texte</p>' +
    '<div class="e35-choices" role="radiogroup" aria-labelledby="scanedit-readers-title" id="scanedit-readers">' +
    '<label class="e35-choice"><input type="radio" name="scanedit-reader" value="" checked><b>Lecture ordinaire</b>' +
    '<span>Comprise dans PurePDF. Quelques secondes par page.</span></label>' +
    Object.keys(READERS).map((key) => '<div class="e35-reader" data-reader="' + key + '"><label class="e35-choice">' +
      '<input type="radio" name="scanedit-reader" value="' + key + '"><b></b><span></span></label></div>').join("") + '</div>',
    "Rendre le texte modifiable");
  const scopeOk = scopeDialog.querySelector('button[value="ok"]');
  const readerInput = (key) => scopeDialog.querySelector('input[name="scanedit-reader"][value="' + key + '"]');
  const readerChosen = () => scopeDialog.querySelector('input[name="scanedit-reader"]:checked').value || null;
  for (const [key, about] of Object.entries(READERS)) {
    const box = readerInput(key).parentElement;
    box.querySelector("b").textContent = about.name;
    box.querySelector("span").textContent = about.about;
  }

  // Asks for the reader, with the pages to convert (`again` false) or for a conversion done again.
  // A reader that is not there shows its button « Installer ». Resolves to {reader}, null when closed.
  async function askReader(again) {
    if (Editor.ia) await Editor.ia.refresh();
    const now = readers();
    const installed = (key) => { const state = readers(); return !!state && state.modes[key].installed; };
    scopeDialog.querySelector("h2").textContent = again ? "Essayer une IA locale" : "Rendre le texte modifiable";
    scopeOk.textContent = again ? "Relire avec cette IA" : "Rendre le texte modifiable";
    scopeDialog.querySelector(".e35-choices").hidden = !!again;
    for (const id of ["scanedit-readers-title", "scanedit-readers"]) scopeDialog.querySelector("#" + id).hidden = !now;
    readerInput("").parentElement.hidden = !!again;
    let first = "";
    if (again) first = last.reader ? (last.reader === "rapide" ? "poussee" : "rapide")
      : installed("poussee") && !installed("rapide") ? "poussee" : "rapide";
    readerInput(first).checked = true;
    const lines = {};
    // the button « Installer » of the reader chosen, or of one being installed
    const allow = () => {
      const chosen = readerChosen(), state = readers();
      scopeOk.disabled = !!chosen && !installed(chosen);
      for (const [key, one] of Object.entries(lines)) {
        one.box.hidden = installed(key) || (key !== chosen && !!state && state.modes[key].phase === "absent" && !state.modes[key].error);
      }
    };
    let stopWatch = null;
    if (now) {
      for (const key of Object.keys(READERS)) {
        lines[key] = Editor.ia.line(key);
        scopeDialog.querySelector('.e35-reader[data-reader="' + key + '"]').appendChild(lines[key].box);
      }
      stopWatch = Editor.ia.watch((state) => {
        for (const [key, one] of Object.entries(lines)) {
          one.show(state.modes[key], state);
        }
        allow();
      });
    }
    scopeDialog.addEventListener("change", allow);
    allow();
    const answer = await show(scopeDialog, scopeOk.disabled ? readerInput(readerChosen()) : scopeOk);
    scopeDialog.removeEventListener("change", allow);
    if (stopWatch) stopWatch();
    for (const one of Object.values(lines)) one.box.remove();
    return answer === "ok" ? { reader: now ? readerChosen() : null } : null;
  }

  async function chooseReader() {
    if (job || !isLast()) return;
    const { scope, page } = last;
    scopeDialog.querySelector("#scanedit-dialog-text").textContent = "La conversion est annulée, puis le scan est relu par " +
      "l'IA choisie. Tout se passe sur ce PC\u00a0: aucun document n'est envoyé.";
    const answer = await askReader(true);
    if (answer && await undoLast()) await convert(scope, page, answer.reader);
  }

  // `outside`: asked from the banner of the opening (ocr_ouverture.js); the panel then opens once
  // the conversion is confirmed, since its card undoes it
  async function chooseAndConvert(outside) {
    if (job || !Editor.state.doc) return;
    const page = Editor.state.page;
    let found = await known(page);
    if (!found.pages.includes(page)) found = await known();  // « all » is then the only choice
    if (!found.pages.length) { Editor.notify("info", MESSAGES.scanedit_no_scan); return; }
    const here = found.pages.includes(page);
    scopeDialog.querySelector("#scanedit-dialog-text").textContent = SAYS;
    const one = scopeDialog.querySelector("#scanedit-scope-page");
    const all = scopeDialog.querySelector("#scanedit-scope-all");
    one.disabled = !here;
    scopeDialog.querySelector("#scanedit-scope-page-label").textContent = "La page affichée (page " + (page + 1) + ")";
    scopeDialog.querySelector("#scanedit-scope-page-note").textContent = here
      ? "Seulement cette page." : "Cette page n'est pas un scan.";
    scopeDialog.querySelector("#scanedit-scope-all-label").textContent =
      "Toutes les pages scannées" + (complete() ? " (" + found.pages.length + ")" : "");
    (here ? one : all).checked = true;
    const answer = await askReader(false);
    if (!answer) return;
    if (outside && !editing()) {
      if (!(await Editor.mayDropInput())) return;
      Editor.openTask("corriger");
    }
    if (!one.checked) await known();  // the server then finds every page read
    await convert(one.checked ? "page" : "all", page, answer.reader);
  }

  const proposeDialog = makeDialog("scanedit-propose", "Cette page est un scan",
    '<p>Cette page est un scan. Rendre son texte modifiable\u00a0?</p><div class="e35-ways">' +
    '<div class="e35-way"><button type="submit" class="btn primary" value="convert" id="scanedit-propose-convert">' +
    'Rendre le texte modifiable</button><p id="scanedit-propose-convert-note">Change le texte de cette page en vrai ' +
    'texte, que les outils de texte modifient ligne par ligne et paragraphe par paragraphe. Il prend une police ' +
    'de remplacement proche.</p></div>' +
    '<div class="e35-way"><button type="submit" class="btn" value="fix" id="scanedit-propose-fix">Corriger le scan' +
    '</button><p id="scanedit-propose-fix-note">Remplace un seul mot dans l\'image en gardant l\'allure exacte du ' +
    'scan\u00a0: le plus fidèle pour changer un mot.</p></div></div>', null);
  for (const id of ["scanedit-propose-convert", "scanedit-propose-fix"]) {
    const b = proposeDialog.querySelector("#" + id);
    b.setAttribute("aria-describedby", id + "-note");
  }

  async function propose(point, again) {
    if (job) { Editor.notify("info", "Une conversion est en cours\u00a0: attendez sa fin."); return; }
    const answer = await show(proposeDialog, proposeDialog.querySelector("#scanedit-propose-convert"));
    if (answer === "convert") {
      const done = await convert("page", point.page);
      if (done && typeof again === "function") await again(point);
    } else if (answer === "fix") {
      if (window.EditorOcr && window.EditorOcr.fixAt) await window.EditorOcr.fixAt(point);
      else Editor.notify("info", "Utilisez « Corriger le scan » dans le panneau « Corriger ».");
    }
  }

  // ---- the conversion ----------------------------------------------------------------

  function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

  // true once the document holds the conversion; `reader`: one of READERS, none for the OCR
  async function convert(scope, page, reader) {
    if (job) return false;
    let started;
    try {
      started = await Editor.api("/api/scanedit/start", { json: { scope, page, reader: reader || null }, handle: CODES });
    } catch (e) {
      if (CODES.includes(e.code)) Editor.notify("error", messageOf(e));
      return false;
    }
    job = started;
    stopping = false;
    update();
    let now = started;
    let errors = 0;
    // step 84: the share stays in view at the top of the page area, whatever the panel shows
    const share = () => { if (window.EditorOcr) window.EditorOcr.showProgress(reader ? "Lecture par IA" : "Conversion du texte", job.done + (job.share || 0), job.total); };
    share();
    try {
      for (;;) {
        await sleep(POLL_MS);
        try {
          now = await Editor.api("/api/scanedit/progress", { quiet: true });
          errors = 0;
        } catch (e) {
          if (e.code === "network") return false;
          // B04: a progress that keeps failing ends the following, the conversion stopped with it
          // (it would land later, unseen)
          if (++errors < LOST_AFTER) continue;
          try { await Editor.api("/api/scanedit/cancel", { json: {}, own: true, quiet: true }); } catch (e2) { /* lost */ }
          Editor.notify("error", "Le suivi de la conversion a été perdu\u00a0: elle a été arrêtée. Relancez-la.");
          return false;
        }
        if (now.state !== "running") break;
        job = now;
        update();
        share();
      }
    } finally {
      job = null;
      stopping = false;
      if (window.EditorOcr) window.EditorOcr.hideProgress();
      update();
    }
    if (now.state === "done") {
      const skipped = now.skipped || [];
      const pages = now.total - skipped.length;
      const left = skipped.length ? " " + (skipped.length > 1 ? "Les pages " : "La page ") +
        skipped.map((p) => p + 1).join(", ") + (skipped.length > 1 ? " sont laissées" : " est laissée") +
        " telle" + (skipped.length > 1 ? "s" : "") + " quelle" + (skipped.length > 1 ? "s" : "") +
        "\u00a0: " + (skipped.length > 1 ? "leur" : "son") + " texte n'a pas pu être lu (page de travers ou " +
        "faite d'images ?). Redressez-" + (skipped.length > 1 ? "les" : "la") + " avec " +
        "« Tourner » puis relancez, ou corrigez un mot avec « Corriger le scan »." : "";
      if (!pages) {
        Editor.notify("warning", "Rien n'a été converti." + left);
        return false;
      }
      await Editor.refresh();
      if (Editor.ia) await Editor.ia.refresh();
      const doc = Editor.state.doc;
      if (doc && doc.undo_label === STEP) last = { revision: doc.revision, name: doc.name, scope, page, reader: reader || null };
      update();
      let text = "Texte rendu modifiable sur " + plural(pages, "page", "pages") + "\u00a0: " +
        plural(now.converted, "mot devenu du texte", "mots devenus du texte") + ".";
      if (now.low) {
        text += " " + plural(now.low, "mot mal lu reste", "mots mal lus restent") +
          " dans l'image\u00a0: corrigez-les avec « Corriger le scan ».";
      }
      if (!after.hidden) {
        text += " Si la conversion ne vous convient pas, annulez-la" + (readers() ? " ou essayez une IA locale" : "") +
          " dans le panneau « Corriger ».";
      }
      Editor.notify(now.low || skipped.length ? "warning" : "success", text + left);
      return true;
    }
    if (now.state === "cancelled") {
      Editor.notify("info", "Conversion arrêtée\u00a0: le document n'a pas changé.");
    } else if (now.state === "stale") {
      Editor.notify("warning", "Le document a changé pendant la conversion. Relancez-la.");
    } else if (now.state === "failed") {
      Editor.notify("error", messageOf({ code: now.error && now.error.error, detail: now.error && now.error.detail,
                                        data: now.error || {} }));
    }
    return false;
  }

  async function stop() {
    if (!job || stopping) return;
    stopping = true;
    update();
    try {
      await Editor.api("/api/scanedit/cancel", { json: {}, own: true, quiet: true });
    } catch (e) { /* the progress says how it ends */ }
  }

  // While a conversion runs, a gesture that would change the document is held (its result would
  // be lost when the conversion lands, or the conversion would be refused); opening another
  // document stops the conversion first.
  const REPLACING = new Set(["/api/document/open-file", "/api/document/open-path", "/api/blank",
                             "/api/document/close", "/api/convert/images-to-pdf"]);
  const OWN = new Set(["/api/scanedit/cancel", "/api/scanedit/start", "/api/scanedit/progress"]);
  const READS = new Set(["/api/textedit/locate", "/api/ocr/locate", "/api/ocr/scan-word", "/api/cocher/find",
                         "/api/textlayer/list", "/api/textlayer/hidden", "/api/richtext/analyze", "/api/preferences",
                         "/api/pages/extract", "/api/convert/pdf-to-images", "/api/convert/pdf-to-word",
                         "/api/document/save"]);
  Editor.watchCalls({
    before: async (path) => {
      if (!job || OWN.has(path) || READS.has(path)) return true;
      if (REPLACING.has(path)) { await stop(); return true; }
      Editor.notify("warning", "Conversion en cours\u00a0: attendez sa fin ou arrêtez-la avant de modifier le document.");
      return false;
    },
  });

  // Only the panel « Corriger » says the scanned pages; the text tools ask by known() at the click.
  function sync() {
    if (editing()) known();
    update();
  }
  Editor.on("change", sync);
  Editor.on("task", sync);
  new MutationObserver(sync).observe(frame, { attributes: true, attributeFilter: ["data-volet"] });

  window.EditorScanEdit = { isScan, known, propose, convert, choose: () => chooseAndConvert(true) };
  update();
})();
