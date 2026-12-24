/*
 * pinceau.js: step 24, the format painter of « Modifier la ligne » and « Modifier le
 * paragraphe » (richtext.js).
 *
 * The button of the panel « Mise en forme » (group Style) copies the formatting at the
 * caret of the open zone: its characters part (font, size, colour, bold, italic,
 * underline of the letter after the caret, or of the first letter of the selection) and
 * its paragraph part (alignment and line height of the zone). A click loads the painter
 * for one application, a double click keeps it loaded. Loaded, a click on a word of the
 * open zone gives it the characters part (the whole word), a drag gives it to the letters
 * chosen, and the zone takes the paragraph part; nothing is written into the PDF before
 * « Valider ». Each application is one step of the zone's history (Ctrl+Z, Ctrl+Y).
 *
 * The painter stays loaded across Valider, Annuler and another block, page or mode; it is
 * released by Échap, a new click on its button, after its one application, and when the
 * tool, the task or the document goes. Ctrl+Maj+C copies at the caret without loading,
 * Ctrl+Maj+V applies the copy to the selection, or to the word at the caret; both keys act
 * only in the open zone.
 *
 * Step 27: the same painter serves each case of « Texte » (overlay.js), an editor of
 * richtext.js (RichTextZone.editor) whose panel gets the button too. There is one copy for
 * « Corriger » and « Texte »; a click on the frame of a case, or the keys on a case
 * selected, act on its whole text. In a case the painter is released when « Texte » is
 * disarmed or the task changes; a font of the document missing from the list of a case
 * falls back to the regular face of its family, or is dropped, with a message.
 */
