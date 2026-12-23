/*
 * recherche.js: the field « Rechercher » of the top bar and its panel (steps 49 and 86).
 *
 * The field #find-input stands in the bar at all times (index.html; the magnifier #btn-find alone
 * under 900 px, app.css). What is typed shows the panel #find-panel under it: the passages of the
 * document with their page, then the commands of that name (palette.js). A single list for the
 * keyboard and the screen readers (combobox, aria-activedescendant): the arrows go through the
 * passages, each shown on its page, then the commands; Entrée or a click goes to the passage or
 * runs the command, and closes the panel. The panel closed, Entrée and Maj+Entrée go to the next and
 * the previous occurrence, looping, as #find-next and #find-prev do.
 *
 * Ctrl+F puts the caret in the field, with the text selected on the page (the words of the layer of
 * selection.js, else the text of the selection) or the last text searched. Ctrl+K does it for the
 * commands alone (data-mode="commands"): the field empty lists them all, and the text searched
 * comes back after. Both replace the keys of the browser and of WebView2 (preventDefault), except
 * where a control keeps its keys: an event whose default is already prevented, a composition, a
 * dialog open, a text area or a content editable element (the cases of « Texte », the editor of
 * rich text). Échap ends the search and gives the focus back to where it was; its default is
 * prevented, so the pill of a tool does not leave (core.js). A click elsewhere closes the panel
 * alone: the text, the counter and the highlights stay.
 *
 * The search: GET /api/recherche (app/engine/recherche.py), in slices the server cuts by time;
 * the page asks the next slice until the last, each a call in the background (step 31). A new
 * search (a letter typed, « Respecter la casse », the document changed) drops the one before:
 * its replies are ignored and the server abandons it. Each occurrence is highlighted on its page
 * in a .find-layer of the slot (pointer-events none, the page in points scaled by the zoom, as
 * the .sel-layer of selection.js), the current one in another colour, the page scrolled by
 * Editor.showAt to show it. The counter #find-count says « 3 sur 17 » or « Aucun résultat »;
 * #find-note tells the pages without any text, which are not searched, and #find-ocr has them read
 * (EditorOcr.recognise; the reading is a change of the document, so the search is made again).
 * Nothing is written in the PDF.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const column = $("page-column");
  const box = $("find-box");
  const input = $("find-input");
  const count = $("find-count");
  const prevBtn = $("find-prev");
  const nextBtn = $("find-next");
  const closeBtn = $("find-close");
  const DEBOUNCE_MS = 150;
  const ROWS = 100;      // passages drawn at a time; the others come as the list is scrolled
  const NAMES = { find: "Rechercher", commands: "Commande, page ou fichier récent" };

  const style = document.createElement("style");
  style.textContent = [
    ".find-layer{grid-area:1/1;width:100%;height:100%;position:relative;z-index:1;overflow:hidden;pointer-events:none;mix-blend-mode:multiply}",
    ".find-inner{position:absolute;left:0;top:0;transform-origin:0 0}",
    ".find-hit{position:absolute;background:var(--doc-sel);border-radius:1px}",
    ".find-hit.find-cur{background:var(--doc-accent)}",
  ].join("\n");
  document.head.appendChild(style);

  function el(tag, props, ...children) {
    const n = document.createElement(tag);
    Object.assign(n, props || {});
    n.append(...children);
    return n;
  }

  // ---- the panel ------------------------------------------------------------------------------

  const hitTotal = el("span", { id: "find-total" });
  const hitCap = el("div", { className: "find-cap", id: "find-hits-cap" }, el("span", { textContent: "Dans le document" }), hitTotal);
  const hitList = el("ul", { id: "find-hits" });
  const said = el("p", { id: "find-said" });
  const sep = el("hr", { className: "find-sep" });
  const cmdCap = el("div", { className: "find-cap", id: "find-cmds-cap" }, el("span", { textContent: "Commandes" }));
  const cmdList = el("ul", { id: "palette-list" });
  for (const [list, cap] of [[hitList, hitCap], [cmdList, cmdCap]]) {
    list.setAttribute("role", "group");
    list.tabIndex = -1;     // a list that scrolls is a stop of Tab otherwise
    list.setAttribute("aria-labelledby", cap.id);
    cap.setAttribute("role", "presentation");
  }
  const listbox = el("div", { id: "find-list" }, hitCap, hitList, sep, cmdCap, cmdList);
  listbox.setAttribute("role", "listbox");
  listbox.setAttribute("aria-label", "Résultats");
  listbox.style.display = "contents";
  const caseBox = el("input", { id: "find-case", type: "checkbox" });
  const note = el("div", { id: "find-note" });
  const ocrBtn = el("button", { type: "button", id: "find-ocr", className: "btn sm", textContent: "Reconnaître le texte", hidden: true });
  const foot = el("div", { className: "find-foot" }, note, ocrBtn,
    el("label", {}, caseBox, document.createTextNode("Respecter la casse")));
  const panel = el("div", { id: "find-panel", className: "find-panel", hidden: true }, listbox, said, foot);
  panel.dataset.mode = "find";
  box.appendChild(panel);
  // a click in the panel leaves the caret in the field, but on a control of its foot
  panel.addEventListener("mousedown", (e) => { if (!e.target.closest("label, input, button")) e.preventDefault(); });

  let mode = "find";    // "find", or "commands" (Ctrl+K)
  let kept = "";        // the text searched, while the field holds the name of a command
  let last = "";        // the text of the search ended by Échap: Ctrl+F brings it back
  let cmds = [];        // the commands proposed for the text
  let sel = null;       // the option chosen: {hit: true} (the occurrence cur) or {cmd: index}
  let moved = false;    // chosen by the arrows: the results that arrive do not choose for it
  let entered = false;  // Entrée pressed before any result: done at the first one
  let from = 0, to = 0; // the passages drawn in the list
  let ocr = false;      // the reading of the text can be proposed

  const query = () => input.value.replace(/\s+/g, " ").trim();

  function mark() {
    const open = !panel.hidden;
    input.setAttribute("aria-expanded", String(open));
    box.classList.toggle("is-open", open || !!input.value || document.activeElement === input);
    closeBtn.hidden = !input.value && mode === "find";
  }

  function openPanel() {
    if (panel.hidden) {
      panel.hidden = false;
      if (window.EditorPalette) window.EditorPalette.refresh(() => { if (!panel.hidden) draw(); });
      if (window.EditorOcr) window.EditorOcr.available().then((ok) => { ocr = ok; show(); }).catch(() => {});
    }
    draw();
  }

  function closePanel() {
    panel.hidden = true;
    entered = false;
    input.removeAttribute("aria-activedescendant");
    if (mode === "commands") {
      setMode("find");
      input.value = kept;
      kept = "";
      show();
    }
    mark();
  }

  function setMode(value) {
    mode = value;
    panel.dataset.mode = value;
    input.placeholder = NAMES[value];
    input.setAttribute("aria-label", value === "find" ? "Rechercher" : "Commande à lancer");
  }

  function optionOf(option) {
    if (!option) return null;
    return option.hit ? $("find-opt-" + cur) : $("palette-opt-" + option.cmd);
  }

  function choose(option) {
    for (const li of panel.querySelectorAll('[aria-selected="true"]')) li.setAttribute("aria-selected", "false");
    sel = option;
    if (option && option.hit && (cur < from || cur >= to)) drawHits(Math.max(0, cur - ROWS / 2));
    const li = panel.hidden ? null : optionOf(option);
    if (!li) { input.removeAttribute("aria-activedescendant"); return; }
    li.setAttribute("aria-selected", "true");
    li.scrollIntoView({ block: "nearest" });
    input.setAttribute("aria-activedescendant", li.id);
  }

  const firstCommand = () => cmds.findIndex((c) => !c.disabled);

  // the option chosen without any gesture: the passage shown, else the first command that can run
  function chooseDefault() {
    if (moved && sel) return choose(sel);
    if (mode === "find" && hits.length) return choose(cur >= 0 ? { hit: true } : null);
    if (mode === "find" && running) return choose(null);
    const first = firstCommand();
    choose(first >= 0 ? { cmd: first } : cmds.length ? { cmd: 0 } : null);
  }

  function hitRow(i) {
    const h = hits[i];
    const [before, found, after] = h.text || ["", query(), ""];
    const li = el("li", { id: "find-opt-" + i }, icon("file"),
      el("span", {}, before, el("b", { textContent: found }), after), el("small", { textContent: "page " + (h.page + 1) }));
    li.dataset.hit = String(i);
    li.setAttribute("role", "option");
    li.setAttribute("aria-selected", "false");
    li.setAttribute("aria-posinset", String(i + 1));
    li.setAttribute("aria-setsize", String(hits.length));
    return li;
  }

  function icon(name) {
    const svg = Editor.icon(name);
    svg.setAttribute("aria-hidden", "true");
    return svg;
  }

  function rows(a, b) {
    const out = [];
    for (let i = a; i < b; i++) out.push(hitRow(i));
    return out;
  }

  function drawHits(first) {
    from = first;
    to = Math.min(hits.length, first + ROWS);
    hitList.replaceChildren(...rows(from, to));
  }

  hitList.addEventListener("scroll", () => {
    if (hitList.scrollTop + hitList.clientHeight > hitList.scrollHeight - 80 && to < hits.length) {
      const next = Math.min(hits.length, to + ROWS);
      hitList.append(...rows(to, next));
      to = next;
    } else if (hitList.scrollTop < 80 && from > 0) {
      const first = Math.max(0, from - ROWS), height = hitList.scrollHeight;
      hitList.prepend(...rows(first, from));
      from = first;
      hitList.scrollTop += hitList.scrollHeight - height;
    }
  });
  hitList.addEventListener("click", (e) => {
    const li = e.target.closest("li");
    if (!li) return;
    cur = Number(li.dataset.hit);
    goToPassage();
  });
  cmdList.addEventListener("click", (e) => {
    const li = e.target.closest("li");
    if (li) launch(cmds[Number(li.dataset.cmd)]);
  });

  function readCommands() {
    const q = query();
    cmds = window.EditorPalette && (q || mode === "commands") ? window.EditorPalette.matches(q) : [];
    if (mode === "find" && hits.length && window.EditorCaviarder) {
      cmds.unshift({ name: "Chercher et masquer « " + q + " »", hint: "Structure", disabled: false, icon: null, symbol: "redact",
        run: () => hide(q) });
    }
    if (mode === "commands" && q && Editor.state.doc) {
      cmds.push({ name: "Chercher « " + q + " » dans le document", hint: "", disabled: false, icon: null, symbol: "lens",
        search: q });
    }
  }

  // « Chercher et masquer » with its field filled: the user starts it, nothing is marked here
  function hide(q) {
    window.EditorCaviarder.find();
    const field = $("cav-free-text");
    if (!field) return;
    field.value = q.slice(0, field.maxLength > 0 ? field.maxLength : 200);
    field.focus();
  }

  function cmdRow(c, i) {
    const li = el("li", { id: "palette-opt-" + i });
    li.dataset.cmd = String(i);
    let drawn = c.icon ? c.icon.cloneNode(true) : c.symbol === "lens" ? box.querySelector(".find-field > .ic").cloneNode(true)
      : icon(c.symbol || "chevr");
    drawn.setAttribute("aria-hidden", "true");
    li.append(drawn, el("span", { textContent: c.name }));
    if (c.hint) li.append(el("small", { textContent: c.hint }));
    li.setAttribute("role", "option");
    li.setAttribute("aria-selected", "false");
    if (c.disabled) li.setAttribute("aria-disabled", "true");
    return li;
  }

  // The whole panel, drawn again for the text, the results and the mode of now.
  function draw() {
    const q = query();
    if (mode === "find" && !q) { panel.hidden = true; mark(); return; }
    if (panel.hidden) return;
    const chosenName = sel && sel.cmd !== undefined && cmds[sel.cmd] ? cmds[sel.cmd].name : null;
    readCommands();
    if (chosenName !== null) {
      const again = cmds.findIndex((c) => c.name === chosenName);
      sel = again >= 0 ? { cmd: again } : null;
    }
    const inDocument = mode === "find" && !!Editor.state.doc;
    hitCap.hidden = hitList.hidden = !inDocument;
    hitCap.style.display = inDocument ? "" : "none";
    hitTotal.textContent = running && !hits.length ? "" : hits.length + (hits.length > 1 ? " résultats" : " résultat");
    if (!inDocument) hitList.replaceChildren();
    else if (!hits.length) { from = to = 0; hitList.replaceChildren(); }
    else {
      const at = hitList.scrollTop;
      drawHits(from < hits.length ? from : 0);
      hitList.scrollTop = at;
    }
    cmdList.replaceChildren(...cmds.map(cmdRow));
    cmdCap.style.display = mode === "find" && cmds.length ? "" : "none";
    sep.style.display = inDocument && cmds.length ? "" : "none";
    const none = mode === "commands" && !cmds.some((c) => !c.search);
    said.textContent = none ? "Aucune commande ne correspond."
      : mode === "find" && !Editor.state.doc && !cmds.length ? "Aucune commande ne correspond. Ouvrez un document pour y chercher ce texte."
        : inDocument && failed ? "La recherche a échoué."
          : inDocument && !running && !hits.length && textless.length < Editor.state.doc.page_count ? "Aucun passage ne contient « " + q + " »." : "";
    said.style.display = said.textContent ? "" : "none";
    foot.style.display = inDocument ? "" : "none";
    chooseDefault();
    mark();
  }

  // ---- the gestures ---------------------------------------------------------------------------

  let back = null;      // the element that had the focus before the field
  let home = null;      // the same control told by recents.js, when it is on the home screen

  function remember() {
    const at = document.activeElement;
    if (box.contains(at)) return;
    back = at && at !== document.body ? at : null;
    home = Editor.recents && Editor.recents.focusNow ? Editor.recents.focusNow() : null;
  }

  // The focus goes back to the control that had it. A control of the home screen drawn anew
  // meanwhile (its readings of the list, B19 of step 47, B05 of step 55) is found again by
  // recents.js, which knows its rows and falls back on a quiet place of the home screen; any other
  // one is found again by its id; without any, the page area takes it.
  function focusBack() {
    let target = back;
    const row = home;
    back = home = null;
    if (target && !target.isConnected && row) { Editor.recents.focusBack(row); return; }
    if (target && !target.isConnected && target.id) target = $(target.id);
    if (target && target.isConnected && target.getClientRects().length && typeof target.focus === "function") target.focus();
    else if (Editor.state.doc) { viewer.tabIndex = -1; viewer.focus({ preventScroll: true }); }
    if (box.contains(document.activeElement) && document.activeElement !== target) document.activeElement.blur();
    mark();
  }

  // The text selected on the page: the words of the text layer of selection.js the range covers
  // (sliced at its ends), else the text of the selection, on one line.
  function selectedText() {
    const range0 = window.getSelection();
    if (!range0 || !range0.rangeCount || range0.isCollapsed) return "";
    const range = range0.getRangeAt(0);
    const words = [];
    for (const span of viewer.querySelectorAll(".sel-layer .sel-w")) {
      if (!range.intersectsNode(span)) continue;
      const node = span.firstChild;
      const text = span.textContent;
      const a = range.startContainer === node ? range.startOffset : 0;
      const b = range.endContainer === node ? range.endOffset : text.length;
      if (text.slice(a, b)) words.push(text.slice(a, b));
    }
    const text = (words.length ? words.join(" ") : range0.toString()).replace(/\s+/g, " ").trim();
    return text.length <= 200 ? text : "";
  }

  function openFind(text) {
    const picked = text || (box.contains(document.activeElement) ? "" : selectedText());
    remember();
    if (mode === "commands") closePanel();
    const wanted = picked || input.value || last;
    box.classList.add("is-open");       // the field of a narrow window is not drawn before
    input.focus();
    moved = false;
    if (wanted !== input.value || (wanted && !searched)) {
      input.value = wanted;
      restart();
    }
    input.select();
    openPanel();
  }

  function openCommands() {
    remember();
    if (mode !== "commands") {
      stopTimer();
      kept = input.value;
      setMode("commands");
      input.value = "";
    }
    moved = false;
    sel = null;
    box.classList.add("is-open");
    input.focus();
    openPanel();
    show();
  }

  // Échap: the search is over; its text is kept for the next Ctrl+F.
  function end() {
    if (mode === "commands") { closePanel(); focusBack(); return; }
    if (input.value) last = input.value;
    input.value = "";
    closePanel();
    clear();
    focusBack();
  }

  function clear() {
    stop();
    stopTimer();
    hits = [];
    textless = [];
    cur = -1;
    searched = null;
    failed = false;
    show();
  }

  function goToPassage() {
    closePanel();
    show();
    reveal();
  }

  function launch(c) {
    if (!c || c.disabled) return;
    if (c.search) {
      kept = "";
      setMode("find");
      input.value = "";
      openFind(c.search);
      return;
    }
    end();               // the control of before gets the focus, then the command takes it where it wants
    c.run();
  }

  // Ctrl+F and Ctrl+K stay with a control that keeps its keys (49 point 9).
  function keepsKeys(e) {
    if (e.defaultPrevented || e.isComposing) return true;
    if (document.querySelector("dialog[open]")) return true;
    const t = e.target;
    return !!(t && t.tagName && (t.tagName === "TEXTAREA" || t.isContentEditable));
  }

  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey) return;
    const key = e.key.toLowerCase();
    if ((key !== "f" && key !== "k") || keepsKeys(e)) return;
    e.preventDefault();
    if (key === "f") openFind();
    else openCommands();
  });

  // 57 point 25: the field holds no text of the document to zoom on, so the keys of the zoom (Ctrl
  // and plus, minus, 0, as core.js reads them) do what their button does, the caret staying in the
  // field; a button disabled (no step left) does nothing
  function zoomButtonOf(e) {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return null;
    const key = e.key.toLowerCase();
    if (key === "+" || key === "=" || e.code === "NumpadAdd") return "btn-zoom-in";
    if (key === "-" || e.code === "NumpadSubtract") return "btn-zoom-out";
    if (key === "0" && !e.shiftKey) return "btn-zoom-reset";
    return null;
  }

  // The arrows: the passages in their order, then the commands, looping. A command greyed is
  // passed through as the others, so that its name can be read.
  function move(dir) {
    if (mode === "find" && !input.value) { openCommands(); return; }
    if (panel.hidden) { openPanel(); return; }
    const n = mode === "find" ? hits.length : 0;
    const total = n + cmds.length;
    if (!total) return;
    moved = true;
    entered = false;
    const at = !sel ? (dir > 0 ? -1 : total) : sel.hit ? cur : n + sel.cmd;
    const next = (at + dir + total) % total;
    if (next < n) {
      cur = next;
      choose({ hit: true });
      show();
      reveal();
    } else choose({ cmd: next - n });
  }

  function enter(dir) {
    if (timer) { stopTimer(); restart(); }
    if (panel.hidden) { step(dir); return; }
    if (dir < 0) { step(-1); closePanel(); return; }
    if (sel && sel.hit) goToPassage();
    else if (sel) launch(cmds[sel.cmd]);
    else entered = true;             // the search has just left: its first result answers
  }

  input.addEventListener("keydown", (e) => {
    if (e.isComposing) return;
    const zoomButton = zoomButtonOf(e);
    if (zoomButton) {
      e.preventDefault();
      const b = $(zoomButton);
      if (b && !b.disabled) b.click();
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); move(e.key === "ArrowDown" ? 1 : -1); }
    else if (e.key === "Enter") { e.preventDefault(); enter(e.shiftKey ? -1 : 1); }
  });
  box.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    e.preventDefault();
    e.stopPropagation();
    end();
  });
  let timer = 0;
  function stopTimer() {
    clearTimeout(timer);
    timer = 0;
  }
  input.addEventListener("input", () => {
    moved = entered = false;
    sel = null;
    if (mode === "commands") { openPanel(); return; }
    stop();   // the search of the text before goes no further
    stopTimer();
    if (!query()) { clear(); closePanel(); return; }
    running = !!Editor.state.doc;       // until the search leaves: no command is chosen for it
    hits = [];
    cur = -1;
    openPanel();
    timer = setTimeout(() => { timer = 0; restart(); }, DEBOUNCE_MS);
  });
  input.addEventListener("click", () => { if (query() && panel.hidden) openPanel(); });
  input.addEventListener("focus", mark);
  // the place of the field around its text (its icon, its key) is the field too
  box.querySelector(".find-field").addEventListener("mousedown", (e) => {
    if (e.target === input || e.target.closest("button")) return;
    e.preventDefault();
    input.focus();
  });
  $("btn-find").addEventListener("click", () => {
    openFind();
    back = $("btn-find");
  });
  caseBox.addEventListener("change", () => { moved = false; restart(); });
  prevBtn.addEventListener("click", () => { closePanel(); step(-1); });
  nextBtn.addEventListener("click", () => { closePanel(); step(1); });
  closeBtn.addEventListener("click", end);
  ocrBtn.addEventListener("click", () => {
    const pages = textless.slice(), all = Editor.state.doc && pages.length === Editor.state.doc.page_count;
    closePanel();
    window.EditorOcr.recognise(all ? undefined : pages);
  });

  box.addEventListener("pointerdown", remember, true);
  box.addEventListener("focusin", (e) => {
    if (e.relatedTarget && !box.contains(e.relatedTarget) && !back) back = e.relatedTarget;
  });
  // the focus gone elsewhere in the page (Tab, a click): the panel closes, the search stays
  box.addEventListener("focusout", (e) => {
    if (e.relatedTarget && !box.contains(e.relatedTarget)) { back = home = null; closePanel(); }
    else setTimeout(mark, 0);
  });
  document.addEventListener("pointerdown", (e) => {
    if (box.contains(e.target)) return;
    if (!panel.hidden) closePanel();
    back = home = null;
  }, true);

  // ---- the search -----------------------------------------------------------------------------

  let seq = 0;          // number of the search of the page; a reply of another is ignored
  let hits = [];        // [{page, rects, text}] in the order of the document
  let textless = [];
  let cur = -1;
  let running = false;
  let failed = false;
  let searched = null;  // {q, case, revision} of the search shown

  function stop() {
    seq++;
    running = false;
  }

  function restart(keepPage) {
    stop();
    const q = (mode === "commands" ? kept : input.value).replace(/\s+/g, " ").trim();
    const doc = Editor.state.doc;
    const wanted = keepPage !== undefined ? keepPage : null;
    hits = [];
    textless = [];
    cur = -1;
    failed = false;
    searched = doc && q ? { q, case: caseBox.checked, revision: doc.revision } : null;
    if (!searched) { show(); draw(); return; }
    running = true;
    show();
    draw();
    run(seq, searched, 0, null, wanted);
  }

  async function run(mine, s, start, id, wanted) {
    let path = "/api/recherche?q=" + encodeURIComponent(s.q) + "&case=" + (s.case ? "true" : "false") +
      "&rev=" + s.revision + "&start=" + start;
    if (id !== null) path += "&search=" + id;
    let reply;
    try {
      reply = await Editor.api(path, { quiet: true, background: true });
    } catch (e) {
      if (mine !== seq) return;
      running = false;
      // the document changed meanwhile: the change listener starts the search again
      if (e && e.code === "stale_revision") return;
      failed = true;
      show();
      draw();
      return;
    }
    if (mine !== seq || reply.abandoned) return;
    const had = hits.length;
    hits.push(...reply.hits);
    textless.push(...reply.textless);
    if (cur < 0 && hits.length) {
      // the first occurrence at the page kept (a change of the document: the view stays where it
      // is, 49 B12 and B14), else the first one, brought into view
      const at = wanted === null ? 0 : hits.findIndex((h) => h.page >= wanted);
      if (at >= 0) { cur = at; show(); if (wanted === null) reveal(); }
      else if (reply.next === null) { cur = 0; show(); }
    }
    if (reply.next === null) running = false;
    if (hits.length !== had || !running) { show(); draw(); }
    if (entered && !panel.hidden && (sel || !running)) { entered = false; if (sel) enter(1); }
    if (reply.next !== null) run(mine, s, reply.next, reply.search, wanted);
  }

  function step(dir) {
    if (!hits.length) return;
    cur = cur < 0 ? 0 : (cur + dir + hits.length) % hits.length;
    show();
    reveal();
  }

  function show() {
    if (!searched || mode === "commands") count.textContent = "";
    else if (failed) count.textContent = "La recherche a échoué.";
    else if (!hits.length) count.textContent = running ? "Recherche…" : "Aucun résultat";
    // occurrences found before the page searched from, none current yet: never « 0 sur N »
    else if (cur < 0) count.textContent = running ? "Recherche…" : "1 sur " + hits.length;
    else count.textContent = (cur + 1) + " sur " + hits.length + (running ? "…" : "");
    const doc = Editor.state.doc, n = textless.length;
    const all = !!doc && n === doc.page_count;
    note.textContent = !searched || running || !n ? "" : all
      ? "Ce document ne contient pas de texte. La reconnaissance du texte le rend cherchable."
      : (n === 1 ? "1 page sans texte n'est pas cherchée." : n + " pages sans texte ne sont pas cherchées.") +
        " La reconnaissance du texte les rend cherchables.";
    ocrBtn.hidden = !note.textContent || !ocr || window.EditorOcr.reading();
    prevBtn.hidden = nextBtn.hidden = hits.length === 0 || mode === "commands";
    place();
  }

  // The current occurrence brought into view, when it is not wholly in it already. Under the panel
  // open, it goes below it when the view has the room.
  function reveal() {
    const h = hits[cur];
    const slot = h && column.querySelector('.page-slot[data-page="' + h.page + '"]');
    if (!slot) return;
    const z = Editor.state.zoom;
    const vr = viewer.getBoundingClientRect();
    const sr = slot.getBoundingClientRect();
    const x0 = Math.min(...h.rects.map((r) => r[0])), y0 = Math.min(...h.rects.map((r) => r[1]));
    const x1 = Math.max(...h.rects.map((r) => r[2])), y1 = Math.max(...h.rects.map((r) => r[3]));
    // place of the occurrence in the scrolled content of #viewer
    const top = sr.top - vr.top + viewer.scrollTop + y0 * z, bottom = sr.top - vr.top + viewer.scrollTop + y1 * z;
    const left = sr.left - vr.left + viewer.scrollLeft + x0 * z, right = sr.left - vr.left + viewer.scrollLeft + x1 * z;
    const pad = parseFloat(getComputedStyle(viewer).paddingTop) || 0;
    const most = Math.max(0, viewer.scrollHeight - viewer.clientHeight);
    // the scroll that shows the occurrence in [a, b], kept when it is there already, centred
    // otherwise, within the range #viewer can scroll; ok when the occurrence is then wholly free
    const plan = (a, b) => {
      const now = viewer.scrollTop;
      const inY = top >= now + a && bottom <= now + b;
      const scroll = inY ? now : Math.min(most, Math.max(0, (top + bottom) / 2 - (a + b) / 2));
      return { inY, scroll, ok: top >= scroll + a - 0.5 && bottom <= scroll + b + 0.5 };
    };
    let p = plan(pad, viewer.clientHeight);
    if (!panel.hidden) {
      const pr = panel.getBoundingClientRect();
      const under = right + vr.left - viewer.scrollLeft > pr.left && left + vr.left - viewer.scrollLeft < pr.right;
      const below = plan(pr.bottom - vr.top + 6, viewer.clientHeight);
      if (under && below.ok) p = below;
    }
    const inX = left >= viewer.scrollLeft && right <= viewer.scrollLeft + viewer.clientWidth;
    if (p.inY && inX && h.page === Editor.state.page) return;
    const toLeft = inX ? null : Math.max(0, (left + right) / 2 - viewer.clientWidth / 2);
    if (typeof Editor.showAt === "function") Editor.showAt(h.page, p.scroll, toLeft);
    else { viewer.scrollTop = p.scroll; if (toLeft !== null) viewer.scrollLeft = toLeft; }
  }

  // ---- the highlights -------------------------------------------------------------------------

  function clearLayers() {
    for (const layer of column.querySelectorAll(".find-layer")) layer.remove();
  }

  function place() {
    const doc = Editor.state.doc;
    if (!doc || !searched || searched.revision !== doc.revision) { clearLayers(); return; }
    const byPage = new Map();
    hits.forEach((h, i) => {
      if (!byPage.has(h.page)) byPage.set(h.page, []);
      byPage.get(h.page).push(i);
    });
    const z = String(Editor.state.zoom);
    for (const slot of column.querySelectorAll(".page-slot[data-page]")) {
      const n = Number(slot.dataset.page);
      let layer = slot.querySelector(":scope > .find-layer");
      const list = byPage.get(n);
      const info = doc.pages[n];
      if (!list || !info) { if (layer) layer.remove(); continue; }
      const key = seq + ":" + list.length + ":" + (list.includes(cur) ? cur : -1) + ":" + info.width + "x" + info.height;
      if (!layer || layer.dataset.key !== key) {
        if (layer) layer.remove();
        layer = el("div", { className: "find-layer" });
        layer.dataset.key = key;
        layer.dataset.page = String(n);
        layer.setAttribute("aria-hidden", "true");
        const inner = el("div", { className: "find-inner" });
        inner.style.width = info.width + "px";
        inner.style.height = info.height + "px";
        for (const i of list) {
          for (const r of hits[i].rects) {
            const mark = el("div", { className: i === cur ? "find-hit find-cur" : "find-hit" });
            mark.dataset.hit = String(i);
            mark.style.cssText = "left:" + r[0] + "px;top:" + r[1] + "px;width:" + (r[2] - r[0]) + "px;height:" + (r[3] - r[1]) + "px";
            inner.appendChild(mark);
          }
        }
        layer.appendChild(inner);
        slot.insertBefore(layer, slot.firstChild);
      }
      const inner = layer.firstChild;
      if (inner.dataset.zoom !== z) {
        inner.style.transform = "scale(" + z + ")";
        inner.dataset.zoom = z;
      }
    }
  }

  let frame = 0;
  function placeSoon() {
    if (frame) return;
    frame = requestAnimationFrame(() => { frame = 0; place(); });
  }

  let shownDoc = false;
  Editor.on("change", (state) => {
    const doc = state.doc;
    if (!doc) {
      // the document is closed: its search goes with it, a name of command being typed stays
      if (shownDoc && mode === "find") { input.value = ""; clear(); closePanel(); }
      else if (shownDoc) { kept = ""; clear(); }
      shownDoc = false;
      return;
    }
    shownDoc = true;
    // an operation changed the document: the search is made again on it, from the page shown
    if (searched && searched.revision !== doc.revision) {
      const h = hits[cur];
      restart(h ? h.page : state.page);
      return;
    }
    placeSoon();
  });
  window.addEventListener("resize", placeSoon);
  new MutationObserver(placeSoon).observe(column, { childList: true, subtree: true });

  mark();
})();
