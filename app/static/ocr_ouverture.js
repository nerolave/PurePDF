/*
 * ocr_ouverture.js: the proposal to read the text of a PDF that has none (step 84).
 *
 * Once a PDF is opened (open-file or open-path, never « Nouvelle page vierge »), the engine is asked
 * in the background whether no page of it has a text (GET /api/ocr/opening), after the calls of the
 * opening itself. If so, #e84-proposal shows at the top of the page area: « Reconnaître le texte »
 * runs the reading of the tool (EditorOcr.recognise), « Plus tard » hides it until the next opening.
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
      width: max-content; max-width: calc(100% - 24px); display: flex; align-items: center; flex-wrap: wrap;
      gap: 10px 14px; padding: 10px 12px 10px 14px; border-radius: var(--r-lg); background: var(--float);
      box-shadow: var(--float-shadow), inset 4px 0 0 var(--accent); color: var(--text); }
    #e84-proposal[hidden] { display: none; }
    #e84-proposal > .ic { width: 20px; height: 20px; color: var(--accent); flex: none; }
    #e84-proposal p { margin: 0; min-width: 0; flex: 1 1 120px; line-height: 1.4; }
    #e84-proposal .e84-actions { display: flex; flex-wrap: wrap; gap: 8px; min-width: 0; }
    #e84-proposal .btn { white-space: normal; height: auto; min-height: 32px; min-width: 0; }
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
  const read = document.createElement("button");
  read.type = "button";
  read.className = "btn sm primary";
  read.textContent = "Reconnaître le texte";
  const later = document.createElement("button");
  later.type = "button";
  later.className = "btn sm";
  later.textContent = "Plus tard";
  actions.append(read, later);
  card.append(Editor.icon("ocr"), text, actions);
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
    makeRoom(top + card.offsetHeight + 10);
  }
  new MutationObserver(place).observe(stage, { subtree: true, childList: true, attributes: true, attributeFilter: ["hidden"] });
  window.addEventListener("resize", place);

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

  // resolves to true, false, or null when another question or the end of the proposal came first
  async function ask() {
    const mine = ++question;
    answered = false;
    let found = false;
    try {
      await Editor.callsAnswered();
      if (await window.EditorOcr.available()) {
        found = (await Editor.api("/api/ocr/opening", { quiet: true, background: true })).propose;
      }
    } catch (e) { /* no proposal */ }
    if (mine !== question) return null;
    answered = true;
    return found;
  }

  async function opened() {
    hide();
    if (!(await ask()) || !Editor.state.doc) return;
    revision = Editor.state.doc.revision;
    card.hidden = false;
    text.textContent = "Le texte de ce PDF n'est qu'une image\u00a0: « Rechercher » n'y trouve rien. Une fois reconnu, il est ajouté au fichier.";
    place();
  }

  // the document changed under the proposal: a text it has now ends it
  async function again() {
    revision = Editor.state.doc.revision;
    if ((await ask()) === false) hide();
  }

  read.addEventListener("click", () => { leave(); window.EditorOcr.recognise(); });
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
