/*
 * core.js: base of the editor page and the global `Editor` object.
 *
 * Extension contract, page side (cadre_initial.md, "Le contrat d'extension").
 * Every app/static/*.js except core.js is listed by GET /api/modules and loaded
 * after this file, in that order; a script only uses the API below.
 *
 * Layout since step 09 ("Atelier"): a bar of 48 px (file, history, document), the
 * thumbnails on the left, the page in the middle with floating pills (zoom at the
 * bottom, the tool in use at the top), a rail of tasks on the right (Pages, Ajouter,
 * Corriger, Formulaire, Structure, Protection, Convertir) and, against it, the panel of the chosen
 * task: one task shown at a time, the box of the messages at its bottom (step 11).
 *
 *   Editor.registerTool({id, label, group, onClick, hint?, icon?, task?, section?})
 *       Adds a command `label` to the panel: a row with an icon, the name and a
 *       sentence that explains it (the accessible name is `label` alone, the
 *       sentence is linked by aria-describedby). onClick(event) runs on click.
 *       The task is chosen from `group`: "Pages" -> Pages, "ajouter" -> Ajouter,
 *       "texte" and "scan" -> Corriger (sections "PDF de logiciel", "PDF scanné"),
 *       "Convertir" -> Convertir; any other group -> a task "Outils" created on
 *       demand. The sentence, the icon and the section come from the table TOOLS
 *       below by tool id, else from the optional fields (step 09 enrichment):
 *         hint     the sentence under the name (default: none);
 *         icon     the name of an icon of the set, without "i-" (default: "cube");
 *         task     "pages", "ajouter", "corriger", "formulaire", "structure",
 *                  "protection", "convertir" or "outils" (wins over the group);
 *         section  the title of the section inside the task.
 *       Returns the <button> (id "tool-" + id); a script may set its title,
 *       disabled and aria-pressed (aria-pressed="true" marks it in use).
 *   Editor.registerPanel({id, title, render, task?})
 *       Adds a panel titled `title` (a region, id "panel-" + id) to the panel of
 *       a task: "form" -> Formulaire, "structure" -> Structure and "protection" ->
 *       Protection (step 13, app/static/protection.js: password, permitted actions and
 *       watermark, written by POST /api/structure/write), where it is the
 *       whole content and its title the title of the task; "textedit" and "ocr"
 *       -> Corriger, under its commands; any other -> Outils, or `task` when given.
 *       render(container, Editor) is called once, the panel then listens to
 *       Editor.on("change"). Returns the container.
 *   Editor.panelLead(task)
 *       Step 29: a <div class="panel-lead"> of a module, under the header of the main panel
 *       of the task (before its help and its body), as the selector « Remplir | Préparer »
 *       of formprep.js; the same element at each call. A module hides the parts below by
 *       a shared mode of its own (formprep.js: #app-frame[data-formulaire]).
 *   Editor.state
 *       {doc, page, selection, zoom}: doc is GET /api/document (null when no
 *       document), page the displayed page (0 based), selection the selected page
 *       numbers, zoom the display factor (1 = 72 dpi).
 *   The column of the pages (step 12)
 *       #viewer holds #page-column: one .page-slot per page (data-page, 0 based), in
 *       the order of the document, each of the size of its page shown (turned) at the
 *       zoom, centred, separated by --page-gap. The slot of the current page
 *       (Editor.state.page) holds #page-image, the image a module places its layers on
 *       (offsetLeft and offsetTop: the slots are never positioned, so #viewer stays
 *       its offsetParent); the others hold an img.page-read, whose source is set only
 *       near the visible part of #viewer (16 page images at most). The current page
 *       follows the most visible page (the greatest height shown, the upper one on a
 *       tie), 150 ms after the scroll stops, without moving on the screen, and
 *       Editor.on("change") is called; not while a view of Editor.showPanelView is
 *       open, nor after a scroll the column made itself (zoom, operation, thumbnail,
 *       pill of a tool). A press on a reading page makes it current first, at its
 *       place (a view open is asked by Editor.mayLeaveView()), so that the mousedown,
 *       mouseup and click of the gesture reach #page-image and Editor.onPageClick
 *       gets the point of that page. A click on a thumbnail brings the top of its page
 *       to the top of the view. No function of Editor was added for the column.
 *   Editor.on("change", fn)
 *       fn(Editor.state) after any change of document, page, selection or zoom.
 *   Editor.refresh()
 *       Reloads the document description, thumbnails and page (call it after an
 *       operation). Returns a promise.
 *   Editor.onPageClick(fn)
 *       fn({page, x, y}) on a click on the displayed page. x and y are PDF points
 *       of the UNROTATED page, the space of page.get_text("words") and of the
 *       insertions of PyMuPDF: the derotation matrix given by the server per page
 *       is applied to the point clicked on the displayed (rotated) image.
 *   Editor.pickFile({accept, multiple})
 *       Native Windows dialog in the window (resolves to a path, or an array of
 *       paths when multiple); file input of the browser elsewhere (a File, or an
 *       array of File). null when cancelled.
 *   Editor.pickSavePath({suggested})
 *       Native save dialog in the window, which itself confirms overwriting;
 *       a text field in the page elsewhere. Resolves to a path, or null.
 *   Editor.notify(level, text, {banner, announce})
 *       Writes a message in the history « Messages », out of sight since 2026-12-23
 *       (#messages, role status): a line .message.<level> with the icon of its
 *       level, the text and the time (HH:MM), the most recent shown at the top and
 *       last in the document; level is "info", "success", "warning" or "error".
 *       A message of the same level and text as a line present replaces that line
 *       by a new one, which carries the count (« ×5 ») and the time of the last;
 *       time and count are not in the textContent of the line (attributes of its
 *       .msg-meta), its aria-label has them. A line never leaves by itself; the box
 *       keeps the last MAX_MESSAGES. Step 85: every message also shows in a banner at
 *       the top of the page area (#toast-slot .toast, never .message), MAX_BANNERS at
 *       most, gone after BANNER_MS, an error only once closed; and #message-live, the
 *       one live region of the messages, says it once. {banner: false} for a message the
 *       page shows elsewhere (the strip of a reading), {announce: false} for a share
 *       that goes on. Returns the line.
 *   Editor.api(path, {method, json, form, handle, quiet})
 *       Calls the local API with the launch token and resolves to the JSON reply.
 *       On an error reply it rejects with an Editor.ApiError {status, code,
 *       detail, data}; unless its code is in `handle` (or quiet is true) the
 *       French message of the code is shown first.
 *   Editor.native
 *       true inside the desktop window (pywebview), false in a browser.
 *   Editor.askClose(modified)
 *       Called by the window (app/window.py) when it is closed: the texts in progress of
 *       « Texte » (Editor.mayApplyTexts), then an input in progress are
 *       asked first (Editor.mayDropInput); then, with a change not saved, the question
 *       #close-dialog (Enregistrer, Ne pas enregistrer, Annuler); then
 *       pywebview.api.close_window() when the answer wants the window closed.
 *   A document that does not answer (step 31, no new function of Editor)
 *       Every Editor.api call and every page image (/api/document/page/...) is watched;
 *       one without a reply for 5 s shows #stuck-banner (role alert) at the top of #stage:
 *       « Attendre » hides it 10 s more, « Fermer de force » calls
 *       pywebview.api.restart_engine(token) (the window kills the engine process and starts
 *       a new one) and the page goes to the address it returns, whose fragment forced=1 shows
 *       « Le document a été fermé de force. » and the empty screen. A call the network refuses
 *       (engine dead) shows the banner with « Relancer » instead. A module needs nothing
 *       for it, as long as its calls go through Editor.api. A call no gesture of the user
 *       asked for (a reading in the background, step 33) passes {background: true}: the page
 *       answers while it runs, so it is not watched (a network refusal still stops the engine).
 *   Editor.holdInput({pending, ask}) / Editor.inputPending() / Editor.mayDropInput()
 *       Step 20: an input in progress outside the views of the panel (the case of
 *       « Texte ») is held by its module: pending() true while it would be lost, ask()
 *       resolves to true once it was validated or dropped (false: the gesture stops).
 *       mayDropInput() resolves to true when a gesture of the base or of a tool may drop
 *       every input in progress: each pending one asked, then the view (mayLeaveView).
 *   Editor.holdTexts({ask, pending}) / Editor.mayApplyTexts(cancel)
 *       Step 21: the cases of « Texte » stay open across pages and gestures; only saving,
 *       closing the window and replacing the document ask « Appliquer les textes en
 *       attente ? » (ask({cancel}) resolves to true when the gesture may go on). pending(),
 *       optional, is true while a text would be lost: the banner of step 31 says so (31/B05).
 *   Editor.callsAnswered()
 *       Step 33 (B27): a promise resolved once no call watched by the banner of step 31 (the
 *       calls of the user, not those {background: true}) waits for its reply; at once when
 *       none does. A call in the background waits for it before it leaves.
 *   Editor.goesOn()
 *       Step 84: told at each answer that shows a long work of the engine still running (the
 *       share of a reading of the text): the call that waits for that work, sent with {long: true},
 *       is late from that moment only, so #stuck-banner shows when the work gives no sign for 5 s,
 *       never while it goes on. Any other late call shows it as ever.
 *   Editor.setZoom(zoom, onePage) / Editor.showAt(page, top, left)
 *       Step 38: the zoom of the page (bounded to 0.1 to 8, the current page kept at its place,
 *       as the zoom buttons do); the view of a link followed, #viewer scrolled to top (and left
 *       unless null), the page made current at once and the scroll kept as the column's own.
 *       Another page than the current one asks an input in progress first, as a click on a
 *       thumbnail does: refused, nothing moves; nothing pending, the view is shown in the call.
 *       Step 95: with `onePage` true, one page per row whatever the width (Editor.state.onePage),
 *       until the next setZoom without it.
 *   Editor.on("open", fn)
 *       Step 33: fn() once another document is shown (opened, new, closed), after "change".
 *   Editor.watchCalls({before(path, opts), after(path, opts, data)})
 *       Step 21: told of every call that may change the document; before() resolving to
 *       false stops the call (input_kept, no message).
 *   Editor.ready
 *       Promise resolved once the page, the stored theme and every module script
 *       are loaded.
 *
 * Places of the base for the tools (step 09, for the next lots):
 *
 *   Editor.openTask(task) / Editor.currentTask()
 *       Shows the panel of a task (key as for registerTool `task`), as a click on
 *       its rail button does; the panel opens if it was hidden.
 *   Editor.setTaskBadge(task, n)
 *       A count on the rail button of the task (fields of Formulaire, pending
 *       redactions of Structure); 0, null or undefined removes it.
 *   Editor.showToolPill({name, hint, icon, onQuit, escape, content})
 *       The pill at the top of the page that announces the tool waiting for a
 *       gesture: icon, name in bold, short instruction, the optional nodes
 *       `content` (the commands of Cocher, say), then "Quitter" (Échap). "Quitter"
 *       calls onQuit(); Échap too, unless escape is false (when the tool already
 *       handles that key). Only one pill at a time: a new one replaces the
 *       previous, after calling the onQuit of the previous (one tool at a time);
 *       a tool that replaces its own pill hides it first. Returns the pill element.
 *   Editor.hideToolPill(pill?)
 *       Hides the pill (only if it is still `pill`, when given).
 *   Editor.quitTool()
 *       Makes the tool of the pill shown leave, as its « Quitter » or Échap does
 *       (« Préparer » of the task Formulaire lets go of any tool, step 30).
 *   Editor.showPanelView({task, title, hint, back, onBack, render})
 *       A temporary view that takes the place of the list of a task (formatting
 *       of a block, the chosen word): a header with a back button named after
 *       `back` (default: the name of the task), the title and the hint, a body
 *       and a footer. render(body, footer) fills them. The back button, a click
 *       on another task, or a new view call onBack(); view.close() goes back to
 *       the list without calling it. The back button and close() give the panel
 *       back the task and the open or closed state it had before the view.
 *       Optional role and label: the role and accessible name of the view (the
 *       formatting of a block is the toolbar "Mise en forme du texte"); adopt:
 *       an element (the section of a registered panel) moved into the body, and
 *       put back in its place when the view ends. Optional mayLeave(): asked by
 *       Editor.mayLeaveView() before a gesture of another tool takes the panel
 *       (it may ask a question); false keeps the view and its text. A view in
 *       place is asked the same way before a new one takes its place: refused,
 *       showPanelView returns null and the panel does not change.
 *       Optional askOnTask: a click on a task of the rail (the one of the view
 *       included) and the back button of the view ask mayLeave() too, for a view
 *       whose text does not stay on the page (the chosen word of Corriger le
 *       texte); refused, the task, the view and its text stay. Without it, a click
 *       on a task or the back button ends the view without asking (a « Texte »
 *       block and its formatting stay on the page). Editor.openTask() never asks.
 *       Returns {element, body, footer, close}, or null.
 *   Editor.mayLeaveView()
 *       true when the view in the panel, if any, may end now (its mayLeave()):
 *       the view then ends (its onBack). false: the view and its text stay, and
 *       the gesture that asked does nothing. A tool asks it at the start of a
 *       gesture that opens its own view, before it changes anything.
 *
 * Server side: routes in app/routes/ (see app/routes/__init__.py), operations by
 * app.engine.document.apply(name, fn, label), hooks by document.before_save(fn).
 * `name` is internal and never shown; `label` is the French wording of the
 * operation, the only one displayed (failure message, doc.undo_label and
 * doc.redo_label); without a label the page says a generic French message.
 */
