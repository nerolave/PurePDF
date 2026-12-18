/*
 * protection.js: the task « Protection » of the rail (step 13).
 *
 * Shows the protection read by GET /api/structure/protection (state, method, permitted
 * actions) and three sections: « Mot de passe » (the opening password: none, the current
 * one when the application knows it, a new one), « Actions permises » (four boxes; one
 * unchecked asks for the owner password, « mot de passe des droits »), « Filigrane »
 * (text, size, colour, opacity, angle, pages). One button writes the document with these
 * settings through POST /api/structure/write (contract at the head of
 * app/engine/structure.py) into the file chosen by Editor.pickSavePath, then the written
 * file is the open document. When the document is protected and its owner password is
 * not known, the panel asks for it: the engine checks it once against the file.
 * The protection is read at each revision only while the panel is shown (step 39: see
 * sync below).
 *
 * Step 68: under « État actuel », the section « JavaScript » of javascript.js, its lock
 * (« JavaScript bloqué » or « JavaScript autorisé ») toggling the choice for the document shown.
 *
 * Passwords live in the masked fields only: never shown, never stored, sent only in the
 * body of /write, emptied after each write.
 */
(function () {
  "use strict";

  const MAX_PASSWORD = 40;
  const MESSAGES = {
    structure_bad_request: "Cette action n'a pas abouti. Réessayez.",
    structure_stale: "Le document a changé entre-temps\u00a0: recommencez.",
    structure_bad_password: "Le mot de passe doit compter de 1 à " + MAX_PASSWORD + " caractères, lettres sans accent, chiffres, espaces ou signes du clavier.",
    structure_password_mismatch: "Les deux saisies du mot de passe diffèrent.",
    structure_unsaved_changes: "Enregistrez d'abord vos modifications, puis réglez la protection.",
    structure_signed: "Ce PDF porte une signature numérique\u00a0: sa protection ne peut pas être changée.",
    structure_restricted: "Le mot de passe des droits de ce PDF est inconnu\u00a0: saisissez-le pour changer sa protection.",
    structure_not_owner: "Ce PDF a été ouvert avec son mot de passe d'ouverture\u00a0: donnez son mot de passe des droits.",
    structure_not_protected: "Ce PDF n'est pas protégé.",
    structure_is_directory: "Ce chemin désigne un dossier\u00a0: indiquez un nom de fichier .pdf.",
    structure_not_pdf_path: "Le nom du fichier doit se terminer par .pdf.",
    structure_folder_not_found: "Le dossier de destination n'existe pas.",
    structure_relative_path: "Indiquez le chemin complet du fichier, lecteur compris.",
    structure_file_exists: "Ce fichier existe déjà.",
    structure_write_failed: "L'écriture du fichier a échoué\u00a0; le fichier de destination est intact.",
    structure_opening_unknown: "Le mot de passe d'ouverture actuel n'est pas connu de l'application\u00a0: choisissez « Aucun » ou « Nouveau ».",
    structure_owner_password_missing: "Une action décochée demande un mot de passe des droits.",
    structure_owner_same: "Le mot de passe des droits doit différer du mot de passe d'ouverture.",
    structure_owner_password_required: "Donnez le mot de passe des droits actuel de ce PDF pour changer sa protection.",
    structure_wrong_owner_password: "Mot de passe des droits incorrect.",
    structure_owner_unverifiable: "Le fichier dont vient ce document ne peut pas être relu\u00a0: le mot de passe des droits ne peut pas être vérifié.",
    structure_watermark_text: "Le texte du filigrane doit compter de 1 à 60 caractères, sans tabulation ni retour à la ligne.",
    structure_watermark_size: "La taille du filigrane va de 8 à 200 points.",
    structure_watermark_color: "Couleur du filigrane non reconnue\u00a0: choisissez-en une autre.",
    structure_watermark_opacity: "L'opacité du filigrane va de 5 à 100\u00a0%.",
    structure_watermark_angle: "L'angle du filigrane va de -180 à 180 degrés.",
    structure_watermark_pages: "Pages du filigrane illisibles\u00a0: écrivez par exemple « 1-3, 5 », avec des numéros de pages du document.",
    structure_watermark_glyph: "La police du filigrane n'a pas l'un des caractères du texte\u00a0: retirez-le.",
  };
  const CODES = Object.keys(MESSAGES);
  const UNSAVED = "Enregistrez d'abord vos modifications, puis réglez la protection.";
  const SIGNED = "Ce PDF porte une signature numérique\u00a0: sa protection ne peut pas être changée.";
  const ACTIONS = [["print", "Imprimer"], ["copy", "Copier le texte"], ["modify", "Modifier"],
    ["annotate", "Annoter et remplir les formulaires"]];
  const DEFAULTS = { text: "CONFIDENTIEL", size: 48, color: "#808080", opacity: 30, angle: 45 };

  let body = null;
  let prot = null; // GET /api/structure/protection
  let loading = 0;
  let busy = false;
  let seenRevision = null;
  let form = null; // what the user chose, kept across redraws of the same document
  let pagesTouched = false;

  // ---- helpers ------------------------------------------------------------------

  function el(tag, text, attrs) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    Object.assign(node, attrs || {});
    return node;
  }

  function field(label, input, hint) {
    const row = el("label");
    row.className = "fr prot-field";
    const name = el("span", label);
    name.className = "lb";
    row.append(name, input);
    if (hint) {
      const small = el("small", hint);
      small.className = "prot-hint";
      row.append(small);
    }
    return row;
  }

  function input(id, type, extra) {
    const node = el("input", null, { id, type, ...(extra || {}) });
    if (type !== "checkbox" && type !== "radio" && type !== "color") node.className = "in";
    return node;
  }

  function checkPassword(pw, confirmation) {
    if (pw.length < 1 || pw.length > MAX_PASSWORD || !/^[\x20-\x7e]+$/.test(pw)) return MESSAGES.structure_bad_password;
    if (pw !== confirmation) return MESSAGES.structure_password_mismatch;
    return null;
  }

  // "1-3, 5" from the selected thumbnails (0 based)
  function pagesSpec(selection) {
    const pages = [...new Set(selection || [])].map(Number).filter((n) => n >= 0).sort((a, b) => a - b);
    const parts = [];
    for (let i = 0; i < pages.length; i++) {
      let j = i;
      while (j + 1 < pages.length && pages[j + 1] === pages[j] + 1) j++;
      parts.push(i === j ? String(pages[i] + 1) : (pages[i] + 1) + "-" + (pages[j] + 1));
      i = j;
    }
    return parts.join(", ");
  }

  function checkPages(spec, count) {
    if (!spec.trim() || spec.length > 1000) return false;
    for (const item of spec.split(",")) {
      const m = /^\s*(\d{1,6})\s*(?:-\s*(\d{1,6})\s*)?$/.exec(item);
      if (!m) return false;
      const first = Number(m[1]);
      const last = m[2] ? Number(m[2]) : first;
      if (!(first >= 1 && first <= last && last <= count)) return false;
    }
    return true;
  }

  function between(value, low, high) {
    const n = Number(value);
    return value !== "" && Number.isFinite(n) && n >= low && n <= high;
  }

  function stateText(p) {
    if (!p.protected) return "Non protégé";
    if (p.restrictions_only) return "Restrictions seules (" + p.method + ")";
    return "Protégé par mot de passe (" + p.method + ")";
  }

  function actionsText(p) {
    const allowed = ACTIONS.filter(([k]) => p.permissions[k]).map(([, label]) => label.toLowerCase());
    if (allowed.length === ACTIONS.length) return "toutes";
    return allowed.length ? allowed.join(", ") : "aucune";
  }

  function newForm(p) {
    const opening = p.protected && p.has_opening_password
      ? (p.user_password_known ? "keep" : "new") : "none";
    return {
      opening, permissions: { ...p.permissions }, watermark: false, wm: { ...DEFAULTS, where: "all", pages: "" },
    };
  }

  // ---- loading ------------------------------------------------------------------

  async function load() {
    const ticket = ++loading;
    if (!Editor.state.doc) {
      prot = null;
      draw();
      return;
    }
    let answer = null;
    try {
      answer = await Editor.api("/api/structure/protection", { quiet: true });
    } catch (e) {
      answer = null;
    }
    if (ticket !== loading) return;
    prot = answer;
    draw();
  }

  // ---- drawing ------------------------------------------------------------------

  const refs = {};

  function section(title) {
    const box = el("section");
    box.className = "prot-section";
    const h = el("h3", title);
    h.className = "prot-title";
    box.append(h);
    return box;
  }

  function drawState(p) {
    const box = section("État actuel");
    box.classList.add("prot-state");
    const dl = el("dl");
    dl.className = "facts prot-facts";
    dl.append(el("dt", "Protection"), el("dd", stateText(p)));
    if (p.protected) {
      dl.append(el("dt", "Mot de passe d'ouverture"),
        el("dd", p.restrictions_only ? "aucun" : p.user_password_known ? "connu de l'application" : "inconnu de l'application"),
        el("dt", "Mot de passe des droits"),
        el("dd", p.owner_password_known ? "connu de l'application" : "inconnu de l'application"));
    }
    dl.append(el("dt", "Actions permises"), el("dd", actionsText(p)));
    box.append(dl);
    return box;
  }

  function drawOwnerNeeded() {
    const box = section("Mot de passe des droits actuel");
    box.append(el("p", "Ce PDF est protégé. Pour changer ou retirer sa protection, saisissez son mot de passe des droits actuel, ou son mot de passe unique s'il n'en a qu'un."));
    refs.current = input("protection-current-owner", "password", { autocomplete: "current-password" });
    box.append(field("Mot de passe des droits actuel", refs.current));
    return box;
  }

  function drawPassword(p) {
    const box = section("Mot de passe");
    const set = el("fieldset");
    set.className = "fr";
    const legend = el("legend", "Mot de passe d'ouverture");
    legend.className = "lb";
    const choices = el("div");
    choices.className = "choices";
    const options = [["none", "Aucun"]];
    if (p.protected && p.has_opening_password && p.user_password_known) options.push(["keep", "Garder l'actuel"]);
    options.push(["new", "Nouveau"]);
    if (!options.some(([v]) => v === form.opening)) form.opening = "new";
    refs.opening = {};
    for (const [value, label] of options) {
      const radio = input("protection-opening-" + value, "radio", { name: "protection-opening", value });
      radio.checked = form.opening === value;
      radio.addEventListener("change", () => { form.opening = value; showNew(); });
      refs.opening[value] = radio;
      const l = el("label");
      l.append(radio, document.createTextNode(label));
      choices.append(l);
    }
    set.append(legend, choices);
    box.append(set);
    const fresh = el("div");
    fresh.className = "prot-new";
    refs.open1 = input("protection-open-password", "password", { autocomplete: "new-password" });
    refs.open2 = input("protection-open-confirm", "password", { autocomplete: "new-password" });
    fresh.append(field("Nouveau mot de passe d'ouverture", refs.open1),
      field("Confirmation du mot de passe d'ouverture", refs.open2));
    box.append(fresh);
    const showNew = () => { fresh.hidden = form.opening !== "new"; };
    showNew();
    return box;
  }

  function drawActions() {
    const box = section("Actions permises");
    const list = el("div");
    list.className = "prot-boxes";
    refs.perms = {};
    const owner = el("div");
    owner.className = "prot-owner";
    const showOwner = () => { owner.hidden = ACTIONS.every(([k]) => form.permissions[k]); };
    for (const [key, label] of ACTIONS) {
      const box_ = input("protection-perm-" + key, "checkbox");
      box_.checked = !!form.permissions[key];
      box_.addEventListener("change", () => { form.permissions[key] = box_.checked; showOwner(); });
      refs.perms[key] = box_;
      const l = el("label");
      l.className = "fr e03-check";
      l.append(box_, document.createTextNode(label));
      list.append(l);
    }
    box.append(list);
    owner.append(el("p", "Décocher une action demande un mot de passe des droits, différent du mot de passe d'ouverture. Lui seul permettra de lever les restrictions."));
    refs.owner1 = input("protection-owner-password", "password", { autocomplete: "new-password" });
    refs.owner2 = input("protection-owner-confirm", "password", { autocomplete: "new-password" });
    owner.append(field("Mot de passe des droits", refs.owner1),
      field("Confirmation du mot de passe des droits", refs.owner2));
    box.append(owner);
    showOwner();
    return box;
  }

  function drawWatermark() {
    const box = section("Filigrane");
    const wm = form.wm;
    refs.wmOn = input("protection-watermark", "checkbox");
    refs.wmOn.checked = form.watermark;
    const on = el("label");
    on.className = "fr e03-check";
    on.append(refs.wmOn, document.createTextNode("Ajouter un filigrane"));
    box.append(on);
    const settings = el("div");
    settings.className = "prot-wm";
    const keep = (key, node, read) => node.addEventListener("input", () => { wm[key] = read ? read() : node.value; });
    refs.wmText = input("protection-wm-text", "text", { value: wm.text, maxLength: 60, autocomplete: "off" });
    keep("text", refs.wmText);
    refs.wmSize = input("protection-wm-size", "number", { value: String(wm.size), min: 8, max: 200, step: "any" });
    keep("size", refs.wmSize);
    refs.wmColor = input("protection-wm-color", "color", { value: wm.color });
    refs.wmColor.className = "in prot-color";
    keep("color", refs.wmColor);
    refs.wmOpacity = input("protection-wm-opacity", "number", { value: String(wm.opacity), min: 5, max: 100, step: "any" });
    keep("opacity", refs.wmOpacity);
    refs.wmAngle = input("protection-wm-angle", "number", { value: String(wm.angle), min: -180, max: 180, step: "any" });
    keep("angle", refs.wmAngle);
    const grid = el("div");
    grid.className = "prot-grid";
    grid.append(field("Corps du texte (points)", refs.wmSize), field("Teinte", refs.wmColor),
      field("Opacité (%)", refs.wmOpacity), field("Angle (degrés)", refs.wmAngle));
    settings.append(field("Texte du filigrane", refs.wmText), grid);
    const set = el("fieldset");
    set.className = "fr";
    const legend = el("legend", "Pages du filigrane");
    legend.className = "lb";
    const choices = el("div");
    choices.className = "choices";
    refs.wmAll = input("protection-wm-all", "radio", { name: "protection-wm-pages", value: "all" });
    refs.wmSome = input("protection-wm-some", "radio", { name: "protection-wm-pages", value: "some" });
    refs.wmAll.checked = wm.where === "all";
    refs.wmSome.checked = wm.where === "some";
    const l1 = el("label");
    l1.append(refs.wmAll, document.createTextNode("Toutes"));
    const l2 = el("label");
    l2.append(refs.wmSome, document.createTextNode("Ces pages\u00a0:"));
    choices.append(l1, l2);
    refs.wmPages = input("protection-wm-pages", "text", { value: wm.pages, autocomplete: "off", placeholder: "1-3, 5" });
    refs.wmPages.setAttribute("aria-label", "Ces pages");
    refs.wmPages.addEventListener("input", () => { wm.pages = refs.wmPages.value; pagesTouched = true; });
    const showPages = () => { refs.wmPages.disabled = wm.where !== "some"; };
    for (const radio of [refs.wmAll, refs.wmSome]) {
      radio.addEventListener("change", () => {
        wm.where = radio.value;
        if (wm.where === "some" && !refs.wmPages.value) {
          refs.wmPages.value = wm.pages = pagesSpec(Editor.state.selection);
        }
        showPages();
      });
    }
    set.append(legend, choices, refs.wmPages);
    settings.append(set);
    showPages();
    box.append(settings);
    const show = () => { settings.hidden = !form.watermark; };
    refs.wmOn.addEventListener("change", () => { form.watermark = refs.wmOn.checked; show(); });
    show();
    return box;
  }

  function drawFoot(enabled) {
    const foot = el("div");
    foot.className = "prot-foot";
    refs.write = el("button", "Enregistrer avec ces réglages…", { type: "button", id: "protection-write" });
    refs.write.className = "btn primary";
    refs.write.disabled = !enabled;
    refs.write.addEventListener("click", () => run(write));
    foot.append(refs.write);
    return foot;
  }

  function draw() {
    if (!body) return;
    body.innerHTML = "";
    for (const k of Object.keys(refs)) delete refs[k];
    const doc = Editor.state.doc;
    if (!doc) {
      body.append(el("p", "Ouvrez un PDF pour régler son mot de passe, ses actions permises et son filigrane.", { className: "prot-empty" }), drawFoot(false));
      return;
    }
    if (!prot) {
      body.append(el("p", "Lecture de la protection…"), drawFoot(false));
      return;
    }
    const key = (doc.path || "") + "|" + doc.name;
    if (!form || form.key !== key || form.revision !== prot.revision) {
      // a new document, or the same one read again after a write: the settings follow it
      const kept = form && form.key === key ? form : null;
      form = { ...newForm(prot), key, revision: prot.revision };
      if (kept) { form.watermark = kept.watermark; form.wm = kept.wm; }
      if (!kept) pagesTouched = false;
    }
    if (doc.modified) body.append(el("p", UNSAVED, { className: "prot-warn", id: "protection-unsaved" }));
    if (doc.signed) body.append(el("p", SIGNED, { className: "prot-warn", id: "protection-signed" }));
    body.append(drawState(prot));
    // step 68: the lock of the JavaScript of the document shown (javascript.js)
    if (window.EditorJavascript) body.append(window.EditorJavascript.section());
    if (prot.protected) body.append(drawOwnerNeeded());
    body.append(drawPassword(prot), drawActions(), drawWatermark(), drawFoot(true));
  }

  // ---- writing ------------------------------------------------------------------

  async function run(fn) {
    if (busy) return;
    busy = true;
    try { await fn(); } catch (e) { /* message already shown */ } finally { busy = false; }
  }

  function fail(text) {
    Editor.notify("error", text);
    return null;
  }

  // The body of /write from the fields, or null after a message (nothing is chosen yet).
  function collect() {
    const doc = Editor.state.doc;
    if (doc.modified) return fail(UNSAVED);
    if (doc.signed) return fail(SIGNED);
    const out = { opening: { mode: form.opening }, permissions: { ...form.permissions }, owner: null,
      current_owner_password: null, watermark: null };
    if (prot.protected) {
      if (!refs.current.value) return fail(MESSAGES.structure_owner_password_required);
      out.current_owner_password = refs.current.value;
    }
    let opening = null;
    if (form.opening === "new") {
      const wrong = checkPassword(refs.open1.value, refs.open2.value);
      if (wrong) return fail("Mot de passe d'ouverture\u00a0: " + wrong);
      opening = refs.open1.value;
      out.opening.password = refs.open1.value;
      out.opening.confirmation = refs.open2.value;
    }
    if (!ACTIONS.every(([k]) => form.permissions[k])) {
      const wrong = checkPassword(refs.owner1.value, refs.owner2.value);
      if (wrong) return fail("Mot de passe des droits\u00a0: " + wrong);
      if (opening !== null && refs.owner1.value === opening) return fail(MESSAGES.structure_owner_same);
      out.owner = { password: refs.owner1.value, confirmation: refs.owner2.value };
    }
    if (form.watermark) {
      const wm = form.wm;
      const text = refs.wmText.value;
      if (text.length < 1 || text.length > 60 || !text.trim() || /[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(text)) return fail(MESSAGES.structure_watermark_text);
      if (!between(refs.wmSize.value, 8, 200)) return fail(MESSAGES.structure_watermark_size);
      if (!/^#[0-9a-fA-F]{6}$/.test(refs.wmColor.value)) return fail(MESSAGES.structure_watermark_color);
      if (!between(refs.wmOpacity.value, 5, 100)) return fail(MESSAGES.structure_watermark_opacity);
      if (!between(refs.wmAngle.value, -180, 180)) return fail(MESSAGES.structure_watermark_angle);
      let pages = "all";
      if (wm.where === "some") {
        if (!checkPages(refs.wmPages.value, doc.page_count)) return fail(MESSAGES.structure_watermark_pages);
        pages = refs.wmPages.value;
      }
      out.watermark = { text, size: Number(refs.wmSize.value), color: refs.wmColor.value,
        opacity: Number(refs.wmOpacity.value), angle: Number(refs.wmAngle.value), pages };
    }
    return out;
  }

  function clearPasswords() {
    for (const k of ["current", "open1", "open2", "owner1", "owner2"]) if (refs[k]) refs[k].value = "";
  }

  async function write() {
    const settings = collect();
    if (!settings) return;
    const doc = Editor.state.doc;
    const path = await Editor.pickSavePath({ suggested: doc.path || doc.name });
    if (!path) return;
    const json = { ...settings, path, overwrite: Editor.native, revision: prot.revision };
    let info = null;
    try {
      for (;;) {
        try {
          info = await Editor.api("/api/structure/write", { json, handle: CODES });
          break;
        } catch (e) {
          if (e.code === "structure_file_exists" && window.confirm("Le fichier « " + path + " » existe déjà. Le remplacer\u00a0?")) {
            json.overwrite = true;
            continue;
          }
          if (CODES.includes(e.code)) Editor.notify("error", MESSAGES[e.code]);
          if (e.code === "structure_stale") load();
          throw e;
        }
      }
    } finally {
      // what was typed goes once sent, written or not: the body above was the only copy
      for (const k of ["opening", "owner"]) if (json[k]) { delete json[k].password; delete json[k].confirmation; }
      json.current_owner_password = null;
      clearPasswords();
    }
    // a watermark is drawn only by the write where it is checked: written, the form
    // starts again from the file written (box unchecked, default settings)
    form = null;
    pagesTouched = false;
    await Editor.refresh();
    Editor.notify("success", "Réglages enregistrés dans " + info.path + ", maintenant ouvert.");
  }

  // ---- wiring -------------------------------------------------------------------

  Editor.registerPanel({ id: "protection", title: "Protection", render: (container) => {
    body = container;
    body.classList.add("prot");
    draw();
  }});

  // Step 39, the rule of the five scripts that read for a panel: the panel is shown while its
  // task is the current one and the panel is open. At a new revision, shown, it reads it; not
  // shown, it drops what it holds and any reply on its way, and reads nothing; the moment it
  // becomes shown (a task chosen, the panel opened), it reads the current revision.
  const frame = document.getElementById("app-frame");
  const shown = () => Editor.currentTask() === "protection" && frame.dataset.volet !== "ferme";
  let held;  // the revision the panel shows or reads (undefined: none)
  function sync() {
    const revision = Editor.state.doc ? Editor.state.doc.revision : null;
    if (revision !== seenRevision) {
      seenRevision = revision;
      // the fields are drawn again for this revision, shown or not: what was typed for the former
      // one goes now, not once the reply comes (no field of the page keeps a password, B01 of step 16)
      clearPasswords();
    }
    if (revision === held) return;
    if (shown()) {
      // a panel that held no revision shows what it drew without one (« Ouvrez un PDF... »):
      // it says now that the revision is being read (B06)
      const fresh = held === undefined;
      held = revision;
      prot = null;
      if (fresh) draw();
      load();
    } else if (held !== undefined) {
      held = undefined;
      prot = null;
      ++loading;
      draw();
    }
  }
  Editor.on("change", (state) => {
    const revision = state.doc ? state.doc.revision : null;
    if (revision !== seenRevision) {
      sync();
      return;
    }
    sync();
    // the list of pages follows the selection of the thumbnails until the user writes in it,
    // drawn or not (a panel not shown keeps it for the moment it is drawn again)
    if (form && !pagesTouched && form.wm.where === "some") {
      form.wm.pages = pagesSpec(state.selection);
      if (refs.wmPages) refs.wmPages.value = form.wm.pages;
    }
  });
  Editor.on("task", sync);
  new MutationObserver(sync).observe(frame, { attributes: true, attributeFilter: ["data-volet"] });
  seenRevision = Editor.state.doc ? Editor.state.doc.revision : null;
  sync();
})();
