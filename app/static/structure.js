/*
 * structure.js: panel "Structure" (step 06).
 *
 * Shows what GET /api/structure reads (metadata, protection, pending redactions,
 * bookmarks, fonts, objects) and reloads it whenever the revision of the document
 * changes (any operation, undo and redo included), only while the panel is shown (step
 * 39: see sync below); the badge of the rail comes from GET /api/compteurs at every
 * revision. Writes carry the revision read:
 * POST /api/structure/metadata, /redactions/apply and /redactions/remove (then GET /leftovers and
 * POST /leftovers/remove: what a redaction does not reach). Since step 13
 * the section « Protection » only reads the protection: setting, changing or removing it
 * is the task « Protection » (protection.js); no password field lives here any more.
 *
 * Step 51: the section « Caviardages en attente » opens « Zone à masquer » and « Chercher et
 * masquer » (caviarder.js, which reads its messages in window.EditorStructure), and metadata
 * typed but not applied are applied before a save (watchCalls, below).
 *
 * It also gives the French message of the refusal of a scan word by
 * POST /api/textedit/replace (code textedit_scan_word), read on Editor.api as
 * ocr.js does, so that the base does not show its generic message.
 */
(function () {
  "use strict";

  const MESSAGES = {
    structure_bad_request: "Cette action n'a pas abouti. Réessayez.",
    structure_stale: "Le document a changé entre-temps\u00a0: le panneau Structure est à jour, recommencez.",
    structure_field_too_long: "Un champ des métadonnées dépasse 1 000 caractères.",
    structure_control_char: "Un champ des métadonnées contient un caractère invisible (retour à la ligne, tabulation…)\u00a0: retirez-le.",
    structure_xmp_unreadable: "Les métadonnées de ce PDF ne peuvent pas être modifiées\u00a0: elles sont illisibles.",
    structure_no_such_page: "Cette page n'existe pas.",
    structure_no_redaction: "Aucun caviardage en attente à cet endroit.",
    structure_bad_password: "Le mot de passe doit compter de 1 à 40 caractères, lettres sans accent, chiffres, espaces ou signes du clavier.",
    structure_password_mismatch: "Les deux saisies du mot de passe diffèrent.",
    structure_unsaved_changes: "Le document a des modifications non enregistrées\u00a0: enregistrez-le d'abord.",
    structure_signed: "Ce PDF porte une signature numérique\u00a0: sa protection ne peut pas être changée.",
    structure_restricted: "Ce PDF porte des restrictions dont le mot de passe des droits est inconnu\u00a0: sa protection ne peut pas être changée.",
    structure_not_owner: "Ce PDF a été ouvert avec son mot de passe d'ouverture. Pour changer sa protection, rouvrez-le avec son mot de passe des droits.",
    structure_not_protected: "Ce PDF n'est pas protégé.",
    structure_is_directory: "Ce chemin désigne un dossier\u00a0: indiquez un nom de fichier .pdf.",
    structure_not_pdf_path: "Le nom du fichier doit se terminer par .pdf.",
    structure_folder_not_found: "Le dossier de destination n'existe pas.",
    structure_relative_path: "Indiquez le chemin complet du fichier, lecteur compris.",
    structure_file_exists: "Ce fichier existe déjà.",
    structure_write_failed: "L'écriture du fichier a échoué\u00a0; le fichier de destination est intact.",
    // step 51: the marks drawn and « Chercher et masquer » (caviarder.js reads them here)
    structure_bad_zone: "Cette zone est vide ou hors de la page\u00a0: tracez-la de nouveau.",
    structure_no_such_mark: "Cette zone à masquer n'existe plus\u00a0: la page est à jour.",
    structure_mark_not_editable: "Cette zone couvre plusieurs lignes\u00a0: elle ne se déplace pas. Supprimez-la puis tracez-en une autre.",
    structure_nothing_to_find: "Cochez un motif ou saisissez un mot à chercher.",
    structure_find_text_too_long: "Le texte à chercher dépasse 200 caractères.",
    textedit_scan_word: "Ce mot fait partie d'un scan\u00a0: « Corriger le texte » laisserait l'ancien mot dans l'image. Corrigez-le avec « Corriger le scan ».",
  };
  const CODES = Object.keys(MESSAGES);
  const APPLY_FAILED = "Rien n'a été appliqué\u00a0: le texte sous les zones à masquer reste lisible dans le fichier. " +
    "Les zones restent en attente.";
  // 51/B27: the refusal by the rule of B19 says its own cause, no word nor value of the document
  const unfilteredFailed = (page) => "Rien n'a été appliqué\u00a0: " +
    (page ? "la page " + page : "une page à caviarder") + " dessine une image ou un texte par un motif, " +
    "un masque ou une police que le caviardage ne sait pas effacer, et ce contenu resterait dans le fichier. " +
    "Les zones restent en attente.";
  // 51/B30: a shading the redaction cannot erase is a cause of its own
  const shadingFailed = (page) => "Rien n'a été appliqué\u00a0: " +
    (page ? "la page " + page : "une page à caviarder") + " dessine un dégradé que le caviardage " +
    "ne sait pas effacer, et ce dégradé resterait dans le fichier. Les zones restent en attente.";
  const failedPage = (e) => Number.isInteger(e.data.page) ? e.data.page : null;
  const applyFailed = (e) => e.data.cause === "unfiltered_content" ? unfilteredFailed(failedPage(e))
    : e.data.cause === "unfiltered_shading" ? shadingFailed(failedPage(e)) : APPLY_FAILED;
  window.EditorStructure = { messages: MESSAGES };
  const FIELDS = [["title", "Titre"], ["author", "Auteur"], ["subject", "Sujet"],
    ["keywords", "Mots-clés"], ["creator", "Application"], ["producer", "Producteur"]];
  const MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
    "septembre", "octobre", "novembre", "décembre"];
  const EMBEDDING = { embedded: "embarquée", partial: "partielle", none: "non embarquée" };
  const ANNOTATIONS = {
    Text: "Note", FreeText: "Texte libre", Line: "Ligne", Square: "Rectangle", Circle: "Ellipse",
    Polygon: "Polygone", PolyLine: "Ligne brisée", Highlight: "Surlignage", Underline: "Soulignement",
    Squiggly: "Soulignement ondulé", StrikeOut: "Texte barré", Stamp: "Tampon", Caret: "Insertion",
    Ink: "Dessin à main levée", Popup: "Bulle de note", FileAttachment: "Pièce jointe",
    Sound: "Son", Redact: "Caviardage", Link: "Lien", Widget: "Champ de formulaire",
  };

  let body = null;
  let data = null; // GET /api/structure
  let loading = 0;
  let unread = false; // the last read of the revision held failed: said in the panel, with a retry
  let busy = false;
  // 57 point 11: the revision a refused operation of the engine leaves behind (see adoptRefusal)
  let adopting = null;
  // The fields of the metadata typed and not applied yet, and the revision they were typed at
  // (a revision never repeats, across documents either). The inputs keep what was typed while
  // the revision stays (a change of task or the panel closed only hide them); at another
  // revision the panel is read again, so what was typed is dropped: the user is told, as
  // « Formulaire » does for a pending text (overlay.js).
  const typed = new Set();
  let typedAt = null;
  // The inputs of the metadata drawn last, what each showed once filled, the revision and the
  // values of the document they were drawn for (step 51: read again before a save).
  let metaForm = null;

  // A field the user did not touch sends the value of the document, never what the field
  // could hold of it: the engine leaves a value equal to the current one alone.
  function metadataValues(form) {
    const values = {};
    for (const [key] of FIELDS) {
      const input = form.inputs[key];
      values[key] = input.value === form.shown[key] ? form.metadata[key] : input.value;
    }
    return values;
  }

  // ---- helpers ------------------------------------------------------------------

  function el(tag, text, attrs) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    Object.assign(node, attrs || {});
    return node;
  }

  // A small button of the mock-up (.btn.sm, or .btn.sm.ghost for the second choice).
  function button(label, onClick, ghost) {
    const b = el("button", label, { type: "button" });
    b.className = "btn sm" + (ghost ? " ghost" : "");
    b.addEventListener("click", () => { if (!busy) onClick(); });
    return b;
  }

  const SVG_NS = "http://www.w3.org/2000/svg";
  function icon(name, extra) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "ic" + (extra ? " " + extra : ""));
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    const use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }

  // Folding sections of the mock-up (.acc, .acc-h, .acc-b): the header is a button inside
  // the heading of the section, so the heading keeps the title alone; the summary shown when
  // the section is folded (.sum) and the number of pending redactions (.badge) are drawn by
  // CSS from a data attribute, out of the text of the heading and of the name of the button.
  // At opening, the sections the mock-up folds (state #structure) are folded, the others open;
  // the state chosen by the user is kept across redraws.
  const ICONS = { "Métadonnées": "info", "Protection": "lock", "Caviardages en attente": "redact",
    "Signets": "bookmark", "Polices": "font", "Objets": "cube" };
  const folded = new Set(["Protection", "Signets", "Polices", "Objets"]);
  function section(title, summary, badge) {
    const box = el("section");
    box.className = "structure-section acc" + (folded.has(title) ? "" : " open");
    const heading = el("h3");
    heading.className = "acc-t";
    const head = el("button", null, { type: "button" });
    head.className = "acc-h";
    head.setAttribute("aria-expanded", folded.has(title) ? "false" : "true");
    head.append(icon(ICONS[title] || "cube"), document.createTextNode(title));
    if (badge) {
      const n = el("span");
      n.className = "badge";
      n.dataset.n = String(badge);
      n.setAttribute("aria-hidden", "true");
      head.append(document.createTextNode(" "), n);
    }
    if (summary) {
      const sum = el("span");
      sum.className = "sum";
      sum.dataset.sum = summary;
      sum.setAttribute("aria-hidden", "true");
      head.append(sum);
    }
    head.append(icon("chev", "chev" + (summary ? "" : " grow")));
    const content = el("div");
    content.className = "acc-b";
    content.id = "structure-acc-" + Object.keys(ICONS).indexOf(title);
    head.setAttribute("aria-controls", content.id);
    head.addEventListener("click", () => {
      const open = !box.classList.toggle("open") ? false : true;
      head.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) folded.delete(title); else folded.add(title);
    });
    heading.append(head);
    box.append(heading, content);
    box.body = content;
    return box;
  }

  function frenchDate(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
    if (!m) return "inconnue";
    return Number(m[3]) + " " + MONTHS[Number(m[2]) - 1] + " " + m[1] + " à " + m[4] + ":" + m[5];
  }

  function pagesText(pages) {
    return (pages.length > 1 ? "pages " : "page ") + pages.join(", ");
  }

  // 57 point 11, the rule of every refused operation of the engine (operation_failed): the engine
  // puts the document back as it was but under a new revision (document.apply). Nothing the panel
  // shows has changed, so the panel adopts that revision at once, without a read: the next gesture
  // of the panel (« Appliquer » of another page, « Retirer ») is never refused as stale.
  async function adoptRefusal() {
    if (!Editor.state.doc) return;
    adopting = Editor.state.doc.revision;
    try { await Editor.refresh(); } catch (e) { /* the base said it */ }
    adopting = null;
  }

  // `own`: messages of this call only, by code, shown instead of the one of the base
  async function call(path, json, own) {
    const mine = own || {};
    try {
      return await Editor.api(path, { json, handle: CODES.concat(Object.keys(mine)) });
    } catch (e) {
      if (e.code === "operation_failed") await adoptRefusal();
      if (Object.hasOwn(mine, e.code)) {
        const own = mine[e.code];
        Editor.notify("error", typeof own === "function" ? own(e) : own);
      }
      else if (CODES.includes(e.code)) Editor.notify("error", MESSAGES[e.code]);
      if (e.code === "structure_stale") load();
      throw e;
    }
  }

  async function run(fn) {
    if (busy) return;
    busy = true;
    try { await fn(); } catch (e) { /* message already shown */ } finally { busy = false; }
  }

  // ---- loading ------------------------------------------------------------------

  async function load() {
    const ticket = ++loading;
    if (!Editor.state.doc) {
      data = null;
      draw();
      return;
    }
    let answer = null;
    try {
      answer = await Editor.api("/api/structure", { quiet: true });
    } catch (e) {
      answer = null;
    }
    if (ticket !== loading) return; // a newer load is running
    data = answer;
    unread = !answer;
    draw();
  }

  // Asked by « Réessayer »: the panel says that the read runs, then reads again.
  function retry() {
    unread = false;
    draw();
    load();
  }

  // ---- drawing ------------------------------------------------------------------

  function drawMetadata() {
    const box = section("Métadonnées");
    const inner = box.body;
    const inputs = {};
    const shown = {}; // what each field holds once filled, which may differ from the document (B02)
    for (const [key, label] of FIELDS) {
      const id = "structure-" + key;
      const row = el("label");
      row.className = "structure-field mrow";
      const input = el("input", null, { id, type: "text", value: data.metadata[key], autocomplete: "off" });
      input.className = "in";
      row.append(el("span", label), input);
      shown[key] = input.value;
      if (input.value !== data.metadata[key]) {
        // An <input> drops line breaks: say it, the value stays as it is unless changed.
        const note = el("p", "Ce champ contient un retour à la ligne que cette case ne peut pas afficher. "
          + "Il reste intact tant que vous ne modifiez pas ce champ.",
          { id: id + "-note" });
        note.className = "structure-note";
        input.setAttribute("aria-describedby", note.id);
        inner.append(row, note);
      } else {
        inner.append(row);
      }
      inputs[key] = input;
      metaForm = { inputs, shown, revision: data.revision, metadata: data.metadata };
      // a field put back to what it showed is no longer typed
      input.addEventListener("input", () => {
        if (typedAt !== data.revision) typed.clear();
        typedAt = data.revision;
        if (input.value === shown[key]) typed.delete(key); else typed.add(key);
      });
    }
    const dates = el("p");
    dates.className = "dates";
    dates.append("Création\u00a0: " + frenchDate(data.dates.created), el("br"),
      "Modification\u00a0: " + frenchDate(data.dates.modified));
    inner.append(dates);
    inner.append(button("Appliquer les métadonnées", () => run(async () => {
      await call("/api/structure/metadata", { metadata: metadataValues(metaForm), revision: data.revision });
      typed.clear();  // written: nothing typed is lost by the revision that comes
      await Editor.refresh();
      Editor.notify("success", "Métadonnées appliquées.");
    })));
    return box;
  }

  // Step 13: the gestures of the protection moved to the task « Protection »
  // (protection.js); this section only reads the state and sends the user there.
  function drawProtection() {
    const p = data.protection;
    const outer = section("Protection", !p.protected ? "Non protégé" : p.restrictions_only ? "Restrictions seules" : "Protégé");
    const box = outer.body;
    if (!p.protected) {
      box.append(el("p", "Non protégé."));
    } else if (p.restrictions_only) {
      box.append(el("p", "Restrictions seules (" + p.method + ")\u00a0: aucun mot de passe d'ouverture."));
    } else {
      box.append(el("p", "Protégé par mot de passe (" + p.method + ")."));
    }
    if (p.protected) {
      const user = p.restrictions_only ? "aucun" : p.user_password_known ? "connu de l'application" : "inconnu de l'application";
      box.append(el("p", "Mot de passe d'ouverture\u00a0: " + user + "."),
        el("p", "Mot de passe des droits\u00a0: " + (p.owner_password_known ? "connu de l'application" : "inconnu de l'application") + "."));
    }
    const go = el("p", "Pour régler le mot de passe, les actions permises ou le filigrane, ouvrez « Protection » dans le rail.");
    go.className = "structure-goto";
    box.append(go);
    return outer;
  }

  // What a redaction does not reach: once no zone is left to apply, the metadata, the bookmarks and
  // the attached files the document still holds are named, and removed if the user wants it.
  async function offerLeftovers() {
    const left = await call("/api/structure/leftovers");
    if (left.pending) return;
    const names = [];
    if (left.metadata) names.push("des métadonnées (titre, auteur…)");
    if (left.bookmarks) names.push(left.bookmarks + (left.bookmarks > 1 ? " signets" : " signet"));
    if (left.attachments) names.push(left.attachments + (left.attachments > 1 ? " pièces jointes" : " pièce jointe"));
    if (!names.length) return;
    const list = names.length > 1 ? names.slice(0, -1).join(", ") + " et " + names[names.length - 1] : names[0];
    if (!window.confirm("Les pages sont caviardées, mais le document contient encore " + list +
        ", où le texte effacé peut se lire. Les retirer aussi\u00a0?")) {
      Editor.notify("warning", "Le document contient encore " + list + "\u00a0: vérifiez que le texte effacé n'y est plus.");
      return;
    }
    await call("/api/structure/leftovers/remove", { revision: left.revision });
    await Editor.refresh();
    Editor.notify("success", "Métadonnées, signets et pièces jointes retirés.");
  }

  function redactionAction(kind, page) {
    const all = page === null;
    const question = kind === "apply"
      ? "Le contenu sous " + (all ? "toutes les zones à masquer du document" : "les zones à masquer de la page " + (page + 1)) +
        " sera effacé, avec les liens, champs et notes qui touchent ces zones, et les réponses de ces notes, même placées hors de ces zones. Un champ touché perd sa valeur partout où il s'affiche. L'effacement devient définitif à l'enregistrement du document. Continuer\u00a0?"
      : "Retirer " + (all ? "toutes les zones à masquer du document" : "les zones à masquer de la page " + (page + 1)) +
        "\u00a0? Le contenu de la page n'est pas effacé.";
    return () => run(async () => {
      if (!window.confirm(question)) return;
      // 51/B12: a failed application erased nothing, the text under the zones is still in the file;
      // 51/B27: a refusal by the rule of B19 says its own cause
      await call("/api/structure/redactions/" + kind, { page, revision: data.revision },
        kind === "apply" ? { operation_failed: applyFailed } : null);
      await Editor.refresh();
      Editor.notify("success", kind === "apply" ? "Caviardages appliqués." : "Caviardages retirés.");
      if (kind === "apply") await offerLeftovers();
    });
  }

  function drawRedactions() {
    const zones = data.redactions.reduce((sum, item) => sum + item.rects.length, 0);
    const outer = section("Caviardages en attente", null, zones);
    const box = outer.body;
    // step 51: the two ways to pose marks (caviarder.js), nothing applied by them
    const tools = el("div");
    tools.className = "acts cav-tools";
    const cav = () => window.EditorCaviarder;
    tools.append(button("Zone à masquer", () => cav() && cav().draw()),
      button("Chercher et masquer", () => cav() && cav().find(), true),
      button("Biffer le document", () => Editor.biffer && Editor.biffer(), true), // step 92
      button("Retour à l'original", () => Editor.retour && Editor.retour(), true)); // step 93
    box.append(tools);
    if (!data.redactions.length) {
      box.append(el("p", "Aucun caviardage en attente."));
      return outer;
    }
    const list = el("ul");
    list.className = "reds";
    for (const item of data.redactions) {
      const n = item.rects.length;
      const li = el("li");
      li.className = "red";
      li.dataset.page = String(item.page);
      const what = el("span");
      what.append(el("b", "Page " + (item.page + 1)), "\u00a0: " + n + (n > 1 ? " zones " : " zone "));
      li.append(what,
        button("Appliquer", redactionAction("apply", item.page)),
        button("Retirer", redactionAction("remove", item.page), true));
      list.append(li);
    }
    const actions = el("div");
    actions.className = "acts";
    actions.append(button("Tout appliquer", redactionAction("apply", null)),
      button("Tout retirer", redactionAction("remove", null), true));
    box.append(list, actions);
    return outer;
  }

  function drawBookmarks() {
    const n = data.bookmarks.length;
    const outer = section("Signets", n ? n + (n > 1 ? " signets" : " signet") : "Aucun signet");
    const box = outer.body;
    if (!data.bookmarks.length) {
      box.append(el("p", "Aucun signet."));
      return outer;
    }
    const list = el("ul");
    for (const mark of data.bookmarks) {
      const where = mark.uri ? "adresse web\u00a0: " + mark.uri : mark.page ? "page " + mark.page : "sans destination";
      const li = el("li", mark.title + ", " + where);
      li.dataset.level = String(mark.level);
      li.style.paddingLeft = (mark.level - 1) * 14 + "px";
      list.append(li);
    }
    box.append(list);
    return outer;
  }

  function drawFonts() {
    const fontsText = data.fonts.length + (data.fonts.length > 1 ? " polices" : " police");
    const outer = section("Polices", fontsText);
    const box = outer.body;
    // the list shows with the section, without a second fold: the header is the one target
    // that unfolds it (recette 09, points 4 and 16); the count stays as a line of text
    box.append(el("p", fontsText));
    const list = el("ul");
    for (const font of data.fonts) {
      list.append(el("li", font.name + " (" + font.type + "), " + EMBEDDING[font.embedding] + ", " + pagesText(font.pages)));
    }
    box.append(list);
    return outer;
  }

  function drawObjects() {
    const o = data.objects;
    const outer = section("Objets", "Détail du fichier");
    const box = outer.body;
    // nine rows: a second fold, its summary a target of 32 px high (.acc-b summary, app.css)
    const details = el("details");
    details.append(el("summary", "Détail du fichier"));
    const annots = Object.entries(o.annotations).map(([k, v]) => (ANNOTATIONS[k] || k) + "\u00a0: " + v).join(", ") || "aucune";
    const rows = [
      ["Version du PDF", (o.version || "inconnue").replace(/^PDF /, "")],
      ["Nombre d'objets", o.object_count],
      ["Nombre de pages", o.page_count],
      ["Nombre d'images", o.image_count],
      ["Annotations", annots],
      ["Champs de formulaire", o.form_fields],
      ["Pièces jointes", o.attachments.length ? o.attachments.join(", ") : "aucune"],
      ["Chiffrement", o.encryption || "aucun"],
      ["Signature numérique", o.signed ? "oui" : "non"],
    ];
    const list = el("dl");
    for (const [k, v] of rows) list.append(el("dt", k), el("dd", String(v)));
    details.append(list);
    box.append(details);
    return outer;
  }

  function draw() {
    if (!body) return;
    body.innerHTML = "";
    if (!Editor.state.doc) {
      Editor.setTaskBadge("structure", 0);
      body.append(el("p", "Aucun document ouvert."));
      return;
    }
    if (!data && unread) {
      const failure = el("p", "La structure n'a pas pu être lue.");
      failure.className = "error";
      failure.setAttribute("role", "alert");
      body.append(failure, button("Réessayer", retry));
      return;
    }
    if (!data) {
      body.append(el("p", "Lecture de la structure…"));
      return;
    }
    body.append(drawMetadata(), drawProtection(), drawRedactions(), drawBookmarks(), drawFonts(), drawObjects());
  }

  // The number of pending redaction zones, on the rail (mock-up .rail .n), at every revision
  // whether the panel is shown or not (step 39): GET /api/compteurs counts them without the
  // fonts, objects and bookmarks of GET /api/structure.
  let counting = 0;
  async function count() {
    const ticket = ++counting;
    if (!Editor.state.doc) {
      Editor.setTaskBadge("structure", 0);
      return;
    }
    let answer = null;
    try {
      answer = await Editor.api("/api/compteurs", { quiet: true });
    } catch (e) {
      answer = null;
    }
    if (ticket !== counting || !answer) return;
    Editor.setTaskBadge("structure", answer.redactions);
  }

  // ---- wiring -------------------------------------------------------------------

  Editor.registerPanel({ id: "structure", title: "Structure", render: (container) => {
    body = container;
    // the panel scrolls as one block (mock-up .pb): no scroll area of its own
    body.classList.add("acc-list");
    draw();
  }});

  // Step 39, the rule of the five scripts that read for a panel: the panel is shown while its
  // task is the current one and the panel is open. At a new revision, shown, it reads it; not
  // shown, it drops what it holds and any reply on its way, and reads nothing; the moment it
  // becomes shown (a task chosen, the panel opened), it reads the current revision.
  const frame = document.getElementById("app-frame");
  const shown = () => Editor.currentTask() === "structure" && frame.dataset.volet !== "ferme";
  let held;     // the revision the panel shows or reads (undefined: none)
  let counted;  // the revision the badge was counted for
  function sync() {
    const revision = Editor.state.doc ? Editor.state.doc.revision : null;
    if (revision !== counted) {
      counted = revision;
      count();
    }
    // a refused operation: same document under a new revision, the panel and what was typed follow it
    if (adopting !== null && revision !== null && revision !== held && held === adopting
        && data && data.revision === adopting) {
      data.revision = revision;
      if (metaForm && metaForm.revision === adopting) metaForm.revision = revision;
      if (typedAt === adopting) typedAt = revision;
      held = revision;
      adopting = null;
      return;
    }
    if (typedAt !== null && revision !== typedAt) {
      // the document changed, or another one is shown: what was typed for the old one is never
      // carried over, and the user is told (nothing to tell once no document is open)
      const lost = typed.size > 0;
      typed.clear();
      typedAt = null;
      if (lost && revision !== null) {
        Editor.notify("error", "Le document a changé entre-temps\u00a0: saisissez de nouveau les métadonnées.");
      }
    }
    if (revision === held) return;
    if (shown()) {
      // a panel that held no revision shows what it drew without one (« Aucun document
      // ouvert. »): it says now that the revision is being read (B06)
      const fresh = held === undefined;
      held = revision;
      data = null;
      unread = false;
      if (fresh) draw();
      load();
    } else if (held !== undefined) {
      held = undefined;
      data = null;
      unread = false;
      ++loading;
      draw();
    }
  }
  // A text read by the OCR (ocr.js) changes no metadata: what is typed goes on at the new
  // revision, in the panel shown (adopted by sync) as in the panel hidden.
  document.addEventListener("ocr-read", (e) => {
    const { from, to } = e.detail;
    if (!typed.size || typedAt !== from) return;
    if (held === from && data && data.revision === from) {
      adopting = from;
      return;
    }
    typedAt = to;
    if (metaForm && metaForm.revision === from) metaForm.revision = to;
  });
  Editor.on("change", sync);
  Editor.on("task", sync);
  new MutationObserver(sync).observe(frame, { attributes: true, attributeFilter: ["data-volet"] });
  sync();

  // Step 51, point 9: metadata typed and not applied yet are applied before « Enregistrer » and
  // « Enregistrer sous » (both send POST /api/document/save), by the same call as « Appliquer
  // les métadonnées », so in the same step of the history. Only while what was typed belongs to
  // the revision shown: the inputs stay at that revision whether the panel is shown or not. A
  // body sent again by core.js (a file that exists, a signature) finds nothing typed any more:
  // one application. Refused, the save stops and the inputs keep what was typed. Another
  // watcher that stops the save first (the required fields of formulaire.js) leaves it typed.
  Editor.watchCalls({ before: async (path) => {
    if (path !== "/api/document/save" || !typed.size || !metaForm || !Editor.state.doc) return true;
    const revision = Editor.state.doc.revision;
    if (typedAt !== revision || metaForm.revision !== revision) return true;
    try {
      await call("/api/structure/metadata", { metadata: metadataValues(metaForm), revision });
    } catch (e) {
      return false;
    }
    typed.clear();  // written: the revision that comes drops nothing, and says nothing
    typedAt = null;
    await Editor.refresh();
    return true;
  } });

  // Refusal of a scan word by the tool of step 04 (POST /api/textedit/replace).
  const api = Editor.api;
  Editor.api = async function (path, opts) {
    if (path !== "/api/textedit/replace") return api(path, opts);
    const handle = ((opts && opts.handle) || []).concat(["textedit_scan_word"]);
    try {
      return await api(path, { ...(opts || {}), handle });
    } catch (e) {
      if (e.code === "textedit_scan_word" && !(opts && opts.quiet)) Editor.notify("error", MESSAGES.textedit_scan_word);
      throw e;
    }
  };
})();
