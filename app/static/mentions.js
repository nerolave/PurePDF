/*
 * mentions.js: step 48, « Mes mentions » and the style kept of « Texte ».
 *
 * Under the command « Texte » of the task Ajouter, the text button « Mes mentions » opens a
 * drawer in the panel: the short texts the user keeps (add, change, delete, move up and down),
 * kept by /api/mentions (app/routes/mentions.py: mentions.json in the folder of the
 * preferences), and two entries always there, « Date du jour » and « Fait à …, le … » (its place
 * set once in the drawer), their date computed at the click that lays them. A click on a mention
 * arms it: the tool « Texte » is armed and the next click on the page lays an ordinary case of
 * « Texte » filled with that text, in the last style used (it is then edited, moved, validated
 * or cancelled as any case). Échap or « Quitter » of the tool lets go of the mention. No text of
 * a mention goes into a notification: they only say what happened.
 *
 * The font, size and colour of the last case validated are kept across launches in their own
 * file (style_texte.json, /api/mentions/style); the text button « Réinitialiser le style », next
 * to « Mes mentions », removes it and brings « Texte » back to Helvetica 12 black.
 *
 * Hooks of overlay.js (loaded after this script, hence Editor.ready): window.EditorTexte
 * {choice, arm(text), armed()}, and the events "texte:style" (a text validated: the style of
 * the next case changed) and "texte:mention" (the mention armed changed), both on document.
 */
