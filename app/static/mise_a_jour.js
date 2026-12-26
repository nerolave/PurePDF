/*
 * mise_a_jour.js: the update of PurePDF from GitHub (step 77), seen in the page.
 *
 * The page never reads the network itself: it asks its server (app/routes/mise_a_jour.py), which
 * reads latest.json, checks it and downloads the installer in a thread of its own
 * (app/mise_a_jour.py). Every answer is the state {phase, release, progress, error, searching,
 * search, install, auto, shown}; phase is « rien », « disponible », « telechargement », « pret » or
 * « erreur ».
 *
 *   - The host page (not a tab of the window), a few seconds after its opening, asks the
 *     automatic reading (POST /auto): at most once a day, never with the option off, never on the
 *     way of the opening nor of the closing. Without network nothing is shown.
 *   - A newer version: a point on the button « À propos » of the rail (#btn-about) and, at the
 *     top of the view « À propos », the box #e77-box: « PurePDF X est disponible », « Vous avez la
 *     version Y. », the news, « Mettre à jour », « Plus tard », « Ignorer cette version ». No window
 *     ever opens by itself.
 *   - The download: a bar, « 71 Mo sur 115. Vous pouvez continuer à travailler. », « Annuler ».
 *     Then « Installer à la fermeture » or « Installer maintenant »; the latter goes through the
 *     usual closing (the question of a document not saved). A failed check says so and installs
 *     nothing.
 *   - « Rechercher une mise à jour » under the version in place (view « À propos »).
 *   - The box « Rechercher les mises à jour chaque jour », under the version in « À propos »,
 *     switches the automatic reading off or on (GET and PUT /api/mise-a-jour/option). The
 *     window « Options » shows the same setting (step 83, options.js).
 *   - After an update, the host page opens again the documents that were open (POST /rouvrir).
 *
 * The view calls this script by events (apropos.js: editor:about-top and editor:about-version):
 * its file holds no part of it. The calls go out by fetch,
 * never by Editor.api: none changes the document.
 */
