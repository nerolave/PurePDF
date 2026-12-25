/*
 * overlay.js: step 03, write over the PDF: free text, signature image, AcroForm.
 *
 * Uses only the Editor API of core.js. A block (text or image) floats over
 * #page-image inside #viewer before anything is written; its place is kept in
 * points of the DISPLAYED page and turned into points of the unrotated page by
 * the derotation matrix of the page when it is validated. One block of a
 * signature at a time; a change of document (any new revision) closes it without
 * writing, a change of the current page does not: the block stays on its own page
 * and is written there. The cases of « Texte » are many and stay open across pages
 * and revisions (step 21, part text below).
 * Error codes of /api/overlay/ are handled here (MESSAGES of core.js is not
 * edited), their French message shown by Editor.notify.
 *
 * Public entry of step 08, for the signature field of a form:
 *   window.EditorSignature.open({page, rect})
 *       page: page number (0 based); rect: [x0, y0, x1, y1] in points of the
 *       UNROTATED page. Shows that page, opens the window « Signature » (tabs
 *       Image, Dessiner, Saisir son nom) and fits the chosen signature in rect,
 *       still movable and resizable before « Valider ». Resolves to true once
 *       the window is open, false when no document is open or the input is wrong.
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);

  const MESSAGES = {
    invalid_input: "Cette action n'a pas abouti. Réessayez.",
    unknown_font: "Police inconnue\u00a0: choisissez une police de la liste.",
    // step 27: a run of a case that names a font of the document (textlayer.py)
    richtext_unknown_font: "Cette police est propre au document\u00a0: elle n'est pas disponible pour un texte ajouté. Choisissez une police de la liste.",
    empty_text: "Le texte est vide\u00a0: saisissez-le avant de valider.",
    text_too_long: "Le texte est trop long\u00a0: raccourcissez-le.",
    right_to_left: "Les écritures de droite à gauche (hébreu, arabe) ne sont pas prises en charge\u00a0: retirez ces lettres.",
    // the code of « Corriger le texte » (textedit.py), here without the newline it accepts (B80)
    textedit_control_char: "Le texte contient un caractère invisible (marque de sens d'écriture, espace sans largeur…)\u00a0: retirez-le.",
    size_out_of_range: "La taille doit être comprise entre 2 et 144 points.",
    bad_color: "Couleur non reconnue\u00a0: choisissez-en une autre.",
    out_of_page: "Cliquez à l'intérieur de la page.",
    image_too_large: "L'image dépasse 20 Mo\u00a0: choisissez une image plus légère.",
    not_image: "Ce fichier n'est pas une image PNG ou JPEG lisible.",
    image_too_many_pixels: "Cette image a trop de pixels (plus de 40 millions)\u00a0: réduisez-la avant de l'ajouter.",
    stale_document: "Le document a changé entre-temps\u00a0: saisissez de nouveau cette valeur.",
    unknown_image: "L'image n'est plus disponible\u00a0: choisissez-la de nouveau.",
    unknown_field: "Ce champ n'existe pas sur cette page.",
    field_readonly: "Ce champ est en lecture seule.",
    field_no_appearance: "Ce PDF ne permet pas de cocher cette case\u00a0: cochez-la avec l'outil « Cocher ».",
    invalid_value: "Ce champ n'accepte pas cette saisie.",
    empty_name: "Le nom est vide\u00a0: saisissez-le avant de valider.",
    name_too_long: "Le nom est trop long (120 caractères au plus).",
    not_png: "Le dessin n'a pas pu être ajouté\u00a0: tracez-le de nouveau.",
    not_transparent: "Le dessin n'a pas pu être ajouté\u00a0: tracez-le de nouveau.",
    textlayer_unknown: "Ce texte n'est plus sur la page.",
    // step 28: a text of the tool Texte some letters of which would be written off the page,
    // whatever the side (a page turned, a text moved up or to the left)
    textlayer_off_page: "Le texte sortirait de la page\u00a0: réduisez-le (taille ou longueur) ou déplacez-le pour qu'il tienne dans la page.",
    // a formatted text of /api/textlayer/ is checked by richtext.py (step 07): its codes, the
    // phrases of richtext.js
    richtext_bad_request: "Cette modification n'a pas abouti. Réessayez.",
    richtext_text_too_long: "Le texte dépasse 5 000 caractères\u00a0: raccourcissez-le.",
    richtext_right_to_left: "Les écritures de droite à gauche (hébreu, arabe) ne sont pas prises en charge\u00a0: retirez ces lettres.",
    richtext_control_char: "Le texte contient un caractère invisible non accepté\u00a0: retirez-le.",
    richtext_bad_line_height: "L'interligne doit être compris entre 0,5 et 5.",
    richtext_bad_highlight: "Couleur de surlignage non reconnue\u00a0: choisissez-en une autre.",
    richtext_glyph_missing: "Aucune police installée n'a certains caractères de ce texte\u00a0: retirez-les.",
  };
  // What a paste brings into a case loses its invisible marks by plainText of richtext.js (B90,
  // step 27: the field of a case is the editor of richtext.js).
  // The invisible character a refusal names (B90), by its code U+XXXX the engine gives.
  const MARKS = { "0009": "tabulation", "00AD": "trait d'union conditionnel", "200B": "espace sans largeur",
                  "200C": "antiliant sans largeur", "200D": "liant sans largeur",
                  "FEFF": "espace insécable sans largeur" };
  for (const code of ["061C", "200E", "200F", "202A", "202B", "202C", "202D", "202E",
                      "2066", "2067", "2068", "2069"]) MARKS[code] = "marque de sens d'écriture";

  // The formats a field of the PDF carries (AFNumber_Format, AFDate_FormatEx, AFSpecial_Format),
  // applied by the engine without running any script: a refusal shows the form expected.
  function formatMessage(data) {
    if (data.format === "date") {
      const pattern = String(data.pattern || "dd/mm/yyyy").replace(/d/g, "j").replace(/y/g, "a");
      return "Cette date n'est pas valide\u00a0: saisissez une date qui existe, sous la forme " + pattern + " (par exemple "
        + pattern.replace(/jj/g, "14").replace(/mm/g, "07").replace(/aaaa/g, "2026").replace(/aa/g, "26")
        + ").";
    }
    if (data.format === "number") {
      // the example and the decimal mark come from the style of the field (B06): 1,234.50 or 1 234,50
      const decimals = Math.max(0, Math.min(Number(data.decimals) || 0, 10));
      const example = typeof data.example === "string" && data.example
        ? data.example : "1 234" + (decimals ? "," + "5000".slice(0, decimals) : "");
      const mark = data.point === "." ? "un point" : "une virgule";
      return "Ce champ attend un nombre\u00a0: saisissez des chiffres" + (decimals ? ", avec " + mark + " pour les décimales" : "")
        + " (par exemple " + example + ").";
    }
    if (data.format === "zip") return "Ce champ attend un code postal de cinq chiffres (par exemple 75001).";
    return MESSAGES.invalid_value;
  }

  function messageFor(e, path) {
    if (e.code === "textedit_control_char" && e.data && /^[0-9A-F]{4,6}$/.test(e.data.char || "")) {
      const name = MARKS[e.data.char];
      return "Le texte contient un caractère invisible (" + (name ? name + ", " : "") + "U+" +
        e.data.char + ")\u00a0: retirez-le.";
    }
    if (e.code === "unsupported_chars") {
      // a font of the PDF standard (Helvetica, Times, Courier) is told of the fonts of Windows;
      // a font of Windows, Arial included, of another font that has them (03/B21)
      const standard = !!(fonts && fonts.some((f) => f.standard && f.name === e.data.font));
      return "La police « " + (e.data.font || "") + " » n'a pas ces caractères\u00a0: " +
        (e.data.chars || "") + (standard ? ". Retirez-les, ou choisissez une police de Windows comme Arial."
          : ". Retirez-les, ou choisissez une autre police qui les a.");
    }
    // a value refused by the format of its field (step 30): the form expected, with an example
    if (e.code === "field_format") return formatMessage(e.data || {});
    // the bound of a drawn signature is the one of the drawing, not of the images (08/B01)
    if (e.code === "image_too_large" && (path === "/api/overlay/signature-drawing" || path === DATE_PATH)) {
      return path === DATE_PATH ? "La date dépasse 4 Mo\u00a0: récrivez-la plus simplement."
        : "Le dessin dépasse 4 Mo\u00a0: effacez-le et tracez une signature plus simple.";
    }
    return MESSAGES[e.code];
  }

  async function call(path, opts = {}) {
    try {
      return await Editor.api(path, { ...opts, handle: [...Object.keys(MESSAGES), "unsupported_chars", "field_format"] });
    } catch (e) {
      const text = messageFor(e, path);
      if (text) Editor.notify("error", text);
      throw e;
    }
  }

  const style = document.createElement("style");
  style.textContent = `
    .e03-block { position: absolute; z-index: 5; text-align: left; }
    .e03-block .e27-input { display: block; margin: 0; padding: 0 4px 0 0; border: 0; width: max-content;
      outline: 1px dashed var(--accent); background: var(--doc-block-bg); overflow: hidden;
      white-space: pre; min-width: 60px; box-sizing: border-box; cursor: text; }
    .e03-grip { position: absolute; bottom: 100%; left: -1px; padding: 1px 8px; font-size: 12px;
      background: var(--accent-fill); color: var(--accent-on); cursor: move; user-select: none; border-radius: 3px 3px 0 0; }
    .e03-bar { position: absolute; top: 100%; left: 0; margin-top: 4px; display: flex; gap: 6px;
      align-items: center; padding: 4px 6px; background: var(--float); border: 0;
      border-radius: var(--r); box-shadow: var(--float-shadow); white-space: nowrap; font-size: 13px;
      flex-wrap: wrap; box-sizing: border-box; }
    .e03-bar label { display: flex; gap: 4px; align-items: center; }
    .e03-bar select { max-width: 14em; }
    .e03-bar input[type=number] { width: 4.5em; }
    .e03-image img { display: block; width: 100%; height: 100%; cursor: move; user-select: none;
      outline: 1px dashed var(--accent); }
    /* one row of buttons, however narrow the block */
    .e03-image .e03-bar { width: max-content; }
    .e03-image .e03-bar button { padding: 0 12px; }
    .e03-resize { position: absolute; right: -6px; bottom: -6px; width: 12px; height: 12px;
      background: var(--accent); border: 2px solid var(--page); cursor: nwse-resize; }
    button.e03-armed { background: var(--accent-fill); color: var(--accent-on); }
    .e03-form .e03-ro { color: var(--muted); font-size: 12px; }
    .e03-warning { background: var(--warn-bg); color: var(--warn); padding: 4px 6px; border-radius: 3px; }
    .e03-form .e03-sign { cursor: default; }
    .e03-form .e03-sign-state { display: inline-block; padding: 2px 8px; border-radius: var(--r); font-size: 12px;
      color: var(--muted); box-shadow: inset 0 0 0 1px var(--line-strong); }
    .e03-form .e03-sign-state.is-signed { color: var(--ok); }
  `;
  document.head.appendChild(style);

  // ---- geometry --------------------------------------------------------------

  function currentPage() {
    const doc = Editor.state.doc;
    return doc ? doc.pages[Editor.state.page] : null;
  }

  function scale() {
    const page = currentPage();
    return $("page-image").getBoundingClientRect().width / page.width;
  }

  // Displayed (rotated) page points -> unrotated page points.
  function toUnrotated(page, x, y) {
    const [a, b, c, d, e, f] = page.derotation;
    return [a * x + c * y + e, b * x + d * y + f];
  }

  // Unrotated page points -> displayed page points (inverse of the derotation).
  function toShown(page, x, y) {
    const [a, b, c, d, e, f] = page.derotation;
    const det = a * d - b * c;
    const u = x - e, v = y - f;
    return [(d * u - c * v) / det, (a * v - b * u) / det];
  }

  // ---- the floating block ----------------------------------------------------
  //
  // `blocks` holds the blocks of a signature or an image that wait for their « Valider »: one (step
  // 03, 08), or the signature and the date laid by one gesture (step 96), each moved, resized,
  // validated and given up alone. `block` is the one in front: the last laid or touched, which
  // Échap and Ctrl+Entrée act on. The cases of « Texte », many at a time, are the list `cases` of
  // the part text below (step 21).

  const DATE_PATH = "/api/signature-gardee/date/poser";
  const blocks = [];
  let block = null;  // {kind, el, page, revision, x, y, w, h, ...} x, y, w, h in displayed points

  // The block stays on its own page (`block.page`) whatever page is the current one (a scroll
  // that settles on another row changes it): its place and its scale are read on the slot of
  // its page in the column, which has the box of the image of that page.
  function blockPage(b = block) {
    const doc = Editor.state.doc;
    return doc && b ? doc.pages[b.page] : null;
  }

  function blockBox(b = block) {
    if (!b) return null;
    return document.querySelector('.page-slot[data-page="' + b.page + '"]') ||
      (b.page === Editor.state.page ? $("page-image") : null);
  }

  function blockScale(b = block) {
    const box = blockBox(b), page = blockPage(b);
    return box && page ? box.getBoundingClientRect().width / page.width : 0;
  }

  function placeBlock(b = block) {
    if (!b) return;
    const img = blockBox(b);
    const s = blockScale(b);
    b.el.hidden = !s;
    if (!s) return;
    b.el.style.left = img.offsetLeft + b.x * s + "px";
    b.el.style.top = img.offsetTop + b.y * s + "px";
    b.el.style.width = b.w * s + "px";
    b.el.style.height = b.h * s + "px";
    if (b.onPlace) b.onPlace();
    placeBar(b);
  }

  // `b` in front of the other block, whose bar it may cover.
  function raise(b) {
    if (!blocks.includes(b)) return;
    block = b;
    for (const other of blocks) other.el.classList.toggle("is-front", other === b);
  }

  // The bar of the block (Valider, Annuler...) stays inside the visible part of
  // the viewer wherever the block is: shifted left, or put above the block when
  // it would go below the viewer. The block itself never moves.
  function placeBar(b = block) {
    if (!b || b.view || b.el.hidden || b.bar.hidden) return;
    const bar = b.bar;
    const viewer = $("viewer");
    const v = viewer.getBoundingClientRect();
    const left = v.left + viewer.clientLeft + 4, top = v.top + viewer.clientTop + 4;
    const right = left + viewer.clientWidth - 8, bottom = top + viewer.clientHeight - 8;
    bar.style.maxWidth = viewer.clientWidth - 8 + "px";
    bar.style.transform = "";
    const r = bar.getBoundingClientRect();
    const dx = Math.max(Math.min(0, right - r.right), left - r.left);
    let dy = 0;
    if (r.bottom > bottom) {
      const above = b.el.querySelector(".e03-grip").getBoundingClientRect().top - 4 - r.height;
      dy = (above >= top ? above : bottom - r.height) - r.top;
    }
    dy = Math.max(dy, top - r.top);
    bar.style.transform = "translate(" + dx + "px, " + dy + "px)";
  }

  function closeBlock(b = block) {
    if (!blocks.includes(b)) return;
    blocks.splice(blocks.indexOf(b), 1);
    b.el.remove();
    if (block === b) {
      block = null;
      if (blocks.length) raise(blocks[blocks.length - 1]);
    }
    syncPill();
  }

  function closeBlocks() {
    for (const b of [...blocks]) closeBlock(b);
  }

  // The pill of what waits on the page (recette point 8): its Quitter gives up every block.
  let pill = null;
  function syncPill() {
    if (pill) Editor.hideToolPill(pill);
    pill = null;
    if (!blocks.length) return;
    const pair = blocks.length > 1;
    pill = Editor.showToolPill({ name: pair ? "Signature et date" : blocks[0].name,
      hint: pair ? "Glissez chacune à sa place, puis cliquez sur « Valider » sous chacune"
        : "Glissez-la à sa place, puis cliquez sur « Valider »",
      icon: blocks[0].plain ? "image" : "sign", escape: false, onQuit: closeBlocks });
  }

  // Step 57, point 5 (48 B12): « Annuler » (its button, Ctrl+Z) with a block still pending takes
  // back the last gesture, the laying of that block: the block goes, nothing of the document is
  // undone. The rule holds for every block (a signature drawn, typed or kept, a date, an image),
  // all made by signatureBlock; a signature and a date laid together go together (step 96). These listeners are registered before any other of
  // this script, in the capture of the document: they run before the history of core.js.
  function dropPendingBlock(e) {
    if (!block || document.querySelector("dialog[open]")) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const what = blocks.length > 1 ? "de la signature et de la date" : block.what;
    closeBlocks();
    Editor.notify("info", "Pose " + what + " abandonnée\u00a0: rien n'a été annulé dans le document.");
  }
  document.addEventListener("click", (e) => {
    if (e.target.closest && e.target.closest("#btn-undo")) dropPendingBlock(e);
  }, true);
  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.key.toLowerCase() !== "z") return;
    const t = e.target;
    // a text being typed keeps its own Ctrl+Z (the name of « Saisir son nom », a field)
    if (t && (t.isContentEditable || t.tagName === "TEXTAREA" ||
              (t.tagName === "INPUT" && !/^(checkbox|radio|button|submit|reset|image|file|color|range)$/.test(t.type)))) return;
    dropPendingBlock(e);
  }, true);

  function clamp(value, low, high) {
    return Math.min(Math.max(value, low), Math.max(low, high));
  }

  function dragWith(b, target, onMove) {
    target.addEventListener("mousedown", (start) => {
      if (start.button !== 0) return;
      start.preventDefault();
      let lastX = start.clientX, lastY = start.clientY;
      // the place and size at the press, given back whole to a gesture given up (step 72)
      const kept = { x: b.x, y: b.y, w: b.w, h: b.h };
      const move = (e) => {
        const s = blockScale(b);
        if (!s) return;
        onMove((e.clientX - lastX) / s, (e.clientY - lastY) / s);
        lastX = e.clientX;
        lastY = e.clientY;
        placeBlock(b);
      };
      const up = (e) => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        // a gesture given up by the finger bridge (a second finger came, step 72): the block goes
        // back to where it was, by its place kept at the press, never by the replay of the way back
        if (e.noTap && blocks.includes(b)) {
          Object.assign(b, kept);
          placeBlock(b);
        }
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    });
  }

  function moveBy(b, dx, dy) {
    const page = blockPage(b);
    b.x = clamp(b.x + dx, 0, page.width - (b.w || 1));
    b.y = clamp(b.y + dy, 0, page.height - (b.h || 1));
  }

  // `beside`: the block joins the one that waits (the date of a signature), else it takes its place.
  function newBlock(kind, x, y, beside = false) {
    if (!beside) closeBlocks();
    const el = document.createElement("div");
    el.className = "e03-block e03-" + kind;
    el.setAttribute("role", "group");
    const grip = document.createElement("div");
    grip.className = "e03-grip";
    grip.textContent = "Déplacer";
    grip.title = "Glisser pour déplacer le bloc";
    el.appendChild(grip);
    const bar = document.createElement("div");
    bar.className = "e03-bar";
    el.appendChild(bar);
    $("viewer").appendChild(el);
    const b = { kind, el, bar, page: Editor.state.page, revision: Editor.state.doc.revision, x, y };
    blocks.push(b);
    for (const type of ["mousedown", "focusin"]) el.addEventListener(type, () => raise(b), true);
    raise(b);
    dragWith(b, grip, (dx, dy) => moveBy(b, dx, dy));
    return b;
  }

  function addButtons(b, onOk) {
    const ok = document.createElement("button");
    ok.type = "button";
    ok.textContent = "Valider";
    ok.title = "Valider (Ctrl+Entrée)";
    ok.addEventListener("click", onOk);
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.textContent = "Annuler";
    cancel.title = "Annuler (Échap)";
    cancel.addEventListener("click", () => closeBlock(b));
    b.bar.append(ok, cancel);
    b.validate = onOk;
  }

  // The keys of the block of a signature or an image (the cases of « Texte » have their own).
  document.addEventListener("keydown", (e) => {
    if (!block || document.querySelector("dialog[open]")) return;
    if (e.key === "Escape") {
      e.preventDefault();
      closeBlock();
    } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      block.validate();
    }
  });

  function typingIn(t) {
    return !!t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable);
  }

  // a text read by the OCR (ocr.js) moves nothing: the block goes on at the new revision
  document.addEventListener("ocr-read", (e) => {
    if (block && block.revision === e.detail.from) block.revision = e.detail.to;
  });

  // Another current page keeps the block, on its own page (a scroll settling on another row is
  // no reason to lose a signature drawn); another document or another revision closes it.
  Editor.on("change", (state) => {
    for (const b of [...blocks]) {
      if (!state.doc || state.doc.revision !== b.revision || b.page >= state.doc.page_count) closeBlock(b);
      else placeBlock(b);
    }
  });
  window.addEventListener("resize", () => blocks.forEach((b) => placeBlock(b)));
  $("viewer").addEventListener("scroll", () => blocks.forEach((b) => placeBar(b)));

  // A write that moves no page (a field, the block next to it, a save) gave the revision `revision`:
  // the signatures that wait stay, and at a save an image too (`all`).
  function keepWaiting(revision, all = false) {
    for (const b of blocks) {
      // a second write may be answered before the page is refreshed after the first: the last one counts
      if (all || !b.plain) b.revision = Math.max(b.revision, revision);
    }
  }

  // Step 96: « Enregistrer » changes nothing on the page: what waits there is not lost by it.
  Editor.watchCalls({ after(path, opts, data) {
    if (path === "/api/document/save" && data && Number.isInteger(data.revision)) keepWaiting(data.revision, true);
  } });

  // ---- text ------------------------------------------------------------------
  //
  // Step 21: the cases of « Texte » are many (`cases`). Each one has its page (`page`, its rank in
  // the document, kept by followPages below when pages move), its anchor (`ux`, `uy`: the top left
  // corner of its text in points of the UNROTATED page; `rot`: the rotation of the page the text
  // is laid for), its own formatting (its RichTextBar), the text of the editor it reopens (`edit`)
  // and the cover of the old drawing of that text (`cover`). A case is never closed by a change of
  // page, of task, of revision or by another tool: only by its « Valider », « Annuler »,
  // « Supprimer », Échap in it, the question of the texts in progress, or the removal of its page.
  // It is shown on its page when that page is the current one, in the task Ajouter or with
  // « Texte » armed. The panel shows the formatting of the active case (`active`).

  let fonts = null;
  const choice = { font: "helv", size: 12, color: "#000000", bold: false, italic: false, underline: false,
                   strike: false, highlight: null, align: "gauche", lineHeight: 1 };
  let armed = false;
  const cases = [];
  let active = null;
  let caseSerial = 0;  // data-case of each case element, never reused

  async function loadFonts() {
    if (!fonts) fonts = (await call("/api/overlay/fonts")).fonts;
    return fonts;
  }

  function fontOf(id) {
    return fonts.find((f) => f.id === id) || fonts[0];
  }

  function cssFamily(font) {
    if (font.id === "helv") return "Helvetica, Arial, sans-serif";
    if (font.id === "tiro") return "'Times New Roman', Times, serif";
    if (font.id === "cour") return "'Courier New', Courier, monospace";
    return "'" + font.family.replace(/'/g, "") + "', sans-serif";
  }

  // Step 27: the field of a case is the rich editor of richtext.js (RichTextZone.editor): each
  // passage drawn with its own formatting (its spans), the field itself with the first passage's
  // font and size (the line box of the text) and the paragraph part of the case.
  function styleText(c) {
    const el = c.ed.el;
    const spans = [...el.querySelectorAll(".e07-span")];
    const d = spans.length ? spans[0].dataset : null;
    const font = fontOf(d ? d.font : c.font.value);
    const s = scale();
    const rich = c.rich.value();
    el.style.fontFamily = cssFamily(font);
    el.style.textAlign = { centre: "center", droite: "right", justifie: "justify" }[rich.align] || "left";
    const size = Number(d ? d.size : c.size.value) || 12;
    el.style.fontSize = size * s + "px";
    // the step between the lines of what « Valider » writes (03/B06): the writer of step 07 (a
    // formatted block, or several passages) steps by the line height times the size; PyMuPDF (a
    // plain block) by the ascender less the descender, or by 1.2 when that does not exceed the size
    const h = font.ascender - font.descender;
    const kinds = new Set(spans.map((x) => [x.dataset.font, x.dataset.size, x.dataset.color, x.dataset.bold,
                                            x.dataset.italic, x.dataset.underline, x.dataset.strike,
                                            x.dataset.highlight].join("|")));
    const one = d ? { bold: d.bold === "true", italic: d.italic === "true", underline: d.underline === "true",
                      strike: d.strike === "true", highlight: d.highlight || null } : rich;
    const formatted = kinds.size > 1 || window.RichTextBar.formatted({ ...one, align: rich.align, lineHeight: rich.lineHeight });
    const step = formatted ? Number(rich.lineHeight) || 1 : (h > 1 ? h : 1.2);
    el.style.lineHeight = String(step);
    // the first line stays where it is written: the half leading the step adds is taken back
    el.style.marginTop = ((h - step) / 2) * size * s + "px";
    el.style.minHeight = step * size * s + "px";
    el.style.color = d ? d.color : c.color.value;  // the caret of an empty field
    c.ed.restyle();
  }

  let textPill = null;  // the pill of the armed tool Texte (Editor.showToolPill)

  function setArmed(value) {
    armed = value;
    if (!armed && mentionText) {  // step 48, « Mes mentions »: the tool let go lets go of the mention
      mentionText = null;
      document.dispatchEvent(new CustomEvent("texte:mention"));
    }
    textButton.classList.toggle("e03-armed", armed);
    textButton.setAttribute("aria-pressed", armed ? "true" : "false");
    // the pill of the tool (recette point 8): Quitter and Échap disarm it
    if (armed && !textPill) {
      textPill = Editor.showToolPill({ name: "Texte", hint: "Cliquez sur la page à l'endroit du texte",
        icon: "text", onQuit: () => setArmed(false) });
    } else if (!armed && textPill) {
      Editor.hideToolPill(textPill);
      textPill = null;
    }
    placeCases();
    told();
  }

  // The cases and the frames are seen in the task Ajouter, or while « Texte » is armed (point 6).
  function shownNow() {
    return !!Editor.state.doc && (armed || Editor.currentTask() === "ajouter");
  }

  // Where the case is drawn on its page now: its anchor on the displayed (turned) page, and the
  // turn of the case when the page was turned after the text was laid (as B02 of step 19).
  function caseGeometry(c) {
    const page = Editor.state.doc.pages[c.page];
    const [x, y] = toShown(page, c.ux, c.uy);
    const turn = (((page.rotation || 0) - c.rot) % 360 + 360) % 360;
    return { page, x, y, turn };
  }

  function placeCase(c) {
    const doc = Editor.state.doc;
    const shown = shownNow() && !!doc && c.page === Editor.state.page && c.page < doc.page_count;
    c.el.hidden = !shown;
    if (c.cover) c.cover.hidden = !shown;
    if (!shown) return;
    const { x, y, turn } = caseGeometry(c);
    const img = $("page-image");
    const s = scale();
    c.el.style.left = img.offsetLeft + x * s + "px";
    c.el.style.top = img.offsetTop + y * s + "px";
    c.el.style.transform = turn ? "rotate(" + turn + "deg)" : "";
    c.el.style.transformOrigin = turn ? "0 0" : "";
    if (c.font) styleText(c);
    if (c.edit) {
      // the cover of the old drawing is read again for each revision and zoom (point 14)
      const key = doc.revision + ":" + s.toFixed(4);
      if (c.coverKey !== key) { c.coverKey = key; coverOld(c); }
    }
    placeCover(c);
    placeBar(c);
  }

  function placeCases() {
    for (const c of cases) placeCase(c);
    // a case hidden (another page, another task) is no longer the active one: the panel, its
    // « Valider » and Ctrl+Entrée never act on a case out of sight (B03)
    if (active && active.el.hidden) deactivate();
    placeFrames();
  }

  // No case is the active one any more; its view in the panel closes, the case stays open
  function deactivate() {
    const c = active;
    setActive(null);
    if (c && c.view) {
      const view = c.view;
      c.view = null;
      view.close();
    }
  }

  // The one place that sets the active case (B03, B04 of step 21): the case pressed, typed into
  // or given the focus (a click, Tab, Shift+Tab), the case shown again after a question; none once
  // it is closed or hidden. The panel shows its formatting (activate), « Valider », Ctrl+Entrée,
  // « Annuler », Échap, « Supprimer » and Suppr act on it alone, and it alone wears e21-active.
  function setActive(c) {
    active = c && cases.indexOf(c) >= 0 ? c : null;
    for (const x of cases) x.el.classList.toggle("e21-active", x === active);
  }

  function closeCase(c) {
    const i = cases.indexOf(c);
    if (i < 0) return;
    cases.splice(i, 1);
    if (active === c) setActive(null);
    if (c.ed) c.ed.drop();
    c.el.remove();
    if (c.cover) c.cover.remove();
    if (c.view) {
      const view = c.view;
      c.view = null;
      view.close();
    }
    placeFrames();  // a text of the editor reopened gets its blue frame back
    told();
  }

  function closeAllCases() {
    for (const c of cases.slice()) closeCase(c);
  }

  function newCase(pageNo, ux, uy, rot) {
    const el = document.createElement("div");
    el.className = "e03-block e03-text e21-case";
    el.setAttribute("role", "group");
    el.setAttribute("aria-label", "Bloc de texte");
    el.dataset.case = String(++caseSerial);
    // step 26: the case itself takes the focus by a click on its frame (selected), out of the
    // order of Tab, which still enters its field
    el.tabIndex = -1;
    const grip = document.createElement("div");
    grip.className = "e03-grip";
    grip.textContent = "Déplacer";
    grip.title = "Glisser pour déplacer le bloc";
    el.appendChild(grip);
    const bar = document.createElement("div");
    bar.className = "e03-bar";
    el.appendChild(bar);
    $("viewer").appendChild(el);
    const c = { kind: "text", el, bar, page: pageNo, ux, uy, rot };
    cases.push(c);
    // the grip moves the case on its displayed page, bounded to the page as before
    grip.addEventListener("mousedown", (start) => {
      if (start.button !== 0) return;
      start.preventDefault();
      let lastX = start.clientX, lastY = start.clientY;
      const kept = [c.ux, c.uy];   // the place at the press, given back to a gesture given up
      const move = (e) => {
        if (!Editor.state.doc || cases.indexOf(c) < 0) return;
        const s = scale();
        const g = caseGeometry(c);
        const x = clamp(g.x + (e.clientX - lastX) / s, 0, g.page.width - 1);
        const y = clamp(g.y + (e.clientY - lastY) / s, 0, g.page.height - 1);
        [c.ux, c.uy] = toUnrotated(g.page, x, y);
        lastX = e.clientX;
        lastY = e.clientY;
        placeCase(c);
      };
      const up = (e) => {
        document.removeEventListener("mousemove", move);
        document.removeEventListener("mouseup", up);
        // a gesture given up by the finger bridge (a second finger came, step 72): the case goes
        // back to where it was, by its place kept at the press, never by the replay of the way back
        if (e.noTap && cases.indexOf(c) >= 0) {
          [c.ux, c.uy] = kept;
          placeCase(c);
        }
      };
      document.addEventListener("mousemove", move);
      document.addEventListener("mouseup", up);
    });
    return c;
  }

  // `obj`: a text of the editor (step 19, /api/textlayer/list) whose case is reopened, filled
  // with its content and settings; without it, a new text at `point`, or the new case `back`
  // removed by Suppr and given back by Ctrl+Z (step 26: what textBody read of it), only while
  // still() says the document is the same and unchanged (B07)
  async function openText(point, obj, back, still) {
    await loadFonts();
    const doc = Editor.state.doc;
    if (!doc) return null;
    const pageNo = obj ? obj.page : back ? back.page : point.page;
    const page = doc.pages[pageNo];
    if (!page) return null;
    // a case given back on another page than the one shown: the view goes to its page first, as
    // the thumbnail does, so that it is never given back out of sight (B04)
    if (back && !(await waitForPage(pageNo))) return null;
    if (back && still && !still()) return null;
    const s = obj ? obj.settings : back || null;
    // the passages of the text reopened (step 27: settings.runs, one for a text of version 1)
    const runs = !s ? [] : s.runs && s.runs.length ? s.runs
      : [{ text: s.text, font: s.font, size: s.size, color: s.color, bold: s.bold, italic: s.italic, underline: s.underline,
          strike: !!s.strike, highlight: s.highlight || null }];
    const first = runs[0];
    const start = s ? { ...choice, font: first.font, size: first.size, color: first.color, bold: !!first.bold,
                        italic: !!first.italic, underline: !!first.underline, strike: !!first.strike,
                        highlight: first.highlight || null, align: s.align, lineHeight: s.line_height }
      : choice;
    const c = s ? newCase(pageNo, s.x, s.y, s.rotation || 0) : newCase(pageNo, point.x, point.y, page.rotation || 0);
    if (obj) {
      c.edit = obj;
      c.el.classList.add("e19-editing");
      if (obj.missing_font) {
        const warning = document.createElement("div");
        warning.className = "e03-warning e19-missing";
        warning.setAttribute("role", "status");
        warning.textContent = "La police « " + obj.missing_font + " » n'est pas installée sur ce PC\u00a0: " +
          "la police par défaut la remplace.";
        c.el.insertBefore(warning, c.bar);
      }
    }
    // Step 27: the field is rich, served by the editing mechanism of richtext.js (the one of the
    // open block of « Corriger »): passages of their own formatting, its own history, the paste in
    // plain text without invisible marks (B90), Entrée a new line, Ctrl+G, Ctrl+I, Ctrl+U.
    const rich = window.RichTextBar.create({ fonts: fonts.map((f) => ({ id: f.id, name: f.name })),
      value: { ...start, font: fontOf(start.font).id },
      onChange: (prop, value) => { c.ed.format(prop, value); placeCase(c); } });
    c.ed = window.RichTextZone.editor({ label: "Texte à ajouter", rb: rich, fonts, frame: c.el, viewOf: () => c.view,
      family: (id) => { const f = fonts.find((x) => x.id === id); return f && { css: cssFamily(f), bold: f.bold, italic: f.italic }; },
      place: () => placeCase(c) });
    const area = c.ed.el;
    c.el.insertBefore(area, c.bar);
    c.ed.fill(runs.map((r) => ({ ...r, font: fontOf(r.font).id, font_name: fontOf(r.font).name })));
    c.rich = rich;
    c.font = rich.font;
    c.size = rich.size;
    c.color = rich.color;
    c.bar.hidden = true;
    // the formatting lives in the panel (step 09, recette point 9): it never covers the page;
    // refused by the view in place (its text kept), the new case does not stay (B43)
    if (!activate(c)) { closeCase(c); return null; }
    // the case pressed with the mouse or typed into becomes the active one: its formatting
    // comes back in the panel, by the same guard as the rail (B42): the view of another tool
    // with a modified text (a zone of Corriger, a chosen word) asks first; refused, the press or
    // the typing is not done. The focus that only walks through the case by Tab asks nothing (B45).
    c.el.addEventListener("mousedown", (e) => { if (e.button === 0) activate(c, e); }, true);
    c.el.addEventListener("beforeinput", (e) => { if (area.contains(e.target)) activate(c, e); }, true);
    // a text typed, pasted or dropped since « Annuler » gave the case back: « Rétablir » no longer
    // removes it (26/B08); heard before the editor takes the event over, after a refusal of activate
    for (const type of ["beforeinput", "paste", "drop"]) {
      c.el.addEventListener(type, (e) => {
        if (area.contains(e.target) && !e.defaultPrevented) Editor.clearClientRedo();
      }, true);
    }
    // Step 26: a click on the frame (its edge, its grip « Déplacer ») selects the case: the focus
    // on the case itself, out of its field. The grip keeps its drag (its mousedown keeps the
    // focus where it is, so it is given here). Refused by the view of another tool, nothing.
    c.el.addEventListener("mousedown", (e) => {
      if (e.button !== 0 || area.contains(e.target) || typingIn(e.target) || e.target.closest("button")) return;
      if (e.defaultPrevented || cases.indexOf(c) < 0 || active !== c) return;
      c.el.focus({ preventScroll: true });
    }, true);
    // the case selected: the formatting acts on its whole text, never on the last selection of its
    // field (step 27, point 1)
    c.el.addEventListener("focus", () => { c.ed.saved = null; });
    // The focus that enters the case (Tab, Shift+Tab) makes it the active one, its formatting in
    // the panel when the panel shows no view or the view of another case (B03). The focus alone
    // asks nothing (B45 of step 09): over the view of another tool, that view stays.
    c.el.addEventListener("focusin", () => {
      if (cases.indexOf(c) < 0 || (active === c && c.view)) return;
      const slot = $("panel-slot");
      const foreign = !!slot && !slot.hidden && !cases.some((x) => x.view);
      if (c.view || foreign) setActive(c);
      else activate(c);
    });
    // Point 13 of step 21: Ctrl+Z and Ctrl+Y in the field undo and redo in this field alone: the
    // history of the editor (richtext.js), a step for a run of typing and for each change of
    // formatting (step 27, point 7).
    // Échap in the case closes it alone, Ctrl+Entrée validates it alone (point 3); the pill of
    // the tool does not see that Échap
    c.el.addEventListener("keydown", (e) => {
      if (document.querySelector("dialog[open]")) return;
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        leaveCase(c);
      } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        e.stopPropagation();
        validateText(c);
      } else if (e.key === "Delete" && e.target === c.el && active === c
                 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
        // step 26: Suppr on the case selected (the focus on the case itself, never in a field)
        e.preventDefault();
        e.stopPropagation();
        removeCase(c);
      }
    });
    placeCase(c);
    // the text retouched was clicked where it is shown: the view does not scroll to its case (B02);
    // a case given back comes back selected, the focus on the case itself, so that Suppr and
    // Ctrl+Y both act on it at once (B03), scrolled into sight when it is not (B04)
    if (back) c.el.focus();
    else c.ed.end(obj ? { preventScroll: true } : undefined);
    placeFrames();
    return c;
  }

  // The case becomes the active one: its formatting in the panel. False when the view of another
  // tool in the panel kept its place (its question refused).
  function activate(c, e) {
    if (cases.indexOf(c) < 0) return false;
    if (c.view || !window.RichTextBar) { setActive(c); return true; }
    // refused, the press or the typing is not done and the active case does not change
    if (Editor.mayLeaveView && !Editor.mayLeaveView()) {
      if (e) e.preventDefault();
      return false;
    }
    showTextView(c);
    if (c.view) setActive(c);
    return !!c.view;
  }

  function deleteButton(c) {
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn e19-delete";
    del.textContent = "Supprimer";
    del.title = "Supprimer ce texte (Suppr)";
    del.addEventListener("click", () => deleteText(c));
    return del;
  }

  function showTextView(c) {
    c.view = window.RichTextBar.panel({ rb: c.rich, task: "ajouter",
      hint: (c.edit ? "Texte à retoucher, page " : "Texte ajouté, page ") + (c.page + 1),
      extra: c.edit ? [deleteButton(c)] : [], deleteKey: true,
      onOk: () => validateText(c),
      // « Annuler » of the panel and Échap in it close this case alone (point 3)
      onCancel: () => leaveCase(c),
      // the view ends otherwise (another task, another tool, another case): the case stays on
      // its page with its text and settings, its formatting back when it is used again (point 7)
      onBack: () => { c.view = null; } });
    told();
  }

  // Step 27: the format painter (pinceau.js) is told of each view of a case, of each case closed
  // and of the tool armed or not, as richtext.js tells it of its zones.
  function told() {
    document.dispatchEvent(new CustomEvent("richtext:state"));
  }

  // Step 19: « Valider » makes a text of the editor (/api/textlayer/add), an object of its own in
  // the PDF that stays editable (drawn by the writer of step 03, or of step 07 for bold, italic,
  // underline, an alignment or a line height). The case of such a text, reopened, replaces it
  // (edit), or only moves it when the position alone changed (move); nothing changed, nothing is
  // written.
  // What « Valider » would write for the case `c`, and, for a text of the editor reopened,
  // whether its settings (same) or its place (moved) differ from the text as it was.
  // Step 27: the passages of the field, in order (`runs`, sent when there are several); the
  // fields of the top are those of the first passage, as the engine reads them.
  const RUN_KEYS = ["text", "font", "size", "color", "bold", "italic", "underline", "strike", "highlight"];
  function sameValue(a, b, key) {
    if (typeof a === "number" || typeof b === "number") return Math.abs(Number(a) - Number(b)) < 1e-9;
    if (typeof a === "boolean" || typeof b === "boolean") return !!a === !!b;
    return key === "color" ? String(a).toLowerCase() === String(b).toLowerCase() : a === b;
  }
  // the colour of a passage that names none: the default colour of a typed text (data, not drawing)
  const TEXT_DEFAULT = { color: "#000000" };
  // B08: the canonical form of passages, the one « Valider » compares. A line break draws nothing
  // and the writer never reads its formatting (an empty line has the body size), and the field
  // reads a break with the passage before it: each "\n" takes the formatting of the letter before
  // it (the first letter for leading breaks), final breaks go (the field holds none), then
  // neighbours of the same formatting are joined. Any letter, space included, keeps its own.
  function canonical(runs) {
    const style = (r) => RUN_KEYS.slice(1).map((k) => k === "size" ? Number(r[k])
      : k === "color" ? String(r[k] || TEXT_DEFAULT.color).toLowerCase()
      : ["bold", "italic", "underline", "strike"].includes(k) ? !!r[k]
      : k === "highlight" ? (r[k] ? String(r[k]).toLowerCase() : null) : r[k]);
    const chars = [];
    for (const r of runs) for (const ch of String(r.text || "")) chars.push([ch, style(r)]);
    while (chars.length && chars[chars.length - 1][0] === "\n") chars.pop();
    const firstLetter = chars.find((c) => c[0] !== "\n");
    let before = firstLetter ? firstLetter[1] : null;
    for (const c of chars) {
      if (c[0] === "\n") c[1] = before;
      else before = c[1];
    }
    const out = [];
    for (const [ch, st] of chars) {
      const last = out[out.length - 1];
      if (last && last.style.every((v, i) => sameValue(v, st[i], RUN_KEYS[i + 1]))) last.text += ch;
      else out.push({ text: ch, style: st });
    }
    return out;
  }
  function sameRuns(a, b) {
    const x = canonical(a), y = canonical(b);
    return x.length === y.length && x.every((r, i) => r.text === y[i].text &&
      r.style.every((v, j) => sameValue(v, y[i].style[j], RUN_KEYS[j + 1])));
  }
  function textBody(c) {
    const rich = c.rich.value();
    const list = c.ed.passages().map((p) => ({ text: p.text, font: p.font, size: Number(p.size),
      color: String(p.color || TEXT_DEFAULT.color).toLowerCase(), bold: !!p.bold, italic: !!p.italic, underline: !!p.underline,
      ...(p.strike ? { strike: true } : {}), ...(p.highlight ? { highlight: String(p.highlight).toLowerCase() } : {}) }));
    const first = list[0] || { text: "", font: c.font.value, size: Number(c.size.value), color: c.color.value,
                               bold: !!rich.bold, italic: !!rich.italic, underline: !!rich.underline,
                               ...(rich.strike ? { strike: true } : {}),
                               ...(rich.highlight ? { highlight: rich.highlight } : {}) };
    const json = { page: c.page, x: c.ux, y: c.uy, text: list.map((p) => p.text).join(""), font: first.font,
                   size: first.size, color: first.color, bold: first.bold, italic: first.italic,
                   underline: first.underline, strike: !!first.strike, highlight: first.highlight || null,
                   align: rich.align, line_height: Number(rich.lineHeight) || 1,
                   rotation: c.rot };
    if (list.length > 1) json.runs = list;
    let same = false, moved = false;
    if (c.edit) {
      const s = c.edit.settings;
      const was = s.runs && s.runs.length ? s.runs : [s];
      const now = list.length ? list : [first];
      same = sameRuns(was, now) && sameValue(s.align, json.align) && sameValue(s.line_height, json.line_height);
      moved = Math.abs(s.x - c.ux) > 0.01 || Math.abs(s.y - c.uy) > 0.01;
    }
    return { json, rich, same, moved };
  }

  // A case in progress (« en attente », step 20 and 21): its text would be lost: a new text typed
  // (not blank), or a text of the editor reopened whose text, settings or place changed. A case
  // opened and left as it was is not one: it closes without a question.
  function pendingCase(c) {
    if (!c || cases.indexOf(c) < 0 || !c.ed || !c.font) return false;
    if (!c.edit) return !!textBody(c).json.text.trim();
    const { same, moved } = textBody(c);
    return !same || moved;
  }

  // Resolves to true when the case is closed (written, or nothing to write), false when it
  // stays open (a refusal of the engine: an empty text, a size out of bounds).
  async function validateText(c) {
    if (cases.indexOf(c) < 0) return true;
    if (c.validating) return false;
    const { json, rich, same, moved } = textBody(c);
    let path = "/api/textlayer/add", done = "Texte ajouté.";
    if (c.edit) {
      if (same && !moved && !c.edit.missing_font) { closeCase(c); return true; }
      json.id = c.edit.id;
      delete json.rotation;  // a text replaced keeps the rotation it was laid for
      [path, done] = same ? ["/api/textlayer/move", "Texte déplacé."] : ["/api/textlayer/edit", "Texte modifié."];
    }
    let result = null;
    c.validating = true;
    try {
      result = await call(path, { json, own: true });  // the case's own « Valider » (step 20)
    } catch (e) {
      // step 28: a text only moved by its grip that would leave the page goes back to its place
      // before the drag, as in the PDF, its case still open
      if (e && e.code === "textlayer_off_page" && path === "/api/textlayer/move" && cases.indexOf(c) >= 0) {
        [c.ux, c.uy] = [c.edit.settings.x, c.edit.settings.y];
        placeCase(c);
      }
      // 28/B01: refused by « Valider » of the panel, the focus goes back into the field of the
      // case still open, so that the keys typed next correct the text at once
      if (cases.indexOf(c) >= 0 && !c.el.contains(document.activeElement)) c.ed.end({ preventScroll: true });
      return false;  // the case stays open to correct the text
    } finally {
      c.validating = false;
    }
    // Step 48: the next case takes the style of the first word of this one (json: its first
    // passage), whatever the other passages are; step 45: strike and highlight mark a passage,
    // they are not carried to the next case (the colour of the highlight is, by the palette)
    Object.assign(choice, { font: json.font, size: json.size, color: json.color, bold: !!json.bold,
                            italic: !!json.italic, underline: !!json.underline });
    if (rich) Object.assign(choice, { align: rich.align, lineHeight: rich.lineHeight });
    // step 48: mentions.js keeps font, size and colour across launches (style_texte.json)
    document.dispatchEvent(new CustomEvent("texte:style"));
    closeCase(c);
    await Editor.refresh();
    Editor.notify("success", done);
    if (result && window.RichTextBar && window.RichTextBar.warn) window.RichTextBar.warn(result);
    return true;
  }

  async function deleteText(c) {
    if (cases.indexOf(c) < 0 || !c.edit || c.deleting) return;
    c.deleting = true;
    try {
      await call("/api/textlayer/delete", { json: { page: c.edit.page, id: c.edit.id }, own: true });
    } catch (e) {
      c.deleting = false;
      return;
    }
    closeCase(c);
    await Editor.refresh();
    Editor.notify("success", "Texte supprimé.");
  }

  // Step 26: Suppr on the case selected. A text of the editor reopened is removed from the PDF as
  // by « Supprimer » (step 19); a new case closes with its text, nothing written, and Ctrl+Z or
  // « Annuler » gives it back while the document has not changed (Editor.clientStep of core.js),
  // then Ctrl+Y removes it again. Several cases removed in a row come back one by one (B05).
  function removeCase(c) {
    if (cases.indexOf(c) < 0 || c.validating) return;
    if (c.edit) { deleteText(c); return; }
    Editor.clientStep(dropCase(c));
  }

  // Échap or « Annuler » of the panel: the case closes; a new one that holds a text comes back by
  // « Annuler », as after Suppr (26/B09).
  function leaveCase(c) {
    if (cases.indexOf(c) < 0) return;
    if (c.edit || c.validating || !textBody(c).json.text.trim()) closeCase(c);
    else Editor.clientStep(dropCase(c, true));
  }

  // Closes the new case `c` and resolves to the step that gives it back, whose own inverse
  // removes it again; a case given back is shown on its page and selected (B03, B04). Not given
  // back (the view of another tool kept its place), the step stays (false).
  function dropCase(c, quiet) {
    const back = textBody(c).json;
    closeCase(c);
    if (!quiet) Editor.notify("success", "Texte supprimé.");
    const label = "Suppression du texte";  // named by the tooltips of « Annuler » and « Rétablir »
    const giveBack = async (still) => {
      const again = await openText(null, null, back, still);
      if (!again) return false;
      const removeAgain = async () => (cases.indexOf(again) < 0 || again.validating ? null : dropCase(again));
      return Object.assign(removeAgain, { label });
    };
    return Object.assign(giveBack, { label });
  }

  // Ctrl+Entrée outside a field acts on the active case (point 3); Suppr acts only on the case
  // selected, by the keydown of the case itself (step 26)
  document.addEventListener("keydown", (e) => {
    if (block || !active || active.el.hidden || document.querySelector("dialog[open]")) return;
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      validateText(active);
    }
  });

  // « Texte » arms the tool; it stays armed until « Quitter » of its pill, Échap outside a case
  // or another tool (point 1): a click on its button while armed keeps it armed.
  const textButton = Editor.registerTool({ id: "text", label: "Texte", group: "ajouter", onClick: () => {
    if (!Editor.state.doc) return;
    if (!armed) setArmed(true);  // what to do is said by the pill of the tool (setArmed), not by a message
  }});
  textButton.title = "Ajouter du texte\u00a0: cliquez ensuite sur la page";

  // A click on a text of the editor reopens it (or makes its case the active one); with
  // « Texte » armed, a click elsewhere lays a new case; the cases already laid stay (point 1, 4).
  Editor.onPageClick((point) => {
    if (block) return;
    const hit = gesturesOn() ? layerHit(point) : null;
    if (!armed && !hit) {
      // step 26: a click on the page away from any case and any text makes no case the active
      // one; the cases stay open with their text and settings
      if (active) deactivate();
      return;
    }
    // the view in the panel (a chosen word, a zone of Corriger) is asked first (B43):
    // refused, the tool stays armed and the click does nothing
    if (Editor.mayLeaveView && !Editor.mayLeaveView()) return;
    hideHover();
    // step 48, « Mes mentions » (mentions.js): the mention armed fills the new case, as if typed;
    // a function gives its text at this click (the date of the day, computed at the laying)
    const armedText = hit ? null : mentionText;
    const mention = typeof armedText === "function" ? armedText() : armedText;
    if (armedText) mentionText = null;
    if (mention) {
      const pg = Editor.state.doc.pages[point.page];
      openText(null, null, { page: point.page, x: point.x, y: point.y, rotation: (pg && pg.rotation) || 0,
        text: mention, font: choice.font, size: choice.size, color: choice.color, bold: choice.bold,
        italic: choice.italic, underline: choice.underline, align: choice.align, line_height: choice.lineHeight })
        .then((c) => { if (c) c.ed.end(); document.dispatchEvent(new CustomEvent("texte:mention")); }).catch(() => {});
      return;
    }
    openText(point, hit).catch(() => {});
  });

  // Step 48, « Mes mentions » (mentions.js): the style of the next case (`choice`, kept across
  // launches by that script) and the mention armed, laid by the next click on the page as a case
  // in progress. arm(text) takes a text, or a function that gives it at the click (null: nothing).
  let mentionText = null;
  window.EditorTexte = {
    choice,
    ready: loadFonts,   // to be awaited once before face()
    // how a plain text of this style is drawn: its family, and the step between two of its lines as
    // « Valider » writes them (03/B06)
    face(style) {
      const font = fontOf(style.font), h = font.ascender - font.descender;
      const formatted = window.RichTextBar.formatted({ bold: !!style.bold, italic: !!style.italic,
        underline: !!style.underline, strike: !!style.strike, highlight: style.highlight || null,
        align: style.align, lineHeight: style.lineHeight });
      return { family: cssFamily(font), step: formatted ? Number(style.lineHeight) || 1 : (h > 1 ? h : 1.2) };
    },
    arm(text) {
      if (!Editor.state.doc) return false;
      if (typeof text !== "function" && (typeof text !== "string" || !text.trim())) return false;
      if (!armed) setArmed(true);
      mentionText = armed ? text : null;
      return !!mentionText;
    },
    armed: () => (typeof mentionText === "function" ? mentionText() : mentionText),
  };

  // ---- the question of the texts in progress (step 21, points 8 to 10) ------------------------
  //
  // Asked by Editor.mayApplyTexts (core.js) when the document is saved, the window closed or the
  // document replaced. « Oui » validates each case in progress as its « Valider » does (a refusal
  // stops the gesture: the case stays, its page shown, the focus in its field); « Non » drops
  // them (a text reopened stays as it was); « Annuler », when offered, or Échap does nothing.
  // The cases that are not in progress close without a question.

  function pagesWords(numbers) {
    const list = numbers.map((n) => String(n + 1));
    if (list.length === 1) return "page " + list[0];
    return "pages " + list.slice(0, -1).join(", ") + " et " + list[list.length - 1];
  }

  async function showCase(c) {
    if (cases.indexOf(c) < 0) return;
    if (Editor.state.page !== c.page) await waitForPage(c.page);
    if (cases.indexOf(c) < 0) return;
    placeCase(c);
    activate(c);
    const back = () => {
      if (cases.indexOf(c) < 0 || !c.ed.el.isConnected) return;
      c.ed.end({ preventScroll: true });
    };
    back();
    setTimeout(back, 0);  // after the dialog gave the focus back to where it was
  }

  async function askPending({ cancel } = {}) {
    const waiting = cases.filter(pendingCase).sort((a, b) => a.page - b.page);
    if (!waiting.length) { closeAllCases(); return true; }
    const dialog = $("input-dialog");
    if (!dialog || dialog.open) return false;
    const pages = [...new Set(waiting.map((c) => c.page))];
    // one text is spoken of in the singular, its title too (B05 of step 21, RT3 of step 23)
    $("input-title").textContent = waiting.length > 1 ? "Appliquer les textes en attente\u00a0?" : "Appliquer le texte en attente\u00a0?";
    $("input-text").textContent = (waiting.length > 1
      ? waiting.length + " textes sont en attente, " + pagesWords(pages) + ". « Oui » les valide, « Non » les abandonne."
      : "1 texte est en attente, " + pagesWords(pages) + ". « Oui » le valide, « Non » l'abandonne.");
    const cancelButton = dialog.querySelector('button[value="cancel"]');
    if (cancelButton) cancelButton.hidden = !cancel;
    dialog.returnValue = "";
    const answer = await new Promise((resolve) => {
      dialog.addEventListener("close", () => resolve(dialog.returnValue), { once: true });
      dialog.showModal();
    });
    if (cancelButton) cancelButton.hidden = false;
    if (answer === "yes") {
      for (const c of waiting) {
        if (cases.indexOf(c) < 0) continue;
        if (!(await validateText(c))) { await showCase(c); return false; }
      }
      closeAllCases();
      return true;
    }
    if (answer === "no") { closeAllCases(); return true; }
    // « Annuler » or Échap: nothing changes, the focus back in the active case
    if (active) showCase(active);
    return false;
  }

  if (Editor.holdTexts) Editor.holdTexts({ ask: askPending, pending: () => cases.some(pendingCase) });

  // ---- the page of each case (step 21, points 11 to 13) ------------------------------------------
  //
  // The one place that keeps the rank of the page of each case: every call that changes the pages
  // is watched (Editor.watchCalls of core.js). An operation of pages done (rotate, delete, move,
  // insert, merge) gives the new rank of each old page; it is kept with its inverse, so that
  // « Annuler » and « Rétablir » of that operation move the cases back and forth the same way. A
  // gesture that would remove a page bearing cases asks before (point 12); refused, it is not done.
  // When the move of the pages cannot be known (an operation not seen), the cases are closed after
  // a question rather than left on another page than theirs.

  const PAGE_PATHS = { "/api/pages/rotate": "rotate", "/api/pages/delete": "delete", "/api/pages/move": "move",
                       "/api/pages/insert": "insert", "/api/pages/merge": "merge" };
  const PAGE_OPS = new Set(Object.values(PAGE_PATHS));
  const REPLACING = new Set(["/api/document/open-file", "/api/document/open-path", "/api/blank", "/api/document/close",
                             "/api/convert/images-to-pdf"]);
  const undoPages = [];  // {name, fwd, back}: the operations of pages done, the last one at the end
  const redoPages = [];
  const callsSeen = new WeakMap();  // the opts of a call -> what before() learnt for after()

  function callBody(opts) {
    if (opts.json && typeof opts.json === "object") return opts.json;
    if (opts.form && typeof opts.form.get === "function") {
      try { return JSON.parse(opts.form.get("options") || "{}"); } catch (e) { return {}; }
    }
    return {};
  }

  function orderMap(count, order) {
    const fwd = new Array(count).fill(-1);
    order.forEach((old, i) => { fwd[old] = i; });
    return fwd;
  }

  // The new rank of each old page (-1: removed) for an operation of pages, null when unknown.
  function forward(name, body, count, data) {
    const ids = [...Array(count).keys()];
    if (name === "rotate" || name === "merge") return ids;  // a merge appends its pages at the end
    if (name === "delete") {
      const gone = new Set(Array.isArray(body.pages) ? body.pages : []);
      return orderMap(count, ids.filter((i) => !gone.has(i)));
    }
    if (name === "move") {
      if (!Array.isArray(body.pages) || !Number.isInteger(body.before)) return null;
      const moved = [...new Set(body.pages)].sort((a, b) => a - b);
      const rest = ids.filter((i) => !moved.includes(i));
      const at = rest.filter((i) => i < body.before).length;
      return orderMap(count, [...rest.slice(0, at), ...moved, ...rest.slice(at)]);
    }
    if (name === "insert") {
      const added = data ? data.added : null;
      if (!Number.isInteger(added) || !Number.isInteger(body.after)) return null;
      return ids.map((i) => (i <= body.after ? i : i + added));
    }
    return null;
  }

  function inverse(fwd, countAfter) {
    const back = new Array(countAfter).fill(-1);
    fwd.forEach((n, i) => { if (n >= 0 && n < countAfter) back[n] = i; });
    return back;
  }

  function goneCases(map) {
    return cases.filter((c) => !(c.page < map.length && map[c.page] >= 0));
  }

  // Point 12: the question before a gesture that removes pages bearing open cases.
  function mayRemove(map, gesture) {
    const gone = goneCases(map);
    if (!gone.length) return true;
    const pages = [...new Set(gone.map((c) => c.page))].sort((a, b) => a - b);
    const each = pages.map((p) => {
      const n = gone.filter((c) => c.page === p).length;
      return "page " + (p + 1) + "\u00a0: " + n + (n > 1 ? " zones" : " zone");
    }).join(", ");
    return window.confirm(gesture + "\u00a0: " + (gone.length > 1
      ? gone.length + " zones de texte ouvertes disparaîtront avec leur page (" + each + ")."
      : "1 zone de texte ouverte disparaîtra avec sa page (" + each + ").") + " Continuer\u00a0?");
  }

  function applyMap(map) {
    for (const c of cases.slice()) {
      const n = c.page < map.length ? map[c.page] : -1;
      if (n < 0) { closeCase(c); continue; }
      c.page = n;
      if (c.edit) c.edit = { ...c.edit, page: n };
    }
  }

  const HISTORY_WORDS = { undo: "« Annuler »", redo: "« Rétablir »" };
  const OP_WORDS = { rotate: "la rotation des pages", delete: "la suppression des pages", move: "le déplacement des pages",
                     insert: "l'insertion des pages", merge: "la fusion des documents" };

  Editor.watchCalls({
    before(path, opts) {
      const doc = Editor.state.doc;
      if (!doc) return true;
      const name = PAGE_PATHS[path];
      if (name) {
        const body = callBody(opts);
        callsSeen.set(opts, { name, body, count: doc.page_count, revision: doc.revision });
        if (name === "delete" && cases.length) {
          const fwd = forward(name, body, doc.page_count, null);
          return mayRemove(fwd, "Supprimer des pages");
        }
        return true;
      }
      if (path !== "/api/document/undo" && path !== "/api/document/redo") return true;
      const what = path.endsWith("/undo") ? "undo" : "redo";
      const opName = what === "undo" ? doc.undo_name : doc.redo_name;
      if (!PAGE_OPS.has(opName)) return true;  // not an operation of pages: every page keeps its rank
      const stack = what === "undo" ? undoPages : redoPages;
      const rec = stack.length && stack[stack.length - 1].name === opName ? stack[stack.length - 1] : null;
      let map = rec ? (what === "undo" ? rec.back : rec.fwd) : null;
      if (map && map.length !== doc.page_count) map = null;
      callsSeen.set(opts, { history: what, rec, map });
      if (!cases.length) return true;
      const gesture = HISTORY_WORDS[what] + " " + OP_WORDS[opName];
      if (map) return mayRemove(map, gesture);
      // hypothesis of prudence: where each page goes is not known, the cases do not follow
      return window.confirm(gesture + "\u00a0: les zones de texte ouvertes ne peuvent pas suivre leur page et " +
        "seront fermées, leur texte perdu. Continuer\u00a0?");
    },
    after(path, opts, data) {
      if (REPLACING.has(path)) {
        // another document: no case of the old one stays (point 10)
        closeAllCases();
        undoPages.length = 0;
        redoPages.length = 0;
        return;
      }
      const seen = callsSeen.get(opts);
      if (!seen) return;
      callsSeen.delete(opts);
      if (seen.name) {
        const count = data && Number.isInteger(data.page_count) ? data.page_count : null;
        // nothing was done (a move in place)
        if (data && (data.moved === false || data.revision === seen.revision)) return;
        const fwd = count === null ? null : forward(seen.name, seen.body, seen.count, data);
        if (!fwd) {
          closeAllCases();
          undoPages.length = 0;
          redoPages.length = 0;
          return;
        }
        applyMap(fwd);
        undoPages.push({ name: seen.name, fwd, back: inverse(fwd, count) });
        redoPages.length = 0;
        return;
      }
      if (seen.history) {
        if (!seen.map) {
          closeAllCases();
          undoPages.length = 0;
          redoPages.length = 0;
          return;
        }
        applyMap(seen.map);
        if (seen.history === "undo") redoPages.push(undoPages.pop());
        else undoPages.push(redoPages.pop());
      }
    },
  });

  // ---- texts of the editor (step 19) ---------------------------------------------
  //
  // The texts made by « Valider » stay objects of their own in the PDF (app/engine/textlayer.py).
  // The gestures of retouching (hover, click, drag) are on when the tool Texte is armed and when
  // no tool is armed (no pill of a tool shown); another tool armed keeps its own meaning. The
  // list of the texts of the whole document is read again at every new revision.

  let layer = { revision: null, objects: [] };
  let layerRequest = 0;

  async function loadLayer() {
    const doc = Editor.state.doc;
    if (!doc) { layer = { revision: null, objects: [] }; placeFrames(); return; }
    if (layer.revision === doc.revision) return;
    const mine = ++layerRequest;
    let data;
    try {
      data = await Editor.api("/api/textlayer/list", { json: {}, quiet: true });
    } catch (e) {
      return;
    }
    if (mine !== layerRequest || !Editor.state.doc || data.revision !== Editor.state.doc.revision) return;
    layer = { revision: data.revision, objects: data.objects.filter((o) => o.editable) };
    syncEdits();
    placeCases();
    rehover();
  }

  // Point 13: a text reopened that « Annuler » or « Rétablir » took out of the document leaves its
  // case open as a new text (« Valider » adds it); one still there is read again as it is now.
  function syncEdits() {
    for (const c of cases) {
      if (!c.edit) continue;
      const now = layer.objects.find((o) => o.id === c.edit.id);
      if (now) {
        c.edit = now;
        c.page = now.page;
        continue;
      }
      c.edit = null;
      c.el.classList.remove("e19-editing");
      const warning = c.el.querySelector(".e19-missing");
      if (warning) warning.remove();
      if (c.cover) { c.cover.remove(); c.cover = null; }
      c.coverKey = null;
      if (c.view) {
        const view = c.view;
        c.view = null;
        view.close();
        if (active === c) activate(c);
      }
    }
  }

  function reopened(id) {
    return cases.some((c) => c.edit && c.edit.id === id);
  }

  function gesturesOn() {
    if (!Editor.state.doc || block || document.querySelector("dialog[open]")) return false;
    const pillBox = $("tool-pill");
    return armed || !pillBox || pillBox.hidden;
  }

  // The rectangle of a text on the displayed (turned) page, in points.
  function shownRect(page, rect) {
    const xs = [], ys = [];
    for (const [ux, uy] of [[rect[0], rect[1]], [rect[2], rect[1]], [rect[0], rect[3]], [rect[2], rect[3]]]) {
      const [sx, sy] = toShown(page, ux, uy);
      xs.push(sx);
      ys.push(sy);
    }
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  }

  // The text of the editor under a point of the unrotated page ({page, x, y}), the last drawn
  // first; a text whose case is open is the case's (not hit again).
  function layerHit(point) {
    const doc = Editor.state.doc;
    if (!doc || layer.revision !== doc.revision) return null;
    const found = layer.objects.filter((o) => o.page === point.page && !reopened(o.id) &&
      point.x >= o.rect[0] - 1 && point.x <= o.rect[2] + 1 && point.y >= o.rect[1] - 1 && point.y <= o.rect[3] + 1);
    return found.length ? found[found.length - 1] : null;
  }

  // Public for the tools that correct the text of the page (point 14 of the recette 19).
  // `refusal(point)` resolves to the French message of a refusal, or null when the click may
  // go on. It fails closed: a list not read at the current revision yet is waited for (at most
  // LAYER_WAIT ms), and a list that does not come refuses the click. The routes of those
  // tools refuse a text of the editor themselves (textlayer.refuse_editor_text); this guard
  // only says it at the click.
  const LAYER_WAIT = 5000;
  const UNREAD = "La liste des textes ajoutés n'a pas pu être lue. Réessayez.";
  async function refusal(point) {
    const doc = Editor.state.doc;
    if (!doc) return null;
    if (layer.revision !== doc.revision) {
      let timer = null;
      const late = new Promise((resolve) => { timer = setTimeout(resolve, LAYER_WAIT); });
      try {
        await Promise.race([loadLayer(), late]);
      } catch (e) {
        // read just below: the list is not at the current revision
      } finally {
        clearTimeout(timer);
      }
      if (!Editor.state.doc || layer.revision !== Editor.state.doc.revision) return UNREAD;
    }
    const found = layer.objects.some((o) => o.page === point.page &&
      point.x >= o.rect[0] - 1 && point.x <= o.rect[2] + 1 && point.y >= o.rect[1] - 1 && point.y <= o.rect[3] + 1);
    return found ? Editor.messageFor({ code: "textlayer_editor_text", data: {} }) : null;
  }
  window.EditorTextLayer = { refusal };

  const hover = document.createElement("div");
  hover.className = "e19-hover";
  hover.hidden = true;
  $("viewer").appendChild(hover);
  let lastMouse = null;  // {clientX, clientY}
  let cursorSet = null;
  let drag = null;       // {obj, img, x0, y0, dx, dy, moved}
  let eatClick = false;

  function imageOf(target) {
    if (!target || target.tagName !== "IMG" || !Editor.state.doc) return null;
    if (target.id === "page-image") return { img: target, page: Editor.state.page };
    const slot = target.parentNode;
    if (target.classList.contains("page-read") && slot && slot.dataset && slot.dataset.page !== undefined) {
      return { img: target, page: Number(slot.dataset.page) };
    }
    return null;
  }

  function pointOn(image, clientX, clientY) {
    const page = Editor.state.doc.pages[image.page];
    const r = image.img.getBoundingClientRect();
    const s = r.width / page.width;
    const [x, y] = toUnrotated(page, (clientX - r.left) / s, (clientY - r.top) / s);
    return { page: image.page, x, y };
  }

  // Where the rectangle `rect` (unrotated points of page `pageNo`) is drawn over the image `img`,
  // in pixels of #viewer; null when the image has no size yet.
  function boxOn(pageNo, rect, img, dx = 0, dy = 0) {
    const page = Editor.state.doc.pages[pageNo];
    const width = img.getBoundingClientRect().width;
    if (!page || !width) return null;
    const s = width / page.width;
    const [x0, y0, x1, y1] = shownRect(page, rect);
    return { left: img.offsetLeft + (x0 + dx) * s + "px", top: img.offsetTop + (y0 + dy) * s + "px",
             width: (x1 - x0) * s + "px", height: (y1 - y0) * s + "px" };
  }

  function placeHover(obj, img, dx = 0, dy = 0) {
    const box = boxOn(obj.page, obj.rect, img, dx, dy);
    if (!box) { hover.hidden = true; return; }
    Object.assign(hover.style, box);
    hover.hidden = false;
  }

  // Point 5: a blue frame on each text of the editor at rest, on every page shown (the current
  // one and the reading pages of the column), in the task Ajouter or with « Texte » armed.
  const frames = [];
  function imageOfPage(n) {
    if (n === Editor.state.page) return $("page-image");
    const slot = document.querySelector('.page-slot[data-page="' + n + '"]');
    return slot ? slot.querySelector(":scope > img.page-read") : null;
  }
  function placeFrames() {
    const doc = Editor.state.doc;
    const want = doc && shownNow() && layer.revision === doc.revision
      ? layer.objects.filter((o) => !reopened(o.id) && o.page < doc.page_count) : [];
    while (frames.length < want.length) {
      const f = document.createElement("div");
      f.className = "e21-frame";
      f.setAttribute("aria-hidden", "true");
      $("viewer").appendChild(f);
      frames.push(f);
    }
    frames.forEach((f, i) => {
      const o = want[i];
      const img = o ? imageOfPage(o.page) : null;
      const box = img ? boxOn(o.page, o.rect, img) : null;
      if (!box) { f.hidden = true; delete f.dataset.id; return; }
      Object.assign(f.style, box);
      f.dataset.id = o.id;
      f.dataset.page = String(o.page);
      f.hidden = false;
    });
  }
  let framesFrame = 0;
  function placeFramesSoon() {
    if (framesFrame) return;
    framesFrame = requestAnimationFrame(() => { framesFrame = 0; placeFrames(); });
  }

  function hideHover() {
    hover.hidden = true;
    if (cursorSet) { cursorSet.style.cursor = ""; cursorSet = null; }
  }

  function hoverAt(target, clientX, clientY) {
    if (drag) return;
    const image = gesturesOn() ? imageOf(target) : null;
    const obj = image ? layerHit(pointOn(image, clientX, clientY)) : null;
    if (!obj) { hideHover(); return; }
    placeHover(obj, image.img);
    if (cursorSet && cursorSet !== image.img) cursorSet.style.cursor = "";
    image.img.style.cursor = "pointer";
    cursorSet = image.img;
  }

  function rehover() {
    if (!lastMouse) { hideHover(); return; }
    hoverAt(document.elementFromPoint(lastMouse.clientX, lastMouse.clientY), lastMouse.clientX, lastMouse.clientY);
  }

  $("viewer").addEventListener("mousemove", (e) => {
    lastMouse = { clientX: e.clientX, clientY: e.clientY };
    hoverAt(e.target, e.clientX, e.clientY);
  });
  $("viewer").addEventListener("mouseleave", () => { lastMouse = null; if (!drag) hideHover(); });
  $("viewer").addEventListener("scroll", () => { if (!drag) rehover(); placeFramesSoon(); });
  window.addEventListener("resize", () => { if (!drag) rehover(); });

  // Drag a text of the editor directly: pressed, moved more than 3 pixels, released. A press
  // without such a move is a click, which opens the case (Editor.onPageClick above).
  document.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || e.target !== $("page-image") || !gesturesOn()) return;
    const image = imageOf(e.target);
    const obj = image ? layerHit(pointOn(image, e.clientX, e.clientY)) : null;
    if (!obj) return;
    e.preventDefault();  // no native drag of the image
    drag = { obj, img: e.target, x0: e.clientX, y0: e.clientY, dx: 0, dy: 0, moved: false };
    const move = (ev) => {
      const page = Editor.state.doc.pages[obj.page];
      const s = drag.img.getBoundingClientRect().width / page.width;
      if (!drag.moved && Math.hypot(ev.clientX - drag.x0, ev.clientY - drag.y0) <= 3) return;
      drag.moved = true;
      const [x0, y0, x1, y1] = shownRect(page, obj.rect);
      // bounded to the page as the case is
      drag.dx = clamp((ev.clientX - drag.x0) / s, -x0, page.width - x1);
      drag.dy = clamp((ev.clientY - drag.y0) / s, -y0, page.height - y1);
      placeHover(obj, drag.img, drag.dx, drag.dy);
      hover.classList.add("e19-dragging");
    };
    const up = (ev) => {
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseup", up);
      const d = drag;
      drag = null;
      hover.classList.remove("e19-dragging");
      // a gesture given up by the finger bridge (a second finger came, step 72): the text stays
      // where it is in the document, its frame shown at its place, nothing written
      if (ev.noTap) { rehover(); return; }
      if (!d || !d.moved) return;
      eatClick = true;
      setTimeout(() => { eatClick = false; }, 0);
      moveText(d.obj, d.dx, d.dy);
    };
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  });
  // the click that ends a drag opens nothing (stopped before core.js hands it to the tools)
  window.addEventListener("click", (e) => {
    if (!eatClick) return;
    eatClick = false;
    e.stopImmediatePropagation();
    e.preventDefault();
  }, true);

  async function moveText(obj, dx, dy) {
    if (Math.abs(dx) < 1e-6 && Math.abs(dy) < 1e-6) { rehover(); return; }
    const page = Editor.state.doc.pages[obj.page];
    const [sx, sy] = toShown(page, obj.settings.x, obj.settings.y);
    const [x, y] = toUnrotated(page, sx + dx, sy + dy);
    try {
      await call("/api/textlayer/move", { json: { page: obj.page, id: obj.id, x, y } });
    } catch (e) {
      rehover();
      return;
    }
    await Editor.refresh();
    Editor.notify("success", "Texte déplacé.");
  }

  // While a text is retouched, its old drawing is covered by the image of its place without it
  // (/api/textlayer/hidden renders a copy of the page: the document is never changed). The cover
  // is read again at each revision and zoom (placeCase), the old one kept until the new one comes.
  async function coverOld(c) {
    const obj = c.edit;
    const key = c.coverKey;
    const zoom = Math.min(8, Math.max(0.05, scale() * (window.devicePixelRatio || 1)));
    let data;
    try {
      data = await Editor.api("/api/textlayer/hidden", { json: { page: obj.page, id: obj.id, zoom }, quiet: true });
    } catch (e) {
      return;
    }
    if (cases.indexOf(c) < 0 || c.edit !== obj || c.coverKey !== key) return;
    const cover = document.createElement("div");
    cover.className = "e19-cover";
    cover.setAttribute("aria-hidden", "true");
    const img = document.createElement("img");
    img.alt = "";
    img.src = data.png;
    cover.appendChild(img);
    if (c.cover) c.cover.remove();
    c.cover = cover;
    c.coverRect = data.rect;
    $("viewer").insertBefore(cover, c.el);
    placeCover(c);
    cover.hidden = c.el.hidden;
  }

  function placeCover(c) {
    if (!c || !c.cover || c.el.hidden) return;
    const img = $("page-image");
    const s = scale();
    const [x0, y0, x1, y1] = c.coverRect;
    Object.assign(c.cover.style, { left: img.offsetLeft + x0 * s + "px", top: img.offsetTop + y0 * s + "px",
                                   width: (x1 - x0) * s + "px", height: (y1 - y0) * s + "px" });
  }

  // A change of page, of revision or of zoom keeps every case (point 7, 14), each one shown on its
  // page; no document left, no case stays.
  Editor.on("change", (state) => {
    hideHover();
    if (!state.doc) {
      closeAllCases();
      undoPages.length = 0;
      redoPages.length = 0;
    } else if (!state.doc.can_redo) {
      redoPages.length = 0;
    }
    loadLayer().catch(() => {});
    placeCases();
  });
  Editor.on("task", () => placeCases());
  window.addEventListener("resize", () => placeCases());

  // ---- signature ---------------------------------------------------------------
  //
  // Step 08, in the window of step 09: three ways of signing: « Image » (the
  // file of step 03, unchanged), « Dessiner » (a drawing frame, pointer events,
  // validated into a PNG cropped on the ink with a transparent background, sent
  // to /api/overlay/signature-drawing) and « Saisir son nom » (a handwriting font
  // of /api/overlay/signature-fonts, written as vector text by
  // /api/overlay/signature-text). Each one ends in the same movable and
  // resizable block. window.EditorSignature.open({page, rect}) opens the same
  // window for a given rectangle (unrotated page points): the block is then placed
  // and fitted in that rectangle.

  let sigTarget = null;  // {page, rect} of the field aimed at, set only while aimed() builds a block
  let sigSize = null;    // {w} in displayed points: the last size of the kept signature, for the next block
  // The rectangle of a new block, in displayed points: fitted in the target when
  // there is one, otherwise inside the visible part of the displayed page.
  function placement(ratio, base) {
    const page = currentPage();
    if (sigTarget && sigTarget.page === Editor.state.page) {
      const [ax, ay] = toShown(page, sigTarget.rect[0], sigTarget.rect[1]);
      const [bx, by] = toShown(page, sigTarget.rect[2], sigTarget.rect[3]);
      const x0 = Math.min(ax, bx), y0 = Math.min(ay, by);
      const tw = Math.abs(bx - ax), th = Math.abs(by - ay);
      let w = tw, h = w / ratio;
      if (h > th) { h = th; w = h * ratio; }
      return inPage(page, x0 + tw / 2, y0 + th / 2, w, h, ratio);
    }
    // Opened inside the visible part of the displayed page (viewer and page
    // intersected, in displayed points), shrunk to leave room for its grip and bar.
    const viewer = $("viewer");
    const v = viewer.getBoundingClientRect(), r = $("page-image").getBoundingClientRect();
    const s = scale();
    const vx = v.left + viewer.clientLeft, vy = v.top + viewer.clientTop;
    const x0 = clamp((vx - r.left) / s, 0, page.width), y0 = clamp((vy - r.top) / s, 0, page.height);
    const x1 = clamp((vx + viewer.clientWidth - r.left) / s, x0, page.width);
    const y1 = clamp((vy + viewer.clientHeight - r.top) / s, y0, page.height);
    let w = Math.min(base, page.width / 3, (x1 - x0) * 0.8);
    let h = w / ratio;
    const maxH = Math.min(page.height / 2, (y1 - y0) - 100 / s);
    // step 48, « Signature gardée »: a kept signature comes back at its last size (bounded by inPage)
    if (sigSize) {
      w = sigSize.w;
      h = w / ratio;
    } else if (h > maxH) {
      h = maxH;
      w = h * ratio;
    }
    return inPage(page, (x0 + x1) / 2, (y0 + y1) / 2, w, h, ratio);
  }

  // A block of w x h around (cx, cy), each side at least MIN_SIDE points (the server refuses
  // a side under 1 point) and the whole block inside the page (the server refuses it outside).
  const MIN_SIDE = 2;
  function inPage(page, cx, cy, w, h, ratio) {
    if (w < MIN_SIDE) { w = MIN_SIDE; h = w / ratio; }
    if (h < MIN_SIDE) { h = MIN_SIDE; w = h * ratio; }
    const fit = Math.min(1, page.width / w, page.height / h);
    w *= fit;
    h *= fit;
    return { x: clamp(cx - w / 2, 0, page.width - w), y: clamp(cy - h / 2, 0, page.height - h), w, h };
  }

  // A block of fixed proportions (image, drawing or typed name): `content` is
  // its element (dragged to move), a handle resizes it, onValidate writes it.
  // `name`: « Signature », « Date », or « Image » (`plain`, the command Image of step 48). `beside`:
  // the signature that waits, next to which the date is laid.
  const WHAT = { Signature: "de la signature", Date: "de la date", Image: "de l'image" };
  function signatureBlock(content, ratio, onValidate, { minW = 8, name = "Signature", beside = null } = {}) {
    const inField = !!sigTarget;
    const at = beside ? placeBeside(beside, ratio) : placement(ratio, name === "Date" ? DATE_WIDTH : 200);
    sigTarget = null;
    sigSize = null;
    if (at.w < 1 || at.h < 1) {
      Editor.notify("error", "Cette image est trop étirée pour tenir dans la page\u00a0: choisissez une image moins étroite ou moins haute.");
      return null;
    }
    const b = newBlock("image", at.x, at.y, !!beside);
    // `what`: what « Annuler » says it takes back (step 57, point 5)
    Object.assign(b, { w: at.w, h: at.h, ratio, name, plain: name === "Image", what: WHAT[name], inField });
    b.el.setAttribute("aria-label", name === "Date" ? "Bloc de la date" : "Bloc de signature");
    syncPill();
    b.el.insertBefore(content, b.bar);
    dragWith(b, content, (dx, dy) => moveBy(b, dx, dy));
    const handle = document.createElement("div");
    handle.className = "e03-resize";
    handle.title = "Glisser pour redimensionner";
    handle.setAttribute("aria-label", "Redimensionner");
    b.el.insertBefore(handle, b.bar);
    dragWith(b, handle, (dx) => {
      const pg = blockPage(b);
      const maxW = Math.min(pg.width - b.x, (pg.height - b.y) * b.ratio);
      // never under MIN_SIDE points high, never out of the page, never forced bigger by a drag
      const low = Math.min(Math.max(minW, MIN_SIDE * b.ratio), maxW, b.w);
      b.w = clamp(b.w + dx, low, maxW);
      b.h = b.w / b.ratio;
    });
    addButtons(b, () => onValidate(b));
    placeBlock(b);
    return b;
  }

  // Step 96: the place of the date laid with the signature `mate`, neither over it nor over its
  // buttons: on its left, as the two boxes of most documents (the two are then centred together,
  // unless the signature is in the frame of a field, which never moves), else on its right, below
  // or above it.
  const DATE_WIDTH = 110;               // points, of a date never placed yet
  const BAR_WIDTH = 190, BAR_HEIGHT = 84;  // pixels: the buttons under a block, with its grip
  function placeBeside(mate, ratio) {
    const page = blockPage(mate), s = blockScale(mate) || 1;
    const w0 = sigSize ? sigSize.w : Math.min(DATE_WIDTH, page.width / 4);
    const { w, h } = inPage(page, 0, 0, w0, w0 / ratio, ratio);
    const y = clamp(mate.y + (mate.h - h) / 2, 0, page.height - h);
    const step = Math.max(w + 16, BAR_WIDTH / s);  // from the left of the date to the one of the signature
    if (!mate.inField && step + Math.max(mate.w, BAR_WIDTH / s) <= page.width) {
      const x = clamp(mate.x - step / 2, 0, page.width - step - mate.w);
      mate.x = x + step;
      placeBlock(mate);
      return { x, y, w, h };
    }
    if (mate.x - step >= 0) return { x: mate.x - step, y, w, h };
    const right = mate.x + Math.max(mate.w + 16, BAR_WIDTH / s);
    if (right + w <= page.width) return { x: right, y, w, h };
    const below = mate.y + mate.h + BAR_HEIGHT / s, above = mate.y - BAR_HEIGHT / s - h;
    return { x: clamp(mate.x, 0, page.width - w), y: clamp(below + h <= page.height || above < 0 ? below : above, 0, page.height - h), w, h };
  }

  // The rectangle of the block, in points of the unrotated page.
  function blockRect(b) {
    const page = blockPage(b);
    const [x0, y0] = toUnrotated(page, b.x, b.y);
    const [x1, y1] = toUnrotated(page, b.x + b.w, b.y + b.h);
    return [Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)];
  }

  async function written(b, message) {
    closeBlock(b);
    await Editor.refresh();
    Editor.notify("success", message);
  }

  // -- Image (step 03) --

  // The image file chosen, held by the server: {id, preview, width, height}; "none" when no
  // file is chosen, null when the file is refused (its French message already shown).
  async function pickImage() {
    const picked = await Editor.pickFile({ accept: "image/png,image/jpeg,.png,.jpg,.jpeg" });
    if (!picked) return "none";
    if (!Editor.state.doc) return null;
    try {
      if (typeof picked === "string") return await call("/api/overlay/image-path", { json: { path: picked } });
      const form = new FormData();
      form.append("file", picked, picked.name);
      return await call("/api/overlay/image-file", { form });
    } catch (e) {
      return null;
    }
  }

  // The block of an image file held by the server; `plain` (the command Image of step 48): an
  // image, not a signature, never kept by « Garder cette signature ». Resolves to the block.
  function imageBlock(held, plain = false) {
    const img = picture(held.preview, plain ? "Image à poser" : "Signature à poser");
    const b = signatureBlock(img, held.width / held.height, validateImage, { name: plain ? "Image" : "Signature" });
    if (b) b.image = held.id;
    return b;
  }

  function picture(src, alt) {
    const img = document.createElement("img");
    img.src = src;
    img.alt = alt;
    img.draggable = false;
    return img;
  }

  // One write at a time: a double click or a held Ctrl+Entrée on « Valider » finds the first write of
  // the block on its way (`b.writing`) and does nothing; the « Valider » of the block next to it waits
  // for its turn. A refused write frees the block again. Resolves to true once the block is in the
  // document, the page refreshed.
  let lastWrite = Promise.resolve(true);  // the last write of a signature, ended or not
  function writeOnce(b, send) {
    if (b.writing || !blocks.includes(b)) return b.writing || lastWrite;
    const opening = openings;
    const turn = b.plain ? Promise.resolve() : lastWrite.catch(() => {});
    b.writing = turn.then(() => (blocks.includes(b) && opening === openings ? writeBlock(b, send, opening) : false))
      .finally(() => { b.writing = null; });
    if (!b.plain) lastWrite = b.writing;
    return b.writing;
  }

  async function writeBlock(b, send, opening) {
    try {
      // step 48 (signature_gardee.js): at « Valider », before the write that releases the image
      // held, the signature is kept when « Garder » was ticked for it; a store that cannot be
      // written says so and the signature is written all the same
      if (!b.plain && window.EditorSignatureGardee) await window.EditorSignatureGardee.validated(b);
      if (opening !== openings) return false;  // another document meanwhile: never written in it
      const info = await send();
      keepWaiting(info.revision);  // the block next to it stays
    } catch (e) {
      if (e.code === "unknown_image" && !b.settling) closeBlock(b);
      return false;
    }
    await written(b, b.name + " ajoutée.");
    return true;
  }

  // Step 79 (B05, decision of the human of 2026-12-17): laying a signature applies first the one
  // laid before and not validated yet, as its « Valider » would, never loses it; each is then undone
  // on its own. A block of the command « Image » is no signature: the next block takes its place,
  // as before. Resolves to false when the new one must not be laid: the first could not be applied
  // (it stays on screen, said here) or another document was opened meanwhile.
  let openings = 0;
  Editor.on("open", () => { openings += 1; });
  async function settle() {
    const opening = openings;
    await lastWrite.catch(() => {});  // a « Valider » still on its way
    for (const b of blocks.filter((waiting) => !waiting.plain)) {
      b.settling = true;
      const applied = await b.validate().catch(() => !blocks.includes(b));
      b.settling = false;
      if (!applied && opening === openings) {
        Editor.notify("error", (b.name === "Date" ? "La date" : "La signature") + " précédente n'a pas pu être appliquée\u00a0: " +
          "elle reste à l'écran, et la nouvelle n'est pas posée. Validez-la ou annulez-la, puis recommencez.");
      }
      if (!applied) return false;
    }
    await writes;  // the field just left is written: its new revision never closes the new block
    return opening === openings && !!Editor.state.doc;
  }

  // Every way of laying a signature (or a date, or both: one gesture) goes through lay(make), one at a time in the order of the
  // gestures: settle(), then make(), which lays the block and resolves to it (null: it could not be
  // placed). A signature made during a slow write thus waits for its turn and applies the one laid
  // just before it. `dialog` is the window « Signature » the gesture comes from, if any: the field
  // aimed at (its `sigTarget`) is its own, never the one of another gesture. Resolves to false when
  // nothing must be laid.
  let laying = Promise.resolve();
  let layTarget = null;
  function lay(make, dialog = null) {
    const opening = openings;
    const laid = laying.then(async () => {
      if (opening !== openings || !(await settle())) return false;
      layTarget = dialog ? dialog.sigTarget : null;
      return make();
    });
    laying = laid.catch(() => {});
    return laid;
  }
  // The block of a make(), laid in the field of its gesture: `build` is synchronous.
  function aimed(build) {
    sigTarget = layTarget;
    try {
      return build();
    } finally {
      sigTarget = null;
    }
  }

  // Entrée held down on a button that opens the window « Signature » or lays a signature: only its
  // first press counts, else its repetition would lay, and now apply, one signature after another.
  document.addEventListener("keydown", (e) => {
    if (e.repeat && e.key === "Enter" && e.target.closest &&
        e.target.closest("#tool-signature, #tool-signature ~ .trio button, #sg-sign-and-date, .sig-dlg button")) e.preventDefault();
  }, true);

  function validateImage(b) {
    return writeOnce(b, () => {
      return call("/api/overlay/image", { json: { page: b.page, image: b.image, rect: blockRect(b) } });
    });
  }

  // -- the Signature window (step 09, B.html "Signature window") --
  //
  // « Signature » opens a window of three tabs (role tab): « Image », « Dessiner »,
  // « Saisir son nom », the three ways of step 08 unchanged: a file chosen, a
  // drawing in a white frame (pointer events, cropped on the ink into a PNG with a
  // transparent background) or a name in a handwriting font. Only the shown tab
  // has its fields in the window (the others are kept aside, with their state), so
  // that « Couleur » names a single field. The three buttons under « Signature »
  // in the panel open the window on their tab.
  //
  // Step 96: the window has two frames, « Ma signature » (the three tabs, or the kept signature
  // chosen) and « Ma date manuscrite » (signature_gardee.js), and three buttons that lay the
  // signature, the date, or both as two blocks. `dialog.sig` is what signature_gardee.js fills:
  // {left, right (the two frames), tabs, panel, inkPad, inkDiscs, changed() (a writing begun or
  // cleared), reshow(), kept: {make} when a kept signature is chosen, date: {made(), take()}}.

  const WAYS = [
    { key: "image", label: "Image", icon: "image" },
    { key: "draw", label: "Dessiner", icon: "pencil" },
    { key: "typed", label: "Saisir son nom", icon: "keyboard" },
  ];

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function button(text, onClick, className, iconName) {
    const b = document.createElement("button");
    b.type = "button";
    if (className) b.className = className;
    if (iconName) b.appendChild(Editor.icon(iconName));
    b.appendChild(document.createTextNode(text));
    b.addEventListener("click", onClick);
    return b;
  }

  function field(text, control, className) {
    const label = document.createElement("label");
    if (className) label.className = className;
    label.append(text, control);
    return label;
  }

  // The three inks of the mock-up (B.html .sws), variables of app.css, written to the PDF as
  // #rrggbb. After them « Couleur » keeps the colour field of step 08, for any other ink.
  const INKS = [["Encre noire", "--sig-ink-1"], ["Encre bleu nuit", "--sig-ink-2"], ["Encre bleue", "--sig-ink-3"]];
  let inkFields = 0;

  // A colour as #rrggbb (the short form of a variable expanded), "" when it is none.
  function hexColor(value) {
    let v = String(value || "").trim().toLowerCase();
    if (/^#[0-9a-f]{3}$/.test(v)) v = "#" + v[1] + v[1] + v[2] + v[2] + v[3] + v[3];
    return /^#[0-9a-f]{6}$/.test(v) ? v : "";
  }

  // « Couleur » of the Signature window: the three discs of the mock-up, one click each, then the
  // colour field (title « Autre couleur »), which keeps the accessible name « Couleur ». The
  // chosen disc is ringed (is-on). `ink.color` holds the choice; onChange is called after it.
  function inkField(ink, onChange) {
    const label = document.createElement("label");
    const { sws, other } = inkDiscs(ink, onChange, INKS.map(([name]) => name), true);
    other.id = "sig-ink-other-" + (++inkFields);
    label.htmlFor = other.id;
    label.append("Couleur", sws);
    return label;
  }

  // The discs of the inks, named `names`; with the colour field after them when `free`.
  function inkDiscs(ink, onChange, names, free) {
    const sws = document.createElement("span");
    sws.className = "sws";
    const other = document.createElement("input");
    other.type = "color";
    other.title = "Autre couleur";
    const discs = INKS.map(([, variable], i) => {
      const name = names[i];
      const b = document.createElement("button");
      b.type = "button";
      b.className = "swatch";
      b.style.background = "var(" + variable + ")";
      b.setAttribute("aria-label", name);
      b.title = name;
      b.dataset.ink = hexColor(cssVar(variable));
      b.addEventListener("click", () => choose(b.dataset.ink));
      return b;
    });
    const mark = () => {
      const on = discs.find((b) => b.dataset.ink === ink.color);
      for (const b of discs) {
        b.classList.toggle("is-on", b === on);
        b.setAttribute("aria-pressed", b === on ? "true" : "false");
      }
      other.classList.toggle("is-on", !on);
    };
    const choose = (hex) => {
      const value = hexColor(hex);
      if (!value) return;
      ink.color = value;
      mark();
      if (onChange) onChange();
    };
    other.value = discs.some((b) => b.dataset.ink === ink.color) ? hexColor(cssVar("--sig-ink")) : ink.color;
    other.addEventListener("input", () => choose(other.value));
    sws.append(...discs);
    if (free) sws.append(other);
    mark();
    return { sws, other };
  }

  const pen = { color: null, width: 3 };
  const typed = { font: null, color: null };
  let handFonts = null;
  let sigDialog = null;

  function closeSignature() {
    if (!sigDialog) return;
    if (sigDialog.open) {
      sigDialog.close();
    } else if (sigDialog.dataset.picking) {  // aside while an image is chosen: it will not come back
      sigDialog.remove();
      sigDialog = null;
      markWindow(null);
    }
  }

  // While the window is open, the command « Signature » and the way of its shown tab are
  // marked chosen in the panel (is-on, as the mock-up), the command alone for a kept signature;
  // null clears the marks.
  function markWindow(key) {
    signatureButton.classList.toggle("is-on", !!key);
    WAYS.forEach((w, i) => trioButtons[i].classList.toggle("is-on", w.key === key));
  }

  // `target`: the field aimed at ({page, rect}), kept on the window for the signature made in it.
  // Without `way`, the kept signature is shown first, when there is one.
  function openSignature(way, opener, target = null) {
    closeSignature();
    if (!Editor.state.doc) return;
    setArmed(false);
    if (!pen.color) pen.color = hexColor(cssVar("--sig-ink-2"));   // chosen first in the mock-up
    if (!typed.color) typed.color = pen.color;
    const back = opener || document.activeElement;
    const dialog = document.createElement("dialog");
    dialog.className = "dlg sig-dlg";
    dialog.setAttribute("aria-labelledby", "sig-title");
    const head = document.createElement("div");
    head.className = "dlg-h";
    const title = document.createElement("h2");
    title.id = "sig-title";
    title.textContent = "Signature";
    const close = document.createElement("button");
    close.type = "button";
    close.className = "tb icon dlg-close";
    close.setAttribute("aria-label", "Fermer");
    close.title = "Fermer";
    close.appendChild(Editor.icon("x"));
    head.append(title, close);

    const said = document.createElement("p");
    said.className = "dlg-n sig-said";
    said.textContent = "Votre signature et votre date, écrites à la main. Chacune peut être gardée de son côté sur ce PC.";
    const frame = (id, text) => {
      const section = document.createElement("section");
      section.className = "sig-frame";
      const h = document.createElement("h3");
      h.id = id;
      h.textContent = text;
      section.setAttribute("aria-labelledby", h.id);
      section.append(h);
      return section;
    };
    const left = frame("sig-frame-sign", "Ma signature"), right = frame("sig-frame-date", "Ma date manuscrite");
    const columns = document.createElement("div");
    columns.className = "sig-columns";
    columns.append(left, right);

    const list = document.createElement("div");
    list.className = "tabs3";
    list.setAttribute("role", "tablist");
    list.setAttribute("aria-label", "Type de signature");
    const panel = document.createElement("div");
    panel.className = "sig-panel";
    panel.setAttribute("role", "tabpanel");
    panel.id = "sig-panel";
    const note = document.createElement("p");
    note.className = "dlg-n";
    note.textContent = "Chacune apparaît ensuite dans son bloc, que vous pouvez déplacer et redimensionner. " +
      "Ce n'est pas une signature électronique certifiée.";
    const foot = document.createElement("div");
    foot.className = "dlg-f";
    const grow = document.createElement("span");
    grow.className = "grow";
    const cancel = button("Annuler", () => dialog.close(), "btn lg ghost");
    const lays = { date: button("Poser la date seule", () => pose("date"), "btn lg"),
                   sign: button("Poser la signature seule", () => pose("sign"), "btn lg"),
                   both: button("Poser les deux", () => pose("both"), "btn lg") };
    const alert = document.createElement("p");
    alert.className = "sig-alert";
    alert.setAttribute("role", "alert");
    alert.hidden = true;
    let written = "", toldFor = "";
    foot.append(alert, cancel, grow, lays.date, lays.sign, lays.both);

    const views = {};
    let shown = null;
    const tabs = WAYS.map((w, i) => {
      const tab = button(w.label, () => show(w.key), "", w.icon);
      tab.setAttribute("role", "tab");
      tab.id = "sig-tab-" + w.key;
      tab.setAttribute("aria-controls", panel.id);
      tab.dataset.way = w.key;
      tab.addEventListener("keydown", (e) => {
        const n = WAYS.length;
        let j = null;
        if (e.key === "ArrowRight") j = (i + 1) % n;
        else if (e.key === "ArrowLeft") j = (i - 1 + n) % n;
        else if (e.key === "Home") j = 0;
        else if (e.key === "End") j = n - 1;
        if (j === null) return;
        e.preventDefault();
        show(WAYS[j].key);
        tabs[j].focus();
      });
      return tab;
    });
    list.append(...tabs);

    function show(key) {
      if (shown === key) return;
      shown = key;
      for (const tab of tabs) {
        const on = tab.dataset.way === key;
        tab.classList.toggle("is-on", on);
        tab.setAttribute("aria-selected", on ? "true" : "false");
        tab.tabIndex = on ? 0 : -1;
      }
      panel.setAttribute("aria-labelledby", "sig-tab-" + key);
      if (!views[key]) views[key] = (key === "image" ? imageView : key === "draw" ? drawView : typedView)(dialog);
      panel.replaceChildren(views[key].element);
      if (views[key].shown) views[key].shown();
      changed();
    }

    // What is written so far: the button of what can be laid is the main one; one whose writing is
    // missing is dimmed, and its click says what to do.
    function changed() {
      const sign = !!(sig.kept || (views[shown] && views[shown].made()));
      const date = !!(sig.date && sig.date.made());
      const has = { sign, date, both: sign && date };
      const main = has.both ? "both" : date ? "date" : "sign";
      const missing = { sign: "Faites d'abord votre signature", date: "Écrivez d'abord votre date",
                        both: sign ? "Écrivez d'abord votre date" : date ? "Faites d'abord votre signature"
                          : "Faites d'abord votre signature et écrivez votre date" };
      for (const [key, b] of Object.entries(lays)) {
        b.classList.toggle("primary", key === main);
        b.classList.toggle("is-missing", !has[key]);
        b.title = has[key] ? "" : missing[key];
      }
      if (toldFor !== sign + "/" + date) alert.hidden = true;
      written = sign + "/" + date;
      if (sigDialog === dialog) markWindow(sig.kept ? "kept" : shown);
      return lays[main];
    }

    // `text` in the window itself, whose veil covers the messages of the page, until what is
    // written changes.
    function tell(text) {
      alert.textContent = text;
      alert.hidden = false;
      toldFor = written;
    }

    // Each writing asked for is taken (one missing says what to do and nothing is laid), then laid
    // in its own block. The window stays open until its turn, and after a refusal, so that what was
    // just written is not lost; closed meanwhile by the user, it is given up.
    async function pose(what) {
      if (dialog.dataset.laying) return;
      let sign = null, date = null;
      const picks = () => !sig.kept && views[shown].picks && views[shown].picks();  // an image to choose first
      if (what !== "date" && !picks()) {
        sign = sig.kept || views[shown].take();
        if (!sign) return;
      }
      if (what !== "sign") {
        date = sig.date && sig.date.take();
        if (!date) return;
      }
      if (what !== "date" && !sign) {
        if (!(await views[shown].pick())) return;
        sign = views[shown].take();
      }
      const keep = keepWanted(dialog);
      const nothingNew = (!sign || sign === sig.kept) && (!date || date.kept);
      if (nothingNew) dialog.close();
      dialog.dataset.laying = "true";
      try {
        await lay(async () => {
          if (!nothingNew) {
            if (sigDialog !== dialog || !dialog.open) return null;
            closeSignature();
          }
          const signed = sign ? await sign.make() : null;
          if (sign && !signed) return signed;
          if (sign && sign !== sig.kept) signed.sgKeep = keep;
          const dated = date ? await dateBlock(date, signed) : null;
          if (signed) raise(signed);
          return signed || dated;
        }, dialog);
      } finally {
        delete dialog.dataset.laying;
      }
    }

    const sig = { left, right, ink: hexColor(cssVar("--sig-ink-2")), tabs: list, panel, inkPad, changed, tell, kept: null, date: null,
                  inkDiscs: (ink, onChange, names) => inkDiscs(ink, onChange, names, false).sws,
                  reshow: () => { if (views[shown].shown) views[shown].shown(); } };
    dialog.sig = sig;
    left.append(list, panel);
    dialog.append(head, said, columns, note, foot);
    dialog.addEventListener("close", () => {
      if (dialog.dataset.picking || dialog.open) return;  // it comes back, or is back already, with the image chosen
      dialog.remove();
      if (sigDialog === dialog) {
        sigDialog = null;
        markWindow(null);
      }
      if (back && back.isConnected && (!document.activeElement || document.activeElement === document.body)) back.focus();
    });
    document.body.appendChild(dialog);
    dialog.sigTarget = target;
    sigDialog = dialog;
    dialog.showModal();
    show(way || "draw");
    const first = views[shown].focus || tabs.find((t) => t.dataset.way === shown);
    first.focus();
    // step 48, « Signature gardée » (signature_gardee.js): its check box, the kept signatures and the date
    if (window.EditorSignatureGardee) window.EditorSignatureGardee.opened(dialog, !way);
    return dialog;
  }

  // Step 48: whether the signature made in the window `dialog` is to be kept (its check box
  // « Garder cette signature », read by signature_gardee.js); false without that script.
  function keepWanted(dialog) {
    return !!(dialog && window.EditorSignatureGardee && window.EditorSignatureGardee.wanted(dialog));
  }

  // What is missing to lay: said in the window and in the messages.
  function missing(dialog, text) {
    dialog.sig.tell(text);
    Editor.notify("error", text);
  }

  // -- Image --

  function imageView(dialog) {
    const element = document.createElement("div");
    element.className = "pad";
    const pick = document.createElement("div");
    pick.className = "pick";
    pick.appendChild(Editor.icon("image"));
    const text = document.createElement("span");
    text.textContent = "Une image PNG ou JPEG de votre signature, de préférence sur un fond transparent.";
    const choose = button("Choisir une image", () => choosing(), "btn lg", "open");
    pick.append(text, choose);
    element.appendChild(pick);
    let held = null;
    // The window closes before the file dialog (the native one of the window, or the file
    // input of a browser, which a modal window would make inert), then comes back as it was, with
    // the image chosen. Resolves to true when one was.
    async function choosing() {
      dialog.dataset.picking = "true";
      dialog.close();
      const got = await pickImage();
      if (sigDialog !== dialog) return false;  // another window opened, or the document closed, meanwhile
      delete dialog.dataset.picking;
      dialog.showModal();
      choose.focus();
      if (!got || got === "none") return false;
      held = got;
      pick.replaceChildren(picture(held.preview, "Image choisie"), choose);
      pick.classList.add("has-image");
      choose.lastChild.textContent = "Choisir une autre image";
      dialog.sig.changed();
      return true;
    }
    return { element, pick: choosing, picks: () => !held, made: () => !!held, focus: null,
             take: () => ({ make: () => aimed(() => imageBlock(held)) }) };
  }

  // -- Dessiner --

  function drawView(dialog) {
    const element = document.createElement("div");
    const pad = inkPad("Cadre de dessin", "Tracez votre signature à la souris, au stylet ou au doigt.", pen,
      () => dialog.sig && dialog.sig.changed());
    const ink = { color: pen.color };
    const width = document.createElement("input");
    width.type = "range";
    width.min = "1";
    width.max = "12";
    width.step = "1";
    width.value = String(pen.width);
    // the part of the track left of the thumb is drawn in amber (B.html .range::after)
    const filled = () => width.style.setProperty("--p", String((width.value - width.min) / (width.max - width.min)));
    // « Couleur » and « Épaisseur » show at once on the drawing already made (human, 2026-11-27):
    // the whole signature takes the colour and the thickness chosen, before it is laid.
    const restyle = () => {
      pen.color = ink.color;
      pen.width = Number(width.value) || 3;
      pad.restyle();
    };
    width.addEventListener("input", () => { filled(); restyle(); });
    filled();
    const row = document.createElement("div");
    row.className = "dlg-o";
    row.append(inkField(ink, restyle), field("Épaisseur", width), button("Effacer", pad.clear, "btn sm", "eraser"));
    element.append(pad.element, row);

    function take() {
      const drawn = pad.picture();
      if (!drawn) {
        missing(dialog, "Le cadre est vide\u00a0: tracez votre signature avant de la poser.");
        return null;
      }
      return { make: () => aimed(() => {
        const b = signatureBlock(picture(drawn.png, "Signature à poser"), drawn.width / drawn.height, validateDrawing);
        if (b) b.png = drawn.png;
        return b;
      }) };
    }
    return { element, take, made: pad.made, shown: pad.shown, focus: null };
  }

  // A frame to write in by hand (mouse, pen or finger), named `label`, in the ink `pen` ({color,
  // width}): {element, canvas, shown() (once it is on screen), made(), clear(), restyle() (the ink
  // changed), picture() (a PNG cropped on the ink with a transparent background, null when empty)}.
  // onChange is called at the first stroke, at the end of each and once cleared.
  function inkPad(label, hintText, pen, onChange) {
    const pad = document.createElement("div");
    pad.className = "pad";
    const canvas = document.createElement("canvas");
    canvas.setAttribute("aria-label", label);
    canvas.setAttribute("role", "img");
    const base = document.createElement("span");
    base.className = "base";
    const hint = document.createElement("span");
    hint.className = "hint";
    hint.textContent = hintText;
    pad.append(base, canvas, hint);

    const strokes = [];
    // pixels of the written image per CSS pixel of the frame: 560 px of frame give 2240, about
    // 600 dots per inch for a signature placed 9 cm wide
    const FINE = 4;
    let ratio = window.devicePixelRatio || 1;
    let ctx = null;

    // The canvas takes its size once shown (the tab may be built before it is).
    function shown() {
      const box = canvas.getBoundingClientRect();
      if (!box.width) return;
      ratio = window.devicePixelRatio || 1;
      const w = Math.round(box.width * ratio), h = Math.round(box.height * ratio);
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
      ctx = canvas.getContext("2d");
      redraw();
    }

    // A stroke is drawn smoothed: quadratic curves through the middles of its points. `c` is the
    // context drawn on and `k` its scale against the frame: 1 on the screen, more for the image
    // written in the PDF (fix « signature nette »).
    function drawStroke(stroke, c = ctx, k = 1) {
      const pts = stroke.points;
      c.strokeStyle = stroke.color;
      c.fillStyle = stroke.color;
      c.lineCap = "round";
      c.lineJoin = "round";
      if (pts.length === 1) {
        c.beginPath();
        c.arc(pts[0].x * k, pts[0].y * k, stroke.width * pts[0].w * k / 2, 0, Math.PI * 2);
        c.fill();
        return;
      }
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i];
        const start = i === 1 ? a : { x: (pts[i - 2].x + a.x) / 2, y: (pts[i - 2].y + a.y) / 2 };
        const end = i === pts.length - 1 ? b : { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
        c.lineWidth = stroke.width * (a.w + b.w) * k / 2;
        c.beginPath();
        c.moveTo(start.x * k, start.y * k);
        c.quadraticCurveTo(a.x * k, a.y * k, end.x * k, end.y * k);
        c.stroke();
      }
    }

    function redraw() {
      if (!ctx) return;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      for (const s of strokes) drawStroke(s);
      hint.hidden = strokes.length > 0;
    }

    function restyle() {
      for (const s of strokes) {
        s.color = pen.color;
        s.width = pen.width * ratio;
      }
      redraw();
    }

    function point(e) {
      const r = canvas.getBoundingClientRect();
      // the pressure of a pen, when it gives one, thins or thickens the line
      const w = e.pointerType === "pen" && e.pressure > 0 ? 0.4 + e.pressure * 1.2 : 1;
      return { x: (e.clientX - r.left) * canvas.width / r.width,
               y: (e.clientY - r.top) * canvas.height / r.height, w };
    }

    let current = null;
    canvas.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      if (!ctx) shown();
      canvas.setPointerCapture(e.pointerId);
      current = { color: pen.color, width: pen.width * ratio, points: [point(e)], id: e.pointerId };
      strokes.push(current);
      redraw();
      onChange();
    });
    canvas.addEventListener("pointermove", (e) => {
      if (!current || e.pointerId !== current.id) return;
      const events = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
      for (const ev of (events.length ? events : [e])) current.points.push(point(ev));
      redraw();
    });
    const end = (e) => { if (current && e.pointerId === current.id) { current = null; onChange(); } };
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);

    function clear() {
      strokes.length = 0;
      current = null;
      redraw();
      onChange();
    }

    function picture() {
      if (!strokes.length || !ctx) return null;
      // The image written in the PDF is not the pixels of the screen: the strokes are drawn
      // again FINE times finer than a CSS pixel, so that the signature stays sharp once placed,
      // zoomed or printed (human, 2026-11-27: « la signature est de mauvaise qualité »).
      const k = Math.max(1, FINE / ratio);
      const fine = document.createElement("canvas");
      fine.width = Math.round(canvas.width * k);
      fine.height = Math.round(canvas.height * k);
      const fctx = fine.getContext("2d");
      for (const s of strokes) drawStroke(s, fctx, k);
      const data = fctx.getImageData(0, 0, fine.width, fine.height).data;
      let x0 = fine.width, y0 = fine.height, x1 = -1, y1 = -1;
      for (let y = 0; y < fine.height; y++) {
        for (let x = 0; x < fine.width; x++) {
          if (data[(y * fine.width + x) * 4 + 3] > 8) {
            if (x < x0) x0 = x;
            if (x > x1) x1 = x;
            if (y < y0) y0 = y;
            if (y > y1) y1 = y;
          }
        }
      }
      if (x1 < 0) return null;
      const pad = Math.ceil(2 * ratio * k);
      x0 = Math.max(0, x0 - pad); y0 = Math.max(0, y0 - pad);
      x1 = Math.min(fine.width - 1, x1 + pad); y1 = Math.min(fine.height - 1, y1 + pad);
      const out = document.createElement("canvas");
      out.width = x1 - x0 + 1;
      out.height = y1 - y0 + 1;
      out.getContext("2d").drawImage(fine, x0, y0, out.width, out.height, 0, 0, out.width, out.height);
      return { png: out.toDataURL("image/png"), width: out.width, height: out.height };
    }
    return { element: pad, canvas, shown, made: () => strokes.length > 0, clear, restyle, picture };
  }

  function validateDrawing(b) {
    return writeOnce(b, () => call("/api/overlay/signature-drawing", { json: { page: b.page, rect: blockRect(b), png: b.png } }));
  }

  // -- the date written by hand (step 96) --

  // The block of the date `d` ({png, width: its last one on the page, day, kept, keep}), next to the
  // signature `mate` laid by the same gesture, if any.
  async function dateBlock(d, mate = null) {
    const img = picture(d.png, "Date à poser");
    await img.decode();
    if (!Editor.state.doc || (mate && !blocks.includes(mate))) return null;
    const build = () => {
      sigSize = Number.isFinite(d.width) && d.width > 0 ? { w: d.width } : null;
      const b = signatureBlock(img, img.naturalWidth / img.naturalHeight, validateDate, { name: "Date", beside: mate });
      if (b) Object.assign(b, { png: d.png, day: d.day, sgKept: d.kept, sgKeep: d.keep });
      return b;
    };
    return mate ? build() : aimed(build);
  }

  function validateDate(b) {
    return writeOnce(b, () => call(DATE_PATH, { json: { page: b.page, rect: blockRect(b), png: b.png } }));
  }

  // -- Saisir son nom --

  function typedView(dialog) {
    const element = document.createElement("div");
    const name = document.createElement("input");
    name.type = "text";
    name.maxLength = 120;
    name.autocomplete = "off";
    name.className = "in";
    const select = document.createElement("select");
    select.className = "in";
    const ink = { color: typed.color };
    const pad = document.createElement("div");
    pad.className = "pad";
    const preview = document.createElement("div");
    preview.className = "typed";
    preview.setAttribute("aria-label", "Aperçu");
    const base = document.createElement("span");
    base.className = "base";
    const hint = document.createElement("span");
    hint.className = "hint";
    pad.append(base, preview, hint);
    const top = document.createElement("div");
    top.className = "dlg-o sig-name";
    top.append(field("Nom", name, "wide"));
    const row = document.createElement("div");
    row.className = "dlg-o";
    row.append(field("Police", select), inkField(ink, () => update()));
    element.append(pad, top, row);

    let ready = false;
    const font = () => handFonts.find((x) => x.id === select.value) || handFonts[0];
    const update = () => {
      if (!ready) return;
      preview.style.fontFamily = cssFamily(font());
      preview.style.color = ink.color;
      preview.textContent = name.value || " ";
      hint.textContent = name.value ? "" : "Votre nom apparaîtra ici dans la police choisie.";
      if (dialog.sig) dialog.sig.changed();
    };
    for (const c of [name, select]) c.addEventListener("input", update);
    select.addEventListener("change", update);
    name.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); dialog.sig.changed().click(); } });

    (async () => {
      try {
        if (!handFonts) handFonts = (await call("/api/overlay/signature-fonts")).fonts;
      } catch (e) {
        handFonts = handFonts || [];
      }
      for (const f of handFonts) {
        const option = document.createElement("option");
        option.value = f.id;
        option.textContent = f.family;
        option.style.fontFamily = cssFamily(f);
        select.appendChild(option);
      }
      if (typed.font && handFonts.some((f) => f.id === typed.font)) select.value = typed.font;
      ready = true;
      update();
    })();

    function take() {
      if (!ready) return null;
      if (!handFonts.length) {
        Editor.notify("error", "Aucune police manuscrite n'est installée sur ce PC\u00a0: choisissez « Dessiner » ou « Image ».");
        return null;
      }
      const text = name.value.trim();
      if (!text) {
        missing(dialog, "Le nom est vide\u00a0: saisissez-le avant de poser la signature.");
        name.focus();
        return null;
      }
      typed.font = select.value;
      typed.color = ink.color;
      const chosen = font(), color = ink.color;
      return { make: () => aimed(() => typedBlock(text, chosen, color)) };
    }
    return { element, take, made: () => ready && handFonts.length > 0 && !!name.value.trim(), focus: name, shown: () => name.focus() };
  }

  function typedBlock(text, font, color) {
    const lineHeight = font.ascender - font.descender;
    // proportions of the name in its font, measured on a probe at 100 px
    const probe = document.createElement("span");
    probe.style.cssText = "position:absolute;visibility:hidden;white-space:pre;font-size:100px;line-height:" +
      lineHeight + ";font-family:" + cssFamily(font);
    probe.textContent = text;
    document.body.appendChild(probe);
    const ratio = Math.max(probe.getBoundingClientRect().width, 1) / (100 * lineHeight);
    probe.remove();
    const span = document.createElement("div");
    span.className = "e08-typed-text";
    span.setAttribute("role", "img");
    span.setAttribute("aria-label", "Nom à poser");
    span.textContent = text;
    span.style.fontFamily = cssFamily(font);
    span.style.color = color;
    span.style.lineHeight = String(lineHeight);
    const b = signatureBlock(span, ratio, validateTyped, { minW: 2 * lineHeight * ratio });
    if (!b) return null;
    Object.assign(b, { text, font, color, lineHeight, span });
    const place = () => { span.style.fontSize = (b.h / lineHeight) * blockScale(b) + "px"; };
    b.onPlace = place;
    place();
    return b;
  }

  function validateTyped(b) {
    return writeOnce(b, () => {
      const page = blockPage(b);
      const [x, y] = toUnrotated(page, b.x, b.y);
      const size = Math.round(clamp(b.h / b.lineHeight, 2, 144) * 100) / 100;
      return call("/api/overlay/signature-text", { json: { page: b.page, x, y, text: b.text, font: b.font.id, size, color: b.color } });
    });
  }

  const sigStyle = document.createElement("style");
  sigStyle.textContent = `
    .e08-typed-text { display: block; width: 100%; height: 100%; white-space: pre; cursor: move;
      user-select: none; outline: 1px dashed var(--accent); overflow: visible; }
    .e03-image.is-front { z-index: 6; }
    .sig-dlg { width: 900px; overflow: hidden auto; }
    .sig-said { padding-top: 0; }
    .sig-columns { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 16px; padding: 14px 22px 4px; }
    .sig-frame { min-width: 0; padding: 12px 14px; border-radius: var(--r-lg); box-shadow: inset 0 0 0 1px var(--line-strong); }
    .sig-frame h3 { margin: 0 0 8px; font-size: 12px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: var(--muted); }
    .sig-frame .tabs3 { margin: 0 0 12px; }
    .sig-frame .pad { margin: 0; height: 180px; }
    .sig-frame .pad .base { bottom: 44px; }
    .sig-frame .pad .hint { left: 14px; right: 14px; bottom: 12px; text-align: center; }
    .sig-frame .dlg-o { padding: 10px 0 0; gap: 6px 20px; }
    .sig-frame .pick { padding: 12px; text-align: center; }
    .sig-frame .pick.has-image img { max-width: 100%; min-height: 0; flex: 0 1 auto; max-height: 100px; }
    /* always in sight, whatever the height of the window */
    .sig-dlg .dlg-f { position: sticky; bottom: 0; z-index: 2; flex-wrap: wrap; justify-content: flex-end; background: var(--chrome); padding-top: 12px; }
    .sig-dlg .dlg-f .is-missing { opacity: .6; }
    .sig-dlg .sig-alert { flex: 1 0 100%; margin: 0; padding: 6px 10px; box-sizing: border-box; border-radius: var(--r);
      background: var(--warn-bg); color: var(--warn); font-size: 13px; }
    .sig-dlg .sig-alert[hidden] { display: none; }
    @media (max-width: 760px) {
      .sig-columns { grid-template-columns: minmax(0, 1fr); }
      .sig-frame .pad { height: 140px; }
      .sig-dlg .dlg-f .btn { padding: 0 12px; }
    }
  `;
  document.head.appendChild(sigStyle);

  Editor.on("change", (state) => { if (!state.doc) closeSignature(); });

  const signatureButton = Editor.registerTool({ id: "signature", label: "Signature", group: "ajouter",
    onClick: () => { openSignature(null, signatureButton); } });
  signatureButton.title = "Poser une signature (image, dessin ou nom tapé) ou une date écrite à la main";
  signatureButton.setAttribute("aria-haspopup", "dialog");

  // The three ways under « Signature » (B.html .trio): each opens the window on its tab.
  const trio = document.createElement("div");
  trio.className = "trio";
  trio.setAttribute("role", "group");
  trio.setAttribute("aria-label", "Façons de signer");
  const trioButtons = WAYS.map((w) => {
    const b = button(w.label, () => { openSignature(w.key, b); }, "", w.icon);
    b.setAttribute("aria-haspopup", "dialog");
    return b;
  });
  trio.append(...trioButtons);
  signatureButton.after(trio);

  // Step 48: the command « Image » of Ajouter lays a PNG or a JPEG without the window
  // « Signature »: the same file dialog, the same refusals of /api/overlay/image-file (not an
  // image, too big), the same block to validate; such an image is never kept as a signature.
  const imageButton = Editor.registerTool({ id: "image", label: "Image", group: "ajouter", icon: "image",
    hint: "Une image PNG ou JPEG, posée sur la page", onClick: async () => {
      if (!Editor.state.doc) return;
      setArmed(false);
      closeSignature();
      const held = await pickImage();
      if (held && held !== "none") imageBlock(held, true);
    } });
  imageButton.title = "Poser une image PNG ou JPEG sur la page";

  function waitForPage(number) {
    if (Editor.state.page === number) return Promise.resolve(true);
    return new Promise((resolve) => {
      const thumb = document.querySelector('.thumb[data-page="' + number + '"]');
      if (!thumb) { resolve(false); return; }
      let finished = false;
      const done = (ok) => { if (!finished) { finished = true; resolve(ok); } };
      Editor.on("change", (state) => { if (state.page === number) done(true); });
      setTimeout(() => done(Editor.state.page === number), 5000);
      thumb.click();
    });
  }

  /*
   * window.EditorSignature.open({page, rect}): public entry for the signature
   * field of a form (step 08). `page` is the page number (0 based), `rect`
   * [x0, y0, x1, y1] in points of the UNROTATED page (the space of PyMuPDF and
   * of Editor.onPageClick). The displayed page goes to `page`, then the same
   * window as « Signature » opens; the block of the chosen way is fitted in the
   * rectangle (proportions kept, centred), still movable before « Valider ».
   * Resolves to true once the window is open, false when nothing can be opened.
   */
  window.EditorSignature = {
    async open({ page, rect } = {}) {
      const doc = Editor.state.doc;
      if (!doc || !Number.isInteger(page) || page < 0 || page >= doc.pages.length) return false;
      if (!Array.isArray(rect) || rect.length !== 4 || !rect.every(Number.isFinite)) return false;
      if (!(await waitForPage(page))) return false;
      openSignature(null, undefined, { page, rect: rect.slice() });
      return true;
    },
    // Step 96: the window, as « Signature » opens it, `opener` taking the focus back.
    window: (opener) => openSignature(null, opener),
    // The date `d` in its block, next to the signature `mate` just laid (dateBlock above); called,
    // as place(), in the make() of lay().
    date: dateBlock,
    // Step 48, « Signature gardée » (signature_gardee.js): the kept signature placed in a block as
    // the window does, at its last width `width` (displayed points) unless a field is aimed at,
    // still to be validated. kind "draw": {png}; "image": {held} (the answer of
    // /api/overlay/image-file); "typed": {text, font, color}. Resolves to the block, null when
    // it could not be placed. place() is called in
    // the make() of lay() (step 79): the signature waiting is applied first, in the order of the gestures.
    lay,
    async place(kind, data, width) {
      if (!Editor.state.doc) return null;
      const size = Number.isFinite(width) && width > 0 ? { w: width } : null;
      let b = null;
      try {
        if (kind === "typed") {
          if (!handFonts) handFonts = (await call("/api/overlay/signature-fonts")).fonts;
          const font = handFonts.find((f) => f.id === data.font);
          if (!font) return null;
          sigSize = size;
          b = aimed(() => typedBlock(data.text, font, data.color));
        } else if (kind === "image") {
          sigSize = size;
          b = aimed(() => imageBlock(data.held));
        } else {
          const img = picture(data.png, "Signature à poser");
          await img.decode();
          sigSize = size;
          b = aimed(() => signatureBlock(img, img.naturalWidth / img.naturalHeight, validateDrawing));
          if (b) b.png = data.png;
        }
      } finally {
        sigSize = null;
      }
      return b;
    },
  };

  function syncTools(state) {
    textButton.disabled = !state.doc;
    signatureButton.disabled = !state.doc;
    imageButton.disabled = !state.doc;
    for (const t of trioButtons) t.disabled = !state.doc;
    if (!state.doc) setArmed(false);
  }
  Editor.on("change", syncTools);
  syncTools(Editor.state);

  // ---- form panel --------------------------------------------------------------

  let formBox = null;
  let formRevision = null;
  let formRequest = 0;

  function paragraph(text, className) {
    const p = document.createElement("p");
    p.textContent = text;
    if (className) p.className = className;
    return p;
  }

  // Field writes run one after the other; `writing` counts those not finished.
  let writes = Promise.resolve();
  let writing = 0;
  // A value is written only into the document it was typed for. `formToken`
  // names the document the panel shows (doc_token of /api/overlay/fields: it
  // changes on opening, undo and redo); every write carries it and the server
  // refuses it (stale_document) once the open document is another one.
  // `formGen` counts the documents shown: a write queued for an earlier one is
  // dropped before it is sent.
  let formGen = 0;
  let formToken = null;

  // One queue for every field write, of this panel and of the form drawn on the
  // page (formulaire.js, step 08): `stale()` says, when its turn comes, that the
  // value was typed for a document no longer shown; `token` is the doc_token
  // the value was typed for. Resolves to true once written and refreshed.
  function writeField(field, value, token, stale) {
    writing++;
    const done = writes.then(async () => {
      if (stale()) {
        Editor.notify("error", MESSAGES.stale_document);
        return false;
      }
      try {
        const info = await call("/api/overlay/field",
          { json: { page: field.page, xref: field.xref, value, doc_token: token } });
        // step 79: the value of a field moves no page: the block of a signature waiting stays
        keepWaiting(info.revision);
        fieldsRead = null;  // read before the write: the next read asks again
      } catch (e) {
        fieldsRead = null;
        formRevision = null;
        await loadForm(true);
        return false;
      }
      await Editor.refresh();
      return true;
    }).catch(() => false).finally(() => { writing--; });
    writes = done;
    return done;
  }

  function setField(field, value) {
    return writeField(field, value, formToken, () => field.gen !== formGen);
  }

  // Containers of field controls besides the panel (the form on the page): a
  // control there with text not yet written is flushed before a save, an
  // opening, an undo or a redo, as in the panel.
  const watched = [], others = [];
  function ownsField(el) {
    return !!el && ((formBox && formBox.contains(el)) || watched.some((c) => c.contains(el)));
  }

  window.EditorFormWrites = {
    write: writeField,
    idle: () => writes,   // resolved once the values given so far are written
    watch(container) { if (!watched.includes(container)) watched.push(container); },
    // step 99-notes: another writing the same gestures wait for: {pending(), write()}; write()
    // resolves to false when the text was refused, and the gesture stops there
    hold(other) { others.push(other); },
  };

  // Step 39: one GET /api/overlay/fields per revision, for the list of this panel and for the
  // fields drawn on the page (formulaire.js) together. Both ask readFields(): the read of the
  // revision shown, asked once; a field write that ends (written or refused) drops it, so the
  // reads that follow it ask again. Each side keeps its own rule on what the reply may show (a
  // value read before a newer click is not shown, a write under way reloads at its end).
  let fieldsRead = null;  // {revision, reply}: the read of `revision`, a promise
  function readFields() {
    const doc = Editor.state.doc;
    const revision = doc ? doc.revision : null;
    if (!fieldsRead || fieldsRead.revision !== revision) {
      const entry = { revision, reply: call("/api/overlay/fields") };
      // a refused read is asked again by the next one
      entry.reply.catch(() => { if (fieldsRead === entry) fieldsRead = null; });
      fieldsRead = entry;
    }
    return fieldsRead.reply;
  }
  window.EditorFormFields = { read: readFields };

  function keyOf(field) {
    return field.page + ":" + field.xref;
  }

  function fieldControl(field, radios) {
    const ro = field.readonly;
    const wrap = document.createElement("label");
    wrap.className = "e03-field fr";
    const name = document.createElement("span");
    name.className = "lb";
    name.textContent = field.name;
    let control;
    if (field.kind === "checkbox") {
      // a check box is a row of the mock-up .choices: the box, then its name
      wrap.classList.add("e03-check");
      name.className = "";
      control = document.createElement("input");
      control.type = "checkbox";
      control.checked = field.value;
      control.addEventListener("change", () => setField(field, control.checked));
      wrap.append(control, name);
    } else if (field.kind === "text") {
      control = document.createElement(field.multiline ? "textarea" : "input");
      if (!field.multiline) control.type = "text";
      control.value = field.value;
      if (field.maxlen) control.maxLength = field.maxlen;
      // Typed text is pending until written: on leaving the field (Tab, click
      // elsewhere), on Entrée, or before any save or opening (flushFields).
      const shown = control.value;
      control.addEventListener("input", () => { control.pending = true; });
      control.commit = () => {
        if (!control.pending) return;
        control.pending = false;
        if (control.value !== shown) setField(field, control.value);
      };
      control.addEventListener("change", control.commit);
      control.addEventListener("blur", control.commit);
      // Entrée writes even a text carried over a rebuild of the list (renderForm sets the value
      // by script, so the control fires no change): it was lost until the field was left
      if (!field.multiline) control.addEventListener("keydown", (e) => { if (e.key === "Enter") control.commit(); });
      wrap.append(name, control);
    } else {
      control = document.createElement("select");
      if (field.multiselect) {
        // Multiple choice list (step 08): every chosen option is selected.
        control.multiple = true;
        for (const o of field.options) {
          const option = document.createElement("option");
          option.value = o.value;
          option.textContent = o.label;
          option.selected = (field.values || []).includes(o.value);
          control.appendChild(option);
        }
        control.size = Math.min(Math.max(control.options.length, 2), 6);
        control.addEventListener("change", () =>
          setField(field, [...control.selectedOptions].map((o) => o.value)));
        wrap.append(name, control);
        control.disabled = ro;
        control.dataset.key = keyOf(field);
        if (ro) wrap.appendChild(paragraph("lecture seule", "e03-ro"));
        return wrap;
      }
      if (field.editable && field.value && !field.options.some((o) => o.value === field.value)) {
        // Free value of an editable combo box (typed on the page, step 08).
        const free = document.createElement("option");
        free.value = field.value;
        free.textContent = field.value;
        control.appendChild(free);
      } else if (field.kind !== "listbox" && !field.options.some((o) => o.value === field.value)) {
        // a list box without value shows its choices only, none selected (03/B22)
        const empty = document.createElement("option");
        empty.value = "";
        empty.textContent = "";
        empty.disabled = true;
        control.appendChild(empty);
      }
      for (const o of field.options) {
        const option = document.createElement("option");
        option.value = o.value;
        option.textContent = o.label;
        control.appendChild(option);
      }
      if (field.kind === "listbox") control.size = Math.min(Math.max(control.options.length, 2), 6);
      control.value = field.value;
      control.addEventListener("change", () => setField(field, control.value));
      wrap.append(name, control);
    }
    control.disabled = ro;
    control.dataset.key = keyOf(field);
    if (ro) wrap.appendChild(paragraph("lecture seule", "e03-ro"));
    return wrap;
  }

  function radioGroup(name, buttons) {
    const set = document.createElement("fieldset");
    set.className = "fr";
    const legend = document.createElement("legend");
    legend.className = "lb";
    legend.textContent = name;
    set.appendChild(legend);
    const choices = document.createElement("div");
    choices.className = "choices";
    set.appendChild(choices);
    const group = "e03-radio-" + buttons[0].page + "-" + name;
    for (const field of buttons) {
      const label = document.createElement("label");
      const input = document.createElement("input");
      input.type = "radio";
      input.name = group;
      input.checked = field.value;
      input.disabled = field.readonly;
      input.dataset.key = keyOf(field);
      input.addEventListener("change", () => { if (input.checked) setField(field, true); });
      // Ctrl+click on the chosen radio unchooses the group, as on the page (formulaire.js, B09 of step 11)
      if (window.EditorFormGestures) {
        window.EditorFormGestures.untickOnCtrlClick(input, () => choices.querySelectorAll('input[type="radio"]'),
          () => setField(field, false));
      }
      label.append(input, field.on_state);
      choices.appendChild(label);
    }
    if (buttons.some((f) => f.readonly)) set.appendChild(paragraph("lecture seule", "e03-ro"));
    return set;
  }

  // The row of a signature field (a widget of `others`, drawn on the page by formulaire.js):
  // its name and its state, « signé » or « à signer », the `signed` of the engine the page
  // reads too. Nothing to type in: the field is signed on the page. The state carries the key
  // page:xref and takes the caret (Tab, or a click anywhere on the row), so the field is
  // aimed at as the other kinds are (formulaire.js, step 46).
  function signatureRow(widget) {
    const row = document.createElement("div");
    row.className = "fr e03-sign";
    const name = document.createElement("span");
    name.className = "lb";
    name.textContent = widget.name;
    const state = document.createElement("span");
    state.className = "e03-sign-state";
    state.classList.toggle("is-signed", !!widget.signed);
    state.textContent = widget.signed ? "signé" : "à signer";
    state.tabIndex = 0;
    state.setAttribute("role", "note");
    state.setAttribute("aria-label", "Champ de signature " + widget.name + "\u00a0: " + state.textContent);
    state.dataset.key = keyOf(widget);
    row.addEventListener("click", () => { if (document.activeElement !== state) state.focus({ preventScroll: true }); });
    row.append(name, state);
    return row;
  }

  // Rebuilds the panel without losing the keyboard: the control that had the
  // focus is focused again in the new panel, with its caret and its pending text,
  // as long as the panel shows the same document (same doc_token). For another
  // document, or after an undo or a redo, the pending text is never carried
  // over (the same page:xref may be another field) and the user is told.
  function renderForm(data) {
    const active = formBox.contains(document.activeElement) ? document.activeElement : null;
    const caret = active && typeof active.selectionStart === "number"
      ? [active.selectionStart, active.selectionEnd, active.selectionDirection] : null;
    // Chrome fires blur on the focused control as it is removed: the pending
    // text moves to the new control instead of being written by that blur.
    const pending = active && active.pending;
    if (pending) active.pending = false;
    const same = data.doc_token === formToken;
    if (!same) {
      formGen++;
      formToken = data.doc_token;
      if (pending) {
        const label = active.closest("label");
        const name = label && label.querySelector("span") ? label.querySelector("span").textContent : "";
        Editor.notify("error", "Le document a changé entre-temps\u00a0: saisissez de nouveau le champ « " + name + " ».");
      }
    }
    for (const f of data.fields) f.gen = formGen;
    const box = document.createDocumentFragment();
    buildForm(data, box);
    formBox.replaceChildren(box);
    const next = same && active && active.dataset.key
      && formBox.querySelector('[data-key="' + active.dataset.key + '"]');
    if (!next || next.disabled) return;
    if (pending) {
      next.value = active.value;
      next.pending = true;
    }
    next.focus({ preventScroll: true });
    if (caret) next.setSelectionRange(...caret);
  }

  function buildForm(data, box) {
    if (data.xfa) {
      box.appendChild(paragraph(data.fields.length
        ? "Ce formulaire est en partie d'un type non pris en charge (XFA)\u00a0: seuls les champs listés ci-dessous peuvent être remplis."
        : "Ce type de formulaire (XFA) n'est pas pris en charge.", "e03-warning"));
    }
    // the signature fields come apart from the fields that are filled (`others`); each has its row
    const signatures = (data.others || []).filter((w) => w.kind === "signature");
    if (!data.fields.length && !signatures.length) {
      box.appendChild(paragraph("Ce document n'a aucun champ de formulaire."));
      Editor.setTaskBadge("formulaire", 0);
      return;
    }
    const pages = new Map();
    // a page that holds signature fields only has its list too, in the order of the pages
    for (const no of [...new Set(data.fields.concat(signatures).map((f) => f.page))].sort((a, b) => a - b)) pages.set(no, []);
    // each page lists its fields in their order of tabulation, the order of Tab (step 30)
    const fieldsInOrder = data.fields.map((f, i) => [f, i])
      .sort((a, b) => a[0].page - b[0].page || (a[0].tab ?? a[1]) - (b[0].tab ?? b[1]) || a[1] - b[1]).map(([f]) => f);
    for (const f of fieldsInOrder) {
      if (!pages.has(f.page)) pages.set(f.page, []);
      pages.get(f.page).push(f);
    }
    let total = 0;
    for (const [pageNo, fields] of pages) {
      const section = document.createElement("section");
      // header of the list of a page (mock-up .frm-h): the page, and its number of fields
      const head = document.createElement("div");
      head.className = "frm-h";
      const title = document.createElement("h3");
      title.className = "cap";
      title.textContent = "Page " + (pageNo + 1);
      const count = document.createElement("span");
      count.className = "lb";
      head.append(title, count);
      section.appendChild(head);
      let shown = 0;
      const radios = new Map();
      for (const f of fields) {
        if (f.kind !== "radio") continue;
        if (!radios.has(f.name)) radios.set(f.name, []);
        radios.get(f.name).push(f);
      }
      const done = new Set();
      for (const f of fields) {
        if (f.kind === "radio") {
          if (done.has(f.name)) continue;
          done.add(f.name);
          section.appendChild(radioGroup(f.name, radios.get(f.name)));
        } else {
          section.appendChild(fieldControl(f));
        }
        shown++;
      }
      // after the fields that are filled, as Tab reaches them on the page
      for (const w of signatures) {
        if (w.page !== pageNo) continue;
        section.appendChild(signatureRow(w));
        shown++;
      }
      count.textContent = shown + (shown > 1 ? " champs" : " champ");
      total += shown;
      box.appendChild(section);
    }
    Editor.setTaskBadge("formulaire", total);
  }

  async function loadForm(force) {
    const doc = Editor.state.doc;
    if (!formBox) return;
    if (!doc) {
      formRevision = null;
      formBox.textContent = "";
      formBox.appendChild(paragraph("Aucun document ouvert."));
      Editor.setTaskBadge("formulaire", 0);
      return;
    }
    if (!force && doc.revision === formRevision) return;
    formRevision = doc.revision;
    const ticket = ++formRequest;
    let data;
    try {
      data = await readFields();
    } catch (e) {
      return;
    }
    if (ticket !== formRequest) return;
    // Values read while a field write is still queued are older than the panel:
    // shown, they would undo the choice on screen (and a test or a user would see
    // a state the document never had). The write under way reloads the panel.
    if (!force && writing > 0) {
      formRevision = null;
      return;
    }
    renderForm(data);
  }

  Editor.registerPanel({ id: "form", title: "Formulaire", render: (container) => {
    formBox = container;
    formBox.classList.add("e03-form");
    // the header of a page of the list (.frm-h) sticks under the sticky header of the panel
    // (.ph), never under it: its offset follows the height of that header
    const head = formBox.previousElementSibling;
    if (head && head.classList.contains("ph") && window.ResizeObserver) {
      new ResizeObserver(() => formBox.style.setProperty("--frm-top", head.offsetHeight + "px")).observe(head);
    }
    loadForm(false);
  }});
  Editor.on("change", () => { loadForm(false); });

  // Every way to save, print or leave the document (the buttons Enregistrer,
  // Enregistrer sous, Ouvrir, Imprimer, Annuler, Rétablir and Ctrl+S, Ctrl+Maj+S,
  // Ctrl+O, Ctrl+P) first writes
  // the field being typed and waits for the writes under way: the file then
  // holds the values the panel shows. The event is held in the capture phase
  // and replayed once, so the action of core.js runs exactly once.
  function mustWait() {
    const active = document.activeElement;
    return writing > 0 || !!(ownsField(active) && active.pending) || others.some((o) => o.pending());
  }

  function holdUntilWritten(e, replay) {
    if (!mustWait()) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const active = document.activeElement;
    if (ownsField(active) && active.commit) active.commit();
    const more = others.filter((o) => o.pending()).map((o) => o.write());
    if (!more.length) { writes.then(replay); return; }
    Promise.all(more).then(async (done) => { await writes; if (!done.includes(false)) replay(); });
  }

  // The gestures that close or replace the document (Ctrl+W, « Fermer le document », the closing
  // of a tab or of the window, Ctrl+N, « Images vers PDF ») are not in the lists below: they all
  // ask Editor.mayApplyTexts() first (closeDocument, askClose and api() of core.js), so the field
  // being typed is written there, before the engine is asked whether a change is not saved.
  if (Editor.holdTexts) {
    Editor.holdTexts({ ask: async () => {
      const active = document.activeElement;
      if (ownsField(active) && active.commit) active.commit();
      if (writing > 0) await writes;
      return true;
    } });
  }

  let replaying = false;
  let history = Promise.resolve();
  document.addEventListener("click", (e) => {
    const button = !replaying && e.target.closest &&
      e.target.closest("#btn-save, #btn-save-as, #btn-open, #btn-print, #btn-undo, #btn-redo");
    if (!button) return;
    holdUntilWritten(e, () => {
      replaying = true;
      try { button.click(); } finally { replaying = false; }
    });
  }, true);

  document.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || document.querySelector("dialog[open]")) return;
    const key = e.key.toLowerCase();
    if (key === "s") holdUntilWritten(e, () => (e.shiftKey ? Editor.saveAs() : Editor.save()));
    else if (key === "o") holdUntilWritten(e, () => Editor.open());
    // same key as core.js (Ctrl+P without Maj): the print view then asks the images of
    // the revision that holds the value typed
    else if (key === "p" && !e.shiftKey) holdUntilWritten(e, () => Editor.print && Editor.print());
    else if (key === "z" || key === "y") {
      // Ctrl+Z and Ctrl+Y outside a typing control (core.js leaves them to the
      // control there) wait as the buttons do: replayed as a click on them.
      const t = e.target;
      const typing = t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable);
      if (typing) return;
      const redo = key === "y" || e.shiftKey;
      // Step 45, B17: on a button of the panel « Mise en forme » of a case of « Texte » being typed
      // (a swatch of the palette of tints, « Gras » reached by Tab), the key travels the history of
      // that case, as in its field; it never reaches the history of the PDF (core.js sees it played)
      const slot = document.getElementById("panel-slot");
      if (active && active.view && cases.indexOf(active) >= 0 && slot && slot.contains(t)) {
        e.preventDefault();
        e.stopImmediatePropagation();
        active.ed.travel(!redo);
        placeCase(active);
        return;
      }
      holdUntilWritten(e, () => {
        // held keys are replayed one after the other: each waits for the
        // document the previous one gave, so Ctrl+Z then Ctrl+Y both apply
        history = history.then(() => new Promise((resolve) => {
          const button = document.getElementById(redo ? "btn-redo" : "btn-undo");
          if (!button || button.disabled) { resolve(); return; }
          const before = Editor.state.doc && Editor.state.doc.revision;
          let finished = false;
          const done = () => {
            if (finished || (Editor.state.doc && Editor.state.doc.revision === before)) return;
            finished = true;
            clearTimeout(timer);
            resolve();
          };
          const timer = setTimeout(resolve, 5000);
          Editor.on("change", done);
          replaying = true;
          try { button.click(); } finally { replaying = false; }
        }));
      });
    }
  }, true);

  // A file dropped in the browser is held the same way and dropped again once
  // the field is written (core.js then asks before leaving the modified
  // document). In the window, Python opens the dropped path through
  // Editor._openPath, which waits for the writes too; whatever the order, a
  // write never reaches the next document (revision checked by the server).
  let dropping = false;
  document.addEventListener("drop", (e) => {
    if (dropping) return;
    if (Editor.native) {
      const active = document.activeElement;
      if (ownsField(active) && active.commit) active.commit();
      return;
    }
    const files = e.dataTransfer ? [...e.dataTransfer.files] : [];
    const target = e.target;
    holdUntilWritten(e, () => {
      const dt = new DataTransfer();
      for (const f of files) dt.items.add(f);
      dropping = true;
      try {
        target.dispatchEvent(new DragEvent("drop", { dataTransfer: dt, bubbles: true, cancelable: true }));
      } finally { dropping = false; }
    });
  }, true);
  const openPath = Editor._openPath;
  Editor._openPath = (path) => {
    const active = document.activeElement;
    if (ownsField(active) && active.commit) active.commit();
    return writes.then(() => openPath(path));
  };
})();