(function () {
  "use strict";

  const params = new URLSearchParams(location.hash.slice(1));
  const token = params.get("token") || "";
  const ZOOM_STEPS = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4, 6, 8];
  const HEADER_PAIRS = { "btn-zoom-in": "btn-zoom-out", "btn-zoom-out": "btn-zoom-in",
                         "btn-undo": "btn-redo", "btn-redo": "btn-undo", "btn-zoom-reset": "btn-fit" };
  const THUMB_ZOOM = 0.2;
  const THEMES = ["clair", "sombre"];
  const SVG_NS = "http://www.w3.org/2000/svg";
  const $ = (id) => document.getElementById(id);
  const root = document.documentElement;

  const MESSAGES = {
    not_pdf: "Ce fichier n'est pas un PDF lisible.",
    file_not_found: "Ce fichier est introuvable.",
    file_unreadable: "Ce fichier ne peut pas être lu\u00a0: il est peut-être ouvert dans un autre programme, ou l'accès est refusé.",
    password_required: "Ce PDF demande un mot de passe.",
    wrong_password: "Mot de passe incorrect.",
    unsaved_changes: "Le document ouvert a des modifications non enregistrées\u00a0: enregistrez-les d'abord.",
    no_document: "Aucun document n'est ouvert.",
    no_such_page: "Cette page n'existe pas.",
    nothing_to_undo: "Rien à annuler.",
    nothing_to_redo: "Rien à rétablir.",
    needs_path: "Ce document n'a pas encore de fichier\u00a0: utilisez « Enregistrer sous ».",
    is_directory: "Ce chemin désigne un dossier\u00a0: indiquez un nom de fichier .pdf.",
    not_pdf_path: "Le nom du fichier doit se terminer par .pdf.",
    folder_not_found: "Le dossier de destination n'existe pas.",
    file_exists: "Ce fichier existe déjà.",
    would_remove_protection: "Le fichier extrait n'aura plus les restrictions de ce PDF.",
    protection_not_kept: "La protection de ce PDF n'a pas pu être gardée telle quelle. Le fichier d'origine est intact.",
    save_failed: "L'enregistrement a échoué\u00a0; le fichier d'origine est intact.",
    nothing_to_save: "Aucune modification à enregistrer.",
    would_invalidate_signature: "Enregistrer dans le fichier d'origine invalidera sa signature numérique.",
    operation_failed: "L'opération a échoué.",
    preferences_bad_request: "Ce thème n'existe pas\u00a0: choisissez le thème clair ou le thème sombre.",
    preferences_write_failed: "Le thème n'a pas pu être enregistré\u00a0: le fichier des préférences ne peut pas être écrit.",
    // step 19: the routes of the tools that correct the text refuse a text of the editor
    textlayer_editor_text: "Ce texte a été ajouté avec l'outil « Texte ». " +
      "Pour le retoucher, cliquez dessus sans autre outil actif.",
    forbidden: "Action refusée. Fermez puis relancez PurePDF.",
    network: "PurePDF ne répond plus. Fermez-le puis relancez-le.",
    // 31/B12: in the window the banner of a stopped engine offers « Relancer »: the message says the same
    network_native: "PurePDF ne répond plus\u00a0: cliquez sur « Relancer » dans le bandeau.",
  };

  // ---- the tasks of the rail and where each tool goes ------------------------------

  const TASKS = [
    { key: "pages", label: "Pages", icon: "pages", sections: ["Pages sélectionnées", "Document"],
      tip: "Glissez une vignette pour déplacer une page. Un clic droit sur une vignette propose «\u00a0Enregistrer dans un nouveau PDF\u00a0» et «\u00a0Insérer un PDF après cette page\u00a0»." },
    { key: "ajouter", label: "Ajouter", icon: "addc", hint: "Par-dessus la page, sans toucher au texte",
      tip: "Remplissez les champs d'un formulaire directement sur la page. Leur liste est dans «\u00a0Formulaire\u00a0»." },
    // step 88 (annoter.js): highlights, strike-outs and the pane « Commentaires »
    { key: "annoter", label: "Annoter", icon: "comment", hint: "Aucun commentaire dans ce document" },
    { key: "corriger", label: "Corriger", icon: "pencil", hint: "Choisissez l'outil, puis cliquez sur le texte",
      sections: ["PDF de logiciel", "PDF scanné"],
      tip: "Cliquez sur un mot\u00a0: il s'ouvre ici avec sa police, sa taille et sa couleur. Corrigez-le, puis cliquez sur «\u00a0Remplacer\u00a0»." },
    { key: "formulaire", label: "Formulaire", icon: "form", hint: "Les mêmes valeurs que sur la page",
      // panelTip: the help shown in the main panel, under its header (step 11), not above it
      panelTip: "Pour décocher une case ou un bouton radio, faites Ctrl+clic dessus, sur la page comme dans cette liste." },
    { key: "structure", label: "Structure", icon: "layers", hint: "Ce que contient le fichier" },
    { key: "protection", label: "Protection", icon: "lock", hint: "Mot de passe, actions permises et filigrane" },
    { key: "convertir", label: "Convertir", icon: "convert", hint: "Vers un PDF, ou depuis ce PDF",
      sections: ["Créer un PDF", "Exporter ce PDF"] },
  ];
  const OTHER_TASK = { key: "outils", label: "Outils", icon: "cube", hint: "Les autres commandes" };
  const GROUP_TASK = { Pages: "pages", ajouter: "ajouter", texte: "corriger", scan: "corriger", Convertir: "convertir" };
  const GROUP_SECTION = { texte: "PDF de logiciel", scan: "PDF scanné" };
  const PANEL_TASK = { form: "formulaire", structure: "structure", protection: "protection", textedit: "corriger", ocr: "corriger" };
  const MAIN_PANELS = ["form", "structure", "protection", "annoter"];

  // Sentence, icon, section and order of each known tool (sentences of the mock-up
  // B.html word for word).
  const TOOLS = {
    "rotate-left": { icon: "rotl", hint: "Un quart de tour vers la gauche", section: "Pages sélectionnées", order: 1 },
    "rotate-right": { icon: "rotr", hint: "Un quart de tour vers la droite", section: "Pages sélectionnées", order: 2 },
    "delete-pages": { icon: "trash", hint: "Le document garde toujours une page", section: "Pages sélectionnées", order: 4, danger: true, kbd: "Suppr" },
    "insert-pdf": { icon: "insert", hint: "Après la page affichée", section: "Document", order: 5 },
    "text": { icon: "text", hint: "Cliquez sur la page, saisissez, puis validez", order: 1 },
    "signature": { icon: "sign", hint: "Trois façons de signer", order: 2 },
    "cocher": { icon: "tick", hint: "Une case dessinée, sans champ à remplir", order: 3 },
    "textedit": { icon: "word", hint: "Un mot ou un montant, dans sa police", order: 1 },
    "richtext-line": { icon: "line", hint: "Une ligne, avec sa mise en forme", order: 2 },
    "richtext-paragraph": { icon: "para", hint: "Un titre, un paragraphe, un élément de liste", order: 3 },
    "ocr-recognise": { icon: "ocr", hint: "Rend le texte du scan sélectionnable, en français et en anglais", order: 1 },
    "ocr-fix": { icon: "scanfix", hint: "Remplace un mot dans l'image", order: 2 },
    "images-to-pdf": { icon: "imgs2pdf", hint: "Un PDF à partir d'une ou plusieurs images", section: "Créer un PDF", order: 1 },
    "pdf-to-images": { icon: "pdf2img", hint: "Les pages en images PNG", section: "Exporter ce PDF", order: 2 },
    "pdf-to-word": { icon: "pdf2word", hint: "Un document .docx, à la mise en page approximative", section: "Exporter ce PDF", order: 3 },
  };
  const LEVEL_ICON = { info: "info", success: "okc", warning: "alert", error: "alert" };

  class ApiError extends Error {
    constructor(status, data) {
      super((data && data.detail) || "HTTP " + status);
      this.status = status;
      this.code = (data && data.error) || (status === 403 ? "forbidden" : "http_" + status);
      this.detail = data && data.detail;
      this.data = data || {};
    }
  }

  const listeners = { change: [] };
  const clickHandlers = [];
  const state = { doc: null, page: 0, selection: [], zoom: 1, onePage: false };

  function messageFor(error) {
    if (error && error.code === "input_kept") return "";  // the user kept the input: nothing to say
    if (error && error.code === "operation_failed" && error.data.label) {
      return "L'opération « " + error.data.label + " » a échoué.";
    }
    const known = MESSAGES[error && error.code === "network" && isNative() ? "network_native" : error && error.code];
    if (known) return known;
    // a code the page does not translate (01/B08): one French sentence, never the detail of
    // the server (English, or « HTTP 500 »), which stays in the console
    console.warn("untranslated error:", error && error.code, error && error.message);
    return "Cette action n'a pas abouti. Réessayez.";
  }

  function icon(name, className) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "ic" + (className ? " " + className : ""));
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const MAX_MESSAGES = 50;
  const MAX_BANNERS = 3;
  const BANNER_MS = { info: 5000, success: 5000, warning: 8000 };  // an error stays until it is closed
  const BANNER_HELD_MS = 2000;  // left at least, once the mouse or the focus leaves
  const BANNER_FADE_MS = 300;   // the transition of .toast-leaving (app.css)
  const BANNER_TICK_MS = 250;
  const BANNER_TOP = 16;
  const ANNOUNCE_MS = 1500;
  const LEVEL_NAME = { info: "Information", success: "Réussite", warning: "Avertissement", error: "Erreur" };

  function clock() {
    const now = new Date();
    return String(now.getHours()).padStart(2, "0") + ":" + String(now.getMinutes()).padStart(2, "0");
  }

  // ---- step 85: the banners of the messages, at the top of the page area ------------------
  // The most recent under the others. One clock for all of them: the mouse or the focus on one
  // holds every one, so that none moves under the mouse; so does a page area nobody sees (the
  // presentation, a minimised window).

  const bannerSlot = $("toast-slot");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  let bannerClock = null;
  let focusBefore = null;  // what had the focus before it came to a banner

  const banners = () => [...bannerSlot.children].filter((b) => !b.matches(".toast-leaving, .toast-gone"));
  const bannerInUse = (b) => b.matches(":hover") || b.contains(document.activeElement);

  // The room of a banner gone above the one under the mouse (.toast-gone) stays until the mouse
  // leaves: a click falls on the banner aimed at.
  const underMouse = () => banners().find((b) => b.matches(":hover"));
  function closeRooms() {
    if (!underMouse()) for (const room of bannerSlot.querySelectorAll(":scope > .toast-gone")) room.remove();
  }

  // The focus is never lost with the banner that held it: the next banner, else where it was.
  function removeBanner(banner, fade) {
    if (banner.contains(document.activeElement)) {
      const near = banners();
      const i = near.indexOf(banner);
      const next = near[i + 1] || near[i - 1];
      const back = next ? next.querySelector("button") : focusBefore;
      if (back && back.isConnected) back.focus({ preventScroll: true });
      if (banner.contains(document.activeElement)) focusViewer();
    }
    const aimed = underMouse();
    if (aimed && aimed !== banner && banner.compareDocumentPosition(aimed) & Node.DOCUMENT_POSITION_FOLLOWING) {
      banner.classList.add("toast-gone");
      return;
    }
    if (!fade || calm.matches) { banner.remove(); closeRooms(); return; }
    banner.classList.add("toast-leaving");
    setTimeout(() => { banner.remove(); closeRooms(); }, BANNER_FADE_MS);
  }

  function tickBanners() {
    const now = performance.now();
    const held = document.hidden || !bannerSlot.getClientRects().length || banners().some(bannerInUse);
    for (const banner of banners()) {
      if (held) banner.e85Until = Math.max(banner.e85Until, now + BANNER_HELD_MS);
      else if (now >= banner.e85Until) removeBanner(banner, true);
    }
    if (banners().some((b) => b.e85Until < Infinity)) return;
    clearInterval(bannerClock);
    bannerClock = null;
  }

  function showBanner(lvl, words) {
    if (!underMouse()) for (const old of bannerSlot.querySelectorAll(":scope > .toast-leaving")) old.remove();
    closeRooms();
    const shown = banners();
    let banner = shown.find((b) => b.classList.contains(lvl) && b.e85Text === words);
    if (banner) {
      banner.e85Count += 1;
      banner.dataset.count = "×" + banner.e85Count;
    } else {
      // MAX_BANNERS at most, and one more for a message under errors nobody has closed yet
      while (shown.length >= MAX_BANNERS) {
        // the oldest leaves, never an error for a message that is not one: that one comes under them
        const others = shown.filter((b) => !b.classList.contains("error"));
        const oldest = (list) => list.find((b) => !bannerInUse(b)) || list[0];
        const leaving = others.length ? oldest(others) : lvl === "error" ? oldest(shown) : null;
        if (!leaving) break;
        shown.splice(shown.indexOf(leaving), 1);
        removeBanner(leaving, false);
      }
      banner = el("div", "toast " + lvl);
      banner.setAttribute("role", "group");
      banner.setAttribute("aria-label", LEVEL_NAME[lvl]);
      banner.e85Text = words;
      banner.e85Count = 1;
      const close = el("button", "toast-x");
      close.type = "button";
      close.title = "Fermer le message";
      close.setAttribute("aria-label", "Fermer le message");
      close.append(icon("x"));
      close.addEventListener("click", () => removeBanner(banner, true));
      banner.append(icon(lvl === "success" ? "ok" : LEVEL_ICON[lvl]), el("span", "", words), close);
      bannerSlot.appendChild(banner);
    }
    banner.e85Until = performance.now() + (BANNER_MS[lvl] || Infinity);
    placeBanners();
    if (BANNER_MS[lvl] && !bannerClock) bannerClock = setInterval(tickBanners, BANNER_TICK_MS);
  }

  // a press on a banner takes no focus: a text being typed goes on
  bannerSlot.addEventListener("mousedown", (e) => e.preventDefault());
  bannerSlot.addEventListener("focusin", (e) => {
    if (!bannerSlot.contains(e.relatedTarget)) focusBefore = e.relatedTarget;
  });
  bannerSlot.addEventListener("mouseout", () => setTimeout(closeRooms, 0));
  // the wheel over a banner is for the document under it: scroll, or zoom with Ctrl (finition.js)
  bannerSlot.addEventListener("wheel", (e) => {
    if (e.ctrlKey) { $("viewer").dispatchEvent(new WheelEvent("wheel", e)); return; }
    const unit = e.deltaMode === 1 ? 40 : e.deltaMode === 2 ? $("viewer").clientHeight : 1;
    $("viewer").scrollBy({ left: e.deltaX * unit, top: e.deltaY * unit, behavior: "instant" });
  }, { passive: true });
  // Échap closes the banner that has the focus, and nothing else: heard before every tool
  window.addEventListener("keydown", (e) => {
    const banner = e.key === "Escape" && e.target instanceof Element && e.target.closest("#toast-slot .toast");
    if (!banner) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    removeBanner(banner, true);
  }, true);

  // Under whatever already sits at the top of the page area where the banners would lie: the tool
  // in use, « Rechercher », the document that does not answer, the strips and the proposal of the
  // reading. Placed again when one of them comes, leaves, moves or changes its size.
  const TOP_PIECES = ".float.ctx, #stuck-banner, [id^=e84-], #scanedit-analysis";
  const topPieces = () => [...$("stage").children].filter((p) => p.matches(TOP_PIECES));

  function placeBanners() {
    if (!bannerSlot.firstElementChild) return;
    const stage = $("stage").getBoundingClientRect();
    const own = bannerSlot.getBoundingClientRect();
    let top = BANNER_TOP;
    for (const piece of topPieces()) {
      const r = piece.getBoundingClientRect();
      if (!r.height || r.right <= own.left || r.left >= own.right || piece.classList.contains("find-low")) continue;
      top = Math.max(top, r.bottom - stage.top + 8);
    }
    bannerSlot.style.top = top + "px";
  }

  const topMoved = new MutationObserver(placeBanners);
  const topSized = new ResizeObserver(placeBanners);
  function watchTop() {
    for (const piece of topPieces()) {
      topMoved.observe(piece, { attributes: true, attributeFilter: ["class", "style", "hidden"] });
      topSized.observe(piece);
    }
    placeBanners();
  }
  topSized.observe($("stage"));
  new MutationObserver(watchTop).observe($("stage"), { childList: true });
  watchTop();

  // Said once to a screen reader, whether or not a banner shows it.
  function announce(lvl, words) {
    const line = el("div", "", LEVEL_NAME[lvl] + "\u00a0: " + words);
    $("message-live").appendChild(line);
    setTimeout(() => line.remove(), ANNOUNCE_MS);
  }

  function notify(level, text, { banner = true, announce: said = true } = {}) {
    if (text === "") return null;  // messageFor of a gesture the user stopped (input_kept)
    const box = $("messages");
    // an own key only: « constructor » or « toString » is not a level (11/B01)
    const lvl = Object.hasOwn(LEVEL_ICON, level) ? level : "info";
    // any text as text: a value String() cannot convert (no prototype) gives its tag (11/B06)
    let words;
    try { words = String(text); } catch (e) { words = Object.prototype.toString.call(text); }
    let count = 1;
    // a repetition: the line present leaves, a new one (at the top) carries the count
    for (const line of box.querySelectorAll(":scope > .message")) {
      if (line.classList.contains(lvl) && line.e11Text === words) {
        count = (line.e11Count || 1) + 1;
        line.remove();
        break;
      }
    }
    const item = el("div", "message " + lvl);
    item.setAttribute("role", "note");
    item.e11Text = words;
    item.e11Count = count;
    const time = clock();
    const meta = el("span", "msg-meta");
    meta.setAttribute("aria-hidden", "true");
    meta.dataset.time = time;
    if (count > 1) meta.dataset.count = "×" + count;
    item.dataset.time = time;
    item.dataset.count = String(count);
    item.setAttribute("aria-label", LEVEL_NAME[lvl] + "\u00a0: " + words
      + (count > 1 ? ", ×" + count + " (" + count + " fois)" : "") + ", " + time);
    item.append(icon(LEVEL_ICON[lvl]), el("span", "", words), meta);
    box.appendChild(item);
    while (box.querySelectorAll(":scope > .message").length > MAX_MESSAGES) {
      box.querySelector(":scope > .message").remove();
    }
    if (banner) showBanner(lvl, words);
    if (said) announce(lvl, words);
    return item;
  }

  // Step 20 (B24, B25): every call that may change the document goes through api(), and the
  // reload that follows drops any input in progress (the case of « Texte », the field of
  // « Corriger le texte » or of « Corriger le scan », a zone of « Modifier la ligne »), whichever
  // module made it. So api() asks that input first (mayChangeDocument), before the call leaves;
  // refused, the call is not made and rejects with the code input_kept, which shows no message.
  // Not asked: a GET, a route of KEEPS_DOC (it does not change the document, or its caller has
  // asked already: open, undo, redo), and a call made by the input itself (opts.own: its own
  // « Valider », « Remplacer », « Supprimer »).
  const KEEPS_DOC = new Set([
    "/api/document/open-file", "/api/document/open-path", "/api/blank", "/api/document/close", "/api/document/save",
    "/api/document/undo", "/api/document/redo", "/api/preferences", "/api/fenetre/volets",
    "/api/textedit/locate", "/api/ocr/locate", "/api/ocr/scan-word", "/api/cocher/find",
    "/api/textlayer/list", "/api/textlayer/hidden", "/api/richtext/analyze",
    "/api/overlay/image-file", "/api/overlay/image-path",
    "/api/pages/extract", "/api/convert/pdf-to-images",
    "/api/convert/pdf-to-word",
    "/api/selection/save-image", "/api/selection/save-table",
    "/api/annoter/private/open", "/api/annoter/settings",   // step 88: a reading, a preference
    "/api/tableaux/stop",   // step 91: ends a reading
    "/api/imprimer/imprimante", "/api/imprimer/proprietes", "/api/imprimer/apercu", "/api/imprimer/start", "/api/imprimer/cancel",
  ]);
  const INPUT_KEPT = "input_kept";

  async function mayChangeDocument() {
    // a question on the screen first gets its answer (its « Valider » is a call of its own)
    while (inputAsked) { try { await inputAsked; } catch (e) { /* asked again below */ } }
    if (!inputPending() && !(view && view.mayLeave)) return true;
    return mayDropInput(true);
  }

  // Step 21: the calls that replace the open document by another one ask the question of the
  // texts in progress first (mayApplyTexts, with « Annuler »), whoever makes them.
  const REPLACES_DOC = new Set(["/api/document/open-file", "/api/document/open-path", "/api/blank",
                                "/api/document/close", "/api/convert/images-to-pdf"]);

  // Step 21: a module may watch the calls that change the document (Editor.watchCalls):
  // before(path, opts) resolves to false to stop the call (it rejects with input_kept, no
  // message), after(path, opts, data) is told of each call that succeeded, before its caller
  // reads the reply. The pages of the cases of « Texte » follow their page by them (overlay.js).
  const watchers = [];
  function watchCalls(w) {
    if (w && (typeof w.before === "function" || typeof w.after === "function")) watchers.push(w);
  }

  // calls that change the document still running: the undo and the redo wait for them (05/B09)
  let changing = 0;
  let posting = 0;  // every call but the readings, undo and save included (askClose)

  // ---- step 31: a document that does not answer ------------------------------------
  // A call (Editor.api, or a page image /api/document/page/... not loaded yet) without a reply
  // for STUCK_MS shows #stuck-banner at the top of the page area: « Le document ne répond plus
  // depuis N s. », « Attendre » (hidden for WAIT_AGAIN_MS more) and « Fermer de force » (the
  // window kills the engine and starts a new one, pywebview.api.restart_engine, then the page
  // goes to its address). A call the network refuses shows it at once in the mode « arrêté »:
  // no « Attendre », « Relancer » does the same. In a browser (no native API) the banner says
  // to start the editor again, with « Attendre » only. The banner leaves by itself once no call
  // is late any more; it never takes the focus.
  const STUCK_MS = 5000;
  const WAIT_AGAIN_MS = 10000;
  const pendingCalls = new Map();  // call number -> time it left
  let callCount = 0;
  let stopped = false;  // a call was refused by the network: the engine is gone
  let quietUntil = 0;   // « Attendre » hides the banner until then
  let restarting = false;
  const IMAGE_PREFIX = "/api/document/page/";

  // step 84: a call that waits for a long work of the engine ({long: true}, the reading of a scan) is
  // late only counted from the last word of that work (goesOn); the other calls count as ever
  const longCalls = new Set();
  let lastWord = 0;
  function goesOn() {
    lastWord = Date.now();
  }

  // step 33 (B27): the calls in the background wait for these before they leave
  const answeredWaiters = [];
  function callsAnswered() {
    if (!pendingCalls.size) return Promise.resolve();
    return new Promise((resolve) => answeredWaiters.push(resolve));
  }

  function engineStopped() {
    stopped = true;
    updateStuck();
  }

  function engineAnswered() {
    if (!stopped) return;
    stopped = false;
    updateStuck();
  }

  // the oldest call without a reply: of Editor.api, and of the page images seen not loaded by
  // the checks of every second (a lazy image out of view is never asked, so it does not count)
  function oldestCall(now) {
    let oldest = null;
    for (const [call, sent] of pendingCalls) {
      const at = longCalls.has(call) ? Math.max(sent, lastWord) : sent;
      if (oldest === null || at < oldest) oldest = at;
    }
    for (const img of document.querySelectorAll("img")) {
      const src = img.getAttribute("src") || "";
      if (!src.startsWith(IMAGE_PREFIX) || img.complete) { img.e31Src = null; continue; }
      if (img.loading === "lazy") {
        const r = img.getBoundingClientRect();
        // a lazy image nobody sees (out of view, or the thumbnails of a folded pane, visibility
        // hidden, which the iframe of a tab may never ask) is not waited for, and its count
        // starts again once it is seen (2026-12-11)
        const unseen = !r.width || !r.height || r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth ||
          (img.checkVisibility && !img.checkVisibility({ visibilityProperty: true, opacityProperty: true }));
        if (unseen) { img.e31Src = null; continue; }
      }
      if (img.e31Src !== src) { img.e31Src = src; img.e31Seen = now; }
      if (oldest === null || img.e31Seen < oldest) oldest = img.e31Seen;
    }
    return oldest;
  }

  function updateStuck() {
    const banner = $("stuck-banner");
    if (!banner || restarting) return;
    const now = Date.now();
    const oldest = oldestCall(now);
    alignStuck(oldest === null ? null : now - oldest);
    const late = oldest !== null && now - oldest >= STUCK_MS;
    if (!late) quietUntil = 0;
    const show = stopped || (late && now >= quietUntil);
    if (!show) { hideStuck(); return; }
    const native = isNative();
    const seconds = $("stuck-seconds");
    $("stuck-late").hidden = stopped;
    $("stuck-stopped").hidden = !stopped;
    if (!stopped) {
      const n = String(Math.floor((now - oldest) / 1000));
      if (seconds.textContent !== n) seconds.textContent = n;
    }
    // 31/B05: what the page alone holds (a text of « Texte », an input in progress) is lost too
    $("stuck-loss").hidden = !(state.doc && (state.doc.modified || textsPending() || inputPending()));
    $("stuck-browser").hidden = native;
    $("stuck-wait").hidden = stopped;
    $("stuck-force").hidden = !native || stopped;
    $("stuck-restart").hidden = !native || !stopped;
    placeStuck(banner);
    banner.hidden = false;
  }

  // 31/B09: the pills at the top of the page area (the tool in use and its « Quitter », the bar
  // of « Rechercher ») stay visible and reachable: the banner is drawn under the lowest of them
  function placeStuck(banner) {
    let top = 10;
    for (const pill of document.querySelectorAll("#stage > .float.ctx")) {
      if (!pill.hidden && pill.getClientRects().length) top = Math.max(top, pill.offsetTop + pill.offsetHeight + 8);
    }
    banner.style.top = top + "px";
  }

  function waitLonger() {
    quietUntil = Date.now() + WAIT_AGAIN_MS;
    hideStuck();
  }

  // 31/B08: every way the banner hides (« Attendre », the late call answered) gives the focus it
  // held back to the element that had it before it entered the banner, or else to the page area,
  // never to <body>
  let beforeBanner = null;
  function hideStuck() {
    const banner = $("stuck-banner");
    if (banner.hidden) return;
    const inside = banner.contains(document.activeElement);
    banner.hidden = true;
    if (!inside) return;
    const back = beforeBanner;
    beforeBanner = null;
    if (back && back.isConnected && back.getClientRects().length) back.focus({ preventScroll: true });
    if (document.activeElement !== back) focusViewer();
  }

  // « Fermer de force » and « Relancer »: the window kills the engine and starts a new one, then
  // the page loads from it (forced=1 in the fragment: the message below, the empty screen)
  async function forceClose() {
    if (!isNative() || restarting) return;
    restarting = true;
    for (const b of $("stuck-banner").querySelectorAll("button")) b.disabled = true;
    try {
      const address = await window.pywebview.api.restart_engine(token);
      location.replace(address);
    } catch (e) {
      restarting = false;
      for (const b of $("stuck-banner").querySelectorAll("button")) b.disabled = false;
      notify("error", "Le document n'a pas pu être fermé de force. Fermez PurePDF puis relancez-le.");
    }
  }

  setInterval(updateStuck, 1000);

  // 31/B07: the tick of every second runs at its own phase; while a call is late, one more check
  // falls just after each whole second counted from that call (the 5 s of the banner, then
  // « depuis N s »), so the count is never more than a moment behind the clock
  let stuckAligned = null;
  function alignStuck(elapsed) {
    clearTimeout(stuckAligned);
    stuckAligned = null;
    if (elapsed === null || stopped) return;
    const wait = elapsed < STUCK_MS ? STUCK_MS - elapsed : 1000 - (elapsed % 1000);
    stuckAligned = setTimeout(updateStuck, wait + 15);
  }

  async function api(path, opts = {}) {
    const init = { method: opts.method || (opts.json || opts.form ? "POST" : "GET"),
                   headers: { "X-Editor-Token": token } };
    const kept = () => new ApiError(0, { error: INPUT_KEPT, detail: "Opération non faite\u00a0: la saisie en cours est gardée." });
    // counted from here, before the checks below (input in progress, watchers that may write what
    // they still hold): an undo or a redo pressed meanwhile waits for this call too (fix B05)
    const changes = init.method !== "GET" && !KEEPS_DOC.has(path);
    if (changes) changing += 1;
    if (init.method !== "GET") posting += 1;
    try {
      if (init.method !== "GET" && REPLACES_DOC.has(path) && !(await mayApplyTexts(true))) throw kept();
      if (init.method !== "GET" && !opts.own && !KEEPS_DOC.has(path) && !(await mayChangeDocument())) {
        throw kept();
      }
      if (init.method !== "GET") {
        for (const w of watchers) {
          let ok = true;
          try { ok = !w.before || (await w.before(path, opts)) !== false; } catch (e) { console.error(e); ok = false; }
          if (!ok) throw kept();
        }
      }
      if (opts.json !== undefined) {
        init.headers["Content-Type"] = "application/json";
        init.body = JSON.stringify(opts.json);
      } else if (opts.form) {
        init.body = opts.form;
      }
    } catch (e) {
      if (changes) changing -= 1;
      if (init.method !== "GET") posting -= 1;
      throw e;
    }
    let response;
    let data = null;
    // step 31: every call is watched until its reply is read (the banner of a document that
    // does not answer); a call the network refuses says the engine is stopped
    const call = ++callCount;
    // a call in the background (step 33, B26: the OCR of a scan, its tables) may take long
    // while the page answers: it never says that the document does not answer
    if (!opts.background) pendingCalls.set(call, Date.now());
    if (opts.long) longCalls.add(call);
    try {
      try {
        response = await fetch(path, init);
      } catch (e) {
        const err = new ApiError(0, { error: "network", detail: String(e) });
        engineStopped();
        if (!opts.quiet) notify("error", messageFor(err));
        throw err;
      }
      try { data = await response.json(); } catch (e) { data = null; }
    } finally {
      pendingCalls.delete(call);
      longCalls.delete(call);
      if (!pendingCalls.size) for (const resolve of answeredWaiters.splice(0)) resolve();
      if (changes) changing -= 1;
      if (init.method !== "GET") posting -= 1;
    }
    engineAnswered();
    if (!response.ok) {
      const err = new ApiError(response.status, data);
      if (!opts.quiet && !(opts.handle || []).includes(err.code)) notify("error", messageFor(err));
      throw err;
    }
    if (init.method !== "GET") {
      for (const w of watchers) {
        try { if (w.after) w.after(path, opts, data); } catch (e) { console.error(e); }
      }
    }
    return data;
  }

  // ---- theme: read from the local server before the first paint -------------------
  // The page is not painted while <html> has no data-theme (app.css); the stored
  // theme is asked first thing, with the default "clair" when the server does not
  // answer quickly or the file is missing.

  function applyTheme(theme) {
    root.dataset.theme = THEMES.includes(theme) ? theme : "clair";
  }

  // A theme chosen by a click before the stored one is read wins (B32 of step 09): its write is
  // the last one, so the read that answers late carries an older theme and is not applied.
  let themeChosen = false;
  const themeLoaded = (async () => {
    const fallback = setTimeout(() => { if (!root.dataset.theme) applyTheme("clair"); }, 1500);
    try {
      const prefs = await api("/api/preferences", { quiet: true });
      if (!themeChosen) applyTheme(prefs && prefs.theme);
    } catch (e) {
      if (!root.dataset.theme) applyTheme("clair");
    } finally {
      clearTimeout(fallback);
    }
  })();

  // The writes of the theme go one after the other: the server may handle two PUT
  // sent together in any order, so a click while a write is on its way only records
  // the theme wanted, and the last one asked is written once the write ends.
  let themeWriting = null;
  let themeWanted = null;

  function toggleTheme() {
    const theme = root.dataset.theme === "sombre" ? "clair" : "sombre";
    themeChosen = true;
    applyTheme(theme);
    themeWanted = theme;
    if (!themeWriting) {
      themeWriting = (async () => {
        while (themeWanted) {
          const next = themeWanted;
          themeWanted = null;
          try {
            await api("/api/preferences", { method: "PUT", json: { theme: next } });
          } catch (e) { /* message already shown; the theme stays for this session */ }
        }
        themeWriting = null;
      })();
    }
    return themeWriting;
  }

  function emit(name) {
    for (const fn of listeners[name] || []) {
      try { fn(state); } catch (e) { console.error(e); }
    }
  }

  function on(name, fn) {
    (listeners[name] = listeners[name] || []).push(fn);
  }

  // Step 42: the address of the column and of a thumbnail carries the revision of its page
  // (page_rev) alone, without that of the document: the server renders the page that carries it
  // now, whatever its rank, and refuses it (stale_revision) when no page carries it any more. A
  // page keeps its address, and its image, as long as its revision and the zoom do not change
  // (imageKey), after a move too: see « images kept in memory » below.
  function pageRevision(pageNo) {
    const revs = state.doc && state.doc.page_revisions;
    return revs && revs[pageNo] !== undefined && revs[pageNo] !== null ? revs[pageNo] : null;
  }

  // Editor.imageUrl, read by print.js and the modules, keeps its form of before (rev only): an
  // address rebuilt at another rev (tests of step 17) stays an address of the document. The column
  // and the thumbnails ask with `withPage` (rev only when the page has no revision).
  function imageUrl(pageNo, zoom, withPage) {
    const rev = state.doc ? state.doc.revision : 0;
    const pageRev = withPage ? pageRevision(pageNo) : null;
    return "/api/document/page/" + pageNo + ".png?zoom=" + zoom.toFixed(4) +
      (pageRev === null ? "&rev=" + rev : "&page_rev=" + pageRev) +
      "&token=" + encodeURIComponent(token);
  }

  // What an image of page pageNo at zoom shows: the revision of its page (that of the document
  // when the page has none) and the zoom asked, device pixels included. Never the same for two
  // contents: a page revision never repeats in the process of the server, across documents too.
  function imageKey(pageNo, zoom) {
    const pageRev = pageRevision(pageNo);
    return (pageRev === null ? "d" + (state.doc ? state.doc.revision : 0) : String(pageRev)) +
      "@" + zoom.toFixed(4);
  }

  // ---- decoration of the static buttons: icons of the set --------------------------

  function decorate() {
    for (const button of document.querySelectorAll("button[data-icon]")) {
      const name = button.dataset.icon;
      if (button.classList.contains("icon")) {
        // icon only: the label stays as hidden text, the accessible name
        const label = el("span", "sr-only", button.textContent.trim());
        button.textContent = "";
        button.append(icon(name), label);
      } else if (button.classList.contains("zb")) {
        button.textContent = "";
        button.append(icon(name));
      } else if (button.id === "btn-fit") {
        const label = el("span", "fit-l", button.textContent.trim());
        button.textContent = "";
        button.append(icon(name), label);
      } else {
        button.prepend(icon(name));
      }
    }
    const dot = el("i", "dot");
    dot.id = "save-dot";
    dot.title = "Modifications non enregistrées";
    dot.setAttribute("aria-hidden", "true");
    dot.hidden = true;
    $("btn-save").appendChild(dot);
  }

  // ---- rail and panel ---------------------------------------------------------------

  const tasks = new Map();      // key -> {def, button, cmds (element), sections: Map, badge}
  let current = null;
  let view = null;              // the temporary view of the panel, if any

  function taskDef(key) {
    return TASKS.find((t) => t.key === key) || (key === OTHER_TASK.key ? OTHER_TASK : null);
  }

  function ensureTask(key) {
    if (tasks.has(key)) return tasks.get(key);
    const def = taskDef(key) || OTHER_TASK;
    if (tasks.has(def.key)) return tasks.get(def.key);
    const button = el("button", "task");
    button.type = "button";
    button.id = "task-" + def.key;
    button.dataset.task = def.key;
    button.setAttribute("aria-pressed", "false");
    button.setAttribute("aria-controls", "side");
    button.title = def.label;
    const badge = el("span", "n");
    badge.setAttribute("aria-hidden", "true");
    badge.hidden = true;
    button.append(icon(def.icon), document.createTextNode(def.label), badge);
    // a view that loses its text when the task changes (askOnTask) is asked first: refused,
    // the task, the view and its text stay as they were (step 10)
    button.addEventListener("click", () => {
      if (view && view.askOnTask && !mayLeaveView()) return;
      openTask(def.key);
    });
    $("rail").insertBefore(button, $("rail").querySelector(".grow"));

    const cmds = el("div", "task-cmds task-off");
    cmds.dataset.task = def.key;
    $("extra-tools").appendChild(cmds);
    const sections = new Map();
    for (const title of def.sections || []) sections.set(title, null);
    const task = { def, button, cmds, sections, badge, tip: null, panels: [] };
    if (def.tip) {
      task.tip = el("div", "tip");
      task.tip.append(icon("bulb"), el("span", "", def.tip));
      cmds.appendChild(task.tip);
    }
    tasks.set(def.key, task);
    return task;
  }

  // The list of a section: created on first use, in the order of the task's sections.
  function sectionList(task, title) {
    if (!title) {
      let list = task.cmds.querySelector(":scope > .sec-list[data-section='']");
      if (!list) {
        list = el("div", "sec-list");
        list.dataset.section = "";
        task.cmds.insertBefore(list, task.cmds.firstChild);
      }
      return list;
    }
    if (task.sections.get(title)) return task.sections.get(title);
    const wrap = el("div", "sec-list");
    wrap.dataset.section = title;
    wrap.appendChild(el("h3", "cap sec", title));
    const order = [...task.sections.keys()];
    if (!order.includes(title)) order.push(title);
    task.sections.set(title, wrap);
    // before the first existing section that comes later, else before the tip
    const later = order.slice(order.indexOf(title) + 1).map((t) => task.sections.get(t)).find(Boolean);
    task.cmds.insertBefore(wrap, later || task.tip || null);
    return wrap;
  }

  function pagesHint() {
    if (!state.doc) return "Aucun document ouvert";
    const sel = state.selection;
    if (sel.length <= 1) return "1 page sélectionnée";
    const numbers = sel.map((n) => String(n + 1));
    return sel.length + " pages sélectionnées : " + numbers.slice(0, -1).join(", ") + " et " + numbers[numbers.length - 1];
  }

  function renderPanelHead() {
    const task = tasks.get(current);
    if (!task) return;
    const main = task.panels.find((p) => p.main);
    $("task-head").hidden = !!main;
    $("task-title").textContent = task.def.label;
    $("task-hint").textContent = task.def.key === "pages" ? pagesHint() : (task.def.hint || "");
    const empty = $("task-empty");
    if (empty) empty.hidden = !!(task.cmds.querySelector(".cmd") || task.panels.length);
  }

  function openTask(key) {
    const task = tasks.get(key) || ensureTask(key);
    // a click on a task, the one of the view included, ends the view (its list comes back)
    if (view) leaveView(true);
    current = task.def.key;
    for (const t of tasks.values()) {
      const on = t === task;
      t.button.setAttribute("aria-pressed", on ? "true" : "false");
      t.button.classList.toggle("is-on", on);
      t.cmds.classList.toggle("task-off", !on);
      for (const p of t.panels) p.section.classList.toggle("task-off", !on);
    }
    setPanelOpen(true);
    renderPanelHead();
    emit("task");  // the cases of « Texte » are shown in the task Ajouter only (step 21)
  }

  // The button "Fermer le panneau" of the header of a task or a view (mock-up .ph button.tb.icon):
  // since step 67 an arrow towards the right edge, where the panel folds (volets.js).
  function panelCloseButton() {
    const button = el("button", "tb icon panel-close");
    button.type = "button";
    button.title = "Fermer le panneau";
    button.setAttribute("aria-label", "Fermer le panneau");
    button.append(icon("chevr"), el("span", "sr-only", "Fermer le panneau"));
    return button;
  }

  function setPanelOpen(open) {
    $("app-frame").dataset.volet = open ? "ouvert" : "ferme";
  }

  function setTaskBadge(key, n) {
    const task = tasks.get(key);
    if (!task) return;
    const count = Number(n) || 0;
    task.badge.hidden = count <= 0;
    task.badge.textContent = count > 0 ? String(count) : "";
  }

  // restore: true when the view ends by itself (its back button, close()): the
  // panel goes back to the task and the open or closed state it had before the
  // view; a click on another task (openTask) or a new view keep theirs.
  function leaveView(callBack, restore) {
    if (!view) return;
    const old = view;
    view = null;
    if (old.adopted) {
      const { node, parent, next } = old.adopted;
      if (next && next.parentNode === parent) parent.insertBefore(node, next);
      else parent.appendChild(node);
    }
    const slot = $("panel-slot");
    slot.hidden = true;
    slot.textContent = "";
    slot.removeAttribute("role");
    slot.removeAttribute("aria-label");
    slot.setAttribute("aria-labelledby", "panel-slot-title");
    $("task-view").hidden = false;
    if (restore && old.before) {
      if (old.before.task && old.before.task !== current && tasks.has(old.before.task)) openTask(old.before.task);
      setPanelOpen(old.before.open);
    }
    if (callBack && old.onBack) {
      try { old.onBack(); } catch (e) { console.error(e); }
    }
  }

  // A gesture of another tool that would end the view asks it first (its mayLeave, which
  // may ask a question): false, the view and its text stay and the gesture is not done;
  // true, the view ends now (its onBack), so that the question is asked once per gesture
  // even when the new view comes after an await of the tool (B43).
  function mayLeaveView() {
    if (!view) return true;
    let ok = true;
    if (view.mayLeave) {
      try { ok = view.mayLeave() !== false; } catch (e) { console.error(e); ok = true; }
    }
    if (ok && view) leaveView(true);
    return ok;
  }

  // ---- an input in progress is never dropped without a question (step 20) ------------------
  //
  // The one place that decides whether a gesture may drop an input in progress: a text typed or
  // changed and not yet validated (the case of « Texte », the field of « Corriger le texte » or
  // of « Corriger le scan », a zone of « Modifier la ligne »). An input outside the views of the
  // panel (the case of « Texte », which stays on the page) is held by its module with
  // Editor.holdInput({pending, ask}); an input in a view is asked by the view's mayLeave
  // (Editor.mayLeaveView). Every gesture of the base that would drop one goes through
  // leaveInput(): the change of page (a thumbnail, a press on another page), the opening of
  // another document (« Ouvrir », Ctrl+O, a drop, a file given by the window), « Annuler » and
  // « Rétablir » and their keys, the closing of the window (askClose). A tool gesture of a module
  // that would drop an input (pages.js, its operations) awaits Editor.mayDropInput() first, and
  // every call that changes the document is asked by api() itself (mayChangeDocument, B24).
  // Nothing pending: the gesture is done at once, as before (the view may still ask).
  const inputs = [];   // {pending(), ask()}: ask resolves to true when the gesture may go on
  let inputAsked = null;

  function holdInput(guard) {
    if (guard && typeof guard.pending === "function" && typeof guard.ask === "function") inputs.push(guard);
  }

  function inputPending() {
    return inputs.some((g) => { try { return !!g.pending(); } catch (e) { console.error(e); return false; } });
  }

  // Resolves to true when the gesture may go on: each input pending has been asked (and was
  // validated or dropped), then the view of the panel, if any, may end. A gesture made while a
  // question is on the screen does nothing. With `keep` (the closing of the window, whose
  // question of saving may still keep it open), the view is asked but not ended. `how` is given
  // to each guard's ask(): {validate: false} when validating the input would make the gesture
  // impossible (« Rétablir »: a text written clears the step to redo, B22).
  async function mayDropInput(keep, how) {
    if (inputAsked) return false;
    inputAsked = (async () => {
      for (const g of inputs) {
        let pending = false;
        try { pending = !!g.pending(); } catch (e) { console.error(e); }
        if (pending && !(await g.ask(how || {}))) return false;
      }
      if (keep === true) {
        if (!view || !view.mayLeave) return true;
        try { return view.mayLeave() !== false; } catch (e) { console.error(e); return true; }
      }
      return mayLeaveView();
    })();
    try {
      return await inputAsked;
    } catch (e) {
      console.error(e);
      return false;
    } finally {
      inputAsked = null;
    }
  }

  // ---- the texts in progress of « Texte » (step 21) ---------------------------------------------
  //
  // The one place that decides when the question of the texts in progress (« Appliquer les
  // textes en attente ? ») is asked: only by the gestures that save the document (« Enregistrer »,
  // « Enregistrer sous », Ctrl+S, without « Annuler »), close the window, or replace the document
  // by another one (open, a drop, a file given by the window, « Images vers PDF », with
  // « Annuler »). Any other gesture (another page, another task, « Annuler », « Rétablir », an
  // operation of pages) keeps the cases of « Texte » open on their page, without a question.
  // The module of the cases holds them with Editor.holdTexts({ask}): ask({cancel}) resolves to
  // true when the gesture may go on (nothing in progress, « Oui » validated every case or « Non »
  // dropped them), false when it stops (« Annuler », Échap, a validation refused).
  const textHolds = [];
  let textsAsked = null;

  function holdTexts(guard) {
    if (guard && typeof guard.ask === "function") textHolds.push(guard);
  }

  function textsPending() {
    return textHolds.some((g) => {
      try { return typeof g.pending === "function" && !!g.pending(); } catch (e) { console.error(e); return false; }
    });
  }

  async function mayApplyTexts(cancel) {
    if (textsAsked) return false;  // a question already on the screen: this gesture does nothing
    textsAsked = (async () => {
      for (const g of textHolds) if (!(await g.ask({ cancel: !!cancel }))) return false;
      return true;
    })();
    try {
      return await textsAsked;
    } catch (e) {
      console.error(e);
      return false;
    } finally {
      textsAsked = null;
    }
  }

  // The gesture `done` at once when no input is pending (its view asked as before), else once
  // the question allows it; `done` is never called when the gesture is refused.
  function leaveInput(done) {
    if (!inputAsked && !inputPending()) {
      if (mayLeaveView()) done();
      return;
    }
    mayDropInput().then((ok) => { if (ok) done(); });
  }

  function showPanelView({ task, title, hint, back, onBack, render, role, label, adopt, mayLeave, askOnTask } = {}) {
    const before = view ? view.before
      : { task: current, open: $("app-frame").dataset.volet !== "ferme" };
    // no view takes the place of another without its guard (B43): refused, nothing changes
    if (view && !mayLeaveView()) return null;
    const key = task || current;
    if (key && key !== current) openTask(key);
    setPanelOpen(true);
    const slot = $("panel-slot");
    slot.textContent = "";
    const head = el("header", "ph");
    const box = el("div");
    const backButton = el("button", "back");
    backButton.type = "button";
    const backName = back || (tasks.get(current) ? tasks.get(current).def.label : "Retour");
    backButton.setAttribute("aria-label", "Retour à " + backName);
    backButton.append(icon("chevr"), document.createTextNode(backName));
    const h2 = el("h2", "", title || "");
    h2.id = "panel-slot-title";
    box.append(backButton, h2);
    if (hint) box.appendChild(el("p", "", hint));
    head.append(box, panelCloseButton());  // step 67: the arrow folds the panel from a view too
    const body = el("div", "pb");
    const footer = el("footer", "pfoot");
    slot.append(head, body, footer);
    slot.setAttribute("aria-labelledby", "panel-slot-title");
    if (role) slot.setAttribute("role", role);
    if (label) { slot.removeAttribute("aria-labelledby"); slot.setAttribute("aria-label", label); }
    // adopt: an element (a panel of Editor.registerPanel) shown in the body, put back in its place on leaving
    const adopted = adopt && adopt.parentNode ? { node: adopt, parent: adopt.parentNode, next: adopt.nextSibling } : null;
    if (adopted) body.appendChild(adopt);
    const handle = { element: slot, body, footer, task: current, onBack, before, adopted, mayLeave,
                     askOnTask: !!askOnTask,
                     close: () => { if (view === handle) leaveView(false, true); } };
    view = handle;
    // the back button follows the rule of the rail (askOnTask): a view whose text does not stay
    // on the page asks mayLeave() first, refused, the view and its text stay (step 10, B01)
    backButton.addEventListener("click", () => {
      if (view !== handle) return;
      if (handle.askOnTask && handle.mayLeave) {
        let ok = true;
        try { ok = handle.mayLeave() !== false; } catch (e) { console.error(e); }
        if (!ok || view !== handle) return;
      }
      leaveView(true, true);
    });
    $("task-view").hidden = true;
    slot.hidden = false;
    if (render) render(body, footer);
    if (!footer.childNodes.length) footer.hidden = true;
    return handle;
  }

  // ---- the pill of the tool in use ------------------------------------------------------

  let pill = null;   // {element, onQuit, escape}

  function hideToolPill(element) {
    if (!pill || (element && pill.element !== element)) return;
    pill = null;
    const box = $("tool-pill");
    box.hidden = true;
    box.textContent = "";
    clearToolPill();
  }

  function quitTool() {
    if (!pill) return;
    const quit = pill;
    hideToolPill(quit.element);
    if (quit.onQuit) quit.onQuit();
  }

  // Each pill is a new element put in the place of the previous one: a tool that
  // hides "its" pill (hideToolPill(element)) never hides the pill of another.
  //
  // One tool at a time (B27): the pill of a new tool first makes the tool of the pill shown
  // leave, by its onQuit, as its « Quitter » does; a tool that replaces its own pill hides it
  // first. A tool that does not leave (a modified text kept, its question answered no) shows its
  // pill again from that onQuit: it stays the tool in use, and the new tool is told to leave by
  // its own onQuit, once showToolPill has returned (the pill returned is never shown).
  function showToolPill({ name, hint, icon: iconName, onQuit, escape, content } = {}) {
    const previous = pill;
    if (previous) {
      pill = null;  // the previous tool hiding its pill from its onQuit hides nothing else
      if (previous.onQuit) previous.onQuit();
    }
    const kept = pill !== null;
    const old = $("tool-pill");
    const box = old.cloneNode(false);
    box.className = "float ctx";  // never the class a tool put on its own pill (24/B08)
    if (kept) {
      box.removeAttribute("id");
      if (onQuit) setTimeout(onQuit, 0);
    } else {
      old.replaceWith(box);
    }
    box.append(icon(iconName || "pencil"), el("b", "", name || ""));
    if (hint) box.appendChild(el("span", "", hint));
    // The commands of a tool (Cocher) sit in one wrapper: inline in the pill while it holds
    // everything in one row, a second row of their own when it does not (fitToolPill).
    const nodes = [].concat(content || []);
    if (nodes.length) {
      const more = el("div", "ctx-more");
      more.append(...nodes);
      box.appendChild(more);
    }
    const quit = el("button", "pillb line");
    quit.type = "button";
    quit.setAttribute("aria-label", "Quitter");
    quit.title = "Quitter (Échap)";
    quit.append(document.createTextNode("Quitter "), el("kbd", "", "Échap"));
    box.appendChild(quit);
    const handle = { element: box, onQuit, escape: escape !== false };
    quit.addEventListener("click", () => {
      hideToolPill(box);
      if (onQuit) onQuit();
    });
    if (kept) return box;
    pill = handle;
    box.hidden = false;
    fitToolPill();
    clearToolPill();
    // a text the tool changes after (its count, the waiting message of the painter) is fitted again
    new MutationObserver(() => { if (pill === handle) { fitToolPill(); clearToolPill(); } })
      .observe(box, { childList: true, characterData: true, subtree: true });
    return box;
  }

  // The page scrolls out from under the pill of the tool as it does at the bottom from under
  // the zoom pill (B37): while the pill is shown, the top padding of the viewer is at least
  // the bottom of the pill plus the space the pill keeps above itself, so the top of the page
  // can be brought below it. The page does not jump when the pill shows or goes (B40 of step
  // 09): the scroll is set so that the column of the pages stays where it was on the screen,
  // read after the padding changed, so that the clamping of the scroll at its ends counts (at
  // the bottom, the browser already brought the scroll back). The place kept is the one before
  // the first change of the gesture (the task in progress): a pill hidden then shown again in the
  // same gesture, at the top of the scroll, ends where it started. The layers placed on the image
  // (blocks, frames, marks) are placed again by the resize event they all listen to.
  // {top, scroll}: the top of the column on the screen before the gesture changed the pill, and
  // the scroll this function left; a scroll made by anything else since takes a new place
  let pillAnchor = null;
  function clearToolPill() {
    const viewer = $("viewer"), box = $("tool-pill"), column = $("page-column");
    const before = parseFloat(getComputedStyle(viewer).paddingTop) || 0;
    if (pillAnchor === null || Math.abs(viewer.scrollTop - pillAnchor.scroll) > 0.5) {
      if (pillAnchor === null) setTimeout(() => { pillAnchor = null; }, 0);
      pillAnchor = { top: column.getBoundingClientRect().top, scroll: viewer.scrollTop };
    }
    viewer.style.paddingTop = "";
    const base = parseFloat(getComputedStyle(viewer).paddingTop) || 0;
    let top = base;
    if (!box.hidden) {
      const v = viewer.getBoundingClientRect(), r = box.getBoundingClientRect();
      const above = r.top - v.top - viewer.clientTop;
      top = Math.max(base, Math.ceil(r.bottom - v.top - viewer.clientTop + above));
    }
    if (top !== base) viewer.style.paddingTop = top + "px";
    if (top === before) return;
    const shift = column.getBoundingClientRect().top - pillAnchor.top;
    if (shift) viewer.scrollTop += shift;
    pillAnchor.scroll = viewer.scrollTop;
    lockScroll();   // the page did not move: no other page becomes current (step 12)
    window.dispatchEvent(new Event("resize"));
  }

  // A pill bounded to the page area (max-width) never lets its commands run past its edge nor
  // squeezes them. Every pill keeps one row as long as it can, so that it covers no more of the
  // page (B49 of step 23), by steps tried in order until nothing is cut (B75, B76, B79): class
  // short drops the parts a tool marks ctx-long and the keys of its buttons; class bare drops the
  // instruction whole, never cut; class tight also hides the name of the tool and the texts among
  // the commands (a count) from the eye, not from a screen reader, with tighter spaces. The name
  // and the instruction stay in the title of the pill, the whole label of a command in its own
  // title. Only when even that does not fit does the pill wrap its commands inside itself (class
  // two), in a page area narrow enough to keep the room of the wrapped pill above the page (app.css).
  // Measured again whenever the page area changes width (window, panel closed or opened).
  function fitToolPill() {
    const box = $("tool-pill");
    if (box.hidden) return;
    const hint = box.querySelector(":scope > span"), name = box.querySelector(":scope > b");
    box.title = [name && name.textContent, hint && (hint.dataset.hint || hint.textContent)].filter(Boolean).join("\u00a0: ");
    for (const c of box.querySelectorAll("button, select")) {
      if (!c.title && c.getAttribute("aria-label")) c.title = c.getAttribute("aria-label");
    }
    const cut = () => {
      const r = box.getBoundingClientRect();
      const inner = r.right - parseFloat(getComputedStyle(box).paddingRight);
      const last = box.lastElementChild;
      return (hint && hint.scrollWidth > hint.clientWidth + 0.5) ||
        (!!last && last.getBoundingClientRect().right > inner + 0.5);
    };
    const steps = ["short", "bare", "tight", "two"];
    for (let n = 0; n <= steps.length; n++) {
      box.classList.remove(...steps);
      box.classList.add(...steps.slice(0, n));
      if (n === steps.length || !cut()) return;
    }
  }
  if (window.ResizeObserver) new ResizeObserver(() => { fitToolPill(); clearToolPill(); }).observe($("stage"));

  // ---- rendering ---------------------------------------------------------

  function renderHeader() {
    const doc = state.doc;
    const open = !!doc;
    root.classList.toggle("has-doc", open);
    $("doc-name").textContent = open ? doc.name : "";
    $("doc-pages").textContent = open ? (doc.page_count + (doc.page_count > 1 ? " pages" : " page")) : "";
    $("doc-modified").hidden = !(open && doc.modified);
    $("save-dot").hidden = !(open && doc.modified);
    $("signature-warning").hidden = !(open && doc.signed);
    $("btn-save").disabled = !open;
    $("btn-save-as").disabled = !open;
    $("btn-close").disabled = !open;
    $("btn-undo").disabled = !(open && (doc.can_undo || !!clientNow("undo")));
    $("btn-redo").disabled = !(open && (doc.can_redo || !!clientNow("redo")));
    askUndoName();
    $("btn-fit").disabled = !open;
    // step 33 (Z1): « Réinitialiser le zoom » has nothing to do at 100 %
    $("btn-zoom-reset").disabled = !(open && Math.abs(state.zoom - 1) > 1e-6);
    // a zoom button with no step left in its direction is disabled (01/B09), as zoomStep goes
    $("btn-zoom-in").disabled = !(open && ZOOM_STEPS.some((s) => s > state.zoom + 1e-6));
    $("btn-zoom-out").disabled = !(open && ZOOM_STEPS.some((s) => s < state.zoom - 1e-6));
    // a button disabled under the focus (the last zoom step, the last undo) hands the focus to
    // the other button of its pair, still enabled, instead of letting it fall on the body (B74)
    const focused = document.activeElement, pair = HEADER_PAIRS[focused && focused.id];
    if (pair && focused.disabled && !$(pair).disabled) $(pair).focus();
    $("zoom-factor").textContent = Math.round(state.zoom * 100) + " %";
    $("zoom-where").hidden = !open;
    if (!open) endWhere();
    showWhere();
    $("zoom-pages").textContent = open ? String(doc.page_count) : "";
    $("thumbs-count").textContent = open ? String(doc.page_count) : "";
    document.title = open ? doc.name + (doc.modified ? " (modifié)" : "") + "\u00a0: PurePDF" : "PurePDF";
    if (current === "pages") renderPanelHead();
  }

  // The thumbnails drawn are asked once the image of the current page asked with them is over,
  // loaded or failed (32/B02): asked together, the thumbnails of a scan took the processor from
  // that page. Any other image of the page (another current page, a zoom) releases them at once,
  // as does THUMBS_LATE_MS without an answer. Drawing them again (another document, a document
  // closed) drops those waiting: nothing is ever asked for a document gone.
  const THUMBS_LATE_MS = 3000;
  let thumbsFor = null;       // the address of #page-image the waiting thumbnails wait for
  let thumbsTimer = null;

  function releaseThumbnails() {
    clearTimeout(thumbsTimer);
    thumbsTimer = null;
    thumbsFor = null;
    for (const img of $("thumbnails").querySelectorAll("img[data-src]")) {
      img.src = img.dataset.src;
      delete img.dataset.src;
    }
  }

  function thumbnailsAfterPage() {
    if (!$("thumbnails").querySelector("img[data-src]")) return;
    const img = $("page-image");
    const src = img.getAttribute("src");
    if (img.hidden || !src || img.complete || (thumbsFor !== null && thumbsFor !== src)) {
      releaseThumbnails();
    } else if (thumbsFor === null) {
      thumbsFor = src;
      thumbsTimer = setTimeout(releaseThumbnails, THUMBS_LATE_MS);
    }
  }

  for (const kind of ["load", "error"]) {
    $("page-image").addEventListener(kind, () => { if ($("page-image").complete) thumbnailsAfterPage(); });
  }

  function renderThumbnails() {
    const nav = $("thumbnails");
    // step 42: a thumbnail whose page revision did not change keeps its image element (asked
    // or loaded), wherever its page went; the others are made anew and wait (32/B02)
    const before = new Map();
    for (const old of nav.querySelectorAll(".thumb img[data-key]")) {
      // a failed one (a stale_revision answered, 409) is never kept: asked again
      if (old.getAttribute("src") && !(old.complete && !old.naturalWidth)) before.set(old.dataset.key, old);
    }
    nav.textContent = "";
    clearTimeout(thumbsTimer);
    thumbsTimer = null;
    thumbsFor = null;
    if (!state.doc) return;
    state.doc.pages.forEach((page, i) => {
      const button = document.createElement("button");
      button.type = "button";
      const selected = state.selection.includes(i);
      button.className = "thumb" + (selected ? " is-sel" : "") + (i === state.page ? " is-cur" : "");
      button.dataset.page = String(i);
      button.setAttribute("aria-label", "Page " + (i + 1));
      button.setAttribute("aria-current", selected ? "true" : "false");
      const sheet = el("span", "sheet");
      if (page.width && page.height) sheet.style.setProperty("--ar", String(page.height / page.width));
      const key = imageKey(i, THUMB_ZOOM);
      let img = before.get(key);
      before.delete(key);
      if (!img) {
        img = document.createElement("img");
        img.alt = "";
        img.loading = "lazy";
        img.dataset.key = key;
        img.dataset.src = imageUrl(i, THUMB_ZOOM, true);   // asked by releaseThumbnails (32/B02)
      }
      sheet.appendChild(img);
      const label = el("span", "num", String(i + 1));
      button.append(sheet, label);
      // another page drops an input in progress only after its question (step 20)
      button.addEventListener("click", (e) => {
        const add = e.ctrlKey || e.metaKey;
        // Maj+click (without Ctrl): the pages from the current one to this one
        const how = !add && e.shiftKey ? "range" : add;
        if (i === state.page) { selectPage(i, how); return; }
        leaveInput(() => { if (state.doc && i < state.doc.page_count) selectPage(i, how); });
      });
      nav.appendChild(button);
    });
  }

  // ---- the column of the pages (step 12) ----------------------------------------------
  //
  // #page-column holds one .page-slot per page (data-page), sized to the page shown at the
  // zoom. The slot of the current page holds #page-image, the others an img.page-read whose
  // source is set only near the visible part of #viewer (NEAR_MAX images at most). The slots
  // are never positioned: #page-image keeps #viewer as its offsetParent. Which slots are near
  // is found by a binary search on their offsetTop, once per animation frame of a scroll; the
  // most visible page becomes current SETTLE_MS after the last scroll event.

  const NEAR_MAX = 16;        // images of pages with a source, #page-image included
  const SETTLE_MS = 150;      // quiet time of the scroll before the most visible page is current
  let slots = [];             // the .page-slot of each page, in the order of the document
  let shownKey = "";          // revision and zoom of the last rendering: a change drops the covers
  let scrollLock = null;      // scrollTop set by the column itself: no new current page there
  let settleTimer = null;
  let nearFrame = 0;
  let freshDoc = false;       // the next setDoc shows another document: its column from the top

  function pageUrl(i) {
    return imageUrl(i, state.zoom * (window.devicePixelRatio || 1), true);
  }

  function pageKey(i) {
    return imageKey(i, state.zoom * (window.devicePixelRatio || 1));
  }

  // ---- step 42: images kept in memory ------------------------------------------------------
  //
  // A reading image that leaves the pages near the view is not dropped: the element, loaded, is
  // kept here by its key (imageKey), out of the page, and put back when its page comes near again
  // with the same key, without a request. Chromium serves an address that an element of the page
  // still holds without asking the server again (probe of 2026-11-28, sonde_cache.json of the
  // step: 1 request for 4 uses), so #page-image takes the address of a kept or shown image of
  // the same key too. Memory only: the route answers Cache-Control: no-store, nothing goes to
  // the disk cache. The oldest kept image leaves first.
  //
  // The bound: a page A4 at 150 % on a screen of density 1.5 is 1339 x 1895 pixels, 10 MB once
  // decoded (4 bytes a pixel); NEAR_MAX images are shown near the view, and KEPT_MAX = 3 *
  // NEAR_MAX more are kept, a scroll of three heights of pages there and back; KEPT_BYTES bounds
  // them at 24 such pages (240 MB), whatever their count, for large pages or a high zoom.
  let loadedRevision = null;  // revision of the document #page-image was last given a load for

  // An address taken from memory names the revision of its page and stays valid while a page
  // carries it, after a move too; should the browser ask the server for it once no page does, a
  // stale_revision (409) is answered: the page is then asked at its address of now, once.
  $("page-image").addEventListener("error", () => {
    const img = $("page-image");
    if (!state.doc || img.dataset.key !== pageKey(state.page)) return;
    const url = pageUrl(state.page);
    if (img.getAttribute("src") !== url) img.src = url;
  });

  const KEPT_MAX = 3 * NEAR_MAX;
  const KEPT_BYTES = 240 * 1024 * 1024;
  const keptImages = new Map();     // key -> loaded img out of the page, oldest first
  let keptBytes = 0;

  function weightOf(img) {
    return img.naturalWidth * img.naturalHeight * 4;
  }

  function forget(key) {
    const img = keptImages.get(key);
    if (!img) return null;
    keptImages.delete(key);
    keptBytes -= Number(img.dataset.weight || 0);
    return img;
  }

  // Keeps img (out of the page) when it shows the current content of a page: loaded, without
  // error, and with the key of one page of the document now; else it is let go.
  function keepImage(img) {
    const key = img.dataset.key;
    if (!key || !img.getAttribute("src") || !img.complete || !img.naturalWidth || !state.doc) return;
    const rev = key.slice(0, key.indexOf("@"));
    const revs = state.doc.page_revisions || [];
    if (!revs.some((r) => String(r) === rev) && rev !== "d" + state.doc.revision) return;
    forget(key);
    img.dataset.weight = String(weightOf(img));
    keptImages.set(key, img);
    keptBytes += weightOf(img);
    while (keptImages.size > KEPT_MAX || keptBytes > KEPT_BYTES) {
      const old = forget(keptImages.keys().next().value);
      old.removeAttribute("src");
    }
  }

  // Every kept image let go (a document closed or another one shown).
  function dropKept() {
    for (const img of keptImages.values()) img.removeAttribute("src");
    keptImages.clear();
    keptBytes = 0;
  }

  // The address of an image of key `key` some element holds now (kept, or a reading image shown),
  // or null: asked from it, the browser answers without the server.
  function heldUrl(key) {
    const k = keptImages.get(key);
    if (k) return k.getAttribute("src");
    for (const r of $("page-column").querySelectorAll(".page-read[src]")) {
      if (r.dataset.key === key && r.complete && r.naturalWidth) return r.getAttribute("src");
    }
    return null;
  }

  // The image #page-image shows, about to take another source, goes to the memory as a copy
  // that holds the same address (another zoom, another current page: it may come back).
  function holdShown(img) {
    const src = img.getAttribute("src");
    if (!src || !img.dataset.key || !img.complete || !img.naturalWidth || keptImages.has(img.dataset.key)) return;
    const copy = new Image();
    copy.className = "page-read";
    copy.draggable = false;
    copy.dataset.key = img.dataset.key;
    copy.addEventListener("load", () => keepImage(copy), { once: true });
    copy.src = src;
    if (copy.complete && copy.naturalWidth) keepImage(copy);
  }

  // The reading image r of slot i leaves the page for the memory; an empty one takes its place.
  function stash(r, i) {
    const fresh = readImage(i);
    r.replaceWith(fresh);
    delete r.dataset.covering;
    keepImage(r);
    return fresh;
  }

  function readImage(i) {
    const img = document.createElement("img");
    img.className = "page-read";
    img.alt = "Page " + (i + 1);
    img.draggable = false;
    return img;
  }

  function dropCovers(slot) {
    for (const c of slot.querySelectorAll(":scope > .page-cover")) c.remove();
  }

  // The picture that stays over the image of a slot until that image has loaded, so that a page
  // that becomes current (or a reading image put back) never flashes another page or nothing.
  function coverUntilLoaded(slot, image, cover) {
    if (!cover) return;
    cover.className = "page-cover";
    cover.removeAttribute("id");
    cover.alt = "";
    cover.setAttribute("aria-hidden", "true");
    if (slot.lastChild !== cover) slot.appendChild(cover);
    const done = () => { cover.remove(); image.removeEventListener("load", done); image.removeEventListener("error", done); };
    image.addEventListener("load", done);
    image.addEventListener("error", done);
    setTimeout(done, 3000);
  }

  function snapshot(img) {
    if (!img.complete || !img.naturalWidth) return null;
    try {
      const canvas = document.createElement("canvas");
      canvas.width = img.naturalWidth;
      canvas.height = img.naturalHeight;
      canvas.getContext("2d").drawImage(img, 0, 0);
      return canvas;
    } catch (e) {
      return null;
    }
  }

  // Puts #page-image in the slot of state.page. With `cover`, the reading image of that slot
  // (when loaded) stays over #page-image until it has loaded, and the slot left gets its reading
  // image covered by a copy of the picture it showed: nothing moves nor flashes on the screen.
  function placeCurrent(cover) {
    const img = $("page-image");
    const slot = slots[state.page];
    const from = img.parentNode && img.parentNode.classList.contains("page-slot") ? img.parentNode : null;
    if (from === slot) return;
    const read = slot.querySelector(":scope > .page-read");
    const readShown = read && read.getAttribute("src") && read.complete && read.naturalWidth ? read : null;
    if (read && !readShown) read.remove();
    if (from) {
      const picture = cover ? snapshot(img) : null;
      dropCovers(from);
      const n = Number(from.dataset.page);
      const back = readImage(n);
      from.insertBefore(back, img);
      // step 42: the image #page-image shows there, when it is still that of the page, is taken
      // by its address (no request); else the page is asked again
      const same = img.getAttribute("src") && img.dataset.key === pageKey(n) && img.complete && img.naturalWidth;
      if (same || picture) {
        back.src = same ? img.getAttribute("src") : pageUrl(n);
        back.dataset.key = pageKey(n);
      }
      if (picture) {
        picture.style.width = "100%";
        picture.style.height = "100%";
        coverUntilLoaded(from, back, picture);
      }
    }
    dropCovers(slot);
    slot.insertBefore(img, slot.firstChild);
    if (readShown) {
      if (cover) {
        readShown.removeAttribute("id");
        readShown.dataset.covering = "1";
        coverUntilLoaded(slot, img, readShown);
      } else {
        readShown.remove();
        keepImage(readShown);   // step 42: held, #page-image takes its address
      }
    }
  }

  function sizeColumn() {
    const doc = state.doc;
    for (let i = 0; i < slots.length; i++) {
      const p = doc.pages[i];
      const s = slots[i].style;
      s.width = p.width * state.zoom + "px";
      s.height = p.height * state.zoom + "px";
    }
  }

  function renderPage(cover) {
    const img = $("page-image");
    const column = $("page-column");
    const doc = state.doc;
    $("empty-state").hidden = !!doc;
    if (!doc) {
      column.appendChild(img);
      for (const s of slots) s.remove();
      slots = [];
      img.hidden = true;
      img.removeAttribute("src");
      delete img.dataset.key;
      dropKept();
      return;
    }
    if (slots.length !== doc.page_count) {
      column.appendChild(img);
      // step 42: the reading images of the slots dropped are kept when still current (a page
      // deleted, inserted or moved leaves the images of the others valid)
      for (const r of column.querySelectorAll(".page-read[src]")) { r.remove(); keepImage(r); }
      for (const s of slots) s.remove();
      slots = [];
      const all = document.createDocumentFragment();
      for (let i = 0; i < doc.page_count; i++) {
        const slot = el("div", "page-slot");
        slot.dataset.page = String(i);
        slots.push(slot);
        all.appendChild(slot);
      }
      column.insertBefore(all, img);
      shownKey = "";
    }
    const page = doc.pages[state.page];
    sizeColumn();
    img.style.width = page.width * state.zoom + "px";
    img.style.height = page.height * state.zoom + "px";
    // the marks drawn over the page (frames, tags) are sized in page units, as the mock-up
    // scales its paper by its zoom: their CSS multiplies by --page-zoom
    $("viewer").style.setProperty("--page-zoom", String(state.zoom));
    const key = doc.revision + "@" + state.zoom + "x" + (window.devicePixelRatio || 1);
    if (key !== shownKey) {
      // another revision or zoom: no cover stays (step 42: each reading image is checked
      // against the key of its page below, and only those whose key changed are asked again)
      for (const s of slots) dropCovers(s);
      shownKey = key;
      cover = false;
    }
    // the reading images of another key (their page changed, or another page now in the slot,
    // or another zoom) leave for the memory before placeCurrent reads the slots
    for (let i = 0; i < slots.length; i++) {
      for (const r of slots[i].querySelectorAll(":scope > .page-read[src]")) {
        if (r.dataset.key !== pageKey(i) && !r.dataset.covering) stash(r, i);
      }
    }
    placeCurrent(cover);
    for (let i = 0; i < slots.length; i++) {
      if (i === state.page) continue;
      let r = slots[i].querySelector(":scope > .page-read");
      if (!r) { r = readImage(i); slots[i].insertBefore(r, slots[i].firstChild); }
      r.alt = "Page " + (i + 1);
    }
    img.alt = "Page " + (state.page + 1);
    img.dataset.page = String(state.page);
    img.dataset.zoom = String(state.zoom);
    // step 42: #page-image keeps its source while the key of its page is the same (an operation
    // on another page); else it takes the address an element holds for that key, or asks it
    const current = pageKey(state.page);
    if (img.dataset.key !== current || !img.getAttribute("src") || (img.complete && !img.naturalWidth)) {
      holdShown(img);
      img.dataset.key = current;
      img.src = heldUrl(current) || pageUrl(state.page);
      loadedRevision = doc.revision;
    } else if (loadedRevision !== doc.revision) {
      // the layers placed on the load of #page-image (formulaire.js, formprep.js, ocr.js) are
      // placed again after a change of the document, as when the image was asked again
      loadedRevision = doc.revision;
      setTimeout(() => { if (img.complete && img.naturalWidth) img.dispatchEvent(new Event("load")); }, 0);
    }
    img.hidden = false;
    thumbnailsAfterPage();
    loadNear();
    showWhere();
  }

  // Step 36: the slots flow in rows, aligned at their top: the slots of a row share their
  // offsetTop, which grows from a row to the next. [first, end) of the row of slot i.
  function rowOf(i) {
    const top = slots[i].offsetTop;
    let a = i, b = i + 1;
    while (a > 0 && slots[a - 1].offsetTop === top) a--;
    while (b < slots.length && slots[b].offsetTop === top) b++;
    return [a, b];
  }

  // The counter names every page of the row of the current page (step 95): « Page 3 / 12 »,
  // « Pages 3 et 4 / 12 », « Pages 1 à 5 / 12 ». Its place keeps the width of the longest text
  // (--where, in characters), so that the buttons of the bar stay under the pointer.
  function showWhere() {
    const doc = state.doc;
    const [first, end] = doc && slots.length === doc.page_count && slots[state.page]
      ? rowOf(state.page) : [state.page, state.page + 1];
    const several = !!doc && end - first > 1;
    $("zoom-word").textContent = several ? "Pages" : "Page";
    $("zoom-page").textContent = doc ? String(first + 1) : "";
    $("zoom-last").textContent = several ? (end - first === 2 ? " et " : " à ") + end : "";
    const digits = doc ? String(doc.page_count).length : 0;
    $("zoom-where").style.setProperty("--where", doc && doc.page_count > 1 ? String(13 + 3 * digits) : "0");
  }

  // The first slot of the first row whose bottom is below y (content coordinates of #viewer):
  // a binary search on the tops, which never decrease, then the row of the last top above y.
  function slotAt(y) {
    let lo = 0, hi = slots.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (slots[mid].offsetTop <= y) lo = mid; else hi = mid - 1;
    }
    const [first, end] = rowOf(lo);
    let bottom = 0;
    for (let k = first; k < end; k++) bottom = Math.max(bottom, slots[k].offsetTop + slots[k].offsetHeight);
    return bottom <= y && end < slots.length ? end : first;
  }

  // The slots that show in the visible part of #viewer, with the height each shows.
  function visibleSlots() {
    const viewer = $("viewer");
    const top = viewer.scrollTop, bottom = top + viewer.clientHeight;
    const out = [];
    if (!slots.length) return out;
    for (let i = slotAt(top); i < slots.length; i++) {
      const s = slots[i];
      if (s.offsetTop >= bottom) break;
      const shown = Math.min(bottom, s.offsetTop + s.offsetHeight) - Math.max(top, s.offsetTop);
      if (shown > 0) out.push({ i, shown });
    }
    return out;
  }

  // Sets the source of the reading images of the visible slots and of those within one height
  // of #viewer above and below, nearest first, NEAR_MAX images at most; the others lose theirs.
  function loadNear() {
    nearFrame = 0;
    if (!state.doc || !slots.length) return;
    const viewer = $("viewer");
    const h = viewer.clientHeight;
    const top = viewer.scrollTop - h, bottom = viewer.scrollTop + 2 * h;
    const shown = visibleSlots().map((v) => v.i);
    const want = new Set();
    // #page-image always has its source; step 36: rows at a small zoom may show more than
    // NEAR_MAX pages, and every page shown gets its image
    let budget = Math.max(NEAR_MAX - 1, shown.filter((i) => i !== state.page).length);
    for (const i of shown) {
      if (budget <= 0) break;
      if (i !== state.page) { want.add(i); budget--; }
    }
    let up = shown.length ? shown[0] - 1 : slotAt(viewer.scrollTop) - 1;
    let down = shown.length ? shown[shown.length - 1] + 1 : up + 2;
    while (budget > 0) {
      const canUp = up >= 0 && slots[up].offsetTop + slots[up].offsetHeight > top;
      const canDown = down < slots.length && slots[down].offsetTop < bottom;
      if (!canUp && !canDown) break;
      if (canDown) { if (down !== state.page) { want.add(down); budget--; } down++; }
      if (canUp && budget > 0) { if (up !== state.page) { want.add(up); budget--; } up--; }
    }
    // step 42: an image that leaves the pages near the view goes to the memory, one that comes
    // back takes its element from there when its key is the same, else it is asked
    for (const r of $("page-column").querySelectorAll(".page-read[src]")) {
      const i = Number(r.parentNode.dataset.page);
      if (!want.has(i) && !r.dataset.covering) stash(r, i);
    }
    for (const i of want) {
      const r = slots[i].querySelector(":scope > .page-read");
      if (!r) continue;
      const key = pageKey(i);
      const failed = r.getAttribute("src") && r.complete && !r.naturalWidth;
      if (r.dataset.key === key && r.getAttribute("src") && !(failed && r.getAttribute("src") !== pageUrl(i))) continue;
      const back = forget(key);
      if (back) {
        back.alt = r.alt;
        r.replaceWith(back);
      } else {
        r.src = pageUrl(i);
        r.dataset.key = key;
      }
    }
  }

  // The thumbnails follow the current page and the selection without being drawn again.
  function markThumbnails() {
    for (const t of $("thumbnails").querySelectorAll(".thumb")) {
      const i = Number(t.dataset.page);
      const selected = state.selection.includes(i);
      t.classList.toggle("is-sel", selected);
      t.classList.toggle("is-cur", i === state.page);
      t.setAttribute("aria-current", selected ? "true" : "false");
    }
  }

  function thumbIntoView() {
    const nav = $("thumbnails");
    const t = nav.querySelector('.thumb[data-page="' + state.page + '"]');
    if (!t) return;
    const n = nav.getBoundingClientRect(), r = t.getBoundingClientRect();
    if (r.top < n.top || r.bottom > n.bottom) t.scrollIntoView({ block: "nearest" });
  }

  // Page i becomes the current page where it is: nothing moves on the screen. With
  // `select`, it becomes the selection too; else a selection of one page follows it and a
  // selection of several stays.
  function makeCurrent(i, select) {
    if (!state.doc || i === state.page || !slots[i]) return;
    state.page = i;
    keepPlace();
    if (select || state.selection.length <= 1) state.selection = [i];
    renderHeader();
    markThumbnails();
    thumbIntoView();
    renderPage(true);
    emit("change");
    // the layers of the current page (fields, frames, marks, blocks) are placed again
    window.dispatchEvent(new Event("resize"));
  }

  // The most visible row (the greatest height shown; the upper one on a tie) gives the current
  // page: the current page stays current while its row is that row, else the first page of that
  // row becomes current (step 36; a row of one page is the page of step 12). Nothing changes
  // while a view of the panel is open (a block being written stays on its page), or when the
  // scroll is the one the column set itself (an operation, a zoom, a thumbnail).
  function settle() {
    settleTimer = null;
    // an input in progress outside the panel (a « Texte » case) keeps its page too (step 20)
    if (!state.doc || view || inputPending()) return;
    const viewer = $("viewer");
    if (scrollLock !== null && Math.abs(viewer.scrollTop - scrollLock) < 1) return;
    scrollLock = null;
    const rows = [];
    for (const v of visibleSlots()) {
      const top = slots[v.i].offsetTop, last = rows[rows.length - 1];
      if (last && last.top === top) last.shown = Math.max(last.shown, v.shown);
      else rows.push({ top, i: v.i, shown: v.shown });
    }
    let best = null;
    for (const r of rows) if (!best || r.shown > best.shown + 0.5) best = r;
    if (!best || (slots[state.page] && slots[state.page].offsetTop === best.top)) return;
    makeCurrent(rowOf(best.i)[0], false);
  }

  // Where the current page shows in #viewer: the fraction of its height at the top of the view,
  // or the distance of its top below the top of the view when its top is in view.
  function placeOf() {
    const viewer = $("viewer"), slot = slots[state.page];
    if (!slot || !slot.offsetHeight) return null;
    return { at: (viewer.scrollTop - slot.offsetTop) / slot.offsetHeight, above: slot.offsetTop - viewer.scrollTop };
  }

  // The current page back at that place, the column keeping the scroll as its own.
  function backTo(place) {
    const viewer = $("viewer"), slot = slots[state.page];
    if (!slot || !place) return;
    viewer.scrollTop = place.at >= 0 ? slot.offsetTop + place.at * slot.offsetHeight : slot.offsetTop - place.above;
    lockScroll();
    loadNear();
  }

  // Step 36: the place of the current page, kept at each scroll, so that the rows made again by
  // another width of #viewer (the panel opened or closed, the window resized) keep it on the screen.
  let kept = null;
  function keepPlace() {
    kept = state.doc ? placeOf() : null;
  }

  function lockScroll() {
    scrollLock = $("viewer").scrollTop;
    keepPlace();
  }

  let rowsWidth = 0;
  if (window.ResizeObserver) new ResizeObserver(() => {
    const width = $("viewer").clientWidth;
    // a viewer without a box (hidden) has no rows to keep: its place is kept for its return
    if (!width || width === rowsWidth) return;
    rowsWidth = width;
    if (!state.doc || !kept) return;
    backTo(kept);
    showWhere();
    // the layers of the pages (fields, frames, cases, handles) follow their page
    window.dispatchEvent(new Event("resize"));
  }).observe($("viewer"));

  $("viewer").addEventListener("scroll", () => {
    if (!state.doc) return;
    keepPlace();
    if (!nearFrame) nearFrame = requestAnimationFrame(loadNear);
    clearTimeout(settleTimer);
    settleTimer = setTimeout(settle, SETTLE_MS);
  }, { passive: true });

  // Brings the top of page i to the top of the visible part of #viewer, under the pill of a tool.
  function scrollToPage(i) {
    const viewer = $("viewer");
    const pad = parseFloat(getComputedStyle(viewer).paddingTop) || 0;
    viewer.scrollTop = slots[i].offsetTop - pad;
    lockScroll();
  }

  // Step 38: the view of a link or a bookmark followed. #viewer scrolls to (top, left) (left kept
  // when null), page i becomes current at once, where it is, and the column keeps that scroll as
  // its own: the most visible page does not take its place after the scroll settles.
  // Another page drops an input in progress only after its question, as a click on a thumbnail
  // (leaveInput): refused, nothing moves; nothing pending, the view is shown at once, in the call.
  function showAt(i, top, left) {
    if (!state.doc || !slots[i]) return;
    const show = () => {
      if (!state.doc || !slots[i]) return;
      const viewer = $("viewer");
      viewer.scrollTop = top;
      if (left !== null && left !== undefined) viewer.scrollLeft = left;
      lockScroll();
      makeCurrent(i, false);
      loadNear();
    };
    if (i === state.page) show();
    else leaveInput(show);
  }

  // ---- go to a page by its number -------------------------------------------------------
  //
  // The counter « Page n / N » of the zoom bar (#zoom-where, a button named « Aller à une
  // page ») opens the field #zoom-goto in the place of its number on a click or when the focus
  // comes to it (Tab): Entrée shows the page of the number typed, its top at the top of the view
  // (showAt: an input in progress is asked first, as by a thumbnail), and the focus goes to the
  // page; a number that is no page puts the number shown back; Échap, or the focus taken
  // elsewhere, closes the field and moves nothing. While the field is open the counter is no
  // button (no field inside a button, and Maj+Tab leaves the field instead of opening it again).
  function editWhere() {
    const where = $("zoom-where"), field = $("zoom-goto");
    if (!state.doc || !field.hidden) return;
    field.value = $("zoom-page").textContent;
    field.style.width = Math.max(2, String(state.doc.page_count).length) + 2 + "ch";
    $("zoom-page").hidden = $("zoom-last").hidden = true;
    field.hidden = false;
    for (const name of ["role", "tabindex", "aria-label"]) where.removeAttribute(name);
    field.focus();
    field.select();
  }

  function endWhere() {
    const where = $("zoom-where"), field = $("zoom-goto");
    if (field.hidden) return;
    field.hidden = true;
    $("zoom-page").hidden = $("zoom-last").hidden = false;
    where.setAttribute("role", "button");
    where.setAttribute("tabindex", "0");
    where.setAttribute("aria-label", "Aller à une page");
  }

  function focusViewer() {
    const viewer = $("viewer");
    viewer.tabIndex = -1;
    viewer.addEventListener("blur", () => viewer.removeAttribute("tabindex"), { once: true });
    viewer.focus({ preventScroll: true });
  }

  $("zoom-where").addEventListener("click", editWhere);
  $("zoom-where").addEventListener("focus", editWhere);
  $("zoom-goto").addEventListener("blur", endWhere);
  $("zoom-goto").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== "Escape") return;
    e.preventDefault();
    const field = $("zoom-goto");
    const n = e.key === "Enter" && /^\s*\d+\s*$/.test(field.value) ? Number(field.value) : 0;
    if (e.key === "Enter" && !(state.doc && n >= 1 && n <= state.doc.page_count)) {
      field.value = $("zoom-page").textContent;
      field.select();
      return;
    }
    focusViewer();   // the field loses the focus and closes (endWhere)
    endWhere();
    if (e.key === "Escape" || !slots[n - 1]) return;
    const pad = parseFloat(getComputedStyle($("viewer")).paddingTop) || 0;
    showAt(n - 1, slots[n - 1].offsetTop - pad, null);
  });

  function renderAll(cover) {
    renderHeader();
    renderThumbnails();
    renderPage(cover);
  }

  function setDoc(info) {
    // a late reply never replaces a newer state: the revision of the engine never goes down nor
    // repeats in its process, so a description of a smaller revision is an older one, dropped
    if (info && info.open && state.doc && !freshDoc && info.revision < state.doc.revision) return;
    const viewer = $("viewer");
    const img = $("page-image");
    const shownSlot = img.parentNode && img.parentNode.classList.contains("page-slot") ? img.parentNode : null;
    const was = state.doc;
    // where the page shown was on the screen, to keep the current page there after an operation
    const delta = shownSlot ? shownSlot.offsetTop - viewer.scrollTop : null;
    if (info && info.open) {
      state.doc = info;
      if (state.page >= info.page_count) state.page = info.page_count - 1;
      state.selection = state.selection.filter((n) => n < info.page_count);
      if (!state.selection.length) state.selection = [state.page];
    } else {
      state.doc = null;
      state.page = 0;
      state.selection = [];
    }
    // a document opened (Ouvrir, a drop, the window) shows its column from the top; an
    // operation, a save as (which renames) or a refresh keep the current page where it was
    const other = freshDoc || !was || !state.doc;
    freshDoc = false;
    if (other) {
      clearClientSteps();
      dropKept();   // step 42: the images kept belong to the document left
    }
    renderAll(false);
    if (state.doc) {
      if (other || delta === null) viewer.scrollTop = 0;
      else viewer.scrollTop = slots[state.page].offsetTop - delta;
      lockScroll();
      loadNear();
    }
    emit("change");
    // step 33: another document is shown (opened, new, closed): « Sélectionner » is the tool again
    if (other) emit("open");
  }

  async function refresh() {
    setDoc(await api("/api/document"));
  }

  // `add`: true for Ctrl+click (one page added or taken out), "range" for Maj+click (the pages
  // from the current one to page i; a next Maj+click starts again from the same page, while it is
  // still selected), else page i alone.
  let rangeFrom = null;
  function selectPage(i, add) {
    const from = add !== "range" ? null
      : rangeFrom !== null && rangeFrom < state.doc.page_count && state.selection.includes(rangeFrom) ? rangeFrom
        : state.page;
    rangeFrom = from;
    if (from !== null) {
      state.selection = [];
      for (let n = Math.min(from, i); n <= Math.max(from, i); n++) state.selection.push(n);
    } else if (add && state.selection.includes(i) && state.selection.length > 1) {
      // a page taken out of the selection is not left shown: the page shown stays a selected one
      state.selection = state.selection.filter((n) => n !== i);
      i = state.selection.includes(state.page) ? state.page
        : state.selection.reduce((a, n) => (Math.abs(n - i) < Math.abs(a - i) ? n : a));
    } else if (add) {
      if (!state.selection.includes(i)) state.selection = [...state.selection, i].sort((a, b) => a - b);
    } else {
      state.selection = [i];
    }
    state.page = i;
    renderHeader();
    markThumbnails();
    renderPage(true);
    scrollToPage(i);
    loadNear();
    emit("change");
    window.dispatchEvent(new Event("resize"));
  }

  // The zoom keeps the current page current, and the same fraction of its height at the top of
  // the visible part of #viewer (its top at the same place when it starts in view).
  // Step 95: any zoom gives the rows back, except the one that asks for one page per row.
  function setZoom(zoom, onePage) {
    const place = placeOf();
    state.zoom = Math.min(8, Math.max(0.1, zoom));
    state.onePage = onePage === true;
    $("page-column").classList.toggle("one-page", state.onePage);
    renderHeader();
    renderPage(false);
    backTo(place);
    emit("change");
  }

  function zoomStep(direction) {
    const z = state.zoom;
    const next = direction > 0
      ? ZOOM_STEPS.find((s) => s > z + 1e-6) || ZOOM_STEPS[ZOOM_STEPS.length - 1]
      : [...ZOOM_STEPS].reverse().find((s) => s < z - 1e-6) || ZOOM_STEPS[0];
    setZoom(next);
  }

  // The keys of the zoom do what their button does, and nothing while it is disabled.
  function zoomKey(direction) {
    if (!$(direction > 0 ? "btn-zoom-in" : "btn-zoom-out").disabled) zoomStep(direction);
  }

  function fitWidth() {
    if (!state.doc) return;
    const viewer = $("viewer");
    const style = getComputedStyle(viewer);
    // the padding of the viewer and 2 px, so that no horizontal bar appears
    const available = viewer.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 2;
    setZoom(available / state.doc.pages[state.page].width);
  }

  // step 33 (Z1): « Réinitialiser le zoom » and Ctrl+0, the zoom back to 100 %, the same page shown
  function resetZoom() {
    if (state.doc && Math.abs(state.zoom - 1) > 1e-6) setZoom(1);
  }

  // ---- dialogs -----------------------------------------------------------

  function askPassword(wrong) {
    const dialog = $("password-dialog");
    const input = $("password-input");
    const empty = $("password-empty");
    $("password-error").hidden = !wrong;
    empty.hidden = true;
    input.value = "";
    // an empty password is never sent (01/B07): the server would only ask again, wordless
    const submit = (e) => {
      if (e.submitter && e.submitter.value !== "ok") return;
      if (input.value) return;
      e.preventDefault();
      $("password-error").hidden = true;
      empty.hidden = false;
      input.focus();
    };
    const typed = () => { empty.hidden = true; };
    const form = dialog.querySelector("form");
    form.addEventListener("submit", submit);
    input.addEventListener("input", typed);
    return new Promise((resolve) => {
      dialog.addEventListener("close", function done() {
        dialog.removeEventListener("close", done);
        form.removeEventListener("submit", submit);
        input.removeEventListener("input", typed);
        // a password field is emptied as soon as its value is read (B01 of step 16): once
        // answered, no element of the page keeps the password, opened, refused or given up
        const value = input.value;
        input.value = "";
        resolve(dialog.returnValue === "ok" ? value : null);
      });
      dialog.returnValue = "";
      dialog.showModal();
      input.focus();
    });
  }

  function askSavePath(suggested) {
    const dialog = $("save-dialog");
    const input = $("save-input");
    input.value = suggested || "";
    return new Promise((resolve) => {
      dialog.addEventListener("close", function done() {
        dialog.removeEventListener("close", done);
        const value = input.value.trim();
        resolve(dialog.returnValue === "ok" && value ? value : null);
      });
      dialog.returnValue = "";
      dialog.showModal();
      input.focus();
    });
  }

  function isNative() {
    return !!(window.pywebview && window.pywebview.api);
  }

  function pickFile(opts = {}) {
    if (isNative()) {
      return window.pywebview.api.pick_files(opts.accept || "", !!opts.multiple);
    }
    return new Promise((resolve) => {
      const input = document.createElement("input");
      input.type = "file";
      input.hidden = true;
      if (opts.accept) input.accept = opts.accept;
      input.multiple = !!opts.multiple;
      const finish = (value) => { input.remove(); resolve(value); };
      input.addEventListener("change", () => {
        const files = Array.from(input.files || []);
        finish(files.length ? (opts.multiple ? files : files[0]) : null);
      });
      input.addEventListener("cancel", () => finish(null));
      document.body.appendChild(input);
      input.click();
    });
  }

  // opts.title and opts.hint name a writing apart in the dialog of the page (02/B05). That dialog,
  // the browser stand-in of the native one, only gives a complete path (a drive letter then a
  // folder, or a path that starts with two backslashes, which the server judges): a relative
  // name would be written in the folder of the server (01/B25, 02/B15).
  async function pickSavePath(opts = {}) {
    if (isNative()) return window.pywebview.api.pick_save_path(opts.suggested || "");
    $("save-title").textContent = opts.title || "Enregistrer sous";
    const hint = $("save-hint");
    hint.textContent = opts.hint || "";
    hint.hidden = !opts.hint;
    const error = $("save-error");
    error.hidden = true;
    let value = opts.suggested;
    for (;;) {
      const path = await askSavePath(value);
      if (path === null || /^([A-Za-z]:|[\\/])[\\/]/.test(path)) {
        error.hidden = true;
        return path;
      }
      error.textContent = "Indiquez un chemin complet, qui commence par la lettre du disque, " +
        "par exemple C:\\Users\\vous\\Documents\\" + (path.split(/[\\/]/).pop() || "document.pdf") + ".";
      error.hidden = false;
      value = path;
    }
  }

  // ---- document actions ---------------------------------------------------

  // Every way of replacing the document by another comes here (« Ouvrir », Ctrl+O, a drop, a file
  // given by the window, and the blank page of step 22, source {blank: true}): an input in progress
  // is asked first (step 20), after the choice of the file. One replacement at a time: a second
  // gesture while one runs (the second click of a double click, 22/B04) does nothing.
  let replacing = false;
  async function openSource(source) {
    if (replacing) return false;
    replacing = true;
    try {
      return await replaceBy(source);
    } finally {
      replacing = false;
    }
  }

  // The keyboard focus lost with the button of the empty screen goes to the page shown (22/B02).
  function focusPage() {
    const at = document.activeElement;
    if (at && at !== document.body && !$("empty-state").contains(at)) return;
    focusViewer();
  }

  async function replaceBy(source) {
    // the texts in progress of « Texte » first, before any other question (step 21)
    if (!(await mayApplyTexts(true))) return false;
    if (!(await mayDropInput())) return false;
    let password = null;
    let discard = false;
    let revision = null;
    let wrong = false;
    for (;;) {
      let info;
      try {
        if (source.blank) {
          // the discard holds only for the state it was agreed on (convert._agreed_drop)
          info = await api("/api/blank", { json: { discard, revision }, handle: ["unsaved_changes"] });
        } else if (source.close) {
          // « Fermer le document » (2026-11-24): the same agreement as the blank page. The
          // engine answers once a computation running on the document ends: said after a while.
          // modified, its question comes first: no closing is promised (31/B11)
          const asks = !discard && !!(state.doc && state.doc.modified);
          const unsure = !discard && changing > 0;   // the operation may leave it modified
          const slow = setTimeout(() => notify("info", "Le document termine une opération\u00a0: " +
            (asks ? "la question sur ses modifications s'affichera ensuite." : unsure ? "la fermeture reprendra ensuite." : "il se fermera ensuite.")), CLOSE_SLOW_MS);
          try {
            info = await api("/api/document/close", { json: { discard, revision }, handle: ["unsaved_changes"] });
          } finally {
            clearTimeout(slow);
          }
        } else if (source.file) {
          const form = new FormData();
          form.append("file", source.file, source.file.name);
          if (password !== null) form.append("password", password);
          form.append("discard", discard ? "true" : "false");
          info = await api("/api/document/open-file", { form, handle: ["unsaved_changes", "password_required", "wrong_password"] });
        } else {
          info = await api("/api/document/open-path", {
            json: { path: source.path, password, discard },
            handle: ["unsaved_changes", "password_required", "wrong_password", "file_unreadable"],
          });
        }
      } catch (e) {
        if (e.code === "file_unreadable" && source.path) {
          // the file refused is named: the user knows which one to close elsewhere (01/B30)
          notify("error", "Le fichier « " + source.path.split(/[\\/]/).pop() + " » ne peut pas être lu\u00a0: " +
            "il est peut-être ouvert dans un autre programme, ou l'accès est refusé.");
          return false;
        }
        if (e.code === "unsaved_changes") {
          // changed since the question: asked again on what it is now, saying so (22/B05)
          if (e.data.changed) await refresh();
          const goal = source.blank ? "ouvrir la page vierge\u00a0?" : source.close ? "fermer le document\u00a0?"
            : "ouvrir l'autre document\u00a0?";
          const asked = e.data.changed
            ? "Le document ouvert a changé pendant la question. Abandonner ses modifications non enregistrées et " + goal
            : "Le document courant a des modifications non enregistrées. Les abandonner et " + goal;
          if (!window.confirm(asked)) return false;
          discard = true;
          revision = state.doc ? state.doc.revision : null;
          continue;
        }
        if (e.code === "password_required" || e.code === "wrong_password") {
          wrong = e.code === "wrong_password";
          password = await askPassword(wrong);
          if (password === null) return false;
          continue;
        }
        return false;
      }
      state.page = 0;
      state.selection = [0];
      freshDoc = true;
      setDoc(info);
      if (source.close) {
        notify("success", "Document fermé.");
        // the focus lost with the button goes to « Ouvrir un PDF » of the empty screen
        const empty = $("btn-open-empty");
        if (empty) empty.focus({ preventScroll: true });
        return true;
      }
      // the blank page is created, not opened from the disk (22/B01)
      notify("success", source.blank ? "Nouvelle page vierge créée (non enregistrée)." : "Document ouvert\u00a0: " + info.name);
      focusPage();
      return true;
    }
  }

  // Step 22: the blank page (A4 portrait, « Sans titre.pdf », never written before « Enregistrer »)
  function newBlank() {
    return openSource({ blank: true });
  }

  // « Fermer le document » (button and Ctrl+W, 2026-11-24): back to the empty screen of the launch
  const CLOSE_SLOW_MS = 2000;
  // /api/document/unsaved says by itself, after 1 s, that a computation holds the document; it is only
  // late when MuPDF keeps Python for some heavy pages (4 s seen, 2026-12-23)
  const UNSAVED_LATE_MS = 8000;
  function closeDocument() {
    if (!state.doc) return Promise.resolve(false);
    return openSource({ close: true });
  }

  async function openDocument() {
    if (replacing) return false;
    replacing = true;  // a second « Ouvrir » while the file is chosen opens no second chooser
    let picked;
    try {
      picked = await pickFile({ accept: ".pdf,application/pdf" });
    } finally {
      replacing = false;
    }
    if (!picked) return false;
    return openSource(typeof picked === "string" ? { path: picked } : { file: picked });
  }

  async function sendSave(body) {
    // Step 16: the save keeps the protection of the PDF as it is (both passwords and the
    // restrictions), whichever password opened it: nothing to ask before it. When the file
    // written would not keep it, the engine refuses (protection_not_kept, message above).
    for (;;) {
      try {
        const info = await api("/api/document/save", {
          json: body, handle: ["file_exists", "nothing_to_save", "would_invalidate_signature"] });
        setDoc(info);
        notify("success", "Document enregistré\u00a0: " + info.path);
        return true;
      } catch (e) {
        if (e.code === "nothing_to_save") {
          notify("info", MESSAGES.nothing_to_save);
          return false;
        }
        if (e.code === "would_invalidate_signature") {
          if (!window.confirm("Ce PDF porte une signature numérique\u00a0: l'enregistrer dans son fichier d'origine invalidera la signature. Continuer\u00a0?")) return false;
          body.confirm_invalidate_signature = true;
          continue;
        }
        if (e.code === "file_exists") {
          if (!window.confirm("Le fichier « " + body.path + " » existe déjà. Le remplacer\u00a0?")) return false;
          body.overwrite = true;
          continue;
        }
        return false;
      }
    }
  }

  // The texts in progress of « Texte » are asked first, without « Annuler » (step 21).
  async function save() {
    if (!state.doc) return false;
    if (!(await mayApplyTexts(false)) || !state.doc) return false;
    if (!state.doc.path) return saveAs();
    return sendSave({});
  }

  async function saveAs() {
    if (!state.doc) return false;
    if (!(await mayApplyTexts(false)) || !state.doc) return false;
    // step 52: a document without a file gets the name of secours.js (Editor.suggestName)
    const path = await pickSavePath({ suggested: state.doc.path || (Editor.suggestName ? await Editor.suggestName() : state.doc.name) });
    if (!path) return false;
    // The native dialog of Windows already asked before overwriting.
    return sendSave({ path, overwrite: isNative() });
  }

  // Step 19: the window is closed with a change not saved (app/window.py cancelled the native
  // closing): three answers. « Enregistrer » saves (« Enregistrer sous » without a file) then
  // closes, and a save given up or failed keeps the window open; « Ne pas enregistrer » closes
  // without writing; « Annuler » or Échap keeps the window open, nothing changed.
  // Step 20: app/window.py cancels every closing it has not allowed and calls askClose(modified),
  // `modified` being what the engine says. An input in progress is asked first (mayDropInput);
  // then, with a change not saved (the engine's, or the one « Valider » just made), the question
  // above; with none, the window closes.
  let closeAsked = false;
  async function askClose(modified) {
    const dialog = $("close-dialog");
    if (closeAsked || !dialog || dialog.open) return;
    closeAsked = true;
    try {
      // the texts in progress of « Texte » first, with « Annuler » (step 21)
      if (!(await mayApplyTexts(true))) return;
      if (!(await mayDropInput(true))) return;
      // The engine says, now, whether a change is not saved (one « Valider » just made included):
      // Editor.state.doc may be older (an operation sent by Editor.api without Editor.refresh),
      // and a stale « modifié » would keep the window open on a document saved (step 20).
      // An engine busy with a long computation answers late (2026-11-24): after a while the
      // document counts as changed, so the question is asked and the window can still close.
      // Heavy pages being read or drawn change nothing: the engine answers meanwhile (/unsaved),
      // unless a change of this page is still on its way, which only its turn can tell.
      let changed;
      try {
        const asked = posting ? "/api/document" : "/api/document/unsaved";
        const late = new Promise((resolve, reject) => setTimeout(() => reject(new Error("busy")),
          posting ? CLOSE_SLOW_MS : UNSAVED_LATE_MS));
        const said = (await Promise.race([api(asked, { quiet: true }), late])).modified;
        if (said === null) throw new Error("busy");
        changed = !!said;
      } catch (e) {
        changed = modified !== false || !!(state.doc && state.doc.modified);
      }
      if (!changed) {
        if (isNative()) await window.pywebview.api.close_window();
        return;
      }
      $("close-text").textContent = "Le document « " + ((state.doc && state.doc.name) || "sans nom") +
        " » a des modifications non enregistrées. Les enregistrer avant de fermer\u00a0?";
      dialog.returnValue = "";
      const answer = await new Promise((resolve) => {
        dialog.addEventListener("close", () => resolve(dialog.returnValue), { once: true });
        dialog.showModal();
      });
      if (answer === "save") {
        if (!(await save())) return;
      } else if (answer !== "discard") {
        return;
      }
      if (isNative()) await window.pywebview.api.close_window();
    } finally {
      closeAsked = false;
    }
  }

  // « Annuler » and « Rétablir » (their buttons, Ctrl+Z, Ctrl+Y) ask an input in progress first
  // when they have something to do (step 20); with nothing to do, the engine says so as before.
  // Step 26: steps of the client in front of the history of the document (new cases of « Texte »
  // removed by Suppr, given back by « Annuler »), a history of their own: a tool pushes a gesture
  // by Editor.clientStep(run), which clears the steps to redo. run() does the step and resolves
  // to the run of its inverse (pushed on the other side), to null (nothing to inverse), or to
  // false (not done: the step stays). The whole history holds while the document is the same
  // (revision and history unchanged) and is cleared by any change of it or another document.
  // run.label names the step in the tooltip of its button, as the engine names its own.
  let clientSteps = { undo: [], redo: [], stamp: "" };
  let clientRunning = false;

  function docStamp(doc) {
    return doc ? [doc.revision, doc.undo_label, doc.redo_label, doc.can_undo, doc.can_redo].join("|") : "";
  }

  function clearClientSteps() {
    clientSteps = { undo: [], redo: [], stamp: docStamp(state.doc) };
  }

  function clientNow(side) {
    if (!state.doc || clientSteps.stamp !== docStamp(state.doc)) clearClientSteps();
    const list = clientSteps[side];
    return list.length ? list[list.length - 1] : null;
  }

  function clientStep(run) {
    if (!state.doc || typeof run !== "function") return;
    clientNow("undo");
    clientSteps.undo.push(run);
    clientSteps.redo = [];
    renderHeader();
  }

  // Step 98 (26/B08): a text typed after « Annuler » leaves no step of the client to redo.
  function clearClientRedo() {
    if (!clientNow("redo")) return;
    clientSteps.redo = [];
    renderHeader();
  }

  async function stepHistory(what) {
    if (!state.doc) return;
    // sent now, it would wait for the operation, then undo it at once
    // a step of the client still running (a case going back to its page) holds them too (B07)
    if (changing || clientRunning) {
      notify("info", "Une opération est en cours\u00a0: attendez qu'elle finisse pour " + (what === "undo" ? "annuler." : "rétablir."));
      return;
    }
    const run = clientNow(what);
    if (run) {
      const steps = clientSteps;
      const list = steps[what];
      list.pop();
      renderHeader();
      // run(still): still() is false once the document changed or another one is open, and
      // then the step is not done; its inverse never goes to the history of another document
      const still = () => steps === clientSteps && !!state.doc && steps.stamp === docStamp(state.doc);
      let inverse = null;
      clientRunning = true;
      try { inverse = await run(still); } finally { clientRunning = false; }
      if (still()) {
        if (inverse === false) list.push(run);
        else if (inverse) steps[what === "undo" ? "redo" : "undo"].push(inverse);
      }
      renderHeader();
      return;
    }
    const can = () => state.doc && (what === "undo" ? state.doc.can_undo : state.doc.can_redo);
    // « Rétablir » does not offer « Valider »: the text written would clear the step to redo
    // (B22); « Annuler » does, the text validated being then the step undone, given back by
    // « Rétablir ».
    // nothing to undo or redo: the shortcut does nothing, as the disabled button (01/B26)
    if (!can()) return;
    if (!(await mayDropInput(false, what === "redo" ? { validate: false } : {}))) return;
    if (!state.doc) return;
    let label = what === "undo" ? state.doc.undo_label : state.doc.redo_label;
    const none = "nothing_to_" + what;
    try {
      const info = await api("/api/document/" + what, { json: {}, handle: [none] });
      setDoc(info);
      // 39/B10: the step done is read from the reply (the one « Rétablir », or « Annuler », now
      // offers), never from the state before the call: a gesture that waited, then wrote while
      // the call waited for it, is the step undone
      const after = info && (what === "undo" ? info.redo_label : info.undo_label);
      if (after) label = after;
    } catch (e) {
      // the history emptied since the state was read: the state is read again, nothing said
      if (e.code === none) await refresh();
      return;  // any other refusal: message already shown
    }
    // the last message says what was undone or redone, not the gesture before (20/B27)
    const done = what === "undo" ? "Opération annulée" : "Opération rétablie";
    notify("info", label ? done + "\u00a0: " + label.charAt(0).toLowerCase() + label.slice(1) + "." : done + ".");
  }

  // ---- extension points -----------------------------------------------------

  let toolSeq = 0;

  function registerTool({ id, label, group, onClick, hint, icon: iconName, task: taskKey, section }) {
    const known = TOOLS[id] || {};
    const key = taskKey || GROUP_TASK[group] || OTHER_TASK.key;
    const task = ensureTask(key);
    const title = section || known.section || GROUP_SECTION[group] || "";
    const list = sectionList(task, title);
    const order = known.order || 1000 + ++toolSeq;
    const sentence = hint || known.hint || "";

    const button = el("button", "cmd" + (known.danger ? " danger" : ""));
    button.type = "button";
    button.id = "tool-" + id;
    button.dataset.order = String(order);
    button.setAttribute("aria-label", label);
    const ci = el("span", "ci");
    ci.appendChild(icon(iconName || known.icon || "cube"));
    const ct = el("span", "ct");
    ct.appendChild(el("b", "", label));
    if (sentence) {
      const small = el("small", "", sentence);
      small.id = "tool-" + id + "-hint";
      ct.appendChild(small);
      button.setAttribute("aria-describedby", small.id);
    }
    button.append(ci, ct);
    if (known.kbd) {
      const kbd = el("kbd", "", known.kbd);
      kbd.setAttribute("aria-hidden", "true");
      button.appendChild(kbd);
    }
    button.addEventListener("click", (e) => onClick && onClick(e));
    const later = [...list.querySelectorAll(":scope > .cmd")].find((b) => Number(b.dataset.order) > order);
    list.insertBefore(button, later || null);
    if (current === task.def.key) renderPanelHead();
    return button;
  }

  function registerPanel({ id, title, render, task: taskKey }) {
    const key = taskKey || PANEL_TASK[id] || OTHER_TASK.key;
    const task = ensureTask(key);
    const main = MAIN_PANELS.includes(id) && !task.panels.some((p) => p.main);
    const section = el("section", "xpanel" + (main ? " main" : ""));
    section.id = "panel-" + id;
    section.dataset.task = task.def.key;
    section.setAttribute("aria-labelledby", "panel-title-" + id);
    const heading = el("h2", "", title);
    heading.id = "panel-title-" + id;
    const body = document.createElement("div");
    if (main) {
      const head = el("header", "ph");
      const box = el("div");
      box.appendChild(heading);
      if (task.def.hint) box.appendChild(el("p", "", task.def.hint));
      head.append(box, panelCloseButton());
      section.append(head, body);
    } else {
      section.append(heading, body);
    }
    if (current !== task.def.key) section.classList.add("task-off");
    task.panels.push({ id, section, main });
    $("panels").appendChild(section);
    if (current === task.def.key) renderPanelHead();
    if (render) render(body, Editor);
    // the part of a module above the main panel (Editor.panelLead) goes under its header once the
    // panel has rendered, for the same reason as the help below
    if (main && leads.has(task.def.key)) section.insertBefore(leads.get(task.def.key), body);
    // the help of a main panel goes between its header and its body only once the panel has
    // rendered: a render reads the header as the previous sibling of its body (overlay.js sets
    // the offset of its sticky page headers from it), as before the help existed
    if (main && task.def.panelTip) {
      const tip = el("div", "tip panel-tip");
      tip.append(icon("bulb"), el("span", "", task.def.panelTip));
      section.insertBefore(tip, body);
    }
    return body;
  }

  // Step 29: a part of a module above the main panel of a task (the selector « Remplir |
  // Préparer » of formprep.js above the list of « Formulaire »): a <div class="panel-lead">, put
  // under the header of the main panel, before its help (panelTip) and its body, whether the panel
  // is registered before or after the call. The same element for the same task.
  const leads = new Map();
  function panelLead(taskKey) {
    const key = (taskDef(taskKey) || OTHER_TASK).key;
    if (leads.has(key)) return leads.get(key);
    const lead = el("div", "panel-lead");
    lead.dataset.task = key;
    leads.set(key, lead);
    const task = tasks.get(key);
    const main = task && task.panels.find((p) => p.main);
    if (main) main.section.insertBefore(lead, main.section.querySelector(":scope > .ph").nextSibling);
    return lead;
  }

  function onPageClick(fn) {
    clickHandlers.push(fn);
  }

  $("page-image").addEventListener("click", (e) => {
    if (!state.doc) return;
    const page = state.doc.pages[state.page];
    const rect = e.currentTarget.getBoundingClientRect();
    const scale = rect.width / page.width;
    const px = (e.clientX - rect.left) / scale;
    const py = (e.clientY - rect.top) / scale;
    const [a, b, c, d, ee, f] = page.derotation;
    const point = { page: state.page, x: a * px + c * py + ee, y: b * px + d * py + f };
    for (const fn of clickHandlers) {
      try { fn(point); } catch (err) { console.error(err); }
    }
  });

  // A press on a reading page makes it current first, at its place (step 12): #page-image is
  // put in its slot before any listener sees the gesture, so the mousedown, mouseup and click
  // that follow reach #page-image at the same point, as if the page had been shown alone. The
  // reading image pressed stays over it, without pointer events, until #page-image has loaded;
  // a mouse event still aimed at it (or at it detached) is handed to #page-image. A view of the
  // panel is asked first (Editor.mayLeaveView): refused, the press and its click do nothing.
  // Chromium aims the mousedown of a press whose target moved at the slot, and the click at
  // the common ancestor of the press and the release: while a press is handed over, such an
  // event (aimed at the slot, the image pressed or anything but #page-image inside the slot)
  // is stopped at the window, first of all listeners, and dispatched again on #page-image.
  const FORWARDED = ["mousedown", "mouseup", "click", "dblclick"];
  let handed = null;   // {slot, read, refused, timer}
  function forward(e) {
    if (!handed) return;
    const img = $("page-image");
    const t = e.target;
    if (t === img || !(t === handed.read || t === handed.slot || handed.slot.contains(t))) return;
    e.stopImmediatePropagation();
    e.preventDefault();
    if (handed.refused) return;
    img.dispatchEvent(new MouseEvent(e.type, {
      bubbles: true, cancelable: true, view: window, detail: e.detail,
      clientX: e.clientX, clientY: e.clientY, screenX: e.screenX, screenY: e.screenY,
      button: e.button, buttons: e.buttons,
      ctrlKey: e.ctrlKey, shiftKey: e.shiftKey, altKey: e.altKey, metaKey: e.metaKey,
    }));
  }
  for (const type of FORWARDED) window.addEventListener(type, forward, true);
  function handOver(read, refused) {
    if (handed) clearTimeout(handed.timer);
    // the gesture ends with its click (or without one): no other event is handed over
    handed = { slot: read.parentNode, read, refused, timer: setTimeout(() => { handed = null; }, 1500) };
  }
  window.addEventListener("click", () => {
    if (!handed) return;
    clearTimeout(handed.timer);
    handed = null;
  });  // bubbling, after forward (capture) has handed the click over
  $("viewer").addEventListener("pointerdown", (e) => {
    const read = e.target.closest && e.target.closest(".page-read");
    if (!read || !state.doc || e.button !== 0) return;
    const i = Number(read.parentNode.dataset.page);
    // another page with an input in progress: its question first (step 20), the press is not
    // handed over to the page; once the question allows it, the page becomes current and the
    // click goes on there, at the point pressed (« Abandonner » or « Valider » go on with the
    // gesture, recette point 1)
    if (i !== state.page && (inputAsked || inputPending())) {
      e.stopPropagation();
      handOver(read, true);
      const at = { clientX: e.clientX, clientY: e.clientY, screenX: e.screenX, screenY: e.screenY,
                   ctrlKey: e.ctrlKey, shiftKey: e.shiftKey, altKey: e.altKey, metaKey: e.metaKey };
      mayDropInput().then((ok) => {
        if (!ok || !state.doc || !slots[i]) return;
        makeCurrent(i, true);
        const img = $("page-image");
        const r = img.getBoundingClientRect();
        if (state.page !== i || at.clientX < r.left || at.clientX > r.right ||
            at.clientY < r.top || at.clientY > r.bottom) return;
        img.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window,
                                                    detail: 1, button: 0, ...at }));
      });
      return;
    }
    if (!mayLeaveView()) {
      e.stopPropagation();
      handOver(read, true);
      return;
    }
    handOver(read, false);
    makeCurrent(i, true);
  }, true);

  // ---- wiring ---------------------------------------------------------------

  decorate();
  for (const t of TASKS) ensureTask(t.key);
  const emptyNote = el("p", "task-empty", "Aucune commande pour l'instant.");
  emptyNote.id = "task-empty";
  emptyNote.hidden = true;
  $("task-body").appendChild(emptyNote);
  openTask("pages");

  $("btn-open").addEventListener("click", () => openDocument());
  $("btn-open-empty").addEventListener("click", () => openDocument());
  $("btn-new").addEventListener("click", () => newBlank());
  $("btn-new-empty").addEventListener("click", () => newBlank());
  $("btn-close").addEventListener("click", () => closeDocument());
  $("btn-save").addEventListener("click", () => save());
  $("btn-save-as").addEventListener("click", () => saveAs());
  $("btn-undo").addEventListener("click", () => stepHistory("undo"));
  // While a panel or a block shows its own « Annuler » (it closes without change), the undo of
  // the toolbar takes a longer name: a single visible button is named « Annuler » (04/B04).
  // Step 98 (26/B06, 29/B08): the tooltips name the step their button undoes or redoes.
  let undoNameFrame = 0;
  function stepTitle(side, name, keys) {
    const run = clientNow(side), doc = state.doc;
    const label = run ? run.label : doc && (side === "undo" ? doc.can_undo && doc.undo_label : doc.can_redo && doc.redo_label);
    return name + (label ? "\u00a0: " + label.charAt(0).toLowerCase() + label.slice(1) : "") + " (" + keys + ")";
  }
  function nameUndo() {
    undoNameFrame = 0;
    const undo = $("btn-undo");
    const other = Array.from(document.querySelectorAll("button")).some((b) => b !== undo
      && b.textContent.trim() === "Annuler" && b.getClientRects().length > 0);
    const name = other ? "Annuler la dernière modification" : "Annuler";
    if (other) undo.setAttribute("aria-label", name); else undo.removeAttribute("aria-label");
    const titles = [[undo, stepTitle("undo", name, "Ctrl+Z")], [$("btn-redo"), stepTitle("redo", "Rétablir", "Ctrl+Y")]];
    for (const [b, title] of titles) {
      if (b.title !== title) b.title = title;
    }
  }
  const askUndoName = () => { if (!undoNameFrame) undoNameFrame = requestAnimationFrame(nameUndo); };
  new MutationObserver(askUndoName)
    .observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["hidden", "class", "style", "open"] });
  $("btn-redo").addEventListener("click", () => stepHistory("redo"));
  $("btn-zoom-in").addEventListener("click", () => zoomStep(1));
  $("btn-zoom-out").addEventListener("click", () => zoomStep(-1));
  $("btn-fit").addEventListener("click", () => fitWidth());
  $("btn-zoom-reset").addEventListener("click", () => resetZoom());
  $("btn-theme").addEventListener("click", () => toggleTheme());
  // "Fermer le panneau" (header of a task) and "Fermer" (header of a window): the button of
  // the header closes the panel, or the window as its "Fermer" of the footer does (returnValue
  // "cancel"); a plain button, so that Entrée in a field still submits the window.
  document.addEventListener("click", (e) => {
    const target = e.target.closest && e.target.closest(".panel-close, .dlg-close");
    if (!target) return;
    if (target.classList.contains("panel-close")) {
      setPanelOpen(false);
      const tab = $("volet-droite-languette");  // step 67: the tab that opens it again
      if (tab) tab.focus();
    } else {
      const dialog = target.closest("dialog");
      if (dialog && dialog.open) dialog.close("cancel");
    }
  });

  // The rail is walked with the arrow keys too (Tab reaches each button as well).
  $("rail").addEventListener("keydown", (e) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    const buttons = [...$("rail").querySelectorAll("button")].filter((b) => b.getClientRects().length > 0);
    const i = buttons.indexOf(document.activeElement);
    if (i < 0) return;
    e.preventDefault();
    const next = e.key === "Home" ? 0 : e.key === "End" ? buttons.length - 1
      : (i + (e.key === "ArrowDown" ? 1 : -1) + buttons.length) % buttons.length;
    buttons[next].focus();
  });

  // Tab and Maj+Tab go round the fields and buttons of a modal dialog, never out of it on the
  // body of the inert page (20/B28): from the last stop to the first, and back.
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Tab" || e.ctrlKey || e.altKey || e.metaKey || e.defaultPrevented) return;
    const dialog = [...document.querySelectorAll("dialog[open]")].filter((d) => d.matches(":modal")).pop();
    if (!dialog) return;
    const stops = [...dialog.querySelectorAll("button, input, select, textarea, a[href], [tabindex]")]
      .filter((n) => n.tabIndex >= 0 && !n.disabled && n.getClientRects().length &&
        // one stop per group of radio buttons: its checked one, else each
        (n.type !== "radio" || n.checked || !dialog.querySelector(`input[type=radio][name="${CSS.escape(n.name)}"]:checked`)));
    if (!stops.length) return;
    const at = document.activeElement;
    const edge = e.shiftKey ? stops[0] : stops[stops.length - 1];
    if (at !== edge && dialog.contains(at)) return;
    e.preventDefault();
    (e.shiftKey ? stops[stops.length - 1] : stops[0]).focus();
  }, true);

  // Ctrl+Z, Ctrl+Y and Ctrl+0 stay with a control that has a use for them: a text being typed (a
  // text area, a content editable element, an input of text or value). A check box, a radio
  // button, a colour, a slider or a list has no undo of its own and gives them to the document,
  // as a button does; in a view of the panel (#panel-slot: the formatting of a block, the chosen
  // word) they stay dead on such a control, as before, the module of the view owning its history.
  const NO_TEXT = /^(checkbox|radio|button|submit|reset|image|file|color|range)$/;
  function keepsHistoryKeys(t) {
    if (!t || !t.tagName) return false;
    if (t.tagName === "TEXTAREA" || t.isContentEditable) return true;
    if (t.tagName === "INPUT" && !NO_TEXT.test(t.type)) return true;
    if (t.tagName !== "INPUT" && t.tagName !== "SELECT") return false;
    return $("panel-slot").contains(t);
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && pill && pill.escape && !e.defaultPrevented && !document.querySelector("dialog[open]")) {
      const quit = pill;
      hideToolPill(quit.element);
      if (quit.onQuit) { e.preventDefault(); quit.onQuit(); }
      return;
    }
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    // Ctrl+P never starts the printing of the browser, even under a dialog: print.js prints (step 17)
    const printKey = e.key.toLowerCase() === "p" && !e.shiftKey;
    // Ctrl+N never opens a second window of the browser or of WebView2, even under a dialog (step 22)
    const newKey = e.key.toLowerCase() === "n" && !e.shiftKey;
    if (printKey) e.preventDefault();
    if (newKey) e.preventDefault();
    if (document.querySelector("dialog[open]")) return;
    const typing = keepsHistoryKeys(e.target);
    const key = e.key.toLowerCase();
    // a Ctrl+Z or Ctrl+Y a panel already played (formprep.js, formulaire.js: a click on
    // Annuler or Rétablir, its default prevented) is never played a second time (step 30, B14)
    if ((key === "z" || key === "y") && e.defaultPrevented) return;
    let action = null;
    if (key === "o") action = () => openDocument();
    else if (newKey) action = () => newBlank();
    else if (key === "w" && !e.shiftKey) action = () => closeDocument();
    else if (key === "s") action = () => (e.shiftKey ? saveAs() : save());
    else if (!typing && key === "z" && !e.shiftKey) action = () => stepHistory("undo");
    else if (!typing && (key === "y" || (key === "z" && e.shiftKey))) action = () => stepHistory("redo");
    else if (printKey) action = () => (Editor.print ? Editor.print() : notify("error", "L'impression n'est pas disponible."));
    // Ctrl+0 is the zoom of the page at 100 % (step 33, Z1), never the zoom of the browser
    else if (!typing && key === "0" && !e.shiftKey) action = () => resetZoom();
    // Ctrl and plus (the key « = + » with or without Maj, the numeric pad), Ctrl and minus: the
    // steps of « Zoom avant » and « Zoom arrière », nothing when the button has no step left
    else if (!typing && (key === "+" || key === "=" || e.code === "NumpadAdd")) action = () => zoomKey(1);
    else if (!typing && (key === "-" || e.code === "NumpadSubtract")) action = () => zoomKey(-1);
    if (action) {
      e.preventDefault();
      action();
    }
  });

  const viewer = $("viewer");
  document.addEventListener("dragover", (e) => { e.preventDefault(); viewer.classList.add("dragging"); });
  document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) viewer.classList.remove("dragging"); });
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    viewer.classList.remove("dragging");
    // In the window, pywebview hands the full path of the dropped file to Python,
    // which calls Editor._openPath: the document then keeps its own file.
    if (isNative()) return;
    const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) openSource({ file });
  });

  const Editor = {
    state,
    native: false,
    ApiError,
    api,
    notify,
    on,
    refresh,
    registerTool,
    registerPanel,
    panelLead,
    onPageClick,
    pickFile,
    pickSavePath,
    askPassword,   // step 52: « Reprendre » a copy of rescue of a protected PDF
    focusViewer,   // step 52 (B03): the focus to the page shown once a copy of rescue is taken
    messageFor,
    open: openDocument,
    newBlank,
    closeDocument,
    save,
    saveAs,
    askClose,
    openTask,
    currentTask: () => current,
    setTaskBadge,
    showToolPill,
    hideToolPill,
    quitTool,
    showPanelView,
    setPanelOpen,  // step 67: volets.js, apropos.js, options.js
    mayLeaveView,
    holdInput,
    inputPending,
    mayDropInput,
    holdTexts,
    mayApplyTexts,
    clientStep,
    clearClientRedo,
    watchCalls,
    callsAnswered,
    goesOn,
    setZoom,
    showAt,
    icon,
    imageUrl,
    // step 42: what the memory of the images holds, read by the tests
    _kept: () => ({ count: keptImages.size, bytes: keptBytes, max: KEPT_MAX, maxBytes: KEPT_BYTES }),
    _openPath: (path) => openSource({ path }),
  };
  window.Editor = Editor;
  window.addEventListener("pywebviewready", () => { Editor.native = true; });

  async function loadModules() {
    let scripts = [];
    try {
      scripts = (await api("/api/modules")).scripts || [];
    } catch (e) {
      return;
    }
    // Step 32: every script is asked at once; async = false keeps their execution in the
    // order of /api/modules, and a script that fails to load leaves the others running.
    await Promise.all(scripts.map((name) => new Promise((resolve) => {
      const tag = document.createElement("script");
      tag.async = false;
      tag.src = "/static/" + encodeURIComponent(name);
      tag.onload = resolve;
      tag.onerror = () => { notify("error", "Une partie de PurePDF (" + name + ") n'a pas pu être chargée. Relancez l'application."); resolve(); };
      document.body.appendChild(tag);
    })));
  }

  $("stuck-banner").addEventListener("focusin", (e) => {
    const from = e.relatedTarget;
    if (from && !$("stuck-banner").contains(from)) beforeBanner = from;
  });
  $("stuck-wait").addEventListener("click", waitLonger);
  $("stuck-force").addEventListener("click", forceClose);
  $("stuck-restart").addEventListener("click", forceClose);

  Editor.ready = (async () => {
    renderAll();
    // step 31: the page of a new engine after « Fermer de force » says so, once
    if (params.get("forced")) {
      params.delete("forced");
      replaceHash();
      notify("warning", "Le document a été fermé de force.");
    }
    try { await refresh(); } catch (e) { /* message already shown */ }
    await loadModules();
    // A module outside the known groups made the task "Outils": it is shown first,
    // so that what the module added is in view (the real tools never make it).
    if (tasks.has(OTHER_TASK.key)) openTask(OTHER_TASK.key);
    await themeLoaded;
    const toOpen = params.get("open");
    if (toOpen) {
      params.delete("open");
      replaceHash();
      await openSource({ path: toOpen });
    }
  })();

  function replaceHash() {
    window.history.replaceState(null, "", "#" + params.toString());
  }
})();
