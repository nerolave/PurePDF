/*
 * options.js: the window « Options » (steps 56, 58, 59; drawn as a window by step 83).
 *
 * The button #btn-options of the rail (app/static/index.html, under the theme) opens a modal window,
 * dialog #options-dialog, in the middle of the page: at left the six headings (a list of tabs: the
 * arrows change of heading, Tab goes to the settings), at right the settings of the heading chosen, in
 * cards, each with its name, a short explanation always in sight and its control. Échap, the cross
 * or a click outside closes it and gives the focus back to the button. The window opens again on the
 * heading seen last (the setting rubrique_options, written as soon as it is chosen).
 * Editor.openOptions(heading, card, from) opens it from elsewhere, on a heading, the card of this id
 * in sight; the focus then goes back to `from`.
 *
 * The look: the theme (the same setting as #btn-theme: a choice here clicks that button, and the window
 * follows every change of data-theme), the accent (one setting for both themes, eight radios), the
 * background of the dark theme (four radios) and the one of the light theme (five radios).
 *
 * The choices are the attributes data-accent, data-fond (dark) and data-fond-clair (light) of
 * <html>, read by app.css, which gives each theme its own variant of the accent. They are read from
 * GET /api/options (app/routes/options.py) as soon as this script runs; app.css keeps the page
 * unpainted until data-fond and data-fond-clair are there, so no other look is ever shown first.
 * A choice applies at once and is written by PUT /api/options; onglets.js relays the attributes to
 * the other tabs, which apply them without writing (only a gesture of the user writes).
 *
 * Step 58 adds the other settings (see the part « step 58 » below). The settings kept elsewhere stay
 * there and are read and written by their own routes: /api/recents/keep, /api/signature-gardee,
 * /api/mentions, /api/javascript/defaut, /api/mise-a-jour/option.
 *
 * The calls go out by fetch, never by Editor.api: no route of /api/options changes the document,
 * and Editor.api takes any PUT outside its list for a change of it (as recents.js, B05 of step 47).
 */
