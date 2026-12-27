/*
 * richtext.js: step 07, edit the text of a page as in a word processor.
 *
 * Tools "Modifier le paragraphe" and "Modifier la ligne" (group "texte"). While
 * one is on, the blocks of the page (POST /api/richtext/analyze) are framed on
 * hover with their kind; a click opens an editable zone over the block, filled
 * with its text and its formatting, and the shared bar (window.RichTextBar):
 * Police, Taille, Gras, Italique, Souligné, Couleur, the four alignments,
 * Interligne, Valider, Annuler. Maj+clic adds the next block of the column (or
 * the next line of the block in line mode). Valider (or Ctrl+Entrée) sends the
 * passages read from the zone to POST /api/richtext/write; Échap or Annuler
 * close it without any call.
 *
 * window.RichTextBar is also used by the "Texte" tool of overlay.js (step 03),
 * which sends a text with bold, italic, underline, an alignment or a line height
 * to POST /api/richtext/insert. Every richtext_ error code has its French message
 * here, through a wrapper of Editor.api as ocr.js does.
 * Step 35: a click on a scanned page (window.EditorScanEdit) proposes « Rendre le texte
 * modifiable » or « Corriger le scan » instead of refusing; converted, the click is made
 * again and the zone opens at the same place.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const MESSAGES = {
    richtext_bad_request: "Cette modification n'a pas abouti. Réessayez.",
    richtext_stale: "Le document a changé depuis le choix du bloc\u00a0: choisissez-le de nouveau.",
    richtext_scan_block: "Ce texte est celui d'une page scannée\u00a0: utilisez « Corriger le scan ».",
    richtext_left_in_image: "Un mot de ce texte est resté dans l'image sous une autre encre ou collé à un autre mot (un tampon, une rature)\u00a0: ce texte ne peut pas être réécrit d'un bloc. Corrigez ses autres mots un par un avec « Corriger le texte ».",
    richtext_pending_redaction: "Un caviardage est en attente sur cette page\u00a0: appliquez-le ou annulez-le avant de modifier le texte.",
    richtext_unreadable: "Ce bloc ne peut pas être modifié\u00a0: son texte est illisible.",
    richtext_direction: "Ce texte est écrit en biais\u00a0: il ne peut pas être modifié ici.",
    richtext_too_long: "Le texte ne tient pas dans la place disponible, même réduit de moitié\u00a0: raccourcissez-le.",
    richtext_text_too_long: "Le texte dépasse 5 000 caractères\u00a0: raccourcissez-le.",
    richtext_off_page: "Le texte sortirait de la page\u00a0: placez-le plus haut ou plus à gauche, ou raccourcissez-le.",
    richtext_right_to_left: "Les écritures de droite à gauche (hébreu, arabe) ne sont pas prises en charge\u00a0: retirez ces lettres.",
    richtext_control_char: "Le texte contient un caractère invisible non accepté\u00a0: retirez-le.",
    richtext_empty_text: "Le nouveau texte est vide\u00a0: saisissez du texte avant de valider.",
    richtext_size_out_of_range: "La taille doit être comprise entre 2 et 144 points.",
    richtext_bad_color: "Couleur non reconnue\u00a0: choisissez-en une autre.",
    richtext_bad_highlight: "Couleur de surlignage non reconnue\u00a0: choisissez-en une autre.",
    richtext_unknown_font: "Police inconnue\u00a0: choisissez une police de la liste.",
    richtext_bad_line_height: "L'interligne doit être compris entre 0,5 et 5.",
    richtext_no_block: "Ce bloc n'est plus sur la page\u00a0: choisissez-le de nouveau.",
    richtext_not_same_column: "Les lignes choisies doivent se suivre dans une même colonne.",
    richtext_glyph_missing: "Aucune police installée n'a certains caractères de ce texte\u00a0: retirez-les.",
  };
  const CODES = Object.keys(MESSAGES);
  const ZWSP = String.fromCharCode(0x200b);
  // Invisible characters (07/B19, 07/B25): the writer refuses the categories Cc, Cf, Cs, Co,
  // Cn, Zl and Zp (_REFUSED of app/engine/richtext.py). One rule for the text read from the PDF
  // and for what a paste or a drop brings: a line separator becomes a line break, a tab a
  // space, the marks of direction, zero width, joiners, BOM, soft hyphen and the other control
  // characters are left out. What remains (typed) is named by « Valider ».
  const LINE_SEPARATORS = /\r\n?|[\v\f\u0085\u2028\u2029]/g;
  const LEFT_OUT = /\p{Cf}|(?!\n)\p{Cc}/gu;
  const REFUSED = /(?!\n)[\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Cn}\u2028\u2029]/u;
  function plainText(text) {
    return String(text || "").replace(LINE_SEPARATORS, "\n").replace(/\t/g, " ").replace(LEFT_OUT, "");
  }
  const KINDS = { titre1: "Titre 1", titre2: "Titre 2", paragraphe: "Paragraphe", liste: "Liste" };
  const ALIGNS = [["gauche", "Aligner à gauche", "←"], ["centre", "Centrer", "↔"],
                  ["droite", "Aligner à droite", "→"], ["justifie", "Justifier", "⇔"]];
  // Step 45: the colours « Surligné » offers, light tones under which a black text stays
  // readable; the one chosen in a palette stays that of the next highlights of the session (in
  // this page only, nothing written on disk)
  const HIGHLIGHTS = [["Jaune", "#fff176"], ["Vert", "#c5e1a5"], ["Rose", "#f8bbd0"], ["Bleu", "#b3e5fc"]];
  let highlightColor = HIGHLIGHTS[0][1];
  const bars = new Set();  // the bars made, told when the colour of the session changes

  // Every richtext_ code gets its French message, whoever made the call.
  const api = Editor.api;
  Editor.api = async (path, opts = {}) => {
    if (typeof path === "string" && path.startsWith("/api/richtext/")) {
      try {
        return await api(path, { ...opts, handle: [...(opts.handle || []), ...CODES] });
      } catch (e) {
        if (!opts.quiet && MESSAGES[e.code]) Editor.notify("error", MESSAGES[e.code]);
        throw e;
      }
    }
    return api(path, opts);
  };

  const style = document.createElement("style");
  style.textContent = `
    .e07-layer { position: absolute; pointer-events: none; z-index: 4; }
    /* mock-up src/document.css, .blk.is-hover, .blk.is-edit and .blk-tag, in page units: the mock-up
       scales its paper by the zoom, so every length here is multiplied by --page-zoom (core.js) */
    .e07-frame { position: absolute; border: calc(1px * var(--page-zoom, 1)) dashed var(--doc-accent);
      box-sizing: border-box; pointer-events: none; }
    .e07-frame span { position: absolute; bottom: calc(100% + 1px * var(--page-zoom, 1));
      right: calc(-1px * var(--page-zoom, 1)); background: var(--doc-hover-tag); color: var(--doc-hover-on); }
    .e07-frame span, .e07-tag { font: 600 calc(8.5px * var(--page-zoom, 1))/calc(14px * var(--page-zoom, 1)) "Segoe UI", sans-serif;
      letter-spacing: calc(.2px * var(--page-zoom, 1)); padding: 0 calc(6px * var(--page-zoom, 1));
      border-radius: calc(3px * var(--page-zoom, 1)) calc(3px * var(--page-zoom, 1)) 0 0; white-space: nowrap; }
    .e07-zone { position: absolute; z-index: 6; background: var(--doc-edit-bg);
      outline: calc(1.5px * var(--page-zoom, 1)) solid var(--doc-accent); border-radius: calc(1px * var(--page-zoom, 1));
      white-space: pre-wrap; overflow-wrap: break-word; box-sizing: content-box; cursor: text; }
    .e07-tag { position: absolute; z-index: 7; pointer-events: none; transform: translate(-100%, -100%);
      background: var(--doc-accent); color: var(--doc-accent-on); }
    /* step 45: the groups Style and « Barré et surligné » side by side, the palette under its arrow */
    .e45-row { display: grid; grid-template-columns: 4fr 3fr; gap: 0; }
    .e45-row > .pf { position: relative; min-width: 0; }
    .e45-mark { padding: 0 3px; border-radius: 2px; color: var(--doc-ink); }
    .e45-pop { position: absolute; z-index: 30; right: 6px; top: 100%; display: flex; gap: 4px; padding: 4px;
      border-radius: var(--r); background: var(--chrome); box-shadow: var(--swatch-pop-shadow), inset 0 0 0 1px var(--line); }
    .e45-pop[hidden] { display: none; }
    .e45-pop button { width: 28px; height: 28px; padding: 0; border-radius: 4px; cursor: pointer;
      border: 1px solid var(--line-strong); }
    .e45-pop button[aria-pressed=true] { outline: 2px solid var(--accent); outline-offset: 1px; }
  `;
  document.head.appendChild(style);

  // ---- the shared bar -----------------------------------------------------------

  function cssFamily(name) {
    const n = (name || "").toLowerCase();
    if (n.includes("times") || n === "tiro") return "'Times New Roman', Times, serif";
    if (n.includes("courier") || n === "cour") return "'Courier New', Courier, monospace";
    if (n.includes("arial") || n.includes("helvetica") || n === "helv") return "Arial, Helvetica, sans-serif";
    const family = (name || "").replace(/^[A-Z]{6}\+/, "").replace(/[-,](bold|italic|oblique|regular).*$/i, "")
      .replace(/(PS)?MT$/, "").replace(/'/g, "");
    return "'" + family + "', sans-serif";
  }

  function toggleButton(text, label) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "e07-toggle";
    b.textContent = text;
    b.setAttribute("aria-label", label);
    b.title = label;
    b.setAttribute("aria-pressed", "false");
    // keep the selection of the zone when the button is pressed
    b.addEventListener("mousedown", (e) => e.preventDefault());
    return b;
  }

  function labelled(text, control) {
    const label = document.createElement("label");
    label.className = "e07-l";
    label.append(text, control);
    return label;
  }

  /*
   * RichTextBar.create({fonts: [{id, name}], value, onChange}) builds the controls;
   * returns {controls (to append to a bar), font, size, color, lineHeight, value(),
   * set(partial)}. onChange(prop, value) runs on every change made by the user.
   */
  function create({ fonts, value = {}, onChange = () => {} }) {
    const font = document.createElement("select");
    for (const f of fonts) {
      const option = document.createElement("option");
      option.value = f.id;
      option.textContent = f.name;
      font.appendChild(option);
    }
    const size = document.createElement("input");
    Object.assign(size, { type: "number", min: "2", max: "144", step: "0.5" });
    const color = document.createElement("input");
    color.type = "color";
    const bold = toggleButton("G", "Gras");
    bold.style.fontWeight = "bold";
    const italic = toggleButton("I", "Italique");
    italic.style.fontStyle = "italic";
    italic.style.fontFamily = "Georgia,serif";  // mock-up src/B.html: a serif I, else it reads as a slash
    const underline = toggleButton("S", "Souligné");
    underline.style.textDecoration = "underline";
    // step 45: Barré, Surligné and the arrow of its palette (Ctrl+Maj+X, Ctrl+Maj+H in the text)
    const strike = toggleButton("ab", "Barré");
    strike.title = "Barré (Ctrl+Maj+X)";
    strike.style.textDecoration = "line-through";
    const highlight = toggleButton("", "Surligné");
    highlight.title = "Surligné (Ctrl+Maj+H)";
    const mark = document.createElement("span");
    mark.className = "e45-mark";
    mark.textContent = "ab";
    highlight.appendChild(mark);
    const more = document.createElement("button");
    more.type = "button";
    more.className = "e07-toggle e45-more";
    more.textContent = "▾";
    more.setAttribute("aria-label", "Teinte du surlignage");
    more.title = "Teinte du surlignage";
    more.setAttribute("aria-haspopup", "true");
    more.setAttribute("aria-expanded", "false");
    more.addEventListener("mousedown", (e) => e.preventDefault());  // keep the selection of the zone
    const pop = document.createElement("div");
    pop.className = "e45-pop";
    pop.setAttribute("role", "group");
    pop.setAttribute("aria-label", "Teintes du surlignage");
    pop.hidden = true;
    const swatches = HIGHLIGHTS.map(([name, value]) => {
      const b = document.createElement("button");
      b.type = "button";
      b.dataset.color = value;
      b.style.background = value;
      b.setAttribute("aria-label", name);
      b.title = "Surligner en " + name.toLowerCase();
      b.addEventListener("mousedown", (e) => e.preventDefault());
      pop.appendChild(b);
      return b;
    });
    const aligns = ALIGNS.map(([key, label, glyph]) => {
      const b = toggleButton(glyph, label);
      b.dataset.align = key;
      return b;
    });
    const lineHeight = document.createElement("input");
    Object.assign(lineHeight, { type: "number", min: "0.5", max: "5", step: "0.05", className: "e07-lh" });

    const current = { font: "", size: 12, color: "#000000", bold: false, italic: false, underline: false,
                      strike: false, highlight: null, align: "gauche", lineHeight: 1 };
    function paint() {
      mark.style.background = highlightColor;
      for (const b of swatches) b.setAttribute("aria-pressed", String(b.dataset.color === highlightColor));
    }
    // Where the focus and the selection were when the palette opened (the text being edited, as the
    // arrow keeps it on mousedown). However the palette closes, a focus left inside it (on a swatch
    // about to be hidden) never stays there: Escape gives it to the arrow, every other way gives the
    // focus and the selection back to that origin, as Barré leaves them (the arrow if it is gone).
    // A focus already out of the palette (a click elsewhere put it there) is left alone.
    let origin = null;
    function closePop(toArrow) {
      if (pop.hidden) return;
      const inside = pop.contains(document.activeElement);
      pop.hidden = true;
      more.setAttribute("aria-expanded", "false");
      if (!inside) { origin = null; return; }
      if (toArrow) { origin = null; more.focus(); return; }
      backToOrigin();
    }
    function backToOrigin() {
      const o = origin;
      origin = null;
      if (!o || !o.el.isConnected || !o.el.getClientRects().length) { more.focus(); return; }
      o.el.focus({ preventScroll: true });
      if (o.range) {
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(o.range);
      }
    }
    const bar = { paint, closePop };
    bars.add(bar);
    function set(partial) {
      Object.assign(current, partial);
      if (partial.font !== undefined) {
        if (![...font.options].some((o) => o.value === partial.font) && partial.font) {
          const option = document.createElement("option");
          option.value = partial.font;
          option.textContent = partial.fontName || partial.font.replace(/^page:/, "");
          font.insertBefore(option, font.firstChild);
        }
        font.value = partial.font || (font.options[0] && font.options[0].value) || "";
        current.font = font.value;
      }
      if (partial.size !== undefined) size.value = String(Math.round(partial.size * 10) / 10);
      if (partial.color !== undefined) color.value = partial.color;
      bold.setAttribute("aria-pressed", String(!!current.bold));
      italic.setAttribute("aria-pressed", String(!!current.italic));
      underline.setAttribute("aria-pressed", String(!!current.underline));
      strike.setAttribute("aria-pressed", String(!!current.strike));
      highlight.setAttribute("aria-pressed", String(!!current.highlight));
      for (const b of aligns) b.setAttribute("aria-pressed", String(b.dataset.align === current.align));
      if (partial.lineHeight !== undefined) lineHeight.value = String(Math.round(partial.lineHeight * 100) / 100);
    }
    set({ font: value.font || "", size: value.size || 12, color: value.color || "#000000", bold: !!value.bold,
          italic: !!value.italic, underline: !!value.underline, strike: !!value.strike,
          highlight: value.highlight || null, align: value.align || "gauche", lineHeight: value.lineHeight || 1 });
    paint();

    font.addEventListener("change", () => { current.font = font.value; onChange("font", font.value); });
    size.addEventListener("input", () => { current.size = Number(size.value); onChange("size", current.size); });
    color.addEventListener("input", () => { current.color = color.value; onChange("color", color.value); });
    for (const [b, prop] of [[bold, "bold"], [italic, "italic"], [underline, "underline"], [strike, "strike"]]) {
      b.addEventListener("click", () => {
        current[prop] = !current[prop];
        b.setAttribute("aria-pressed", String(current[prop]));
        onChange(prop, current[prop]);
      });
    }
    // Surligné: pressed, the passage takes the colour of the session; pressed again, it loses its fill
    function toggleHighlight() {
      current.highlight = current.highlight ? null : highlightColor;
      set({});
      onChange("highlight", current.highlight);
    }
    highlight.addEventListener("click", toggleHighlight);
    more.addEventListener("click", () => {
      if (!pop.hidden) { closePop(false); return; }
      for (const other of bars) if (other !== bar) other.closePop(false);
      const el = document.activeElement;
      origin = null;
      if (el && el !== document.body && el !== more && !pop.contains(el)) {
        const sel = window.getSelection();
        const range = sel.rangeCount && el.contains(sel.getRangeAt(0).commonAncestorContainer)
          ? sel.getRangeAt(0).cloneRange() : null;
        origin = { el, range };
      }
      pop.hidden = false;
      more.setAttribute("aria-expanded", "true");
      const on = swatches.find((b) => b.dataset.color === highlightColor) || swatches[0];
      on.focus();
    });
    for (const b of swatches) {
      b.addEventListener("click", () => {
        highlightColor = b.dataset.color;  // kept for the session, by every bar
        for (const other of bars) other.paint();
        current.highlight = highlightColor;
        set({});
        closePop(false);
        onChange("highlight", highlightColor);
      });
    }
    pop.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closePop(true); return; }
      if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
        const i = swatches.indexOf(document.activeElement);
        if (i < 0) return;
        e.preventDefault();
        swatches[(i + (e.key === "ArrowRight" ? 1 : swatches.length - 1)) % swatches.length].focus();
      }
    });
    more.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !pop.hidden) { e.preventDefault(); e.stopPropagation(); closePop(true); }
    });
    document.addEventListener("mousedown", (e) => {
      if (!pop.hidden && !pop.contains(e.target) && e.target !== more) closePop(false);
    }, true);
    for (const b of aligns) {
      b.addEventListener("click", () => { set({ align: b.dataset.align }); onChange("align", b.dataset.align); });
    }
    lineHeight.addEventListener("input", () => {
      current.lineHeight = Number(lineHeight.value);
      onChange("lineHeight", current.lineHeight);
    });

    const controls = [labelled("Police", font), labelled("Taille", size), bold, italic, underline, strike, highlight,
                      more, labelled("Couleur", color), ...aligns, labelled("Interligne", lineHeight)];
    return { controls, font, size, color, bold, italic, underline, strike, highlight, highlightMore: more,
             highlightPop: pop, aligns, lineHeight,
             value: () => ({ ...current }), set, toggle: (prop) => {
               if (prop === "highlight") { toggleHighlight(); return; }
               current[prop] = !current[prop];
               set({});
               onChange(prop, current[prop]);
             } };
  }

  // Formatting the text tool of step 03 cannot write: sent to /api/richtext/insert.
  function formatted(v) {
    return !!(v.bold || v.italic || v.underline || v.strike || v.highlight || (v.align && v.align !== "gauche") ||
              (v.lineHeight && Math.abs(v.lineHeight - 1) > 1e-9));
  }

  function insert(body) {
    return Editor.api("/api/richtext/insert", { json: body, own: true });
  }

  /*
   * RichTextBar.panel({rb, title, hint, task, okLabel, onOk, onCancel}) shows the
   * controls of `rb` in the panel, view "Mise en forme" (Editor.showPanelView,
   * mock-up B.html "vue:forme"): Police, Taille and Couleur, Style, Alignement,
   * Interligne, an optional tip, then Annuler and Valider in the footer. The view is the toolbar
   * "Mise en forme du texte". Its back button, or a click on another task, calls
   * onCancel, or onBack when given (step 21: the view of a case of « Texte » ends, the case
   * stays on the page). Returns the view ({element, body, footer, close}).
   */
  function segment(text, buttons) {
    const box = document.createElement("div");
    box.className = "pf";
    const lb = document.createElement("span");
    lb.className = "lb";
    lb.textContent = text;
    const seg = document.createElement("div");
    seg.className = "segb";
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", text);
    seg.append(...buttons);
    box.append(lb, seg);
    return box;
  }

  const ALIGN_ICONS = { gauche: "al", centre: "ac", droite: "ar", justifie: "aj" };

  let uid = 0;

  // A label over its own field: the label names the native control only (for=id), so its
  // accessible name stays the label text whatever the field holds.
  function namedField(text, control, inner) {
    const box = document.createElement("div");
    box.className = "pf";
    if (!control.id) control.id = "e07-f" + (++uid);
    const lb = document.createElement("label");
    lb.className = "lb";
    lb.htmlFor = control.id;
    lb.textContent = text;
    box.append(lb, inner);
    return box;
  }

  // The stepper of the mock-up: minus, the number input kept inside (its name and its
  // events unchanged), plus. A button steps the input and sends its input event.
  function stepper(text, input, less, more) {
    const box = document.createElement("span");
    box.className = "stepper";
    function step(name, iconName, up) {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-label", name);
      b.title = name;
      b.tabIndex = -1;  // the arrows of the input do the same from the keyboard
      if (Editor.icon) b.appendChild(Editor.icon(iconName));
      b.addEventListener("mousedown", (e) => e.preventDefault());  // keep the selection of the zone
      b.addEventListener("click", () => {
        if (up) input.stepUp(); else input.stepDown();
        input.dispatchEvent(new Event("input", { bubbles: true }));
      });
      return b;
    }
    input.classList.add("e07-num");
    box.append(step(less, "minus", false), input, step(more, "plus", true));
    return namedField(text, input, box);
  }

  // The colour field of the mock-up: swatch and code, the native colour input laid over
  // them (transparent), so a click opens the same picker and its name stays "Couleur".
  function colorField(input) {
    const dd = document.createElement("span");
    dd.className = "dd";
    const swatch = document.createElement("i");
    const code = document.createElement("span");
    const sync = () => {
      swatch.style.background = input.value;
      code.textContent = (input.value || "").toUpperCase();
    };
    input.classList.add("e07-color");
    input.addEventListener("input", sync);
    dd.append(swatch, code, input);
    sync();
    return { box: namedField("Couleur", input, dd), sync };
  }

  // The font list of the mock-up: the name of the chosen font and a chevron, the native
  // select laid over them (transparent), so a click opens the same list, its name stays
  // "Police" and its change event is unchanged.
  function fontField(select) {
    const dd = document.createElement("span");
    dd.className = "dd";
    const name = document.createTextNode("");
    const sync = () => {
      const option = select.selectedOptions[0];
      name.data = option ? option.textContent : "";
    };
    select.classList.add("e07-over");
    select.addEventListener("change", sync);
    dd.append(name);
    if (Editor.icon) dd.appendChild(Editor.icon("chev"));
    dd.appendChild(select);
    sync();
    return { box: namedField("Police", select, dd), sync };
  }

  function tipBox(text) {
    const box = document.createElement("div");
    box.className = "tip";
    if (Editor.icon) box.appendChild(Editor.icon("bulb"));
    const span = document.createElement("span");
    span.textContent = text;
    box.appendChild(span);
    return box;
  }

  // extra (step 19): buttons put in the footer before Annuler (« Supprimer » of a text retouched)
  function panel({ rb, title, hint, task, okLabel = "Valider", onOk, onCancel, onBack, tip, mayLeave, extra = [],
                  deleteKey = false }) {
    let ok = null, cancel = null;
    const view = Editor.showPanelView({
      task, title: title || "Mise en forme", hint, back: task === "ajouter" ? "Ajouter" : "Corriger",
      role: "toolbar", label: "Mise en forme du texte", onBack: () => (onBack || onCancel)(), mayLeave,
      render(body, footer) {
        body.classList.add("e07-bar");
        for (const b of rb.aligns) {
          if (Editor.icon && ALIGN_ICONS[b.dataset.align]) b.replaceChildren(Editor.icon(ALIGN_ICONS[b.dataset.align]));
        }
        const row = document.createElement("div");
        row.className = "row2";
        const color = colorField(rb.color);
        const font = fontField(rb.font);
        // a value set by the tool (the formatting under the caret) shows in the fields too
        const set = rb.set;
        rb.set = (partial) => { set(partial); color.sync(); font.sync(); };
        row.append(stepper("Taille", rb.size, "Réduire de 0,5 point", "Augmenter de 0,5 point"), color.box);
        // step 45: Barré and Surligné in their own group right of Style (the pinceau stays the last of Style)
        const styles = document.createElement("div");
        styles.className = "e45-row";
        const marks = segment("Barré et surligné", [rb.strike, rb.highlight, rb.highlightMore]);
        marks.appendChild(rb.highlightPop);
        styles.append(segment("Style", [rb.bold, rb.italic, rb.underline]), marks);
        body.append(font.box, row, styles,
                    segment("Alignement", rb.aligns),
                    stepper("Interligne", rb.lineHeight, "Resserrer les lignes", "Espacer les lignes"));
        if (tip) body.appendChild(tipBox(tip));
        const p = document.createElement("p");
        const k1 = document.createElement("kbd");
        k1.textContent = "Ctrl+Entrée";
        const k2 = document.createElement("kbd");
        k2.textContent = "Échap";
        p.append(k1, " valide, ", k2, " annule.");
        // step 26: the cases of « Texte » also say Suppr (the blocks of Corriger do not)
        if (deleteKey) {
          const k3 = document.createElement("kbd");
          k3.textContent = "Suppr";
          p.lastChild.data = " annule, ";
          p.append(k3, " supprime la case sélectionnée (clic sur son cadre).");
        }
        cancel = document.createElement("button");
        cancel.type = "button";
        cancel.className = "btn";
        cancel.textContent = "Annuler";
        cancel.title = "Annuler (Échap)";
        cancel.addEventListener("click", () => onCancel());
        ok = document.createElement("button");
        ok.type = "button";
        ok.className = "btn primary";
        if (Editor.icon) ok.appendChild(Editor.icon("ok"));
        ok.append(okLabel);
        ok.title = okLabel + " (Ctrl+Entrée)";
        ok.addEventListener("click", () => onOk());
        footer.append(p, ...extra, cancel, ok);
      },
    });
    if (!view) return null;  // the view in place kept the panel (its guard said no, B43)
    // Échap and Ctrl+Entrée in a control of the panel act as on the block
    view.body.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onCancel(); }
      else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); e.stopPropagation(); onOk(); }
    });
    view.ok = ok;
    view.cancel = cancel;
    return view;
  }

  window.RichTextBar = { create, formatted, insert, cssFamily, panel };

  // ---- analysis of the displayed page ----------------------------------------------

  let analysis = null;  // {page, revision, blocks, fonts}
  let overlayFonts = null;

  let asked = null;  // {key, promise}: the analysis on its way, shared by every caller

  // The analysis of the displayed page as it is now, null when it is not here yet.
  function fresh() {
    const st = Editor.state;
    return st.doc && analysis && analysis.page === st.page && analysis.revision === st.doc.revision
      ? analysis : null;
  }

  // Every state of the page drawn from the analysis (the hover frame) is drawn again
  // when it arrives: a pointer, a tool or a mode that came before the answer is not lost.
  function analyze() {
    const st = Editor.state;
    if (!st.doc) return Promise.resolve(null);
    if (fresh()) return Promise.resolve(analysis);
    const key = st.page + ":" + st.doc.revision;
    if (asked && asked.key === key) return asked.promise;
    const promise = Editor.api("/api/richtext/analyze", { json: { page: st.page } }).then((got) => {
      if (asked && asked.key === key) asked = null;
      if (!Editor.state.doc || got.page !== Editor.state.page) return null;
      analysis = got;
      refreshFrame(false);
      return analysis;
    }, (e) => {
      if (asked && asked.key === key) asked = null;
      throw e;
    });
    asked = { key, promise };
    return promise;
  }

  async function fontList() {
    if (!overlayFonts) {
      try { overlayFonts = (await Editor.api("/api/overlay/fonts")).fonts; } catch (e) { overlayFonts = []; }
    }
    const page = (analysis ? analysis.fonts : []).map((f) => ({ id: f.id, name: f.name }));
    return [...page, ...overlayFonts.map((f) => ({ id: f.id, name: f.name }))];
  }

  function scale() {
    const page = Editor.state.doc.pages[Editor.state.page];
    return $("page-image").getBoundingClientRect().width / page.width;
  }

  // Displayed page points of a mouse event over the page image.
  function shownPoint(e) {
    const r = $("page-image").getBoundingClientRect();
    const s = scale();
    return [(e.clientX - r.left) / s, (e.clientY - r.top) / s];
  }

  function inside(rect, x, y, pad = 1) {
    return x >= rect[0] - pad && x <= rect[2] + pad && y >= rect[1] - pad && y <= rect[3] + pad;
  }

  // ---- mode and hover frame -------------------------------------------------------------

  let mode = null;  // "paragraphe" | "ligne" | null
  let zone = null;  // the open editor
  let pill = null;  // the pill of the mode (Editor.showToolPill)
  let shiftDown = false;
  const layer = document.createElement("div");
  layer.className = "e07-layer";
  layer.hidden = true;
  const frame = document.createElement("div");
  frame.className = "e07-frame";
  frame.hidden = true;
  const frameLabel = document.createElement("span");
  frame.appendChild(frameLabel);
  layer.appendChild(frame);
  $("viewer").appendChild(layer);

  function placeLayer() {
    const img = $("page-image");
    layer.style.left = img.offsetLeft + "px";
    layer.style.top = img.offsetTop + "px";
    layer.style.width = img.offsetWidth + "px";
    layer.style.height = img.offsetHeight + "px";
  }

  function target(x, y, kind = mode) {
    if (!analysis) return null;
    for (const b of analysis.blocks) {
      if (!inside(b.display_rect, x, y)) continue;
      if (kind === "ligne") {
        const line = b.lines.find((l) => inside(l.display_rect, x, y, 2)) ||
          b.lines.reduce((best, l) => {
            const d = Math.abs((l.display_rect[1] + l.display_rect[3]) / 2 - y);
            return !best || d < best.d ? { l, d } : best;
          }, null).l;
        return { block: b, line };
      }
      return { block: b };
    }
    return null;
  }

  function showFrame(t) {
    if (!t) { frame.hidden = true; return; }
    const s = scale();
    const r = t.line ? t.line.display_rect : t.block.display_rect;
    // mock-up .blk.is-hover: a dashed outline of 1 px at 4 px from the block, so its outer edge
    // lies 5 px (page units) outside the block
    const out = 5 * s;
    Object.assign(frame.style, { left: r[0] * s - out + "px", top: r[1] * s - out + "px",
                                 width: (r[2] - r[0]) * s + 2 * out + "px", height: (r[3] - r[1]) * s + 2 * out + "px" });
    frameLabel.textContent = t.line ? "Ligne" : KINDS[t.block.type] || "Paragraphe";
    frame.dataset.kind = frameLabel.textContent;
    frame.hidden = false;
  }

  // ---- a modified zone is never dropped without a question ---------------------------
  // Only Valider, Annuler and Échap close it at once. Every other gesture that would
  // close it (another block, another tool or mode, another page or document, Ctrl+Z,
  // Ctrl+Y) asks first; refused, the gesture is not done and the zone stays open.

  const QUESTION = "Abandonner le texte en cours de modification\u00a0?";

  function snapshot() {
    const v = zone.rb.value();
    return JSON.stringify([passages(), v.align, Number(v.lineHeight) || null]);
  }

  function mayDiscard() {
    if (!zone || snapshot() === zone.initial) return true;
    if (!window.confirm(QUESTION)) return false;
    closeZone();
    return true;
  }

  function stop(e) {
    e.preventDefault();
    e.stopImmediatePropagation();
  }

  // buttons that change the tool, the page, the document or its history, and the back
  // button of the panel (« Retour à Corriger »), which ends the formatting view of the zone
  const CLOSING = "#extra-tools button, #thumbnails button, #btn-undo, #btn-redo, #btn-open, " +
                  "#rail button[data-task], #panel-slot .ph .back";
  document.addEventListener("click", (e) => {
    if (!zone) return;
    const b = e.target.closest && e.target.closest(CLOSING);
    if (b && !b.disabled && !mayDiscard()) stop(e);
  }, true);
  document.addEventListener("keydown", (e) => {
    if (!zone || !(e.ctrlKey || e.metaKey) || e.altKey || document.querySelector("dialog[open]")) return;
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    const key = e.key.toLowerCase();
    const closes = key === "o" || (!typing && (key === "z" || key === "y"));
    if (closes && !mayDiscard()) stop(e);
  }, true);
  // a drop into the zone is text entering it (pastePlain), not a gesture that closes it
  document.addEventListener("drop", (e) => {
    if (zone && !zone.el.contains(e.target) && !mayDiscard()) stop(e);
  }, true);

  let pointer = null;  // {clientX, clientY} of the mouse over the page image, null outside

  // The frame under the pointer, from the analysis of the page as it is now: an older
  // analysis would frame blocks that moved; a missing one is asked for, and draws the
  // frame when it arrives (analyze).
  function refreshFrame(ask = true) {
    if (!mode || !pointer) { frame.hidden = true; return; }
    if (!fresh()) {
      frame.hidden = true;
      if (ask) analyze().catch(() => {});
      return;
    }
    const [x, y] = shownPoint(pointer);
    showFrame(target(x, y));
  }

  $("page-image").addEventListener("mousemove", (e) => {
    pointer = { clientX: e.clientX, clientY: e.clientY };
    refreshFrame();
  });
  $("page-image").addEventListener("mouseleave", () => { pointer = null; frame.hidden = true; });
  document.addEventListener("click", (e) => { shiftDown = e.shiftKey; }, true);

  function showPill() {
    // the pill of the other mode is hidden first: shown, the base would make this tool leave
    if (pill) Editor.hideToolPill(pill);
    pill = Editor.showToolPill({
      name: mode === "ligne" ? "Modifier la ligne" : "Modifier le paragraphe",
      hint: mode === "ligne" ? "Maj+clic ajoute la ligne suivante" : "Maj+clic ajoute le bloc suivant",
      icon: mode === "ligne" ? "line" : "para",
      // a text not yet validated kept (the question answered no): the mode and its pill stay
      onQuit: () => { setMode(null); if (mode) showPill(); } });
  }

  function setMode(next) {
    if (!mayDiscard()) return;
    closeZone();  // a zone of the other mode would stay over the page
    mode = next;
    paragraphButton.setAttribute("aria-pressed", String(mode === "paragraphe"));
    lineButton.setAttribute("aria-pressed", String(mode === "ligne"));
    frame.hidden = true;
    layer.hidden = !mode;
    if (!mode) { closeZone(); Editor.hideToolPill(pill); pill = null; told(); return; }
    // the pill of the tool (recette point 8): Quitter and Échap leave the mode as its button does
    showPill();
    told();
    // one text tool at a time: the others are turned off
    for (const id of ["tool-textedit", "tool-ocr-fix"]) {
      const other = $(id);
      if (other && other.getAttribute("aria-pressed") === "true") other.click();
    }
    const text = $("tool-text");
    if (text && text.getAttribute("aria-pressed") === "true") text.click();
    placeLayer();
    // what to do is said by the pill of the mode (showPill), not by a message
    analyze().then(() => {
      refreshFrame();  // the analysis was already here: the pointer is framed in the new mode
    }).catch(() => {});
  }

  const paragraphButton = Editor.registerTool({ id: "richtext-paragraph", label: "Modifier le paragraphe",
    group: "texte", onClick: () => { if (Editor.state.doc) setMode(mode === "paragraphe" ? null : "paragraphe"); } });
  const lineButton = Editor.registerTool({ id: "richtext-line", label: "Modifier la ligne",
    group: "texte", onClick: () => { if (Editor.state.doc) setMode(mode === "ligne" ? null : "ligne"); } });
  for (const b of [paragraphButton, lineButton]) b.setAttribute("aria-pressed", "false");
  paragraphButton.title = "Modifier un paragraphe ou un titre comme dans un traitement de texte";
  lineButton.title = "Modifier une seule ligne d'un paragraphe";
  // another text tool turned on turns this mode off
  document.addEventListener("click", (e) => {
    const b = e.target.closest && e.target.closest("#tool-textedit, #tool-text, #tool-ocr-fix");
    if (b && mode && b.getAttribute("aria-pressed") !== "true") setMode(null);
  }, true);

  // a text read by the OCR (ocr.js) moves no line: the zone goes on at the new revision
  document.addEventListener("ocr-read", (e) => {
    if (zone && zone.revision === e.detail.from) zone.revision = e.detail.to;
  });
  Editor.on("change", (state) => {
    if (zone && (!state.doc || state.page !== zone.page || state.doc.revision !== zone.revision)) closeZone();
    if (!state.doc && mode) setMode(null);
    if (mode) {
      placeLayer();
      refreshFrame();  // the page or its revision changed: no frame from the older analysis
      analyze().catch(() => {});
    }
    if (zone) placeZone();
  });
  window.addEventListener("resize", () => { placeLayer(); placeZone(); });
  $("viewer").addEventListener("scroll", () => placeBar());

  // ---- choosing a block ---------------------------------------------------------------

  Editor.onPageClick((point) => clickAt(point, shiftDown));

  // Step 35: on a scanned page (window.EditorScanEdit, scanedit.js) the click proposes to make
  // the text of the page editable, or « Corriger le scan » for one word, instead of refusing;
  // converted, the same click is made again on the new text (the zone opens at the same place).
  function scanPage(page) {
    return !!(window.EditorScanEdit && window.EditorScanEdit.isScan(page));
  }

  // ``guest`` ({still, missed}, see openAt): a paragraph asked by « Présentation », whatever the mode.
  async function clickAt(point, extend, guest) {
    const on = () => (guest ? guest.still() : !!mode);
    if (!on()) return;
    // a text of the editor (step 19) is retouched with the tool Texte, never rewritten here;
    // the list of the texts not read yet is waited for, and refuses when it does not come
    const refused = window.EditorTextLayer ? await window.EditorTextLayer.refusal(point) : null;
    if (!on()) return;
    if (refused) {
      const added = Editor.messageFor({ code: "textlayer_editor_text", data: {} });
      Editor.notify("error", guest && refused === added ? ADDED_TEXT : refused);
      return;
    }
    if (window.EditorScanEdit) await window.EditorScanEdit.known(point.page);
    let a;
    try { a = await analyze(); } catch (e) { return; }
    if (!a || !on()) return;
    const page = Editor.state.doc.pages[point.page];
    const [sx, sy] = toShown(page, point.x, point.y);
    const t = target(sx, sy, guest ? "paragraphe" : mode);
    // the line mode reads the line, not its block (B09: a block of a page made editable may keep
    // a word in its image while its other lines are text)
    // and on a page still found scanned, a text that holds readings without ink of their own asks
    // too (B16: a scan retouched by « Corriger le scan » mixes a visible word with its readings);
    // a text the human wrote there, with its own ink, opens as any text (B17)
    const part = t ? (t.line || t.block) : null;
    const scanned = part ? (part.scan || (scanPage(point.page) && part.kept_in_image)) : scanPage(point.page);
    if (guest && scanned) { Editor.notify("error", SCAN_LATER); return; }
    if (window.EditorScanEdit && !extend && scanned) {
      if (a.pending_redaction) { Editor.notify("error", MESSAGES.richtext_pending_redaction); return; }
      await window.EditorScanEdit.propose(point, (p) => clickAt(p, false));
      return;
    }
    if (!t) {
      if (guest) { guest.missed(); return; }
      Editor.notify("error", mode === "ligne" ? "Cliquez sur une ligne de texte." :
        "Cliquez sur un paragraphe, un titre ou un élément de liste.");
      return;
    }
    if (a.pending_redaction) { Editor.notify("error", MESSAGES.richtext_pending_redaction); return; }
    if (part.scan) { Editor.notify("error", MESSAGES.richtext_scan_block); return; }
    if (!t.block.editable) { Editor.notify("error", MESSAGES.richtext_unreadable); return; }
    if (extend && zone) { extendZone(t); return; }
    await openZone(t.line ? [t.line] : t.block.lines, t.block, guest && "paragraphe", undefined, guest);
  }

  // « Présentation » opens the paragraph at a point of the current page (unrotated) without the tool of
  // the editor, as long as still() says so; missed() when there is none. Its panel is out of sight.
  const SCAN_LATER = "Cette page est un scan\u00a0: son texte se corrige dans l'éditeur, après la présentation.";
  const ADDED_TEXT = "Ce texte a été ajouté avec « Texte » ou « Remplir »\u00a0: choisissez « Remplir » pour le modifier.";
  const openAt = (point, still, missed) => clickAt(point, false, { still, missed });

  function toShown(page, x, y) {
    const [a, b, c, d, e, f] = page.derotation;
    const det = a * d - b * c;
    const u = x - e, v = y - f;
    return [(d * u - c * v) / det, (a * v - b * u) / det];
  }

  function extendZone(t) {
    if (zone.mode === "ligne") {
      if (t.block !== zone.block) {
        Editor.notify("error", "Maj+clic ajoute une ligne du même bloc seulement.");
        return;
      }
      const lines = t.block.lines.filter((l) => zone.lines.includes(l) || l === t.line);
      const idx = lines.map((l) => t.block.lines.indexOf(l));
      const lo = Math.min(...idx), hi = Math.max(...idx);
      openZone(t.block.lines.slice(lo, hi + 1), t.block, "ligne");
      return;
    }
    if (t.block.column !== zone.block.column) {
      Editor.notify("error", "Maj+clic ajoute un bloc de la même colonne seulement.");
      return;
    }
    const blocks = analysis.blocks;
    const i0 = blocks.indexOf(zone.blocks[0]), i1 = blocks.indexOf(zone.blocks[zone.blocks.length - 1]);
    const j = blocks.indexOf(t.block);
    const lo = Math.min(i0, j), hi = Math.max(i1, j);
    const chosen = blocks.slice(lo, hi + 1);
    if (chosen.some((b) => b.column !== t.block.column)) {
      Editor.notify("error", "Maj+clic ajoute un bloc de la même colonne seulement.");
      return;
    }
    openZone(chosen.flatMap((b) => b.lines), chosen[0], "paragraphe", chosen);
  }

  // ---- the editable zone -----------------------------------------------------------------

  function spanEl(s, sc) {
    const el = document.createElement("span");
    el.className = "e07-span";
    el.dataset.font = s.font_id || s.font;
    el.dataset.fontName = s.font_name || s.font || "";
    el.dataset.size = String(s.size);
    el.dataset.bold = String(!!s.bold);
    el.dataset.italic = String(!!s.italic);
    el.dataset.underline = String(!!s.underline);
    el.dataset.strike = String(!!s.strike);
    el.dataset.highlight = s.highlight ? String(s.highlight).toLowerCase() : "";
    el.dataset.color = s.color;
    el.textContent = s.text;
    styleSpan(el, sc);
    return el;
  }

  function styleSpan(el, sc) {
    // a case of « Texte » (step 27) draws a font of its list as its own tool does (zone.family)
    const own = zone && zone.family ? zone.family(el.dataset.font) : null;
    el.style.fontFamily = own ? own.css : cssFamily(el.dataset.fontName || el.dataset.font.replace(/^page:/, ""));
    el.style.fontSize = Number(el.dataset.size) * sc + "px";
    el.style.fontWeight = el.dataset.bold === "true" || (own && own.bold) ? "bold" : "normal";
    el.style.fontStyle = el.dataset.italic === "true" || (own && own.italic) ? "italic" : "normal";
    const lines = [el.dataset.underline === "true" ? "underline" : "", el.dataset.strike === "true" ? "line-through" : ""];
    el.style.textDecoration = lines.filter(Boolean).join(" ") || "none";
    el.style.backgroundColor = el.dataset.highlight || "";
    el.style.color = el.dataset.color;
  }

  function fontNameOf(id) {
    const all = [...(zone && zone.fonts ? zone.fonts : []), ...(analysis ? analysis.fonts : []), ...(overlayFonts || [])];
    const f = all.find((x) => x.id === id);
    return f ? f.name : id.replace(/^page:/, "");
  }

  async function openZone(lines, block, forced, blocks, guest) {
    const wanted = forced || mode;
    if (!mayDiscard()) return;
    // the view of another tool in the panel (a typed « Texte » block, a chosen word) is
    // asked before the zone opens (B43): refused, the click does nothing
    if (!Editor.mayLeaveView()) return;
    closeZone();
    const fonts = await fontList();
    if (guest && !guest.still()) return;
    const page = Editor.state.page;
    const el = document.createElement("div");
    el.className = "e07-zone";
    el.contentEditable = "true";
    el.spellcheck = false;
    el.setAttribute("role", "textbox");
    el.setAttribute("aria-multiline", "true");
    el.setAttribute("aria-label", wanted === "ligne" ? "Ligne à modifier" : "Paragraphe à modifier");
    const sc = scale();
    lines.forEach((line, i) => {
      if (i) {
        // a new block of an extended selection starts a new line, a new line of a block flows on
        const sameBlock = !blocks || blocks.some((b) => b.lines.includes(line) && b.lines.includes(lines[i - 1]));
        if (sameBlock) {
          const last = el.lastChild;
          if (last && !/\s$/.test(last.textContent)) last.textContent += " ";
        } else el.appendChild(document.createElement("br"));
      }
      for (const s of line.spans) el.appendChild(spanEl({ ...s, text: plainText(s.text), font_name: s.font }, sc));
    });
    const first = lines[0].spans[0] || {};
    const rb = create({ fonts, value: { font: first.font_id, size: first.size, color: first.color, bold: first.bold,
                                        italic: first.italic, align: block.align,
                                        lineHeight: block.line_height || 1.2 },
                        onChange: (prop, value) => format(prop, value) });
    // the label of the edited block, over its top right corner (mock-up: .blk-tag)
    const tag = document.createElement("div");
    tag.className = "e07-tag";
    tag.setAttribute("aria-hidden", "true");
    tag.textContent = wanted === "ligne" ? "Ligne" : "Paragraphe";
    $("viewer").append(el, tag);
    // the formatting lives in the panel (step 09, recette point 9): it never covers the page
    const view = RichTextBar.panel({ rb, task: "corriger",
      hint: (wanted === "ligne" ? "Ligne" : "Paragraphe") + ", page " + (page + 1),
      tip: "Si le texte s'allonge, le bloc descend sur la zone vide en dessous. Sinon, le texte est réduit et un message vous le signale.",
      onOk: () => validate(), onCancel: () => { if (zone && zone.el === el) closeZone(); },
      mayLeave: () => !zone || zone.el !== el || mayDiscard() });
    if (!view) { el.remove(); tag.remove(); return; }  // the view in place kept the panel
    const bar = view.element;
    zone = { el, tag, bar, view, rb, page, revision: Editor.state.doc.revision, lines, block, mode: wanted,
             blocks: blocks || [block], defaults: { ...first }, undo: [], redo: [], last: null };
    el.style.textAlign = alignCss(block.align);
    el.style.lineHeight = String(block.line_height || 1.2);
    attach(zone);
    zone.initial = snapshot();
    placeZone();
    el.focus();
    const range = document.createRange();
    range.selectNodeContents(el);
    range.collapse(false);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    frame.hidden = true;
    told();
  }

  // Step 24: the format painter (pinceau.js) is told of each zone opened or closed and of
  // each change of mode, and works on the zone through window.RichTextZone.
  function told() {
    document.dispatchEvent(new CustomEvent("richtext:state"));
  }

  // ---- one editing mechanism for the open zone and for the cases of « Texte » -----------
  // Step 27: every function below works on `zone`. The open zone of « Corriger » is `zone` at
  // rest; a case of « Texte » is an editor of the same form ({el, rb, undo, redo, last,
  // saved, ...}), made `zone` by within() for the time of one gesture on it, then `zone` is
  // given back. A case adds what the open zone does not have: `fonts` (the list of a case),
  // `family` (how its tool draws a font), `place` (how it is laid out), `frame` (the case).

  function within(ed, fn) {
    const keep = zone;
    zone = ed;
    try { return fn(); } finally { if (zone === ed) zone = keep; }
  }

  // The listeners of an editor, each one run with that editor as `zone`.
  function attach(ed) {
    const el = ed.el;
    const on = (type, fn, capture) => el.addEventListener(type, (e) => within(ed, () => fn(e)), capture);
    on("keydown", zoneKey);
    on("mousedown", () => { zone.last = null; });  // the caret moves: a new run
    // selectionchange comes late: the selection is saved, in positions, as the zone loses the focus;
    // a caret alone is kept too, for what reads at the caret (step 24, the format painter)
    on("focusout", () => {
      const p = selectionPositions();
      if (p) zone.saved = p;
    });
    on("input", (e) => {
      // pastePlain normalizes once at its end, a composition at its end
      if (zone.bulk || zone.composing || e.isComposing) return;
      forgetTypingStyle();
      dropCaretMark();
      normalize();
      placeZone();
    });
    guardEntries(el, on);
    guardComposition(el, on);
  }

  // the colour of a passage that names none: the default colour of a typed text (data, not drawing)
  const PASSAGE_DEFAULT = { color: "#000000" };
  const cases = new Set();  // the editors of the cases of « Texte » (step 27)

  /*
   * RichTextZone.editor({rb, fonts, family, place, frame, viewOf, label}) makes the editor of a
   * case: a field of role textbox, multiline, named `label`, rich as the open zone. Returns the
   * editor, with fill(passages), passages(), format(prop, value), restyle(), end() and drop().
   */
  function editor(opts) {
    const el = document.createElement("div");
    el.className = "e27-input";
    el.contentEditable = "true";
    el.spellcheck = false;
    el.setAttribute("role", "textbox");
    el.setAttribute("aria-multiline", "true");
    el.setAttribute("aria-label", opts.label);
    const ed = { ...opts, el, undo: [], redo: [], last: null, saved: null, defaults: {} };
    attach(ed);
    cases.add(ed);
    // passages {text, font, font_name, size, color, bold, italic, underline}, "\n" a line break
    ed.fill = (list) => within(ed, () => {
      const out = [];
      for (const r of list) {
        const style = { font_id: r.font, font_name: r.font_name || fontNameOf(r.font), size: Number(r.size),
                        bold: !!r.bold, italic: !!r.italic, underline: !!r.underline,
                        strike: !!r.strike, highlight: r.highlight ? String(r.highlight).toLowerCase() : null,
                        color: String(r.color || PASSAGE_DEFAULT.color).toLowerCase() };
        String(r.text || "").split("\n").forEach((t, i) => {
          if (i) out.push({ br: true });
          if (t) out.push({ text: t, style });
        });
      }
      draw(out);
    });
    ed.passages = () => within(ed, passages);
    ed.format = (prop, value) => within(ed, () => format(prop, value));
    // one step back (true) or forth in the history of this case, as Ctrl+Z and Ctrl+Y in its field
    ed.travel = (back) => within(ed, () => travel(back));
    ed.restyle = () => within(ed, () => {
      if (!ed.composing) for (const sp of el.querySelectorAll(".e07-span")) styleSpan(sp, scale());
    });
    ed.end = (focus = {}) => {
      el.focus(focus);
      const r = document.createRange();
      r.selectNodeContents(el);
      r.collapse(false);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(r);
    };
    ed.drop = () => { cases.delete(ed); };
    // the text of the case read as the value of a field: the text « Valider » sends, line breaks
    // as "\n", without the marks of an empty passage
    Object.defineProperty(el, "value", { get: () => ed.passages().map((p) => p.text).join("") });
    return ed;
  }

  // Whatever enters the zone otherwise than by typing (paste by any gesture, drop)
  // enters as plain text at the caret, inside the passage where it falls: no element
  // nor attribute of the clipboard ever reaches the zone, so nothing it names (an
  // image, a style sheet) is loaded (CLAUDE.md, convention 3). Every browser insertion
  // of foreign data is an "insertFrom*" input; the ones without a paste or drop event
  // (or with one another script let through) are refused there.
  function guardEntries(el, on) {
    on("paste", (e) => {
      e.preventDefault();
      e.stopPropagation();
      pastePlain(e.clipboardData ? e.clipboardData.getData("text/plain") : "");
    });
    el.addEventListener("dragstart", (e) => e.preventDefault());
    el.addEventListener("dragover", (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
    });
    on("drop", (e) => {
      e.preventDefault();
      e.stopPropagation();
      // the drop stops here: core.js takes its outline of a drag off #viewer at a dragleave
      // that leaves the page, told so (07/B27)
      document.dispatchEvent(new DragEvent("dragleave", { bubbles: true }));
      // a file is not opened over the text in progress, which is kept: the user is told (07/B26)
      if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files")) {
        Editor.notify("info", "Pour ouvrir ce fichier, déposez-le hors de la zone de texte en cours de modification.");
        return;
      }
      const at = document.caretRangeFromPoint ? document.caretRangeFromPoint(e.clientX, e.clientY) : null;
      if (at && el.contains(at.startContainer)) {
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(at);
      }
      pastePlain(e.dataTransfer ? e.dataTransfer.getData("text/plain") : "");
    });
    on("beforeinput", (e) => {
      // refused by the guard of another view (a case of « Texte », step 27): nothing typed
      if (!zone || e.defaultPrevented || zone.composing || e.isComposing || /Composition/.test(e.inputType)) return;
      if (e.inputType === "historyUndo" || e.inputType === "historyRedo") {
        e.preventDefault();
        travel(e.inputType === "historyUndo");
        return;
      }
      if (e.inputType.startsWith("insertFrom") || e.inputType === "insertReplacementText") {
        e.preventDefault();
        const t = e.dataTransfer ? e.dataTransfer.getData("text/plain") : e.data;
        if (t) pastePlain(t);
        return;
      }
      // a run of typing, or of deleting, at the caret is one step of the history
      const caret = collapsedCaret();
      remember(caret && e.inputType === "insertText" ? "typing" : caret && e.inputType.startsWith("delete") ? "delete" : null);
      if (e.inputType === "insertText" && e.data && !caret) {
        // typing over a selection: the letters take the formatting of the first letter
        // replaced (step 28, B10), in a passage of the zone, never in a style of the browser
        e.preventDefault();
        if (replaceSelection(e.data)) {
          zone.last = "typing";  // the letters typed next belong to the same step of the history
          return;
        }
        deleteSelection();
        document.execCommand("insertText", false, e.data);
      }
    });
  }

  // A composition (dead key, IME) is the browser's own: nothing touches the zone nor
  // the selection while it runs, or the browser loses it and keeps its first step
  // (« ^ê », « k漢字 »). A selection is replaced before it starts by a mark (a zero width
  // space) in the formatting of its first letter (step 28, B10), so that the composed text
  // falls into one passage of that formatting; at its end the mark is taken out and the
  // zone brought back to its form.
  function guardComposition(el, on) {
    on("compositionstart", () => {
      if (!zone || zone.el !== el) return;
      remember(null);
      zone.mark = replaceSelection(ZWSP) ? selectionPositions().start - 1 : null;
      if (zone.mark === null) deleteSelection();
      normalize();
      zone.composing = true;
    });
    on("compositionend", () => {
      if (!zone || zone.el !== el) return;
      zone.composing = false;
      dropMark();
      normalize();
      placeZone();
    });
  }

  // The mark of a composition over a selection, once the composed text is next to it. A
  // composition that gave nothing keeps it: the passage it carries would be left empty.
  function dropMark() {
    const at = zone.mark;
    zone.mark = null;
    if (at === null || at === undefined) return;
    const [node, offset] = pointAt(at, true);
    if (node.nodeType === 3 && node.data[offset] === ZWSP && node.length > 1) node.deleteData(offset, 1);
  }

  // The mark laid at the caret by Ctrl+G, Ctrl+I or Ctrl+U goes once its passage has a letter: left
  // there, it cost a press of an arrow that moved nothing (27/B11).
  function dropCaretMark() {
    const sel = window.getSelection();
    const node = sel.anchorNode;
    if (!node || node.nodeType !== 3 || !zone.el.contains(node)) return;
    for (let i = node.data.indexOf(ZWSP); i >= 0 && node.length > 1; i = node.data.indexOf(ZWSP)) node.deleteData(i, 1);
    if (node.data === ZWSP) return;
    // the passage of a shortcut changed by the next one before a letter (Ctrl+G then Ctrl+I)
    for (const sp of zone.el.querySelectorAll(".e07-span")) if (sp.textContent === ZWSP) sp.remove();
  }

  function collapsedCaret() {
    const sel = window.getSelection();
    return !sel.rangeCount || sel.getRangeAt(0).collapsed;
  }

  // The browser remembers the formatting of a deleted selection (its "typing style")
  // and gives it to the next letters through elements of its own (a <b> inside a
  // regular passage). Setting the selection again makes it forget that formatting.
  function forgetTypingStyle() {
    const sel = window.getSelection();
    if (!zone || !sel.rangeCount || !zone.el.contains(sel.anchorNode)) return;
    sel.setBaseAndExtent(sel.anchorNode, sel.anchorOffset, sel.focusNode, sel.focusOffset);
  }

  function deleteSelection() {
    if (collapsedCaret()) return;
    const bulk = zone.bulk;
    zone.bulk = true;  // one normalization, after the insertion that follows
    try { document.execCommand("delete"); } finally { zone.bulk = bulk; }
    forgetTypingStyle();
  }

  function pastePlain(text) {
    if (!zone || !text) return;
    remember(null);
    const sel = window.getSelection();
    if (!sel.rangeCount || !zone.el.contains(sel.getRangeAt(0).commonAncestorContainer)) {
      const r = document.createRange();
      r.selectNodeContents(zone.el);
      r.collapse(false);
      sel.removeAllRanges();
      sel.addRange(r);
    }
    // over a selection: in the formatting of its first letter (step 28, B10)
    if (replaceSelection(plainText(text))) return;
    // insertText puts the letters into the text node at the caret (its span, its
    // style); a line break is the one Entrée gives
    deleteSelection();
    zone.bulk = true;
    try {
      const lines = plainText(text).split("\n");
      if (lines.length === 1) {
        document.execCommand("insertText", false, lines[0]);
      } else {
        // one edit for all the lines: an edit per line costs as the square of the lines (07/B24)
        const html = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
        document.execCommand("insertHTML", false, lines.map(html).join("<br>"));
      }
    } finally {
      if (zone) zone.bulk = false;
    }
    normalize();
    placeZone();
  }

  // ---- the zone holds only what the page writes -------------------------------------
  // After every change of the zone, its content is brought back to the one form the
  // page knows how to write: passages span.e07-span holding text, and br. Whatever
  // the browser made (b, i, u, font, a span without class, div, p, a style attribute
  // of its own) is melted into a passage whose formatting is the one shown (read by
  // getComputedStyle), so that the zone shows what « Valider » writes. Text nodes are
  // moved, never copied: the caret stays where it was, and the browser's undo, which
  // holds these nodes, keeps working.

  function hex(rgb) {
    const m = /rgba?\((\d+),\s*(\d+),\s*(\d+)/.exec(rgb || "");
    if (!m) return "#000000";
    return "#" + m.slice(1, 4).map((x) => Number(x).toString(16).padStart(2, "0")).join("");
  }

  // The formatting a text node is shown with, as a passage.
  function shownStyle(node, sc) {
    const parent = node.parentNode;
    const cs = getComputedStyle(parent);
    const host = parent.closest(".e07-span");
    const v = zone.rb.value();
    // text typed straight into an emptied zone takes the formatting the bar shows
    if (parent === zone.el) {
      return { font_id: v.font, font_name: fontNameOf(v.font), size: Number(v.size), bold: !!v.bold,
               italic: !!v.italic, underline: !!v.underline, strike: !!v.strike, highlight: v.highlight || null,
               color: (v.color || "#000000").toLowerCase() };
    }
    let underline = false, strike = false;
    for (let e = parent; e && e !== zone.el; e = e.parentNode) {
      const line = getComputedStyle(e).textDecorationLine;
      if (line.includes("underline")) underline = true;
      if (line.includes("line-through")) strike = true;
    }
    return {
      font_id: host ? host.dataset.font : v.font,
      font_name: host ? host.dataset.fontName : fontNameOf(v.font),
      size: Math.round(parseFloat(cs.fontSize) / sc * 100) / 100,
      bold: Number(cs.fontWeight) >= 600,
      italic: cs.fontStyle !== "normal",
      underline,
      strike,
      highlight: host ? host.dataset.highlight || null : null,
      color: hex(cs.color),
    };
  }

  function sameStyle(sp, d) {
    return sp.dataset.font === d.font_id && Math.abs(Number(sp.dataset.size) - d.size) < 0.01 &&
      sp.dataset.bold === String(d.bold) && sp.dataset.italic === String(d.italic) &&
      sp.dataset.underline === String(d.underline) && (sp.dataset.strike || "false") === String(!!d.strike) &&
      (sp.dataset.highlight || "") === (d.highlight || "") && (sp.dataset.color || "").toLowerCase() === d.color;
  }

  function normalize() {
    if (!zone) return;
    const root = zone.el;
    const sc = scale();
    // the leaves in reading order: text nodes and line breaks (a div or a p starts a line)
    const leaves = [];
    let clean = true;
    const walk = (node, depth) => {
      for (const child of [...node.childNodes]) {
        if (child.nodeType === 3) {
          const d = shownStyle(child, sc);
          const p = child.parentNode;
          if (!(p.parentNode === root && p.classList.contains("e07-span") && sameStyle(p, d))) clean = false;
          leaves.push({ node: child, style: d });
        } else if (child.nodeName === "BR") {
          if (node !== root) clean = false;
          leaves.push({ node: child, br: true });
        } else if (child.nodeType === 1) {
          if (node !== root || !child.classList.contains("e07-span")) clean = false;
          if ((child.nodeName === "DIV" || child.nodeName === "P") && leaves.length) {
            leaves.push({ node: document.createElement("br"), br: true });
          }
          walk(child, depth + 1);
        } else {
          clean = false;  // a comment or anything else: dropped
        }
      }
    };
    walk(root, 0);
    if (clean) { showCaret(); return; }
    const sel = window.getSelection();
    const inZone = sel.rangeCount && root.contains(sel.anchorNode) && root.contains(sel.focusNode);
    const leafSet = new Set(leaves.map((l) => l.node));
    const point = (node, offset) => {
      if (node.nodeType === 3 && leafSet.has(node)) return { node, offset };
      // an element point (or a text node dropped): the first leaf at or after it,
      // or else the last leaf before it
      const child = node.nodeType === 1 ? node.childNodes[offset] : null;
      const mark = child || node;
      const atOrAfter = (l) => l.node.isConnected && (mark === l.node || mark.contains(l.node) ||
        (mark.compareDocumentPosition(l.node) & Node.DOCUMENT_POSITION_FOLLOWING) &&
        (child || !node.contains(l.node)));
      const next = leaves.find(atOrAfter);
      if (next) return { before: next.node };
      const prev = [...leaves].reverse().find((l) => l.node.isConnected);
      return prev ? { after: prev.node } : { end: true };
    };
    const saved = inZone ? [point(sel.anchorNode, sel.anchorOffset), point(sel.focusNode, sel.focusOffset)] : null;
    const out = [];
    let cur = null;
    for (const l of leaves) {
      if (l.br) { out.push(l.node); cur = null; continue; }
      if (!cur || !sameStyle(cur, l.style)) {
        cur = spanEl({ ...l.style, text: "" }, sc);
        out.push(cur);
      }
      cur.appendChild(l.node);
    }
    root.replaceChildren(...out);
    if (saved) {
      const place = (p) => {
        const r = document.createRange();
        if (p.node) r.setStart(p.node, Math.min(p.offset, p.node.length));
        else if (p.before) p.before.nodeType === 3 ? r.setStart(p.before, 0) : r.setStartBefore(p.before);
        else if (p.after) p.after.nodeType === 3 ? r.setStart(p.after, p.after.length) : r.setStartAfter(p.after);
        else { r.selectNodeContents(root); r.collapse(false); }
        return [r.startContainer, r.startOffset];
      };
      const [an, ao] = place(saved[0]);
      const [fn, fo] = place(saved[1]);
      sel.setBaseAndExtent(an, ao, fn, fo);
    }
    showCaret();
  }

  function alignCss(a) {
    return { gauche: "left", centre: "center", droite: "right", justifie: "justify" }[a] || "left";
  }

  function blockRect() {
    const rs = zone.mode === "ligne" ? zone.lines.map((l) => l.display_rect) : zone.blocks.map((b) => b.display_rect);
    const horizontal = zone.mode === "ligne" ? zone.block.display_rect : null;
    const r = [Math.min(...rs.map((x) => x[0])), Math.min(...rs.map((x) => x[1])),
               Math.max(...rs.map((x) => x[2])), Math.max(...rs.map((x) => x[3]))];
    if (horizontal) { r[0] = Math.min(r[0], horizontal[0]); r[2] = Math.max(r[2], horizontal[2]); }
    // a cell of one line of a drawn table: the engine writes up to the side of the cell
    // (block.room, by alignment), so the zone shows that width and the text wraps where
    // the engine will wrap it
    const room = cellRoom();
    if (room) return [Math.min(r[0], room[0]), Math.min(r[1], room[1]), Math.max(r[2], room[2]), Math.max(r[3], room[3])];
    return r;
  }

  function cellRoom() {
    const b = zone.block;
    if (!b || !b.room || (zone.blocks && zone.blocks.length !== 1)) return null;
    const align = zone.rb ? zone.rb.value().align : b.align;
    return b.room[align] || b.room.gauche;
  }

  function placeZone() {
    if (!zone) return;
    if (zone.place) { zone.place(); return; }  // a case of « Texte » is laid out by its tool
    const img = $("page-image");
    const s = scale();
    const r = blockRect();
    const pad = 2;
    Object.assign(zone.el.style, { left: img.offsetLeft + r[0] * s - pad + "px", top: img.offsetTop + r[1] * s - pad + "px",
                                   width: (r[2] - r[0]) * s + 2 * pad + 2 + "px",
                                   minHeight: (r[3] - r[1]) * s + "px", padding: pad + "px",
                                   // the line box of the zone itself (its strut) is the one of the
                                   // text of the block, not of a font of 14 px (07/B11)
                                   fontSize: (Number(zone.defaults.size) || 12) * s + "px",
                                   fontFamily: cssFamily(zone.defaults.font || "") });
    // mock-up .blk.is-edit: the frame (1.5 px) lies 5 px (page units) outside the text, and the
    // wash (box-shadow of the same colour) fills the gap up to the frame; the zone already has
    // its padding of pad px round the text
    const offset = Math.max(0, 5 * s - pad);
    const width = 1.5 * s;
    Object.assign(zone.el.style, { outlineOffset: offset + "px", boxShadow: "0 0 0 " + offset + "px var(--doc-edit-bg)" });
    // the tag (.blk-tag, right:-6.5px, top:-21px, 14 px high): its right edge flush with the
    // outer edge of the frame, its bottom 0.5 px over it
    const right = img.offsetLeft + r[2] * s + 3 * pad + 2;  // left + width + both paddings
    const top = img.offsetTop + r[1] * s - pad;
    Object.assign(zone.tag.style, { left: right + offset + width + "px", top: top - offset - width - 0.5 * s + "px" });
    if (!zone.composing) for (const sp of zone.el.querySelectorAll(".e07-span")) styleSpan(sp, s);
  }

  // The bar lives in the panel (step 09): nothing to place on the page.
  function placeBar() {
    if (!zone || zone.view) return;
    const bar = zone.bar;
    const viewer = $("viewer");
    const v = viewer.getBoundingClientRect();
    const left = v.left + viewer.clientLeft + 4, top = v.top + viewer.clientTop + 4;
    const right = left + viewer.clientWidth - 8, bottom = top + viewer.clientHeight - 8;
    bar.style.maxWidth = viewer.clientWidth - 8 + "px";
    bar.style.transform = "";
    const r = bar.getBoundingClientRect();
    const dx = Math.max(Math.min(0, right - r.right), left - r.left);
    let dy = 0;
    if (r.top < top) {
      const below = zone.el.getBoundingClientRect().bottom + 4;
      dy = (below + r.height <= bottom ? below : top) - r.top;
    }
    dy = Math.max(dy, top - r.top);
    bar.style.transform = "translate(" + dx + "px, " + dy + "px)";
  }

  function closeZone() {
    if (!zone) return;
    const old = zone;
    zone = null;
    old.el.remove();
    old.tag.remove();
    old.view.close();
    told();
  }

  function zoneKey(e) {
    if (e.isComposing || e.keyCode === 229 || zone.composing) return;  // the keys of a composition are its own
    const ctrl = e.ctrlKey || e.metaKey;
    // a case of « Texte » closes and validates by its own keys (overlay.js)
    if (zone.frame && (e.key === "Escape" || (e.key === "Enter" && ctrl))) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closeZone(); return; }
    if (e.key === "Enter" && ctrl) { e.preventDefault(); validate(); return; }
    if (e.key === "Enter") {
      e.preventDefault();
      remember(null);
      deleteSelection();
      document.execCommand("insertLineBreak");
      return;
    }
    if (/^(Arrow|Home$|End$|Page)/.test(e.key)) zone.last = null;  // the caret moves: a new run
    if (ctrl && !e.altKey) {
      const k = e.key.toLowerCase();
      if (k === "z" || k === "y") {
        e.preventDefault();
        travel(k === "z" && !e.shiftKey);
        return;
      }
      // Ctrl+G: Gras (step 27); Ctrl+Maj+X: Barré, Ctrl+Maj+H: Surligné (step 45)
      const prop = e.shiftKey && (k === "x" || k === "h") ? (k === "x" ? "strike" : "highlight")
        : { b: "bold", g: "bold", i: "italic", u: "underline" }[k];
      if (!prop) return;
      e.preventDefault();
      const sel = window.getSelection();
      if (sel.rangeCount && sel.getRangeAt(0).collapsed && zone.el.contains(sel.anchorNode)) typingStyle(prop);
      else zone.rb.toggle(prop);
    }
  }

  // Ctrl+B, Ctrl+I, Ctrl+U at the caret (no selection): the text typed next takes
  // the style, as in a word processor. A span holding a zero width space (left
  // out when the passages are read) carries it.
  function typingStyle(prop) {
    remember(null);
    const sel = window.getSelection();
    const range = sel.getRangeAt(0);
    const node = range.startContainer;
    const host = (node.nodeType === 3 ? node.parentNode : node).closest(".e07-span");
    const v = zone.rb.value();
    const base = host ? { font_id: host.dataset.font, font_name: host.dataset.fontName, size: Number(host.dataset.size),
                          bold: host.dataset.bold === "true", italic: host.dataset.italic === "true",
                          underline: host.dataset.underline === "true", strike: host.dataset.strike === "true",
                          highlight: host.dataset.highlight || null, color: host.dataset.color }
      : { font_id: v.font, font_name: fontNameOf(v.font), size: v.size, bold: v.bold, italic: v.italic,
          underline: v.underline, strike: !!v.strike, highlight: v.highlight || null, color: v.color };
    base[prop] = prop === "highlight" ? (base.highlight ? null : highlightColor) : !base[prop];
    const sp = spanEl({ ...base, text: ZWSP }, scale());
    if (host) {
      // A passage may hold several text nodes: a line break typed by Entrée is a "\n" text
      // next to its letters (27/B02). The passage is cut at the caret itself, whatever node
      // holds it, never at its start or its end.
      const tail = document.createRange();
      tail.setStart(range.startContainer, range.startOffset);
      tail.setEnd(host, host.childNodes.length);
      const rest = tail.extractContents();
      const holds = (n) => !!(n.textContent || n.querySelector("br"));
      host.after(sp);
      if (holds(rest)) {
        const clone = host.cloneNode(false);
        clone.appendChild(rest);
        sp.after(clone);
      }
      if (!holds(host)) host.remove();
    } else {
      range.insertNode(sp);
    }
    const r = document.createRange();
    r.setStart(sp.firstChild, 1);
    r.collapse(true);
    sel.removeAllRanges();
    sel.addRange(r);
    zone.rb.set({ [prop]: base[prop] });
  }

  // The span (or default style) at the caret is shown by the bar.
  // the editor holding the selection: the open zone or a case of « Texte » (step 27)
  document.addEventListener("selectionchange", () => {
    const sel = window.getSelection();
    if (!sel.rangeCount) return;
    const ed = [zone, ...cases].find((x) => x && x.el.contains(sel.anchorNode));
    if (ed) within(ed, caretMoved);
  });
  function caretMoved() {
    const sel = window.getSelection();
    // the selection of the zone, kept for the controls of the bar: a click in one
    // of them (a number field) empties the selection of the document. Only what the
    // user does in the zone counts, not a change made while a control has the focus.
    if (zone.el.contains(document.activeElement)) {
      zone.saved = selectionPositions();
    }
    showCaret();
  }

  // The bar says the formatting of the text at the caret.
  function showCaret() {
    const sel = window.getSelection();
    if (!zone || !sel.rangeCount || !zone.el.contains(sel.anchorNode)) return;
    const node = sel.anchorNode.nodeType === 3 ? sel.anchorNode.parentNode : sel.anchorNode;
    let sp = node.closest && node.closest(".e07-span");
    if (!sp && sel.anchorNode === zone.el) {
      const child = zone.el.childNodes[Math.max(0, sel.anchorOffset - 1)];
      sp = child && child.classList && child.classList.contains("e07-span") ? child : null;
    }
    if (!sp) return;
    zone.rb.set({ font: sp.dataset.font, fontName: sp.dataset.fontName, size: Number(sp.dataset.size),
                  color: sp.dataset.color, bold: sp.dataset.bold === "true", italic: sp.dataset.italic === "true",
                  underline: sp.dataset.underline === "true", strike: sp.dataset.strike === "true",
                  highlight: sp.dataset.highlight || null });
  }

  // ---- the selection in positions, the bar on the passages -----------------------------
  // A position counts the characters of the zone in reading order, a line break counting
  // one. The selection is kept (when the zone loses the focus to a control of the bar)
  // and given back in positions, never as nodes: a zone drawn again keeps the same
  // letters selected. A control of the bar acts on the passages, not on the nodes: they
  // are cut at both positions, the part between takes the formatting, equal neighbours
  // are joined, the zone is drawn again and the selection set back. A word inside a
  // passage, at its start or its end, a selection over several passages: one path.

  function leaves() {
    const out = [];
    const w = document.createTreeWalker(zone.el, NodeFilter.SHOW_ALL, {
      acceptNode: (n) => (n.nodeType === 3 || n.nodeName === "BR" ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP),
    });
    for (let n = w.nextNode(); n; n = w.nextNode()) out.push(n);
    return out;
  }

  const leafWidth = (n) => (n.nodeType === 3 ? n.length : 1);

  function positionOf(node, offset) {
    const before = document.createRange();
    before.setStart(zone.el, 0);
    before.setEnd(node, offset);
    let pos = 0;
    for (const n of leaves()) {
      if (n === node) return pos + offset;
      if (!before.intersectsNode(n)) break;
      pos += leafWidth(n);
    }
    return pos;
  }

  // The DOM point of a position: the start of the next letter (forward), or the end of
  // the previous one.
  function pointAt(pos, forward) {
    let acc = 0;
    for (const n of leaves()) {
      if (n.nodeType === 3 && (pos < acc + n.length || (pos === acc + n.length && !forward))) return [n, pos - acc];
      if (n.nodeType !== 3 && pos <= acc) return [n.parentNode, [...n.parentNode.childNodes].indexOf(n)];
      acc += leafWidth(n);
    }
    return [zone.el, zone.el.childNodes.length];
  }

  function selectionPositions() {
    const sel = window.getSelection();
    if (!sel.rangeCount || !zone.el.contains(sel.anchorNode) || !zone.el.contains(sel.focusNode)) return null;
    const r = sel.getRangeAt(0);
    return { start: positionOf(r.startContainer, r.startOffset), end: positionOf(r.endContainer, r.endOffset) };
  }

  function selectPositions(p) {
    const [sn, so] = pointAt(p.start, p.start !== p.end);
    const [en, eo] = pointAt(p.end, false);
    window.getSelection().setBaseAndExtent(sn, so, en, eo);
  }

  const STYLE_KEYS = ["font_id", "size", "bold", "italic", "underline", "strike", "highlight", "color"];

  // The passages of the zone, as « Valider » reads them (the span's formatting), and its
  // line breaks: {text, style} or {br: true}.
  // Text outside any span (an emptied zone) has the formatting the bar shows, as with adopt().
  function runs() {
    const v = zone.rb.value();
    const loose = { font_id: v.font, font_name: fontNameOf(v.font), size: Number(v.size), bold: !!v.bold,
                    italic: !!v.italic, underline: !!v.underline, strike: !!v.strike, highlight: v.highlight || null,
                    color: (v.color || "").toLowerCase() };
    return leaves().map((n) => {
      if (n.nodeType !== 3) return { br: true };
      const sp = n.parentNode.closest(".e07-span");
      return { text: n.data, style: !sp ? loose : { font_id: sp.dataset.font, font_name: sp.dataset.fontName,
        size: Number(sp.dataset.size), bold: sp.dataset.bold === "true", italic: sp.dataset.italic === "true",
        underline: sp.dataset.underline === "true", strike: sp.dataset.strike === "true",
        highlight: sp.dataset.highlight || null, color: (sp.dataset.color || "").toLowerCase() } };
    });
  }

  function restyle(list, a, b, change) {
    const out = [];
    let pos = 0;
    for (const r of list) {
      if (r.br) { out.push(r); pos += 1; continue; }
      const s = pos, e = pos + r.text.length;
      pos = e;
      const cuts = [s, Math.min(Math.max(a, s), e), Math.min(Math.max(b, s), e), e];
      for (let k = 0; k < 3; k++) {
        const text = r.text.slice(cuts[k] - s, cuts[k + 1] - s);
        if (!text) continue;
        const style = k === 1 ? { ...r.style, ...change } : r.style;
        const last = out[out.length - 1];
        if (last && !last.br && STYLE_KEYS.every((p) => last.style[p] === style[p])) last.text += text;
        else out.push({ text, style });
      }
    }
    return out;
  }

  function draw(list) {
    const sc = scale();
    zone.el.replaceChildren(...list.map((r) => (r.br ? document.createElement("br") : spanEl({ ...r.style, text: r.text }, sc))));
  }

  // Step 28 (B10), one rule for whatever replaces a selection (typing, a composition, a
  // paste, a drop), in a case as in an open block: the text takes the formatting of the
  // first letter replaced, as in Word, whatever the selection mixes and whatever was set on
  // it just before. The zone is drawn again from its passages, the selection cut out and the
  // text put in its place as a passage of that formatting ("\n" a line break), the caret
  // right after it. A selection without any letter (line breaks, marks) is left to the
  // caller (false), as before.
  function replaceSelection(text) {
    const p = selectionPositions();
    if (!p || p.start === p.end || !text) return false;
    const a = Math.min(p.start, p.end), b = Math.max(p.start, p.end);
    const list = runs();
    const part = (lo, hi) => {
      const out = [];
      let pos = 0;
      for (const r of list) {
        if (r.br) { if (pos >= lo && pos < hi) out.push(r); pos += 1; continue; }
        const s = pos;
        pos += r.text.length;
        const t = r.text.slice(Math.max(lo, s) - s, Math.max(Math.min(hi, pos) - s, 0));
        if (t) out.push({ text: t, style: r.style });
      }
      return out;
    };
    const first = part(a, b).find((r) => !r.br && r.text.split(ZWSP).join(""));
    if (!first) return false;
    const inserted = [];
    text.split("\n").forEach((t, i) => {
      if (i) inserted.push({ br: true });
      if (t) inserted.push({ text: t, style: first.style });
    });
    const out = [];
    for (const r of [...part(0, a), ...inserted, ...part(b, Infinity)]) {
      const last = out[out.length - 1];
      if (!r.br && last && !last.br && STYLE_KEYS.every((k) => last.style[k] === r.style[k])) last.text += r.text;
      else out.push(r.br ? r : { text: r.text, style: r.style });
    }
    draw(out);
    const at = a + text.length;
    selectPositions({ start: at, end: at });
    zone.saved = { start: at, end: at };
    showCaret();
    placeZone();
    return true;
  }

  // Text typed outside any span (an emptied zone) takes the style of the caret.
  function adopt() {
    const walker = document.createTreeWalker(zone.el, NodeFilter.SHOW_TEXT);
    const loose = [];
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (!(n.parentNode.closest && n.parentNode.closest(".e07-span"))) loose.push(n);
    }
    const v = zone.rb.value();
    for (const n of loose) {
      const sp = spanEl({ text: "", font_id: v.font, font_name: fontNameOf(v.font), size: v.size, bold: v.bold,
                          italic: v.italic, underline: v.underline, strike: !!v.strike,
                          highlight: v.highlight || null, color: v.color }, scale());
      n.replaceWith(sp);
      sp.appendChild(n);
    }
  }

  // The part the change applies to: the selection of the zone (a button of the bar keeps
  // the focus there; a field may leave the selection in it), or else the one it had when
  // a control of the bar took the focus (zone.saved); without any, the whole block. A
  // caret alone in a zone that has lost the focus is no choice. The selection is set
  // back only into a zone that has the focus: set while a field of the bar has it, it
  // would take the focus from the field, and the next key typed would go to the zone.
  function format(prop, value) {
    if (!zone || zone.composing) return;
    if (prop === "align") { zone.el.style.textAlign = alignCss(value); placeZone(); return; }
    if (prop === "lineHeight") { zone.el.style.lineHeight = String(value || 1); return; }
    const key = { font: "font_id", size: "size", color: "color", bold: "bold", italic: "italic", underline: "underline",
                  strike: "strike", highlight: "highlight" }[prop];
    if (!key || (key === "size" && !(value > 0))) return;
    const change = key === "font_id" ? { font_id: value, font_name: fontNameOf(value) }
      : key === "highlight" ? { highlight: value ? String(value).toLowerCase() : null }
      : { [key]: key === "color" ? String(value).toLowerCase() : value };
    remember(key === "size" || key === "color" ? "format:" + key : null);  // the keys typed into a field: one step
    const focused = zone.el.contains(document.activeElement);
    const live = selectionPositions();
    // a case selected (the focus on the case itself, step 26): its whole text (step 27)
    const whole = !!zone.frame && document.activeElement === zone.frame;
    const p = whole ? null : live && (focused || live.start !== live.end) ? live : zone.saved;
    const list = runs();
    const total = list.reduce((n, r) => n + (r.br ? 1 : r.text.length), 0);
    const chosen = p && p.start !== p.end;
    const a = chosen ? Math.min(p.start, p.end, total) : 0;
    const b = chosen ? Math.min(Math.max(p.start, p.end), total) : total;
    draw(restyle(list, a, b, change));
    if (chosen) zone.saved = { start: a, end: b };
    if (live && focused) selectPositions(live);
    placeZone();
  }

  // ---- the zone's own history ---------------------------------------------------------
  // The bar draws the zone again from its passages: the browser's history, which holds
  // the nodes it typed into, no longer matches the zone. The zone keeps its own: a copy
  // of its passages and of its selection, in positions, taken before each change (one
  // for a run of typing, of deleting, or of one control of the bar), walked by Ctrl+Z,
  // Ctrl+Y, Ctrl+Maj+Z and the browser's own undo and redo.
  // withParagraph (step 24, the format painter): the step also keeps the alignment and the
  // line height of the zone, given back with its passages.
  function remember(kind, withParagraph) {
    if (!zone || (kind && kind === zone.last)) return;
    zone.undo.push({ runs: runs(), sel: selectionPositions(), ...(withParagraph ? { para: paragraph() } : {}) });
    zone.redo = [];
    zone.last = kind;
  }

  function paragraph() {
    const v = zone.rb.value();
    return { align: v.align, lineHeight: Number(v.lineHeight) || 1 };
  }

  function setParagraph(p) {
    zone.rb.set({ align: p.align, lineHeight: p.lineHeight });
    zone.el.style.textAlign = alignCss(p.align);
    zone.el.style.lineHeight = String(p.lineHeight || 1);
    placeZone();
  }

  function travel(back) {
    if (!zone || zone.composing) return;
    const [from, to] = back ? [zone.undo, zone.redo] : [zone.redo, zone.undo];
    const state = from.pop();
    if (!state) return;
    to.push({ runs: runs(), sel: selectionPositions(), ...(state.para ? { para: paragraph() } : {}) });
    zone.last = null;
    draw(state.runs);
    if (state.para) setParagraph(state.para);
    if (state.sel) selectPositions(state.sel);
    zone.saved = state.sel || null;
    showCaret();
    placeZone();
  }

  // ---- reading the passages and writing --------------------------------------------------------

  function passages() {
    adopt();
    const out = [];
    const v = zone.rb.value();
    const push = (text, sp) => {
      const p = sp ? { text, font: sp.dataset.font, size: Number(sp.dataset.size), bold: sp.dataset.bold === "true",
                       italic: sp.dataset.italic === "true", underline: sp.dataset.underline === "true",
                       color: sp.dataset.color }
        : { text, font: v.font, size: v.size, bold: v.bold, italic: v.italic, underline: v.underline, color: v.color };
      // step 45: strike and highlight are sent only when they serve (a text without them is sent as before)
      const strike = sp ? sp.dataset.strike === "true" : !!v.strike;
      const highlight = sp ? sp.dataset.highlight || null : v.highlight || null;
      if (strike) p.strike = true;
      if (highlight) p.highlight = highlight;
      const last = out[out.length - 1];
      if (last && ["font", "size", "bold", "italic", "underline", "strike", "highlight", "color"].every((k) => last[k] === p[k])) last.text += text;
      else out.push(p);
    };
    let lastSpan = null;
    const walk = (node, isFirst) => {
      for (const child of node.childNodes) {
        if (child.nodeType === 3) {
          const sp = child.parentNode.closest(".e07-span");
          lastSpan = sp || lastSpan;
          const text = child.data.replace(/ /g, " ").split(ZWSP).join("");
          if (text) push(text, sp);
        } else if (child.nodeName === "BR") {
          if (child !== node.lastChild || node === zone.el) push("\n", lastSpan);
        } else if (child.nodeName === "DIV" || child.nodeName === "P") {
          if (!isFirst || child !== node.firstChild) push("\n", lastSpan);
          walk(child, false);
        } else {
          walk(child, false);
        }
      }
    };
    walk(zone.el, true);
    // a trailing line break the browser keeps to show the caret is not text
    // (B08: across passages too, a final break of a formatting of its own after a break)
    while (out.length && /\n$/.test(out[out.length - 1].text)) {
      const last = out[out.length - 1];
      last.text = last.text.replace(/\n+$/, "");
      if (!last.text) out.pop();
    }
    return out.filter((p) => p.text.length);
  }

  async function validate() {
    if (!zone || zone.validating) return;  // one write at a time (double click, held Ctrl+Entrée)
    const z = zone;
    const v = z.rb.value();
    const body = { page: z.page, revision: z.revision, mode: z.mode, lines: z.lines.map((l) => l.rect),
                   passages: passages(), align: v.align, line_height: Number(v.lineHeight) || null };
    if (!body.passages.length || !body.passages.some((p) => p.text.trim())) {
      Editor.notify("error", MESSAGES.richtext_empty_text);
      return;
    }
    // an invisible character left (typed: plainText left out the others) is named (07/B25)
    const bad = body.passages.map((p) => p.text).join("").match(REFUSED);
    if (bad) {
      const code = bad[0].codePointAt(0).toString(16).toUpperCase().padStart(4, "0");
      Editor.notify("error", "Le texte contient un caractère invisible non accepté (U+" + code + ")\u00a0: retirez-le.");
      return;
    }
    let result;
    z.validating = true;
    try {
      result = await Editor.api("/api/richtext/write", { json: body, own: true });  // the zone's own « Valider »
    } catch (e) {
      return;  // the zone stays open (message shown by the wrapper)
    } finally {
      z.validating = false;
    }
    if (zone === z) closeZone();
    analysis = null;
    await Editor.refresh();
    Editor.notify("success", z.mode === "ligne" ? "Ligne modifiée." : "Paragraphe modifié.");
    warn(result);
  }

  // « Présentation » covers the panel and its « Valider »: the text changed is written, a zone unchanged
  // closed. True when no zone is open, else a promise of it; refused, the text stays, its reason told.
  function settle() {
    if (!zone) return true;
    return (async () => {
      while (zone && zone.validating) await new Promise((r) => setTimeout(r, 30));
      if (zone && snapshot() === zone.initial) closeZone(); else await validate();
      return !zone;
    })();
  }

  function warn(result) {
    for (const s of result.substitutions || []) {
      Editor.notify("warning", "La police « " + s.original + " » n'a pas toutes ces lettres ou cette variante\u00a0: « " +
        s.font + " » de Windows la remplace.");
    }
    if (result.reduced) {
      Editor.notify("warning", "Le texte ne tenait pas dans la place disponible\u00a0: sa taille a été réduite à " +
        Math.round(result.factor * 100) + "\u00a0%.");
    }
  }
  window.RichTextBar.warn = warn;

  // Step 24: what the format painter (pinceau.js) needs of the open zone.
  // Step 27: the editors of the cases of « Texte » too (editor, cases, within).
  window.RichTextZone = { zone: () => zone, mode: () => mode, runs, restyle, draw, remember, paragraph,
                          setParagraph, selectionPositions, selectPositions, pointAt, showCaret, placeZone,
                          editor, cases: () => [...cases], within, settle, openAt, drop: closeZone };
  told();
})();
