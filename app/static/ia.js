/*
 * ia.js: step 99, the optional readers of tables: installed or not, in the window « Options ».
 *
 * Two modes, « Lecture rapide » and « Analyse poussée », each installed by its own button and
 * removed by another (app/routes/ia.py). Nothing is downloaded before a click on « Installer ».
 * The card « Lecture des scans par IA » is asked by options.js (Editor.ia.card) for its
 * heading « Sécurité et mises à jour »; the window « Relire le tableau » (ia_tableau.js) shows the
 * same line for a mode that is not there (Editor.ia.line).
 *
 * Editor.ia:
 *   status()       the last answer of GET /api/ia, null before the first one
 *   refresh()      asks it again
 *   watch(fn)      fn(status) at each answer, now and while an installation goes on; returns the stop
 *   call(path, json)  a call of /api/ia, by fetch: none of them changes the document
 *   MODES (`brief`: the sentence of the task « Corriger », ia_tableau.js), line(mode), card(card)
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  const POLL_MS = 500;

  const MODES = {
    rapide: { name: "Lecture rapide", about: "Pour les tableaux nets. Quelques secondes par tableau, 0,1\u00a0Go.",
      brief: "Pour un tableau net. Quelques secondes, 0,1\u00a0Go." },
    poussee: { name: "Analyse poussée", about: "Pour les scans difficiles. Environ 15 secondes par tableau, 1,4\u00a0Go.",
      brief: "Pour un scan difficile\u00a0: la plus fidèle. Environ 15 secondes, 1,4\u00a0Go." },
  };
  const LEAD = "Facultatif. Tout se passe sur ce PC\u00a0: aucun document n'est envoyé. Les fichiers viennent de la page GitHub de PurePDF.";
  // how the last installation ended (ia_pieces.status), then the refusals of the routes
  const FAILED = {
    network: "Le téléchargement s'est interrompu\u00a0: GitHub ne répond pas. Vérifiez la connexion, puis réessayez\u00a0: ce qui est déjà reçu est gardé.",
    disk: "Il n'y a pas assez de place sur le disque. Libérez-en, puis réessayez.",
    write: "Les fichiers n'ont pas pu être écrits sur ce PC. Réessayez.",
    busy: "Une autre fenêtre de PurePDF s'en occupe déjà. Attendez qu'elle finisse.",
    altere: "Des fichiers manquent ou sont abîmés. Installez-les de nouveau.",
    version: "Ces fichiers sont faits pour une autre version de PurePDF. Mettez PurePDF à jour, puis réessayez.",
  };
  const BAD_FILE = "Les fichiers reçus ne sont pas ceux de PurePDF\u00a0: ils sont refusés. Réessayez plus tard.";
  const READING = "PurePDF lit un tableau en ce moment. Attendez la fin de la lecture, ou arrêtez-la, puis réessayez.";
  const REFUSED = {
    ia_in_use: READING,
    ia_write_failed: "Les fichiers n'ont pas pu être changés sur ce PC. Réessayez.",
    ia_unavailable: "La lecture par IA n'est pas disponible sur ce PC.",
    ia_busy: READING,
  };

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const style = document.createElement("style");
  style.textContent = `
.ia-mode{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;min-height:46px;padding:9px 0}
.ia-mode + .ia-mode{border-top:1px solid var(--line)}
.ia-mode .e59-left{flex:1 1 min(230px,100%);min-width:0}
.ia-does{display:flex;align-items:center;gap:6px 10px;flex-wrap:wrap;min-width:0}
.ia-in{display:inline-flex;align-items:center;gap:5px;font-size:12.5px;color:var(--ok)}
.ia-in .ic{width:15px;height:15px}
.ia-progress{flex:1 1 100%;display:flex;align-items:center;gap:4px 10px;flex-wrap:wrap;min-width:0;font-size:12px;color:var(--muted)}
.ia-progress span{min-width:0}
.ia-progress progress{flex:1 1 90px;min-width:0;height:8px;accent-color:var(--accent)}
.ia-error{flex:1 1 100%;margin:0;font-size:12px;color:var(--danger)}
.ia-mode [hidden]{display:none}
.ia-lead{margin:0 0 4px;font-size:12px;color:var(--muted)}
`;
  document.head.appendChild(style);

  async function call(path, json) {
    const init = { method: json === undefined ? "GET" : "POST", headers: { "X-Editor-Token": token } };
    if (json !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(json);
    }
    let response = null, got = null;
    try {
      response = await fetch("/api/ia" + path, init);
      got = await response.json();
    } catch (e) {
      if (!response) response = { ok: false, status: 0 };
    }
    if (!response.ok || got === null) {
      const error = new Error("ia call refused (" + response.status + ")");
      error.code = got && typeof got.error === "string" ? got.error : "";
      throw error;
    }
    return got;
  }

  // ---- the state, followed while something moves ---------------------------------------------

  let status = null;
  let asking = null;
  let timer = null;
  const watchers = new Set();

  const moving = () => !!status && Object.values(status.modes).some((m) => m.phase === "installation" || m.phase === "ailleurs");

  function take(got) {
    status = got;
    for (const fn of [...watchers]) fn(status);
    clearTimeout(timer);
    timer = watchers.size && moving() ? setTimeout(refresh, POLL_MS) : null;
  }

  function refresh() {
    if (!asking) {
      asking = call("").then(take, (e) => {
        console.warn("the state of the readers is not known:", e && e.message);
        clearTimeout(timer);
        timer = watchers.size && moving() ? setTimeout(refresh, 4 * POLL_MS) : null;
      }).finally(() => { asking = null; });
    }
    return asking;
  }

  function watch(fn) {
    watchers.add(fn);
    if (status) fn(status);
    refresh();
    return () => { watchers.delete(fn); };
  }

  // ---- one mode: its sentence, its button -----------------------------------------------------

  const megabytes = (bytes) => Math.round(bytes / 1e6).toLocaleString("fr-FR");

  // The line of a mode; `show(state, others)` paints it. A button keeps the focus as long as it stays.
  function line(mode, id) {
    const about = MODES[mode];
    const box = el("div", "ia-mode");
    box.dataset.mode = mode;
    const left = el("div", "e59-left");
    const name = el("span", "e59-name", about.name);
    name.id = "ia-name-" + mode + "-" + Math.random().toString(36).slice(2, 8);
    left.append(name, el("span", "e59-hint", about.about));
    const does = el("div", "ia-does");
    const there = el("span", "ia-in");
    there.append(Editor.icon("ok"), document.createTextNode("Installée"));
    const button = el("button", "btn sm");
    button.type = "button";
    if (id) button.id = id;
    does.append(there, button);
    const going = el("div", "ia-progress");
    const bar = el("progress");
    bar.setAttribute("aria-labelledby", name.id);
    const said = el("span");
    going.append(bar, said);
    const failed = el("p", "ia-error");
    failed.setAttribute("role", "alert");
    box.append(left, does, going, failed);

    let does_ = "";       // the call of the button: "/installer", "/annuler-installation", "/desinstaller"
    let refused = "";     // the refusal of the last click
    let sent = false;

    function show(state, all) {
      const running = state.phase === "installation", elsewhere = state.phase === "ailleurs";
      const other = Object.values(all.modes).some((m) => m !== state && m.phase === "installation");
      there.hidden = !state.installed;
      does_ = running ? "/annuler-installation" : state.installed ? "/desinstaller" : "/installer";
      const label = running ? "Annuler" : state.installed ? "Désinstaller" : "Installer";
      if (button.textContent !== label) button.textContent = label;
      button.setAttribute("aria-label", (running ? "Annuler l'installation" : label) + " (" + about.name + ")");
      button.disabled = sent || elsewhere || (!running && other);
      going.hidden = !running && !elsewhere;
      bar.hidden = elsewhere;
      if (running) {
        const { done, total } = state.progress;
        if (total) { bar.max = total; bar.value = done; } else bar.removeAttribute("value");
        said.textContent = !total ? "Préparation du téléchargement…" : done >= total ? "Vérification des fichiers reçus…"
          : "Téléchargement\u00a0: " + megabytes(done) + "\u00a0Mo sur " + megabytes(total);
      } else if (elsewhere) said.textContent = "Une autre fenêtre de PurePDF l'installe ou la désinstalle.";
      const text = refused || (state.error ? FAILED[state.error] || BAD_FILE : "");
      if (failed.textContent !== text) failed.textContent = text;
      failed.hidden = !text;
    }

    button.addEventListener("click", async () => {
      const path = does_;
      if (path === "/desinstaller" && !window.confirm("Désinstaller « " + about.name + " »\u00a0? Ses fichiers sont supprimés de ce PC. " +
          "Il faudra les télécharger de nouveau pour s'en servir.")) return;
      sent = true;
      refused = "";
      button.disabled = true;
      let got = null;
      try {
        got = await call(path, { mode });
        if (path === "/desinstaller") Editor.notify("success", "« " + about.name + " » désinstallée.");
      } catch (e) {
        refused = REFUSED[e.code] || "Cette action n'a pas abouti. Réessayez.";
      }
      sent = false;
      if (got) take(got); else await refresh();
      if (status) show(status.modes[mode], status);
      if (box.isConnected && !button.disabled && (!document.activeElement || document.activeElement === document.body)) button.focus();
    });
    return { box, show };
  }

  // The card of « Options », hidden where the readers do not exist (outside Windows).
  function card(make) {
    const lead = el("p", "ia-lead", "Pour relire un tableau scanné, ou une page entière à rendre modifiable. " + LEAD);
    const lines = Object.keys(MODES).map((mode) => [mode, line(mode, "ia-card-" + mode)]);
    const box = make("Lecture des scans par IA", lead, ...lines.map(([, one]) => one.box));
    box.id = "ia-card";
    box.hidden = true;
    let shown = false;
    const stop = watch((now) => {
      if (shown && !box.isConnected) { stop(); return; }   // the window is closed
      shown = shown || box.isConnected;
      box.hidden = !now.available;
      for (const [mode, one] of lines) one.show(now.modes[mode], now);
    });
    return box;
  }

  // « Installer » closed with its window still says how it ended
  let before = null;
  watchers.add((now) => {
    const running = Object.keys(MODES).find((mode) => now.modes[mode].phase === "installation") || null;
    if (before && !running) {
      const state = now.modes[before];
      if (state.installed) Editor.notify("success", "« " + MODES[before].name + " » installée.");
      else if (state.error) Editor.notify("error", FAILED[state.error] || BAD_FILE);
    }
    before = running;
  });

  Editor.ia = { MODES, LEAD, status: () => status, refresh, watch, call, line, card };
})();