(function () {
  "use strict";

  const PATH = "/api/mentions";
  const DEFAULT = { font: "helv", size: 12, color: "#000000" };
  let state = { mentions: [], place: "", computed: [] };
  let view = null;      // the drawer shown in the panel
  let redraw = null;    // draws its list again
  let armedKey = null;  // the entry armed: the id of a mention, or the key of a computed entry
  let removed = null;   // step 57, point 1: the mention deleted last, {text, at}, for « Annuler »

  // Step 57, point 26: these calls never change the document. A read goes by Editor.api (`own`: no
  // input in progress is asked about). A write (mentions.json, style_texte.json: files of the PC) is
  // sent by itself, as recents.js does: Editor.api counts every write as a change of the document
  // still running, and a Ctrl+Z or Ctrl+Y pressed meanwhile (right after « Valider » of « Texte »,
  // which writes its style) was refused « Une opération est en cours ».
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  async function api(path, opts = {}) {
    const method = opts.method || (opts.json !== undefined ? "POST" : "GET");
    if (method === "GET") return Editor.api(path, { ...opts, own: true, quiet: true });
    const init = { method, headers: { "X-Editor-Token": token } };
    if (opts.json !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.json);
    }
    let response;
    try {
      response = await fetch(path, init);
    } catch (e) {
      Editor.api("/api/modules").catch(() => {});  // the page tells an engine stopped its own way (step 31)
      throw new Editor.ApiError(0, { error: "network", detail: String(e) });
    }
    let data = null;
    try { data = await response.json(); } catch (e) { data = null; }
    if (!response.ok) throw new Editor.ApiError(response.status, data);
    return data;
  }

  // The answers of two calls in flight may come back in any order: the state kept is the one of
  // the latest write of mentions.json (its `revision`), never the answer that arrives last.
  function take(next) {
    if (!(next && Array.isArray(next.mentions))) return;
    if (typeof state.revision === "number" && typeof next.revision === "number" && next.revision < state.revision) return;
    state = next;
  }

  // Step 57, point 3: each refusal says its own cause; the words about the text typed (`invalid`)
  // answer only the refusal of that text (mentions_bad_request), any other cause says that the
  // gesture failed (`failure`), never that the text is too long. Step 65 (B15): a text refused for
  // one of its characters (reason `character`, else `length`) is told so; `invalid` is then an
  // object that gives the words of each reason (the place), or one text that says both (a mention).
  const REFUSALS = {
    mentions_too_many: "La liste est pleine (50 mentions)\u00a0: supprimez-en une avant d'en ajouter.",
    preferences_busy: "Un autre onglet enregistre vos mentions en ce moment. Réessayez.",
    mentions_write_failed: "Le fichier de vos mentions (mentions.json) n'a pas pu être écrit sur ce PC. Vérifiez le dossier de vos préférences, puis réessayez.",
  };
  const INVALID = "Cette mention n'a pas pu être enregistrée\u00a0: une ligne de 200 caractères au plus, sans caractère invisible.";

  // `after` runs on a success, before the redraw: a deletion sets its « Annuler » there, so that the
  // single redraw finds it and gives it the focus (64 B07, 57 B04).
  async function send(path, opts, failure = "Vos mentions n'ont pas pu être enregistrées. Réessayez.", invalid = INVALID, after = null) {
    // any other gesture of the drawer ends the « Annuler » of the deletion before it
    const before = removed;
    removed = null;
    try {
      take(await api(path, opts));
      if (after) after();
      return true;
    } catch (e) {
      removed = before;
      const code = e && e.code;
      Editor.notify("error", Object.hasOwn(REFUSALS, code || "") ? REFUSALS[code]
        : code === "mentions_bad_request"
          ? (typeof invalid === "string" ? invalid : invalid[e.data && e.data.reason] || invalid.length) : failure);
      return false;
    } finally {
      if (redraw) redraw();
    }
  }

  const style = document.createElement("style");
  style.textContent = `
    .mm-open { margin: 2px 0 6px 58px; }
    .mm-list { list-style: none; margin: 0 0 12px; padding: 0; }
    .mm-list li { margin: 0 0 6px; }
    .mm-pick { display: block; width: 100%; height: auto; min-height: 34px; padding: 7px 10px; text-align: left;
      white-space: normal; overflow-wrap: anywhere; justify-content: flex-start; }
    .mm-pick small { display: block; color: var(--muted); font-size: 11.5px; }
    .mm-pick[aria-pressed=true] { background: var(--accent-soft); box-shadow: inset 0 0 0 1.5px var(--accent); color: var(--accent-ink); }
    .mm-tools { display: flex; gap: 4px; margin-top: 2px; }
    .mm-tools .btn { height: 26px; padding: 0 8px; font-size: 12px; }
    .mm-row { display: flex; gap: 6px; align-items: center; margin-bottom: 10px; }
    .mm-row .in { flex: 1; min-width: 0; }
    .mm-done { display: flex; gap: 8px; align-items: center; margin: 0 0 12px; font-size: 12.5px; }
    .mm-done .btn { height: 26px; padding: 0 8px; font-size: 12px; }
    .mm-label { display: block; margin: 10px 0 4px; color: var(--muted); font-size: 12.5px; }
    @media (max-width: 1100px) { .mm-open { margin-left: 0; } }
  `;
  document.head.appendChild(style);

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(text, className, onClick) {
    const b = el("button", className, text);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }

  // The date of the day, DD/MM/YYYY, read from the clock of the PC when called.
  function today() {
    const d = new Date();
    const two = (n) => String(n).padStart(2, "0");
    return two(d.getDate()) + "/" + two(d.getMonth() + 1) + "/" + d.getFullYear();
  }

  // The text of a computed entry is a function, called by the click that lays it: the date is
  // the one of that moment, the drawer may have stayed open past midnight.
  function textOf(key) {
    if (key === "date") return () => today();
    if (key === "fait") return () => (state.place ? "Fait à " + state.place + ", le " + today() : "");
    return null;
  }

  function arm(key, text) {
    if (!window.EditorTexte || !window.EditorTexte.arm(textOf(key) || text)) return;
    armedKey = key;
    removed = null;  // choosing a mention is a gesture of the drawer: it ends « Mention supprimée. »
    if (redraw) redraw();
  }

  function drawer(body) {
    const list = el("ul", "mm-list");
    list.setAttribute("aria-label", "Mentions");
    const placeLabel = el("label", "mm-label", "Lieu, pour « Fait à …, le … »");
    const place = el("input", "in");
    place.type = "text";
    place.maxLength = 80;
    place.id = "mm-place";
    placeLabel.htmlFor = place.id;
    const placeRow = el("div", "mm-row");
    placeRow.appendChild(place);
    const addLabel = el("label", "mm-label", "Nouvelle mention");
    const text = el("input", "in");
    text.type = "text";
    text.maxLength = 200;
    text.id = "mm-new";
    addLabel.htmlFor = text.id;
    const addRow = el("div", "mm-row");
    const add = async () => {
      const value = text.value.trim();
      if (!value) { text.focus(); return; }
      // step 57, point 2: emptied at once, so that the next mention may be typed during the save;
      // given back on a refusal only when nothing was typed since
      text.value = "";
      if (!(await send(PATH, { json: { text: value } })) && !text.value) text.value = value;
      text.focus();
    };
    addRow.append(text, button("Ajouter", "btn sm", add));
    text.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); add(); } });
    const savePlace = () => {
      if (place.value.trim() !== state.place) {
        send(PATH + "/lieu", { method: "PUT", json: { place: place.value.trim() } },
          "Ce lieu n'a pas pu être enregistré. Réessayez.", {
            length: "Ce lieu n'a pas pu être enregistré\u00a0: 80 caractères au plus.",
            character: "Ce lieu n'a pas pu être enregistré\u00a0: il contient un caractère invisible ou incomplet.",
          });
      }
    };
    place.addEventListener("change", savePlace);
    place.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); place.blur(); } });
    const done = el("div");  // step 57, point 1: « Mention supprimée. » and its « Annuler »
    body.append(list, done, placeLabel, placeRow, addLabel, addRow);

    let editing = null;  // the id of the mention whose text is being changed
    let regained = null; // the id of the mention « Annuler » put back: it takes the focus (64/B25)

    function pick(key, label, value, small) {
      const b = button("", "btn mm-pick", () => {
        if (value === null) {
          Editor.notify("warning", "Indiquez d'abord le lieu, juste en dessous de la liste.");
          place.focus();
          return;
        }
        arm(key, value);
      });
      b.append(label);
      if (small) b.appendChild(el("small", "", small));
      b.title = "Cliquez, puis cliquez sur la page à l'endroit voulu";
      b.setAttribute("aria-pressed", armedKey === key ? "true" : "false");
      mark(b, key, "pick");
      return b;
    }

    // Step 57, point 6 (48 B20): a redraw never drops the focus. The button that had it (a mention
    // armed or let go, « Monter »…) is drawn anew: the focus goes to the new one, or, when it is
    // gone (« Supprimer »), to « Annuler » of the deletion, else to the first entry of the list.
    function mark(node, key, act) {
      node.dataset.mmKey = key;
      node.dataset.mmAct = act;
    }
    redraw = () => {
      if (window.EditorTexte && !window.EditorTexte.armed()) armedKey = null;
      const had = document.activeElement;
      const focus = had && (list.contains(had) || done.contains(had))
        ? { key: had.dataset.mmKey, act: had.dataset.mmAct } : null;
      list.textContent = "";
      for (const c of state.computed) {
        const li = el("li");
        li.appendChild(pick(c.key, c.label, c.text, c.text === null ? "Lieu à indiquer ci-dessous" : c.text));
        list.appendChild(li);
      }
      state.mentions.forEach((m, i) => {
        const li = el("li");
        li.dataset.id = m.id;
        if (editing === m.id) {
          const input = el("input", "in");
          input.type = "text";
          input.maxLength = 200;
          input.value = m.text;
          input.setAttribute("aria-label", "Texte de la mention");
          const save = async () => {
            const value = input.value.trim();
            if (!value) { input.focus(); return; }
            editing = null;
            await send(PATH + "/" + m.id, { method: "PUT", json: { text: value } });
          };
          input.addEventListener("keydown", (e) => {
            if (e.key === "Enter") { e.preventDefault(); save(); }
            if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); editing = null; redraw(); }
          });
          const row = el("div", "mm-row");
          row.append(input, button("Enregistrer", "btn sm", save));
          li.appendChild(row);
          list.appendChild(li);
          input.focus();
          return;
        }
        li.appendChild(pick(m.id, m.text, m.text));
        const tools = el("div", "mm-tools");
        const change = button("Modifier", "btn ghost", () => { editing = m.id; redraw(); });
        mark(change, m.id, "change");
        change.setAttribute("aria-label", "Modifier la mention « " + m.text + " »");
        // step 57, point 1: a deletion says so, and « Annuler » puts the mention back at its place
        const remove = button("Supprimer", "btn ghost", () => send(PATH + "/" + m.id, { method: "DELETE" },
          "Cette mention n'a pas pu être supprimée. Réessayez.", INVALID, () => {
            removed = { text: m.text, at: i };
            Editor.notify("success", "Mention supprimée.");
          }));
        remove.setAttribute("aria-label", "Supprimer la mention « " + m.text + " »");
        mark(remove, m.id, "remove");
        tools.append(change, remove);
        if (i > 0) {
          const up = button("Monter", "btn ghost", () => send(PATH + "/" + m.id + "/monter", { json: {} },
            "Cette mention n'a pas pu être déplacée. Réessayez."));
          up.setAttribute("aria-label", "Monter la mention « " + m.text + " »");
          mark(up, m.id, "up");
          tools.appendChild(up);
        }
        if (i < state.mentions.length - 1) {
          const down = button("Descendre", "btn ghost", () => send(PATH + "/" + m.id + "/descendre", { json: {} },
            "Cette mention n'a pas pu être déplacée. Réessayez."));
          down.setAttribute("aria-label", "Descendre la mention « " + m.text + " »");
          mark(down, m.id, "down");
          tools.appendChild(down);
        }
        li.appendChild(tools);
        list.appendChild(li);
      });
      done.textContent = "";
      done.removeAttribute("role");
      done.className = "";
      if (removed) {
        const back = removed;
        done.className = "mm-done";
        done.setAttribute("role", "status");
        const undo = button("Annuler", "btn ghost", () => send(PATH, { json: { text: back.text, at: back.at } },
          "La mention n'a pas pu être remise. Réessayez.", INVALID, () => {
            const m = state.mentions[back.at];
            regained = (m && m.text === back.text ? m : state.mentions.find((x) => x.text === back.text) || {}).id;
          }));
        undo.title = "Remettre la mention supprimée à sa place";
        mark(undo, "", "undo");
        done.append(el("span", "", "Mention supprimée."), undo);
      }
      if (document.activeElement !== place) place.value = state.place;
      const now = document.activeElement;
      if (focus && (!now || now === document.body || !now.isConnected)) {
        const all = [...list.querySelectorAll("[data-mm-act]"), ...done.querySelectorAll("[data-mm-act]")];
        const next = all.find((n) => n.dataset.mmKey === focus.key && n.dataset.mmAct === focus.act)
          || all.find((n) => regained && n.dataset.mmKey === String(regained) && n.dataset.mmAct === "pick")
          || all.find((n) => n.dataset.mmAct === "undo") || list.querySelector(".mm-pick");
        if (next) next.focus();
      }
      regained = null;
    };
    redraw();
  }

  let opener = null;  // the button « Mes mentions »
  async function openDrawer() {
    if (!Editor.state.doc) return;
    removed = null;  // 64 B06 (57 B03): leaving the drawer ended the « Annuler » of its last deletion
    try { take(await api(PATH)); } catch (e) { /* the list read before is shown */ }
    const shown = Editor.showPanelView({ task: "ajouter", title: "Mes mentions",
      hint: "Cliquez sur une mention, puis sur la page\u00a0: elle s'y pose comme un texte tapé, à valider.",
      onBack: () => { if (view === shown) { view = null; redraw = null; } },
      render: (body) => drawer(body) });
    if (!shown) return;
    view = shown;
    // step 57, point 6: the drawer takes the focus on its first entry (the button « Mes mentions »
    // is hidden under it); « Retour » gives it back to « Mes mentions », when it fell to the body
    const first = shown.body.querySelector(".mm-pick");
    if (first) first.focus();
    const back = shown.element.querySelector("header .back");
    if (back) {
      back.addEventListener("click", () => {
        const now = document.activeElement;
        if (opener && !opener.disabled && (!now || now === document.body || !now.isConnected)) opener.focus();
      });
    }
  }

  // ---- the last style of « Texte », kept across launches ------------------------------------

  // Every case validated sends its style, whatever this page read or wrote before: another tab
  // may have changed or removed style_texte.json since (B18). The server alone, under the lock
  // of the file, spares the write when the file already holds that style.
  let stylePut = Promise.resolve();  // the PUT of the last case validated, awaited before a read
  let sessionOnly = false;            // that PUT failed: the style of this tab is not in the file
  function keepStyle() {
    const choice = window.EditorTexte && window.EditorTexte.choice;
    if (!choice) return;
    const now = { font: choice.font, size: Number(choice.size), color: String(choice.color).toLowerCase() };
    stylePut = (async () => {
      try {
        await api(PATH + "/style", { method: "PUT", json: now });
        sessionOnly = false;
      } catch (e) {
        sessionOnly = true;
        Editor.notify("warning", "Le style du texte n'a pas pu être gardé sur ce PC\u00a0: il vaut pour cette session.");
      }
    })();
  }

  // Step 57, point 4 (58 B07): a style forgotten in another tab (« Réinitialiser le style », or
  // « Oublier le style » of « Options ») is forgotten here too. Read again each time « Texte » is
  // armed: no style kept in the file brings Helvetica 12 black back. Only the forgetting is
  // followed: a style kept by another tab does not change this one (B18 of step 48, the style
  // kept is the one of the last case validated, in whichever tab).
  async function followForgotten() {
    await stylePut;
    if (sessionOnly || !window.EditorTexte) return;
    let kept;
    try { kept = (await api(PATH + "/style")).style; } catch (e) { return; }
    if (!kept) Object.assign(window.EditorTexte.choice, DEFAULT, { bold: false, italic: false, underline: false });
  }

  // « Réinitialiser le style »: Helvetica 12 black for the next cases, the kept style removed.
  async function resetStyle() {
    try {
      await api(PATH + "/style", { method: "DELETE" });
    } catch (e) {
      Editor.notify("error", "Le style gardé n'a pas pu être supprimé. Réessayez.");
      return;
    }
    Object.assign(window.EditorTexte.choice, DEFAULT, { bold: false, italic: false, underline: false });
    Editor.notify("success", "Style du texte réinitialisé\u00a0: les prochains textes seront en Helvetica 12, noir.");
    return true;
  }
  // step 58: « Oublier le style » of the view « Options » is this same gesture
  window.EditorMentions = { resetStyle };

  Editor.ready.then(async () => {
    const texte = window.EditorTexte;
    const textButton = document.getElementById("tool-text");
    if (!texte || !textButton) return;
    const open = button("Mes mentions", "btn sm mm-open", openDrawer);
    open.id = "mm-open";
    opener = open;
    open.title = "Vos textes courts à poser d'un clic\u00a0: date du jour, « Lu et approuvé »…";
    open.disabled = !Editor.state.doc;
    const reset = button("Réinitialiser le style", "btn sm mm-open", resetStyle);
    reset.id = "mm-reset-style";
    reset.title = "Les prochains textes reprennent Helvetica 12, noir";
    textButton.after(open, reset);
    Editor.on("change", (s) => { open.disabled = !s.doc; });
    document.addEventListener("texte:mention", () => { if (redraw) redraw(); });
    document.addEventListener("texte:style", keepStyle);
    new MutationObserver(() => {
      if (textButton.getAttribute("aria-pressed") === "true") followForgotten();
    }).observe(textButton, { attributes: true, attributeFilter: ["aria-pressed"] });
    try {
      const kept = (await api(PATH + "/style")).style;  // read once, for the first case only
      if (kept) Object.assign(texte.choice, kept);
    } catch (e) { /* « Texte » starts in its default style */ }
  });
})();
