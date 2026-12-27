/*
 * textedit.js: tool "Corriger le texte" (step 04).
 *
 * Click on a word of the displayed page: the server reads the word, its font,
 * size and colour (POST /api/textedit/locate); Shift+click on another word of the
 * same line extends the selection. The panel takes the new text; "Remplacer" (or
 * Enter) sends the clicked points and the text (POST /api/textedit/replace): the
 * server reads the selection again and decides everything else.
 *
 * Editor.onPageClick does not give the Shift key: a click listener of the
 * capture phase on the document records it just before.
 * Step 35: on a scanned page (window.EditorScanEdit) a click the tool cannot take (no word
 * read there yet) proposes « Rendre le texte modifiable » or « Corriger le scan » instead.
 * The base skips Ctrl+Z and Ctrl+Y while the focus is in a field, so typing in
 * the field never undoes the document.
 */
(function () {
  "use strict";

  const MESSAGES = {
    textedit_no_word: "Aucun mot à cet endroit\u00a0: cliquez sur un mot de la page.",
    textedit_not_same_line: "Maj+clic étend la sélection sur la même ligne seulement.",
    textedit_unreadable: "Ce texte ne peut pas être corrigé\u00a0: le PDF ne permet pas de retrouver les lettres de sa police.",
    textedit_direction: "Ce texte ne peut pas être corrigé\u00a0: il n'est écrit ni à l'horizontale ni à la verticale.",
    textedit_text_too_long: "Le nouveau texte dépasse 500 caractères.",
    textedit_control_char: "Le nouveau texte contient un caractère invisible (retour à la ligne, tabulation…)\u00a0: retirez-le.",
    textedit_right_to_left: "Les écritures de droite à gauche (hébreu, arabe) ne sont pas prises en charge\u00a0: retirez ces lettres.",
    textedit_glyph_missing: "Aucune police installée n'a toutes les lettres de ce texte.",
    textedit_bad_request: "Cette correction n'a pas abouti. Réessayez.",
    textedit_stale: "Le document a changé depuis le choix du mot\u00a0: cliquez de nouveau sur le mot.",
    textedit_pending_redaction: "Cette page porte une zone à masquer non appliquée\u00a0: la correction l'appliquerait aussi. Appliquez-la ou retirez-la d'abord.",
  };
  const CODES = Object.keys(MESSAGES);

  let active = false;
  let shiftDown = false;
  let selection = null; // {page, points, info, revision}
  let sending = null;  // the selection whose correction is on its way (one at a time, 04/B05)
  let button = null;
  let frame = null;
  let panel = null;
  let view = null;  // the view "Corriger le texte" of the panel while a word is chosen
  let pill = null;  // the pill of the tool (Editor.showToolPill)
  const els = {};

  function fmtSize(v) {
    return String(Math.round(v * 10) / 10).replace(".", ",") + " pt";
  }

  // The family of a font name, so that « Arial », « Arial Regular » and « ArialMT » read as one
  // font (04/B35): no subset prefix, no style word, no MT or PS ending, no space nor punctuation.
  function family(name) {
    return String(name || "").replace(/^[A-Z]{6}\+/, "")
      .replace(/[-, ]*(regular|roman|normal|book|bold|italic|oblique)/gi, "")
      .replace(/(PS)?MT$/, "").replace(/[^\p{L}\p{N}]/gu, "").toLowerCase();
  }

  function substitution(result) {
    if (family(result.font) === family(result.original_font)) {
      return "Police de remplacement\u00a0: « " + result.font + " », de la même famille que la police du document (« " +
        result.original_font + " »), qui n'a pas toutes les lettres du nouveau texte.";
    }
    return "Police de remplacement\u00a0: « " + result.font + " » au lieu de « " +
      result.original_font + " », qui n'a pas toutes les lettres du nouveau texte.";
  }

  function message(error) {
    if (error.code === "textedit_too_long") {
      return "Le nouveau texte ne tient pas dans la place disponible, même à la moitié de la taille d'origine (" +
        fmtSize(error.data.size) + ", minimum " + fmtSize(error.data.min_size) + "). Raccourcissez-le.";
    }
    return MESSAGES[error.code] || Editor.messageFor(error);
  }

  // `own`: a call of the chosen word itself (« Remplacer »), not asked by the guard of an input
  // in progress (Editor.api, step 20)
  async function call(path, json, own) {
    try {
      return await Editor.api(path, { json, own, handle: CODES.concat(["textedit_too_long"]) });
    } catch (e) {
      if (CODES.includes(e.code) || e.code === "textedit_too_long") Editor.notify("error", message(e));
      throw e;
    }
  }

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

  // « TimesNewRomanPS-BoldMT » reads « Times New Roman gras »; the name of the file stays in the tooltip
  const STYLES = { bold: "gras", italic: "italique", oblique: "italique", bolditalic: "gras italique",
    boldoblique: "gras italique", regular: "", roman: "" };
  function plainName(font) {
    const [stem, style, ...rest] = font.replace(/^[A-Z]{6}\+/, "").replace(/(PS)?MT$/, "").split("-");
    const french = style === undefined ? "" : STYLES[style.toLowerCase()];
    if (/\s/.test(font) || rest.length || french === undefined) return font;
    return (stem.replace(/PS$/, "").replace(/([a-z])([A-Z])/g, "$1 $2") + " " + french).trim() || font;
  }

  // ---- panel --------------------------------------------------------------

  function showPanel() {
    const info = selection.info;
    els.input.value = info.text;
    els.font.textContent = plainName(info.font) + (info.partial ? " (partielle)" : "");
    els.font.title = info.font + (info.partial ? "\u00a0: le PDF ne contient que les caractères déjà utilisés, "
      + "une lettre absente prend une police voisine" : "");
    els.size.textContent = fmtSize(info.size);
    els.colorValue.textContent = info.color;
    els.swatch.style.background = info.color;
    // the chosen word takes the place of the list of Corriger (recette point 4, B-correction.png)
    if (!view) {
      view = Editor.showPanelView({ task: "corriger", title: "Corriger le texte", back: "Corriger",
        hint: "Mot choisi, page " + (selection.page + 1), adopt: panel,
        onBack: () => { view = null; clearSelection(); },
        // a new word typed is not dropped without a question by another tool (B42), nor by a
        // click on a task of the rail (step 10): the chosen word does not stay on the page
        mayLeave: mayDrop, askOnTask: true });
    }
    panel.hidden = false;
    els.input.focus();
    els.input.select();
  }

  // The guard of a typed text (B42, step 10): true when the chosen word may be dropped now,
  // after the question when a new text was typed. A gesture may reach the guard by several
  // ways (the pill of « Modifier la ligne », then its click on the button of this tool): a
  // refusal holds for the rest of the gesture, so that the question is asked once.
  // Refused, the focus goes back into the field, the caret at the end (B06 of step 10), at once
  // and once the gesture that asked is over (a click elsewhere would take it again).
  let refused = false;
  function mayDrop() {
    // a text on its way is not dropped: it is being written
    if (!selection || selection === sending || els.input.value === selection.info.text) return true;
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

  // Leaving the tool (its button, « Quitter » of its pill, the pill of another tool): the
  // question first; refused, the tool stays with its word and shows its pill again (the
  // model of richtext.js, B27: the base then tells the new tool to leave).
  function quit() {
    if (!active) return;
    if (mayDrop()) setActive(false);
    else showPill();
  }

  function showPill() {
    // its own pill hidden first: shown, the base would make this tool leave
    if (pill) Editor.hideToolPill(pill);
    pill = Editor.showToolPill({ name: "Corriger le texte", hint: "Maj+clic étend la sélection sur la même ligne",
      icon: "word", escape: false, onQuit: quit });
  }

  function clearSelection() {
    selection = null;
    if (panel) panel.hidden = true;
    if (frame) frame.hidden = true;
    if (view) { const v = view; view = null; v.close(); }
  }

  async function choose(point) {
    const extend = shiftDown && selection && selection.page === point.page &&
      selection.revision === Editor.state.doc.revision;
    const points = extend ? [selection.points[0], [point.x, point.y]] : [[point.x, point.y]];
    // Step 35: on a scanned page (scanedit.js) a word the tool cannot take (a page not recognised
    // yet, no word there) is no refusal: the page proposes to make its text editable, or
    // « Corriger le scan »; converted, the same click is made again on the new text
    const scan = !extend && window.EditorScanEdit && window.EditorScanEdit.isScan(point.page);
    let info;
    try {
      info = scan ? await Editor.api("/api/textedit/locate", { json: { page: point.page, points }, quiet: true })
        : await call("/api/textedit/locate", { page: point.page, points });
    } catch (e) {
      if (scan && e.code !== "input_kept" && e.code !== "network") {
        await window.EditorScanEdit.propose(point, (p) => choose(p));
      }
      return;
    }
    // the view of another tool in the panel (a typed « Texte » block, a modified zone) is
    // asked before the chosen word takes its place (B43), and so is the view of this tool
    // when another word would take the place of a typed text (B44): refused, the click
    // does nothing
    if (view ? !mayDrop() : !Editor.mayLeaveView()) return;
    selection = { page: point.page, points, info, revision: Editor.state.doc.revision };
    placeFrame();
    showPanel();
  }

  // The word chosen while a correction was on its way is read again on the document that
  // correction changed, so that it stays chosen and its own correction is not stale (04/B06).
  async function locateAgain(s) {
    let info;
    try {
      info = await call("/api/textedit/locate", { page: s.page, points: s.points });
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

  async function replace() {
    // one correction at a time: a second Entrée or click while the first one runs is ignored
    // (04/B05), and a word chosen meanwhile is kept (04/B06)
    if (!selection || sending) return;
    const sel = selection;
    sending = sel;
    let result;
    try {
      try {
        result = await call("/api/textedit/replace", {
          page: sel.page, points: sel.points, text: els.input.value, revision: sel.revision }, true);
      } catch (e) {
        if (e.code === "textedit_stale" && selection === sel) clearSelection();
        return;
      }
      if (selection === sel) clearSelection();
      await Editor.refresh();
      if (selection) await locateAgain(selection);
    } finally {
      sending = null;
    }
    if (result.substituted) {
      Editor.notify("warning", substitution(result));
    }
    if (result.reduced) {
      Editor.notify("warning", "Texte réduit de " + fmtSize(result.original_size) + " à " +
        fmtSize(result.size) + " pour tenir dans la place disponible.");
    }
    Editor.notify("success", result.text ? "Texte remplacé." : "Texte effacé.");
  }

  // « Présentation » covers the panel: a new text typed is written, a word only chosen stays so. True
  // when nothing typed is left, else a promise of it; refused, it stays in its field, the reason told.
  const typed = () => !!selection && !!els.input && els.input.value !== selection.info.text;
  function settle() {
    if (!typed() && !sending) return true;
    return (async () => {
      while (sending) await new Promise((r) => setTimeout(r, 30));
      if (typed()) await replace();
      return !typed();
    })();
  }

  window.EditorWord = { settle };

  function setActive(on) {
    active = on;
    button.setAttribute("aria-pressed", on ? "true" : "false");
    button.classList.toggle("active", on);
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
    // the fields of the mock-up (B-correction.png): label over its field, the facts of the
    // word in a box, the footer at the bottom of the panel (class pv-fill, app.css)
    container.classList.add("pv-fill");
    const label = document.createElement("label");
    label.className = "lb";
    label.textContent = "Nouveau texte";
    label.htmlFor = "textedit-input";
    const input = document.createElement("input");
    input.id = "textedit-input";
    input.type = "text";
    input.className = "in";
    input.maxLength = 500;
    input.autocomplete = "off";
    const field = document.createElement("div");
    field.className = "pf";
    field.append(label, input);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); replace(); }
      else if (e.key === "Escape") { e.preventDefault(); clearSelection(); }
    });
    const dl = document.createElement("dl");
    dl.className = "textedit-info facts";
    const origin = document.createElement("div");
    origin.className = "pf";
    const originLabel = document.createElement("span");
    originLabel.className = "lb";
    originLabel.textContent = "Texte d'origine";
    origin.append(originLabel, dl);
    function row(term) {
      const dt = document.createElement("dt");
      dt.textContent = term;
      const dd = document.createElement("dd");
      dl.append(dt, dd);
      return dd;
    }
    els.font = row("Police");
    els.size = row("Taille");
    const colorRow = row("Couleur");
    els.swatch = document.createElement("span");
    els.swatch.className = "textedit-swatch";
    els.swatch.setAttribute("aria-hidden", "true");
    els.colorValue = document.createElement("span");
    colorRow.append(els.swatch, els.colorValue);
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
    ok.addEventListener("click", () => replace());
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "btn";
    cancel.textContent = "Annuler";
    cancel.addEventListener("click", () => clearSelection());
    buttons.append(keys, cancel, ok);
    const tip = document.createElement("div");
    tip.className = "tip";
    if (Editor.icon) tip.appendChild(Editor.icon("bulb"));
    const tipText = document.createElement("span");
    tipText.textContent = "Le nouveau texte garde la police d'origine si elle a toutes ses lettres."
      + " Sinon, une police de remplacement est prise et un message vous le signale.";
    tip.appendChild(tipText);
    container.append(field, origin, tip, buttons);
    els.input = input;
  }

  // ---- wiring ---------------------------------------------------------------

  button = Editor.registerTool({
    id: "textedit", label: "Corriger le texte", group: "texte",
    onClick: () => { if (active) quit(); else setActive(true); },
  });
  button.setAttribute("aria-pressed", "false");

  Editor.registerPanel({ id: "textedit", title: "Corriger le texte", render });

  frame = document.createElement("div");
  frame.id = "textedit-frame";
  frame.hidden = true;
  frame.className = "word-frame";  // app.css: --doc-accent outline, --doc-sel background
  document.getElementById("viewer").appendChild(frame);

  document.addEventListener("click", (e) => { shiftDown = e.shiftKey; }, true);
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !active || e.defaultPrevented || document.querySelector("dialog[open]")) return;
    // outside the field, a typed text is asked first (B04 of step 10); in the field, Échap
    // cancels, as the panel says
    if (selection) { if (document.activeElement !== els.input && mayDrop()) clearSelection(); }
    else setActive(false);
  });

  Editor.onPageClick(async (point) => {
    if (!active) return;
    if (window.EditorScanEdit) await window.EditorScanEdit.known(point.page);
    // a text of the editor (step 19) is retouched with the tool Texte, never corrected here;
    // the list of the texts not read yet is waited for, and refuses when it does not come
    const refused = window.EditorTextLayer ? await window.EditorTextLayer.refusal(point) : null;
    if (refused) { Editor.notify("error", refused); return; }
    if (!active) return;
    choose(point);
  });

  // a text read by the OCR (ocr.js) moves no word: the chosen one goes on at the new revision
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
  });
  document.getElementById("page-image").addEventListener("load", placeFrame);
  window.addEventListener("resize", placeFrame);
})();