(function () {
  "use strict";

  const LABEL = "Reproduire la mise en forme (Ctrl+Maj+C, Ctrl+Maj+V)\u00a0; double clic pour l'appliquer plusieurs fois";
  const WAITING = "Pinceau chargé\u00a0: ouvrez un bloc puis cliquez sur un mot";
  const REPLACING = new Set(["/api/document/open-file", "/api/document/open-path", "/api/blank", "/api/document/close",
                             "/api/convert/images-to-pdf"]);
  const LETTER = /[\p{L}\p{N}]/u;
  const JOINER = /['’‐-]/u;

  // the pointer over the open zone: a brush, dark with a white edge on any page
  const BRUSH = "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' fill='none' " +
    "stroke-linecap='round' stroke-linejoin='round'><g stroke='white' stroke-width='4'>%P</g>" +
    "<g stroke='black' stroke-width='1.6'>%P</g></svg>";
  // the drawing H1 of the icon i-brush (index.html, recette 27 point 18)
  const PATHS = "<path d='M2.5 21l4.5-12 4.5 12M4.2 16.8h5.6'/><rect x='13.5' y='2.5' width='8' height='4' rx='1.1'/>" +
    "<path d='M15.5 6.5v1.6h4V6.5'/><rect x='16.6' y='8.1' width='1.8' height='6' rx='.9'/>";
  const style = document.createElement("style");
  // the hot spot is the left foot of the A (2.5, 21), the lowest left point of the drawing, rounded
  // to the whole pixel a cursor takes; the same cursor over an open zone and over a case
  style.textContent = ".e07-zone.e24-loaded, .e27-input.e24-loaded { cursor: url(\"data:image/svg+xml," +
    encodeURIComponent(BRUSH.split("%P").join(PATHS)) + "\") 2 21, copy; }";
  document.head.appendChild(style);

  let copied = null;   // {chars, para}: the formatting copied, kept until the next copy or document
  let loaded = null;   // null, "once" or "kept"
  let scope = null;    // where it was loaded: "corriger" (an open zone) or "ajouter" (a case of « Texte »)
  let pressIn = null;  // {ed, whole, x, y}: the mouse went down in an editor (or on a case's frame), loaded
  let wasArmed = false;  // the tool « Texte » armed at the last state told

  const rt = () => window.RichTextZone;
  const zone = () => (rt() ? rt().zone() : null);
  // Step 27: the editors the painter serves, the open zone of « Corriger » and the cases of
  // « Texte », each one worked on through RichTextZone.within (one mechanism, richtext.js)
  const editors = () => (rt() ? [zone(), ...rt().cases()].filter(Boolean) : []);
  const on = (ed, fn) => rt().within(ed, fn);
  const viewOf = (ed) => (ed.viewOf ? ed.viewOf() : ed.view);
  const textArmed = () => {
    const b = document.getElementById("tool-text");
    return !!b && b.getAttribute("aria-pressed") === "true";
  };

  // ---- copy ------------------------------------------------------------------------------

  // `whole`: a case selected (the focus on the case itself), read at the start of its text
  function copyAt(ed, whole) {
    return on(ed, () => {
      const api = rt();
      // the caret kept as the focus went to the panel (Tab through its fields), never the start of the zone
      const p = whole ? null : api.selectionPositions() || ed.saved;
      if (!p && !ed.frame) return null;
      const at = p ? Math.min(p.start, p.end) : 0;
      let pos = 0, found = null, last = null;
      for (const r of api.runs()) {
        if (r.br) { pos += 1; continue; }
        if (r.text.length) last = r;
        if (at < pos + r.text.length) { found = r; break; }
        pos += r.text.length;
      }
      const r = found || last;  // at the end of the zone, the letter before the caret
      if (!r) return null;
      const s = r.style;
      return { chars: { font_id: s.font_id, font_name: s.font_name, size: s.size, bold: s.bold, italic: s.italic,
                        underline: s.underline, strike: !!s.strike, highlight: s.highlight || null, color: s.color },
               para: api.paragraph() };
    });
  }

  // ---- apply -----------------------------------------------------------------------------

  function text(ed) {
    return on(ed, () => rt().runs().map((r) => (r.br ? "\n" : r.text)).join(""));
  }

  const letter = (t, i) => i >= 0 && i < t.length && LETTER.test(t[i]);

  // The word holding the letter at i: letters and digits, with an apostrophe or a hyphen
  // between two of them; null when i is not a letter.
  function wordAt(t, i) {
    if (!letter(t, i)) return null;
    let a = i, b = i + 1;
    while (letter(t, a - 1) || (JOINER.test(t[a - 1] || "") && letter(t, a - 2))) a -= 1;
    while (letter(t, b) || (JOINER.test(t[b] || "") && letter(t, b + 1))) b += 1;
    return { start: a, end: b };
  }

  // The letter under the pointer: the one after the caret of the click, or the one before.
  function clicked(ed, pos, e) {
    return on(ed, () => {
      for (const i of [pos, pos - 1]) {
        if (i < 0) continue;
        const [node, offset] = rt().pointAt(i, true);
        if (node.nodeType !== 3 || offset >= node.length) continue;
        const r = document.createRange();
        r.setStart(node, offset);
        r.setEnd(node, offset + 1);
        for (const box of r.getClientRects()) {
          if (e.clientX >= box.left - 0.5 && e.clientX <= box.right + 0.5 &&
              e.clientY >= box.top - 0.5 && e.clientY <= box.bottom + 0.5) return i;
        }
      }
      return -1;
    });
  }

  // Step 27, point 16: a case writes only the fonts of its list. A font of the document copied
  // in « Corriger » takes the font of the list of the same name, or else the letters keep their
  // own; the rest of the copy applies, and the user is told.
  // the family of a font name: « ABCDEF+TimesNewRomanPS-BoldMT » and « Times New Roman » alike,
  // « Times-Roman », « Times-BoldItalic » and « Times » alike (B09). A face is a whole suffix after
  // « - » or « , » made only of the words Bold, Italic, Oblique, Regular, Roman, Book (then MT or
  // PS); « Roman » inside a name (Times New Roman) stays, so Times and Times New Roman differ.
  const FACE = /[-,](?:bold|italic|oblique|regular|roman|book)+(?:PSMT|PS|MT)?$/i;
  const family = (name) => String(name || "").replace(/^[A-Z]{6}\+/, "").replace(FACE, "")
    .replace(/(PSMT|PS|MT)$/, "").replace(/[\s_-]/g, "").toLowerCase();
  window.PinceauFamily = family;  // read by the test of the names (test_e27_b09_familles_des_polices)
  function charsFor(ed) {
    const chars = copied.chars;
    if (!ed.fonts || ed.fonts.some((f) => f.id === chars.font_id)) return chars;
    // the regular face of the family first: the bold and the italic of the copy are its own flags
    const named = ed.fonts.filter((f) => family(f.family || f.name) === family(chars.font_name));
    const same = named.find((f) => !f.bold && !f.italic) || named[0];
    const name = String(chars.font_name || "").replace(/^[A-Z]{6}\+/, "");
    if (same) {
      Editor.notify("info", "La police du document « " + name + " » n'est pas disponible pour un texte ajouté\u00a0: " +
        "la police « " + same.name + " » de la liste la remplace.");
      return { ...chars, font_id: same.id, font_name: same.name };
    }
    Editor.notify("info", "La police du document « " + name + " » n'est pas disponible pour un texte ajouté\u00a0: " +
      "les lettres gardent leur police.");
    const rest = { ...chars };
    delete rest.font_id;
    delete rest.font_name;
    return rest;
  }

  function apply(ed, a, b, caret) {
    const chars = charsFor(ed);
    on(ed, () => {
      const api = rt();
      api.remember(null, true);
      api.draw(api.restyle(api.runs(), a, b, chars));
      api.setParagraph(copied.para);
      if (ed.el.contains(document.activeElement)) api.selectPositions(caret ? { start: b, end: b } : { start: a, end: b });
      ed.saved = caret ? { start: b, end: b } : { start: a, end: b };
      ed.last = null;
      api.showCaret();
      api.placeZone();
    });
    if (loaded === "once") release();
  }

  // ---- loading and releasing ---------------------------------------------------------------

  function load(ed, how) {
    const got = copyAt(ed, !!ed.frame && document.activeElement === ed.frame);
    if (!got) return;
    copied = got;
    loaded = how;
    scope = ed.frame ? "ajouter" : "corriger";
    show();
  }

  function release() {
    if (!loaded) return;
    loaded = null;
    scope = null;
    show();
  }

  function show() {
    const z = zone();
    for (const b of document.querySelectorAll(".e24-paint")) b.setAttribute("aria-pressed", String(!!loaded));
    for (const ed of editors()) ed.el.classList.toggle("e24-loaded", !!loaded);
    // the pill of the tool says the painter waits for a block
    const box = document.getElementById("tool-pill");
    const hint = box && !box.hidden && rt() && rt().mode() ? box.querySelector(":scope > span") : null;
    if (hint) {
      const waiting = !!(loaded && scope === "corriger" && !z);
      if (hint.dataset.hint === undefined) hint.dataset.hint = hint.textContent;
      hint.textContent = waiting ? WAITING : hint.dataset.hint;
      box.classList.toggle("e24-waiting", waiting);  // read whole: on two lines if need be
    }
  }

  function makeButton() {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "e07-toggle e24-paint";
    b.setAttribute("aria-label", LABEL);
    b.title = LABEL;
    if (Editor.icon) b.appendChild(Editor.icon("brush"));
    b.addEventListener("mousedown", (e) => e.preventDefault());  // keep the selection of the zone
    // a double click is two clicks then a dblclick: the second click (detail 2) keeps it loaded;
    // Entrée and Espace click with detail 0, as a single click
    b.addEventListener("click", (e) => {
      const ed = editors().find((x) => { const v = viewOf(x); return v && v.body.contains(b); });
      if (!ed) return;
      if (e.detail >= 2) load(ed, "kept");
      else if (loaded) release();
      else load(ed, "once");
    });
    return b;
  }

  // ---- the zone, the case, the tool, the task, the document --------------------------------

  document.addEventListener("richtext:state", () => {
    const api = rt();
    if (!api) return;
    const armed = textArmed();
    if (scope === "corriger" && !api.mode()) release();
    if (scope === "ajouter" && wasArmed && !armed) release();  // the tool « Texte » left
    wasArmed = armed;
    // the button in the group Style of each panel view of an editor, after Souligné
    for (const ed of editors()) {
      const v = viewOf(ed);
      if (!v || v.body.querySelector(".e24-paint")) continue;
      const group = v.body.querySelector('.segb[aria-label="Style"]');
      (group || v.body).appendChild(makeButton());
    }
    show();
  });

  // the task left: the painter of « Corriger » or of « Ajouter » released
  Editor.on("task", () => {
    const task = Editor.currentTask ? Editor.currentTask() : null;
    if (scope && task !== scope) release();
  });
  Editor.on("change", (state) => { if (!state.doc) { copied = null; release(); } });
  Editor.watchCalls({ after: (path) => { if (REPLACING.has(path)) { copied = null; release(); } } });

  // ---- mouse and keys ----------------------------------------------------------------------

  document.addEventListener("mousedown", (e) => {
    pressIn = null;
    if (!loaded || !copied || e.button !== 0) return;
    const ed = editors().find((x) => x.el.contains(e.target));
    if (ed) { pressIn = { ed, x: e.clientX, y: e.clientY }; return; }
    // the frame of a case (its edge, its grip): the copy on its whole text
    const framed = rt().cases().find((x) => x.frame.contains(e.target));
    if (framed && !e.target.closest("button")) pressIn = { ed: framed, whole: true, x: e.clientX, y: e.clientY };
  }, true);

  let painted = null;   // the editor the last click painted
  document.addEventListener("mouseup", (e) => {
    const press = pressIn;
    pressIn = null;
    const before = painted;
    painted = null;
    // a gesture given up by the finger bridge (a second finger came, step 72) is no click: it
    // applies nothing and the painter stays loaded
    if (e.noTap) return;
    if (!press || !loaded || !copied || !editors().includes(press.ed)) return;
    const ed = press.ed;
    // the second click of a double click, on what the first one just painted: once is enough
    // (24/B05); a drag from it still paints what it selects, and after a first click that only
    // opened the block it paints its word
    const second = e.detail === 2 && Math.hypot(e.clientX - press.x, e.clientY - press.y) <= 3;
    if (second && before === ed) return;
    if (press.whole) {
      // a drag of the grip moves the case, it applies nothing
      if (Math.hypot(e.clientX - press.x, e.clientY - press.y) > 3) return;
      apply(ed, 0, text(ed).length, false);
      painted = ed;
      return;
    }
    const p = on(ed, () => rt().selectionPositions());
    if (!p) return;
    if (p.start !== p.end && !second) { apply(ed, Math.min(p.start, p.end), Math.max(p.start, p.end), false); return; }
    // the double click selected its word, the space after it left out; a click put the caret alone
    const w = wordAt(text(ed), p.start !== p.end ? Math.min(p.start, p.end) : clicked(ed, p.start, e));
    if (!w) return;  // a space or a lone punctuation: nothing, still loaded
    apply(ed, w.start, w.end, true);
    painted = ed;
  }, true);

  document.addEventListener("keydown", (e) => {
    const api = rt();
    if (!api || e.isComposing || document.querySelector("dialog[open]")) return;
    if (e.key === "Escape" && loaded) {
      // Échap releases the painter first: the zone or the case and its text, or the tool, stay
      e.preventDefault();
      e.stopImmediatePropagation();
      release();
      return;
    }
    if (!(e.ctrlKey || e.metaKey) || !e.shiftKey || e.altKey) return;
    const k = e.key.toLowerCase();
    if (k !== "c" && k !== "v") return;
    // only in an editor, or on a case selected (the focus on the case itself)
    const ed = editors().find((x) => x.el.contains(e.target) || x.frame === e.target);
    if (!ed) return;
    // never the paste of the clipboard (Ctrl+Maj+V) nor the tools of WebView2 (Ctrl+Maj+C)
    e.preventDefault();
    e.stopImmediatePropagation();
    const whole = ed.frame === e.target;
    if (k === "c") { copied = copyAt(ed, whole) || copied; return; }
    if (!copied) return;
    if (whole) { apply(ed, 0, text(ed).length, false); return; }
    const p = on(ed, () => rt().selectionPositions());
    if (!p) return;
    if (p.start !== p.end) { apply(ed, Math.min(p.start, p.end), Math.max(p.start, p.end), false); return; }
    const t = text(ed);
    const w = wordAt(t, p.start) || wordAt(t, p.start - 1);
    if (w) apply(ed, w.start, w.end, true);
  }, true);
})();
