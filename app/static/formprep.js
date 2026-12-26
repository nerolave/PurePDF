/*
 * formprep.js: step 29, the panel « Formulaire » in two parts, « Remplir » and « Préparer ».
 *
 * « Remplir » is the form of the steps 03 to 11, unchanged: the list of the panel (overlay.js,
 * panel "form") and the controls of the page (formulaire.js). « Préparer » creates, moves, resizes,
 * deletes and sets the AcroForm fields, those of the PDF included, through the routes of
 * app/routes/formprep.py (GET /api/formprep/fields, POST create, rect, props, delete): one write per
 * gesture, so one step of the history, named by the engine.
 *
 * The selector « Remplir | Préparer » lies in Editor.panelLead("formulaire") of core.js, under the
 * header of the panel. The part chosen is a shared mode, #app-frame[data-formulaire] ("remplir" or
 * "preparer"): app.css hides the list and the help of « Remplir » in « Préparer », formulaire.js
 * hides its controls of the page. « Remplir » comes back on leaving the task « Formulaire » (the
 * event "task" of core.js) and on opening another document (watchCalls). The type pressed in the
 * bar is #app-frame[data-formprep-type] (the cross cursor of app.css).
 *
 * Coordinates: the routes speak in points of the UNROTATED page, as GET /api/overlay/fields. Every
 * gesture is computed in points of the displayed page (what the user sees): toDisplay turns a rect
 * of the engine into the displayed page by the inverse of page.derotation (as formulaire.js),
 * toUnrotated turns it back by page.derotation (as Editor.onPageClick of core.js). A rect of the
 * displayed page stays inside [0, width] x [0, height] of the displayed page.
 *
 * Gestures (named functions, for step 30): selectField, moveRect, resizeRect, nudgeBy, writeRect,
 * createField, deleteField, writeProps. A drag writes once, at the release. A burst of arrows is
 * gathered into one write NUDGE_MS after the last arrow, or at once before any other call that
 * changes the document (save, undo, another gesture: Editor.watchCalls). A typed property is written
 * on leaving its field or on Entrée, a box or a list on its change.
 *
 * Step 30: the selection is a list of widgets (`sel`, by xref, the first chosen first: it is the
 * reference of the alignments). Maj+click adds or removes a field, a drag on an empty place of the
 * page draws a lasso; the same drag and the same arrows move a block (POST move), Ctrl+drag copies
 * (POST duplicate), Suppr deletes (POST delete with xrefs). « Détecter les champs » draws the
 * proposals of GET /api/formprep/detect (created by POST create or create-many), « Ordre de
 * tabulation » numbers the fields and lists them (POST tab-order); the types Date and Signature,
 * the section Format and « Créer des copies » (POST copies) complete the panel.
 *
 * Step 50: beside « Tout créer » (the page shown, as before), « Tout créer sur le document »
 * detects the pages one by one (GET /api/formprep/detect?page=N), the window kept usable, with
 * « Détection : page 12 sur 27 » and « Arrêter » (nothing created then; another task chosen
 * meanwhile keeps the run, every other end says that nothing was created, B02); then it creates every
 * proposal no field covers in one write (POST create-pages, one step of the history), with the
 * token and the revision read before the detection: a document changed meanwhile is refused, and
 * nothing is created. The result is told: « 214 champs créés sur 25 pages, 2 pages sans champ ».
 */
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const frame = $("app-frame");
  const viewer = $("viewer");
  const img = $("page-image");

  const KINDS = [
    { kind: "text", label: "Texte", icon: "ftext", size: [150, 22] },
    { kind: "checkbox", label: "Case à cocher", icon: "fcheck", size: [14, 14] },
    { kind: "radio", label: "Bouton radio", icon: "fradio", size: [14, 14] },
    { kind: "combobox", label: "Liste déroulante", icon: "fcombo", size: [150, 22] },
    { kind: "listbox", label: "Liste", icon: "flist", size: [150, 60] },
    { kind: "date", label: "Date", icon: "fdate", size: [90, 22] },
    { kind: "signature", label: "Signature", icon: "fsig", size: [180, 50] },
  ];
  const KIND_LABEL = { text: "Texte", checkbox: "Case à cocher", radio: "Bouton radio", combobox: "Liste déroulante",
    listbox: "Liste", signature: "Signature", button: "Bouton" };
  const MIN_SIDE = 6;       // points: a smaller rectangle is a click, and no field gets smaller
  const NUDGE_MS = 700;     // quiet time after the last arrow before the move is written
  const FONTS = ["Helvetica", "Times", "Courier"];
  // the calls that replace the open document: « Remplir » comes back
  const REPLACES = new Set(["/api/document/open-file", "/api/document/open-path", "/api/blank", "/api/document/close",
    "/api/convert/images-to-pdf"]);
  // the calls that change the rank of the pages: a proposal of « Détecter les champs » is kept
  // under the rank of its page, so the detection is let go (B12)
  const RENUMBERS = new Set(["/api/pages/delete", "/api/pages/move", "/api/pages/insert", "/api/pages/merge"]);
  const HISTORY = new Set(["/api/document/undo", "/api/document/redo"]);
  // a tool of another task in use: the page belongs to it, no field is created
  const OTHER_TOOL = '.toolbar [aria-pressed="true"]';

  // the sentences of the codes of app/routes/formprep.py, as the engine gives them (lotb-pret.txt
  // of step 29), and those of the codes it shares with the other tools
  const MESSAGES = {
    formprep_xfa: "Ce formulaire est au format XFA\u00a0: l'Éditeur ne peut pas modifier ses champs. Modifiez-le dans le logiciel qui l'a créé.",
    formprep_protected: "La protection de ce PDF interdit de modifier son formulaire. Retirez-la dans « Protection » avec le mot de passe des droits, puis recommencez.",
    formprep_too_small: "Un champ mesure au moins 6 points de côté. Tracez un rectangle plus grand, ou cliquez pour poser un champ de taille par défaut.",
    formprep_name_empty: "Donnez un nom au champ.",
    formprep_name_dot: "Un nom de champ ne contient pas de point. Choisissez un nom sans point.",
    formprep_name_taken: "Un autre champ porte déjà ce nom. Choisissez un autre nom.",
    formprep_choice_empty: "Un choix ne peut pas être vide. Écrivez son texte ou supprimez-le.",
    formprep_choice_duplicate: "Deux choix sont identiques. Renommez ou supprimez le choix en double.",
    formprep_bad_font: "Choisissez la police Helvetica, Times ou Courier.",
    formprep_limited: "Une signature signée ou un bouton se déplace, se redimensionne ou se supprime ici. Il ne se copie pas, et ses autres propriétés ne se modifient pas.",
    formprep_no_group: "Ce groupe de boutons radio n'existe pas. Choisissez un autre groupe, ou un groupe neuf.",
    formprep_no_field: "Ce champ n'existe plus. Rechargez la liste des champs.",
    // step 30 (lotb-pret.txt of step 30); formprep_bounds and formprep_copies_dont_fit are said
    // with their values by messageOf, these sentences only when the body lacks them
    formprep_bounds: "Cette valeur n'est pas permise\u00a0: choisissez un nombre dans les bornes du réglage, puis validez de nouveau.",
    formprep_copies_dont_fit: "Ces copies ne tiennent pas dans la page. Réduisez le nombre ou l'écart, puis recommencez.",
    formprep_distribute_few: "Répartir demande au moins trois champs\u00a0: ajoutez-en à la sélection par Maj+clic, puis recommencez.",
    formprep_covered: "Chaque proposition de la page est déjà recouverte par un champ\u00a0: aucun champ n'a été créé.",
    formprep_bad_order:"Cet ordre ne reprend pas chaque champ de la page une fois\u00a0: rouvrez « Ordre de tabulation », puis recommencez.",
    bad_color: "Cette couleur n'est pas valide\u00a0: choisissez-en une autre.",
    invalid_input: "Cette valeur n'est pas acceptée\u00a0: vérifiez-la, puis validez de nouveau.",
    stale_document: "Le document a changé entre-temps\u00a0: recommencez.",
  };
  // the values a bound of formprep_bounds names (B06 of step 29)
  const BOUNDED = {
    size: ["La taille du texte", "points", "0 pour Automatique"],
    border_width: ["L'épaisseur de la bordure", "points", "0 pour aucune bordure"],
    maxlen: ["Le nombre maximal de caractères", "", "vide pour aucun"],
    count: ["Le nombre de copies", "", ""],
    step: ["Le pas des copies", "points", ""],
    decimals: ["Le nombre de décimales", "", ""],
  };
  const DIRECTIONS = [["down", "Vers le bas"], ["right", "Vers la droite"]];
  const ARRANGE = [
    ["left", "Aligner à gauche", "alleft"], ["center", "Aligner au centre", "alcenter"],
    ["right", "Aligner à droite", "alright"], ["top", "Aligner en haut", "altop"],
    ["middle", "Aligner au milieu", "almiddle"], ["bottom", "Aligner en bas", "albottom"],
  ];
  const SPREAD = [["distribute_h", "Répartir horizontalement", "disth"],
    ["distribute_v", "Répartir verticalement", "distv"]];

  let mode = "remplir";
  let armed = null;          // the kind pressed in the bar, or null
  let prep = null;           // last reply of GET /api/formprep/fields
  let loadedFor = null;      // revision of the document `prep` was read for
  let reading = null;        // promise of the read of the fields of `loadedFor` in progress
  // True only once a read has come back without fields: `prep` null alone also means « not read
  // yet » (a revision dropped while the panel was not shown, a read under way), never a failure.
  let failed = false;
  // What `prep` describes (editable, reason, xfa) holds for the file and protection it was read
  // for (aboutOf): a revision that changes them, or a write of the protection, makes it unknown.
  let protectionWrites = 0;
  let readAbout = null;
  const aboutOf = (doc) => doc
    ? [doc.path, doc.name, doc.encrypted, doc.unknown_owner, protectionWrites].join("|") : null;
  let request = 0;
  let sel = [];              // xrefs of the widgets chosen, the first chosen first
  let selected = null;       // the first of them (sel[0]), or null
  // Count of the choices of the user (a field chosen or let go, a type pressed, a part chosen).
  // A write records it when it is asked; its reply chooses its field only if the user chose
  // nothing since: a late reply never takes back the field, the panel or the type chosen since.
  let choice = 0;
  let queue = Promise.resolve();
  let inflight = 0;          // writes queued or running
  let nudge = null;          // {key, token, xrefs, origin, rects, timer}: arrows not yet written
  let drag = null;           // a drag in progress (a field, a block, a copy or a lasso)
  const preview = new Map(); // xref -> rect of the displayed page, shown until the writes end
  let swallowClick = false;  // the click that ends a creation or a lasso goes to no other tool
  let propsSig = null;
  let propsXref = null;      // the widget the panel of the properties was built for
  let focusNext = null;      // xref of a field created: its frame takes the focus once drawn
  // The choices of a list (and its default) as the last gesture asked them, kept while writes
  // are queued or running: the next gesture starts from them, never from the document of before
  // a write not yet done. {xref, choices, default}, or null.
  let askedChoices = null;
  let newChoice = { xref: null, value: "" }; // « Nouveau choix » typed and not yet added
  let focusProps = null;     // data-prop of the controls to focus at the next build, in order
  let detected = null;       // reply of GET /api/formprep/detect while its proposals are shown
  let tiesKept = null;       // the detection let go by Échap or a change of task: its ties (64/B34)
  let detecting = 0;         // ticket of the detection asked
  let whole = null;          // step 50: {page, total, stopped}, « Tout créer sur le document » under way
  let renumbered = false;    // pages renumbered since this document was opened
  let tabMode = false;       // « Ordre de tabulation » pressed
  let askedOrder = null;     // {page, order}: the order of tabulation asked, while writes run
  let copiesAsk = null;      // {xref, count, direction, step}: « Créer des copies » being set

  frame.dataset.formulaire = mode;

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function fieldOf(xref) {
    return prep && xref !== null ? prep.fields.find((f) => f.xref === xref) || null : null;
  }

  function setSel(list) {
    sel = list;
    selected = list.length ? list[0] : null;
  }

  function number(n) {
    return String(n).replace(".", ",");
  }

  // the sentence of a refusal; a few codes carry their values in the body of the error
  function messageOf(error) {
    const data = error.data || {};
    if (error.code === "formprep_bounds" && BOUNDED[data.prop]) {
      const [what, unit, zero] = BOUNDED[data.prop];
      return what + " va de " + number(data.low) + " à " + number(data.high) + (unit ? " " + unit : "")
        + (data.zero && zero ? ", ou " + zero : "") + "\u00a0: saisissez une valeur dans ces bornes.";
    }
    if (error.code === "formprep_copies_dont_fit" && Number.isInteger(data.fit)) {
      return (data.fit === 0 ? "Aucune copie ne tient" : data.fit === 1 ? "Une seule copie tient"
        : "Seules " + data.fit + " copies tiennent") + " dans la page à ce pas\u00a0: demandez moins de copies, "
        + "un pas plus petit ou l'autre direction.";
    }
    return MESSAGES[error.code] || Editor.messageFor(error);
  }

  function tell(error) {
    if (!error || error.code === "input_kept") return;
    Editor.notify("error", messageOf(error));
  }

  // ---- geometry ---------------------------------------------------------------------

  function pageOf(field) {
    return Editor.state.doc.pages[field.page];
  }

  function apply(m, x, y) {
    return [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];
  }

  function inverse(m) {
    const [a, b, c, d, e, f] = m;
    const det = a * d - b * c;
    return [d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det];
  }

  function mapRect(m, r) {
    const xs = [], ys = [];
    for (const [x, y] of [[r[0], r[1]], [r[2], r[3]], [r[0], r[3]], [r[2], r[1]]]) {
      const [u, v] = apply(m, x, y);
      xs.push(u);
      ys.push(v);
    }
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  }

  const round2 = (v) => Math.round(v * 100) / 100;
  // rect of the engine (unrotated page) -> rect of the displayed page, and back
  const toDisplay = (page, r) => mapRect(inverse(page.derotation), r);
  const toUnrotated = (page, d) => mapRect(page.derotation, d).map(round2);
  // a move of the displayed page -> the same move of the unrotated page
  function toUnrotatedDelta(page, dx, dy) {
    const m = page.derotation;
    return [round2(m[0] * dx + m[2] * dy), round2(m[1] * dx + m[3] * dy)];
  }

  function shownRect(field) {
    if (preview.has(field.xref)) return preview.get(field.xref);
    return toDisplay(pageOf(field), field.rect);
  }

  // A rect of the displayed page moved inside the page, made smaller when larger than the page.
  function clampRect(page, d) {
    const w = Math.min(d[2] - d[0], page.width), h = Math.min(d[3] - d[1], page.height);
    const x0 = Math.min(Math.max(d[0], 0), page.width - w), y0 = Math.min(Math.max(d[1], 0), page.height - h);
    return [x0, y0, x0 + w, y0 + h];
  }

  function moveRect(page, d, dx, dy) {
    return clampRect(page, [d[0] + dx, d[1] + dy, d[2] + dx, d[3] + dy]);
  }

  // The move of a block of rects, made shorter so that the whole block stays in the page.
  function blockDelta(page, rects, dx, dy) {
    const x0 = Math.min(...rects.map((r) => r[0])), x1 = Math.max(...rects.map((r) => r[2]));
    const y0 = Math.min(...rects.map((r) => r[1])), y1 = Math.max(...rects.map((r) => r[3]));
    return [Math.min(Math.max(dx, -x0), page.width - x1), Math.min(Math.max(dy, -y0), page.height - y1)];
  }

  const shift = (r, dx, dy) => [r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy];

  // handle: letters of n, s, e, w; each edge stays in the page and MIN_SIDE from the other
  function resizeRect(page, d, handle, dx, dy) {
    let [x0, y0, x1, y1] = d;
    if (handle.includes("w")) x0 = Math.min(Math.max(x0 + dx, 0), x1 - MIN_SIDE);
    if (handle.includes("e")) x1 = Math.max(Math.min(x1 + dx, page.width), x0 + MIN_SIDE);
    if (handle.includes("n")) y0 = Math.min(Math.max(y0 + dy, 0), y1 - MIN_SIDE);
    if (handle.includes("s")) y1 = Math.max(Math.min(y1 + dy, page.height), y0 + MIN_SIDE);
    return [x0, y0, x1, y1];
  }

  function scale(page) {
    return img.offsetWidth / page.width;
  }

  // ---- writes -----------------------------------------------------------------------

  // One write after the other: each is one call, one step of the history.
  // `token`: see send
  function post(route, body, token) {
    inflight++;
    const asked = choice;
    const run = queue.then(() => send(route, body, asked, token)).finally(() => {
      inflight--;
      if (!inflight) {
        askedChoices = null;
        askedOrder = null;
        preview.clear();
        draw();
      }
    });
    queue = run.catch(() => null);
    return run;
  }

  // `asked`: the count of choices when the gesture was asked (post)
  // The fields of the current revision, before a gesture leaves: it waits for the read under way
  // of this revision, and asks one only when none has left for it. A gesture is never aimed at a
  // former revision, nor dropped because the read had not answered yet (B08).
  async function readCurrent() {
    // a revision may come while the read is awaited: the read of the new one is waited for then
    for (let tries = 0; tries < 4; tries++) {
      const doc = Editor.state.doc;
      if (!doc) return;
      if (reading && loadedFor === doc.revision) await reading;
      // a read of this revision that failed is not asked again: its note is shown
      else if (failed) return;
      else if (loadedFor !== doc.revision || !prep || prep.stale) await load(false);
      else return;
    }
  }

  // A gesture always leaves with the token of the revision it was computed on. Computed on a reply
  // read (not stale), it leaves at once with that reply's token: should a newer revision have come
  // (Annuler, its read under way), the engine refuses the former token and the user is told to
  // redo the gesture (B09). Only a gesture made on a stale reply (no field, no token: a new field
  // drawn, B08) waits for the read under way and leaves with the token read.
  // `token`: the token of the reply a gesture was computed on, when the gesture leaves later than
  // it was computed (arrows written after a quiet time, a drag written at its release): a newer
  // revision read in between (Annuler, its read answered) does not lend it its token (B11).
  async function send(route, body, asked, token) {
    if (prep && prep.stale) await readCurrent();
    // no document, or its fields could not be read: the note of failure is already shown
    if (!prep || !Editor.state.doc) return null;
    // revisions kept coming while the gesture waited: it is not aimed at a former one, and said so
    if (prep.stale) {
      tell({ code: "stale_document" });
      return null;
    }
    let reply;
    try {
      reply = await Editor.api("/api/formprep/" + route,
        { json: { ...body, doc_token: token || prep.doc_token }, quiet: true });
    } catch (e) {
      tell(e);
      preview.clear();
      askedChoices = null;
      askedOrder = null;
      propsSig = null;
      await load(true);
      return null;
    }
    const current = asked === choice;
    if (current) {
      if (reply && reply.field) setSel([reply.field.xref]);
      else if (route === "delete") setSel([]);
      // the copies dragged are the selection, as the block they were made from
      else if (route === "duplicate" && reply && reply.fields) setSel(reply.fields.map((f) => f.xref));
    }
    await Editor.refresh();
    // the fields of the new revision are read before the write counts as ended: the panel never
    // falls back on the choices of before it (askedChoices is let go once no write runs)
    await load(false);
    return reply && { ...reply, current: current && asked === choice };
  }

  function writeRect(field, d, token) {
    const page = pageOf(field);
    preview.set(field.xref, d);
    draw();
    return post("rect", { page: field.page, xref: field.xref, rect: toUnrotated(page, d) }, token);
  }

  // A block of fields moved by `delta` (points of the displayed page), its rects shown at once.
  function writeMove(fields, rects, delta, token) {
    const page = pageOf(fields[0]);
    fields.forEach((f, i) => preview.set(f.xref, rects[i]));
    draw();
    return post("move", { page: fields[0].page, xrefs: fields.map((f) => f.xref),
      delta: toUnrotatedDelta(page, delta[0], delta[1]) }, token);
  }

  function createField(kind, pageNo, d, extra) {
    const page = Editor.state.doc.pages[pageNo];
    const body = { page: pageNo, kind, rect: toUnrotated(page, d), ...(extra || {}) };
    const chosen = fieldOf(selected);
    // a new radio button joins the group of the radio button chosen, else opens a group
    if (kind === "radio" && chosen && chosen.kind === "radio") body.group = chosen.xref;
    return post("create", body);
  }

  function deleteField(field) {
    return post("delete", { page: field.page, xref: field.xref });
  }

  async function writeProps(field, props) {
    const reply = await post("props", { page: field.page, xref: field.xref, props });
    // refused: the controls show the values of the document again
    if (!reply) renderProps(true);
    return reply;
  }

  // the fields of the selection, when they all lie on the page shown
  function selFields() {
    const fields = sel.map(fieldOf).filter(Boolean);
    return fields.length && fields.every((f) => f.page === Editor.state.page) ? fields : [];
  }

  function nudgeBy(dx, dy) {
    const fields = selFields();
    if (!fields.length) return;
    const page = pageOf(fields[0]);
    const key = fields.map((f) => f.xref).join(",");
    const same = nudge && nudge.key === key;
    const origin = same ? nudge.origin : fields.map(shownRect);
    const base = same ? nudge.rects : origin;
    // the token of the reply the first arrow was computed on
    const token = same ? nudge.token : prep.doc_token;
    if (nudge) clearTimeout(nudge.timer);
    let rects;
    if (fields.length === 1) {
      rects = [moveRect(page, base[0], dx, dy)];
    } else {
      const [ddx, ddy] = blockDelta(page, base, dx, dy);
      rects = base.map((r) => shift(r, ddx, ddy));
    }
    nudge = { key, token, xrefs: fields.map((f) => f.xref), origin, rects, timer: setTimeout(flushNudge, NUDGE_MS) };
    fields.forEach((f, i) => preview.set(f.xref, rects[i]));
    draw();
  }

  function flushNudge() {
    if (!nudge) return queue;
    const n = nudge;
    nudge = null;
    clearTimeout(n.timer);
    const fields = n.xrefs.map(fieldOf);
    if (!fields.length || fields.some((f) => !f)) return queue;
    if (fields.length === 1) return writeRect(fields[0], n.rects[0], n.token);
    return writeMove(fields, n.rects, [n.rects[0][0] - n.origin[0][0], n.rects[0][1] - n.origin[0][1]], n.token);
  }

  // Everything typed or nudged is asked to be written, for the field it was typed or nudged for.
  function flushPending() {
    const active = document.activeElement;
    if (active && props.contains(active) && active.commit) active.commit();
    flushNudge();
  }

  // Everything typed or nudged is written, then every write has ended.
  async function flushAll() {
    flushPending();
    await queue;
  }

  // ---- the part above the panel ---------------------------------------------------------

  const lead = Editor.panelLead("formulaire");
  lead.classList.add("e29-lead");
  const seg = el("div", "segb e29-mode");
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", "Partie du formulaire");
  const fillButton = el("button", "", "Remplir");
  const prepButton = el("button", "", "Préparer");
  for (const [button, value] of [[fillButton, "remplir"], [prepButton, "preparer"]]) {
    button.type = "button";
    button.addEventListener("click", () => setMode(value));
    seg.appendChild(button);
  }
  fillButton.title = "Remplir les champs du formulaire";
  prepButton.title = "Créer, déplacer et régler les champs du formulaire";

  const none = el("div", "e29-note");
  none.appendChild(el("p", "", "Ce document n'a aucun champ de formulaire. Choisissez « Préparer » pour en créer."));
  const noneButton = el("button", "btn sm", "Créer des champs");
  noneButton.type = "button";
  noneButton.addEventListener("click", () => setMode("preparer"));
  none.appendChild(noneButton);

  const prepBox = el("div", "e29-prep");
  const reason = el("p", "e29-note");
  reason.setAttribute("role", "note");
  const types = el("div", "e29-types");
  types.setAttribute("role", "toolbar");
  types.setAttribute("aria-label", "Types de champ");
  const typeButtons = new Map();
  for (const k of KINDS) {
    const button = el("button");
    button.type = "button";
    button.dataset.kind = k.kind;
    button.setAttribute("aria-pressed", "false");
    button.title = "Poser un champ « " + k.label + " »\u00a0: cliquez ou glissez sur la page";
    button.append(Editor.icon(k.icon), el("span", "", k.label));
    button.addEventListener("click", () => arm(armed === k.kind ? null : k.kind));
    types.appendChild(button);
    typeButtons.set(k.kind, button);
  }
  // « Détecter les champs » and « Ordre de tabulation », two buttons that stay pressed
  const tools = el("div", "e30-tools");
  tools.setAttribute("role", "toolbar");
  tools.setAttribute("aria-label", "Outils de préparation");
  function toolButton(label, iconName, title, onClick) {
    const button = el("button", "btn sm");
    button.type = "button";
    button.title = title;
    button.setAttribute("aria-pressed", "false");
    button.append(Editor.icon(iconName), el("span", "", label));
    button.addEventListener("click", onClick);
    tools.appendChild(button);
    return button;
  }
  const detectButton = toolButton("Détecter les champs", "detect",
    "Chercher les lignes, les cadres et les cases de la page où poser un champ",
    () => (detected || detecting || whole ? clearDetection() : detect()));
  const tabButton = toolButton("Ordre de tabulation", "taborder",
    "Voir et changer l'ordre dans lequel la touche Tab passe d'un champ à l'autre", () => setTabMode(!tabMode));
  const found = el("div", "e30-found");
  found.setAttribute("role", "region");
  found.setAttribute("aria-label", "Champs détectés");
  found.hidden = true;
  const props = el("div", "e29-props");
  props.setAttribute("role", "region");
  props.setAttribute("aria-label", "Propriétés du champ");
  prepBox.append(reason, types, tools, found, props);
  lead.append(seg, none, prepBox);

  // `byTask`: « Remplir » set because another task was chosen; a « Tout créer sur le document »
  // under way goes on then (the window stays usable), and « Préparer » comes back with it (B02)
  function setMode(next, byTask) {
    if (next === mode) return;
    if (mode === "preparer") flushAll();
    choice++;
    mode = next;
    frame.dataset.formulaire = next;
    if (next === "remplir") {
      arm(null);
      setSel([]);
      clearDetection(byTask ? null : STOPPED + " par le passage à « Remplir »");
      tabMode = false;
    } else {
      // a tool of another task armed before (Texte, Cocher, a signature being placed, Corriger)
      // is let go: on the page, only what « Préparer » asks is done (B13 of step 29)
      Editor.quitTool();
      load(false);
    }
    renderAll();
  }

  function arm(kind) {
    if (kind !== armed) choice++;
    armed = kind;
    if (kind) frame.dataset.formprepType = kind;
    else delete frame.dataset.formprepType;
    for (const [k, button] of typeButtons) button.setAttribute("aria-pressed", k === kind ? "true" : "false");
    layer.classList.toggle("e29-armed", !!kind);
  }

  function setTabMode(on) {
    flushPending();
    choice++;
    tabMode = on;
    renderAll();
  }

  function renderLead() {
    const doc = Editor.state.doc;
    fillButton.setAttribute("aria-pressed", mode === "remplir" ? "true" : "false");
    prepButton.setAttribute("aria-pressed", mode === "preparer" ? "true" : "false");
    none.hidden = !(mode === "remplir" && doc && prep && !prep.stale && !prep.xfa && prep.fields.length === 0);
    prepBox.hidden = mode !== "preparer";
    const editable = !!(doc && prep && prep.editable);
    // not read yet: no note at all until the read under way answers (or fails)
    reason.hidden = editable || !!(doc && !prep && !failed);
    reason.textContent = !doc ? "Ouvrez un PDF pour préparer son formulaire."
      : !prep ? "Les champs de ce document n'ont pas pu être lus."
      : (MESSAGES[prep.reason] || MESSAGES.formprep_protected);
    // the bar of types is in the page only while « Préparer » is shown: its buttons « Texte »,
    // « Liste »... never stand, even hidden, beside the tools of the same name (tool « Texte »)
    const showTypes = mode === "preparer" && editable;
    if (showTypes && !types.isConnected) prepBox.insertBefore(types, tools);
    else if (!showTypes && types.isConnected) types.remove();
    tools.hidden = !editable;
    props.hidden = !editable;
    if (!editable && armed) arm(null);
    if (!editable && (detected || detecting || whole)) {
      clearDetection(!doc ? STOPPED + ", le document a été fermé" : STOPPED + ", le document a changé");
    }
    detectButton.setAttribute("aria-pressed", detected || detecting || whole ? "true" : "false");
    tabButton.setAttribute("aria-pressed", tabMode ? "true" : "false");
    renderFound();
  }

  // ---- « Détecter les champs » --------------------------------------------------------------

  async function detect() {
    flushPending();
    const ticket = ++detecting;
    renderLead();
    let reply = null;
    try {
      reply = await Editor.api("/api/formprep/detect", { quiet: true });
    } catch (e) {
      if (ticket === detecting) tell(e);
    }
    if (ticket !== detecting) return;
    detecting = 0;
    if (reply) takeTies(reply.pages);
    detected = reply;
    renderAll();
  }

  // `why`: the sentence of endWhole when a « Tout créer sur le document » is under way; null
  // keeps it running (a change of task: the run goes on and creates at its end, B02)
  function clearDetection(why) {
    detecting = 0;
    if (whole && why !== null) endWhole(whole, why || STOPPED);
    if (!detected) return;
    tiesKept = detected;
    detected = null;
    renderAll();
  }

  // a new detection keeps the ties of the former one, shown or let go, for the proposals of the
  // same name and page (64/B31, B34); pages renumbered or a document replaced drop them
  function takeTies(pages) {
    const from = detected || tiesKept;
    tiesKept = null;
    for (const p of pages || []) {
      const old = from && from.pages.find((x) => x.page === p.page);
      for (const x of (old && p.proposals) || []) {
        const was = old.proposals.find((o) => o.field && o.name === x.name);
        if (was) x.field = was.field;
      }
    }
  }

  // two rectangles of points that share more than half a point each way (_overlap of formdetect.py)
  function overlaps(a, b) {
    return Math.min(a[2], b[2]) - Math.max(a[0], b[0]) > 0.5 && Math.min(a[3], b[3]) - Math.max(a[1], b[1]) > 0.5;
  }

  // the proposals of a page still offered: none lies on a field of the page, however it came
  // there since the detection (drawn, clicked, copied, moved, given back by Annuler; 30/B08).
  // The rule of the tie (64/B24, B28, B30 to B33): a proposal created stays in the detection, tied
  // to the field its own creation made (`field`: its xref and its name), and only to it: a field
  // drawn over it, or made later elsewhere, is never its field. The tie is never let go: the
  // proposal is hidden while a field of that xref and that name exists, wherever it is moved, and
  // offered again while none does (Annuler of the creation, deleted; back with Rétablir or Annuler
  // of the deletion). A new detection keeps the ties of the proposals of the same name and page.
  const tieKey = (xref, name) => xref + "\u0000" + name;
  function proposalsOf(pageNo) {
    const p = detected && detected.pages.find((x) => x.page === pageNo);
    if (!p) return [];
    const fields = (prep && prep.fields) || [];
    const alive = new Set(fields.map((f) => tieKey(f.xref, f.name)));
    const rects = fields.filter((f) => f.page === pageNo).map((f) => f.rect);
    return p.proposals.filter((x) => !(x.field && alive.has(tieKey(x.field.xref, x.field.name)))
      && !rects.some((r) => overlaps(r, x.rect)));
  }

  // after a creation (its fields read again by send): each proposal of `sent` is tied to a field
  // of its page on its zone that was not there before the gesture (`before`: the xrefs then)
  function tieCreated(pageNo, sent, before) {
    const fields = (prep && prep.fields) || [];
    const alive = new Set(fields.map((f) => tieKey(f.xref, f.name)));
    const made = fields.filter((f) => f.page === pageNo && !before.has(f.xref));
    for (const x of sent) {
      if (x.field && alive.has(tieKey(x.field.xref, x.field.name))) continue;
      const i = made.findIndex((f) => overlaps(f.rect, x.rect));
      if (i < 0) continue;
      x.field = { xref: made[i].xref, name: made[i].name };
      made.splice(i, 1);
    }
  }

  const xrefsNow = () => new Set(((prep && prep.fields) || []).map((f) => f.xref));

  const KIND_OF_PROPOSAL = { text: "texte", checkbox: "case à cocher" };

  function pageLine(p) {
    const n = proposalsOf(p.page).length;
    const head = "Page " + (p.page + 1) + "\u00a0: ";
    if (n) return head + n + (n > 1 ? " propositions" : " proposition");
    // 30/B09: proposals found, each now under a field (« Tout créer », drawn over): something was found
    if (p.proposals.length) return head + "plus aucune proposition, un champ occupe chaque zone trouvée.";
    if (p.none === "scan") {
      return head + "aucune proposition, la page est un scan sans texte. Reconnaissez le texte d'abord "
        + "dans « Corriger », « Reconnaissance Textuelle du document (OCR) », puis détectez de nouveau.";
    }
    if (p.none === "empty") return head + "aucune proposition, la page n'a ni trait ni texte.";
    return head + "aucune proposition, aucune ligne, aucun cadre vide ni aucune case n'y a été trouvé.";
  }

  function renderFound() {
    const show = mode === "preparer" && !!(detected || detecting || whole);
    found.hidden = !show;
    if (!show) {
      found.replaceChildren();
      return;
    }
    const offered = detected ? detected.pages.map((p) => proposalsOf(p.page).length) : [];
    const sig = JSON.stringify([detecting, detected, Editor.state.page, offered, whole]);
    if (found.dataset.sig === sig) return;
    found.dataset.sig = sig;
    const active = found.contains(document.activeElement);
    found.replaceChildren();
    if (detecting) {
      found.appendChild(el("p", "e29-note", "Recherche des champs…"));
      return;
    }
    if (whole) {
      const progress = el("p", "e29-note", "Détection\u00a0: page " + whole.page + " sur " + whole.total);
      progress.setAttribute("role", "status");
      const stop = el("button", "btn sm", "Arrêter");
      stop.type = "button";
      stop.title = "Arrêter la détection\u00a0: aucun champ n'est créé";
      stop.addEventListener("click", stopEverywhere);
      found.append(progress, stop);
      if (active) stop.focus({ preventScroll: true });
      return;
    }
    const total = offered.reduce((n, k) => n + k, 0);
    found.appendChild(el("p", "e29-note", total
      ? total + (total > 1 ? " propositions trouvées" : " proposition trouvée")
        + ", en pointillés verts sur la page. Cliquez sur une proposition pour créer son champ\u00a0; Échap les retire."
      : detected.pages.some((p) => p.proposals.length)
        ? "Plus aucune proposition\u00a0: un champ occupe chaque zone trouvée."
        : "Aucune proposition trouvée."));
    const list = el("ul", "e30-pages");
    for (const p of detected.pages) list.appendChild(el("li", "", pageLine(p)));
    found.appendChild(list);
    const here = proposalsOf(Editor.state.page).length;
    const all = el("button", "btn sm", "Tout créer");
    all.type = "button";
    all.title = "Créer tous les champs proposés sur la page affichée";
    all.disabled = !here;
    all.addEventListener("click", createAll);
    const everywhere = el("button", "btn sm", "Tout créer sur le document");
    everywhere.type = "button";
    everywhere.title = "Détecter de nouveau chaque page, puis créer en une seule opération les champs proposés sur toutes les pages";
    everywhere.disabled = !total;
    everywhere.addEventListener("click", createEverywhere);
    const scope = el("div", "e30-tools");
    scope.setAttribute("role", "group");
    scope.setAttribute("aria-label", "Portée de « Tout créer »");
    scope.append(all, everywhere);
    found.appendChild(scope);
    if (active) (here || !total ? all : everywhere).focus({ preventScroll: true });
  }

  function proposalBody(p) {
    // `multiline` is a key of a text field only
    return { kind: p.kind, rect: p.rect, name: p.name || "", ...(p.kind === "text" ? { multiline: !!p.multiline } : {}) };
  }

  function createProposal(pageNo, p) {
    if (p.asked) return;
    p.asked = true;
    flushPending();
    choice++;
    const before = xrefsNow();
    post("create", { page: pageNo, ...proposalBody(p) }).then((reply) => {
      p.asked = false;
      if (!reply) return;
      tieCreated(pageNo, [p], before);
      renderAll();
    });
  }

  function createAll() {
    const pageNo = Editor.state.page;
    const list = proposalsOf(pageNo).filter((p) => !p.asked);
    if (!list.length) return;
    flushPending();
    choice++;
    for (const p of list) p.asked = true;
    const before = xrefsNow();
    post("create-many", { page: pageNo, items: list.map(proposalBody) }).then((reply) => {
      for (const p of list) p.asked = false;
      if (!reply) return;
      tieCreated(pageNo, list, before);
      renderAll();
    });
  }

  // ---- step 50: « Tout créer sur le document » -----------------------------------------------

  const plural = (n, one, many) => n + " " + (n === 1 ? one : many);

  // B02, the rule: a run never ends in silence. Every end of a run but its creation (Arrêter,
  // Échap, « Remplir », the document changed, closed or replaced, its pages renumbered, the write
  // refused) passes here once, and says that no field was created.
  const STOPPED = "Détection arrêtée";
  function endWhole(run, why, level, then) {
    if (!run || run.stopped) return;
    run.stopped = true;
    if (whole === run) whole = null;
    renderAll();
    Editor.notify(level || "info", why + "\u00a0: aucun champ n'a été créé." + (then ? " " + then : ""));
  }

  function stopEverywhere() {
    endWhole(whole, STOPPED);
  }

  async function createEverywhere() {
    if (whole || !Editor.state.doc) return;
    flushPending();
    await queue;  // the writes under way end first: the token and the revision read next follow them
    await readCurrent();
    const doc = Editor.state.doc;
    if (!doc || !prep || prep.stale || whole) return;
    choice++;
    const start = { token: prep.doc_token, revision: doc.revision, count: doc.page_count };
    const had = new Set(prep.fields.map((f) => f.page));  // pages that carry a field already (B03)
    const run = whole = { page: 0, total: start.count, stopped: false };
    const pages = [];
    for (let n = 0; n < start.count; n++) {
      run.page = n + 1;
      renderFound();
      let reply;
      try {
        reply = await Editor.api("/api/formprep/detect?page=" + n, { quiet: true });
      } catch (e) {
        // a page that cannot be read counts as a page without field (the engine answers it so);
        // a document gone or with fewer pages stops the run, and says so
        if (run.stopped) return;
        if (e && (e.code === "no_document" || e.code === "no_such_page")) {
          return endWhole(run, STOPPED + ", la page " + (n + 1) + " n'existe plus dans le document", "error");
        }
        reply = { page: n, proposals: [], none: "unreadable" };
      }
      if (run.stopped) return;  // already told by endWhole
      if (!Editor.state.doc) return endWhole(run, STOPPED + ", le document a été fermé");
      pages.push(reply);
    }
    if (run.stopped) return;
    if (!Editor.state.doc || Editor.state.doc.revision !== start.revision) {
      return endWhole(run, "Le document a changé pendant la détection", "error",
        "Recommencez « Tout créer sur le document ».");
    }
    run.stopped = true;  // detection done: from here the run is the write
    whole = null;
    takeTies(pages);
    detected = { pages, total: pages.reduce((n, p) => n + p.proposals.length, 0) };
    const before = xrefsNow();
    const body = pages.map((p) => ({ page: p.page, items: proposalsOf(p.page).map(proposalBody) }))
      .filter((p) => p.items.length);
    renderAll();
    if (!body.length) {
      Editor.notify("info", "Aucun champ à créer\u00a0: la détection n'a rien proposé sur "
        + plural(start.count, "page", "pages") + ".");
      return;
    }
    const reply = await post("create-pages", { pages: body, revision: start.revision }, start.token);
    if (!reply) {
      // refused (the document changed, its protection; the reason said by send) or not sent
      Editor.notify("info", "« Tout créer sur le document »\u00a0: aucun champ n'a été créé.");
      return;
    }
    for (const n of reply.pages) tieCreated(n, detected.pages.find((x) => x.page === n).proposals, before);
    // B03: « sans champ » is a page with no field created and none already there; a page left
    // out because fields cover its proposals (made before, or drawn since: `skipped`) is told
    // « déjà remplie » apart
    const made = new Set(reply.pages);
    const filled = new Set([...had, ...reply.skipped]);
    let without = 0, full = 0;
    for (let n = 0; n < start.count; n++) {
      if (made.has(n)) continue;
      if (filled.has(n)) full++;
      else without++;
    }
    Editor.notify("success", plural(reply.created, "champ créé", "champs créés") + " sur "
      + plural(made.size, "page", "pages")
      + (full ? ", " + plural(full, "page déjà remplie", "pages déjà remplies") : "")
      + (without ? ", " + plural(without, "page", "pages") + " sans champ" : "") + ".");
    renderAll();
  }

  // ---- the panel of the properties ---------------------------------------------------------

  // A typed value is written on its change (leaving the field) or on Entrée, never on each key.
  function commitOn(input, send) {
    input.dataset.sent = input.value;
    input.commit = () => {
      if (input.value === input.dataset.sent) return;
      input.dataset.sent = input.value;
      send(input.value);
    };
    input.addEventListener("change", input.commit);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        input.commit();
      }
    });
  }

  function textInput(key, label, value, send, type) {
    const wrap = el("label", "fr");
    wrap.appendChild(el("span", "lb", label));
    const input = el("input", "in");
    input.type = type || "text";
    input.value = value;
    input.dataset.prop = key;
    input.setAttribute("aria-label", label);
    input.spellcheck = false;
    commitOn(input, send);
    wrap.appendChild(input);
    return wrap;
  }

  function checkInput(key, label, checked, send) {
    const wrap = el("label", "e29-row");
    const input = el("input");
    input.type = "checkbox";
    input.checked = !!checked;
    input.dataset.prop = key;
    input.addEventListener("change", () => send(input.checked));
    wrap.append(input, el("span", "", label));
    return wrap;
  }

  function selectInput(key, label, options, value, send) {
    const wrap = el("label", "fr");
    wrap.appendChild(el("span", "lb", label));
    const select = el("select");
    select.dataset.prop = key;
    select.setAttribute("aria-label", label);
    for (const [v, text] of options) {
      const option = el("option", "", text);
      option.value = v;
      select.appendChild(option);
    }
    select.value = value;
    select.addEventListener("change", () => send(select.value));
    wrap.appendChild(select);
    return wrap;
  }

  // A colour, with « Aucune » when `none` is a label: null is no colour. The colour stays
  // choosable while « Aucune » is ticked: choosing one gives it (the box then unticks).
  function colourInput(key, label, value, noneLabel, send, fallback) {
    const wrap = el("div", "fr");
    wrap.appendChild(el("span", "lb", label));
    const row = el("div", "e29-row");
    const input = el("input");
    input.type = "color";
    input.value = value || fallback || "#000000";
    input.dataset.prop = key;
    input.setAttribute("aria-label", label);
    input.addEventListener("change", () => send(input.value));
    row.appendChild(input);
    if (noneLabel) {
      const box = checkInput(key + "-none", noneLabel, value === null, (on) => send(on ? null : input.value));
      box.style.marginBottom = "0";
      row.appendChild(box);
    }
    wrap.appendChild(row);
    return wrap;
  }

  function numberText(n) {
    return n ? String(Math.round(n * 100) / 100) : "";
  }

  function heading(text) {
    props.appendChild(el("h3", "cap", text));
  }

  // a button of the panel with its icon and its name, `prop` the key that keeps its focus
  function iconButton(name, iconName, prop, disabled, onClick, withText) {
    const b = el("button", withText ? "btn sm e30-cmd" : "tb icon");
    b.type = "button";
    b.title = name;
    b.dataset.prop = prop;
    b.disabled = disabled;
    b.append(Editor.icon(iconName), el("span", withText ? "" : "sr-only", name));
    b.addEventListener("click", onClick);
    return b;
  }

  function radioGroups(except) {
    const names = [];
    for (const f of (prep && prep.fields) || []) {
      if (f.kind === "radio" && f.group && f.group !== except && !names.includes(f.group)) names.push(f.group);
    }
    return names;
  }

  function choicesPart(field) {
    const p = field.props;
    const copy = (choices) => choices.map((c) => ({ label: c.label, export: c.export }));
    // what the panel shows: the choices the last gesture asked for, else those of the document
    const shown = () => {
      if (askedChoices && askedChoices.xref === field.xref) return askedChoices;
      const doc = (fieldOf(field.xref) || field).props;
      return { choices: copy(doc.choices || []), default: doc.default || "" };
    };
    const latest = () => copy(shown().choices);
    // the default follows a choice renamed and goes with a choice deleted, as the engine does
    const send = (choices, rebuild, dflt) => {
      let d = dflt === undefined ? shown().default : dflt;
      if (d && !choices.some((c) => c.export === d)) d = "";
      askedChoices = { xref: field.xref, choices: copy(choices), default: d };
      const run = writeProps(field, { choices });
      // a button clicked: the panel shows the choices asked at once, a second gesture starts there
      if (rebuild) renderProps(true);
      return run;
    };
    // a choice renamed and not yet written (no Entrée, the focus still in it) is written first
    const commitTyped = () => {
      for (const typed of box.querySelectorAll('input[data-prop^="choice-"]')) {
        if (typed.commit && typed.value !== typed.dataset.sent) typed.commit();
      }
    };
    const { choices: list, default: shownDefault } = shown();
    let defaultSelect = null;
    heading("Choix");
    const box = el("div", "fr");
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", "Choix de la liste");
    list.forEach((c, i) => {
      const row = el("div", "e29-choice");
      const input = el("input", "in");
      input.type = "text";
      input.value = c.label;
      input.dataset.prop = "choice-" + i;
      input.setAttribute("aria-label", "Choix " + (i + 1));
      // renamed, a choice keeps an export value distinct from its text (the values filled stay
      // valid); one equal to its text follows it, and the engine carries the default and the
      // value filled over to the new export value
      commitOn(input, (v) => {
        const next = latest();
        const old = next[i];
        next[i] = { label: v, export: old && old.export !== old.label ? old.export : v };
        const d = shown().default;
        // not rebuilt here: the change comes as the focus leaves, the click that made it leave
        // has still to reach its button
        send(next, false, old && d === old.export ? next[i].export : d);
        // « Choix par défaut » offers the choice renamed at once, while its write runs (B12)
        const option = defaultSelect && defaultSelect.options[i + 1];
        if (option) {
          const was = defaultSelect.value;
          option.value = next[i].export;
          option.textContent = v;
          defaultSelect.value = old && was === old.export ? next[i].export : was;
        }
      });
      row.appendChild(input);
      const act = (name, iconName, cls, disabled, fn) => {
        const b = iconButton(name, iconName, cls + "-" + i, disabled, () => {
          commitTyped();
          fn();
        });
        b.classList.add(cls);
        b.setAttribute("aria-label", name + "\u00a0: " + c.label);
        row.appendChild(b);
      };
      const swap = (j) => () => {
        const next = latest();
        [next[i], next[j]] = [next[j], next[i]];
        // the focus follows the choice moved: its button of the same name, else its other one (B07)
        const [same, other] = j === i + 1 ? ["e29-down", "e29-up"] : ["e29-up", "e29-down"];
        focusProps = [same + "-" + j, other + "-" + j];
        send(next, true);
      };
      act("Monter", "chev", "e29-up", i === 0, swap(i - 1));
      act("Descendre", "chev", "e29-down", i === list.length - 1, swap(i + 1));
      act("Supprimer", "trash", "e29-del", false, () => send(latest().filter((_, j) => j !== i), true));
      box.appendChild(row);
    });
    if (!list.length) box.appendChild(el("p", "e29-note", "Aucun choix pour l'instant."));
    const add = el("div", "e29-add");
    const input = el("input", "in");
    input.type = "text";
    input.dataset.prop = "choice-new";
    input.setAttribute("aria-label", "Nouveau choix");
    input.placeholder = "Nouveau choix";
    // a new choice being typed stays typed when another gesture builds the panel again
    if (newChoice.xref === field.xref) input.value = newChoice.value;
    input.addEventListener("input", () => { newChoice = { xref: field.xref, value: input.value }; });
    const button = el("button", "btn sm", "Ajouter");
    button.type = "button";
    const addIt = () => {
      commitTyped();
      const label = input.value;
      newChoice = { xref: field.xref, value: "" };
      send([...latest(), { label, export: label }], true);
    };
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        addIt();
      }
    });
    button.addEventListener("click", addIt);
    add.append(input, button);
    box.appendChild(add);
    props.appendChild(box);
    props.appendChild(selectInput("default", "Choix par défaut",
      [["", "Aucun"], ...list.map((c) => [c.export, c.label])], shownDefault,
      (v) => {
        commitTyped();
        // the default chosen is what the next gesture starts from, while its write runs (B14)
        askedChoices = { xref: field.xref, choices: latest(), default: v };
        return writeProps(field, { default: v });
      }));
    defaultSelect = props.querySelector('select[data-prop="default"]');
    if (field.kind === "combobox") {
      props.appendChild(checkInput("editable", "Saisie libre permise", p.editable,
        (v) => writeProps(field, { editable: v })));
    }
  }

  // The section Format of a text field: the standard formats the Éditeur applies in « Remplir ».
  function formatPart(field) {
    const f = field.props.format || { type: "none" };
    heading("Format");
    props.appendChild(selectInput("format", "Format", [["none", "Aucun"], ["number", "Nombre"],
      ["date", "Date (jj/mm/aaaa)"], ["zip", "Code postal (cinq chiffres)"]], f.type || "none",
      (v) => writeProps(field, { format: v === "number" ? { type: v, decimals: 2 } : { type: v } })));
    if (f.type === "number") {
      props.appendChild(selectInput("decimals", "Décimales", [0, 1, 2, 3, 4].map((n) => [String(n), String(n)]),
        String(f.decimals || 0), (v) => writeProps(field, { format: { type: "number", decimals: Number(v) } })));
      props.appendChild(el("p", "e29-note", "Un nombre s'écrit avec une espace entre les milliers et une virgule\u00a0: "
        + "1 234,50 pour deux décimales."));
    }
  }

  // « Créer des copies »: count, direction on screen and step from an edge of the field to the
  // same edge of the next copy, filled with the height or the width of the field (edge to edge).
  function copiesPart(field) {
    const d = shownRect(field);
    const sideOf = (dir) => String(round2(dir === "right" ? d[2] - d[0] : d[3] - d[1]));
    if (!copiesAsk || copiesAsk.xref !== field.xref) {
      copiesAsk = { xref: field.xref, count: "1", direction: "down", step: sideOf("down") };
    }
    const ask = copiesAsk;
    heading("Créer des copies");
    const row = el("div", "e29-pair");
    const count = el("label", "fr");
    count.appendChild(el("span", "lb", "Nombre (1 à 50)"));
    const countInput = el("input", "in");
    countInput.type = "number";
    countInput.min = "1";
    countInput.max = "50";
    countInput.value = ask.count;
    countInput.dataset.prop = "copies-count";
    countInput.setAttribute("aria-label", "Nombre de copies");
    countInput.addEventListener("input", () => { ask.count = countInput.value; });
    count.appendChild(countInput);
    const direction = selectInput("copies-direction", "Direction", DIRECTIONS, ask.direction, (v) => {
      ask.direction = v;
      ask.step = sideOf(v);
      stepInput.value = ask.step;
    });
    row.append(count, direction);
    props.appendChild(row);
    const step = el("label", "fr");
    step.appendChild(el("span", "lb", "Pas (points)"));
    const stepInput = el("input", "in");
    stepInput.type = "number";
    stepInput.min = "1";
    stepInput.value = ask.step;
    stepInput.dataset.prop = "copies-step";
    stepInput.setAttribute("aria-label", "Pas des copies (points)");
    stepInput.addEventListener("input", () => { ask.step = stepInput.value; });
    step.appendChild(stepInput);
    props.appendChild(step);
    props.appendChild(el("p", "e29-note", "Le pas va d'un bord du champ au même bord de la copie suivante\u00a0: "
      + "la hauteur du champ (ou sa largeur) pose les copies bord à bord."));
    const make = el("button", "btn sm", "Créer les copies");
    make.type = "button";
    make.dataset.prop = "copies-make";
    make.addEventListener("click", () => {
      const n = Number(ask.count), s = Number(String(ask.step).replace(",", "."));
      if (!Number.isFinite(n) || !Number.isFinite(s) || ask.count === "" || ask.step === "") {
        Editor.notify("error", "Saisissez le nombre de copies (1 à 50) et le pas en points.");
        return;
      }
      flushPending();
      post("copies", { page: field.page, xref: field.xref, count: n, direction: ask.direction, step: s });
    });
    props.appendChild(make);
  }

  function renderField(field) {
    const p = field.props || {};
    const kind = KIND_LABEL[field.kind] || field.kind;
    props.appendChild(el("p", "e29-note",
      "Champ « " + field.name + " »\u00a0: " + kind.toLowerCase() + ", page " + (field.page + 1) + "."));
    if (field.widgets > 1 && field.kind !== "radio") {
      props.appendChild(el("p", "e29-note", "Ce champ a " + field.widgets + " apparences dans le document\u00a0: "
        + "une propriété vaut pour toutes, un déplacement ne touche que celle choisie."));
    }
    if (field.limited) {
      props.appendChild(el("p", "e29-note", "Les autres propriétés d'un champ « " + kind.toLowerCase()
        + " » ne se modifient pas ici\u00a0: déplacez-le, redimensionnez-le ou supprimez-le sur la page."));
      return;
    }
    heading("Général");
    props.appendChild(textInput("name", "Nom", field.partial, (v) => writeProps(field, { name: v })));
    props.appendChild(textInput("tooltip", "Info-bulle", p.tooltip || "", (v) => writeProps(field, { tooltip: v })));
    const sign = field.kind === "signature";
    if (!sign) {
      props.appendChild(checkInput("required", "Obligatoire", p.required, (v) => writeProps(field, { required: v })));
      props.appendChild(checkInput("readonly", "Lecture seule", p.readonly, (v) => writeProps(field, { readonly: v })));
    }

    heading("Apparence");
    if (!sign) {
      const fonts = FONTS.map((f) => [f, f]);
      if (p.font && !FONTS.includes(p.font)) fonts.push([p.font, p.font]);
      props.appendChild(selectInput("font", "Police", fonts, p.font || "Helvetica", (v) => writeProps(field, { font: v })));
      const size = el("div", "fr");
      size.appendChild(el("span", "lb", "Taille (points)"));
      const sizeRow = el("div", "e29-pair");
      const sizeInput = textInput("size", "Taille", numberText(p.size), (v) => writeProps(field, { size: Number(v) || 0 }), "number");
      const sizeField = sizeInput.querySelector("input");
      sizeInput.querySelector(".lb").remove();
      sizeField.setAttribute("aria-label", "Taille");
      sizeField.min = "0";
      sizeField.disabled = !p.size;
      sizeRow.append(sizeInput, checkInput("size-auto", "Automatique", !p.size,
        (on) => writeProps(field, { size: on ? 0 : 12 })));
      size.appendChild(sizeRow);
      props.appendChild(size);
      props.appendChild(colourInput("color", "Couleur du texte", p.color || "#000000", null,
        (v) => writeProps(field, { color: v })));
    }
    props.appendChild(colourInput("border_color", "Bordure", p.border_color === undefined ? null : p.border_color, "Aucune",
      (v) => writeProps(field, { border_color: v })));
    props.appendChild(textInput("border_width", "Épaisseur de la bordure (points)", numberText(p.border_width),
      (v) => writeProps(field, { border_width: Number(v) || 0 }), "number"));
    props.appendChild(colourInput("fill_color", "Fond", p.fill_color === undefined ? null : p.fill_color, "Aucun",
      (v) => writeProps(field, { fill_color: v }), "#ffffff"));

    if (field.kind === "text") {
      heading("Texte");
      props.appendChild(checkInput("multiline", "Plusieurs lignes", p.multiline, (v) => writeProps(field, { multiline: v })));
      props.appendChild(textInput("maxlen", "Nombre maximal de caractères (vide pour aucun)", p.maxlen ? String(p.maxlen) : "",
        (v) => writeProps(field, { maxlen: parseInt(v, 10) || 0 }), "number"));
      props.appendChild(textInput("default", "Valeur par défaut", p.default || "", (v) => writeProps(field, { default: v })));
      formatPart(field);
    } else if (field.kind === "checkbox" || field.kind === "radio") {
      heading(field.kind === "checkbox" ? "Case" : "Bouton radio");
      if (field.kind === "radio") {
        const groups = [[field.group, field.group], ...radioGroups(field.group).map((g) => [g, g]), ["", "Nouveau groupe"]];
        props.appendChild(selectInput("group", "Groupe", groups, field.group, (v) => writeProps(field, { group: v })));
      }
      props.appendChild(textInput("export", "Valeur exportée", p.export || "", (v) => writeProps(field, { export: v })));
      props.appendChild(checkInput("default_on", field.kind === "checkbox" ? "Cochée par défaut" : "Coché par défaut",
        p.default_on, (v) => writeProps(field, { default_on: v })));
    } else if (field.kind === "combobox" || field.kind === "listbox") {
      choicesPart(field);
    }
    copiesPart(field);
  }

  // The panel of a selection of two fields or more: their number, align and spread.
  function renderMulti(fields) {
    const ref = fields[0];
    props.appendChild(el("p", "e29-note", fields.length + " champs sélectionnés. Le premier choisi, « " + ref.name
      + " », sert de référence pour aligner. Maj+clic ajoute ou retire un champ\u00a0; glissez pour les déplacer, "
      + "Ctrl+glisser pour les copier, Suppr pour les supprimer."));
    const arrange = (how) => () => {
      flushPending();
      post("arrange", { page: ref.page, xrefs: fields.map((f) => f.xref), how });
    };
    heading("Aligner");
    const align = el("div", "e30-grid");
    align.setAttribute("role", "group");
    align.setAttribute("aria-label", "Aligner");
    for (const [how, name, iconName] of ARRANGE) align.appendChild(iconButton(name, iconName, "arrange-" + how, false, arrange(how), true));
    props.appendChild(align);
    heading("Répartir");
    if (fields.length < 3) {
      props.appendChild(el("p", "e29-note", "Choisissez au moins trois champs pour les répartir à intervalles égaux."));
      return;
    }
    const spread = el("div", "e30-grid");
    spread.setAttribute("role", "group");
    spread.setAttribute("aria-label", "Répartir");
    for (const [how, name, iconName] of SPREAD) spread.appendChild(iconButton(name, iconName, "arrange-" + how, false, arrange(how), true));
    props.appendChild(spread);
  }

  // the widgets of the page in their order of tabulation, as asked while writes run
  function tabOrder(pageNo) {
    const fields = ((prep && prep.fields) || []).filter((f) => f.page === pageNo);
    const sorted = fields.slice().sort((a, b) => (a.tab ?? 0) - (b.tab ?? 0));
    if (askedOrder && askedOrder.page === pageNo) {
      const order = askedOrder.order.map(fieldOf).filter(Boolean);
      if (order.length === fields.length) return order;
    }
    return sorted;
  }

  // « Ordre de tabulation »: the list of the fields of the page, each with Monter and Descendre.
  function renderTabs() {
    const pageNo = Editor.state.page;
    const order = tabOrder(pageNo);
    heading("Ordre de tabulation");
    props.appendChild(el("p", "e29-note", "En « Remplir », la touche Tab passe d'un champ au suivant dans cet ordre. "
      + "La page montre le numéro de chaque champ."));
    if (!order.length) {
      props.appendChild(el("p", "e29-note", "Cette page n'a aucun champ."));
      return;
    }
    const write = (body) => {
      flushPending();
      return post("tab-order", { page: pageNo, ...body });
    };
    const list = el("ol", "e30-tabs");
    list.setAttribute("aria-label", "Champs de la page dans l'ordre de tabulation");
    order.forEach((f, i) => {
      const row = el("li", "e29-choice");
      row.appendChild(el("span", "e30-tabname", (i + 1) + ". " + f.name));
      const swap = (j) => () => {
        const next = order.map((x) => x.xref);
        [next[i], next[j]] = [next[j], next[i]];
        askedOrder = { page: pageNo, order: next };
        const [same, other] = j === i + 1 ? ["tab-down", "tab-up"] : ["tab-up", "tab-down"];
        focusProps = [same + "-" + j, other + "-" + j];
        write({ order: next });
        renderProps(true);
        draw();
      };
      for (const [name, cls, disabled, fn] of [["Monter", "tab-up", i === 0, swap(i - 1)],
        ["Descendre", "tab-down", i === order.length - 1, swap(i + 1)]]) {
        const b = iconButton(name, "chev", cls + "-" + i, disabled, fn);
        b.classList.add(cls === "tab-up" ? "e29-up" : "e29-down");
        b.setAttribute("aria-label", name + "\u00a0: " + f.name);
        row.appendChild(b);
      }
      list.appendChild(row);
    });
    props.appendChild(list);
    const sort = el("button", "btn sm", "Trier par position");
    sort.type = "button";
    sort.dataset.prop = "tab-sort";
    sort.title = "Les lignes de haut en bas, puis de gauche à droite, telles qu'à l'écran";
    sort.addEventListener("click", () => write({ sort: true }));
    props.appendChild(sort);
  }

  // Rebuilt only when what it shows changed: the control focused keeps the focus, and a value
  // being typed stays typed.
  function renderProps(force) {
    const field = fieldOf(selected);
    const multi = sel.length > 1 ? sel.map(fieldOf).filter(Boolean) : null;
    const tabs = tabMode ? tabOrder(Editor.state.page).map((f) => [f.xref, f.name]) : null;
    const sig = JSON.stringify([mode, tabs, multi ? multi.map((f) => [f.xref, f.name]) : field,
      field && field.kind === "radio" ? radioGroups() : null]);
    if (!force && sig === propsSig) return;
    propsSig = sig;
    const active = props.contains(document.activeElement) ? document.activeElement : null;
    const key = active && active.dataset.prop;
    // a value typed and not yet written stays typed, in the same field of the same widget only
    const sameWidget = !!(field && field.xref === propsXref);
    const typed = active && active.commit && active.value !== active.dataset.sent && sameWidget ? active.value : null;
    propsXref = field ? field.xref : null;
    props.replaceChildren();
    if (tabMode) {
      renderTabs();
    } else if (multi && multi.length > 1) {
      renderMulti(multi);
    } else if (!field) {
      props.appendChild(el("p", "e29-note", "Choisissez un type dans la barre, puis cliquez sur la page pour poser "
        + "un champ, ou glissez pour tracer son rectangle. Cliquez sur un champ pour le choisir\u00a0; Maj+clic ou "
        + "un cadre tracé sur la page en choisit plusieurs."));
      return;
    } else {
      renderField(field);
    }
    // a control moved by the gesture (a choice moved up or down) takes the focus in its new place
    const keys = active && focusProps ? focusProps : [key];
    focusProps = null;
    const next = keys.map((k) => k && props.querySelector('[data-prop="' + k + '"]')).find((n) => n && !n.disabled);
    if (!next) return;
    // Step 57, point 27: a typed control whose value in the document did not change stays the very
    // control the human is using, put back in place of its copy: its selection and its caret go on
    // (a width selected to be replaced by Ctrl+A, the panel drawn again once a tooltip is saved,
    // was given « 2 » after its « 1 »: « 12 »)
    if (sameWidget && next !== active && keys[0] === key && active.commit && next.commit
        && active.tagName === next.tagName && active.type === next.type && active.dataset.sent === next.value) {
      next.replaceWith(active);
      active.focus({ preventScroll: true });
      return;
    }
    if (typed !== null) next.value = typed;
    next.focus({ preventScroll: true });
  }

  // Ctrl+Z and Ctrl+Y on a box, a list or a button of the panel undo and redo the document, as on
  // the page (formulaire.js); in a typed field they stay the undo of the typing.
  props.addEventListener("keydown", (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    const key = e.key.toLowerCase();
    if (key !== "z" && key !== "y") return;
    const t = e.target;
    if (t.tagName === "TEXTAREA" || (t.tagName === "INPUT" && /^(text|number)$/.test(t.type))) return;
    e.preventDefault();
    const button = $(key === "y" || e.shiftKey ? "btn-redo" : "btn-undo");
    if (button && !button.disabled) button.click();
  });

  // ---- the page -------------------------------------------------------------------------

  const layer = el("div", "e29-layer");
  layer.id = "formprep-layer";
  layer.hidden = true;
  viewer.appendChild(layer);
  const HANDLES = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];

  function placeBox(box, page, d) {
    const s = scale(page);
    box.style.left = (img.offsetLeft + d[0] * s) + "px";
    box.style.top = (img.offsetTop + d[1] * s) + "px";
    box.style.width = ((d[2] - d[0]) * s) + "px";
    box.style.height = ((d[3] - d[1]) * s) + "px";
  }

  function fieldBox(field, page) {
    const on = sel.includes(field.xref);
    const box = el("div", "e29-field" + (on ? " e29-sel" : "") + (on && sel.length > 1 && field.xref === sel[0] ? " e30-ref" : ""));
    box.tabIndex = 0;
    box.setAttribute("role", "button");
    box.setAttribute("aria-pressed", on ? "true" : "false");
    box.setAttribute("aria-label", "Champ " + field.name + " (" + (KIND_LABEL[field.kind] || field.kind) + ")");
    box.dataset.xref = String(field.xref);
    box.dataset.kind = field.kind;
    box.dataset.name = field.name;
    box.title = field.name;  // the whole name, cut at rest to the width of the field (B05)
    box.appendChild(el("span", "e29-name", field.name));
    if (tabMode) {
      const rank = tabOrder(field.page).findIndex((f) => f.xref === field.xref);
      box.appendChild(el("span", "e30-tab", String(rank + 1)));
      box.dataset.tab = String(rank + 1);
    }
    if (on && sel.length === 1) {
      for (const h of HANDLES) {
        const handle = el("span", "e29-h");
        handle.dataset.h = h;
        // placed by app.css, out of the field: its inside always moves it
        handle.addEventListener("mousedown", (e) => startDrag(e, field, h));
        box.appendChild(handle);
      }
    }
    box.addEventListener("mousedown", (e) => startDrag(e, field, null));
    box.addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && !(sel.length === 1 && field.xref === selected)) {
        e.preventDefault();
        if (e.shiftKey) toggleField(field.xref);
        else selectField(field.xref, true);
      }
    });
    placeBox(box, page, shownRect(field));
    return box;
  }

  function proposalBox(p, pageNo, page) {
    const label = p.name || (p.kind === "checkbox" ? "Case à cocher" : "Texte");
    const box = el("div", "e30-prop");
    box.tabIndex = 0;
    box.setAttribute("role", "button");
    box.setAttribute("aria-label", "Proposition " + label + " (" + KIND_OF_PROPOSAL[p.kind] + ")");
    box.title = "Créer le champ « " + label + " »";
    box.dataset.kind = p.kind;
    box.dataset.name = p.name || "";
    // the name the field will take, shown as a field shows its own: cut at rest to the width of
    // the proposal, whole on hover or focus (30/B10, B05 of step 29)
    box.appendChild(el("span", "e30-pname", label));
    box.addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
    });
    box.addEventListener("click", (e) => {
      e.stopPropagation();
      createProposal(pageNo, p);
    });
    box.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        const at = [...layer.querySelectorAll(".e30-prop")].indexOf(box);
        nextProposal = { at, until: performance.now() + 3000 };
        createProposal(pageNo, p);
      }
    });
    placeBox(box, page, toDisplay(page, p.rect));
    return box;
  }

  function boxOf(xref) {
    return layer.querySelector('.e29-field[data-xref="' + xref + '"]');
  }

  let nextProposal = null;   // {at, until}: the place of the proposal just created by the keyboard

  function draw() {
    if (drag) return;
    const state = Editor.state;
    const show = mode === "preparer" && !!state.doc && !!prep && prep.editable && !img.hidden;
    layer.hidden = !show;
    if (!show) {
      layer.replaceChildren();
      return;
    }
    const focused = layer.contains(document.activeElement) && document.activeElement.dataset.xref;
    const page = state.doc.pages[state.page];
    layer.replaceChildren(...proposalsOf(state.page).filter((p) => !p.asked).map((p) => proposalBox(p, state.page, page)),
      ...prep.fields.filter((f) => f.page === state.page).map((f) => fieldBox(f, page)));
    const toFocus = focusNext !== null ? boxOf(focusNext) : focused ? boxOf(focused) : null;
    if (toFocus) {
      if (focusNext !== null) focusNext = null;
      toFocus.focus({ preventScroll: true });
    } else if (nextProposal) {
      // one created by the keyboard: the one that takes its place has the focus, through the draws
      // that follow the write, until the user goes elsewhere
      const left = layer.querySelectorAll(".e30-prop"), at = document.activeElement;
      if (performance.now() > nextProposal.until || !left.length || (at && at !== document.body)) nextProposal = null;
      else left[Math.min(nextProposal.at, left.length - 1)].focus({ preventScroll: true });
    }
  }

  function renderAll() {
    renderLead();
    renderProps(false);
    draw();
  }

  function selectField(xref, focus) {
    const same = xref === null ? !sel.length : sel.length === 1 && sel[0] === xref;
    if (!same) {
      // what was typed or nudged is asked for the field it was meant for, then the choice changes
      flushPending();
      choice++;
    }
    setSel(xref === null ? [] : [xref]);
    renderProps(false);
    draw();
    if (focus && xref !== null) {
      const box = boxOf(xref);
      if (box) box.focus({ preventScroll: true });
    }
  }

  // Maj+click: the field joins the selection, or leaves it; a field of another page starts a new one.
  function toggleField(xref) {
    flushPending();
    choice++;
    const field = fieldOf(xref);
    const first = fieldOf(sel[0]);
    if (first && field && first.page !== field.page) setSel([xref]);
    else setSel(sel.includes(xref) ? sel.filter((x) => x !== xref) : [...sel, xref]);
    renderProps(false);
    draw();
    const box = boxOf(xref);
    if (box) box.focus({ preventScroll: true });
  }

  // A press on a field chooses it; dragged, it moves (or resizes by a handle), written at the
  // release. A field of the selection drags the whole selection; Ctrl+drag copies instead.
  function startDrag(e, field, handle) {
    if (e.button !== 0 || mode !== "preparer" || armed) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.shiftKey && !handle) {
      toggleField(field.xref);
      return;
    }
    const copy = (e.ctrlKey || e.metaKey) && !handle;
    if (!sel.includes(field.xref)) selectField(field.xref, true);
    else {
      flushPending();
      const own = boxOf(field.xref);
      if (own) own.focus({ preventScroll: true });
    }
    const page = pageOf(field);
    const s = scale(page);
    const fields = handle ? [field] : selFields();
    if (!fields.length) return;
    const starts = fields.map(shownRect);
    // the token of the reply the drag starts from: the release writes with it (B11)
    const token = prep.doc_token;
    const x0 = e.clientX, y0 = e.clientY;
    const ghosts = [];
    drag = { xref: field.xref, rects: starts, moved: false, delta: [0, 0] };
    const move = (ev) => {
      if (!drag.moved && Math.abs(ev.clientX - x0) + Math.abs(ev.clientY - y0) < 3) return;
      drag.moved = true;
      const dx = (ev.clientX - x0) / s, dy = (ev.clientY - y0) / s;
      if (handle) {
        drag.rects = [resizeRect(page, starts[0], handle, dx, dy)];
      } else if (fields.length === 1 && !copy) {
        drag.rects = [moveRect(page, starts[0], dx, dy)];
      } else {
        drag.delta = blockDelta(page, starts, dx, dy);
        drag.rects = starts.map((r) => shift(r, drag.delta[0], drag.delta[1]));
      }
      if (copy) {
        // an outline of each copy follows the mouse, the fields stay where they are
        if (!ghosts.length) {
          for (const f of fields) {
            const g = el("div", "e30-ghost");
            g.dataset.xref = String(f.xref);
            layer.appendChild(g);
            ghosts.push(g);
          }
        }
        ghosts.forEach((g, i) => placeBox(g, page, drag.rects[i]));
        return;
      }
      fields.forEach((f, i) => {
        const box = boxOf(f.xref);
        if (box) placeBox(box, page, drag.rects[i]);
      });
    };
    const up = (ev) => {
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseup", up);
      const done = drag;
      drag = null;
      for (const g of ghosts) g.remove();
      // a gesture given up (noTap, a second finger came: step 72): the fields go back, nothing written
      if (!done.moved || ev.noTap) {
        draw();
        return;
      }
      if (copy) {
        const delta = toUnrotatedDelta(page, done.delta[0], done.delta[1]);
        if (!delta[0] && !delta[1]) {
          draw();
          return;
        }
        post("duplicate", { page: field.page, xrefs: fields.map((f) => f.xref), delta }, token);
      } else if (fields.length === 1) {
        writeRect(fields[0], done.rects[0], token);
      } else {
        writeMove(fields, done.rects, done.delta, token);
      }
    };
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  }

  // A drag on an empty place of the page, no type pressed: a lasso (dashed frame) chooses the
  // fields it touches (Maj: added to the selection).
  function startLasso(e, page) {
    const s = scale(page);
    const box = img.getBoundingClientRect();
    const at = (ev) => [Math.min(Math.max((ev.clientX - box.left) / s, 0), page.width),
      Math.min(Math.max((ev.clientY - box.top) / s, 0), page.height)];
    const p0 = at(e);
    const x0 = e.clientX, y0 = e.clientY;
    const adding = e.shiftKey;
    const frameBox = el("div", "e30-lasso");
    let d = null;
    drag = { lasso: true };
    const move = (ev) => {
      if (!d && Math.abs(ev.clientX - x0) + Math.abs(ev.clientY - y0) < 3) return;
      if (!d) layer.appendChild(frameBox);
      const p = at(ev);
      d = [Math.min(p0[0], p[0]), Math.min(p0[1], p[1]), Math.max(p0[0], p[0]), Math.max(p0[1], p[1])];
      placeBox(frameBox, page, d);
    };
    const up = (ev) => {
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseup", up);
      drag = null;
      frameBox.remove();
      if (ev.noTap) return;  // a gesture given up (step 72): the selection stays as it was
      if (!d) return;  // a click: the click on the page lets the selection go
      swallowClick = true;
      const hits = prep.fields.filter((f) => f.page === Editor.state.page).filter((f) => {
        const r = shownRect(f);
        return r[0] <= d[2] && r[2] >= d[0] && r[1] <= d[3] && r[3] >= d[1];
      }).map((f) => f.xref);
      flushPending();
      choice++;
      const first = fieldOf(sel[0]);
      const keep = adding && first && first.page === Editor.state.page ? sel : [];
      setSel([...keep, ...hits.filter((x) => !keep.includes(x))]);
      renderProps(false);
      draw();
    };
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  }

  // A type pressed: a press on the page starts the rectangle of the new field (orange frame), the
  // release creates it; a click (a side under MIN_SIDE) poses the default size at the point.
  img.addEventListener("mousedown", (e) => {
    const state = Editor.state;
    if (mode !== "preparer" || e.button !== 0 || !state.doc || !prep || !prep.editable) return;
    if (document.querySelector(OTHER_TOOL)) return;
    const pageNo = state.page;
    const page = state.doc.pages[pageNo];
    if (!armed) {
      startLasso(e, page);
      return;
    }
    e.preventDefault();
    swallowClick = true;
    flushPending();
    const s = scale(page);
    const box = img.getBoundingClientRect();
    const at = (ev) => [Math.min(Math.max((ev.clientX - box.left) / s, 0), page.width),
      Math.min(Math.max((ev.clientY - box.top) / s, 0), page.height)];
    const p0 = at(e);
    const kind = armed;
    const draft = el("div", "e29-draft");
    layer.appendChild(draft);
    let d = [p0[0], p0[1], p0[0], p0[1]];
    placeBox(draft, page, d);
    const move = (ev) => {
      const p = at(ev);
      d = [Math.min(p0[0], p[0]), Math.min(p0[1], p[1]), Math.max(p0[0], p[0]), Math.max(p0[1], p[1])];
      placeBox(draft, page, d);
    };
    const up = (ev) => {
      document.removeEventListener("mousemove", move);
      document.removeEventListener("mouseup", up);
      draft.remove();
      if (ev.noTap) {
        // a gesture given up (a second finger came, step 72): no field, the type stays pressed,
        // and no click comes to be swallowed
        swallowClick = false;
        return;
      }
      if (d[2] - d[0] < MIN_SIDE || d[3] - d[1] < MIN_SIDE) {
        const [w, h] = KINDS.find((k) => k.kind === kind).size;
        d = clampRect(page, [p0[0], p0[1], p0[0] + w, p0[1] + h]);
      }
      arm(null);
      // the field created is chosen, the keys act on it at once (its frame focused once drawn)
      createField(kind, pageNo, d).then((reply) => {
        // the frame of the field created takes the focus only if the user chose nothing since
        if (reply && reply.field && reply.current) {
          focusNext = reply.field.xref;
          draw();
        }
      });
    };
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  });

  // a drag on the page in « Préparer » is a lasso or a new field, never a drag of the image
  img.addEventListener("dragstart", (e) => { if (mode === "preparer") e.preventDefault(); });

  // The click that ends a creation reaches no other tool of the page; a click on the page with no
  // type pressed lets the field go.
  viewer.addEventListener("click", (e) => {
    if (e.target !== img || mode !== "preparer") return;
    if (swallowClick) {
      swallowClick = false;
      e.stopPropagation();
    } else if (sel.length) {
      selectField(null);
    }
  }, true);

  // ---- keyboard -------------------------------------------------------------------------

  // Out of any input (the rule of step 26): arrows move the selection by 1 point, Maj+arrow by
  // 10, Suppr deletes it, Échap lets the type pressed go, else the selection, else the proposals.
  const ARROWS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  document.addEventListener("keydown", (e) => {
    if (mode !== "preparer" || e.defaultPrevented || document.querySelector("dialog[open]")) return;
    const t = e.target;
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable;
    if (e.key === "Escape") {
      if (armed) {
        e.preventDefault();
        arm(null);
      } else if (!typing && sel.length) {
        e.preventDefault();
        selectField(null);
      } else if (!typing && (detected || detecting || whole)) {
        e.preventDefault();
        clearDetection();
      }
      return;
    }
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
    // the thumbnails, the rail and the panel keep their own keys (Suppr deletes pages there)
    if (t.closest && t.closest("nav, dialog, .menu, #side")) return;
    const fields = selFields();
    if (!fields.length || drag) return;
    if (ARROWS[e.key]) {
      e.preventDefault();
      const step = e.shiftKey ? 10 : 1;
      nudgeBy(ARROWS[e.key][0] * step, ARROWS[e.key][1] * step);
    } else if (e.key === "Delete" && !e.shiftKey) {
      e.preventDefault();
      flushNudge();
      if (fields.length === 1) deleteField(fields[0]);
      else post("delete", { page: fields[0].page, xrefs: fields.map((f) => f.xref) });
    }
  });

  // ---- following the document -------------------------------------------------------------

  async function load(force) {
    const doc = Editor.state.doc;
    if (!doc) {
      prep = null;
      failed = false;
      loadedFor = null;
      setSel([]);
      detected = null;
      tiesKept = null;
      renderAll();
      return;
    }
    if (force || doc.revision !== loadedFor || !prep) {
      loadedFor = doc.revision;
      const about = aboutOf(doc);
      const ticket = ++request;
      let reply = null;
      let done;
      reading = new Promise((resolve) => { done = resolve; });
      try {
        reply = await Editor.api("/api/formprep/fields", { quiet: true });
      } catch (e) {
        if (ticket === request) loadedFor = null;
      }
      done();
      if (ticket !== request) return;
      reading = null;
      prep = reply;
      readAbout = about;
      failed = !reply;
      // the selection keeps the widgets that still exist (a gesture, Annuler)
      setSel(sel.filter((x) => fieldOf(x)));
    } else if (reading) {
      // the same revision is being read: its fields are waited for
      await reading;
      return;
    }
    renderAll();
  }

  // Step 39, the rule of the five scripts that read for a panel: the panel is shown while its
  // task is the current one and the panel is open. At a new revision, shown, it reads it; not
  // shown, it drops what it holds and any reply on its way, and reads nothing; the moment it
  // becomes shown (a task chosen, the panel opened), it reads the current revision. Here
  // « Préparer » counts as shown too: its fields stay drawn on the page with the panel closed.
  const shown = () => Editor.currentTask() === "formulaire" && (frame.dataset.volet !== "ferme" || mode === "preparer");
  function sync() {
    const doc = Editor.state.doc;
    if (shown() || !doc) {
      // the reading of this revision under way draws once it comes (load would ask it again)
      if (reading && doc && doc.revision === loadedFor) return;
      load(false);
    } else if (doc.revision !== loadedFor) {
      if (loadedFor === null) return;
      // of the reply of the former revision only what describes the document is kept (editable,
      // reason, xfa: the bar of types, no note of failure, B01); its fields, its token and the
      // invite « aucun champ » wait for the read of the current revision (B03, B04). A revision
      // that may have changed that description (another file, another protection, a write of the
      // protection) keeps nothing: until the read answers, neither the bar of types nor a note
      // of protection, XFA or failure (B07)
      if (prep && readAbout === aboutOf(doc)) prep = { ...prep, fields: [], doc_token: null, stale: true };
      else prep = null;
      failed = false;
      loadedFor = null;
      ++request;
      reading = null;
      setSel([]);
      renderAll();
    }
  }
  Editor.on("change", sync);
  // Another document shown (a file opened, the same file opened again, a new one, closed): core
  // emits "open" right after "change". Nothing of the former reply survives, not even what
  // describes the document (editable, reason, xfa, B05): no note, no bar, no invite, no field
  // until the read of this document answers. A revision number never comes back (it counts for
  // the whole engine process): the read sync has just asked on "change" is already the read of
  // this document and is kept; one is asked only when none of the current revision has left.
  Editor.on("open", () => {
    const doc = Editor.state.doc;
    prep = null;
    failed = false;
    setSel([]);
    renderAll();  // not editable: renderLead also lets go of a detection and of a type armed
    if (doc && shown() && !(reading && loadedFor === doc.revision)) load(false);
  });
  Editor.on("task", () => {
    if (Editor.currentTask() !== "formulaire") setMode("remplir", true);
    else if (whole) setMode("preparer");  // back to the run under way and its progress (B02)
  });
  Editor.on("task", sync);
  new MutationObserver(sync).observe(frame, { attributes: true, attributeFilter: ["data-volet"] });
  window.addEventListener("resize", () => draw());
  img.addEventListener("load", () => {
    renderLead();
    if (tabMode) renderProps(false);
    draw();
  });
  Editor.watchCalls({
    // a gesture of the base or of another tool waits for what « Préparer » has still to write
    before: async (path) => {
      if (!path.startsWith("/api/formprep/")) await flushAll();
      return true;
    },
    after: (path) => {
      // the task Protection wrote the document again: its permissions are no longer known
      if (path === "/api/structure/write") protectionWrites++;
      // a step undone or redone may be one that renumbered the pages; without any such step since
      // the opening, the proposals stay through Annuler (30/B08)
      if (RENUMBERS.has(path) || (renumbered && HISTORY.has(path))) {
        if (RENUMBERS.has(path)) renumbered = true;
        clearDetection(STOPPED + ", les pages ont changé");
        tiesKept = null;
        // a detection still under way is dropped too: its note leaves
        renderLead();
      }
      if (REPLACES.has(path)) {
        renumbered = false;
        detected = null;
        tiesKept = null;
        clearDetection(STOPPED + ", le document a été remplacé");
        setMode("remplir");
      }
    },
  });

  window.EditorFormPrep = { mode: () => mode, setMode, selectField, toggleField, moveRect, resizeRect, clampRect,
    toDisplay, toUnrotated, writeRect, createField, deleteField, writeProps, nudgeBy, selection: () => sel.slice() };
  renderAll();
})();
