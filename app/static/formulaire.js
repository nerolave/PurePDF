/*
 * formulaire.js: step 08, the AcroForm fields filled on the displayed page.
 *
 * A layer of native controls (input, textarea, select) lies over #page-image in
 * #viewer, one control per field of the displayed page, on the rectangle of the
 * field turned into display pixels: the rectangle comes in points of the
 * UNROTATED page (GET /api/overlay/fields), the inverse of the derotation matrix
 * of core.js turns it into points of the displayed page, then the display scale
 * (image width / page width) into pixels. The controls stay upright on a rotated
 * page. The layer is redrawn on every change of document, page or zoom
 * (Editor.on("change")) and on a resize of the window.
 *
 * A value is written on change (leaving the field, Entrée in a field of one
 * line, a click on a box, a choice in a list), never on each key, through the
 * write queue of the Formulaire panel (window.EditorFormWrites of overlay.js):
 * one write per value, so one step of the history, and the panel follows by the
 * refresh that ends every write (and the page follows the panel the same way).
 *
 * Step 11: Ctrl+click on a chosen radio button unchooses its whole group (the
 * value false, written Off on every widget of the group); a radio chosen does
 * not fire change when clicked again, so the gesture is caught on its click. On a
 * check box Ctrl+click toggles it as a plain click does (a ticked box unticks).
 *
 * Other tools: while a tool of the bar is on (any toolbar button with
 * aria-pressed="true": Texte, Cocher, Corriger le texte, Modifier le paragraphe
 * or la ligne, Corriger le scan) or while a block of those tools is on the page
 * (signature or text block, mark of Cocher, zone of the rich text, menu of
 * Signature), the layer takes the class e08f-off: pointer-events none, so every
 * click goes through to the page image and to Editor.onPageClick as before.
 *
 * Step 29: while « Préparer » is chosen in the panel « Formulaire » (formprep.js sets
 * #app-frame[data-formulaire="preparer"]), the layer is hidden: no control of this file
 * takes a click, the fields are drawn by formprep.js instead. The layer keeps following the
 * document meanwhile, so « Remplir » shows the fields created at once when it comes back.
 *
 * Lot D2: the widgets of `others` of the same reply are drawn too, on their
 * rectangle. A signature field is a button, light blue like the fields: a click
 * (or Entrée, Espace) calls window.EditorSignature.open({page, rect}) of
 * overlay.js, which fits the chosen signature in the rectangle of the field. A
 * push button is shown inert: its caption on a grey dashed box, out of the
 * order of Tab, no action and no JavaScript on a click. Since step 68 a file whose
 * reply says `javascript` is told by the banner of javascript.js, which lets the user
 * allow its scripts; since step 30 the engine applies the standard formats itself
 * (number, date, zip).
 *
 * Step 50: a required field still empty (GET /api/formprep/required, the flag « required » of
 * the PDF) is marked on the page and in the list of the panel: a bar on its right side in the
 * red of the theme and a description « Champ obligatoire, encore vide. », never the amber of the
 * field aimed at (step 46). The mark is computed from the state at every paint, during the typing
 * too (the value of the control being typed into counts), so it survives every rebuild; it is
 * classes and aria-describedby only: no value, no order of Tab, no « modifié », no history. A
 * radio group or a check box is empty while nothing is chosen; a read only field never counts.
 * The part above the panel tells how many remain and « Champ obligatoire suivant » goes to the
 * next one, every page included. A save (« Enregistrer », « Enregistrer sous », the closing of
 * the window) with required fields still empty asks first (Editor.watchCalls): « Voir le
 * premier » stops the save, « Enregistrer quand même » lets it go, Échap stops it.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const viewer = $("viewer");
  const img = $("page-image");

  // The gesture of step 11 in one place, for the radios of the page and for those of the list of
  // the panel « Formulaire » (overlay.js, B09 of step 11): Ctrl+click on a chosen radio unchooses
  // its whole group. A chosen radio does not fire change when clicked again, so the gesture is
  // caught on its click; the state before the click is read at the press (a plain click on a
  // chosen radio leaves it chosen). `group()` gives the radios of the group, `unchoose()` writes
  // « aucun choix » (the value false, Off on every widget of the group).
  function untickOnCtrlClick(radio, group, unchoose) {
    radio.addEventListener("mousedown", () => { radio.e11Was = radio.checked; });
    radio.addEventListener("click", (e) => {
      if (!(e.ctrlKey || e.metaKey) || !radio.e11Was) return;
      // a cancelled click gives the radio back its former state: cleared just after
      e.preventDefault();
      radio.e11Was = false;
      setTimeout(() => {
        for (const other of group()) other.checked = false;
        unchoose();
      }, 0);
    });
  }
  window.EditorFormGestures = { untickOnCtrlClick };

  // the same sentence as the refusal field_no_appearance of overlay.js, said at the click
  const NO_APPEARANCE = "Ce PDF ne permet pas de cocher cette case\u00a0: cochez-la avec l'outil « Cocher ».";

  const style = document.createElement("style");
  style.textContent = `
    .e08f-layer { position: absolute; left: 0; top: 0; width: 0; height: 0; z-index: 3; text-align: left; }
    .e08f-layer.e08f-off, .e08f-layer.e08f-off * { pointer-events: none; }
    .e08f-layer.e08f-prep { display: none; }
    .e08f-field { position: absolute; box-sizing: border-box; margin: 0; padding: 0 2px; border: 1px solid var(--form-line);
      background: var(--form-bg); color: var(--doc-ink); font-family: Helvetica, Arial, sans-serif; border-radius: 0; }
    textarea.e08f-field { resize: none; padding: 1px 2px; white-space: pre-wrap; overflow: auto; }
    select.e08f-field { padding: 0; }
    .e08f-field:focus, .e08f-box:focus-within { outline: 2px solid var(--accent); outline-offset: 0; }
    .e08f-box { position: absolute; box-sizing: border-box; display: flex; align-items: center;
      justify-content: center; background: var(--form-box); border: 1px solid var(--form-line); }
    .e08f-box input.e08f-field { position: static; border: 0; padding: 0; background: none; }
    .e08f-box input { margin: 0; width: 80%; height: 80%; min-width: 8px; min-height: 8px; cursor: pointer; }
    .e08f-readonly, .e08f-box.e08f-readonly { background: var(--form-ro-bg); border: 1px dashed var(--form-ro-line); color: var(--form-ro-ink);
      cursor: not-allowed; }
    .e08f-box.e08f-readonly { background: var(--form-ro-box); }
    .e08f-box.e08f-noap input { pointer-events: none; }
    .e08f-other { position: absolute; box-sizing: border-box; margin: 0; padding: 0 4px; overflow: hidden;
      display: flex; align-items: center; justify-content: center; white-space: nowrap;
      font: 12px Helvetica, Arial, sans-serif; border-radius: 0; }
    .e08f-sig { border: 1px solid var(--form-line); background: var(--form-sig-bg); color: var(--form-sig-ink); cursor: pointer; }
    .e08f-sig:hover { background: var(--form-sig-hover); }
    .e08f-sig.e08f-signed, .e08f-sig.e08f-signed:hover { background: transparent; cursor: default; }
    .e08f-sig:focus { outline: 2px solid var(--accent); outline-offset: 0; }
    .e08f-button { border: 1px dashed var(--form-ro-line); background: var(--form-btn-bg); color: var(--form-btn-ink);
      cursor: not-allowed; user-select: none; }
    /* step 46: the field aimed at, on the page (its outline replaces the one of :focus).
       Its amber wash is the accent mixed into the control's own background, so it keeps the
       opacity of that background (46/B04): a control that draws its value itself (text, text of
       several lines, list, drop-down list, read only) stays opaque and hides the appearance
       printed by the page image under it; only what draws no value of its own (box of a check
       box or radio button, signature field, push button) stays translucent, as before. Each kind
       names its own background variable of app.css, in the order of its rules above (a rule
       that comes later, or is more precise, wins as there): the guarded test of step 09 wants
       every variable a script uses defined in app.css. */
    .e08f-layer .e46-on { outline: 2px solid var(--accent); outline-offset: 0;
      background: color-mix(in srgb, var(--accent) 30%, transparent); }
    .e08f-layer .e08f-field.e46-on { background: color-mix(in srgb, var(--accent) 30%, var(--form-bg)); }
    .e08f-layer .e08f-readonly.e46-on { background: color-mix(in srgb, var(--accent) 30%, var(--form-ro-bg)); }
    .e08f-layer .e08f-box.e46-on { background: color-mix(in srgb, var(--accent) 30%, var(--form-box)); }
    .e08f-layer .e08f-box.e08f-readonly.e46-on { background: color-mix(in srgb, var(--accent) 30%, var(--form-ro-box)); }
    .e08f-layer .e08f-sig.e46-on { background: color-mix(in srgb, var(--accent) 30%, var(--form-sig-bg)); }
    .e08f-layer .e08f-sig.e08f-signed.e46-on { background: color-mix(in srgb, var(--accent) 30%, transparent); }
    .e08f-layer .e08f-button.e46-on { background: color-mix(in srgb, var(--accent) 30%, var(--form-btn-bg)); }
    .e08f-layer .e46-on input.e08f-field { outline: none; }
    .e08f-layer .e46-hover { outline: 1px dashed var(--accent); outline-offset: 0; }
    .e46-tag { position: absolute; z-index: 4; pointer-events: none; box-sizing: border-box; max-width: 240px;
      padding: 0 6px; border-radius: 3px 3px 0 0; background: var(--accent-fill); color: var(--accent-on);
      font: 600 11px/16px Helvetica, Arial, sans-serif; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    /* and its row in the list of the panel « Formulaire » (overlay.js) */
    .e03-form .fr.e46-row { border-left: 3px solid var(--accent); padding-left: 3px; background: var(--accent-soft); }
    .e03-form .fr.e46-row > .lb, .e03-form .fr.e46-row.e03-check > span { color: var(--accent-ink); }
    .e03-form .e46-on:not([type="checkbox"]):not([type="radio"]) { outline: 0; box-shadow: inset 0 0 0 2px var(--accent); }
    .e03-form input.e46-on[type="checkbox"], .e03-form input.e46-on[type="radio"] { outline: 2px solid var(--accent); outline-offset: 1px; }
    .e03-form .fr.e46-hover { outline: 1px dashed var(--accent); outline-offset: 0; }
    /* step 50: a required field still empty, a bar on the right side (the field aimed at has an
       amber outline all round and its row an amber bar on the left). Rule (50/B07, after
       50/B06): on the page the mark is painted inside the box of the field and above its
       control, never outside the box, so no neighbour covers it, it never falls on a neighbour
       (boxes 4 pt apart in a row of a table) and no control hides it, at every zoom (10 % to
       800 %), in both themes. A text field, a list or a combo box is its own box: an inset
       shadow 4 px wide along its right edge, painted over its background. A check box or radio
       button is an input inside a span .e08f-box, and that input keeps 8 px at least, so it
       covers a box of 8 px or less (50 % and below): the bar is a ::after of the span, above
       the input, from its outer right edge (over the border) and at most as wide as the box,
       that takes no click. A required box also comes above its neighbours in the layer
       (z-index 1), whose input may overflow their own box at 25 % and below. Inside the box the
       bar stays clear of the amber outline of 2 px drawn outside it (field aimed at, step 46,
       or focus); neither changes the value, the size or the place of the control. Rule
       (50/B08): a field aimed at or holding the focus comes above every box of the layer
       (z-index 2), so a close required box never covers its outline of 2 px, which reaches
       into that box at 25 % and below. Rule (50/B09): as on a box, the mark of a text field, a
       list or a combo box covers its border too, the 5 px of its right side from top to bottom
       (the inset shadow inside, a border image on the border, of the same width), so a field
       of one line keeps it at 10 %, where its border of 1 px top and bottom leaves no room
       inside for the shadow; a read only field keeps its dashed border, only its right side
       takes the colour. */
    .e08f-layer .e50-req { z-index: 1; box-shadow: inset -4px 0 0 var(--danger); border-right-color: var(--danger); }
    .e08f-layer .e08f-field.e50-req:not(.e08f-readonly) {
      border-image: linear-gradient(to left, var(--danger) 5px, var(--form-line) 5px) 1; }
    .e08f-layer .e46-on, .e08f-layer .e08f-field:focus, .e08f-layer .e08f-box:focus-within,
    .e08f-layer .e08f-other:focus { z-index: 2; }
    .e08f-layer .e08f-box.e50-req { box-shadow: none; }
    .e08f-layer .e08f-box.e50-req::after { content: ""; position: absolute; top: -1px; bottom: -1px; right: -1px;
      width: min(4px, calc(100% + 2px)); background: var(--danger); pointer-events: none; }
    .e03-form .fr.e50-req { box-shadow: inset -4px 0 0 var(--danger); }
    .e50-sum { margin: 8px 0 0; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px;
      padding: 6px 10px; border-radius: var(--r); box-shadow: inset 4px 0 0 var(--danger); }
    .e50-sum[hidden] { display: none; }
    .e50-sum p { margin: 0; }
    .e50-sum.e50-done { box-shadow: inset 4px 0 0 var(--ok); }
  `;
  document.head.appendChild(style);

  const layer = document.createElement("div");
  layer.id = "form-layer";
  layer.className = "e08f-layer";
  viewer.appendChild(layer);

  let data = null;        // last reply of /api/overlay/fields
  let loadedRevision = null;
  let request = 0;
  let inflight = 0;       // writes of this layer not finished
  let writeSeq = 0;       // writes of this layer started: a reply asked before the last one is old
  let dataSeq = 0;        // writeSeq when `data` was asked: below writeSeq, data predates a write
  let dataRevision = null; // revision of the document when `data` was asked
  let shown = null;       // what the layer shows: {token, page, keys}
  let required = { token: null, keys: new Set() };  // step 50: keys of the required widgets

  const keyOf = (f) => f.page + ":" + f.xref;

  // ---- geometry -----------------------------------------------------------------

  // Rectangle of a field in pixels of the layer: [left, top, width, height].
  // The box of page i in #viewer: its slot (.page-slot, not positioned, the size of the page shown),
  // which #page-image fills when the page is the current one.
  function boxOf(i) {
    return viewer.querySelector('.page-slot[data-page="' + i + '"]') || img;
  }

  // The pages that carry their fields: the current page and every page whose slot crosses the
  // visible part of #viewer widened by half its height above and below (fix of 2026-11-29: with
  // two pages side by side, or a page reached by scrolling, the fields were on the current page
  // only). A page far from the view carries none: a long form stays light.
  function pagesInSight() {
    const state = Editor.state;
    const pages = new Set([state.page]);
    const margin = viewer.clientHeight / 2;
    const top = viewer.scrollTop - margin, bottom = viewer.scrollTop + viewer.clientHeight + margin;
    for (const s of viewer.querySelectorAll(".page-slot")) {
      const y = s.offsetTop;
      if (y + s.offsetHeight > top && y < bottom) pages.add(Number(s.dataset.page));
    }
    // the page of the control being typed into keeps its fields while it scrolls away
    const active = layer.contains(document.activeElement) ? document.activeElement : null;
    if (active && active.e08Field) pages.add(active.e08Field.page);
    return [...pages].filter((n) => n < state.doc.page_count).sort((x, y) => x - y);
  }

  function displayRect(pageNo, rect) {
    const page = Editor.state.doc.pages[pageNo];
    const box = boxOf(pageNo);
    const [a, b, c, d, e, f] = page.derotation;
    const det = a * d - b * c;
    // inverse of the derotation: unrotated point -> point of the displayed page
    const ia = d / det, ib = -b / det, ic = -c / det, id = a / det;
    const ie = (c * f - d * e) / det, iff = (b * e - a * f) / det;
    const xs = [], ys = [];
    for (const [x, y] of [[rect[0], rect[1]], [rect[2], rect[3]], [rect[0], rect[3]], [rect[2], rect[1]]]) {
      xs.push(ia * x + ic * y + ie);
      ys.push(ib * x + id * y + iff);
    }
    const s = box.offsetWidth / page.width;
    const left = Math.min(...xs) * s, top = Math.min(...ys) * s;
    return [box.offsetLeft + left, box.offsetTop + top,
      (Math.max(...xs) - Math.min(...xs)) * s, (Math.max(...ys) - Math.min(...ys)) * s];
  }

  function place(el, field) {
    const [left, top, width, height] = displayRect(field.page, field.rect);
    const box = el.e08Box || el;
    box.style.left = left + "px";
    box.style.top = top + "px";
    box.style.width = width + "px";
    box.style.height = height + "px";
    if (!el.e08Box) {
      const multi = el.tagName === "TEXTAREA" || (el.tagName === "SELECT" && el.size > 1);
      const size = multi ? Math.min(12 * Editor.state.zoom, Math.max(height - 4, 6))
        : Math.max(6, Math.min(height * 0.7, 14 * Editor.state.zoom));
      el.style.fontSize = size + "px";
    }
  }

  // ---- writing ------------------------------------------------------------------

  function write(field, value) {
    const writes = window.EditorFormWrites;
    if (!writes) return Promise.resolve(false);
    const token = data && data.doc_token;
    inflight++;
    writeSeq++;
    return writes.write(field, value, token, () => !data || data.doc_token !== token)
      .then((ok) => {
        if (!ok) loadedRevision = null;  // the page shows the document again
        return ok;
      })
      .finally(() => {
        inflight--;
        if (!inflight) load(true);
      });
  }

  // Text typed is pending until written: on change (Entrée, leaving the field)
  // and before a save, an opening, an undo or a redo (overlay.js calls commit).
  // An editable combo box shows the label of a choice and writes its export value: a PDF
  // choice is a pair (export "1", label "Cristalliance Avenir"); a free text stays as typed.
  function shownText(field, value) {
    if (field.kind !== "combobox") return value;
    const o = (field.options || []).find((c) => c.value === value);
    return o && o.label ? o.label : value;
  }

  function storedValue(field, text) {
    if (field.kind !== "combobox") return text;
    const o = (field.options || []).find((c) => c.label === text);
    return o ? o.value : text;
  }

  function textControl(field, el) {
    el.value = shownText(field, field.value);
    el.e08Written = field.value;
    el.addEventListener("input", () => { el.pending = true; });
    el.commit = () => {
      if (!el.pending) return;
      el.pending = false;
      const stored = storedValue(el.e08Field || field, el.value);
      if (stored !== el.e08Written) {
        el.e08Written = stored;
        write(el.e08Field || field, stored);
      }
    };
    el.addEventListener("change", el.commit);
    el.addEventListener("blur", el.commit);
    if (el.tagName === "INPUT") {
      el.addEventListener("keydown", (e) => { if (e.key === "Enter") el.commit(); });
    }
  }

  function option(value, label, selected) {
    const o = document.createElement("option");
    o.value = value;
    o.textContent = label;
    o.selected = selected;
    return o;
  }

  function control(field) {
    let el;
    if (field.kind === "text") {
      el = document.createElement(field.multiline ? "textarea" : "input");
      if (!field.multiline) el.type = "text";
      if (field.maxlen) el.maxLength = field.maxlen;
      el.spellcheck = false;
      textControl(field, el);
    } else if (field.kind === "checkbox" || field.kind === "radio") {
      el = document.createElement("input");
      el.type = field.kind;
      if (field.kind === "radio") el.name = "e08f-" + field.page + "-" + field.name;
      el.checked = field.value;
      el.value = field.on_state;
      el.addEventListener("change", () => {
        if (field.kind === "checkbox") write(field, el.checked);
        else if (el.checked) write(field, true);
      });
      if (field.kind === "radio") {
        untickOnCtrlClick(el, () => [...layer.querySelectorAll('input[type="radio"]')].filter((o) => o.name === el.name),
          () => write(field, false));
      }
      const box = document.createElement("span");
      box.className = "e08f-box";
      box.appendChild(el);
      el.e08Box = box;
    } else if (field.kind === "combobox" && field.editable) {
      // Editable combo box: a text field with the options proposed (datalist).
      el = document.createElement("input");
      el.type = "text";
      const list = document.createElement("datalist");
      list.id = "e08f-list-" + field.page + "-" + field.xref;
      // the label is what a choice puts in the field (the export value stays hidden)
      for (const o of field.options) list.appendChild(option(o.label || o.value, "", false));
      el.setAttribute("list", list.id);
      el.e08List = list;
      textControl(field, el);
    } else {
      el = document.createElement("select");
      if (field.kind === "listbox") {
        el.multiple = !!field.multiselect;
        el.size = Math.max(2, field.options.length);
      }
      const values = field.values || [field.value];
      // a list box without value shows its choices only, none selected (03/B22); a combo box
      // needs a blank row to show that none is chosen
      if (field.kind !== "listbox" && !field.options.some((o) => o.value === field.value)) {
        const empty = option("", "", true);
        empty.disabled = true;
        el.appendChild(empty);
      }
      for (const o of field.options) el.appendChild(option(o.value, o.label, values.includes(o.value)));
      el.addEventListener("change", () => {
        write(field, field.multiselect ? [...el.selectedOptions].map((o) => o.value) : el.value);
      });
    }
    el.classList.add("e08f-field");
    el.dataset.key = keyOf(field);
    el.dataset.kind = field.kind;
    el.setAttribute("aria-label", field.kind === "radio" ? field.name + "\u00a0: " + field.on_state : field.name);
    // the gesture of step 11 is told on every box and radio button of the page
    el.title = field.kind === "checkbox" || field.kind === "radio"
      ? field.name + " (Ctrl+clic pour décocher)" : field.name;
    el.e08Field = field;
    if (field.readonly) {
      el.disabled = true;
      (el.e08Box || el).classList.add("e08f-readonly");
      el.setAttribute("aria-readonly", "true");
      // A box the PDF cannot show ticked (no appearance): a disabled input swallows the click,
      // so the click reaches its box, which says why it stays empty and the way out. While a
      // tool is in use the layer takes no click (e08f-off): the tool Cocher marks it as any point.
      if (field.no_appearance && el.e08Box) {
        el.e08Box.classList.add("e08f-noap");
        el.e08Box.addEventListener("click", () => Editor.notify("warning", NO_APPEARANCE));
      }
    }
    return el;
  }

  // A signature field (a button that opens the tool Signature on its rectangle)
  // or a push button of the file (inert).
  function otherControl(widget) {
    let el;
    if (widget.kind === "signature") {
      el = document.createElement("button");
      el.type = "button";
      el.className = "e08f-other e08f-sig";
      el.textContent = "Signer ici";
      el.setAttribute("aria-label", "Signer\u00a0: " + widget.name);
      el.title = "Poser une signature dans ce champ";
      el.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (el.classList.contains("e08f-signed")) return;
        const s = window.EditorSignature;
        if (s) s.open({ page: widget.page, rect: widget.rect.slice() });
      });
    } else {
      el = document.createElement("span");
      el.className = "e08f-other e08f-button";
      el.textContent = widget.caption || widget.name;
      el.setAttribute("role", "button");
      el.setAttribute("aria-disabled", "true");
      el.setAttribute("aria-label", "Bouton du PDF sans effet\u00a0: " + (widget.caption || widget.name));
      el.title = "Bouton du PDF\u00a0: sans effet dans l'éditeur";
      // inert: the click and the press end here, nothing runs
      for (const type of ["click", "mousedown", "pointerdown", "dblclick"]) {
        el.addEventListener(type, (e) => { e.preventDefault(); e.stopPropagation(); });
      }
    }
    el.dataset.key = keyOf(widget);
    el.dataset.kind = widget.kind;
    el.e08Field = widget;
    return el;
  }

  // Rule (55, 50/B10): the input of a check box or radio button keeps 8 px at least (step 08),
  // which overflows its box at 50 % and below, but it never reaches the centre of another control
  // of the layer: its edge stays 1.5 px short of the nearest other centre (distance taken as the
  // larger of the horizontal and vertical ones), as a click and the hit test of the page round to
  // whole pixels (an edge 0.5 px away still took the click). So the centre of every box reaches
  // its own input at every zoom, whatever the order of the layer or the z-index of a required box;
  // a box without a close neighbour keeps its 8 px.
  const INPUT_MIN = 8;
  function fitInputs() {
    const all = [...layer.children].filter((c) => c.style.left).map((c) => ({ c,
      x: parseFloat(c.style.left) + parseFloat(c.style.width) / 2,
      y: parseFloat(c.style.top) + parseFloat(c.style.height) / 2 }));
    all.sort((a, b) => a.x - b.x);
    all.forEach((a, i) => {
      if (!a.c.classList.contains("e08f-box")) return;
      // only a centre closer than INPUT_MIN / 2 + 1.5 on both axes lowers the least size
      let near = INPUT_MIN / 2 + 1.5;
      for (const step of [-1, 1]) {
        for (let j = i + step; j >= 0 && j < all.length && Math.abs(all[j].x - a.x) < near; j += step) {
          near = Math.min(near, Math.max(Math.abs(all[j].x - a.x), Math.abs(all[j].y - a.y)));
        }
      }
      const least = Math.max(0, 2 * near - 3) + "px";
      const input = a.c.querySelector("input");
      input.style.minWidth = least;
      input.style.minHeight = least;
    });
  }

  function placeOther(el) {
    const widget = el.e08Field;
    const [left, top, width, height] = displayRect(widget.page, widget.rect);
    el.style.left = left + "px";
    el.style.top = top + "px";
    el.style.width = width + "px";
    el.style.height = height + "px";
    el.style.fontSize = Math.max(6, Math.min(height * 0.6, 12 * Editor.state.zoom)) + "px";
    if (widget.kind === "signature") showSigned(el, !!widget.signed);
  }

  // A signature field that holds a signature no longer invites to sign: no caption, no
  // background over the signature, no click (08/B07). The engine says which field is signed
  // (a value /V, or a signature posed in it), read again at each revision, so that an undo,
  // a redo or a file opened already signed say it too.
  function showSigned(el, signed) {
    if (el.classList.contains("e08f-signed") === signed) return;
    const name = el.e08Field.name;
    el.classList.toggle("e08f-signed", signed);
    el.textContent = signed ? "" : "Signer ici";
    el.setAttribute("aria-label", (signed ? "Champ signé\u00a0: " : "Signer\u00a0: ") + name);
    el.title = signed ? "Ce champ porte déjà une signature" : "Poser une signature dans ce champ";
    el.setAttribute("aria-disabled", signed ? "true" : "false");
  }

  // Values of the document put in the controls already drawn (same document,
  // same page, same fields): the focused control keeps its pending text.
  function update(fields) {
    for (const field of fields) {
      const el = layer.querySelector('[data-key="' + keyOf(field) + '"]');
      if (!el) continue;
      el.e08Field = field;
      if (field.kind === "checkbox" || field.kind === "radio") {
        el.checked = field.value;
      } else if (field.kind === "text" || (field.kind === "combobox" && field.editable)) {
        el.e08Written = field.value;
        if (!el.pending) el.value = shownText(field, field.value);
      } else {
        const values = field.multiselect ? field.values : [field.value];
        for (const o of el.options) o.selected = values.includes(o.value);
      }
    }
  }

  function pageFields() {
    const state = Editor.state;
    if (!data || !state.doc) return [];
    const pages = new Set(pagesInSight());
    return data.fields.filter((f) => pages.has(f.page)).sort((a, b) => a.page - b.page || a.tab - b.tab);
  }

  function pageOthers() {
    const state = Editor.state;
    if (!data || !state.doc) return [];
    const pages = new Set(pagesInSight());
    return (data.others || []).filter((w) => pages.has(w.page));
  }

  function draw() {
    const state = Editor.state;
    const fields = pageFields();
    const others = pageOthers();
    // a field whose make changed in « Préparer » (read only, lines, options...) is built again:
    // its value alone is updated in place (step 29)
    const make = (f) => keyOf(f) + JSON.stringify([f.name, f.kind, f.readonly, f.multiline, f.maxlen,
      f.options, f.editable, f.multiselect, f.on_state, f.no_appearance]);
    const keys = fields.map(make).join(",") + "|" + others.map(keyOf).join(",");
    const now = { token: data && data.doc_token, keys };
    if (shown && shown.token === now.token && shown.keys === now.keys) {
      // Values read before the last write, of this layer or of the document
      // (panel, undo), would undo it on the page: B13 of step 09, a redraw on
      // the image load showed a checked box unchecked. The read under way redraws.
      if (!inflight && dataSeq === writeSeq && dataRevision === state.doc.revision) update(fields);
    } else {
      const active = layer.contains(document.activeElement) ? document.activeElement : null;
      // the control with the caret is drawn again when its field is still among those shown
      const same = shown && active && shown.token === now.token
        && fields.concat(others).some((f) => keyOf(f) === active.dataset.key);
      const pending = same && active.pending ? active.value : null;
      if (active && active.pending && !same && active.commit) active.commit();
      layer.replaceChildren();
      for (const field of fields) {
        const el = control(field);
        layer.appendChild(el.e08Box || el);
        if (el.e08List) layer.appendChild(el.e08List);
      }
      for (const widget of others) layer.appendChild(otherControl(widget));
      shown = now;
      if (same) {
        const next = layer.querySelector('[data-key="' + active.dataset.key + '"]');
        if (next && !next.disabled) {
          if (pending !== null) { next.value = pending; next.pending = true; }
          next.focus({ preventScroll: true });
        }
      }
    }
    for (const el of layer.querySelectorAll(".e08f-field")) place(el, el.e08Field);
    // a control kept from the reading before takes the widget of this one (its « signed »)
    const current = new Map(others.map((w) => [keyOf(w), w]));
    for (const el of layer.querySelectorAll(".e08f-other")) {
      el.e08Field = current.get(el.dataset.key) || el.e08Field;
      placeOther(el);
    }
    fitInputs();
    layer.hidden = !state.doc;
    sight = state.doc ? pagesInSight().join(",") : "";
  }

  // The pages in sight change with the scroll: their fields are drawn when the set changes, once
  // per frame at most.
  let sight = "";
  let sightFrame = 0;
  viewer.addEventListener("scroll", () => {
    if (sightFrame || !data || !Editor.state.doc) return;
    sightFrame = requestAnimationFrame(() => {
      sightFrame = 0;
      if (data && Editor.state.doc && pagesInSight().join(",") !== sight) draw();
    });
  }, { passive: true });

  // A control of a page that is not the current one takes the caret (a click, Tab): its page
  // becomes the current page, where it is. Nothing moves and the controls are kept (same fields).
  layer.addEventListener("focusin", (e) => {
    const field = e.target && e.target.e08Field;
    const state = Editor.state;
    if (!field || !state.doc || field.page === state.page || !Editor.showAt) return;
    Editor.showAt(field.page, viewer.scrollTop, null);
  });

  async function load(force) {
    const doc = Editor.state.doc;
    if (!doc) {
      data = null;
      loadedRevision = null;
      shown = null;
      required = { token: null, keys: new Set() };
      layer.replaceChildren();
      repaint();
      return;
    }
    if (force || doc.revision !== loadedRevision) {
      loadedRevision = doc.revision;
      const revision = doc.revision;
      const ticket = ++request;
      const seq = writeSeq;
      let reply;
      try {
        // step 39: the read of the revision is shared with the list of the panel (overlay.js)
        reply = await (window.EditorFormFields ? window.EditorFormFields.read()
          : Editor.api("/api/overlay/fields", { quiet: true }));
      } catch (e) {
        loadedRevision = null;
        return;
      }
      if (ticket !== request) return;
      // Read before a value clicked since: it would undo the click on the page;
      // the write of that value loads the fields again when it ends.
      if (seq !== writeSeq && data && data.doc_token === reply.doc_token) return;
      data = reply;
      dataSeq = seq;
      dataRevision = revision;
      loadRequired(reply);
    }
    if (Editor.state.doc) draw();
  }

  Editor.on("change", () => { load(false); });
  window.addEventListener("resize", () => { if (data && Editor.state.doc) draw(); });
  // The image takes its new size at once on a zoom, its bitmap later: placed again once loaded.
  img.addEventListener("load", () => { if (data && Editor.state.doc) draw(); });

  // ---- other tools ----------------------------------------------------------------

  const BUSY = '.toolbar [aria-pressed="true"], .e03-block, .e08-sig-menu, .e08c-mark, .e07-zone';
  const frame = $("app-frame");
  function syncOff() {
    const off = !!document.querySelector(BUSY);
    if (off !== layer.classList.contains("e08f-off")) layer.classList.toggle("e08f-off", off);
    // step 29: « Préparer » hides the controls of « Remplir »; a control being typed into is
    // written first (its blur would come too late, once hidden)
    const prep = frame.dataset.formulaire === "preparer";
    if (prep !== layer.classList.contains("e08f-prep")) {
      const active = layer.contains(document.activeElement) ? document.activeElement : null;
      if (prep && active && active.commit) active.commit();
      layer.classList.toggle("e08f-prep", prep);
    }
  }
  new MutationObserver(syncOff).observe(document.body,
    { subtree: true, childList: true, attributes: true, attributeFilter: ["aria-pressed", "data-formulaire"] });
  syncOff();

  // ---- keyboard -------------------------------------------------------------------

  // Ctrl+Z and Ctrl+Y on a box, a radio button or a list undo and redo the
  // document (core.js leaves them to any input control); in a text field they
  // stay the undo of the typing.
  layer.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    const key = e.key.toLowerCase();
    if (key !== "z" && key !== "y") return;
    const t = e.target;
    const textual = t.tagName === "TEXTAREA" || (t.tagName === "INPUT" && t.type === "text");
    if (textual) return;
    e.preventDefault();
    const redo = key === "y" || e.shiftKey;
    const button = $(redo ? "btn-redo" : "btn-undo");
    if (button && !button.disabled) button.click();
  });

  // ---- step 46: the field aimed at, shown on both sides ------------------------------
  //
  // The field that has the caret, on the page or in the list of the panel « Formulaire »
  // (built by overlay.js, the same key page:xref on each control), is shown on both sides
  // while the panel shows « Remplir » and the layer takes clicks: on the page an amber
  // outline, an amber wash and a tag with its name above it; in the panel its row takes a
  // bar, a tint and its name in amber. The twin of a field under the pointer takes a dashed
  // outline. A read only field takes no caret: a click on it makes it the field aimed at. An
  // undo, a redo or a turn of the page rebuilds both sides without giving the caret back (a
  // new doc_token): the field whose control went with the rebuild stays the field aimed at,
  // as long as the same document holds a field of that key and that name.
  // Nothing is written and nothing is asked of the server: classes and the tag only, put
  // again from the state of the page after every rebuild of either side.
  const tag = document.createElement("div");
  tag.className = "e46-tag";
  tag.setAttribute("aria-hidden", "true");
  tag.hidden = true;
  viewer.appendChild(tag);
  let pinned = null;     // {key, name, open}: a read only field clicked, or a field rebuilt away
  let lost = null;       // {key, name, el}: the control that lost the caret last
  let hovered = null;    // the element under the pointer
  let jumped = null;     // the field whose page was made the current page, once per field aimed at
  let shownKey = null;   // the field shown at the last paint, to scroll once per change
  let shownTurn = null;  // the rotation of its page then: a rotation brings it into view again (46/B09)
  let byKeyboard = false; // the last gesture was a key (Tab, Shift+Tab, arrows), not the pointer
  let painting = false;

  const panelBox = () => document.querySelector(".e03-form");

  // The field of an element: {side, key, el} for a control of the page (or its box) or of
  // the panel (or its row), else null.
  function fieldAt(node) {
    if (!node || !node.closest) return null;
    const onPage = node.closest("#form-layer [data-key], #form-layer .e08f-box");
    if (onPage) {
      const el = onPage.dataset.key ? onPage : onPage.querySelector("[data-key]");
      return el ? { side: "page", key: el.dataset.key, el } : null;
    }
    const inPanel = node.closest(".e03-form [data-key], .e03-form .fr");
    if (inPanel) {
      const el = inPanel.dataset.key ? inPanel : inPanel.querySelector("[data-key]");
      return el ? { side: "panel", key: el.dataset.key, el } : null;
    }
    return null;
  }

  // The keys shown with `key`: every button of a radio group, every widget of a field.
  function fieldOf(key) {
    if (!data) return null;
    return data.fields.find((f) => keyOf(f) === key) || (data.others || []).find((w) => keyOf(w) === key) || null;
  }
  function groupOf(key) {
    const field = fieldOf(key);
    if (!field) return new Set([key]);
    const all = data.fields.concat(data.others || []);
    return new Set(all.filter((f) => f.name === field.name && f.kind === field.kind
      && (f.kind !== "radio" || f.page === field.page)).map(keyOf));
  }

  function mark(el, name, on) {
    if (el.classList.contains(name) !== on) el.classList.toggle(name, on);
  }

  function setStyle(el, prop, value) {
    if (el.style[prop] !== value) el.style[prop] = value;
  }

  function placeTag(target, name) {
    if (tag.textContent !== name) tag.textContent = name;
    if (tag.hidden) tag.hidden = false;
    const at = target.querySelector ? (target.e08Field || (target.querySelector("[data-key]") || {}).e08Field) : null;
    const box = at ? boxOf(at.page) : img;
    const pl = box.offsetLeft, pt = box.offsetTop, pw = box.offsetWidth, ph = box.offsetHeight;
    setStyle(tag, "maxWidth", Math.min(240, pw) + "px");
    const x0 = layer.offsetLeft + target.offsetLeft, y0 = layer.offsetTop + target.offsetTop;
    const w = tag.offsetWidth, h = tag.offsetHeight;
    // above the field, below it when the field touches the top of the page, always on the page;
    // never over another field of the page (65/B08, 65/B32, 46/B06): what is typed in a field
    // close by stays in sight. Above, below, then right and left of the field, the first place
    // free of other fields; none free, the tag is not shown (the outline, the wash and the row of
    // the panel still name the field)
    const xIn = (v) => Math.max(pl, Math.min(v, pl + pw - w));
    const x = xIn(x0);
    const own = target.getBoundingClientRect();
    const others = [];
    for (const c of layer.querySelectorAll("[data-key]")) {
      const el = c.closest(".e08f-box") || c;
      if (el === target || target.contains(el) || el.contains(target)) continue;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height) continue;
      others.push([r.left - own.left + x0, r.top - own.top + y0, r.right - own.left + x0, r.bottom - own.top + y0]);
    }
    const covered = (left, top) => others.reduce((n, r) => {
      const dx = Math.min(r[2], left + w) - Math.max(r[0], left), dy = Math.min(r[3], top + h) - Math.max(r[1], top);
      return dx > 0.5 && dy > 0.5 ? n + dx * dy : n;
    }, 0);
    const above = y0 - h, below = Math.min(y0 + target.offsetHeight, pt + ph - h);
    const places = [[x, above], [x, below], [x0 + target.offsetWidth, y0], [x0 - w, y0]].filter(([l, t]) =>
      l >= pl && l + w <= pl + pw && t >= pt && t + h <= pt + ph);
    const [lx, ty] = places.find(([l, t]) => !covered(l, t)) || [x, Math.max(pt, above < pt ? below : above)];
    setStyle(tag, "visibility", covered(lx, ty) ? "hidden" : "");
    setStyle(tag, "left", lx + "px");
    setStyle(tag, "top", ty + "px");
  }

  function paint() {
    painting = false;
    markRequired();
    const box = panelBox();
    const doc = Editor.state.doc;
    const on = !!(doc && data && box && box.getClientRects().length && frame.dataset.formulaire !== "preparer"
      && !layer.hidden && !layer.classList.contains("e08f-off") && !layer.classList.contains("e08f-prep"));
    const focused = on ? fieldAt(document.activeElement) : null;
    // the control with the caret was taken away by a rebuild (it is no longer in the page)
    if (!focused && lost && !lost.el.isConnected && data) pinned = { key: lost.key, name: lost.name, open: data.open_id };
    lost = null;
    if (!on || (pinned && (pinned.open !== data.open_id || !fieldOf(pinned.key)
      || fieldOf(pinned.key).name !== pinned.name))) pinned = null;
    let active = focused ? focused.key : pinned && pinned.key;
    const keys = active ? groupOf(active) : new Set();
    const over = on ? fieldAt(hovered) : null;
    const overKeys = over && !keys.has(over.key) ? groupOf(over.key) : new Set();

    let target = null;
    for (const el of layer.querySelectorAll("[data-key]")) {
      const k = el.dataset.key;
      const shown = el.e08Box || el;
      mark(shown, "e46-on", keys.has(k));
      mark(shown, "e46-hover", !!over && over.side === "panel" && overKeys.has(k));
      if (keys.has(k) && (!target || k === active)) target = shown;
    }
    let row = null;
    const rows = new Map();
    for (const el of box ? box.querySelectorAll("[data-key]") : []) {
      const k = el.dataset.key;
      mark(el, "e46-on", keys.has(k));
      const r = el.closest(".fr");
      if (!r) continue;
      const state = rows.get(r) || { on: false, hover: false };
      state.on = state.on || keys.has(k);
      state.hover = state.hover || (!!over && over.side === "page" && overKeys.has(k));
      rows.set(r, state);
      if (keys.has(k) && (!row || k === active)) row = r;
    }
    for (const [r, state] of rows) {
      mark(r, "e46-row", state.on);
      mark(r, "e46-hover", state.hover && !state.on);
    }
    if (pinned && !target && !row) { pinned = null; active = null; }  // the field is gone

    const field = active && fieldOf(active);
    // The layer carries the fields of the current page only. A field aimed at in the panel that
    // lies on another page (the page on the right of two side by side never becomes the current
    // one by scrolling) makes its page the current page, where it is: the layer is drawn again
    // with its control, and the paint that follows marks it and brings it into view.
    if (active !== jumped) jumped = null;
    const side = focused ? focused.side : pinned && pinned.side;
    if (field && !target && side === "panel" && jumped !== active && Number.isInteger(field.page)
        && field.page !== Editor.state.page && field.page < doc.page_count) {
      jumped = active;
      Editor.showAt(field.page, document.getElementById("viewer").scrollTop, null);
      repaint();
      return;
    }
    if (target && field) placeTag(target, field.name);
    else if (!tag.hidden) tag.hidden = true;
    // Once, when the field becomes the field aimed at, the other side scrolls to it. A scroll never
    // moves what the human aims at with the pointer: the side where the field was aimed (clicked) is
    // already in sight and stays still, else the release of the click lands beside the control. That
    // side is brought into view only when the caret came to it by the keyboard (Tab, Shift+Tab), so
    // a field reached by Tab does not stay under a sticky head or the zoom bar.
    const turn = field && doc.pages[field.page] ? doc.pages[field.page].rotation : null;
    if (active && active === shownKey && target && dataRevision === doc.revision && turn !== shownTurn) {
      shownTurn = turn;
      reveal(target);   // the field aimed at stays so through a rotation, and the page follows it
    }
    if (active !== shownKey) {
      shownKey = active;
      shownTurn = turn;
      if (active) {
        const from = focused ? focused.side : pinned && pinned.side;
        const still = (side) => side === from && !byKeyboard;
        if (row && !still("panel")) reveal(row);
        if (target && !still("page")) reveal(target);
      }
    }
  }

  // Bring `el` into the part of its scroller that is really seen: the scroller less what lies over
  // it, measured now. Over it: its sticky descendants (the head .ph of the panel, the head .frm-h of
  // each page of the list, each held at its `top`) and the floating bars set over it by its parent
  // (#zoom-pill, #tool-pill, #toast-slot over #viewer), when they cross the width of `el`. Only
  // this scroll changes: no scroll-padding is set, so Tab and the search keep their own scrolling.
  const REVEAL_GAP = 8;
  const scrollerOf = (el) => {
    for (let p = el.parentElement; p; p = p.parentElement) {
      if (p.scrollHeight > p.clientHeight && /auto|scroll/.test(getComputedStyle(p).overflowY)) return p;
    }
    return null;
  };
  function reveal(el) {
    el.scrollIntoView({ block: "nearest", inline: "nearest" });
    const sc = scrollerOf(el);
    if (!sc) return;
    const box = sc.getBoundingClientRect();
    const top = box.top + sc.clientTop;
    const bottom = top + sc.clientHeight;
    const r = el.getBoundingClientRect();
    let over = 0;
    let under = 0;
    for (const s of sc.querySelectorAll("*")) {
      if (s.contains(el) || getComputedStyle(s).position !== "sticky" || !s.offsetHeight) continue;
      over = Math.max(over, (parseFloat(getComputedStyle(s).top) || 0) + s.offsetHeight);
    }
    for (const f of sc.parentElement ? sc.parentElement.children : []) {
      if (f === sc || f.contains(el) || f.hidden || !/absolute|fixed/.test(getComputedStyle(f).position)) continue;
      const fr = f.getBoundingClientRect();
      if (!fr.height || fr.right <= r.left || fr.left >= r.right || fr.bottom <= top || fr.top >= bottom) continue;
      if (fr.top + fr.bottom < top + bottom) over = Math.max(over, fr.bottom - top);
      else under = Math.max(under, bottom - fr.top);
    }
    const seenTop = top + over + (over ? REVEAL_GAP : 0);
    const seenBottom = bottom - under - (under ? REVEAL_GAP : 0);
    if (r.top < seenTop) sc.scrollTop -= seenTop - r.top;
    else if (r.bottom > seenBottom) sc.scrollTop += Math.min(r.bottom - seenBottom, r.top - seenTop);
  }

  function repaint() {
    if (painting) return;
    painting = true;
    queueMicrotask(paint);
  }

  const nameOf = (key) => { const field = fieldOf(key); return field ? field.name : null; };
  document.addEventListener("focusin", (e) => {
    pinned = null;
    lost = null;
    const at = fieldAt(e.target);
    if (at) lastAimed = at.key;
    repaint();
  });
  document.addEventListener("focusout", (e) => {
    const at = fieldAt(e.target);
    lost = at && at.el === e.target ? { key: at.key, name: nameOf(at.key), el: at.el } : null;
    repaint();
  });
  document.addEventListener("keydown", () => { byKeyboard = true; }, true);
  document.addEventListener("pointerdown", (e) => {
    byKeyboard = false;
    const at = fieldAt(e.target);
    pinned = at && at.el.disabled && data
      ? { key: at.key, name: nameOf(at.key), open: data.open_id, side: at.side } : null;
    repaint();
  }, true);
  document.addEventListener("mouseover", (e) => { hovered = e.target; repaint(); });
  document.addEventListener("mouseout", (e) => { if (!e.relatedTarget) { hovered = null; repaint(); } });
  // a rebuild of the page or of the panel, a move of a control (zoom), a change of task, of
  // tool or of « Remplir » / « Préparer »: shown again from the state of the page
  new MutationObserver((records) => {
    if (records.some((r) => r.target !== tag)) repaint();
  }).observe(document.body, { subtree: true, childList: true, attributes: true,
    attributeFilter: ["hidden", "class", "style", "disabled", "aria-pressed", "data-formulaire", "data-volet"] });

  // ---- step 50: the required fields still empty ---------------------------------------------

  // GET /api/formprep/required, asked once per revision (by the layer and by the reminder)
  let requiredRead = null;  // {revision, reply}
  function readRequired() {
    const doc = Editor.state.doc;
    const revision = doc ? doc.revision : null;
    if (!requiredRead || requiredRead.revision !== revision) {
      const entry = { revision, reply: Editor.api("/api/formprep/required", { quiet: true }) };
      entry.reply.catch(() => { if (requiredRead === entry) requiredRead = null; });
      requiredRead = entry;
    }
    return requiredRead.reply;
  }

  // a document without any field asks nothing more
  async function loadRequired(reply) {
    if (!reply || !reply.fields || !reply.fields.length) {
      required = { token: reply ? reply.doc_token : null, keys: new Set() };
      repaint();
      return;
    }
    let r;
    try {
      r = await readRequired();
    } catch (e) {
      return;
    }
    if (data !== reply) return;  // a newer read came meanwhile: its own call follows
    required = { token: r.doc_token, keys: new Set(r.keys) };
    repaint();
  }

  // The fields in the order of the pages, then of tabulation (the order of the list of the panel).
  let ordered = { of: null, list: [] };
  function inOrder(fields) {
    if (ordered.of !== fields) {
      ordered = { of: fields, list: fields.map((f, i) => [f, i])
        .sort((a, b) => a[0].page - b[0].page || (a[0].tab ?? a[1]) - (b[0].tab ?? b[1]) || a[1] - b[1])
        .map(([f]) => f) };
    }
    return ordered.list;
  }

  // The control being typed into or clicked counts with what it shows: the mark leaves during the
  // typing, before the value is written.
  function liveControl(key) {
    const el = document.activeElement;
    if (!el || el.dataset === undefined || el.dataset.key !== key) return null;
    return layer.contains(el) || (panelBox() && panelBox().contains(el)) ? el : null;
  }

  function filled(field) {
    const el = liveControl(keyOf(field));
    if (field.kind === "checkbox" || field.kind === "radio") return el ? el.checked : !!field.value;
    if (el && el.tagName === "SELECT") return [...el.selectedOptions].some((o) => o.value !== "");
    if (el) return el.value.trim() !== "";
    if (field.kind === "listbox") return (field.values || []).length > 0 || !!field.value;
    return String(field.value ?? "").trim() !== "";
  }

  // The required fields still empty, one group per field (every widget of a name: the buttons of
  // a radio group), in the order of the pages. A read only widget never counts.
  function emptyGroups(fields, keys) {
    const groups = new Map();
    for (const f of inOrder(fields)) {
      if (!keys.has(keyOf(f)) || f.readonly) continue;
      const id = f.kind + "\u0000" + f.name;
      let g = groups.get(id);
      if (!g) groups.set(id, g = { name: f.name, keys: [], filled: false });
      g.keys.push(keyOf(f));
      if (!g.filled && filled(f)) g.filled = true;
    }
    const all = [...groups.values()];
    return { total: all.length, empty: all.filter((g) => !g.filled) };
  }

  function currentGroups() {
    if (!Editor.state.doc || !data || required.token !== data.doc_token || !required.keys.size) {
      return { total: 0, empty: [] };
    }
    return emptyGroups(data.fields, required.keys);
  }

  const note = document.createElement("span");
  note.id = "e50-req-note";
  note.hidden = true;
  note.textContent = "Champ obligatoire, encore vide.";
  document.body.appendChild(note);

  function describe(el, on) {
    const has = el.getAttribute("aria-describedby") === note.id;
    if (on && !has) el.setAttribute("aria-describedby", note.id);
    else if (!on && has) el.removeAttribute("aria-describedby");
  }

  // the part above the panel: how many remain, and the way to the next one
  const summary = document.createElement("div");
  summary.className = "e50-sum";
  summary.setAttribute("role", "region");
  summary.setAttribute("aria-label", "Champs obligatoires");
  summary.hidden = true;
  const count = document.createElement("p");
  count.setAttribute("aria-live", "polite");
  const nextButton = document.createElement("button");
  nextButton.type = "button";
  nextButton.className = "btn sm";
  nextButton.textContent = "Champ obligatoire suivant";
  nextButton.title = "Aller au prochain champ obligatoire encore vide, sur toutes les pages";
  summary.append(count, nextButton);
  Editor.panelLead("formulaire").appendChild(summary);

  let lastAimed = null;  // key of the last field that had the caret, on the page or in the panel

  function markRequired() {
    const { total, empty } = currentGroups();
    const keys = new Set(empty.flatMap((g) => g.keys));
    for (const el of layer.querySelectorAll(".e08f-field[data-key]")) {
      const on = keys.has(el.dataset.key);
      mark(el.e08Box || el, "e50-req", on);
      describe(el, on);
    }
    const box = panelBox();
    const rows = new Map();
    for (const el of box ? box.querySelectorAll("[data-key]") : []) {
      const on = keys.has(el.dataset.key);
      describe(el, on);
      const r = el.closest(".fr");
      if (r) rows.set(r, rows.get(r) || on);
    }
    for (const [r, on] of rows) mark(r, "e50-req", on);
    const hide = !total || frame.dataset.formulaire === "preparer";
    if (summary.hidden !== hide) summary.hidden = hide;
    if (hide) return;
    const text = !empty.length ? "Tous les champs obligatoires sont remplis."
      : empty.length === 1 ? "1 champ obligatoire à remplir"
      : empty.length + " champs obligatoires à remplir";
    if (count.textContent !== text) count.textContent = text;
    mark(summary, "e50-done", !empty.length);
    if (nextButton.hidden !== !empty.length) nextButton.hidden = !empty.length;
  }

  // The caret goes to the control of the group in the list of the panel: the field aimed at of
  // step 46 then brings its page into view and shows it on the page, as a click on its row does.
  function goTo(group) {
    const box = panelBox();
    if (!box) return false;
    for (const key of group.keys) {
      const el = box.querySelector('[data-key="' + key + '"]');
      if (el && !el.disabled) {
        el.focus();
        return true;
      }
    }
    return false;
  }

  function nextGroup(empty) {
    if (!empty.length) return null;
    const order = inOrder(data.fields).map(keyOf);
    const at = lastAimed ? order.indexOf(lastAimed) : -1;
    const mine = (g) => g.keys.includes(lastAimed);
    return empty.find((g) => !mine(g) && order.indexOf(g.keys[0]) > at) || empty.find((g) => !mine(g)) || empty[0];
  }

  nextButton.addEventListener("click", () => {
    const group = nextGroup(currentGroups().empty);
    if (group) goTo(group);
  });

  // the typing and the clicks change what is empty: the mark and the count follow at once
  document.addEventListener("input", repaint, true);
  document.addEventListener("change", repaint, true);

  // ---- the reminder at a save -----------------------------------------------------------------

  const reminder = document.createElement("dialog");
  reminder.id = "e50-reminder";
  reminder.className = "dlg";
  reminder.setAttribute("aria-labelledby", "e50-reminder-title");
  reminder.setAttribute("aria-describedby", "e50-reminder-text");
  reminder.innerHTML = '<div class="dlg-h"><h2 id="e50-reminder-title">Champs obligatoires vides</h2></div>'
    + '<div class="dlg-c"><p id="e50-reminder-text"></p></div>'
    + '<div class="actions dlg-f"><span class="grow"></span>'
    + '<button type="button" class="btn lg primary" value="first">Voir le premier</button>'
    + '<button type="button" class="btn lg" value="save">Enregistrer quand même</button></div>';
  document.body.appendChild(reminder);
  let answer = "cancel";
  for (const b of reminder.querySelectorAll("button")) {
    b.addEventListener("click", () => { answer = b.value; reminder.close(); });
  }

  function ask(n) {
    // found by its tag: an id selector of this name reads as a colour to the guard of step 09
    reminder.querySelector(".dlg-c p").textContent = n === 1
      ? "1 champ obligatoire est encore vide. Remplissez-le maintenant, ou enregistrez quand même."
      : n + " champs obligatoires sont encore vides. Vous pouvez les remplir maintenant, ou enregistrer quand même.";
    answer = "cancel";  // Échap closes the box: the save does not leave
    return new Promise((resolve) => {
      reminder.addEventListener("close", () => resolve(answer), { once: true });
      reminder.showModal();
    });
  }

  // The required fields empty in the document as the engine holds it now: the save comes after
  // the writes of the text being typed (overlay.js holds it until they end), so the read of the
  // revision of that save holds them; the control that still has the caret counts as it shows.
  async function emptyNow() {
    const reply = await (window.EditorFormFields ? window.EditorFormFields.read()
      : Editor.api("/api/overlay/fields", { quiet: true }));
    if (!reply || !reply.fields || !reply.fields.length) return [];
    const r = await readRequired();
    return emptyGroups(reply.fields, new Set(r.keys)).empty;
  }

  async function showFirst(group) {
    if (Editor.openTask) Editor.openTask("formulaire");
    if (frame.dataset.formulaire === "preparer") {
      const fill = [...Editor.panelLead("formulaire").querySelectorAll("button")].find((b) => b.textContent === "Remplir");
      if (fill) fill.click();
    }
    for (let tries = 0; tries < 40; tries++) {
      if (goTo(group)) return;
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
  }

  // One question per save: the body of a save is the same object when core.js sends it again
  // (a file that exists, a signature), so the answer « Enregistrer quand même » holds for it.
  const answered = new WeakSet();
  Editor.watchCalls({ before: async (path, opts) => {
    if (path !== "/api/document/save" || !Editor.state.doc) return true;
    // step 58: « Rappeler les champs obligatoires vides à l'enregistrement » unticked in « Options »
    if (Editor.reglage && Editor.reglage("rappel_obligatoires") === false) return true;
    const body = opts && typeof opts.json === "object" && opts.json ? opts.json : null;
    if (body && answered.has(body)) return true;
    // the revision saved is read already and holds no field: nothing to ask, no call made
    if (data && dataRevision === Editor.state.doc.revision && !data.fields.length) return true;
    let empty;
    try {
      empty = await emptyNow();
    } catch (e) {
      return true;  // the reminder never stops a save by itself
    }
    if (!empty.length) return true;
    const choice = await ask(empty.length);
    if (choice === "save") {
      if (body) answered.add(body);
      return true;
    }
    if (choice === "first") showFirst(empty[0]);
    return false;
  } });

  // overlay.js loads after this script: its write queue is joined once all are loaded.
  Editor.ready.then(() => { if (window.EditorFormWrites) window.EditorFormWrites.watch(layer); });
})();
