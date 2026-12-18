/*
 * tampons.js: the tool « Numéros et tampons » of step 53, task « Ajouter ».
 *
 * A window (.dlg, as the windows of pages.js) sets the pages (the scopes of Editor.pageScope,
 * pages.js: whole document, current page, pages chosen, a range), the content (page number,
 * header or footer, « Copie », « Reçu le » and the date of the day, free text), the place
 * (six), the margin, the font, the size and the colour. The preview shows the current page
 * with the stamp (POST /api/tampons/preview, in the background, once the settings rest for a
 * moment); « Valider » lays it (POST /api/tampons/stamp, one step of undo) and the messages
 * say how many pages took it and which ones were too small.
 * Colours of the window: the variables of app.css only; the colour of the stamp is data.
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;

  const PREVIEW_WIDTH = 260;
  const PREVIEW_DELAY = 250;

  const style = document.createElement("style");
  // The window holds in the height of the browser window (app.css clips every dialog, overflow
  // hidden): header and buttons stay in sight, the settings between them scroll, and the preview
  // keeps the whole page within a share of that height.
  style.textContent = `
    #tampons-dialog > form { display: flex; flex-direction: column; max-height: calc(100vh - 2em - 6px); }
    #tampons-dialog .dlg-h, #tampons-dialog .dlg-f { flex: none; }
    #tampons-dialog .dlg-c { flex: 1 1 auto; min-height: 0; overflow-y: auto; }
    #tampons-dialog .tampons-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }
    #tampons-dialog .tampons-preview { display: block; max-width: ${PREVIEW_WIDTH}px; max-height: 40vh; margin: 4px auto;
      background: var(--page); box-shadow: 0 0 0 1px var(--line); }
    #tampons-dialog .tampons-status { color: var(--warn); background: var(--warn-bg);
      padding: 2px 8px; border-radius: 3px; }
    @media (min-width: 900px) {
      #tampons-dialog { width: 860px; }
      #tampons-dialog .dlg-c { display: grid; grid-template-columns: minmax(0, 1fr) ${PREVIEW_WIDTH + 20}px;
        gap: 0 22px; align-items: start; }
      #tampons-dialog .tampons-side { position: sticky; top: 0; }
    }
    /* 57/B06: in one column, the preview comes first and stays at the top while the settings
       under it scroll, so it is seen without scrolling and while « Place » or « Taille » change */
    @media (max-width: 899.98px) {
      #tampons-dialog .dlg-c { display: grid; grid-template-columns: minmax(0, 1fr); align-items: start;
        scroll-padding-top: calc(28vh + 40px); }
      #tampons-dialog .tampons-side { order: -1; position: sticky; top: 0; z-index: 1; background: var(--chrome);
        padding-bottom: 4px; }
      #tampons-dialog .tampons-preview { max-height: 28vh; }
    }
  `;
  document.head.appendChild(style);

  const MESSAGES = {
    stamp_bad_text: "Écrivez le texte du tampon, sur une seule ligne, en 200 caractères au plus.",
    stamp_bad_margin: "La marge va de 0 à 144 points.",
    stamp_bad_size: "La taille va de 6 à 72 points.",
    stamp_bad_first: "Le premier numéro va de 0 à 99999.",
    stamp_bad_color: "Choisissez une couleur.",
    stamp_glyph: "Un caractère du texte ne peut pas être écrit\u00a0: retirez-le.",
    stale_revision: "Le document a changé entre-temps\u00a0: les pages sont à jour, recommencez.",
    stamp_no_page_fits: (d) => "Aucune page n'est assez grande pour ce tampon\u00a0: réduisez la taille ou la marge." +
      ((d.skipped || []).length ? " Pages trop petites\u00a0: " + d.skipped.join(", ") + "." : ""),
  };

  function messageOf(e) {
    const m = MESSAGES[e && e.code];
    if (typeof m === "function") return m((e && e.data) || {});
    if (m) return m;
    if (e && /^stamp_/.test(e.code || "")) return "Ce réglage du tampon n'est pas possible.";
    return Editor.messageFor(e);
  }

  const PLACES = [["top-left", "En haut à gauche"], ["top-center", "En haut au centre"],
    ["top-right", "En haut à droite"], ["bottom-left", "En bas à gauche"],
    ["bottom-center", "En bas au centre"], ["bottom-right", "En bas à droite"]];
  const options = (list, chosen) => list.map(([v, t]) =>
    '<option value="' + v + '"' + (v === chosen ? " selected" : "") + ">" + t + "</option>").join("");

  let dialog = null;
  let field = null;
  let refs = null;
  let timer = null;
  let seq = 0;
  let busy = false;
  let drawn = null;  // the revision of the document the preview shows
  // Who wrote #tampons-error: "preview" or "pose". A drawing of the preview hides only its own
  // refusal; the refusal of a pose stays until the human acts again (step 57, 53 B18).
  let errorFrom = null;
  // The field a refusal of the pose names: the focus goes there after it (step 57, 53 B13).
  const FIELD_OF = { stamp_bad_text: "text", stamp_glyph: "text", stamp_bad_margin: "margin",
    stamp_bad_size: "size", stamp_bad_first: "first", stamp_bad_color: "color" };

  function build() {
    dialog = document.createElement("dialog");
    dialog.id = "tampons-dialog";
    dialog.className = "dlg";
    dialog.setAttribute("aria-labelledby", "tampons-title");
    dialog.innerHTML = '<form method="dialog"><div class="dlg-h"><h2 id="tampons-title"></h2>' +
      '<button type="button" class="tb icon dlg-close" aria-label="Fermer" title="Fermer"></button></div>' +
      '<div class="dlg-c"><div class="tampons-settings">' +
      '<label><span class="lb">Contenu</span> <select id="tampons-kind" class="in">' +
      options([["number", "Numéro de page"], ["header", "En-tête ou pied de page"], ["copy", "Copie"],
        ["received", "Reçu le et la date du jour"], ["free", "Texte libre"]], "number") + "</select></label>" +
      '<div class="tampons-grid tampons-number">' +
      '<label><span class="lb">Forme du numéro</span> <select id="tampons-format" class="in">' +
      options([["n", "3"], ["n_total", "3 / 12"], ["page_n_total", "Page 3 sur 12"]], "n") + "</select></label>" +
      '<label><span class="lb">Premier numéro</span> <input id="tampons-first" class="in" type="number" min="0" max="99999" step="1" value="1"></label></div>' +
      '<label class="tampons-text"><span class="lb">Texte</span> <input id="tampons-text" class="in" type="text" maxlength="200" autocomplete="off"></label>' +
      '<div class="tampons-grid">' +
      '<label><span class="lb">Place</span> <select id="tampons-place" class="in">' + options(PLACES, "bottom-center") + "</select></label>" +
      '<label><span class="lb">Marge (points)</span> <input id="tampons-margin" class="in" type="number" min="0" max="144" step="1" value="28"></label>' +
      '<label><span class="lb">Police</span> <select id="tampons-font" class="in">' +
      options([["sans", "Helvetica"], ["serif", "Times"], ["mono", "Courier"]], "sans") + "</select></label>" +
      '<label><span class="lb">Taille (points)</span> <input id="tampons-size" class="in" type="number" min="6" max="72" step="1" value="10"></label>' +
      '<label><span class="lb">Couleur</span> <input id="tampons-color" class="in" type="color" value="#000000"></label></div></div>' +
      '<div class="tampons-side"><p class="lb" id="tampons-preview-label">Aperçu</p>' +
      '<img id="tampons-preview" class="tampons-preview" alt="" aria-labelledby="tampons-preview-label">' +
      '<p id="tampons-preview-note" class="lb" hidden></p>' +
      '<p id="tampons-error" class="error" role="alert" hidden></p>' +
      '<p id="tampons-status" class="tampons-status" role="status" hidden></p></div></div>' +
      '<div class="actions dlg-f"><span class="grow"></span><button type="submit" class="btn lg primary" value="ok">Valider</button>' +
      '<button type="submit" class="btn lg ghost" value="cancel" formnovalidate>Fermer</button></div></form>';
    dialog.querySelector("h2").textContent = "Numéros et tampons";
    dialog.querySelector(".dlg-close").appendChild(Editor.icon("x"));
    const $ = (id) => dialog.querySelector("#" + id);
    refs = { kind: $("tampons-kind"), format: $("tampons-format"), first: $("tampons-first"),
      text: $("tampons-text"), place: $("tampons-place"), margin: $("tampons-margin"),
      font: $("tampons-font"), size: $("tampons-size"), color: $("tampons-color"),
      preview: $("tampons-preview"), note: $("tampons-preview-note"), error: $("tampons-error"),
      status: $("tampons-status"), ok: dialog.querySelector('button[value="ok"]') };
    field = Editor.pageScope.field(schedule);
    const settings = dialog.querySelector(".tampons-settings");
    settings.insertBefore(field.element, settings.firstChild);
    dialog.addEventListener("input", (e) => { gesture(); if (!field.element.contains(e.target)) schedule(); });
    dialog.addEventListener("change", (e) => { gesture(); if (!field.element.contains(e.target)) schedule(); });
    refs.kind.addEventListener("change", () => {
      // a header goes to the top, a footer or a number to the bottom: the place of the kind chosen
      if (refs.kind.value === "header" && refs.place.value.startsWith("bottom")) refs.place.value = "top-center";
      shapeFields();
    });
    dialog.querySelector("form").addEventListener("submit", (e) => {
      if (!e.submitter || e.submitter.value !== "ok") return;
      e.preventDefault();
      validate();
    });
    dialog.addEventListener("cancel", (e) => { if (busy) e.preventDefault(); });
    dialog.addEventListener("close", () => { clearTimeout(timer); seq++; });
    document.body.appendChild(dialog);
  }

  // a setting or a scope changed by the human: the refusal of the pose is read, it goes
  function gesture() {
    if (errorFrom === "pose") { refs.error.hidden = true; errorFrom = null; }
  }

  function shapeFields() {
    const kind = refs.kind.value;
    dialog.querySelector(".tampons-number").hidden = kind !== "number";
    dialog.querySelector(".tampons-text").hidden = kind !== "header" && kind !== "free";
  }

  function spec() {
    const kind = refs.kind.value;
    return {
      kind: kind === "header" || kind === "free" ? "text" : kind,
      format: refs.format.value,
      first: Number(refs.first.value),
      text: refs.text.value,
      place: refs.place.value,
      margin: Number(refs.margin.value),
      font: refs.font.value,
      size: Number(refs.size.value),
      color: refs.color.value,
    };
  }

  // The preview waits for the settings to rest PREVIEW_DELAY ms: one request, not one per key.
  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(preview, PREVIEW_DELAY);
  }

  async function preview() {
    const doc = Editor.state.doc;
    if (!doc || !dialog.open) return;
    const mine = ++seq;
    const page = Editor.state.page;
    const scope = await field.read(true);
    if (mine !== seq) return;
    const zoom = PREVIEW_WIDTH / (doc.pages[page].width || PREVIEW_WIDTH);
    try {
      const got = await Editor.api("/api/tampons/preview", { quiet: true, background: true,
        json: { stamp: spec(), page, pages: scope ? scope.pages : [page], zoom, revision: doc.revision } });
      if (mine !== seq) return;
      drawn = doc.revision;
      refs.preview.src = got.image;
      refs.preview.alt = "Aperçu de la page " + (page + 1) + " avec le tampon";
      const notes = [];
      if (!got.fits) notes.push("Cette page est trop petite pour le tampon\u00a0: elle serait laissée sans tampon.");
      if (scope && !got.in_range) notes.push("La page courante n'est pas dans les pages choisies\u00a0: rien n'y sera posé.");
      refs.note.textContent = notes.join(" ");
      refs.note.hidden = !notes.length;
      if (errorFrom !== "pose") { refs.error.hidden = true; errorFrom = null; }
    } catch (e) {
      if (mine !== seq) return;
      if (errorFrom === "pose") return;
      refs.error.textContent = messageOf(e);
      refs.error.hidden = false;
      errorFrom = "preview";
    }
  }

  function working(on) {
    busy = on;
    refs.ok.disabled = on;
    refs.status.textContent = "Pose des tampons en cours…";
    refs.status.hidden = !on;
  }

  async function validate() {
    if (busy) return;
    const doc = Editor.state.doc;
    if (!doc) return;
    const scope = await field.read();
    if (!scope) return;
    clearTimeout(timer);
    seq++;
    working(true);
    let info;
    try {
      info = await Editor.api("/api/tampons/stamp", { quiet: true,
        json: { stamp: spec(), pages: scope.pages, revision: doc.revision } });
    } catch (e) {
      working(false);
      refs.error.textContent = messageOf(e);
      refs.error.hidden = false;
      errorFrom = "pose";
      // A refusal never leaves the focus outside the window (« Valider », disabled during the
      // request, lost it): on the field the refusal names, else on « Valider ».
      const named = refs[FIELD_OF[e && e.code]];
      if (named && !named.closest("[hidden]")) named.focus();
      else if (!dialog.contains(document.activeElement)) refs.ok.focus();
      // the document of now: the choice of pages asked again (B16), the preview drawn again (B17)
      if (e && e.code === "stale_revision") {
        Editor.refresh().then(() => field.reset({ stale: true })).catch(() => {});
      }
      return;
    }
    working(false);
    dialog.close("ok");
    await Editor.refresh();
    Editor.notify("success", "Tampon posé sur " + info.stamped + (info.stamped > 1 ? " pages." : " page."));
    if (info.skipped && info.skipped.length) {
      Editor.notify("warning", (info.skipped.length > 1 ? "Pages trop petites pour le tampon, laissées sans tampon\u00a0: "
        : "Page trop petite pour le tampon, laissée sans tampon\u00a0: ") + info.skipped.join(", ") + ".");
    }
  }

  async function open() {
    if (busy || !Editor.state.doc) return;
    if (Editor.inputPending && Editor.inputPending() && !(await Editor.mayDropInput())) return;
    if (!dialog) build();
    field.reset();
    refs.error.hidden = true;
    errorFrom = null;
    refs.note.hidden = true;
    refs.preview.removeAttribute("src");
    shapeFields();
    dialog.showModal();
    refs.kind.focus();
    preview();
  }

  const button = Editor.registerTool({ id: "tampons", label: "Numéros et tampons", group: "ajouter", task: "ajouter",
    icon: "pages", hint: "Numéro de page, en-tête, pied de page ou mention posés sur plusieurs pages",
    onClick: () => open() });
  const update = () => { button.disabled = !Editor.state.doc; };
  Editor.on("change", update);
  // The document read again while the window is open (a refusal on a stale view, by the pose or
  // by the reading of a range): the preview is asked again on the document of now (B17).
  Editor.on("change", () => {
    const doc = Editor.state.doc;
    if (dialog && dialog.open && doc && doc.revision !== drawn) schedule();
  });
  update();
})();
