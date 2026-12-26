/*
 * imprimer.js: the window « Imprimer », with every choice of a printing and its preview.
 *
 * print.js opens it (Ctrl+P, the button, « Imprimer une plage ») when the server can talk to the
 * printers of this PC (Editor.imprimer.ready: GET /api/imprimer, `direct`); elsewhere (a Mac, no
 * printer installed) print.js keeps its own window of the pages, then the window of the system.
 *
 * Left, the choices: printer, pages, layout (Taille, Affiche, Multiple, Livret), paper, comments.
 * Right, the sheet as it will come out: the image and its facts are given by the server
 * (POST /api/imprimer/apercu), which lays the pages out for the printer with the same code. The
 * dashed frame is what the printer can reach. « Imprimer » sends the sheets to the printer
 * (/start, /progress, /cancel), with no other question; « Propriétés » opens the window of the
 * driver; « Fenêtre de Windows » hands over to window.print() (print.js).
 *
 * Editor.imprimer: ready() -> boolean; ask(range) -> null once closed or printed, or {all, pages}
 * when the window of Windows is asked for these pages.
 *
 * Each opening starts again from the printer by default and its settings, « Propriétés » of this session
 * included: nothing chosen for a printing surprises at the next one. The quality alone stays.
 * While the window is open, what the user chose (`wanted`) outlives the reading of a printer.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;   // Editor.pageScope (pages.js) is loaded after this script, read at the opening

  const POLL_MS = 250;
  const WAIT_MS = 140;      // of a typing or a click before the preview is asked again
  const NB = "\u00a0";
  const STATES = {
    offline: "Hors ligne", no_paper: "Plus de papier", jam: "Bourrage de papier", door: "Capot ouvert",
    no_toner: "Plus d'encre", low_toner: "Encre presque vide", paused: "En pause",
    attention: "Demande votre attention", error: "En erreur",
  };
  const FIELDS = { scale: "L'échelle", poster_scale: "L'échelle de l'affiche", overlap: "Le recouvrement", copies: "Le nombre de copies", cols: "Le nombre de colonnes", rows: "Le nombre de lignes" };
  const MESSAGES = {
    printer_unknown: "Cette imprimante n'est plus installée. Choisissez-en une autre.",
    printer_gone: "Windows ne trouve plus cette imprimante. Choisissez-en une autre.",
    printer_silent: "Cette imprimante ne répond pas. Vérifiez qu'elle est allumée, ou choisissez-en une autre.",
    printer_refused: "L'imprimante a refusé l'impression. Vérifiez son état, puis recommencez.",
    print_failed: "L'impression n'a pas abouti. Recommencez.",
    print_no_write: "Le fichier n'a pas pu être écrit. S'il est ouvert ailleurs, fermez-le, ou choisissez un autre nom.",
    print_busy: "Une impression est déjà en cours\u00a0: attendez sa fin.",
    print_no_duplex: "Cette imprimante n'imprime que d'un côté. Choisissez « Recto seul ».",
    print_too_small: "Il ne reste pas assez de place sur la feuille. Réduisez le nombre de pages ou le recouvrement.",
    print_too_long: (d) => "Cette impression ferait " + whole(d.count) + " faces, " + whole(d.most) + " au plus. Choisissez moins de pages.",
    print_poster_large: (d) => "Cette affiche demanderait " + whole(d.count) + " feuilles par page, " + whole(d.most) + " au plus. Réduisez l'échelle.",
    print_no_page: (d) => "Aucune page " + (d.subset === "odd" ? "impaire" : "paire") + " dans ce choix.",
    print_bad_number: (d) => (FIELDS[d.key] || "Ce nombre") + " va de " + whole(d.low) + " à " + whole(d.high) + ".",
    bad_pages: "Ces pages n'existent pas dans le document.",
    stale_revision: "Le document vient de changer. Choisissez de nouveau les pages.",
    is_current_document: "Ce fichier est celui du document ouvert\u00a0: choisissez un autre nom.",
    wrong_extension: (d) => "Le nom du fichier doit se terminer par " + (d.extension || "") + ".",
  };

  function whole(n) { return Number(n || 0).toLocaleString("fr-FR"); }
  function plural(n, one, many) { return whole(n) + NB + (n > 1 ? many : one); }
  function messageOf(e) {
    const m = MESSAGES[e && e.code];
    return typeof m === "function" ? m((e && e.data) || {}) : m || Editor.messageFor(e);
  }
  const post = (path, json, opts) => Editor.api("/api/imprimer/" + path, { json, quiet: true, ...(opts || {}) });

  // ---- the window ---------------------------------------------------------------------------

  const radio = (name, value, text, checked) =>
    '<label class="pr-check"><input type="radio" name="pr-' + name + '" value="' + value + '"' + (checked ? " checked" : "") + "><span>" + text + "</span></label>";
  const check = (id, text, checked, title) =>
    '<label class="pr-check"' + (title ? ' title="' + title + '"' : "") + '><input type="checkbox" id="pr-' + id + '"' + (checked ? " checked" : "") + "><span>" + text + "</span></label>";
  const number = (id, text, value, low, high, unit) =>
    '<label class="pr-num"><span class="lb">' + text + '</span><span class="pr-unit"><input type="number" class="in" id="pr-' + id +
    '" value="' + value + '" min="' + low + '" max="' + high + '" step="1">' + (unit ? "<i>" + unit + "</i>" : "") + "</span></label>";
  const select = (id, text, options) =>
    '<label class="pr-field"><span class="lb">' + text + '</span><select id="pr-' + id + '">' +
    options.map(([v, t]) => '<option value="' + v + '">' + t + "</option>").join("") + "</select></label>";
  const card = (id, title, inner) =>
    '<section class="pr-card" aria-labelledby="pr-h-' + id + '"><h3 id="pr-h-' + id + '">' + title + "</h3>" + inner + "</section>";
  const mini = (d) => '<svg class="pr-mini" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="' + d + '"/></svg>';
  const MODES = [
    ["size", "Taille", "M6 3.500h12v17H6z"],
    ["multiple", "Multiple", "M4 3.500h16v17H4zM12 3.500v17M4 12h16"],
    ["booklet", "Livret", "M12 6v14M12 6C9.500 4.500 6.500 4.500 3.500 5v13.500c3-.5 6-.5 8.500 1.500 2.500-2 5.500-2 8.500-1.500V5c-3-.5-6-.5-8.500 1"],
    ["poster", "Affiche", "M4 3.500h16v17H4zM4 9h2M8 9h2M12 9h2M16 9h2M12 4v2M12 8v2M12 12v2M12 16v2"],
  ];

  let dialog = null;
  let $ = null;
  let scope = null;
  let printers = null;      // the answer of GET /api/imprimer
  let able = null;          // what the chosen printer can do, null while it is read
  let shown = null;         // the facts of the side shown
  let side = 0;
  let turn = 0;             // the number of the last preview asked: an older answer is dropped
  let timer = null;
  let reading = 0;
  let running = false;      // a printing is on its way
  let stopping = false;
  let handOver = null;      // {all, pages} for the window of Windows
  let wanted = {};          // what the user chose since the opening: field -> value
  let eager = false;        // Entrée pressed while the printer was read: printed once it has answered
  const KEPT = ["copies", "gray", "duplex", "bin", "paper", "orientation", "faces"];

  function build() {
    dialog = document.createElement("dialog");
    dialog.id = "print-dialog";
    dialog.className = "dlg pr-dlg";
    dialog.setAttribute("aria-labelledby", "pr-title");
    dialog.innerHTML = '<form method="dialog" novalidate><div class="dlg-h"><h2 id="pr-title">Imprimer</h2>' +
      '<button type="button" class="tb icon dlg-close" aria-label="Fermer" title="Fermer"></button></div>' +
      '<div class="pr-body"><div class="pr-opts" id="pr-opts">' +
      card("printer", "Imprimante",
        '<div class="pr-line"><select id="pr-printer" aria-label="Imprimante"></select>' +
        '<button type="button" class="btn sm" id="pr-props" title="Tous les réglages propres à cette imprimante">Propriétés</button></div>' +
        '<p class="pr-state" id="pr-state" role="status"></p>' +
        '<div class="pr-line pr-top">' + number("copies", "Copies", 1, 1, 999) +
        '<div class="pr-stack">' + check("collate", "Copies assemblées", true, "Chaque copie sort entière, l'une après l'autre") +
        check("gray", "Noir et blanc") + check("light", "Économiser l'encre", false, "Imprime en plus clair") + "</div></div>") +
      card("pages", "Pages", '<div id="pr-scope"></div><div class="pr-grid">' +
        select("subset", "Dans ce choix", [["all", "Toutes les pages"], ["odd", "Pages impaires"], ["even", "Pages paires"]]) +
        '<div class="pr-stack pr-end">' + check("reverse", "Dernière feuille en premier") + "</div></div>") +
      card("layout", "Mise en page", '<div class="segb pr-modes" role="group" aria-labelledby="pr-h-layout">' +
        MODES.map(([k, t, d]) => '<button type="button" data-mode="' + k + '" aria-pressed="' + (k === "size") + '">' + mini(d) + "<span>" + t + "</span></button>").join("") + "</div>" +
        '<div class="pr-pane" data-pane="size" role="radiogroup" aria-label="Taille des pages">' +
        radio("fit", "shrink", "Réduire les pages trop grandes", true) + radio("fit", "fit", "Ajuster à la feuille") +
        radio("fit", "actual", "Taille réelle") + '<span class="pr-custom">' + radio("fit", "custom", "Échelle") +
        '<span class="pr-unit"><input type="number" class="in" id="pr-scale" value="100" min="1" max="1000" step="1" aria-label="Échelle en pour cent"><i>%</i></span></span></div>' +
        '<div class="pr-pane" data-pane="multiple" hidden><div class="pr-grid">' +
        select("per", "Pages par feuille", [["2x1", "2"], ["2x2", "4"], ["2x3", "6"], ["2x4", "8"], ["3x3", "9"], ["4x4", "16"], ["custom", "Personnalisé"]]) +
        select("order", "Ordre", [["horizontal", "En lignes"], ["horizontal_reversed", "En lignes, de droite à gauche"], ["vertical", "En colonnes"], ["vertical_reversed", "En colonnes, de droite à gauche"]]) +
        '</div><div class="pr-grid" id="pr-own" hidden>' + number("cols", "Colonnes", 2, 1, 10) + number("rows", "Lignes", 2, 1, 10) + "</div>" +
        check("border", "Tracer le bord des pages") + check("turn", "Tourner les pages pour gagner de la place", true) + "</div>" +
        '<div class="pr-pane" data-pane="booklet" hidden><div class="pr-grid">' +
        select("faces", "Faces imprimées", [["both", "Recto et verso"], ["front", "Rectos seulement"], ["back", "Versos seulement"]]) +
        select("binding", "Reliure", [["left", "À gauche"], ["right", "À droite"]]) +
        '</div><p class="pr-hint" id="pr-booklet-hint"></p></div>' +
        '<div class="pr-pane" data-pane="poster" hidden><div class="pr-grid">' +
        number("poster-scale", "Échelle", 200, 1, 1000, "%") + number("overlap", "Recouvrement", 5, 0, 50, "mm") + "</div>" +
        check("marks", "Repères de coupe", true) + check("label", "Nom et rang sous chaque feuille", true) + "</div>") +
      card("paper", "Papier", '<div class="pr-grid">' + select("paper", "Format", []) + select("bin", "Bac", []) +
        select("orientation", "Orientation", [["auto", "Selon la page"], ["portrait", "Portrait"], ["landscape", "Paysage"]]) +
        select("duplex", "Faces", [["off", "Recto seul"], ["long", "Recto verso, bord long"], ["short", "Recto verso, bord court"]]) +
        select("quality", "Qualité", [["fine", "Fine"], ["normal", "Normale, plus rapide"]]) +
        select("comments", "Annotations", [["marks", "Surlignages, sans les commentaires"], ["numbered", "Avec les commentaires, à la fin"], ["none", "Document seul"]]) + "</div>") +
      '</div><div class="pr-view"><div class="pr-stage" id="pr-stage"><div class="pr-sheet" id="pr-sheet" hidden><img id="pr-image" alt="">' +
      '<div class="pr-reach" id="pr-reach"></div></div><p class="pr-wait" id="pr-wait"></p></div>' +
      '<div class="pr-nav"><button type="button" class="tb icon" id="pr-prev" aria-label="Face précédente" title="Face précédente"></button>' +
      '<input type="range" id="pr-slide" min="1" max="1" value="1" aria-label="Face montrée">' +
      '<button type="button" class="tb icon" id="pr-next" aria-label="Face suivante" title="Face suivante"></button></div>' +
      '<p class="pr-where" id="pr-where"></p><dl class="pr-facts" id="pr-facts"></dl>' +
      '<p class="pr-warn" id="pr-warn" role="status" hidden></p></div></div>' +
      '<p class="error pr-error" id="pr-error" role="alert" hidden></p>' +
      '<div class="actions dlg-f"><button type="button" class="btn lg ghost" id="pr-system" title="La fenêtre d\'impression de Windows, sans aperçu ni mise en page">Fenêtre de Windows</button>' +
      '<div class="pr-run" id="pr-run" hidden><progress id="pr-bar" max="1" value="0" aria-labelledby="pr-text"></progress><span id="pr-text" role="status"></span></div>' +
      '<span class="grow"></span><button type="submit" class="btn lg primary" value="ok" id="pr-ok">Imprimer</button>' +
      '<button type="submit" class="btn lg ghost" value="cancel" id="pr-close" formnovalidate>Fermer</button></div></form>';
    document.body.appendChild(dialog);
    $ = (id) => dialog.querySelector("#pr-" + id);
    dialog.querySelector(".dlg-close").appendChild(Editor.icon("x"));
    $("prev").appendChild(Editor.icon("chevr", "pr-back"));
    $("next").appendChild(Editor.icon("chevr"));
    scope = Editor.pageScope.field(() => again(true));
    $("scope").appendChild(scope.element);
    wire();
  }

  function wire() {
    // core.js closes the window of any .dlg-close: not this one while a printing is on its way
    dialog.querySelector(".dlg-close").addEventListener("click", (e) => { e.stopPropagation(); leave(); });
    dialog.addEventListener("cancel", (e) => { if (running) { e.preventDefault(); stop(); } });
    // the browser lets a second Échap close a window whatever « cancel » answers: the key itself is held
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && running && dialog.open) { e.preventDefault(); e.stopPropagation(); stop(); }
    }, true);
    dialog.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || able || running || e.target.closest("button, select")) return;
      e.preventDefault();
      if (reading && $("printer").value) { eager = true; $("state").textContent = "Lecture de l'imprimante… L'impression suivra."; }
    });
    dialog.querySelector("form").addEventListener("submit", (e) => {
      e.preventDefault();
      if (e.submitter && e.submitter.value === "cancel") leave();
      else send();
    });
    $("printer").addEventListener("change", () => readPrinter("imprimante"));
    $("props").addEventListener("click", () => readPrinter("proprietes"));
    $("opts").addEventListener("change", (e) => {
      eager = false;
      if (e.target.closest("#pr-scope") || e.target.id === "pr-printer") return;
      say("");
      keep(e.target);
      depend();
      again(!["pr-gray", "pr-light", "pr-quality", "pr-copies", "pr-collate"].includes(e.target.id));
    });
    $("opts").addEventListener("input", (e) => {
      eager = false;
      if (e.target.type !== "number") return;
      say("");
      keep(e.target);
      if (e.target.id === "pr-copies") depend();      // before Tab looks for its next stop
      if (e.target.id === "pr-scale") dialog.querySelector('input[name="pr-fit"][value="custom"]').checked = true;
      again(e.target.id !== "pr-copies");
    });
    dialog.querySelectorAll(".pr-modes button").forEach((b) => b.addEventListener("click", () => { eager = false; say(""); setMode(b.dataset.mode); again(true); }));
    $("prev").addEventListener("click", () => show(side - 1));
    $("next").addEventListener("click", () => show(side + 1));
    $("slide").addEventListener("input", () => show(Number($("slide").value) - 1));
    $("system").addEventListener("click", async () => {
      const got = await scope.read();
      if (!got || running || !dialog.open) return;
      const parity = $("subset").value;
      const pages = parity === "all" ? got.pages : got.pages.filter((n) => n % 2 === (parity === "odd" ? 0 : 1));
      if (!pages.length) { say(messageOf({ code: "print_no_page", data: { subset: parity } })); return; }
      handOver = { all: got.all && parity === "all", pages };
      dialog.close("system");
    });
  }

  const mode = () => dialog.querySelector('.pr-modes button[aria-pressed="true"]').dataset.mode;

  function setMode(value) {
    dialog.querySelectorAll(".pr-modes button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === value)));
    dialog.querySelectorAll(".pr-pane").forEach((p) => { p.hidden = p.dataset.pane !== value; });
    depend();
  }

  function keep(field) {
    const key = field.id.replace("pr-", "");
    if (KEPT.includes(key)) wanted[key] = field.type === "checkbox" ? field.checked : field.value;
  }

  const wish = (key, value) => (key in wanted ? wanted[key] : value);

  // what a choice shows, hides or forbids
  function depend() {
    const booklet = mode() === "booklet";
    const poster = mode() === "poster";
    $("own").hidden = $("per").value !== "custom";
    $("duplex").disabled = !able || !able.duplex || booklet || poster;
    // the pieces of a poster are joined side by side: one face only, whatever the printer does
    if (able) $("duplex").value = able.duplex && !poster ? wish("duplex", able.now.duplex) : "off";
    $("orientation").disabled = booklet;
    $("collate").disabled = !(Number($("copies").value) > 1);
    const both = $("faces").querySelector('[value="both"]');
    both.disabled = !!able && !able.duplex && !able.file;
    const faces = wish("faces", "both");
    $("faces").value = both.disabled && faces === "both" ? "front" : faces;
    $("booklet-hint").textContent = both.disabled
      ? "Cette imprimante n'imprime que d'un côté\u00a0: imprimez les rectos, remettez les feuilles dans le bac, puis imprimez les versos."
      : "Pliez les feuilles ensemble au milieu\u00a0: les pages se suivent.";
  }

  // ---- the printer --------------------------------------------------------------------------

  function fill(box, options, value) {
    box.replaceChildren(...options.map(([v, text]) => {
      const o = document.createElement("option");
      o.value = String(v);
      o.textContent = text;
      return o;
    }));
    if (options.some(([v]) => String(v) === String(value))) box.value = String(value);
    box.disabled = options.length < 2;
  }

  function say(text) {
    $("error").textContent = text || "";
    $("error").hidden = !text;
  }

  async function readPrinter(how) {
    const mine = ++reading;
    const name = $("printer").value;
    const asks = how === "proprietes";
    const before = able;
    if (!asks) able = null;
    eager = false;
    turn += 1;
    $("ok").disabled = true;
    $("props").disabled = true;
    $("opts").inert = asks;
    say("");
    $("state").className = "pr-state";
    $("state").textContent = asks ? "Réglez l'imprimante dans sa fenêtre, puis validez." : "Lecture de l'imprimante…";
    let got;
    try {
      got = await post(how, { printer: name }, { background: true });
    } catch (e) {
      if (mine !== reading || !dialog.open) return;
      $("opts").inert = false;
      $("props").disabled = false;
      $("state").textContent = "";
      if (!able) { wait(""); fill($("paper"), [], ""); fill($("bin"), [], ""); }
      else { describe(); $("ok").disabled = false; again(false); }
      say(messageOf(e));
      return;
    }
    if (mine !== reading || !dialog.open) return;
    $("opts").inert = false;
    $("props").disabled = false;
    able = got;
    describe();
    if (asks && got.changed) follows(before.now, got.now);
    if (!asks || got.changed) take();
    depend();
    $("ok").disabled = false;
    if (document.activeElement === document.body || document.activeElement === dialog) $("ok").focus();
    if (asks) $("props").focus();
    again(true);
    if (eager) send();
  }

  // the window of the driver was validated: what it changed takes the place of what was chosen here
  function follows(before, now) {
    for (const key of ["gray", "duplex", "bin", "paper"]) if (before[key] !== now[key]) delete wanted[key];
    if (before.landscape !== now.landscape) delete wanted.orientation;
    if (before.copies !== now.copies || !("copies" in wanted)) wanted.copies = String(now.copies);
  }

  function describe() {
    const bad = able.state.length > 0;
    const words = bad ? able.state.map((s) => STATES[s] || STATES.error) : ["Prête"];
    if (able.jobs) words.push(plural(able.jobs, "document en attente", "documents en attente"));
    if (able.location) words.push(able.location);
    if (able.file) words.push("écrit un fichier " + able.file);
    else words.push([able.color ? "couleur" : "noir et blanc", able.duplex ? "recto verso" : "recto seul"].join(", "));
    $("state").className = "pr-state " + (bad ? "is-bad" : "is-ok");
    $("state").textContent = words.join(" · ");
  }

  // the choices follow the printer: its papers, its trays, and what its settings say where the user
  // said nothing
  function take() {
    const now = able.now;
    const papers = able.papers.map((p) => [p.id, p.name || "Format personnalisé"]);
    const among = (list, key, value) => (list.some(([id]) => String(id) === String(wanted[key])) ? wanted[key] : value);
    papers.push(["page", "Selon la page du PDF"]);
    fill($("paper"), papers, among(papers, "paper", now.paper));
    const bins = able.bins.map((b) => [b.id, b.name]);
    // a tray the list does not name (« selon le papier ») is left to the printer, never replaced
    if (!able.bins.some((b) => b.id === now.bin)) bins.unshift(["", bins.length ? "Réglage de l'imprimante" : "Automatique"]);
    fill($("bin"), bins, among(bins, "bin", bins[0][0] === "" ? "" : now.bin));
    $("gray").checked = !able.color || wish("gray", now.gray);
    $("gray").disabled = !able.color;
    $("copies").value = wish("copies", "1");
    $("orientation").value = wish("orientation", now.landscape ? "landscape" : "auto");
  }

  // ---- the settings -------------------------------------------------------------------------

  const amount = (id) => { const v = $(id).value.trim(); return v === "" ? NaN : Number(v); };

  function settings(pages) {
    const fit = dialog.querySelector('input[name="pr-fit"]:checked').value;
    const m = mode();
    const own = $("per").value === "custom";
    const [cols, rows] = own ? [amount("cols"), amount("rows")] : $("per").value.split("x").map(Number);
    const s = {
      printer: $("printer").value, revision: pages.revision, pages: pages.pages,
      subset: $("subset").value, reverse: $("reverse").checked, mode: m,
      orientation: $("orientation").value, paper: $("paper").value === "page" ? "page" : Number($("paper").value),
      bin: $("bin").value === "" ? null : Number($("bin").value), copies: amount("copies"), collate: $("collate").checked,
      gray: $("gray").checked, light: $("light").checked, quality: $("quality").value, comments: $("comments").value,
      duplex: m === "poster" ? "off" : m === "booklet" ? ($("faces").value === "both" && able.duplex ? "short" : "off") : $("duplex").value,
    };
    // only what the layout chosen reads: a number left wrong in a pane out of sight refuses nothing
    if (m === "size") Object.assign(s, { fit }, fit === "custom" ? { scale: amount("scale") } : {});
    if (m === "multiple") Object.assign(s, { cols, rows, swap: !own, order: $("order").value, border: $("border").checked, turn: $("turn").checked });
    if (m === "booklet") Object.assign(s, { faces: $("faces").value, binding: $("binding").value });
    if (m === "poster") Object.assign(s, { poster_scale: amount("poster-scale"), overlap: amount("overlap"), marks: $("marks").checked, label: $("label").checked });
    // a field left empty is a number out of its bounds for the server, which says them
    for (const k of Object.keys(s)) if (typeof s[k] === "number" && Number.isNaN(s[k])) s[k] = -1;
    return s;
  }

  // ---- the preview --------------------------------------------------------------------------

  function again(first) {
    if (!dialog.open || running) return;
    if (first) side = 0;
    turn += 1;
    clearTimeout(timer);
    timer = setTimeout(preview, WAIT_MS);
  }

  function show(index) {
    if (!shown || running) return;
    side = Math.max(0, Math.min(index, shown.sides - 1));
    again(false);
  }

  function wait(text) {
    $("wait").textContent = text;
    $("sheet").hidden = true;
    $("facts").replaceChildren();
    $("where").textContent = "";
    $("warn").hidden = true;
    $("slide").disabled = $("prev").disabled = $("next").disabled = true;
    shown = null;
  }

  async function preview() {
    if (!able || !dialog.open) return;
    const mine = turn;
    const pages = await scope.read(true);
    if (mine !== turn || !dialog.open) return;
    if (!pages) { wait("Écrivez les pages à imprimer."); return; }
    let got;
    try {
      got = await post("apercu", { settings: settings(pages), side }, { background: true });
    } catch (e) {
      if (mine !== turn || !dialog.open) return;
      wait(messageOf(e));
      if (e.code === "stale_revision") Editor.refresh().catch(() => {});
      return;
    }
    if (mine !== turn || !dialog.open) return;
    draw(got);
  }

  const mm = (v) => v[0].toLocaleString("fr-FR") + " × " + v[1].toLocaleString("fr-FR") + NB + "mm";

  function draw(got) {
    shown = got;
    side = got.side;
    $("wait").textContent = "";
    $("image").src = got.image;
    const sheet = $("sheet");
    sheet.hidden = false;
    sheet.style.setProperty("--ratio", String(got.ratio));
    const [x0, y0, x1, y1] = got.reach.map((v) => v * 100);
    Object.assign($("reach").style, { left: x0 + "%", top: y0 + "%", right: 100 - x1 + "%", bottom: 100 - y1 + "%" });
    $("reach").hidden = x0 < 0.05 && y0 < 0.05 && x1 > 99.95 && y1 > 99.95;
    const inside = got.pages.filter((p) => p < got.count).map((p) => p + 1);
    const face = got.face ? (got.face === "front" ? ", recto" : ", verso") : "";
    const where = "Feuille " + whole(got.sheet) + " sur " + whole(got.sheets) + face;
    const held = !got.pages.length ? "face blanche" : !inside.length ? "commentaires"
      : (inside.length > 1 ? "pages " : "page ") + inside.join(", ");
    $("where").textContent = where + NB + ": " + held;
    $("image").alt = "Aperçu, " + where.toLowerCase() + ", " + held;
    const facts = [["Papier", (got.paper.name ? got.paper.name + ", " : "") + mm(got.paper.size)]];
    if (got.document) facts.push(["Page du PDF", mm(got.document) + (got.document_paper ? " (" + got.document_paper + ")" : "")]);
    if (got.scale !== null) facts.push(["Échelle", got.scale.toLocaleString("fr-FR") + NB + "%"]);
    const copies = amount("copies");
    const total = got.sheets * (copies >= 1 ? copies : 1);
    facts.push(["À sortir", plural(total, "feuille", "feuilles") + " pour " + plural(got.printed, "page", "pages") +
      (copies > 1 ? " en " + plural(copies, "copie", "copies") : "")]);
    $("facts").replaceChildren(...facts.flatMap(([k, v]) => {
      const dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = k;
      dd.textContent = v;
      return [dt, dd];
    }));
    $("warn").hidden = !got.cut;
    $("warn").textContent = got.cut ? "Le bord de la page sort du cadre pointillé\u00a0: l'imprimante ne l'atteint pas. « Ajuster à la feuille » l'imprime en entier." : "";
    const slide = $("slide");
    slide.max = String(got.sides);
    slide.value = String(side + 1);
    slide.setAttribute("aria-valuetext", where);
    slide.disabled = got.sides < 2;
    $("prev").disabled = side <= 0;
    $("next").disabled = side >= got.sides - 1;
  }

  // ---- the printing -------------------------------------------------------------------------

  function busy(on) {
    running = on;
    stopping = false;
    $("opts").inert = on;
    dialog.querySelector(".pr-nav").inert = on;
    $("system").hidden = on;
    $("run").hidden = !on;
    $("ok").disabled = on;
    $("close").textContent = on ? "Annuler" : "Fermer";
    $("close").disabled = false;
    if (on) {
      $("bar").value = 0;
      $("text").textContent = "Préparation…";
      dialog.focus();      // never « Annuler »: a second Entrée would give the printing up
    }
  }

  function stop() {
    if (stopping) return;
    stopping = true;
    $("close").disabled = true;
    $("text").textContent = "Arrêt de l'impression…";
    post("cancel", {}, { background: true }).catch(() => {});
  }

  // said in the window, or beside it if it was closed meanwhile
  function tell(text, kind) {
    if (dialog.open) say(text);
    else Editor.notify(kind || "error", text);
  }

  function leave() {
    if (running) stop();
    else dialog.close("cancel");
  }

  async function begin(body) {
    for (;;) {
      try {
        return await post("start", body, { long: true });
      } catch (e) {
        if (e.code !== "file_exists" || body.overwrite) throw e;
        if (!window.confirm("Le fichier « " + ((e.data && e.data.path) || body.output) + " » existe déjà. Le remplacer\u00a0?")) return null;
        body.overwrite = true;
      }
    }
  }

  async function send() {
    if (running || !able || $("ok").disabled) return;
    $("ok").disabled = true;
    say("");
    const printer = able;
    eager = false;
    try {
      const pages = await scope.read();
      if (!pages || !dialog.open) return;
      const body = { settings: settings(pages) };
      if (printer.file) {
        const name = ((Editor.state.doc && Editor.state.doc.name) || "document").replace(/\.pdf$/i, "");
        const path = await Editor.pickSavePath({ suggested: name + " imprimé" + printer.file });
        if (!path || !dialog.open) return;
        body.output = path;
        if (Editor.native) body.overwrite = true;   // the window of Windows has asked
      }
      busy(true);          // from here Échap and « Annuler » give the printing up, its answer awaited or not
      const first = await begin(body);
      if (!first) { busy(false); return; }
      if (stopping) await post("cancel", {}, { background: true }).catch(() => {});
      const last = await follow();
      busy(false);
      if (last.state === "done") {
        if (dialog.open) dialog.close("done");
        Editor.notify("success", body.output ? "Document imprimé dans le fichier\u00a0: " + body.output + "."
          : "Document envoyé à l'imprimante « " + printer.name + " ».");
      } else if (last.state === "cancelled") {
        tell(body.output ? "Impression annulée. Aucun fichier n'a été écrit."
          : "Impression annulée. Les feuilles déjà envoyées peuvent encore sortir.", "info");
      } else {
        tell(messageOf({ code: (last.error && last.error.error) || "print_failed" }));
      }
    } catch (e) {
      if (running) busy(false);
      tell(messageOf(e));
      if (e.code === "stale_revision") Editor.refresh().then(() => scope.reset({ stale: true })).catch(() => {});
    } finally {
      if (dialog.open) {
        $("ok").disabled = !able;
        if (document.activeElement === document.body || document.activeElement === dialog) $("ok").focus();
      }
    }
  }

  async function follow() {
    let errors = 0;
    for (;;) {
      await new Promise((r) => setTimeout(r, POLL_MS));
      let now;
      try {
        now = await Editor.api("/api/imprimer/progress", { quiet: true, background: true });
        errors = 0;
      } catch (e) {
        if (++errors < 20) continue;
        return { state: "failed" };
      }
      if (now.state !== "running") return now;
      $("bar").max = now.total || 1;
      $("bar").value = now.done;
      if (!stopping) $("text").textContent = now.done ? "Face " + whole(Math.min(now.done + 1, now.total)) + " sur " + whole(now.total) : "Préparation…";
    }
  }

  // ---- the opening --------------------------------------------------------------------------

  async function ready() {
    try {
      printers = await Editor.api("/api/imprimer", { quiet: true, background: true });
      return !!printers.direct;
    } catch (e) {
      return false;
    }
  }

  function ask(range) {
    if (!dialog) build();
    const quality = $("quality").value;
    dialog.querySelector("form").reset();
    $("quality").value = quality;
    wanted = {};
    fill($("printer"), printers.printers.map((n) => [n, n]), printers.default);
    $("printer").disabled = false;
    scope.reset();
    if (range === true) scope.element.querySelector('input[value="range"]').checked = true;
    $("comments").value = Editor.annoter && Editor.annoter.printing && Editor.annoter.printing() ? "numbered" : "marks";
    setMode("size");
    side = 0;
    handOver = null;
    wait("Préparation de l'aperçu…");
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => {
        turn += 1;
        reading += 1;
        clearTimeout(timer);
        $("image").removeAttribute("src");
        resolve(handOver);
      }, { once: true });
      dialog.returnValue = "";
      dialog.showModal();
      if (range === true) scope.input.focus();
      else { $("opts").scrollTop = 0; dialog.focus(); }
      readPrinter("imprimante");
    });
  }

  // ---- closing meanwhile ---------------------------------------------------------------------

  // The window or the tab closed during a printing would cut it without a word: it is asked first,
  // and the printing given up is over before the closing goes on.
  async function mayClose() {
    if (!running) return true;
    if (!window.confirm("Une impression est en cours\u00a0: fermer maintenant l'arrête. Fermer quand même\u00a0?")) return false;
    if (running) stop();
    for (let i = 0; running && i < 100; i++) await new Promise((r) => setTimeout(r, 100));
    if (dialog.open) dialog.close("cancel");
    return true;
  }
  for (const name of ["askClose", "closeDocument"]) {
    const real = Editor[name];
    Editor[name] = async (...args) => { if (await mayClose()) return real(...args); };
  }

  Editor.imprimer = { ready, ask };
})();
