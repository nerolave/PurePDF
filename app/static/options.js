/*
 * options.js: the menu « Options » (step 56).
 *
 * The button #btn-options of the rail (app/static/index.html, between the theme and the panel) opens
 * a view of the panel by Editor.showPanelView, titled « Options », with one section, « Apparence »:
 * the theme (the same setting as #btn-theme: a choice here clicks that button, and the view follows
 * every change of data-theme), the accent (one setting for both themes, eight radios), the
 * background of the dark theme (four radios) and the one of the light theme (five radios), then
 * « Réinitialiser l'apparence », which gives back « Bleu électrique », « Graphite » and « Papier »
 * and leaves the theme as it is. A second click on the button, or Échap in the view, ends it and
 * gives the focus back to the button.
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
 * /api/mentions.
 *
 * Step 59 draws the view anew, condensed on one page: four groups, « Apparence », « Documents »,
 * « Enregistrement et impression » and « Gardé sur ce PC », one line per setting, then the link
 * « Réinitialiser les options » (« Réinitialiser l'apparence » of step 56 is gone: this link gives the
 * same look back). No setting changes its value, its route nor its default.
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
                             encadrer_calculs: true, aides_visuelles: true, aides_affichees: true };
  const BOOL = [true, false];
  const REGLAGES_KNOWN = { zoom_ouverture: ["largeur", "page", "100"], affichage_ouverture: ["une", "deux"],
                           rouvrir_session: BOOL, secours: BOOL, secours_intervalle: [30, 60, 120, 300],
                           rappel_obligatoires: BOOL, demander_portee: BOOL, encadrer_calculs: BOOL,
                           aides_visuelles: BOOL, aides_affichees: BOOL };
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

  // another tab changed a setting: read again what this tab shows
  new MutationObserver(() => {
    if (!root.dataset.e58 || root.dataset.e58 === ownMark) return;
    ownMark = root.dataset.e58;
    readReglages();
    if (window.EditorSignatureGardee && window.EditorSignatureGardee.refresh) window.EditorSignatureGardee.refresh();
    if (Editor.recents && !Editor.state.doc) Editor.recents.refresh();
    window.dispatchEvent(new Event("editor-e58-told"));
  }).observe(root, { attributes: true, attributeFilter: ["data-e58"] });
  // « Garder » or « Ne plus garder » of the home screen of this tab: the other tabs are told
  window.addEventListener("editor-recents-kept", told);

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

  // ---- the view (step 59: four groups, one line per setting) -------------------------------
  // « Apparence », « Documents », « Enregistrement et impression », « Gardé sur ce PC », then the link
  // « Réinitialiser les options ». Each line holds the name at left (with what is chosen under it, for
  // the colours and what this PC keeps) and its control at right. The sentences of help of step 58
  // are the title of the name and a description of the control for a screen reader. The accents and
  // the backgrounds are real radios, visually swatches: Tab enters the group, the arrows choose.
  const button = document.getElementById("btn-options");
  if (!button) return;
  let handle = null;
  let body = null;

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const HINT_OPENING = "Vaut pour les documents ouverts ensuite, pas pour celui qui est affiché.";

  // A line of a setting. `control` is the element at right, `target` the one named and described
  // (the control itself when omitted); `labelled`, a form control named by a <label for>.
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
    left.appendChild(label);
    if (o.now) {
      const now = el("span", "e59-now");
      now.id = id + "-now";
      left.appendChild(now);
    }
    row.append(left, control);
    if (o.hint) {
      label.title = o.hint;
      const said = el("span", "sr-only e59-hint", o.hint);
      said.id = id + "-hint";
      const before = target.getAttribute("aria-describedby");
      target.setAttribute("aria-describedby", before ? before + " " + said.id : said.id);
      row.appendChild(said);
    }
    return row;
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
      // follows when the panel closes (65/B31)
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

  // the view follows <html>: a click on #btn-theme, a choice relayed by another tab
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

  function section(id, title) {
    const sec = el("section", "e56-sec e59-group");
    sec.setAttribute("aria-labelledby", id);
    const h = el("h3", "cap sec", title);
    h.id = id;
    sec.appendChild(h);
    return sec;
  }

  function render(view) {
    body = view;
    view.classList.add("e56-options", "e59-options");

    const look = section("e56-appearance", "Apparence");
    look.appendChild(line("e59-theme", "Thème", radios("e56-theme-group", "e56-theme",
      [["clair", "Clair"], ["sombre", "Sombre"]], "e59-theme", null,
      (value) => { if (root.dataset.theme !== value) document.getElementById("btn-theme").click(); })));
    look.appendChild(line("e59-accent", "Accent", radios("e56-accent-group", "e56-accent", ACCENTS, "e59-dots",
      (value) => "accent:" + value, (value) => choose({ accent: value })), { now: true }));
    const dark = radios("e56-fond-group", "e56-fond", FONDS, "e59-squares",
      (value) => "--e56-" + value + "-bg", (value) => choose({ fond: value }));
    dark.setAttribute("aria-label", "Fond du mode sombre");
    const light = radios("e56-fond-clair-group", "e56-fond-clair", FONDS_CLAIR, "e59-squares",
      (value) => "--e56-" + value + "-bg", (value) => choose({ fond_clair: value }));
    light.setAttribute("aria-label", "Fond du mode clair");
    // one line « Fond »: the row of the theme in place shows, each theme keeps its own background
    const fonds = el("div", "e59-fonds");
    fonds.append(dark, light);
    look.appendChild(line("e59-fond", "Fond", fonds, { now: true, target: dark }));
    view.appendChild(look);

    renderReglages(view);
    sync();
    readKept();
    readKeeps();
  }

  // ---- step 58: the settings ------------------------------------------------------------------
  let kept = true;          // « Garder les fichiers récents », GET /api/recents/keep
  let keeps = null;         // what « Gardé sur ce PC » says: {signatures, mentions, style}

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
    const row = line(id + "-line", name, forget, { now: true });
    // the sentence of what is kept: the description of the button, said in full to a screen reader
    const said = el("span", "sr-only e58-said");
    said.id = id + "-state";
    forget.setAttribute("aria-describedby", said.id);
    row.appendChild(said);
    return row;
  }

  // step 79: every kept signature goes at once, and the question says how many there are now
  async function askSignature() {
    await readKeeps();
    return keeps.signatures > 1
      ? "Oublier les " + keeps.signatures + " signatures gardées\u00a0? Leurs fichiers sont supprimés de ce PC."
      : "Oublier la signature gardée\u00a0? Ses fichiers sont supprimés de ce PC.";
  }

  async function forgetSignature() {
    const several = keeps.signatures > 1;
    try {
      await send(undefined, "/api/signature-gardee", "DELETE");
      Editor.notify("success", several ? "Signatures oubliées\u00a0: leurs fichiers sont supprimés de ce PC."
        : "Signature oubliée\u00a0: ses fichiers sont supprimés de ce PC.");
    } catch (e) {
      Editor.notify("error", several ? "Une partie des signatures n'a pas pu être supprimée. Réessayez."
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
    const next = { signatures: null, mentions: null, style: null };
    try { next.signatures = (await send(undefined, "/api/signature-gardee/liste")).signatures.length; } catch (e) { /* unknown */ }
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
    const lists = { "e58-zoom": Editor.reglage("zoom_ouverture"), "e58-affichage": Editor.reglage("affichage_ouverture"),
                    "e58-secours": Editor.reglage("secours") === true ? String(Editor.reglage("secours_intervalle")) : "0" };
    for (const [id, value] of Object.entries(lists)) {
      const box = body.querySelector("#" + id);
      if (box && box.value !== value && !box.dataset.waiting) box.value = value;
    }
    const say = (id, text, short, has) => {
      const said = body.querySelector("#" + id + "-state");
      const now = body.querySelector("#" + id + "-line-now");
      const forget = body.querySelector("#" + id);
      if (said) said.textContent = text;
      if (now) now.textContent = short;
      if (forget) forget.disabled = !has;
    };
    const k = keeps || {};
    const reading = "lecture en cours…";
    say("e58-forget-signature", typeof k.signatures !== "number" ? "Signature gardée\u00a0: lecture en cours…"
      : k.signatures === 0 ? "Aucune signature n'est gardée." : k.signatures === 1 ? "Une signature est gardée sur ce PC."
        : k.signatures + " signatures sont gardées sur ce PC.",
    typeof k.signatures !== "number" ? reading : k.signatures === 0 ? "aucune" : k.signatures === 1 ? "gardée"
      : k.signatures + " gardées", k.signatures > 0);
    say("e58-forget-mentions", typeof k.mentions !== "number" ? "Mentions\u00a0: lecture en cours…"
      : k.mentions === 0 ? "Aucune mention n'est gardée." : k.mentions === 1 ? "1 mention est gardée sur ce PC."
        : k.mentions + " mentions sont gardées sur ce PC.",
    typeof k.mentions !== "number" ? reading : k.mentions === 0 ? "aucune" : k.mentions === 1 ? "1 gardée"
      : k.mentions + " gardées", k.mentions > 0);
    say("e58-forget-style", k.style === null || k.style === undefined ? "Style de l'outil « Texte »\u00a0: lecture en cours…"
      : k.style ? "Un style de l'outil « Texte » est retenu." : "Aucun style de l'outil « Texte » n'est retenu.",
    k.style === null || k.style === undefined ? reading : k.style ? "retenu" : "aucun", !!k.style);
  }

  async function resetAll() {
    // the light or dark theme in place stays as it is (answer of the human, 2026-11-30)
    const asked = "Réinitialiser toutes les options\u00a0? L'accent revient à Bleu électrique, " +
      "les fonds à Graphite et Papier\u00a0; le zoom à l'ouverture à 100 % sur une page\u00a0; les fichiers récents gardés " +
      "et la dernière session proposée\u00a0; la copie de secours gardée toutes les 30 secondes\u00a0; le rappel des champs " +
      "obligatoires, la question des pages à imprimer, les cadres des champs de calcul et les aides visuelles remis. Rien n'est effacé\u00a0: ni la liste des récents, " +
      "ni la signature, ni les mentions, ni le style retenu, ni les copies de secours.";
    if (!window.confirm(asked)) return;
    // each write says itself whether it was done; the success is said only when all were (B05 of
    // step 58): a refusal already said its own message, and the view shows what stayed
    const look = choose(Object.assign({}, DEFAULT));
    let done = await setReglages(Object.assign({}, REGLAGES_DEFAULT));
    if (!kept) {
      const back = Editor.recents && Editor.recents.keep ? await Editor.recents.keep(true)
        : await send({ keep: true }, "/api/recents/keep", "POST").then(() => true, () => false);
      done = done && back !== false;
      await readKept();
    }
    done = (await look) && done;
    if (done) Editor.notify("success", "Toutes les options sont revenues à leur réglage d'origine.");
  }

  function renderReglages(view) {
    const docs = section("e59-documents", "Documents");
    const zoomLine = line("e59-zoom", "Zoom à l'ouverture", select("e58-zoom",
      [["largeur", "Largeur de la page"], ["page", "Page entière"], ["100", "100 %"]],
      (value) => setReglages({ zoom_ouverture: value })), { labelled: true, hint: HINT_OPENING, now: true });
    // 58/B09: « 100 % » is the zoom of the tab, so a zoom changed by hand stays for the next document
    zoomLine.querySelector(".e59-now").textContent = "« 100 % » garde le zoom changé à la main";
    docs.appendChild(zoomLine);
    docs.appendChild(line("e59-affichage", "Affichage", select("e58-affichage",
      [["une", "Une page"], ["deux", "Deux pages côte à côte"]],
      (value) => setReglages({ affichage_ouverture: value })), { labelled: true, hint: HINT_OPENING }));
    docs.appendChild(line("e59-recents", "Garder les fichiers récents", toggle("e58-recents-keep", null, changeKept),
      { labelled: true, hint: "Le même réglage que « Ne plus garder » et « Garder » de l'accueil." }));
    docs.appendChild(line("e59-session", "Rouvrir la dernière session",
      toggle("e58-session", "rouvrir_session", setting("rouvrir_session")),
      { labelled: true, hint: "Proposer de rouvrir la dernière session au lancement." }));
    // step 68: the choice of the JavaScript of a PDF opened for the first time (javascript.json,
    // app/routes/javascript.py); « Bloqué » at the first launch
    const jsDefault = select("e68-js-defaut", [["bloque", "Bloqué"], ["autorise", "Autorisé"]], async (value, box) => {
      try {
        await send({ defaut: value }, "/api/javascript/defaut", "PUT");
      } catch (e) {
        Editor.notify("error", "Le réglage n'a pas pu être enregistré : le dossier des préférences ne peut pas être écrit.");
        box.value = value === "bloque" ? "autorise" : "bloque";
      }
    });
    jsDefault.value = "bloque";
    send(undefined, "/api/javascript/defaut").then((got) => {
      if (got && (got.defaut === "bloque" || got.defaut === "autorise")) jsDefault.value = got.defaut;
    }, () => {});
    docs.appendChild(line("e68-js", "JavaScript des PDF", jsDefault, { labelled: true,
      hint: "Le choix pour un PDF ouvert pour la première fois. « Autorisé » n'active jamais un PDF qui a un " +
        "script de sortie ou un script suspect, et rien ne sort jamais du fichier." }));
    // step 69, point 8: the frames of the fields of a calculation (javascript.js), shown at once
    docs.appendChild(line("e69-cadres", "Encadrer les champs de calcul",
      toggle("e69-cadres-calcul", "encadrer_calculs", setting("encadrer_calculs")),
      { labelled: true, hint: "Un cadre bleu pointillé sur les champs lus par un calcul, un cadre vert et « fx » " +
        "sur ceux qu'il remplit. Un simple affichage : ni l'enregistrement ni l'impression ne les portent." }));
    // step 82: the visual aids at all (aides_visuelles.js); unticked, the button of the zoom bar goes too
    docs.appendChild(line("e82-aides", "Aides visuelles sur la page",
      toggle("e82-aides-option", "aides_visuelles", setting("aides_visuelles")),
      { labelled: true, hint: "Les icônes des tableaux à copier, les cadres des champs de calcul et la teinte des " +
        "champs de formulaire. Décoché, elles ne s'affichent plus et leur bouton quitte la barre du zoom. " +
        "Un simple affichage\u00a0: ni le PDF, ni l'enregistrement, ni l'impression ne changent." }));
    view.appendChild(docs);

    const saving = section("e59-enregistrement", "Enregistrement et impression");
    saving.appendChild(line("e59-secours", "Copie de secours", select("e58-secours",
      [["0", "Jamais"], ["30", "30 s"], ["60", "1 min"], ["120", "2 min"], ["300", "5 min"]], changeSecours, "0"),
    { labelled: true, hint: "Une copie de secours du document en cours, gardée à cet intervalle. " +
        "« Jamais » la coupe\u00a0: les copies de secours qui restent sont effacées." }));
    saving.appendChild(line("e59-rappel", "Rappel des champs obligatoires",
      toggle("e58-rappel", "rappel_obligatoires", setting("rappel_obligatoires")),
      { labelled: true, hint: "Rappeler les champs obligatoires vides à l'enregistrement. Coupé, l'enregistrement " +
        "ne pose plus la question\u00a0; les marques sur la page et le compteur restent." }));
    saving.appendChild(line("e59-portee", "Choisir les pages à imprimer",
      toggle("e58-portee", "demander_portee", setting("demander_portee")),
      { labelled: true, hint: "Demander quelles pages imprimer. Décoché, « Imprimer » et Ctrl+P impriment tout " +
        "le document\u00a0; « Imprimer une plage » reste dans « Pages ». Vaut aussi pour « PDF vers Word »." }));
    view.appendChild(saving);

    const keepsSec = section("e59-garde", "Gardé sur ce PC");
    keepsSec.appendChild(keepLine("e58-forget-signature", "Signature", forgetSignature, "Oublier la signature",
      askSignature));
    keepsSec.appendChild(keepLine("e58-forget-mentions", "Mentions", forgetMentions, "Oublier les mentions",
      "Oublier toutes les mentions gardées\u00a0? Elles sont supprimées de ce PC. Le lieu « Fait à » reste gardé."));
    keepsSec.appendChild(keepLine("e58-forget-style", "Style du texte", forgetStyle, "Oublier le style",
      "Oublier le style retenu de l'outil « Texte »\u00a0? Les prochains textes seront en Helvetica 12, noir."));
    view.appendChild(keepsSec);

    const foot = el("div", "e59-foot");
    const all = el("button", "e59-link", "Réinitialiser les options");
    all.type = "button";
    all.id = "e58-reset-all";
    all.addEventListener("click", resetAll);
    foot.appendChild(all);
    view.appendChild(foot);
  }

  const frame = document.getElementById("app-frame");
  const panelShown = () => !frame || frame.dataset.volet !== "ferme";

  function mark() {
    const on = !!handle && panelShown();
    button.classList.toggle("is-on", on);
    button.setAttribute("aria-expanded", on ? "true" : "false");
  }

  function open() {
    const view = Editor.showPanelView({
      title: "Options",
      hint: "Apparence et réglages de PurePDF",
      onBack: () => { if (handle === view) { handle = null; body = null; mark(); } },
      render: (inside) => render(inside),
    });
    if (!view) return;   // the view in place refused to leave
    handle = view;
    mark();
  }

  function close() {
    const view = handle;
    handle = null;
    body = null;
    mark();
    view.close();
    button.focus();
  }

  button.addEventListener("click", () => {
    if (handle && !panelShown()) {
      // the view is still in place behind the hidden panel: the click shows it (as « À Propos »)
      Editor.setPanelOpen(true);  // step 67: no button of the rail any more
      mark();
      return;
    }
    if (handle) close();
    else open();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !handle || e.defaultPrevented || document.querySelector("dialog[open]")) return;
    const at = document.activeElement;
    if (at !== button && !(body && body.contains(at))) return;
    e.preventDefault();
    close();
  });
  if (frame) new MutationObserver(mark).observe(frame, { attributes: true, attributeFilter: ["data-volet"] });
  mark();
})();
