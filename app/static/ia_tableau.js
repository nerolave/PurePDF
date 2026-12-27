/*
 * ia_tableau.js: step 99, « Relire le tableau »: a table read by an optional reader, then corrected.
 *
 * Three ways in: the menu of the green icon of a table (tableaux.js), the menu of a right click on a
 * table (selection.js), both through Editor.selection.hooks.reread, and the tool « Relire un
 * tableau » of the task « Corriger », where a table is chosen by a click on its frame or by drawing
 * one around it (« Toute la page » by the keyboard). The tool has its own section there, with a card
 * that says what the two readers are for and whether they are installed, and opens « Options » on them.
 *
 * The window #ia-dialog: at left the picture of the document, at right the table read, a cell
 * corrected by a click (or Entrée); its doubtful cells are coloured, marked by an icon and counted.
 * Each mode keeps its own table, with its corrections, until the window closes. « Copier »,
 * « Enregistrer en CSV » and « Écrire dans le PDF » (POST /api/ia/ecrire, undone by Ctrl+Z) are the
 * only gestures that keep something of it.
 *
 * What is read comes from a document anyone may have made: every text goes through textContent,
 * a copy through Editor.selection.tableParts and a CSV through the server, where no cell is a formula.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  const viewer = document.getElementById("viewer");
  if (!Editor || !Editor.ia || !viewer) return;
  const ia = Editor.ia;
  const SVG = "http://www.w3.org/2000/svg";
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  const POLL_MS = 250;
  const RUNNING = ["preparation", "demarrage", "lecture"];

  const ASIDE = "Une valeur non surlignée peut aussi être fausse.";
  const UNSURE = {
    desaccord: "Le découpage du tableau est incertain\u00a0: vérifiez aussi les lignes et les colonnes.",
    flou: "L'image est peu nette\u00a0: beaucoup de valeurs peuvent être fausses.",
    doutes: "Beaucoup de valeurs sont douteuses.",
    manque: "Une partie du texte de l'image manque peut-être dans le tableau.",
    colle: "Des montants sont peut-être collés dans une même case.",
    creux: "Beaucoup de lignes sont presque vides\u00a0: le tableau est peut-être mal découpé.",
    coupe: "La fin du tableau n'a pas été lue\u00a0: relisez-le en deux fois, avec un cadre plus petit.",
  };
  const ERRORS = {
    ia_no_table: "Aucun tableau n'a été lu à cet endroit. Changez le cadre, puis réessayez.",
    ia_not_installed: "Cette lecture n'est pas installée.",
    ia_damaged: "Des fichiers de cette lecture sont abîmés. Désinstallez-la dans les options, puis installez-la de nouveau.",
    ia_busy: "Une autre lecture est en cours. Réessayez dans un instant.",
    ia_engine_stopped: "La lecture s'est arrêtée avant la fin. Réessayez\u00a0; si cela recommence, essayez un cadre plus petit.",
    ia_engine_frozen: "La lecture n'avançait plus\u00a0: elle a été arrêtée. Réessayez avec un cadre plus petit.",
    ia_engine_refused: "La lecture n'a pas pu démarrer sur ce PC. Réessayez.",
    ia_unavailable: "La lecture par IA n'est pas disponible sur ce PC.",
    stale_revision: "Le document a changé depuis\u00a0: fermez cette fenêtre, puis relisez le tableau.",
    ia_visible_text: "Cette partie de la page contient déjà du vrai texte\u00a0: le tableau ne peut pas y être écrit. " +
      "Copiez-le, ou enregistrez-le en CSV.",
    ia_pending_redaction: "Cette page porte une zone à masquer non appliquée. Appliquez-la ou retirez-la d'abord.",
    ocr_unavailable: "Le texte de cette page n'a jamais été reconnu, et la reconnaissance du texte n'est pas disponible. " +
      "Copiez le tableau, ou enregistrez-le en CSV.",
    ia_not_written: "Le tableau n'a pas pu être écrit dans cette page. Copiez-le, ou enregistrez-le en CSV.",
  };
  const FAILED = "La lecture n'a pas abouti. Réessayez.";
  const WRITING = "« Écrire dans le PDF » corrige le texte que lisent la recherche et la copie. L'image de la page ne change pas.";

  const style = document.createElement("style");
  style.textContent = `
.ia-dlg[open]{display:grid;grid-template:auto auto minmax(0,1fr) auto/minmax(0,1fr);width:1180px;height:820px;max-width:calc(100vw - 24px);max-height:calc(100vh - 24px)}
.ia-head{display:flex;align-items:center;gap:10px 16px;flex-wrap:wrap;padding:16px 22px 12px}
.ia-dlg .ia-head h2{flex:1 1 220px;margin:0}
.ia-head{grid-row:1}.ia-notes{grid-row:2}.ia-body{grid-row:3}.ia-foot{grid-row:4}
.ia-modes{display:flex;gap:6px}
.ia-modes .btn[aria-pressed=true]{background:var(--accent-soft);box-shadow:inset 0 0 0 1.5px var(--accent);color:var(--accent-ink)}
.ia-notes{display:flex;align-items:center;gap:4px 10px;flex-wrap:wrap;padding:8px 22px;background:var(--warn-bg);color:var(--warn);font-size:13px}
.ia-notes[hidden]{display:none}
.ia-dlg .ia-notes p{margin:0}
.ia-notes .ic{flex:none;width:17px;height:17px}
.ia-notes p{flex:1 1 260px}
.ia-body{display:grid;grid-template-columns:minmax(0,9fr) minmax(0,11fr);min-height:0;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.ia-side{display:flex;flex-direction:column;min-width:0;min-height:0}
.ia-side + .ia-side{border-left:1px solid var(--line)}
.ia-cap{display:flex;align-items:center;gap:6px;min-height:38px;padding:4px 14px;font-size:12px;color:var(--muted)}
.ia-cap span{flex:1}
.ia-scroll{flex:1;min-height:0;overflow:auto;padding:0 14px 14px}
.ia-scroll:focus-visible{outline:2px solid var(--accent-ink);outline-offset:-2px}
.ia-picture{display:block;background:#fff;box-shadow:0 0 0 1px var(--line)}
.ia-picture polygon{fill:none;stroke:#c2410c;stroke-width:2;vector-effect:non-scaling-stroke}
.ia-table{border-collapse:collapse;font-size:13px;color:var(--text)}
.ia-table td{min-width:34px;height:28px;padding:4px 8px;border:1px solid var(--line-strong);background:var(--chrome-2);vertical-align:top;cursor:text;overflow-wrap:break-word;white-space:pre-wrap}
.ia-table td.ia-short{white-space:pre}
.ia-table td:hover{background:var(--chrome-3)}
.ia-table td:focus{outline:2px solid var(--accent-ink);outline-offset:-1px}
.ia-table td.ia-doubt{background:var(--warn-bg);color:var(--warn);font-weight:600}
.ia-table td .ic{width:13px;height:13px;margin-right:5px;vertical-align:-2px}
.ia-table td.ia-edit{padding:0;outline:2px solid var(--accent-ink);outline-offset:-1px}
.ia-dlg .ia-table textarea{display:block;width:100%;min-width:90px;min-height:28px;height:100%;margin:0;padding:4px 8px;border-radius:0;font:inherit;color:var(--text);background:var(--chrome);resize:none;field-sizing:content}
.ia-wait{display:flex;flex-direction:column;align-items:flex-start;gap:12px;max-width:460px;padding-top:26px}
.ia-dlg .ia-wait p{margin:0}
.ia-wait progress{width:100%;height:8px;accent-color:var(--accent)}
.ia-wait .ia-mode{width:100%}
.ia-dlg .btn:disabled,.ia-dlg .btn:disabled:hover{color:var(--line-strong);background:none;box-shadow:none;outline:1px dashed var(--line-strong);outline-offset:-1px;cursor:default}
.ia-foot{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:12px 22px 16px}
.ia-dlg .ia-foot p{flex:1 1 200px;margin:0;font-size:12px;color:var(--muted)}
.ia-dlg .ia-foot p.is-error{color:var(--danger)}
@media (max-width:760px){
  .ia-body{grid-template:minmax(0,2fr) minmax(0,3fr)/minmax(0,1fr)}
  .ia-side + .ia-side{border-left:0;border-top:1px solid var(--line)}
  .ia-head,.ia-notes,.ia-foot{padding-left:14px;padding-right:14px}
  .ia-foot p{order:-1;flex-basis:100%}
}
#tool-ia-tableau[hidden],.ia-notes [hidden]{display:none}
/* under the bars that float over the page (.float, 6), over what the other tools draw on it */
.ia-layer{position:absolute;left:0;top:0;width:0;height:0;z-index:5}
.ia-found,.ia-found:hover:not(:disabled){position:absolute;min-height:0;margin:0;padding:0;border:2px solid var(--accent);border-radius:4px;background:color-mix(in srgb,var(--accent) 12%,transparent);box-shadow:none;cursor:pointer}
.ia-found:hover:not(:disabled),.ia-found:focus-visible{background:color-mix(in srgb,var(--accent) 26%,transparent);outline:2px solid var(--accent);outline-offset:2px}
.ia-rubber{position:absolute;box-sizing:border-box;border:2px dashed var(--accent);background:color-mix(in srgb,var(--accent) 14%,transparent);pointer-events:none}
#viewer.ia-choosing,#viewer.ia-choosing .page-slot *{cursor:crosshair}
#viewer.ia-choosing .ia-found{cursor:pointer}
.ia-about{margin:2px 4px 0;padding:12px;border-radius:var(--r-lg);background:var(--chrome-2);box-shadow:inset 0 0 0 1px var(--line)}
.ia-why{margin:0;font-size:12.5px;line-height:1.45}
.ia-row{display:flex;align-items:flex-start;gap:10px;padding:10px 0;border-top:1px solid var(--line)}
.ia-why:not([hidden]) + .ia-row{margin-top:10px}
.ia-why[hidden] + .ia-row{padding-top:0;border-top:0}
.ia-row > div{flex:1 1 auto;min-width:0}
.ia-row b{display:block;font-weight:600}
.ia-row small{display:block;margin-top:2px;font-size:12px;line-height:1.4;color:var(--muted)}
.ia-row > span{flex:none;margin-top:1px}
.ia-out{padding:2px 8px;border-radius:99px;font-size:11.5px;color:var(--muted);box-shadow:inset 0 0 0 1px var(--line-strong)}
#ia-to-options{width:100%;margin-top:4px}
.ia-safe{margin:9px 0 0;font-size:12px;line-height:1.4;color:var(--muted)}
`;
  document.head.appendChild(style);

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(label, cls, run) {
    const node = el("button", "btn" + (cls ? " " + cls : ""), label);
    node.type = "button";
    node.addEventListener("click", run);
    return node;
  }

  const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const plural = (n, one, many) => n + "\u00a0" + (n > 1 ? many : one);

  // ---- the table read ------------------------------------------------------------------------

  // The answer of the server -> {rows, ...}: each cell {text, doubt, rs, cs, places}, null under a merged one.
  // A null that no merged cell covers is an empty cell, so that nothing of the table is out of reach.
  function tableOf(result) {
    const rows = result.rows.map((row, r) => row.map((cell, c) => cell &&
      { text: cell.text, doubt: cell.doubt === true, rs: 1, cs: 1, places: result.places[r][c] }));
    const owned = rows.map((row) => row.map(() => false));
    const free = (r, c) => r < rows.length && c < rows[r].length && rows[r][c] === null && !owned[r][c];
    rows.forEach((row, r) => row.forEach((cell, c) => {
      if (!cell) return;
      while (free(r, c + cell.cs)) cell.cs += 1;
      const under = (rr) => { for (let k = 0; k < cell.cs; k++) if (!free(rr, c + k)) return false; return true; };
      while (under(r + cell.rs)) cell.rs += 1;
      for (let rr = r; rr < r + cell.rs; rr++) for (let k = 0; k < cell.cs; k++) if (rr !== r || k) owned[rr][c + k] = true;
    }));
    rows.forEach((row, r) => row.forEach((cell, c) => {
      if (!cell && !owned[r][c]) row[c] = { text: "", doubt: false, rs: 1, cs: 1, places: null };
    }));
    return Object.assign({}, result, { rows, changed: false });
  }

  const doubtsOf = (table) => table.rows.reduce((n, row) => n + row.filter((c) => c && c.doubt).length, 0);
  const textsOf = (table) => table.rows.map((row) => row.map((c) => (c ? c.text : null)));

  // ---- the window ----------------------------------------------------------------------------

  let open = null;        // the window in place: {close(asked)}
  let lastMode = null;    // the mode used last, in this tab
  let settled = Promise.resolve();   // the search of the tables of a page, given up: ended

  function openWindow(page, rect) {   // page from 0, rect in points of the page as displayed
    if (open || !Editor.state.doc) return;
    const doc = Editor.state.doc;
    let revision = doc.revision;
    const size = doc.pages[page];
    const before = document.activeElement;
    const tables = {};        // mode -> the table read, with its corrections
    let mode = null;
    let running = null;       // the reading under way: {mode, stop}
    let over = false;         // the window is closed
    let stopWatch = null;
    let at = null;            // the cell with the focus: [r, c]
    let editing = null;       // {commit, cancel}
    let writing = false;      // « Écrire dans le PDF » is under way
    let zoom = 1;

    const dialog = el("dialog", "dlg ia-dlg");
    dialog.id = "ia-dialog";
    dialog.setAttribute("aria-labelledby", "ia-title");

    // the head: the title, the two modes
    const head = el("div", "ia-head");
    const title = el("h2", null, "Relire le tableau, page " + (page + 1));
    title.id = "ia-title";
    const modes = el("div", "ia-modes");
    modes.setAttribute("role", "group");
    modes.setAttribute("aria-label", "Mode de lecture");
    const modeButtons = {};
    for (const key of Object.keys(ia.MODES)) {
      modeButtons[key] = button(ia.MODES[key].name, "sm", () => choose(key));
      modeButtons[key].title = ia.MODES[key].about;
      modes.appendChild(modeButtons[key]);
    }
    head.append(title, modes);

    // what is always to be told of the table shown
    const notes = el("div", "ia-notes");
    notes.hidden = true;
    // these stay in place: a press on a button ends the correction under way, which writes the notes again
    const notesText = el("p");
    const next = button("Valeur suivante", "sm", nextDoubt);
    next.title = "Aller à la valeur suivante à vérifier";
    const deeper = button("Relire en analyse poussée", "sm", () => choose("poussee"));
    notes.append(Editor.icon("alert"), notesText, next, deeper);

    // the picture
    const body = el("div", "ia-body");
    const left = el("section", "ia-side");
    left.setAttribute("aria-label", "Image du document");
    const leftCap = el("div", "ia-cap");
    const smaller = button("−", "sm", () => setZoom(zoom / 1.5));
    smaller.setAttribute("aria-label", "Réduire l'image");
    const larger = button("+", "sm", () => setZoom(zoom * 1.5));
    larger.setAttribute("aria-label", "Agrandir l'image");
    leftCap.append(el("span", null, "Image du document"), smaller, larger, button("Changer le cadre", "sm", reframe));
    const leftScroll = el("div", "ia-scroll");
    leftScroll.tabIndex = 0;
    leftScroll.setAttribute("role", "img");
    leftScroll.setAttribute("aria-label", "Partie de la page " + (page + 1) + " relue");
    left.append(leftCap, leftScroll);

    const right = el("section", "ia-side");
    right.setAttribute("aria-label", "Tableau lu");
    const rightCap = el("div", "ia-cap");
    const rightSaid = el("span");
    rightCap.appendChild(rightSaid);
    const rightScroll = el("div", "ia-scroll");
    right.append(rightCap, rightScroll);
    body.append(left, right);

    const foot = el("div", "ia-foot");
    const said = el("p");
    said.setAttribute("role", "status");
    const copy = button("Copier", "", doCopy);
    const save = button("Enregistrer en CSV", "", doSave);
    const write = button("Écrire dans le PDF", "primary", doWrite);
    said.id = "ia-said";
    said.textContent = WRITING;
    write.setAttribute("aria-describedby", said.id);
    const shut = button("Fermer", "", leave);
    foot.append(copy, save, write, said, shut);
    const heard = el("p", "sr-only");   // the end of a reading, for a screen reader: the focus may stay where it is
    heard.setAttribute("role", "status");
    dialog.append(head, notes, body, foot, heard);

    function say(text, error) {
      said.textContent = text || WRITING;
      said.classList.toggle("is-error", !!error);
    }

    // ---- the picture ----

    let picture = null, marks = null;
    function drawPicture() {
      const table = tables[mode];
      const quarters = table ? table.quarters % 4 : 0;
      if (picture && picture.dataset.quarters === String(quarters)) return;
      const [x0, y0, x1, y1] = rect;
      const turned = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].map(([x, y]) =>
        [[x, y], [-y, x], [-x, -y], [y, -x]][quarters]);
      const xs = turned.map((p) => p[0]), ys = turned.map((p) => p[1]);
      const w = Math.max(...xs) - Math.min(...xs), h = Math.max(...ys) - Math.min(...ys);
      picture = document.createElementNS(SVG, "svg");
      picture.setAttribute("class", "ia-picture");
      picture.dataset.quarters = String(quarters);
      picture.setAttribute("viewBox", [Math.min(...xs), Math.min(...ys), w, h].join(" "));
      picture.setAttribute("aria-hidden", "true");
      const turn = document.createElementNS(SVG, "g");
      turn.setAttribute("transform", "rotate(" + 90 * quarters + ")");
      const image = document.createElementNS(SVG, "image");
      image.setAttribute("href", Editor.imageUrl(page, Math.min(4, Math.max(1.5, 1500 / Math.max(x1 - x0, y1 - y0)))));
      image.setAttribute("width", size.width);
      image.setAttribute("height", size.height);
      image.setAttribute("preserveAspectRatio", "none");
      marks = document.createElementNS(SVG, "g");
      turn.append(image, marks);
      picture.appendChild(turn);
      leftScroll.replaceChildren(picture);
      setZoom(zoom);
    }

    function setZoom(to) {
      zoom = Math.min(6, Math.max(1, to));
      picture.style.width = 100 * zoom + "%";
      smaller.disabled = zoom <= 1;
      larger.disabled = zoom >= 6;
      reveal();
    }

    // the place of the cell in hand, on the picture
    function reveal() {
      if (!marks) return;
      marks.textContent = "";
      const table = tables[mode];
      const cell = table && at && table.rows[at[0]][at[1]];
      if (!cell || !cell.places) return;
      for (const quad of cell.places) {
        const shape = document.createElementNS(SVG, "polygon");
        shape.setAttribute("points", quad.join(" "));
        marks.appendChild(shape);
      }
      const box = marks.getBoundingClientRect(), port = leftScroll.getBoundingClientRect();
      const move = (a0, a1, b0, b1) => (a0 < b0 + 8 || a1 > b1 - 8 ? (a0 + a1 - b0 - b1) / 2 : 0);
      leftScroll.scrollLeft += move(box.left, box.right, port.left, port.right);
      leftScroll.scrollTop += move(box.top, box.bottom, port.top, port.bottom);
    }

    // ---- the table ----

    function drawCell(td, cell) {
      td.classList.toggle("ia-doubt", cell.doubt);
      td.classList.toggle("ia-short", cell.text.length <= 14);   // an amount stays on its line
      td.replaceChildren();
      if (cell.doubt) td.append(Editor.icon("alert"), el("span", "sr-only", "À vérifier\u00a0: "));
      td.appendChild(document.createTextNode(cell.text));
    }

    const cellAt = (r, c) => rightScroll.querySelector('td[data-r="' + r + '"][data-c="' + c + '"]');

    function drawTable() {
      const table = tables[mode];
      const grid = el("table", "ia-table");
      grid.setAttribute("role", "grid");
      grid.setAttribute("aria-label", "Tableau lu");
      const inside = el("tbody");
      table.rows.forEach((row, r) => {
        const tr = el("tr");
        row.forEach((cell, c) => {
          if (!cell) return;
          const td = el("td");
          td.dataset.r = r;
          td.dataset.c = c;
          td.tabIndex = -1;
          td.setAttribute("role", "gridcell");
          if (cell.rs > 1) td.rowSpan = cell.rs;
          if (cell.cs > 1) td.colSpan = cell.cs;
          drawCell(td, cell);
          tr.appendChild(td);
        });
        inside.appendChild(tr);
      });
      grid.appendChild(inside);
      const first = inside.querySelector("td");
      if (first) first.tabIndex = 0;
      grid.addEventListener("focusin", (e) => {
        const td = e.target.closest("td");
        if (!td) return;
        const old = grid.querySelector('td[tabindex="0"]');
        if (old && old !== td) old.tabIndex = -1;
        td.tabIndex = 0;
        const [r, c] = [Number(td.dataset.r), Number(td.dataset.c)];
        if (!at || at[0] !== r || at[1] !== c) { at = [r, c]; reveal(); }
      });
      // the cell corrected is wider: closed by the press, it moves the columns under the pointer before the
      // release, and the click is lost. The cell pressed opens at once.
      grid.addEventListener("mousedown", (e) => {
        const td = e.target.closest("td");
        if (!editing || !td || e.button !== 0 || td.classList.contains("ia-edit")) return;
        e.preventDefault();
        edit(td);
      });
      grid.addEventListener("click", (e) => {
        const td = e.target.closest("td");
        if (td && !td.classList.contains("ia-edit")) edit(td);
      });
      grid.addEventListener("keydown", gridKeys);
      rightScroll.replaceChildren(grid);
      rightSaid.textContent = "Tableau lu\u00a0: cliquez sur une case pour la corriger, puis Entrée pour la valider";
    }

    // the cell shown at row r, column c: that of the merged one that covers it
    function shownAt(r, c) {
      const rows = tables[mode].rows;
      for (let rr = r; rr >= 0; rr--) for (let cc = c; cc >= 0; cc--) {
        const cell = rows[rr][cc];
        if (cell && rr + cell.rs > r && cc + cell.cs > c) return cellAt(rr, cc);
      }
      return null;
    }

    function step(dr, dc) {
      const { rows } = tables[mode];
      const [r, c] = at;
      const cell = rows[r][c];
      const to = [dr > 0 ? r + cell.rs : r + dr, dc > 0 ? c + cell.cs : c + dc];
      const td = to[0] >= 0 && to[0] < rows.length && to[1] >= 0 && to[1] < rows[0].length ? shownAt(to[0], to[1]) : null;
      if (td) td.focus();
      return !!td;
    }

    function gridKeys(e) {
      const td = e.target.closest("td");
      if (!td || editing || e.altKey || e.metaKey) return;
      const rows = tables[mode].rows;
      const moves = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
      if (moves[e.key] && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); step(...moves[e.key]); return; }
      if (e.key === "Home" || e.key === "End") {
        e.preventDefault();
        const to = shownAt(e.ctrlKey ? (e.key === "Home" ? 0 : rows.length - 1) : at[0], e.key === "Home" ? 0 : rows[0].length - 1);
        if (to) to.focus();
        return;
      }
      if (e.key === "Enter" || e.key === "F2") { e.preventDefault(); edit(td); return; }
      if (!e.ctrlKey && e.key.length === 1 && e.key !== " ") { e.preventDefault(); edit(td, e.key); }
    }

    function edit(td, typed) {
      if (editing) editing.commit(false);
      const table = tables[mode];
      const cell = table.rows[td.dataset.r][td.dataset.c];
      const field = el("textarea");
      field.rows = 1;
      field.spellcheck = false;
      field.maxLength = 5000;
      field.setAttribute("aria-label", "Ligne " + (Number(td.dataset.r) + 1) + ", colonne " + (Number(td.dataset.c) + 1));
      field.value = typed === undefined ? cell.text : typed;
      td.classList.add("ia-edit");
      td.replaceChildren(field);
      let ended = false;
      // checked: the user says this value is right (Entrée, Tab), so its doubt goes even if it did not change
      const end = (text, checked) => {
        if (ended) return;
        ended = true;
        editing = null;
        if (text !== null) {
          const flat = text.replace(/\s*\n\s*/g, " ").trim();
          if (flat !== cell.text) { cell.text = flat; cell.doubt = false; table.changed = true; say(""); }
          else if (checked) cell.doubt = false;
        }
        td.classList.remove("ia-edit");
        drawCell(td, cell);
        drawNotes();
      };
      editing = { commit: (checked) => end(field.value, checked), cancel: () => end(null), changed: () => field.value !== cell.text };
      field.addEventListener("keydown", (e) => {
        if (e.isComposing) return;
        if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          editing.cancel();
          td.focus();
        } else if (e.key === "Enter" || e.key === "Tab") {
          e.preventDefault();
          e.stopPropagation();
          editing.commit(true);
          td.focus();
          if (e.key === "Enter") step(e.shiftKey ? -1 : 1, 0); else step(0, e.shiftKey ? -1 : 1);
        }
      });
      field.addEventListener("blur", () => { if (editing && !ended) editing.commit(false); });
      field.focus();
      if (typed === undefined) field.select(); else field.setSelectionRange(1, 1);
    }

    // ---- what is told of it ----

    function drawNotes() {
      const table = tables[mode];
      notes.hidden = !table;
      if (!table) return;
      const count = doubtsOf(table);
      const text = [];
      if (table.reread) text.push("Lecture rapide\u00a0: relisez tout le tableau.");
      for (const why of table.unsure) if (UNSURE[why]) text.push(UNSURE[why]);
      if (count) text.push(plural(count, "valeur à vérifier.", "valeurs à vérifier."));
      text.push(ASIDE);
      const all = text.join(" ");
      if (notesText.textContent !== all) notesText.textContent = all;
      next.hidden = !count;
      deeper.hidden = !table.reread;
    }

    function nextDoubt() {
      const { rows } = tables[mode];
      const wide = rows[0].length, all = rows.length * wide;
      const from = at ? at[0] * wide + at[1] : -1;
      for (let k = 1; k <= all; k++) {
        const n = (from + k + all) % all;
        const [r, c] = [Math.floor(n / wide), n % wide];
        if (rows[r][c] && rows[r][c].doubt) {
          const td = cellAt(r, c);
          td.scrollIntoView({ block: "center", inline: "center" });
          td.focus();
          return;
        }
      }
    }

    // ---- the modes, the reading ----

    function sync() {
      for (const [key, node] of Object.entries(modeButtons)) node.setAttribute("aria-pressed", String(key === mode));
      const ready = !!tables[mode];
      copy.disabled = save.disabled = write.disabled = !ready;
      drawPicture();
      reveal();
      drawNotes();
    }

    function choose(key) {
      if (over || (key === mode && (tables[key] || running))) return;
      if (editing) editing.commit(false);
      mode = lastMode = key;
      at = null;
      say("");
      sync();
      if (tables[key]) { drawTable(); reveal(); return; }
      start();
    }

    function waiting(...nodes) {
      const box = el("div", "ia-wait");
      box.append(...nodes);
      rightScroll.replaceChildren(box);
      rightSaid.textContent = "";
      return box;
    }

    function failed(code) {
      const small = code === "ia_bad_request";
      const text = el("p", null, small ? "Ce cadre est trop petit pour y lire un tableau. Tracez-en un plus grand." : ERRORS[code] || FAILED);
      text.setAttribute("role", "alert");
      const again = small ? button("Tracer un autre cadre", "", reframe) : button("Relire", "", start);
      waiting(text, again);
      again.focus();
    }

    // the modes to install; the one that comes is read at once
    function absent() {
      const all = Object.keys(ia.MODES).map((key) => [key, ia.line(key)]);
      const lead = el("p", null, "« " + ia.MODES[mode].name + " » n'est pas installée sur ce PC.");
      waiting(lead, el("p", "ia-lead", ia.LEAD), ...all.map(([, one]) => one.box));
      if (stopWatch) stopWatch();
      const missing = Object.keys(ia.MODES).filter((key) => !ia.status().modes[key].installed);
      stopWatch = ia.watch((now) => {
        for (const [key, one] of all) one.show(now.modes[key], now);
        const came = missing.find((key) => now.modes[key].installed);
        if (!came || !all[0][1].box.isConnected) return;
        setTimeout(() => {
          if (stopWatch) { stopWatch(); stopWatch = null; }
          if (over) return;
          mode = null;
          choose(came);
        }, 0);
      });
    }

    let starts = 0;
    async function start() {
      const mine = mode, ticket = ++starts;
      if (running) { running.stop(); await running.ended; }
      if (over || ticket !== starts || mode !== mine || tables[mine]) return;
      if (stopWatch) { stopWatch(); stopWatch = null; }
      const now = ia.status();
      if (!now || !now.modes[mine].installed) {
        await ia.refresh();
        if (over || ticket !== starts || mode !== mine) return;
        if (!ia.status()) { failed(""); return; }
        if (!ia.status().modes[mine].installed) { absent(); return; }
      }
      let done = null;
      const mineRun = { stopped: false, ended: new Promise((resolve) => { done = resolve; }),
        stop: () => { mineRun.stopped = true; return ia.call("/arreter", {}).catch(() => {}); } };
      running = mineRun;
      const text = el("p", null, "Lecture du tableau…");
      text.setAttribute("role", "status");
      const bar = el("progress");
      bar.setAttribute("aria-label", "Avancement de la lecture");
      const stop = button("Arrêter", "sm", () => { stop.disabled = true; mineRun.stop(); });
      waiting(text, bar, stop);
      heard.textContent = "";
      // « Relire en analyse poussée » and « Relire » are gone with the press that asked the reading
      const active = document.activeElement;
      if (!active || active === document.body || active === dialog || active === deeper) stop.focus();
      let state = null, error = null;
      try {
        await settled;
        for (let tries = 0; !state; tries++) {   // a reading just stopped takes a moment to end
          if (mineRun.stopped) throw new Error("stopped before it began");
          try {
            state = await ia.call("/lire", { mode: mine, page: page + 1, rect, revision });
          } catch (e) {
            if (e.code !== "ia_busy" || tries >= 20 || mineRun.stopped) throw e;
            await pause(POLL_MS);
          }
        }
        // asked to stop while the page was being drawn for it: there was nothing to stop yet
        if (mineRun.stopped) await mineRun.stop();
        const { id } = state;
        while (RUNNING.includes(state.phase) && state.id === id) {
          if (mine === "poussee") {
            const told = state.phase !== "lecture" ? "Préparation de l'analyse…" : state.share ? "Analyse du tableau\u00a0: " +
              Math.round(100 * state.share) + "\u00a0%" : "Analyse du tableau…";
            if (text.textContent !== told) text.textContent = told;
            if (state.phase === "lecture" && state.share) bar.value = state.share; else bar.removeAttribute("value");
          }
          await pause(POLL_MS);
          state = await ia.call("/lecture");
        }
        if (state.id !== id) error = "ia_failed";
      } catch (e) {
        error = mineRun.stopped ? null : e.code || "ia_failed";
      }
      if (running === mineRun) running = null;
      done();
      if (over || mode !== mine) return;
      if (!error && state && state.phase === "erreur") error = state.error || "ia_failed";
      if (error === "ia_not_installed") { await ia.refresh(); if (!over && mode === mine) absent(); return; }
      if (error) { failed(error); return; }
      if (!state || state.phase !== "finie" || !state.result) {
        const again = button("Relire", "", start);
        waiting(el("p", null, "Lecture arrêtée."), again);
        again.focus();
        return;
      }
      tables[mine] = tableOf(state.result);
      sync();
      drawTable();
      heard.textContent = "Tableau lu. " + notesText.textContent;
      const first = rightScroll.querySelector("td");
      if (first && (!dialog.contains(document.activeElement) || document.activeElement === document.body || document.activeElement === dialog)) {
        first.focus();
      }
    }

    // ---- what keeps the table ----

    async function kept(gesture) {
      if (editing) editing.commit(false);
      const table = tables[mode];
      if (!table) return;
      const still = [copy, save, write];
      for (const node of still) node.disabled = true;
      head.inert = notes.inert = body.inert = true;   // what is kept is what was shown at the click
      say("");
      try { await gesture(table); } finally {
        head.inert = notes.inert = body.inert = false;
        if (!over) for (const node of still) node.disabled = !tables[mode];
      }
    }

    function doCopy() {
      return kept(async (table) => {
        try {
          await Editor.selection.copyPayload(Editor.selection.tableParts(table));
          table.changed = false;
          say("Tableau copié.");
        } catch (e) {
          say("La copie a échoué. Réessayez.", true);
        }
      }).then(() => { if (!over) copy.focus(); });
    }

    function doSave() {
      return kept(async (table) => {
        const name = (doc.name || "document").replace(/\.pdf$/i, "") + "_page" + (page + 1) + "_tableau.csv";
        const rows = textsOf(table);
        try {
          if (Editor.native) {
            const path = await Editor.pickSavePath({ suggested: name });
            if (!path) return;
            say("Tableau enregistré\u00a0: " + (await ia.call("/csv", { rows, path })).path);
          } else {
            const reply = await fetch("/api/ia/csv", { method: "POST", body: JSON.stringify({ rows, path: null }),
              headers: { "X-Editor-Token": token, "Content-Type": "application/json" } });
            if (!reply.ok) throw new Error("HTTP " + reply.status);
            const url = URL.createObjectURL(await reply.blob());
            const link = el("a");
            link.href = url;
            link.download = name;
            link.hidden = true;
            dialog.appendChild(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(url), 60000);
            say("Tableau enregistré.");
          }
          table.changed = false;
        } catch (e) {
          say(e.code ? Editor.messageFor({ code: e.code, data: {} }) : "Le tableau n'a pas pu être enregistré. Réessayez.", true);
        }
      }).then(() => { if (!over) save.focus(); });
    }

    // the document has a new revision, and the page is still the one that was read
    function renew() {
      if (!Editor.state.doc) return;
      revision = Editor.state.doc.revision;
      for (const one of Object.values(tables)) one.revision = revision;
    }

    function doWrite() {
      return kept(async (table) => {
        let got = null;
        writing = true;
        // the page may be read by the OCR on the way: some seconds, during which nothing is stuck
        say("Écriture du tableau, quelques secondes…");
        const refused = (text) => { if (over) Editor.notify("error", text); else say(text, true); };
        try {
          got = await Editor.api("/api/ia/ecrire", { own: true, long: true, background: true, handle: Object.keys(ERRORS).concat("ia_bad_request"), json: {
            page: page + 1, rect: table.rect, rows: textsOf(table), revision: table.revision,
            places: table.rows.map((row) => row.map((c) => (c ? c.places : null))) } });
        } catch (e) {
          writing = false;
          if (e.code === "ia_not_written") {   // put back as it was, under a new revision
            await Editor.refresh();
            renew();
          }
          refused(ERRORS[e.code] || (e.code === "ia_bad_request" ? "Le tableau est vide\u00a0: il n'y a rien à écrire." :
            Editor.messageFor(e)));
          return;
        }
        writing = table.changed = false;
        const done = "Le texte du tableau est corrigé pour la recherche et la copie. L'image de la page ne change pas." +
          (got.read ? " Le reste de la page, jamais reconnu, l'est maintenant aussi." : "") + " Ctrl+Z annule.";
        const other = Object.values(tables).some((one) => one.changed);   // corrections of the other mode, asked by leave()
        if (!other) end();
        await Editor.refresh();
        Editor.notify("success", done);
        if (got.lost) {
          Editor.notify("warning", plural(got.lost, "case contient", "cases contiennent") +
            " des signes que PurePDF ne sait pas écrire\u00a0: ils manquent dans la recherche et la copie.");
        }
        if (other && !over) {
          renew();
          say(done);
          leave();
        }
      }).then(() => { if (!over) write.focus(); });
    }

    // ---- the end ----

    function reframe() {
      if (leave()) choosing.start();
    }

    const changed = () => (!!editing && editing.changed()) || Object.values(tables).some((table) => table.changed);

    function leave() {
      if (over) return true;
      if (editing) editing.commit(false);
      if (changed() && !window.confirm(writing ? "Fermer pendant l'écriture\u00a0? Si elle n'aboutit pas, vos corrections seront perdues." :
          "Fermer sans garder vos corrections\u00a0? Elles ne sont ni copiées, ni enregistrées, ni écrites dans le PDF.")) return false;
      end();
      return true;
    }

    function end() {
      if (over) return;
      over = true;
      open = null;
      if (running) running.stop();
      if (stopWatch) stopWatch();
      dialog.close();
      dialog.remove();
      if (before && before.isConnected && before !== document.body) before.focus({ preventScroll: true });
    }

    dialog.addEventListener("cancel", (e) => { e.preventDefault(); leave(); });
    dialog.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setTimeout(leave); }
    });
    open = { end, leave, changed };
    document.body.appendChild(dialog);
    dialog.showModal();
    drawPicture();
    copy.disabled = save.disabled = write.disabled = true;
    ia.refresh().then(() => {   // another tab may have installed or removed a mode
      if (over || mode) return;
      const now = ia.status();
      const has = (key) => !!now && now.modes[key].installed;
      const wanted = lastMode && has(lastMode) ? lastMode : ["rapide", "poussee"].find(has) || lastMode || "rapide";
      choose(wanted);
      modeButtons[wanted].focus();
    });
  }

  // ---- the tool « Relire un tableau »: a table chosen on the page ------------------------------

  const choosing = (() => {
    let pill = null, hint = null, layer = null, drag = null, finding = null;
    const found = new Map();    // page -> [rects] of the frames shown
    const asked = new Set();
    const MIN = 12;             // pixels: a smaller frame is a click

    const slotOf = (n) => viewer.querySelector('.page-slot[data-page="' + n + '"]');
    const point = (ev) => {
      const r = viewer.getBoundingClientRect();
      return [ev.clientX - r.left + viewer.scrollLeft - viewer.clientLeft - layer.offsetLeft,
        ev.clientY - r.top + viewer.scrollTop - viewer.clientTop - layer.offsetTop];
    };
    const place = (node, [l, t, w, h]) => {
      Object.assign(node.style, { left: l + "px", top: t + "px", width: w + "px", height: h + "px" });
    };

    function take(n, rect) {
      const page = Editor.state.doc.pages[n];
      stop();
      openWindow(n, [Math.max(0, rect[0]), Math.max(0, rect[1]), Math.min(page.width, rect[2]), Math.min(page.height, rect[3])]);
    }

    function draw() {
      if (!pill || drag) return;
      const held = layer.contains(document.activeElement) ? document.activeElement.dataset.key : null;
      layer.textContent = "";
      const doc = Editor.state.doc;
      if (!doc) return;
      for (const [n, rects] of found) {
        const slot = slotOf(n), page = doc.pages[n];
        if (!slot || !page || !slot.offsetWidth) continue;
        const s = slot.offsetWidth / page.width;
        rects.forEach((rect, k) => {
          const node = el("button", "ia-found");
          node.type = "button";
          node.dataset.key = n + ":" + k;
          node.setAttribute("aria-label", "Relire le tableau " + (k + 1) + " de la page " + (n + 1));
          place(node, [slot.offsetLeft + rect[0] * s, slot.offsetTop + rect[1] * s, (rect[2] - rect[0]) * s, (rect[3] - rect[1]) * s]);
          node.addEventListener("click", (e) => { e.stopPropagation(); take(n, rect); });
          layer.appendChild(node);
          if (held === node.dataset.key) node.focus({ preventScroll: true });
        });
      }
    }

    function tell() {
      if (!hint) return;
      const rects = found.get(Editor.state.page);
      hint.textContent = !rects && asked.has(Editor.state.page) ? "Recherche des tableaux de la page…"
        : rects && rects.length ? "Cliquez sur un tableau, ou tracez un cadre autour." : "Tracez un cadre autour du tableau.";
    }

    // the tables of the page shown: those the editor knows, else those the deep reader finds
    async function look() {
      const doc = Editor.state.doc, n = Editor.state.page;
      if (!pill || !doc || asked.has(n)) { draw(); tell(); return; }
      const mine = pill, revision = doc.revision;
      asked.add(n);
      tell();
      let rects = [];
      try {
        const known = Editor.selection.tables.get(n) ||
          (await Editor.api("/api/selection/tables/" + n + "?rev=" + revision, { quiet: true, background: true })).tables;
        rects = (known || []).map((t) => t.bbox);
      } catch (e) { /* a frame drawn by hand is always possible */ }
      if (!rects.length && pill === mine) await ia.refresh();
      const state = ia.status();
      if (!rects.length && pill === mine && state && state.modes.poussee.installed) {
        let ended = null;
        const own = finding = Promise.all([finding, new Promise((resolve) => { ended = resolve; })]);   // two pages may be asked at once
        try {
          let got = await ia.call("/reperer", { page: n + 1, revision });
          if (pill !== mine) await ia.call("/arreter", {});   // given up while the page was being drawn for it
          const { id } = got;
          while (RUNNING.includes(got.phase) && got.id === id && pill === mine) {
            await pause(POLL_MS);
            got = await ia.call("/lecture");
          }
          if (got.id === id && got.phase === "finie") rects = got.result.tables;
        } catch (e) { /* the same */ }
        ended();
        own.then(() => { if (finding === own) finding = null; });
      }
      if (pill !== mine || !Editor.state.doc || Editor.state.doc.revision !== revision) return;
      found.set(n, rects);
      draw();
      tell();
      look();   // another page may have come meanwhile
    }

    function start() {
      if (pill || !Editor.state.doc) return;
      layer = el("div", "ia-layer");
      viewer.appendChild(layer);
      hint = el("span");
      hint.setAttribute("role", "status");
      const whole = el("button", "pillb", "Toute la page");
      whole.type = "button";
      whole.title = "Relire toute la page comme un seul tableau";
      whole.addEventListener("click", () => {
        const page = Editor.state.doc.pages[Editor.state.page];
        take(Editor.state.page, [0, 0, page.width, page.height]);
      });
      pill = Editor.showToolPill({ name: "Relire un tableau", icon: "form", escape: false, content: [hint, whole], onQuit: stop }) || true;
      viewer.classList.add("ia-choosing");
      tool.setAttribute("aria-pressed", "true");
      look();
    }

    function stop() {
      if (!pill) return;
      const mine = pill;
      pill = hint = drag = null;
      if (finding) {   // a table is not read before the search has let the reader go
        const search = finding;
        settled = ia.call("/arreter", {}).catch(() => {}).then(() => search);
      }
      found.clear();
      asked.clear();
      layer.remove();
      viewer.classList.remove("ia-choosing");
      tool.setAttribute("aria-pressed", "false");
      if (mine !== true) Editor.hideToolPill(mine);
    }

    viewer.addEventListener("mousedown", (ev) => {
      if (!pill || ev.button !== 0) return;
      const slot = document.elementsFromPoint(ev.clientX, ev.clientY).find((node) =>
        node.classList && node.classList.contains("page-slot") && viewer.contains(node));
      if (!slot) return;
      ev.preventDefault();
      ev.stopPropagation();
      const from = point(ev);
      drag = { slot, page: Number(slot.dataset.page), from, box: [...from, 0, 0], rubber: el("div", "ia-rubber") };
    }, true);
    window.addEventListener("mousemove", (ev) => {
      if (!drag) return;
      const { slot, from } = drag;
      const [x, y] = point(ev);
      const cx = Math.max(slot.offsetLeft, Math.min(x, slot.offsetLeft + slot.offsetWidth));
      const cy = Math.max(slot.offsetTop, Math.min(y, slot.offsetTop + slot.offsetHeight));
      drag.box = [Math.min(from[0], cx), Math.min(from[1], cy), Math.abs(cx - from[0]), Math.abs(cy - from[1])];
      if (!drag.rubber.isConnected && Math.max(drag.box[2], drag.box[3]) > 3) layer.appendChild(drag.rubber);
      place(drag.rubber, drag.box);
    });
    window.addEventListener("mouseup", (ev) => {
      if (!drag || ev.button !== 0) return;
      const { slot, page, box, rubber } = drag;
      drag = null;
      rubber.remove();
      // a gesture given up by the finger bridge (step 72), or a click: the frame under it takes it by its own click
      if (ev.noTap || box[2] < MIN || box[3] < MIN) return;
      const eat = (e) => { e.stopPropagation(); e.preventDefault(); };
      window.addEventListener("click", eat, { capture: true, once: true });
      setTimeout(() => window.removeEventListener("click", eat, { capture: true }), 0);
      const s = slot.offsetWidth / Editor.state.doc.pages[page].width;
      take(page, [(box[0] - slot.offsetLeft) / s, (box[1] - slot.offsetTop) / s,
        (box[0] + box[2] - slot.offsetLeft) / s, (box[1] + box[3] - slot.offsetTop) / s]);
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key !== "Escape" || !pill || document.querySelector("dialog[open]")) return;
      ev.preventDefault();
      ev.stopPropagation();
      if (drag) { drag.rubber.remove(); drag = null; return; }
      stop();
    }, true);
    window.addEventListener("resize", () => setTimeout(draw, 0));
    Editor.on("change", () => { if (pill) { if (Editor.state.doc) look(); else stop(); } });

    return { start, stop, toggle: () => { if (pill) stop(); else start(); } };
  })();

  const HINT = "Lit un tableau scanné, puis vous corrigez ses cases";
  const tool = Editor.registerTool({ id: "ia-tableau", label: "Relire un tableau", group: "scan", icon: "form",
    section: "Tableaux scannés, lecture par IA", hint: HINT,
    onClick: () => choosing.toggle() });
  tool.setAttribute("aria-pressed", "false");
  const section = tool.parentNode;   // its title, the tool, the card: hidden as a whole outside Windows
  section.hidden = true;

  const about = (() => {
    const box = el("div", "ia-about");
    box.id = "ia-about";
    const why = el("p", "ia-why", "L'OCR lit les mots. L'IA retrouve aussi les lignes et les colonnes d'un tableau scanné, " +
      "à copier ou à enregistrer en CSV. Elle peut aussi relire une page entière, par « Rendre le texte modifiable ».");
    const rows = Object.entries(ia.MODES).map(([mode, { name, brief }]) => {
      const row = el("div", "ia-row"), text = el("div"), state = el("span");
      row.dataset.mode = mode;
      text.append(el("b", null, name), el("small", null, brief));
      row.append(text, state);
      return [mode, row, state];
    });
    const go = el("button", "btn");
    go.type = "button";
    go.id = "ia-to-options";
    go.addEventListener("click", () => Editor.openOptions("securite", "ia-card", go));
    const safe = el("p", "ia-safe", "Facultatif et gratuit. La lecture se fait sur ce PC\u00a0: aucun document n'est envoyé.");
    box.append(why, ...rows.map(([, row]) => row), go, safe);
    section.append(box);
    // the readers may have been installed or removed in another tab, or by another window of PurePDF
    new IntersectionObserver((seen) => { if (seen.some((one) => one.isIntersecting)) ia.refresh(); }).observe(box);

    return (now) => {
      const none = !Object.values(now.modes).some((state) => state.installed);
      why.hidden = safe.hidden = !none;
      const hint = none ? HINT : "Choisissez un tableau de la page, puis corrigez ses cases";
      const small = tool.querySelector("small");
      if (small.textContent !== hint) small.textContent = hint;
      go.classList.toggle("primary", none);
      go.textContent = none ? "Installer dans les options…" : "Gérer dans les options…";
      for (const [mode, , said] of rows) {
        const { installed, phase } = now.modes[mode];
        const text = installed ? "Installée" : phase === "installation" || phase === "ailleurs" ? "En cours…" : "À installer";
        if (said.textContent === text) continue;
        said.className = installed ? "ia-in" : "ia-out";
        said.replaceChildren(...(installed ? [Editor.icon("ok")] : []), text);
      }
    };
  })();

  // another document in the place of this one (a file dropped), the program closed: the corrections are asked first
  Editor.holdInput({ pending: () => !!open && open.changed(), ask: async () => !open || open.leave() });
  Editor.on("open", () => { choosing.stop(); if (open) open.end(); });
  ia.watch((now) => {
    if (section.hidden === now.available) section.hidden = !now.available;
    if (now.available) about(now);
  });

  // the entry of the menus of a table; page from 0, bbox in points of the page as displayed
  Editor.ready.then(() => {
    if (!Editor.selection) return;
    Editor.selection.hooks.reread = (page, table) => {
      if (!ia.status() || !ia.status().available) return;
      Editor.selection.separator();
      Editor.selection.entry("Relire le tableau…", "ocr", () => { choosing.stop(); openWindow(page, table.bbox); });
    };
  });
})();
