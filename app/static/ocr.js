/*
 * ocr.js: tools "Reconnaissance Textuelle du document (OCR)" and "Corriger le scan" (step 05).
 *
 * "Reconnaissance Textuelle du document (OCR)" asks the server to read every scanned page
 * (POST /api/ocr/recognise); the button is disabled without a document, while the
 * reading runs, and when the language files are missing (GET /api/ocr/status), its
 * title then saying why, as the panel does.
 * "Corriger le scan": a click on a recognised word of the displayed page selects it
 * (POST /api/ocr/locate); the panel takes the new text; "Remplacer" (or Enter)
 * sends the clicked point and the text (POST /api/ocr/fix): the server reads the
 * word, its ink and its paper again and decides everything else.
 * The base skips Ctrl+Z and Ctrl+Y while the focus is in a field.
 * window.EditorOcr.fixAt(point) (step 35): « Corriger le scan » chosen in the question a text
 * tool asks on a scan; the page is read first when it has no text yet.
 * window.EditorOcr.showProgress(what, done, total, stop) / hideProgress() (step 84): the strip at the
 * top of the page area that holds the share of a reading, or of a conversion, until its end; with
 * « Annuler » at its right when the function `stop` is given (POST /api/ocr/cancel for the reading).
 */
(function () {
  "use strict";

  const RECOGNISE_HINT = " Utilisez « Reconnaissance Textuelle du document (OCR) » d'abord.";
  const MESSAGES = {
    ocr_bad_request: "Cette correction n'a pas abouti. Réessayez.",
    ocr_no_such_page: "Cette page n'existe pas.",
    ocr_no_word: "Aucun mot reconnu à cet endroit\u00a0: cliquez sur un mot. Si la page n'est pas encore reconnue, utilisez « Reconnaissance Textuelle du document (OCR) ».",
    ocr_not_recognised: "Cette page n'a pas encore de texte reconnu." + RECOGNISE_HINT,
    ocr_not_same_line: "Corrigez un seul mot à la fois.",
    ocr_not_scan: "Ce mot ne fait pas partie d'un scan\u00a0: corrigez-le avec « Corriger le texte ».",
    ocr_direction: "Ce mot ne peut pas être corrigé\u00a0: il n'est pas écrit de gauche à droite.",
    ocr_unreadable: "Ce mot ne peut pas être corrigé\u00a0: il n'a pas pu être relu dans l'image.",
    ocr_crowded: "Ce mot touche un mot voisin\u00a0: l'effacer effacerait aussi son voisin.",
    ocr_no_ink: "Aucune encre trouvée sous ce mot dans l'image.",
    ocr_text_too_long: "Le nouveau texte dépasse 500 caractères.",
    ocr_right_to_left: "Les écritures de droite à gauche (hébreu, arabe) ne sont pas prises en charge\u00a0: retirez ces lettres.",
    ocr_control_char: "Le nouveau texte contient un caractère invisible (retour à la ligne, tabulation…)\u00a0: retirez-le.",
    ocr_glyph_missing: "Aucune police installée n'a toutes les lettres de ce texte.",
    ocr_stale: "Le document a changé depuis le choix du mot\u00a0: cliquez de nouveau sur le mot.",
    ocr_pending_redaction: "Cette page porte une zone à masquer non appliquée\u00a0: la correction l'appliquerait aussi. Appliquez-la ou retirez-la d'abord.",
  };
  const CODES = Object.keys(MESSAGES).concat(["ocr_unavailable", "ocr_too_long"]);

  let languages = null; // GET /api/ocr/status
  let statusRead = null; // its first answer
  let busy = false;
  let active = false;
  let selection = null; // {page, point, info, revision}
  let sending = null;  // the selection whose correction is on its way (one at a time, 05/B08)
  let recogniseButton = null;
  let fixButton = null;
  let frame = null;
  let panel = null;
  const els = {};

  function fmtSize(v) {
    return String(Math.round(v * 10) / 10).replace(".", ",") + " pt";
  }

  function missingText(status) {
    const files = (status && status.missing && status.missing.length ? status.missing : ["fra.traineddata", "eng.traineddata"]).join(" et ");
    return "La reconnaissance du texte n'est pas disponible\u00a0: il manque les fichiers de langue " + files +
      ". Copiez-les dans le dossier « " + (status ? status.folder : "tessdata") + " », puis relancez PurePDF.";
  }

  function message(error) {
    if (error.code === "ocr_unavailable") return missingText(error.data);
    if (error.code === "ocr_too_long") {
      return "Le nouveau texte ne tient pas dans la place disponible, même à la moitié de la taille d'origine (" +
        fmtSize(error.data.size) + ", minimum " + fmtSize(error.data.min_size) + "). Raccourcissez-le.";
    }
    return MESSAGES[error.code] || Editor.messageFor(error);
  }

  // `own`: a call of the chosen word itself (its correction), not asked by the guard of an
  // input in progress (Editor.api, step 20)
  async function call(path, json, own) {
    try {
      return await Editor.api(path, { json, own, handle: CODES });
    } catch (e) {
      if (CODES.includes(e.code)) Editor.notify("error", message(e));
      throw e;
    }
  }

  function pageWord(n) {
    return n > 1 ? "pages" : "page";
  }

  // ---- state of the buttons and of the note -----------------------------------

  function update() {
    const open = !!Editor.state.doc;
    const available = !!(languages && languages.available);
    recogniseButton.disabled = !open || busy || !available;
    recogniseButton.title = available ? "Lire le texte de chaque page et ajouter celui qui manque (français et anglais)"
      : languages ? missingText(languages) : "";
    fixButton.disabled = !open || busy;
    // the reading the tool proposes (« Reconnaissance Textuelle du document (OCR) » d'abord) does not turn it off (05/B03)
    if (!open && active) setActive(false);
    els.note.textContent = languages && !available ? missingText(languages) : "";
    els.note.hidden = !els.note.textContent;
    panel.hidden = els.note.hidden && !selection;
  }

  async function loadStatus() {
    try {
      languages = await Editor.api("/api/ocr/status", { quiet: true });
    } catch (e) {
      languages = null;
    }
    update();
  }

  // ---- recognise -----------------------------------------------------------

  // Each document opened in place of the one shown (05/B10): a reading answered after it says
  // nothing about a document no longer shown.
  const REPLACING = new Set(["/api/document/open-file", "/api/document/open-path", "/api/blank", "/api/document/close",
                             "/api/convert/images-to-pdf"]);
  // Step 84: the document answers while it is read, so a gesture that would change it is refused
  // meanwhile, as during the conversion of « Corriger » (scanedit.js): its text would be lost.
  // Opening another document or closing it goes on; the engine then ends the reading by itself.
  const ALLOWED = new Set(["/api/ocr/recognise", "/api/ocr/cancel", "/api/document/save", "/api/preferences", "/api/fenetre/volets",
                           "/api/textedit/locate", "/api/ocr/locate", "/api/ocr/scan-word", "/api/cocher/find",
                           "/api/textlayer/list", "/api/textlayer/hidden", "/api/richtext/analyze",
                           "/api/pages/extract", "/api/convert/pdf-to-images", "/api/convert/pdf-to-word",
                           "/api/selection/save-image", "/api/selection/save-table",
                           "/api/pages/range", "/api/liens/ouvrir", "/api/tampons/preview", "/api/structure/find",
                           "/api/exporter/start", "/api/exporter/cancel", "/api/formjson/export"]);
  let opened = 0;
  // What was typed in a panel is lost when its write is refused (the panel shows the value of the
  // document again): these writes wait for the end of the reading, then go.
  const waits = (path) => path === "/api/overlay/field" || path === "/api/structure/metadata" ||
    path.startsWith("/api/formprep/");
  let run = null;  // the reading followed: {message, waiting, sent, over, end, from, to, told}

  async function afterReading(mine, opts) {
    const read = opened;
    if (!mine.told) Editor.notify("info", "Reconnaissance du texte en cours\u00a0: votre saisie sera écrite à sa fin.");
    mine.told = true;
    await mine.over;
    if (opened !== read) return false;  // typed for a document no longer shown
    if (opts && opts.json && mine.to !== undefined && opts.json.revision === mine.from) {
      opts.json = { ...opts.json, revision: mine.to };
    }
    return true;
  }

  Editor.watchCalls({
    before: async (path, opts) => {
      if (path === "/api/ocr/recognise" && run) run.sent = true;
      // Before the reading leaves, what was typed or moved just before it is still written (the
      // input in progress of core.js, the moves of « Préparer »): it comes before the reading.
      if (!run || !run.sent || ALLOWED.has(path) || REPLACING.has(path)) return true;
      if (waits(path)) return afterReading(run, opts);
      Editor.notify("warning", "Reconnaissance du texte en cours\u00a0: attendez sa fin avant de modifier le document.");
      return false;
    },
    after: (path) => {
      if (!REPLACING.has(path)) return;
      opened += 1;
      if (run) endRun(run);
    },
  });

  const PROGRESS_MS = 300;  // between two questions of /api/ocr/progress while a reading runs

  // ---- step 84: the share, in view at the top of the page area until the end ----------------
  // One strip for the reading of this tool and for the conversion of « Corriger » (scanedit.js):
  // a message of the panel is out of view once the panel is closed, its banner after 5 s.

  const strip = document.createElement("div");
  strip.id = "e84-progress";
  strip.setAttribute("role", "progressbar");
  strip.setAttribute("aria-valuemin", "0");
  strip.setAttribute("aria-valuemax", "100");
  strip.hidden = true;
  const stage = document.getElementById("stage");
  // beside the strip, not in it: what a progress bar holds is not read as a button
  const stopButton = document.createElement("button");
  stopButton.id = "e84-stop";
  stopButton.type = "button";
  stopButton.className = "btn sm";
  stopButton.textContent = "Annuler";
  stopButton.hidden = true;
  let stopping = null;  // what the button does now
  stopButton.addEventListener("click", () => { if (stopping) stopping(); });
  stage.prepend(strip, stopButton);
  const style = document.createElement("style");
  style.textContent = `
    #e84-progress { position: absolute; inset: 0 0 auto; z-index: 5; min-height: 26px; line-height: 18px;
      padding: 4px 12px; box-sizing: border-box; pointer-events: none; text-align: center; font-size: 12px; color: var(--text);
      background: linear-gradient(90deg, var(--accent-soft) var(--e84-share, 0%),
        transparent var(--e84-share, 0%)) var(--chrome-2);
      box-shadow: inset 0 -1px 0 var(--line); }
    /* the button at the right of the text; under it when the page area is narrower than 400px */
    #e84-progress.stoppable { padding-inline: clamp(12px, (100% - 400px) * 999, 80px);
      padding-bottom: clamp(4px, (400px - 100%) * 999, 28px); }
    #e84-stop { position: absolute; top: calc(var(--e84-height, 26px) - 25px); right: 4px; z-index: 6; height: 24px; min-height: 0; padding: 0 9px; font-size: 12px; }
    #e84-progress[hidden], #e84-stop[hidden] { display: none; }
    #stage.e84-reading .ctx { margin-top: var(--e84-height, 26px); }
  `;
  document.head.appendChild(style);

  // « Reconnaissance du texte en cours : 40 %, 2 pages sur 5 »; `done` may hold a part of a page
  function progressText(what, done, total) {
    const share = Math.floor(100 * done / total);
    done = Math.floor(done);
    return what + " en cours\u00a0: " + share + "\u00a0%, " + done + " " +
      (done > 1 ? "pages" : "page") + " sur " + total;
  }

  function showProgress(what, done, total, stop) {
    if (!(total > 0)) return;
    if (window.EditorOcrOpening) window.EditorOcrOpening.leave();
    const text = progressText(what, done, total);
    const share = Math.floor(100 * done / total);
    strip.setAttribute("aria-label", what + " en cours");
    strip.setAttribute("aria-valuenow", String(share));
    strip.setAttribute("aria-valuetext", text);
    strip.style.setProperty("--e84-share", share + "%");
    if (strip.textContent !== text) strip.textContent = text;
    strip.hidden = false;
    stopping = stop || null;
    stopButton.hidden = !stop;
    stopButton.setAttribute("aria-label", "Annuler\u00a0: " + what);
    strip.classList.toggle("stoppable", !!stop);
    stage.classList.add("e84-reading");
    placePills();
  }

  // on a narrow page area the text takes two lines: the pills go under them
  function placePills() {
    if (!strip.hidden) stage.style.setProperty("--e84-height", strip.offsetHeight + "px");
  }
  window.addEventListener("resize", placePills);

  function hideProgress() {
    strip.hidden = true;
    stopping = null;
    stopButton.hidden = true;
    stopButton.disabled = false;
    stage.classList.remove("e84-reading");
  }

  const READING = "Reconnaissance du texte";

  function endRun(mine) {
    if (mine.message) mine.message.remove();
    mine.message = null;
    if (run !== mine) return;
    run = null;
    busy = false;
    hideProgress();
    update();
  }

  // the pages read so far, asked every PROGRESS_MS while the reading runs (fix ocr-progression);
  // each answer also says that the engine goes on (Editor.goesOn, the banner of step 31)
  async function follow(mine) {
    let shown = "";
    while (mine.waiting) {
      await new Promise((r) => setTimeout(r, PROGRESS_MS));
      if (!mine.waiting) return;
      let now;
      try { now = await Editor.api("/api/ocr/progress", { quiet: true }); } catch (e) { continue; }
      if (!mine.waiting || !now.running) continue;
      Editor.goesOn();
      if (run !== mine || !(now.total > 0)) continue;  // left behind by another document, or waiting for one that was
      const text = progressText(READING, now.done, now.total);
      if (text === shown) continue;
      shown = text;
      showProgress(READING, now.done, now.total, stopReading);
      if (mine.message) mine.message.remove();
      // the strip shows the share: no banner, and nothing said at each page (step 85)
      mine.message = Editor.notify("info", text, { banner: false, announce: false });
    }
  }

  // « Annuler » of the strip: the engine ends the reading, whose call then answers ocr_cancelled
  async function stopReading() {
    stopButton.disabled = true;
    try {
      await Editor.api("/api/ocr/cancel", { json: {} });
    } catch (e) {
      stopButton.disabled = false;  // the message is shown: the user can ask again
    }
  }

  // `pages` (step 35): the pages to read, else every page; resolves to true once read
  async function recognise(pages) {
    if (busy || !Editor.state.doc) return false;
    const mine = { message: null, waiting: true, sent: false };
    mine.over = new Promise((resolve) => { mine.end = resolve; });
    try {
      return await runReading(pages, mine);
    } finally {
      mine.end();  // the new revision is shown: the writes that waited go
    }
  }

  async function runReading(pages, mine) {
    busy = true;
    const read = opened;
    run = mine;
    update();
    mine.message = Editor.notify("info", READING + " en cours…", { banner: false });
    showProgress(READING, 0, pages ? pages.length : Editor.state.doc.page_count, stopReading);
    follow(mine);
    let result;
    try {
      result = await Editor.api("/api/ocr/recognise", { json: pages ? { pages } : {}, long: true,
        handle: CODES.concat("ocr_changed", "ocr_cancelled") });
    } catch (e) {
      if (e.code === "ocr_unavailable") loadStatus();
      if (e.code === "ocr_changed") {
        // another document on its way: nothing to say of the one that leaves
        await new Promise((r) => setTimeout(r, 500));
        if (opened === read) Editor.notify("warning", "Le document a changé pendant la reconnaissance du texte. Relancez-la.");
      } else if (e.code === "ocr_cancelled") {
        if (opened === read) Editor.notify("info", "Reconnaissance du texte annulée. Aucun texte n'a été ajouté.");
      } else if (CODES.includes(e.code) && opened === read) {
        Editor.notify("error", message(e));
      }
      return;
    } finally {
      mine.waiting = false;
      endRun(mine);
    }
    if (opened !== read) return;
    // reason "layer": the text read for the page did not read back once written, so the engine
    // left the page as it was; said apart, it is a failure and not a page with nothing to read
    const unsure = result.skipped.filter((s) => s.reason === "layer").map((s) => s.page + 1);
    const left = result.skipped.filter((s) => s.reason !== "layer")
      .map((s) => (s.page + 1) + (s.reason === "text" ? " (aucun texte nouveau)" : " (rien à lire)"));
    const failure = !unsure.length ? ""
      : unsure.length > 1
        ? "Les pages " + unsure.slice(0, -1).join(", ") + " et " + unsure[unsure.length - 1] +
          " n'ont pas pu être lues de façon fiable."
        : "La page " + unsure[0] + " n'a pas pu être lue de façon fiable.";
    if (!result.recognised.length) {
      if (failure) {
        Editor.notify("error", failure + (left.length ? " Aucune autre page n'est à reconnaître." : " Aucune page n'a été reconnue."));
      } else {
        Editor.notify("info", "Aucun texte nouveau trouvé\u00a0: le texte de chaque page est déjà détecté, ou la page est vide.");
      }
      return;
    }
    // The reading adds an invisible text and moves nothing: the word, the paragraph, the signature
    // or the image being laid meanwhile goes on at the new revision, instead of closing with it.
    if (Editor.state.doc) {
      mine.from = Editor.state.doc.revision;
      mine.to = result.info.revision;
      document.dispatchEvent(new CustomEvent("ocr-read", { detail: { from: mine.from, to: mine.to } }));
    }
    await Editor.refresh();
    if (opened !== read) return;
    const n = result.recognised.length;
    let text = n + " " + pageWord(n) + (n > 1 ? " reconnues" : " reconnue") + " (" +
      result.recognised.map((p) => p + 1).join(", ") + ").";
    if (left.length) text += " " + (left.length > 1 ? "Pages laissées" : "Page laissée") + " de côté\u00a0: " + left.join(", ") + ".";
    Editor.notify("success", text);
    if (failure) {
      Editor.notify("warning", failure + (n > 1 ? " Les autres pages sont reconnues." : " L'autre page est reconnue."));
    }
    return true;
  }

  // Step 35 (scanedit.js): « Corriger le scan » chosen for the point a text tool was clicked at on
  // a scan: the tool is turned on, the page read first when it has no text yet, then the word
  // under the point is chosen as by a click of this tool.
  async function fixAt(point) {
    if (!active) setActive(true);
    if (!active) return;
    let missing = false;
    try {
      await Editor.api("/api/ocr/locate", { json: { page: point.page, point: [point.x, point.y] }, quiet: true });
    } catch (e) {
      missing = e.code === "ocr_not_recognised";
    }
    if (missing && !(await recognise([point.page]))) return;
    if (active) await choose(point);
  }
  // Step 57 (54/B01): why « Reconnaissance Textuelle du document (OCR) » cannot be used now, for « Rendre cherchable »
  // (assembler.js): a reading already running, or the language files missing; its tooltip never
  // stands for a reason.
  function reading() {
    return busy;
  }
  function unavailable() {
    return languages && !languages.available ? missingText(languages) : "";
  }
  // Step 84: the proposal at the opening (ocr_ouverture.js) and the conversion (scanedit.js)
  async function available() {
    await statusRead;
    return !!(languages && languages.available);
  }
  window.EditorOcr = { fixAt, reading, unavailable, recognise, available, showProgress, hideProgress, settle };

  // ---- frame over the page ------------------------------------------------

  function placeFrame() {
    const img = document.getElementById("page-image");
    const doc = Editor.state.doc;
    if (!selection || !doc || img.hidden || Editor.state.page !== selection.page) {
      frame.hidden = true;
      return;
    }
    const page = doc.pages[selection.page];
    const scale = img.clientWidth / page.width;
    const [x0, y0, x1, y1] = selection.info.display_rect;
    // the box is the word itself: the outline of .word-frame lies 2.5 px outside it
    frame.style.left = img.offsetLeft + img.clientLeft + x0 * scale + "px";
    frame.style.top = img.offsetTop + img.clientTop + y0 * scale + "px";
    frame.style.width = (x1 - x0) * scale + "px";
    frame.style.height = (y1 - y0) * scale + "px";
    frame.hidden = false;
  }

  // ---- correction -----------------------------------------------------------

  let view = null;  // the view "Corriger le scan" of the panel while a word is chosen
  let pill = null;  // the pill of the tool (Editor.showToolPill)

  // The guard of a typed text (step 20, as in « Corriger le texte »): true when the chosen word
  // may be dropped now, after the question when a new text was typed. A refusal holds for the
  // rest of the gesture (asked once), and the focus goes back into the field, the caret at the
  // end. Asked by another word chosen, the rail, the back button, Échap outside the field, the
  // pill, another tool, and by the base for another page or another document (mayLeaveView).
  let refused = false;
  function mayDrop() {
    // a text on its way is not dropped: it is being written
    if (!selection || selection === sending || !els.input || els.input.value === selection.info.text) return true;
    if (refused) return false;
    // accepted, the typed text is dropped now: the answer holds for the whole gesture, so its
    // later calls (a retry with a password, a reload) find nothing to ask (B30 of step 20)
    if (window.confirm("Abandonner le texte en cours de modification\u00a0?")) {
      els.input.value = selection.info.text;
      return true;
    }
    refused = true;
    backToField();
    setTimeout(() => { refused = false; backToField(); }, 0);
    return false;
  }

  function backToField() {
    const input = els.input;
    if (!selection || !input || !input.isConnected) return;
    input.focus({ preventScroll: true });
    const end = input.value.length;
    input.setSelectionRange(end, end);
  }

  function quit() {
    if (!active) return;
    if (mayDrop()) setActive(false);
    else showPill();
  }

  function showPill() {
    if (pill) Editor.hideToolPill(pill);
    pill = Editor.showToolPill({ name: "Corriger le scan", hint: "Cliquez sur un mot reconnu",
      icon: "scanfix", escape: false, onQuit: quit });
  }

  function clearSelection() {
    selection = null;
    if (els.form) els.form.hidden = true;
    if (frame) frame.hidden = true;
    if (view) { const v = view; view = null; v.close(); }
    if (panel) update();
  }

  async function choose(point) {
    let info;
    try {
      info = await call("/api/ocr/locate", { page: point.page, point: [point.x, point.y] });
    } catch (e) {
      return;
    }
    // the view of another tool in the panel is asked before the chosen word takes its place (B43),
    // and so is this view when another word would take the place of a typed text (step 20)
    if (view ? !mayDrop() : !Editor.mayLeaveView()) return;
    selection = { page: point.page, point: [point.x, point.y], info, revision: Editor.state.doc.revision };
    placeFrame();
    els.input.value = info.text;
    els.form.hidden = false;
    // the chosen word takes the place of the list of Corriger (recette point 4)
    if (!view) {
      view = Editor.showPanelView({ task: "corriger", title: "Corriger le scan", back: "Corriger",
        hint: "Mot choisi, page " + (point.page + 1), adopt: panel,
        onBack: () => { view = null; clearSelection(); },
        // a new word typed is not dropped without a question by another tool (B42), nor by a
        // click on a task of the rail or the back button (step 20): the word does not stay
        mayLeave: mayDrop, askOnTask: true });
    }
    update();
    els.input.focus();
    els.input.select();
  }

  // The word chosen while a correction was on its way is read again on the document that
  // correction changed, so that it stays chosen and its own correction is not stale (as 04/B06).
  async function locateAgain(s) {
    let info;
    try {
      info = await call("/api/ocr/locate", { page: s.page, point: s.point });
    } catch (e) {
      if (selection === s) clearSelection();
      return;
    }
    if (selection !== s || !Editor.state.doc) return;
    if (els.input.value === s.info.text) els.input.value = info.text;
    s.info = info;
    s.revision = Editor.state.doc.revision;
    placeFrame();
  }

  async function fix() {
    // one correction at a time: a second Entrée or click while the first one runs is ignored
    // (05/B08), and a word chosen meanwhile is kept
    if (!selection || sending) return;
    const sel = selection;
    sending = sel;
    let result;
    try {
      try {
        result = await call("/api/ocr/fix", {
          page: sel.page, point: sel.point, text: els.input.value, revision: sel.revision }, true);
      } catch (e) {
        if (e.code === "ocr_stale" && selection === sel) clearSelection();
        return;
      }
      if (selection === sel) clearSelection();
      await Editor.refresh();
      if (selection) await locateAgain(selection);
    } finally {
      sending = null;
    }
    if (result.reduced) {
      Editor.notify("warning", "Texte réduit de " + fmtSize(result.original_size) + " à " +
        fmtSize(result.size) + " pour tenir dans la place disponible.");
    }
    Editor.notify("success", result.text ? "Mot du scan corrigé." : "Mot du scan effacé.");
  }

  // « Présentation » covers the panel: a new text typed is written, a word only chosen stays so. True
  // when nothing typed is left, else a promise of it; refused, it stays in its field, the reason told.
  const typed = () => !!selection && !!els.input && els.input.value !== selection.info.text;
  function settle() {
    if (!typed() && !sending) return true;
    return (async () => {
      while (sending) await new Promise((r) => setTimeout(r, 30));
      if (typed()) await fix();
      return !typed();
    })();
  }

  function setActive(on) {
    if (on && languages && !languages.available) {
      Editor.notify("warning", missingText(languages));
      on = false;
    }
    if (on) {
      // Only one correction tool listens to the clicks on the page (before `active`
      // is set: the listener below would take this click for a switch of tool).
      const other = document.getElementById("tool-textedit");
      if (other && other.getAttribute("aria-pressed") === "true") other.click();
    }
    active = on;
    fixButton.setAttribute("aria-pressed", on ? "true" : "false");
    fixButton.classList.toggle("active", on);
    if (!on) clearSelection();
    // the pill of the tool (recette point 8): Quitter leaves it as its button does; Échap
    // first drops the chosen word, then leaves the tool (keydown below)
    if (on) {
      showPill();
    } else if (pill) {
      Editor.hideToolPill(pill);
      pill = null;
    }
  }

  function render(container) {
    panel = container.parentElement;
    panel.hidden = true;
    container.innerHTML = "";
    // label over its field, the footer at the bottom of the panel (class pv-fill, app.css)
    container.classList.add("pv-fill");
    const note = document.createElement("p");
    note.id = "ocr-note";
    note.hidden = true;
    const form = document.createElement("div");
    form.className = "pv-fill";
    form.hidden = true;
    const label = document.createElement("label");
    label.className = "lb";
    label.textContent = "Texte corrigé";
    label.htmlFor = "ocr-input";
    const input = document.createElement("input");
    input.id = "ocr-input";
    input.type = "text";
    input.className = "in";
    input.maxLength = 500;
    input.autocomplete = "off";
    const field = document.createElement("div");
    field.className = "pf";
    field.append(label, input);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); fix(); }
      else if (e.key === "Escape") { e.preventDefault(); clearSelection(); }
    });
    const buttons = document.createElement("div");
    buttons.className = "pfoot";
    const keys = document.createElement("p");
    const k1 = document.createElement("kbd");
    k1.textContent = "Entrée";
    const k2 = document.createElement("kbd");
    k2.textContent = "Échap";
    keys.append(k1, " remplace, ", k2, " annule.");
    const ok = document.createElement("button");
    ok.type = "button";
    ok.className = "btn primary";
    if (Editor.icon) ok.appendChild(Editor.icon("ok"));
    ok.append("Remplacer");
    ok.addEventListener("click", () => fix());
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "btn";
    cancel.textContent = "Annuler";
    cancel.addEventListener("click", () => clearSelection());
    buttons.append(keys, cancel, ok);
    form.append(field, buttons);
    container.append(note, form);
    els.note = note;
    els.form = form;
    els.input = input;
  }

  // ---- wiring ---------------------------------------------------------------

  recogniseButton = Editor.registerTool({
    id: "ocr-recognise", label: "Reconnaissance Textuelle du document (OCR)", group: "scan", onClick: () => { recognise(); },
  });
  fixButton = Editor.registerTool({
    id: "ocr-fix", label: "Corriger le scan", group: "scan",
    onClick: () => { if (active) quit(); else setActive(true); },  // leaving asks a typed text first
  });
  fixButton.setAttribute("aria-pressed", "false");

  Editor.registerPanel({ id: "ocr", title: "Corriger le scan", render });

  frame = document.createElement("div");
  frame.id = "ocr-frame";
  frame.hidden = true;
  frame.className = "word-frame";  // app.css: --doc-accent outline, --doc-sel background
  document.getElementById("viewer").appendChild(frame);

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !active || e.defaultPrevented || document.querySelector("dialog[open]")) return;
    // outside the field, a typed text is asked first (step 20); in the field, Échap cancels
    if (selection) { if (document.activeElement !== els.input && mayDrop()) clearSelection(); }
    else setActive(false);
  });
  // The other correction tool takes the clicks: this one stops listening, after the question
  // of a typed text (step 20); refused, the click is not done.
  document.addEventListener("click", (e) => {
    const target = e.target && e.target.closest && e.target.closest("#tool-textedit");
    if (!active || !target) return;
    if (!mayDrop()) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    setActive(false);
  }, true);

  Editor.onPageClick(async (point) => {
    if (!active) return;
    // a text of the editor (step 19) is retouched with the tool Texte, never corrected here;
    // the list of the texts not read yet is waited for, and refuses when it does not come
    const refused = window.EditorTextLayer ? await window.EditorTextLayer.refusal(point) : null;
    if (refused) { Editor.notify("error", refused); return; }
    if (!active) return;
    choose(point);
  });

  // "Corriger le texte" (step 04) would write the new word over the image and leave
  // the old one in its pixels: a word whose ink lies in a scan is corrected by the
  // correction of this tool instead (POST /api/ocr/fix, old pixels erased). Both
  // calls of textedit.js go through Editor.api, read here before they leave
  // (textedit.js is not touched); an error thrown here carries a code textedit.js
  // does not show, the message being given here.
  const api = Editor.api;
  async function scanWord(body) {
    return api("/api/ocr/scan-word", { json: { page: body.page, points: body.points } });
  }
  function handled() {
    return new Editor.ApiError(409, { error: "ocr_scan_word", detail: "a scan word is corrected by /api/ocr/fix" });
  }
  Editor.api = async function (path, opts) {
    const body = opts && opts.json;
    if (path === "/api/textedit/locate" && body) {
      const answer = await scanWord(body);
      if (answer.scan && answer.words > 1) {
        Editor.notify("error", MESSAGES.ocr_not_same_line + " Sur un scan, utilisez « Corriger le scan ».");
        throw handled();
      }
    } else if (path === "/api/textedit/replace" && body) {
      const answer = await scanWord(body);
      if (answer.scan) {
        let result;
        try {
          result = await call("/api/ocr/fix", {
            page: body.page, point: body.points[0], text: body.text, revision: body.revision },
            !!(opts && opts.own));
        } catch (e) {
          throw handled();
        }
        Editor.notify("info", "Mot d'un scan\u00a0: l'ancien mot est aussi effacé de l'image, comme par « Corriger le scan ».");
        return result;
      }
    }
    return api(path, opts);
  };

  document.addEventListener("ocr-read", (e) => {
    if (selection && selection.revision === e.detail.from) selection.revision = e.detail.to;
  });
  Editor.on("change", (state) => {
    // a word chosen while a correction is on its way is read again once it is done (locateAgain)
    const kept = sending && selection !== sending;
    if (selection && (!state.doc || state.page !== selection.page || (!kept && state.doc.revision !== selection.revision))) {
      clearSelection();
    } else {
      placeFrame();
    }
    update();
  });
  document.getElementById("page-image").addEventListener("load", placeFrame);
  window.addEventListener("resize", placeFrame);
  update();
  statusRead = loadStatus();
  // Scripts load in name order, so this panel would sit above the panels of
  // later modules (the form fields of overlay.js) and push them down whenever
  // its note shows: once every module is in, it goes to the end of the column.
  Promise.resolve(Editor.ready).then(() => {
    if (panel && panel.parentElement) panel.parentElement.appendChild(panel);
  });
})();
