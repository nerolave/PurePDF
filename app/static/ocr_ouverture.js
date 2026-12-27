/*
 * ocr_ouverture.js: the proposal to read the text of a PDF that has none (step 84).
 *
 * Once a PDF is opened (open-file or open-path, never « Nouvelle page vierge »), the engine is asked
 * in the background whether no page of it has a text (GET /api/ocr/opening), after the calls of the
 * opening itself. If so, #e84-proposal shows at the top of the page area, on one line where it fits.
 * Each button says under its name, in small italics, what it is for (the words are the user's,
 * 2026-12-27): « Identifier le texte » runs the reading of the tool (EditorOcr.recognise),
 * « Indexer tout le contenu », there when a page is a scan, asks as « Rendre le texte modifiable »
 * of « Corriger » does (EditorScanEdit.choose; the card stays until the conversion starts), the
 * cross hides it until the next opening.
 * It never takes the focus. It leaves with its document, when a reading or a conversion starts,
 * and when a change gave the document a text. Nothing shows when the language files are missing.
 * window.EditorOcrOpening.leave(): a reading starts. asked(): the last question has its answer.
 */
(function () {
  "use strict";

  const OPENS = new Set(["/api/document/open-file", "/api/document/open-path"]);
  const REPLACES = new Set([...OPENS, "/api/blank", "/api/document/close", "/api/convert/images-to-pdf"]);

  const style = document.createElement("style");
  style.textContent = `
    #e84-proposal { box-sizing: border-box; position: absolute; z-index: 5; top: 10px; left: 50%; transform: translateX(-50%);
      width: max-content; max-width: calc(100% - 24px); display: flex; align-items: center;
      gap: 10px 12px; padding: 10px 8px 10px 14px; border-radius: var(--r-lg); background: var(--float);
      box-shadow: var(--float-shadow), inset 4px 0 0 var(--accent); color: var(--text); }
    #e84-proposal[hidden] { display: none; }
    #e84-proposal > .ic { width: 20px; height: 20px; color: var(--accent); flex: none; }
    #e84-proposal p { margin: 0; flex: none; white-space: nowrap; line-height: 1.4; }
    #e84-proposal .e84-actions { display: flex; flex: none; gap: 8px; }
    #e84-proposal .btn { display: block; height: auto; min-width: 0; padding: 6px 12px; text-align: left; line-height: 1.3;
      white-space: nowrap; }
    #e84-proposal .btn[hidden] { display: none; }
    #e84-proposal .btn em { display: block; margin-top: 1px; font-size: 12px; font-weight: 400; color: var(--muted); }
    /* too narrow for one line (place): the message and the cross, then the buttons under them */
    #e84-proposal.e84-narrow { flex-wrap: wrap; }
    #e84-proposal.e84-narrow > .ic { display: none; }
    #e84-proposal.e84-narrow p { flex: 1 1 0; min-width: 0; white-space: normal; }
    #e84-proposal.e84-narrow .e84-actions { order: 1; flex: 1 1 100%; flex-wrap: wrap; margin-right: 6px; min-width: 0; }
    #e84-proposal.e84-narrow .btn { flex: 1 1 auto; max-width: 100%; white-space: normal; }
    #e84-proposal .btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  `;
  document.head.appendChild(style);

  const stage = document.getElementById("stage");
  const card = document.createElement("div");
  card.id = "e84-proposal";
  card.setAttribute("role", "region");
  card.setAttribute("aria-label", "Reconnaissance du texte");
  card.hidden = true;
  const text = document.createElement("p");
  text.setAttribute("role", "status");
  const actions = document.createElement("div");
  actions.className = "e84-actions";
  // a button and what it is for: the name alone names it, the rest describes it
  function choice(id, name, use) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn sm";
    b.setAttribute("aria-label", name);
    b.setAttribute("aria-describedby", id);
    const small = document.createElement("em");
    small.id = id;
    small.textContent = use;
    b.append(name, small);
    return b;
  }
  const read = choice("e84-read-use", "Identifier le texte", "pour rechercher et copier");
  const convert = choice("e84-convert-use", "Indexer tout le contenu", "pour modifier le texte");
  const later = document.createElement("button");
  later.type = "button";
  later.className = "tb icon";
  later.title = "Fermer";
  later.setAttribute("aria-label", "Fermer");
  later.append(Editor.icon("x"));
  actions.append(read, convert);
  card.append(Editor.icon("ocr"), text, actions, later);
  stage.prepend(card);

  let question = 0;     // each opening, and each end of the proposal, drops the answers before it
  let answered = false;
  let revision = null;  // the state of the document the proposal was last checked on

  // The first page starts under the card, never behind it: its top stays readable and in reach of
  // a click; the view keeps its place when the card comes or leaves.
  const viewer = document.getElementById("viewer");
  const padding = () => parseFloat(getComputedStyle(viewer).paddingTop) || 0;
  function makeRoom(px) {
    const scrolled = viewer.scrollTop > 0;
    const before = padding();
    viewer.style.paddingTop = "";  // the padding of app.css, the least there is
    if (px > padding()) viewer.style.paddingTop = px + "px";
    if (scrolled) viewer.scrollTop += padding() - before;
  }

  // under the pills of the top of the page area (the tool in use, « Rechercher ») and its strips
  function place() {
    if (card.hidden) return;
    let top = 10;
    for (const other of stage.querySelectorAll(":scope > .float.ctx, :scope > #scanedit-analysis")) {
      if (!other.hidden && other.getClientRects().length) top = Math.max(top, other.offsetTop + other.offsetHeight + 8);
    }
    card.style.top = top + "px";
    card.classList.remove("e84-narrow");
    card.classList.toggle("e84-narrow", card.scrollWidth > card.clientWidth);
    makeRoom(top + card.offsetHeight + 10);
  }
  new MutationObserver(place).observe(stage, { subtree: true, childList: true, attributes: true, attributeFilter: ["hidden"] });
  new ResizeObserver(place).observe(stage);  // the window, or a pane folded or unfolded

  function hide() {
    if (card.hidden) return;
    const inside = card.contains(document.activeElement);
    card.hidden = true;
    text.textContent = "";
    makeRoom(0);
    if (inside) Editor.focusViewer();
  }

  function leave() {
    question += 1;
    answered = true;
    hide();
  }

  // resolves to {propose, scan}, or null when another question or the end of the proposal came first
  async function ask() {
    const mine = ++question;
    answered = false;
    let found = { propose: false, scan: false };
    try {
      await Editor.callsAnswered();
      if (await window.EditorOcr.available()) {
        found = await Editor.api("/api/ocr/opening", { quiet: true, background: true });
      }
    } catch (e) { /* no proposal */ }
    if (mine !== question) return null;
    answered = true;
    return found;
  }

  // no scan: letters drawn as shapes, or pictures on a page; the reading only is of use there
  function say(scan) {
    convert.hidden = !scan;
    if (!text.textContent) text.textContent = "Le PDF est en mode image";
    place();
  }

  async function opened() {
    hide();
    const found = await ask();
    if (!found || !found.propose || !Editor.state.doc) return;
    revision = Editor.state.doc.revision;
    card.hidden = false;
    say(found.scan);
  }

  // the document changed under the proposal: a text it has now ends it
  async function again() {
    revision = Editor.state.doc.revision;
    const found = await ask();
    if (!found) return;
    if (found.propose) say(found.scan);
    else hide();
  }

  read.addEventListener("click", () => { leave(); window.EditorOcr.recognise(); });
  convert.addEventListener("click", () => window.EditorScanEdit.choose());
  later.addEventListener("click", leave);
  Editor.watchCalls({ after: (path) => {
    if (OPENS.has(path)) opened();
    else if (REPLACES.has(path)) leave();
  } });
  Editor.on("change", (state) => {
    if (card.hidden) return;
    if (!state.doc) leave();
    else if (state.doc.revision !== revision) again();
  });

  window.EditorOcrOpening = { leave, asked: () => answered };
})();