(function () {
  "use strict";

  if (!window.Editor) return;
  const framed = window.top !== window;   // a tab of the window: the host reads and reopens
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  const BASE = "/api/mise-a-jour";
  const AUTO_DELAY_MS = 4000;     // after the opening, the automatic reading waits this long
  const POLL_MS = 600;            // while a reading or a download runs
  const LOCAL = /^http:\/\/127\.0\.0\.1:\d+$/;
  const ERRORS = {
    checksum: "Le fichier téléchargé ne correspond pas à celui publié : il n'est pas installé, et votre version reste utilisable.",
    size: "Le fichier téléchargé n'a pas la taille publiée : il n'est pas installé, et votre version reste utilisable.",
    signature: "La signature de la mise à jour n'est pas valide : elle n'est pas installée, et votre version reste utilisable.",
    version: "Cette version n'est pas plus récente que la vôtre : elle n'est pas installée.",
    address: "Le téléchargement venait d'une adresse non autorisée : il n'est pas installé, et votre version reste utilisable.",
    busy: "Une autre fenêtre de PurePDF télécharge déjà cette mise à jour.",
    network: "Le téléchargement s'est interrompu : GitHub ne répond plus. Votre version reste en place et utilisable.",
  };
  const ERROR_OTHER = "La mise à jour n'a pas abouti : votre version reste en place et utilisable.";

  const style = document.createElement("style");
  style.textContent = `
    #btn-about{position:relative}
    #btn-about.e77-dot::after{content:"";position:absolute;top:7px;right:14px;width:8px;height:8px;border-radius:50%;
      background:var(--accent);box-shadow:0 0 0 2px var(--chrome)}
    #e77-box{margin:4px 6px 10px;padding:12px 14px;border-radius:var(--r-lg);background:var(--accent-soft);
      box-shadow:inset 0 0 0 1.5px var(--accent);color:var(--text)}
    #e77-box[hidden]{display:none}
    #e77-box h3{margin:0 0 6px;font:600 15px var(--font-display);color:var(--text)}
    #e77-box p{margin:0 0 8px;font-size:13px;line-height:1.45}
    #e77-box ul{margin:0 0 10px;padding:0 0 0 18px;font-size:12.5px;line-height:1.45}
    #e77-box .e77-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:4px}
    #e77-box .e77-link{display:inline-block;margin-top:8px;padding:0;min-height:0;background:none;border:0;
      box-shadow:none;border-radius:0;color:var(--text);font-size:12.5px;text-decoration:underline;cursor:pointer}
    #e77-box .e77-link:hover:not(:disabled){background:none;color:var(--accent-ink)}
    #e77-box progress{display:block;width:100%;height:6px;margin:2px 0 8px;accent-color:var(--accent)}
    .about .e77-search{margin:2px 0 8px}
    .about .e77-said{color:var(--muted);font-size:12.5px}
    .about .e77-auto{display:flex;align-items:center;gap:6px;margin:0 0 8px;font-size:12.5px}
    .about .e77-auto input{margin:0;accent-color:var(--accent)}
  `;
  document.head.appendChild(style);

  let state = null;
  let box = null;          // #e77-box of the view « À propos » in place
  let said = null;         // the sentence of the search asked, under the version
  let searchAsked = false; // a search asked in this page: its result is said
  let timer = null;

  async function call(path, body, method) {
    const init = { method: method || (body === undefined ? "GET" : "POST"), headers: { "X-Editor-Token": token } };
    if (body !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(body);
    }
    const response = await fetch(BASE + path, init);
    let got = null;
    try { got = await response.json(); } catch (e) { got = null; }
    if (!response.ok) {
      const error = new Error("update call refused (" + response.status + ")");
      error.code = got && typeof got.error === "string" ? got.error : "";
      throw error;
    }
    return got;
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function button(text, cls, onClick, id) {
    const b = el("button", cls, text);
    b.type = "button";
    if (id) b.id = id;
    b.addEventListener("click", onClick);
    return b;
  }

  const mega = (bytes) => Math.round(bytes / 1e6);

  // ---- the state, read and shown -------------------------------------------------------------
  function take(got) {
    if (!got || typeof got.phase !== "string") return state;
    state = got;
    show();
    const running = got.searching || got.phase === "telechargement";
    clearTimeout(timer);
    timer = running ? setTimeout(refresh, POLL_MS) : null;
    return state;
  }

  function refresh() {
    return call("").then(take, () => state);
  }

  function act(path, body) {   // always a POST: every action changes the state
    return call(path, body === undefined ? {} : body).then(take, (e) => {
      if (e && e.code === "update_not_ready") Editor.notify("warning", ERROR_OTHER);
      return refresh();
    });
  }

  function show() {
    const about = document.getElementById("btn-about");
    const on = !!(state && state.shown);
    if (about) {
      about.classList.toggle("e77-dot", on);
      if (on) about.setAttribute("aria-description", "Une mise à jour de PurePDF est disponible");
      else about.removeAttribute("aria-description");
    }
    if (box) drawBox();
    if (versionLine) drawVersion();
    if (said) drawSaid();
    if (!framed && state && state.install) tellDocuments();
  }

  // What the box draws, apart from the progress: while it stays the same, the box is not rebuilt
  // (a button replaced between the press and the release loses the click, B08 of step 77, and a
  // live region rebuilt is read again), only the bar and the amount move.
  function boxKey(s) {
    if (!s || !s.shown || !s.release) return "";
    return JSON.stringify([s.phase, s.release.version, s.release.notes, s.current, s.install, s.error]);
  }

  function drawProgress(s) {
    const total = (s.progress && s.progress.total) || s.release.size;
    const done = Math.min((s.progress && s.progress.done) || 0, total);
    const bar = box.querySelector("#e77-progress");
    const amount = box.querySelector(".e77-amount");
    if (bar) { bar.max = total; bar.value = done; }
    const text = mega(done) + " Mo sur " + mega(total) + ". Vous pouvez continuer à travailler.";
    if (amount && amount.textContent !== text) amount.textContent = text;
  }

  function drawBox() {
    const s = state;
    const key = boxKey(s);
    if (key && key === box.dataset.key) {
      if (s.phase === "telechargement") drawProgress(s);
      return;
    }
    box.dataset.key = key;
    const keepFocus = box.contains(document.activeElement) ? document.activeElement.id : null;
    box.replaceChildren();
    if (!key) {
      box.hidden = true;
      const search = keepFocus !== null && document.getElementById("e77-search");
      if (search) search.focus();
      return;
    }
    box.hidden = false;
    const version = s.release.version;
    const title = el("h3", "", "");
    title.id = "e77-title";
    box.setAttribute("aria-labelledby", "e77-title");
    box.appendChild(title);
    const actions = el("div", "e77-actions");
    if (s.phase === "disponible") {
      title.textContent = "PurePDF " + version + " est disponible";
      box.appendChild(el("p", "", "Vous avez la version " + s.current + "."));
      if (s.release.notes && s.release.notes.length) {
        const ul = el("ul", "e77-notes");
        ul.setAttribute("aria-label", "Nouveautés de la version " + version);
        for (const note of s.release.notes) ul.appendChild(el("li", "", note));
        box.appendChild(ul);
      }
      actions.append(button("Mettre à jour", "btn primary", () => act("/telecharger"), "e77-update"),
                     button("Plus tard", "btn", () => act("/plus-tard"), "e77-later"));
      box.appendChild(actions);
      box.appendChild(button("Ignorer cette version", "e77-link", () => act("/ignorer"), "e77-ignore"));
    } else if (s.phase === "telechargement") {
      title.textContent = "Téléchargement de PurePDF " + version;
      const bar = el("progress");
      bar.id = "e77-progress";
      bar.setAttribute("aria-label", "Téléchargement de PurePDF " + version);
      box.appendChild(bar);
      box.appendChild(el("p", "e77-amount", ""));
      drawProgress(s);
      actions.append(button("Annuler", "btn", () => act("/annuler"), "e77-cancel"));
      box.appendChild(actions);
    } else if (s.phase === "pret") {
      title.textContent = "PurePDF " + version + " est prêt";
      if (s.install) {
        box.appendChild(el("p", "", "PurePDF " + version + " s'installera à la fermeture de PurePDF. " +
          "Vos documents ouverts seront rouverts ensuite."));
        actions.append(button("Installer maintenant", "btn primary", installNow, "e77-install-now"));
        box.appendChild(actions);
        box.appendChild(button("Ne pas installer", "e77-link", () => act("/installer", { quand: null }), "e77-no-install"));
      } else {
        box.appendChild(el("p", "", "L'installation prend quelques secondes. Vos documents ouverts seront rouverts ensuite."));
        actions.append(button("Installer à la fermeture", "btn primary", () => act("/installer", { quand: "fermeture" }), "e77-install-close"),
                       button("Installer maintenant", "btn", installNow, "e77-install-now"));
        box.appendChild(actions);
      }
    } else {
      title.textContent = "La mise à jour vers PurePDF " + version + " n'a pas abouti";
      const text = el("p", "e77-error", ERRORS[s.error] || ERROR_OTHER);
      text.setAttribute("role", "alert");
      box.appendChild(text);
      actions.append(button("Réessayer", "btn primary", () => act("/telecharger"), "e77-retry"),
                     button("Plus tard", "btn", () => act("/plus-tard"), "e77-later"));
      box.appendChild(actions);
    }
    // the focus that was in the box stays in it: on the same button, else on the first one
    if (keepFocus !== null) {
      const again = (keepFocus && box.querySelector("#" + CSS.escape(keepFocus))) || box.querySelector("button");
      if (again) again.focus();
    }
  }

  function drawSaid() {
    if (!searchAsked || !state) { said.textContent = ""; return; }
    if (state.searching) said.textContent = "Recherche en cours…";
    else if (state.search === "a_jour") said.textContent = "PurePDF est à jour : la version " + state.current + " est la dernière.";
    else if (state.search === "disponible" && state.release && state.shown) said.textContent = "PurePDF " + state.release.version + " est disponible : voir l'encadré en haut de cette vue.";
    // the box gone (« Plus tard », « Ignorer cette version »): the sentence points at nothing
    else if (state.search === "disponible" && state.release) said.textContent = "PurePDF " + state.release.version + " est disponible. Une nouvelle recherche la propose de nouveau.";
    else if (state.search === "echec") said.textContent = "La recherche n'a pas abouti : GitHub n'a pas répondu, ou sa réponse n'a pas été reconnue.";
    else said.textContent = "";
  }

  // ---- « Installer maintenant »: the usual closing of the window ----------------------------
  async function closeWindow() {
    if (Editor.tabs && typeof Editor.tabs.askClose === "function") await Editor.tabs.askClose();
    else if (typeof Editor.askClose === "function") await Editor.askClose(true);
  }

  async function installNow() {
    const got = await act("/installer", { quand: "maintenant" });
    if (!got || got.install !== "maintenant") return;
    if (framed) {
      // a tab cannot close the window: the host does it, once its own server says the same
      window.top.postMessage({ e77: "installer-maintenant" }, "*");
      return;
    }
    await tellDocuments();
    await closeWindow();
  }

  if (!framed) {
    window.addEventListener("message", (e) => {
      if (!e.data || e.data.e77 !== "installer-maintenant" || !LOCAL.test(e.origin)) return;
      const frames = [...document.querySelectorAll("iframe")].map((f) => f.contentWindow);
      if (!frames.includes(e.source)) return;
      refresh().then(async (s) => {
        if (s && s.install === "maintenant") {
          await tellDocuments();
          await closeWindow();
        }
      });
    });
  }

  // ---- the documents open, kept for after the installation (host page only) -----------------
  function openPaths() {
    if (Editor.tabs && typeof Editor.tabs.list === "function") {
      return Editor.tabs.list().filter((t) => t.open && t.path).map((t) => t.path);
    }
    const doc = Editor.state && Editor.state.doc;
    return doc && doc.path ? [doc.path] : [];
  }
  let toldPaths = null;
  function tellDocuments() {
    if (framed || !state || !state.install) return Promise.resolve();
    const paths = openPaths();
    const text = JSON.stringify(paths);
    if (text === toldPaths) return Promise.resolve();
    toldPaths = text;
    return call("/documents", { paths }).catch(() => { toldPaths = null; });
  }
  if (!framed) {
    window.addEventListener("editor-tabs-change", () => tellDocuments());
    if (typeof Editor.on === "function") Editor.on("change", () => tellDocuments());
  }

  // ---- the view « À propos » ------------------------------------------------------------------
  document.addEventListener("editor:about-top", (e) => {
    const body = e.detail;
    box = el("section", "");
    box.id = "e77-box";
    box.setAttribute("aria-live", "polite");
    box.hidden = true;
    body.appendChild(box);   // right after the logo, the only child yet (B16)
    if (state) drawBox();
    refresh();
  });

  // the switch of the automatic reading, under the button of the search
  const HINT = "Une fois par jour, PurePDF lit sur GitHub si une version plus récente existe. Aucune donnée " +
    "des documents n'est envoyée. Décochée, la recherche ne se fait plus qu'à la demande.";
  function autoLine() {
    const line = el("p", "e77-auto");
    const input = el("input");
    input.type = "checkbox";
    input.id = "e77-auto";
    input.checked = !state || state.auto !== false;
    const label = el("label", "", "Rechercher les mises à jour chaque jour");
    label.htmlFor = input.id;
    label.title = HINT;
    const hint = el("span", "sr-only", HINT);
    hint.id = "e77-auto-hint";
    input.setAttribute("aria-describedby", hint.id);
    line.append(input, " ", label, hint);
    call("/option").then((got) => { if (got && typeof got.auto === "boolean") input.checked = got.auto; }, () => {});
    input.addEventListener("change", async () => {
      const want = input.checked;
      try {
        const got = await call("/option", { auto: want }, "PUT");
        input.checked = got.auto;
        if (state) state.auto = got.auto;
      } catch (err) {
        input.checked = !want;
        Editor.notify("error", "Le réglage n'a pas pu être enregistré : le dossier des préférences ne peut pas être écrit.");
      }
    });
    return line;
  }

  // Under the version: the search and the switch in the Windows executable installed and in the Mac
  // kit; elsewhere (Python kit, a run from the repository) one sentence, and nothing that reads the network.
  const ABSENT = "La mise à jour automatique n'existe que dans la version installée sur Windows et dans la version pour Mac.";
  const PROTECTED = "La mise à jour automatique ne peut pas s'installer : le dossier de PurePDF est protégé en écriture.";
  let versionLine = null;
  function drawVersion() {
    if (!state) return;
    const drawn = state.available === false ? "absent" : "present";
    if (versionLine.dataset.drawn === drawn) return;
    versionLine.dataset.drawn = drawn;
    versionLine.replaceChildren();
    if (drawn === "absent") {
      said = null;
      const text = el("p", "e77-absent e77-said", state.reason === "dossier" ? PROTECTED : ABSENT);
      text.id = "e77-absent";
      versionLine.appendChild(text);
      return;
    }
    const line = el("p", "e77-search");
    const search = button("Rechercher une mise à jour", "btn sm", () => {
      searchAsked = true;
      said.textContent = "Recherche en cours…";
      act("/rechercher");
    }, "e77-search");
    search.id = "e77-search";
    said = el("span", "e77-said");
    said.id = "e77-search-said";
    said.setAttribute("role", "status");
    line.append(search, " ", said);
    versionLine.append(line, autoLine());
    drawSaid();
  }

  document.addEventListener("editor:about-version", (e) => {
    const section = e.detail;
    versionLine = el("div", "e77-version");
    section.appendChild(versionLine);
    said = null;
    searchAsked = false;
    drawVersion();
    refresh();
  });

  // ---- the opening ---------------------------------------------------------------------------------
  async function reopen() {
    let paths = [];
    try { paths = ((await call("/rouvrir", {})) || {}).paths || []; } catch (e) { paths = []; }
    if (!paths.length) return;
    try {
      if (Editor.tabs && typeof Editor.tabs.openPaths === "function") await Editor.tabs.openPaths(paths);
      else if (typeof Editor._openPath === "function") await Editor._openPath(paths[0]);
    } catch (e) { /* each opening says its own error */ }
  }

  const ready = Editor.ready && typeof Editor.ready.then === "function" ? Editor.ready : Promise.resolve();
  ready.then(() => {
    refresh();
    if (framed) return;
    reopen();
    setTimeout(() => { call("/auto", {}).then(take, () => {}); }, AUTO_DELAY_MS);
  });
  window.addEventListener("focus", () => { if (!timer) refresh(); });
})();