(function () {
  "use strict";

  const ACCENTS = [
    ["bleu-electrique", "Bleu électrique"], ["cobalt", "Cobalt"], ["glacier", "Glacier"], ["indigo", "Indigo"],
    ["rose", "Rose"], ["orange", "Orange"], ["framboise", "Rouge framboise"], ["ambre", "Ambre"],
  ];
  const FONDS = [["graphite", "Graphite"], ["nuit-bleutee", "Nuit bleutée"], ["noir-profond", "Noir profond"],
                 ["ardoise", "Ardoise"]];
  const FONDS_CLAIR = [["papier", "Papier"], ["gris-neutre", "Gris neutre"], ["blanc-pur", "Blanc pur"],
                       ["brume-bleutee", "Brume bleutée"], ["lin", "Lin"]];
  const DEFAULT = { accent: "bleu-electrique", fond: "graphite", fond_clair: "papier" };
  const KNOWN = { accent: ACCENTS.map((a) => a[0]), fond: FONDS.map((f) => f[0]),
                  fond_clair: FONDS_CLAIR.map((f) => f[0]) };
  const ATTR = { accent: "accent", fond: "fond", fond_clair: "fondClair" };   // the dataset names on <html>
  // step 64 (56 B05): whether `value` is a known look for the dataset name `attr` (onglets.js checks a relayed look by it)
  Editor.lookKnown = (attr, value) => Object.keys(ATTR).some((key) => ATTR[key] === attr && KNOWN[key].includes(value));
  const WATCHED = ["data-accent", "data-fond", "data-fond-clair"];
  const MESSAGES = {
    options_bad_request: "Ce choix d'apparence n'existe pas.",
    options_write_failed: "L'apparence n'a pas pu être enregistrée\u00a0: le dossier des préférences ne peut pas être écrit.",
    options_busy: "L'apparence n'a pas pu être enregistrée\u00a0: une autre fenêtre de PurePDF la tient. Réessayez.",
  };
  const root = document.documentElement;
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";

  const current = () => ({ accent: root.dataset.accent, fond: root.dataset.fond, fond_clair: root.dataset.fondClair });

  function apply(values) {
    for (const key of Object.keys(ATTR)) {
      const value = values && KNOWN[key].includes(values[key]) ? values[key] : DEFAULT[key];
      if (root.dataset[ATTR[key]] !== value) root.dataset[ATTR[key]] = value;
    }
  }

  async function send(json, path, method) {
    const init = { method: method || (json === undefined ? "GET" : "PUT"), headers: { "X-Editor-Token": token } };
    if (json !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(json);
    }
    const response = await fetch(path || "/api/options", init);
    let got = null;
    try { got = await response.json(); } catch (e) { got = null; }
    if (!response.ok) {
      const error = new Error("options call refused (" + response.status + ")");
      error.code = got && typeof got.error === "string" ? got.error : "";
      throw error;
    }
    return got;
  }

  // ---- the stored choice, read first thing ---------------------------------------------------
  // A choice made (here or relayed by another tab) before the reading answers wins over it.
  let chosen = false;
  let reading = true;
  new MutationObserver(() => { if (reading) chosen = true; })
    .observe(root, { attributes: true, attributeFilter: WATCHED });
  (async () => {
    let got = null;
    try { got = await send(); } catch (e) { console.warn("options not read:", e && e.message); }
    reading = false;
    apply(chosen ? current() : got);
  })();

  // ---- the writes, one after the other, the last wanted written ------------------------------
  let writing = null;
  let wanted = null;
  function save(values) {
    wanted = Object.assign(wanted || {}, values);
    if (!writing) {
      // resolves to true when the last write was done (« Réinitialiser les options » waits for it)
      writing = (async () => {
        let done = true;
        while (wanted) {
          const next = wanted;
          wanted = null;
          try {
            await send(next);
            done = true;
          } catch (e) {
            done = false;
            Editor.notify("error", MESSAGES[e.code] || "L'apparence n'a pas pu être enregistrée.");
          }
        }
        writing = null;
        return done;
      })();
    }
    return writing;
  }

  function choose(values) {
    chosen = true;
    apply(Object.assign(current(), values));
    return save(values);
  }

  // ---- step 58: the other settings ---------------------------------------------------------
  // Read from GET /api/options/reglages, written by PUT (app/routes/options.py). Editor.reglage(key)
  // gives the value in place, the default until the reading answers: the scripts that follow a
  // setting read it at the moment of their gesture (print.js, pages.js, formulaire.js,
  // recents.js), and the event "editor-reglages" of window says each change. A change made here
  // sets data-e58 of <html> to a new mark, which onglets.js relays to every tab as the look; a tab
  // that sees a mark it did not set reads the settings again (and what « Signature et mentions »
  // and « Garder les fichiers récents » say).
  const REGLAGES_PATH = "/api/options/reglages";
  const REGLAGES_DEFAULT = { zoom_ouverture: "100", affichage_ouverture: "une", rouvrir_session: true,
                             secours: true, secours_intervalle: 30, rappel_obligatoires: true, demander_portee: true,
                             encadrer_calculs: true, aides_visuelles: true, aides_affichees: true,
                             fond_presentation: "theme",   // step 89
                             commentaires_affiches: false,   // beside the page (presentation_marges.js)
                             rubrique_options: "apparence" };
  const BOOL = [true, false];
  const REGLAGES_KNOWN = { zoom_ouverture: ["largeur", "page", "100"], affichage_ouverture: ["une", "deux"],
                           rouvrir_session: BOOL, secours: BOOL, secours_intervalle: [30, 60, 120, 300],
                           rappel_obligatoires: BOOL, demander_portee: BOOL, encadrer_calculs: BOOL,
                           aides_visuelles: BOOL, aides_affichees: BOOL,
                           fond_presentation: ["theme", "noir"],   // step 89: around the pages (presentation.js)
                           commentaires_affiches: BOOL,
                           // step 83: the heading of the window « Options » seen last
                           rubrique_options: ["apparence", "ouverture", "page", "enregistrement", "securite", "garde"] };
  const REGLAGES_MESSAGES = {
    options_bad_request: "Ce réglage n'existe pas.",
    options_write_failed: "Le réglage n'a pas pu être enregistré\u00a0: le dossier des préférences ne peut pas être écrit.",
    options_busy: "Le réglage n'a pas pu être enregistré\u00a0: une autre fenêtre de PurePDF le tient. Réessayez.",
  };
  let reglages = Object.assign({}, REGLAGES_DEFAULT);
  Editor.reglage = (key) => (Object.prototype.hasOwnProperty.call(reglages, key) ? reglages[key] : REGLAGES_DEFAULT[key]);
  // step 82: a script outside this view writes a setting (the button of the visual aids, aides_visuelles.js)
  Editor.setReglages = (values) => setReglages(values);

  function takeReglages(got) {
    const next = {};
    for (const key of Object.keys(REGLAGES_DEFAULT)) {
      next[key] = got && REGLAGES_KNOWN[key].includes(got[key]) ? got[key] : REGLAGES_DEFAULT[key];
    }
    reglages = next;
    window.dispatchEvent(new Event("editor-reglages"));
    if (Editor.recents && Editor.recents.redraw) Editor.recents.redraw();   // the session offered or not
  }

  let ownMark = "";
  function newMark() {
    // letters only: onglets.js relays a mark of [a-z-]
    let mark = "r";
    for (let i = 0; i < 14; i++) mark += String.fromCharCode(97 + Math.floor(Math.random() * 26));
    return mark;
  }
  function told() {
    ownMark = newMark();
    root.dataset.e58 = ownMark;
  }

  let reglagesQueue = Promise.resolve();
  function readReglages() {
    const run = reglagesQueue.then(async () => {
      try { takeReglages(await send(undefined, REGLAGES_PATH)); } catch (e) { console.warn("settings not read:", e && e.message); }
    });
    reglagesQueue = run;
    return run;
  }
  const reglagesRead = readReglages();

  // one write after the other, in the order asked; resolves to true once written
  function setReglages(values) {
    reglages = Object.assign({}, reglages, values);   // applies at once in this tab
    window.dispatchEvent(new Event("editor-reglages"));
    const run = reglagesQueue.then(async () => {
      try {
        takeReglages(await send(values, REGLAGES_PATH));
        told();
        return true;
      } catch (e) {
        Editor.notify("error", REGLAGES_MESSAGES[e.code] || "Le réglage n'a pas pu être enregistré.");
        try { takeReglages(await send(undefined, REGLAGES_PATH)); } catch (e2) { /* the settings stay as shown */ }
        return false;
      }
    });
    reglagesQueue = run.then(() => {});
    return run;
  }

  let body = null;      // the window « Options » while it is open
  let seen = null;      // the heading seen last in this tab; null, the one stored

  // another tab changed a setting: read again what this tab shows
  new MutationObserver(() => {
    if (!root.dataset.e58 || root.dataset.e58 === ownMark) return;
    ownMark = root.dataset.e58;
    if (!body) seen = null;   // step 83: the heading seen last, maybe in that tab
    readReglages();
    if (window.EditorSignatureGardee && window.EditorSignatureGardee.refresh) window.EditorSignatureGardee.refresh();
    if (Editor.recents && !Editor.state.doc) Editor.recents.refresh();
    window.dispatchEvent(new Event("editor-e58-told"));
  }).observe(root, { attributes: true, attributeFilter: ["data-e58"] });
  // « Garder » or « Ne plus garder » of the home screen of this tab: the other tabs are told
  window.addEventListener("editor-recents-kept", told);
  // step 98: the names of the colours and the author of « Annoter » (annoter.js) too
  window.addEventListener("editor-annoter-kept", told);

  // « Affichage à l'ouverture »: the document that opens, never the one shown (the event "open" of
  // core.js). « 100 % » is the zoom a tab starts with and changes nothing: the behaviour before.
  // The zoom this rule set last (width, whole page, two pages) is remembered: each time the rule sets
  // no zoom for the document that opens (« 100 % », or two pages refused to a one page document and
  // no width nor whole page to fall back on), a tab that still holds it goes back to 100 %; a zoom
  // changed by hand stays.
  let ruleZoom = null;
  function releaseRuleZoom() {
    if (ruleZoom !== null && Math.abs(Editor.state.zoom - ruleZoom) <= 1e-9) Editor.setZoom(1);
    ruleZoom = null;
  }
  function openingView() {
    const doc = Editor.state.doc;
    if (!doc) return;
    const display = Editor.reglage("affichage_ouverture");
    if (display === "deux" && doc.page_count > 1) {
      const two = document.getElementById("btn-two-pages");
      if (two && !two.disabled) { two.click(); ruleZoom = Editor.state.zoom; return; }
    }
    const zoom = Editor.reglage("zoom_ouverture");
    if (zoom === "largeur") {
      const fit = document.getElementById("btn-fit");
      if (fit && !fit.disabled) { fit.click(); ruleZoom = Editor.state.zoom; } else releaseRuleZoom();
    } else if (zoom === "page") {
      const viewer = document.getElementById("viewer");
      const page = doc.pages[Editor.state.page] || doc.pages[0];
      if (!viewer || !page) { releaseRuleZoom(); return; }
      const style = getComputedStyle(viewer);
      // the room of « Ajuster à la largeur » (core.js fitWidth), and the same in height
      const width = viewer.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 2;
      const height = viewer.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom) - 2;
      Editor.setZoom(Math.min(width / page.width, height / page.height));
      ruleZoom = Editor.state.zoom;
    } else {
      // « 100 % » (or any value this rule does not apply): no zoom set by the rule survives
      releaseRuleZoom();
    }
  }
  if (Editor.on) {
    Editor.on("open", () => {
      const doc = Editor.state.doc;
      if (!doc) return;
      reglagesRead.then(() => { if (Editor.state.doc === doc) openingView(); });
    });
  }

  // ---- the window (step 83: six headings, the settings of the one chosen in cards) ----------
  // The accents and the backgrounds are real radios, visually swatches: Tab enters the group, the
  // arrows choose.
  const button = document.getElementById("btn-options");
  if (!button) return;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  // A line of a setting. `control` is the element at right, `target` the one named and described
  // (the control itself when omitted); `labelled`, a form control named by a <label for>; `hint`, the
  // explanation under the name, also the description of the control for a screen reader.
  function line(id, name, control, opts) {
    const o = opts || {};
    const target = o.target || control;
    const row = el("div", "e59-row");
    row.id = id + "-row";
    const left = el("div", "e59-left");
    const label = el(o.labelled ? "label" : "span", "e59-name", name);
    label.id = id + "-name";
    if (o.labelled) label.htmlFor = target.id;
    else if (!target.hasAttribute("aria-label")) target.setAttribute("aria-labelledby", label.id);
    const said = el("span", "e59-hint", o.hint || "");
    said.id = o.hintId || id + "-hint";
    target.setAttribute("aria-describedby", said.id);
    left.append(label, said);
    row.append(left, control);
    return row;
  }

  // the swatches with the name of the one in place under them
  function named(id, control) {
    const box = el("div", "e83-pick");
    const now = el("span", "e59-now");
    now.id = id + "-now";
    box.append(control, now);
    return box;
  }

  // A group of radios drawn as swatches (or as the two positions of the theme): each radio is in the
  // page, visually hidden, its name in the label for a screen reader and in the title for the mouse.
  function radios(id, name, items, cls, swatch, onPick) {
    const box = el("div", "e59-radios " + cls);
    box.id = id;
    box.setAttribute("role", "radiogroup");
    for (const [value, text] of items) {
      const lab = el("label", "e56-choice e59-choice");
      const input = el("input", "e59-hit");   // over the whole swatch, unseen: the click lands on the radio
      input.type = "radio";
      input.name = name;
      input.value = value;
      input.addEventListener("change", () => { if (input.checked) onPick(value); });
      lab.appendChild(input);
      if (swatch) {
        lab.title = text;
        const dot = el("span", "e56-swatch");
        dot.setAttribute("aria-hidden", "true");
        dot.dataset.swatch = swatch(value);
        lab.append(dot, el("span", "sr-only e56-name", text));
      } else {
        lab.appendChild(el("span", "e56-name e59-seg", text));
      }
      box.appendChild(lab);
    }
    return box;
  }

  // `asks`: the value whose choice asks a question (« Jamais » of « Copie de secours »). Chromium
  // changes a closed list at each arrow: an arrow that lands on that value only browses, and the
  // question comes when the choice is confirmed, by Entrée or the focus leaving the list (59/B02),
  // and Échap drops it (65/B31);
  // a choice made with the mouse, or any other value, is taken at once.
  function select(id, items, onPick, asks = null) {
    const box = el("select", "e59-select");
    box.id = id;
    for (const [value, text] of items) {
      const option = el("option", null, text);
      option.value = value;
      box.appendChild(option);
    }
    let browsing = false;   // the last change came from a key on the closed list
    let waiting = false;    // the value `asks`, reached by a key, not confirmed yet (kept by syncReglages)
    const wait = (on) => { waiting = on; if (on) box.dataset.waiting = "1"; else delete box.dataset.waiting; };
    const confirm = () => {
      if (!waiting) return;
      wait(false);
      if (box.value === asks) onPick(box.value, box);
    };
    let before = null;      // the value taken before the keys that reached `asks`
    box.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && waiting) { e.preventDefault(); confirm(); return; }
      // Échap gives up: the value `asks` not confirmed is dropped, never taken by the blur that
      // follows when the window closes (65/B31)
      if (e.key === "Escape" && waiting) { wait(false); box.value = before; return; }
      if (!waiting) before = box.value;
      browsing = !e.altKey && ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Home", "End",
        "PageUp", "PageDown"].includes(e.key);
    });
    box.addEventListener("pointerdown", () => { browsing = false; });
    box.addEventListener("blur", confirm);
    box.addEventListener("change", () => {
      const byKey = browsing;
      browsing = false;
      wait(byKey && asks !== null && box.value === asks);
      if (!waiting) onPick(box.value, box);
    });
    return box;
  }

  // A switch: a check box named by its label (Space toggles it)
  function toggle(id, reglage, onChange) {
    const input = el("input", "e59-switch");
    input.type = "checkbox";
    input.id = id;
    if (reglage) input.dataset.reglage = reglage;
    input.addEventListener("change", () => onChange(input));
    return input;
  }

  const nameOf = (items, value) => (items.find((i) => i[0] === value) || ["", ""])[1];

  // the window follows <html>: a click on #btn-theme, a choice relayed by another tab
  function sync() {
    if (!body) return;
    const dark = root.dataset.theme !== "clair";
    const now = { "e56-theme": root.dataset.theme, "e56-accent": root.dataset.accent || DEFAULT.accent,
                  "e56-fond": root.dataset.fond || DEFAULT.fond,
                  "e56-fond-clair": root.dataset.fondClair || DEFAULT.fond_clair };
    for (const input of body.querySelectorAll("input[type=radio]")) {
      const on = input.value === now[input.name];
      if (input.checked !== on) input.checked = on;
      input.closest(".e56-choice").classList.toggle("is-on", on);
    }
    // one row of backgrounds, the one of the theme in place; each theme keeps its own
    body.querySelector("#e56-fond-group").hidden = !dark;
    body.querySelector("#e56-fond-clair-group").hidden = dark;
    body.querySelector("#e59-accent-now").textContent = nameOf(ACCENTS, now["e56-accent"]);
    body.querySelector("#e59-fond-now").textContent = dark ? nameOf(FONDS, now["e56-fond"])
      : nameOf(FONDS_CLAIR, now["e56-fond-clair"]);
    syncReglages();
    // the swatch of an accent shows its variant in the theme in place
    const variant = dark ? "--e56-" : "--e56-clair-";
    for (const dot of body.querySelectorAll(".e56-swatch")) {
      const name = dot.dataset.swatch.startsWith("accent:") ? variant + dot.dataset.swatch.slice(7) : dot.dataset.swatch;
      dot.style.background = "var(" + name + ")";
    }
  }
  new MutationObserver(sync).observe(root, { attributes: true, attributeFilter: ["data-theme", ...WATCHED] });

  function card(title, ...lines) {
    const box = el("div", "e83-card");
    box.append(el("h4", "cap", title), ...lines);
    return box;
  }

  function appearance() {
    const theme = radios("e56-theme-group", "e56-theme", [["clair", "Clair"], ["sombre", "Sombre"]], "e59-theme", null,
      (value) => { if (root.dataset.theme !== value) document.getElementById("btn-theme").click(); });
    const accents = radios("e56-accent-group", "e56-accent", ACCENTS, "e59-dots",
      (value) => "accent:" + value, (value) => choose({ accent: value }));
    const dark = radios("e56-fond-group", "e56-fond", FONDS, "e59-squares",
      (value) => "--e56-" + value + "-bg", (value) => choose({ fond: value }));
    dark.setAttribute("aria-label", "Fond du mode sombre");
    const light = radios("e56-fond-clair-group", "e56-fond-clair", FONDS_CLAIR, "e59-squares",
      (value) => "--e56-" + value + "-bg", (value) => choose({ fond_clair: value }));
    light.setAttribute("aria-label", "Fond du mode clair");
    light.setAttribute("aria-describedby", "e59-fond-hint");
    // one line « Fond »: the row of the theme in place shows, each theme keeps its own background
    const fonds = el("div", "e59-fonds");
    fonds.append(dark, light);
    return [card("Thème et couleurs",
      line("e59-theme", "Thème", theme, { hint: "Le même réglage que le bouton soleil et lune." }),
      line("e59-accent", "Couleur d'accent", named("e59-accent", accents),
        { target: accents, hint: "Met en valeur l'outil actif et les boutons principaux." }),
      line("e59-fond", "Fond", named("e59-fond", fonds),
        { target: dark, hint: "Chaque thème, clair ou sombre, garde le sien." })),
    // step 89
    card("Présentation",
      line("e89-fond", "Fond de la présentation", select("e89-fond-liste",
        [["theme", "Couleur du thème"], ["noir", "Noir"]],
        (value) => setReglages({ fond_presentation: value })), { labelled: true,
        hint: "La couleur autour des pages en plein écran (F5)." }))];
  }

  // ---- step 58: the settings ------------------------------------------------------------------
  let kept = true;          // « Garder les fichiers récents », GET /api/recents/keep
  let keeps = null;         // what « Gardé sur ce PC » says: {signatures, date, mentions, style}

  function setting(key) {
    return (input) => setReglages({ [key]: input.checked });
  }

  async function changeKept(input) {
    const want = input.checked;
    const done = Editor.recents && Editor.recents.keep ? await Editor.recents.keep(want)
      : await send({ keep: want }, "/api/recents/keep", "POST").then(() => true, () => false);
    if (!done && body) input.checked = kept;   // the question refused, or the call: as before
    await readKept();
  }

  // « Copie de secours »: « Jamais » is the copy turned off, a duration the copy kept at that interval
  async function changeSecours(value, box) {
    if (value !== "0") {
      setReglages({ secours: true, secours_intervalle: Number(value) });
      return;
    }
    if (!window.confirm("Ne plus garder de copie de secours\u00a0? Les copies de secours qui restent sur ce PC sont effacées, " +
        "celle du document en cours comprise. Vos fichiers PDF ne sont pas touchés.")) {
      syncReglages();   // the question refused: the list shows the interval in place again
      if (box.value === "0") box.value = String(Editor.reglage("secours_intervalle"));
      return;
    }
    if (!(await setReglages({ secours: false }))) return;
    // the copy of each tab goes at its next look (app/engine/secours.py); those left by a tab that
    // ended badly are thrown here
    try {
      const left = (await send(undefined, "/api/secours")).copies || [];
      for (const copy of left) {
        try { await send({ id: copy.id }, "/api/secours/throw", "POST"); } catch (e) { /* taken meanwhile */ }
      }
    } catch (e) { /* nothing listed: nothing to throw */ }
    Editor.notify("success", "Copie de secours coupée\u00a0: les copies qui restaient sont effacées.");
  }

  function keepLine(id, name, onForget, label, asked) {
    const forget = el("button", "btn sm e58-forget", "Oublier");
    forget.type = "button";
    forget.id = id;
    forget.setAttribute("aria-label", label);
    forget.title = label;
    forget.addEventListener("click", async () => {
      if (!window.confirm(typeof asked === "function" ? await asked() : asked)) return;
      await onForget();
      await readKeeps();
      told();
    });
    // the sentence of what is kept is the explanation of the line
    return line(id + "-line", name, forget, { hintId: id + "-state" });
  }

  // step 79: every kept signature goes at once, and the question says how many there are now
  async function askSignature() {
    await readKeeps();
    if (keeps.date) {  // step 96: the date written by hand goes with them
      return "Oublier " + (!keeps.signatures ? "la date manuscrite gardée\u00a0? Ses" : keeps.signatures > 1
        ? "les " + keeps.signatures + " signatures et la date manuscrite gardées\u00a0? Leurs"
        : "la signature et la date manuscrite gardées\u00a0? Leurs") + " fichiers sont supprimés de ce PC.";
    }
    return keeps.signatures > 1
      ? "Oublier les " + keeps.signatures + " signatures gardées\u00a0? Leurs fichiers sont supprimés de ce PC."
      : "Oublier la signature gardée\u00a0? Ses fichiers sont supprimés de ce PC.";
  }

  async function forgetSignature() {
    const several = keeps.signatures > 1;
    const dated = keeps.date;
    try {
      await send(undefined, "/api/signature-gardee", "DELETE");
      Editor.notify("success", dated && keeps.signatures ? "Signature et date oubliées\u00a0: leurs fichiers sont supprimés de ce PC."
        : dated ? "Date oubliée\u00a0: ses fichiers sont supprimés de ce PC." : several ? "Signatures oubliées\u00a0: leurs fichiers sont supprimés de ce PC."
        : "Signature oubliée\u00a0: ses fichiers sont supprimés de ce PC.");
    } catch (e) {
      Editor.notify("error", dated ? "La signature ou la date gardée n'a pas pu être supprimée. Réessayez."
        : several ? "Une partie des signatures n'a pas pu être supprimée. Réessayez."
        : "La signature gardée n'a pas pu être supprimée. Réessayez.");
    }
    if (window.EditorSignatureGardee && window.EditorSignatureGardee.refresh) await window.EditorSignatureGardee.refresh();
  }

  async function forgetMentions() {
    let failed = false;
    try {
      const got = await send(undefined, "/api/mentions");
      for (const m of got.mentions || []) {
        try { await send(undefined, "/api/mentions/" + encodeURIComponent(m.id), "DELETE"); } catch (e) { failed = true; }
      }
    } catch (e) { failed = true; }
    if (failed) Editor.notify("error", "Une partie des mentions n'a pas pu être supprimée. Réessayez.");
    else Editor.notify("success", "Mentions oubliées\u00a0: elles sont supprimées de ce PC.");
  }

  async function forgetStyle() {
    // the same gesture as « Réinitialiser le style » of « Texte » (mentions.js), when it is there
    if (window.EditorMentions && window.EditorMentions.resetStyle && window.EditorTexte) {
      await window.EditorMentions.resetStyle();
      return;
    }
    try {
      await send(undefined, "/api/mentions/style", "DELETE");
      Editor.notify("success", "Style du texte oublié\u00a0: les prochains textes seront en Helvetica 12, noir.");
    } catch (e) {
      Editor.notify("error", "Le style gardé n'a pas pu être supprimé. Réessayez.");
    }
  }

  async function readKept() {
    try { kept = !!(await send(undefined, "/api/recents/keep")).kept; } catch (e) { /* kept as shown */ }
    syncReglages();
  }

  // what this PC keeps, said without the image of the signature nor the text of a mention
  async function readKeeps() {
    const next = { signatures: null, date: false, mentions: null, style: null };
    try { next.signatures = (await send(undefined, "/api/signature-gardee/liste")).signatures.length; } catch (e) { /* unknown */ }
    try { next.date = !!(await send(undefined, "/api/signature-gardee/date")).date; } catch (e) { /* unknown */ }
    try { next.mentions = ((await send(undefined, "/api/mentions")).mentions || []).length; } catch (e) { /* unknown */ }
    try { next.style = !!(await send(undefined, "/api/mentions/style")).style; } catch (e) { /* unknown */ }
    keeps = next;
    syncReglages();
  }
  window.addEventListener("editor-e58-told", () => { if (body) { readKept(); readKeeps(); } });
  window.addEventListener("editor-recents-kept", () => { if (body) readKept(); });
  window.addEventListener("editor-reglages", () => { if (body) sync(); });

  function syncReglages() {
    if (!body) return;
    for (const input of body.querySelectorAll("input[type=checkbox][data-reglage]")) {
      const on = Editor.reglage(input.dataset.reglage) === true;
      if (input.checked !== on) input.checked = on;
    }
    const keepBox = body.querySelector("#e58-recents-keep");
    if (keepBox && keepBox.checked !== kept) keepBox.checked = kept;
    const lists = { "e89-fond-liste": Editor.reglage("fond_presentation"), "e58-zoom": Editor.reglage("zoom_ouverture"), "e58-affichage": Editor.reglage("affichage_ouverture"),
                    "e58-secours": Editor.reglage("secours") === true ? String(Editor.reglage("secours_intervalle")) : "0" };
    for (const [id, value] of Object.entries(lists)) {
      const box = body.querySelector("#" + id);
      if (box && box.value !== value && !box.dataset.waiting) box.value = value;
    }
    const say = (id, text, has) => {
      const said = body.querySelector("#" + id + "-state");
      const forget = body.querySelector("#" + id);
      if (said) said.textContent = text;
      if (forget) forget.disabled = !has;
    };
    const k = keeps || {};
    say("e58-forget-signature", typeof k.signatures !== "number" ? "Signature gardée\u00a0: lecture en cours…"
      : k.date ? (k.signatures === 0 ? "Une date manuscrite est gardée" : k.signatures === 1 ? "Une signature et une date manuscrite sont gardées"
        : k.signatures + " signatures et une date manuscrite sont gardées") + " sur ce PC."
      : k.signatures === 0 ? "Aucune signature n'est gardée." : k.signatures === 1 ? "Une signature est gardée sur ce PC."
        : k.signatures + " signatures sont gardées sur ce PC.", k.signatures > 0 || !!k.date);
    say("e58-forget-mentions", typeof k.mentions !== "number" ? "Mentions\u00a0: lecture en cours…"
      : k.mentions === 0 ? "Aucune mention n'est gardée." : k.mentions === 1 ? "1 mention est gardée sur ce PC."
        : k.mentions + " mentions sont gardées sur ce PC.", k.mentions > 0);
    say("e58-forget-style", k.style === null || k.style === undefined ? "Style de l'outil « Texte »\u00a0: lecture en cours…"
      : k.style ? "Un style de l'outil « Texte » est retenu." : "Aucun style de l'outil « Texte » n'est retenu.", !!k.style);
  }

  async function resetAll() {
    // the light or dark theme in place stays as it is (answer of the human, 2026-11-30)
    const asked = "Réinitialiser toutes les options\u00a0? L'accent revient à Bleu électrique, " +
      "les fonds à Graphite et Papier\u00a0; le fond de la présentation assorti à l'éditeur\u00a0; le zoom à l'ouverture à 100 % sur une page\u00a0; les fichiers récents gardés " +
      "et la dernière session proposée\u00a0; la copie de secours gardée toutes les 30 secondes\u00a0; le rappel des champs " +
      "obligatoires, la question des pages à imprimer, les cadres des champs de calcul et les aides visuelles remis. Rien n'est effacé\u00a0: ni la liste des récents, " +
      "ni la signature, ni la date manuscrite, ni les mentions, ni le style retenu, ni les copies de secours.";
    if (!window.confirm(asked)) return;
    // each write says itself whether it was done; the success is said only when all were (B05 of
    // step 58): a refusal already said its own message, and the view shows what stayed
    const look = choose(Object.assign({}, DEFAULT));
    const all = Object.assign({}, REGLAGES_DEFAULT);
    delete all.rubrique_options;   // the window stays where it is
    delete all.commentaires_affiches;   // a button of the bar, not an option of this window
    let done = await setReglages(all);
    if (!kept) {
      const back = Editor.recents && Editor.recents.keep ? await Editor.recents.keep(true)
        : await send({ keep: true }, "/api/recents/keep", "POST").then(() => true, () => false);
      done = done && back !== false;
      await readKept();
    }
    done = (await look) && done;
    if (done) Editor.notify("success", "Toutes les options sont revenues à leur réglage d'origine.");
  }

  function opening() {
    return [card("Zoom et affichage",
      // 58/B09: « 100 % » is the zoom of the tab, so a zoom changed by hand stays for the next document
      line("e59-zoom", "Zoom à l'ouverture", select("e58-zoom",
        [["largeur", "Largeur de la page"], ["page", "Page entière"], ["100", "100 %"]],
        (value) => setReglages({ zoom_ouverture: value })), { labelled: true,
        hint: "Vaut pour les documents ouverts ensuite. « 100\u00a0% » garde le zoom changé à la main." }),
      line("e59-affichage", "Affichage", select("e58-affichage",
        [["une", "Une page"], ["deux", "Deux pages côte à côte"]],
        (value) => setReglages({ affichage_ouverture: value })), { labelled: true,
        hint: "Vaut pour les documents ouverts ensuite, pas pour celui qui est affiché." })),
    card("Accueil",
      line("e59-session", "Rouvrir la dernière session",
        toggle("e58-session", "rouvrir_session", setting("rouvrir_session")),
        { labelled: true, hint: "L'accueil propose de rouvrir les documents de la dernière fois." }),
      line("e59-recents", "Garder les fichiers récents", toggle("e58-recents-keep", null, changeKept),
        { labelled: true, hint: "La liste de l'accueil. La couper l'efface, après une question." }))];
  }

  function onPage() {
    return [card("Repères à l'écran",
      // step 82: the visual aids at all (aides_visuelles.js); off, the button of the zoom bar goes too
      line("e82-aides", "Aides visuelles", toggle("e82-aides-option", "aides_visuelles", setting("aides_visuelles")),
        { labelled: true, hint: "Icônes des tableaux à copier, cadres des calculs et teinte des champs. " +
          "Coupées, leur bouton quitte la barre du zoom." }),
      // step 69, point 8: the frames of the fields of a calculation (javascript.js), shown at once
      line("e69-cadres", "Encadrer les champs de calcul",
        toggle("e69-cadres-calcul", "encadrer_calculs", setting("encadrer_calculs")),
        { labelled: true, hint: "En bleu pointillé, les champs lus par un calcul. En vert, marqués « fx », ceux qu'il remplit." }))];
  }

  function saving() {
    return [card("Enregistrement",
      line("e59-secours", "Copie de secours", select("e58-secours",
        [["0", "Jamais"], ["30", "30 s"], ["60", "1 min"], ["120", "2 min"], ["300", "5 min"]], changeSecours, "0"),
      { labelled: true, hint: "Une copie du document en cours, gardée à cet intervalle. « Jamais » efface les copies qui restent." }),
      line("e59-rappel", "Rappel des champs obligatoires",
        toggle("e58-rappel", "rappel_obligatoires", setting("rappel_obligatoires")),
        { labelled: true, hint: "L'enregistrement signale les champs vides. Coupé, leurs marques et leur compte restent affichés." })),
    card("Impression",
      line("e59-portee", "Choisir les pages à imprimer",
        toggle("e58-portee", "demander_portee", setting("demander_portee")),
        { labelled: true, hint: "Coupé, tout le document s'imprime et « Imprimer une plage » reste dans « Pages ». " +
          "Vaut aussi pour « PDF vers Word »." }))];
  }

  function security() {
    // step 68: the choice of the JavaScript of a PDF opened for the first time (javascript.json,
    // app/routes/javascript.py); « Bloqué » at the first launch
    const jsDefault = select("e68-js-defaut", [["bloque", "Bloqué"], ["autorise", "Autorisé"]], async (value, box) => {
      try {
        await send({ defaut: value }, "/api/javascript/defaut", "PUT");
      } catch (e) {
        Editor.notify("error", NOT_WRITTEN);
        box.value = value === "bloque" ? "autorise" : "bloque";
      }
    });
    jsDefault.value = "bloque";
    send(undefined, "/api/javascript/defaut").then((got) => {
      if (got && (got.defaut === "bloque" || got.defaut === "autorise")) jsDefault.value = got.defaut;
    }, () => {});

    // step 77: the daily search of an update, the setting of the box of « À propos » (mise_a_jour.js);
    // the card shows only where the search exists, the Windows executable installed
    const updates = card("Mises à jour",
      line("e83-maj", "Rechercher les mises à jour chaque jour", toggle("e83-maj-auto", null, changeUpdates),
        { labelled: true, hint: "Une fois par jour, PurePDF lit sur GitHub si une version plus récente existe. " +
          "Aucune donnée des documents n'est envoyée. Coupée, la recherche se fait à la demande, dans « À propos »." }));
    updates.id = "e83-maj-card";
    updates.hidden = true;
    (async () => {
      try {
        if ((await send(undefined, "/api/mise-a-jour")).available !== true) return;
        updates.querySelector("#e83-maj-auto").checked = (await send(undefined, "/api/mise-a-jour/option")).auto;
        updates.hidden = false;
      } catch (e) { /* not known: not offered here, « À propos » still says it */ }
    })();

    return [card("JavaScript",
      line("e68-js", "JavaScript des PDF", jsDefault, { labelled: true,
        hint: "Pour un PDF ouvert pour la première fois. « Autorisé » n'active jamais un PDF au script suspect " +
          "ou qui cherche à sortir du fichier." })), updates,
      ...(Editor.ia ? [Editor.ia.card(card)] : [])];   // step 99: the readers of tables, each installed by its button
  }

  const NOT_WRITTEN = "Le réglage n'a pas pu être enregistré\u00a0: le dossier des préférences ne peut pas être écrit.";

  async function changeUpdates(input) {
    const want = input.checked;
    try {
      input.checked = (await send({ auto: want }, "/api/mise-a-jour/option", "PUT")).auto;
      const same = document.getElementById("e77-auto");   // the box of « À propos », in place behind
      if (same) same.checked = input.checked;
    } catch (e) {
      input.checked = !want;
      Editor.notify("error", NOT_WRITTEN);
    }
  }

  function keptHere() {
    return [card("Ce que PurePDF retient",
      keepLine("e58-forget-signature", "Signature", forgetSignature, "Oublier la signature", askSignature),
      keepLine("e58-forget-mentions", "Mentions", forgetMentions, "Oublier les mentions",
        "Oublier toutes les mentions gardées\u00a0? Elles sont supprimées de ce PC. Le lieu « Fait à » reste gardé."),
      keepLine("e58-forget-style", "Style du texte", forgetStyle, "Oublier le style",
        "Oublier le style retenu de l'outil « Texte »\u00a0? Les prochains textes seront en Helvetica 12, noir."))];
  }

  // the headings: key (rubrique_options), name, sentence under the title, drawing of the icon, cards
  const RUBRIQUES = [
    ["apparence", "Apparence", "Les couleurs de PurePDF, jamais celles de vos documents",
      "M12 3.500s6 6.200 6 10.500a6 6 0 0 1-12 0c0-4.300 6-10.500 6-10.500z", appearance],
    ["ouverture", "Ouverture des documents", "Ce que fait PurePDF quand vous ouvrez un fichier",
      "M3 7a2 2 0 0 1 2-2h4l2 2.500h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", opening],
    ["page", "Sur la page", "Ce que PurePDF ajoute à l'écran, jamais dans le PDF ni à l'impression",
      "M6 3h8l4 4v14H6zM9 12h6M9 16h6", onPage],
    ["enregistrement", "Enregistrement et impression", "Ce que PurePDF garde et demande avant d'agir",
      "M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6", saving],
    ["securite", "Sécurité et mises à jour", "Ce que PurePDF autorise et vérifie",
      "M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6zM9 12l2 2 4-4", security],
    ["garde", "Gardé sur ce PC", "Ce qui resservira dans vos prochains documents",
      "M4 5h16v5H4zM5.500 10v9h13v-9M10 14h4", keptHere],
  ];

  function drawing(path) {
    const box = el("span", "e83-ic");
    box.setAttribute("aria-hidden", "true");
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "ic");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("focusable", "false");
    const shape = document.createElementNS(NS, "path");
    shape.setAttribute("d", path);
    svg.appendChild(shape);
    box.appendChild(svg);
    return box;
  }

  let said = null;      // the message shown in the window: the box of the messages is behind it

  function chooseRubrique(key, focus) {
    seen = key;
    for (const [each] of RUBRIQUES) {
      const on = each === key;
      const tab = body.querySelector("#e83-tab-" + each);
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
      if (on && focus) tab.focus();
      body.querySelector("#e83-panel-" + each).hidden = !on;
    }
    body.querySelector(".e83-panels").scrollTop = 0;
    said.textContent = "";
    keepSeen();
  }

  // written at once, so the end of PurePDF with the window open loses nothing. In the queue of the
  // settings but on its own: its answer never puts back an old value of a setting changed meanwhile,
  // and a refusal says nothing, the heading is no choice of the user
  function keepSeen() {
    const key = seen;
    if (key === Editor.reglage("rubrique_options")) return;
    reglages = Object.assign({}, reglages, { rubrique_options: key });
    reglagesQueue = reglagesQueue.then(async () => {
      try {
        await send({ rubrique_options: key }, REGLAGES_PATH);
        reglages = Object.assign({}, reglages, { rubrique_options: key });
        told();
      } catch (e) { console.warn("heading not kept:", e && e.message); }
    });
  }

  function tabKeys(e) {
    if (e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
    const at = RUBRIQUES.findIndex((r) => r[0] === seen);
    const last = RUBRIQUES.length - 1;
    const to = { ArrowDown: at === last ? 0 : at + 1, ArrowRight: at === last ? 0 : at + 1,
                 ArrowUp: at === 0 ? last : at - 1, ArrowLeft: at === 0 ? last : at - 1, Home: 0, End: last }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    chooseRubrique(RUBRIQUES[to][0], true);
  }

  function build() {
    const dialog = el("dialog", "dlg e83-options e59-options");
    dialog.id = "options-dialog";
    dialog.setAttribute("aria-labelledby", "e83-title");
    const side = el("div", "e83-side");
    const title = el("h2", null, "Options");
    title.id = "e83-title";
    const tabs = el("div", "e83-tabs");
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-orientation", "vertical");
    tabs.setAttribute("aria-label", "Rubriques");
    tabs.addEventListener("keydown", tabKeys);
    const panels = el("div", "e83-panels");
    for (const [key, name, about, path, cards] of RUBRIQUES) {
      const tab = el("button", "e83-tab");
      tab.type = "button";
      tab.id = "e83-tab-" + key;
      tab.dataset.rubrique = key;
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-controls", "e83-panel-" + key);
      tab.append(drawing(path), el("span", null, name));
      tab.addEventListener("click", () => chooseRubrique(key, true));
      tabs.appendChild(tab);
      const panel = el("section", "e83-panel");
      panel.id = "e83-panel-" + key;
      panel.setAttribute("role", "tabpanel");
      panel.setAttribute("aria-labelledby", tab.id);
      panel.append(el("h3", null, name), el("p", "e83-about", about), ...cards());
      panels.appendChild(panel);
    }
    side.append(title, tabs);
    said = el("p", "e83-said");
    said.setAttribute("role", "status");
    const main = el("div", "e83-main");
    main.append(panels, said);
    const foot = el("div", "e83-foot");
    const all = el("button", "e59-link", "Réinitialiser les options");
    all.type = "button";
    all.id = "e58-reset-all";
    all.addEventListener("click", resetAll);
    foot.appendChild(all);
    const cross = el("button", "e83-close");
    cross.type = "button";
    cross.id = "e83-close";
    cross.setAttribute("aria-label", "Fermer les options");
    cross.title = "Fermer";
    cross.appendChild(drawing("M5 5l14 14M19 5L5 19").firstChild);
    cross.addEventListener("click", close);
    // Tab goes from the headings to the settings, then to the link and the cross
    dialog.append(side, main, foot, cross);
    return dialog;
  }

  // While the window is open, the box of the messages and the bubble are behind it, dimmed and out
  // of reach: a message said meanwhile shows in the window too.
  const echo = new MutationObserver((records) => {
    if (!body) return;
    for (const record of records) {
      for (const node of record.addedNodes) {
        const text = node.querySelector && node.querySelector(":scope > span:not(.msg-meta)");
        if (!text) continue;
        said.textContent = text.textContent;
        said.classList.toggle("is-error", node.classList.contains("error"));
      }
    }
  });

  function mark() {
    button.classList.toggle("is-on", !!body);
    button.setAttribute("aria-expanded", body ? "true" : "false");
  }

  let from = null;   // what opened the window instead of the gear: the focus goes back there

  function open() {
    const dialog = build();
    body = dialog;
    document.body.appendChild(dialog);
    chooseRubrique(seen || Editor.reglage("rubrique_options"), false);
    sync();
    readKept();
    readKeeps();
    // a click outside: pressed and released on the dimmed page, never a drag that ends there
    let outside = false;
    const out = (e) => {
      const r = dialog.getBoundingClientRect();
      return e.target === dialog && (e.clientX < r.left || e.clientX >= r.right || e.clientY < r.top || e.clientY >= r.bottom);
    };
    dialog.addEventListener("pointerdown", (e) => { outside = out(e); });
    dialog.addEventListener("click", (e) => { if (outside && out(e)) close(); outside = false; });
    dialog.addEventListener("close", () => ended(dialog));
    const box = document.getElementById("messages");
    if (box) echo.observe(box, { childList: true });
    dialog.showModal();
    dialog.querySelector("#e83-tab-" + seen).focus();
    mark();
  }

  function close() {
    if (body) body.close();   // then ended(), as by Échap
  }

  function ended(dialog) {
    if (body !== dialog) return;
    body = null;
    echo.disconnect();
    dialog.remove();
    mark();
    const back = from && from.getClientRects().length ? from : button;
    from = null;
    back.focus();
  }

  Editor.openOptions = (heading, card, opener) => {
    if (body && body.open) return;
    if (body) ended(body);   // closed just now, its event « close » still to come
    seen = heading;
    open();
    from = opener || null;
    const there = card && body.querySelector("#" + card);
    if (there) there.scrollIntoView({ block: "nearest" });
  };

  button.addEventListener("click", () => { if (body) close(); else open(); });
  mark();
})();
