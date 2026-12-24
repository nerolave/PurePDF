/*
 * recents.js, step 47: the home screen takes the work up again (the empty screen, #empty-state).
 *
 * Under the two buttons and the sentences of #empty-state, this script adds #rc-home:
 *   - « Rouvrir les onglets de la dernière session » (#rc-session), when the window closed last
 *     time with at least one file open: one click opens each in its tab, in order, and names
 *     those that are missing; nothing opens without the click;
 *   - the group « Épinglés » then the group « Récents »: one row per file opened or saved from a
 *     path (name, folder, date said in French), most recent first. A click or Entrée opens the file
 *     the way « Ouvrir un PDF » does (its tab when it is already open, the empty tab, else a new
 *     tab). « Épingler » keeps a row at the top, « Retirer » (or Suppr) takes it off the list,
 *     « Effacer la liste » empties it after one question (the pinned rows stay);
 *   - « Ne plus garder les fichiers récents », which stops the list and deletes it, and once
 *     stopped, a sentence that says so with « Garder les fichiers récents ».
 * A row whose file is gone says « introuvable », one on a share or a disk that does not answer
 * says « injoignable »; its click checks again (one second at most) and says why it cannot open.
 * Step 73: when the first list of a launch holds such rows, the host page reads it again every 5 s,
 * 30 s at most, and they say « connexion au réseau… » meanwhile; « Actualiser » checks every row.
 *
 * The store is kept by the server (app/routes/recents.py). The host page (not a tab of the
 * window) starts a session at its load (POST /start) and tells the paths open in its tabs at
 * every change of them; every page tells the file of its document once it has a path. A PDF given
 * without a path (a drop in a browser) is never remembered. No path is ever written to the console.
 */
(function () {
  "use strict";

  const empty = document.getElementById("empty-state");
  if (!empty || !window.Editor) return;
  const framed = window.top !== window;   // a tab of the window: the host keeps the session
  const CHECK_MS = 2000;                   // the longest a click waits for the check of its file

  const style = document.createElement("style");
  style.textContent = `
    #empty-state{justify-content:safe center;overflow-y:auto;
      padding-top:var(--rc-clear-top,24px);padding-bottom:var(--rc-clear-bottom,24px);
      scroll-padding-top:var(--rc-clear-top,24px);scroll-padding-bottom:var(--rc-clear-bottom,24px)}
    #rc-home{width:min(600px,100%);margin-top:18px;display:flex;flex-direction:column;gap:8px;min-height:0;color:var(--text)}
    #rc-home[hidden]{display:none}
    #rc-session{align-self:center}
    #rc-scroll{max-height:min(42vh,360px);overflow-y:auto;padding:2px;display:flex;flex-direction:column;gap:6px}
    .rc-head{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:6px 2px 0}
    .rc-head h3{margin:0}
    .rc-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:4px}
    .rc-row{display:flex;align-items:center;gap:6px;min-width:0}
    .rc-open{flex:1 1 0;min-width:0;height:auto;min-height:40px;padding:5px 12px;justify-content:flex-start;gap:10px;text-align:left}
    .rc-file{flex:1 1 0;min-width:0;display:flex;flex-direction:column;gap:1px}
    .rc-name{font-weight:600;overflow:hidden;text-overflow:ellipsis}
    .rc-folder{font-size:11.5px;color:var(--muted);overflow:hidden;text-overflow:ellipsis}
    .rc-date{flex:none;font-size:12px;color:var(--muted)}
    .rc-row.rc-gone .rc-open{color:var(--muted);box-shadow:inset 0 0 0 1px var(--line)}
    .rc-row.rc-gone .rc-name{font-weight:500}
    .rc-row.rc-gone .rc-date{color:var(--danger);font-weight:600}
    .rc-row.rc-wait .rc-date{color:var(--muted);font-weight:400}
    .rc-row .rc-side{flex:none}
    .rc-first{display:grid;grid-template-columns:minmax(0,1fr) auto auto;row-gap:6px;align-items:center;margin-top:6px}
    .rc-first .rc-head{display:contents}
    .rc-first h3{grid-area:1/1;justify-self:start;margin:0 2px}
    .rc-first #rc-refresh{grid-area:1/2}
    .rc-first #rc-clear{grid-area:1/3;margin-left:8px}
    .rc-first .rc-list{grid-area:2/1/3/-1;min-width:0}
    .rc-foot{display:flex;justify-content:center;gap:8px;align-items:center;flex-wrap:wrap}
    .rc-off{margin:0;color:var(--muted)}
    .rc-done{margin:0;text-align:center;font-weight:600}
    .rc-busy{margin:0;text-align:center;color:var(--muted)}
  `;
  document.head.appendChild(style);

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  const home = el("section");
  home.id = "rc-home";
  home.hidden = true;
  home.setAttribute("aria-label", "Reprendre le travail");
  empty.appendChild(home);

  let data = { kept: true, recents: [], previous: [] };
  let sessionUsed = false;   // the session offered was reopened in this launch: not offered twice

  // ---- dates said in French: « aujourd'hui », « hier », « 27/11 », « 27/11/2025 » -------------
  function dateText(iso, now) {
    const then = new Date(iso);
    if (Number.isNaN(then.getTime())) return "";
    const today = now ? new Date(now) : new Date();
    const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    const days = Math.round((day(today) - day(then)) / 86400000);
    if (days <= 0) return "aujourd'hui";
    if (days === 1) return "hier";
    const two = (n) => String(n).padStart(2, "0");
    const short = two(then.getDate()) + "/" + two(then.getMonth() + 1);
    return then.getFullYear() === today.getFullYear() ? short : short + "/" + then.getFullYear();
  }

  // ---- the server ---------------------------------------------------------------------------
  // Every call of the list goes out by send(), never by Editor.api (B05): no route of
  // /api/recents changes the document, and Editor.api takes any POST outside its KEEPS_DOC for a
  // change of it (the question of an input in progress, the guards of the modules, such as the
  // one of a conversion running, the wait of « Annuler » and « Rétablir »). send() carries the
  // token as Editor.api does, says nothing on the screen (each caller says what it needs) and
  // rejects on an error with its status only, never a path.
  // A call the network refuses (the engine of the page is stopped, B08) is told the way the rest
  // of the page tells it: one GET without effect by Editor.api, which shows the banner « arrêté »
  // of step 31 and its message; the error then carries the code "network", never a file state.
  const token = new URLSearchParams(location.hash.slice(1)).get("token") || "";
  let probing = null;   // one probe of the engine at a time
  function engineGone() {
    if (!probing) {
      probing = Editor.api("/api/modules").catch(() => {}).then(() => { probing = null; });
    }
    return probing;
  }
  async function send(route, json) {
    const init = { method: json === undefined ? "GET" : "POST", headers: { "X-Editor-Token": token } };
    if (json !== undefined) {
      init.headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(json);
    }
    let response;
    try {
      response = await fetch("/api/recents" + route, init);
    } catch (e) {
      engineGone();
      const error = new Error("recents call lost: the engine does not answer");
      error.code = "network";
      throw error;
    }
    let got = null;
    try { got = await response.json(); } catch (e) { got = null; }
    if (!response.ok) {
      const error = new Error("recents call refused (" + response.status + ")");
      error.code = got && typeof got.error === "string" ? got.error : "";
      throw error;
    }
    return got;
  }

  // the gestures of the home screen say why they did nothing when the list cannot be read (B06)
  const GESTURES = new Set(["/pin", "/remove", "/clear", "/keep"]);
  const UNREADABLE = "La liste des fichiers récents n'a pas pu être lue\u00a0: un autre programme la tient " +
    "peut-être ouverte. Réessayez dans un instant.";
  // « Ne plus garder » (or « Garder » again) while another program holds the file of the list (B10)
  const NOT_ERASED = "La liste des fichiers récents n'a pas pu être effacée\u00a0: un autre programme " +
    "(un antivirus, une sauvegarde) tient son fichier ouvert. Plus rien n'est noté, et la liste sera " +
    "effacée dès que ce programme le lâchera\u00a0; fermez-le, puis réessayez.";
  const LEFT_MS = 5000;   // while the list waits to be erased, the home screen asks again this often
  let leftTimer = 0;
  // A reading (or the start of a launch) refused for a passing cause, the lock another window does
  // not give back or a file another program holds (B11): the home screen says so and asks again.
  const PASSING = new Set(["recents_busy", "recents_unreadable"]);
  const UNAVAILABLE = "La liste des fichiers récents est momentanément indisponible\u00a0; elle sera relue dans un instant.";
  const BUSY_MS = 2000;
  let unavailable = false;

  // One call at a time, in the order asked: a reading sent while a change is on its way would
  // else come back with the list of before, and be shown last.
  // /open and /session answer without the list (no probe of the files): nothing is drawn again.
  // `lost` is told when the call is refused or never answered.
  let queue = Promise.resolve();
  let waitingRead = null;   // a reading asked and not started yet: a second demand joins it
  function call(route, json, lost) {
    const done = queue.then(async () => {
      if (route === "") waitingRead = null;
      try {
        const got = await send(route, json);
        // step 58: the view « Options » follows « Garder » and « Ne plus garder » of this screen
        if (route === "/keep") window.dispatchEvent(new Event("editor-recents-kept"));
        if (got && Array.isArray(got.recents)) {
          // a retry that brings nothing new draws nothing: no click lost, no focus placed again
          const same = retryTimer && !unavailable && JSON.stringify(got) === JSON.stringify(data);
          data = got;
          unavailable = false;
          followRetry();
          if (!same) render(route === "");
        }
      } catch (e) {
        /* the list stays as it was; no path goes to the console */
        if ((route === "" || route === "/start") && e && PASSING.has(e.code)) {
          unavailable = true;
          render();
        }
        if (GESTURES.has(route) && e && e.code === "recents_unreadable") Editor.notify("error", UNREADABLE);
        if (route === "/keep" && e && e.code === "recents_not_erased") {
          Editor.notify("error", NOT_ERASED);
          refresh();   // the list is no longer noted: the home screen says what stays
        }
        if (lost) lost(e);
      }
      return data;
    });
    queue = done;
    return done;
  }
  function refresh() {
    if (!waitingRead) waitingRead = call("");
    return waitingRead;
  }

  // ---- step 73: the rows whose share is not connected yet ------------------------------------
  // The first list received by the host page (the home screen of a launch; a tab of the window is
  // made to open a document) starts the retry when a row is « unreachable ». It ends for good after
  // RETRY_COUNT readings, with no such row left, or with a document open.
  const RETRY_MS = 5000;
  const RETRY_COUNT = 6;
  let retryDue = !framed;   // no list received yet
  let retryTimer = 0;
  const unreached = () => data.recents.some((e) => e.state === "unreachable");
  function stopRetry() {
    clearInterval(retryTimer);
    retryTimer = 0;
    retryDue = false;
  }
  function followRetry() {
    if (!unreached() || Editor.state.doc) stopRetry();
    if (!retryDue) return;
    retryDue = false;
    let left = RETRY_COUNT;
    retryTimer = setInterval(() => {
      left -= 1;
      if (!left) { stopRetry(); render(true); }   // « injoignable » at 30 s, whatever the last reading waits
      refresh();
    }, RETRY_MS);
  }

  // « Actualiser »: a share asleep answers in about 2.4 s and a reading waits 0.8 s, so one second
  // reading follows about 3 s after the click when a row is still unreachable. One check at a time.
  const AGAIN_MS = 2500;
  let checking = false;
  let againTimer = 0;
  function stopChecking() {
    clearTimeout(againTimer);
    checking = false;
  }
  function checkAll() {
    if (checking) return;
    checking = true;
    render(true);
    const done = () => { if (checking) { stopChecking(); render(true); } };
    refresh().then(() => {
      if (!checking) return;   // a document was opened meanwhile
      if (unreached()) againTimer = setTimeout(() => refresh().then(done), AGAIN_MS);
      else done();
    });
  }

  // the state of one file now: "ok", "missing" or "unreachable", never more than CHECK_MS;
  // "stopped" when the engine itself does not answer (already told by send(), B08)
  async function check(path) {
    const late = new Promise((resolve) => setTimeout(() => resolve({ state: "unreachable" }), CHECK_MS));
    try {
      const got = await Promise.race([send("/check", { path }), late]);
      return got && typeof got.state === "string" ? got.state : "unreachable";
    } catch (e) {
      return e && e.code === "network" ? "stopped" : "unreachable";
    }
  }

  // ---- opening, the way « Ouvrir un PDF » does ------------------------------------------------
  function openPath(path) {
    if (framed && typeof Editor.openLinkTab === "function" && /\.pdf$/i.test(path)) {
      Editor.openLinkTab(path, 0, null);   // the host chooses the tab (already open, empty, new)
      return Promise.resolve(true);
    }
    if (Editor.tabs && typeof Editor.tabs.openPath === "function") return Promise.resolve(Editor.tabs.openPath(path));
    return Promise.resolve(Editor._openPath(path));
  }

  function whyNot(name, state) {
    return state === "missing"
      ? "« " + name + " » est introuvable\u00a0: le fichier a été déplacé, renommé ou supprimé. Vous pouvez le retirer de la liste."
      : "« " + name + " » est injoignable\u00a0: son dossier (partage réseau ou disque) ne répond pas. " +
        "Vérifiez la connexion, puis réessayez.";
  }

  let busy = false;   // one opening from the list at a time
  async function openEntry(entry) {
    if (busy) return;
    busy = true;
    try {
      const state = await check(entry.path);
      if (state === "stopped") return;   // the banner of the stopped engine says it, nothing more
      if (state !== "ok") {
        Editor.notify("warning", whyNot(entry.name, state));
        refresh();
        return;
      }
      try { await openPath(entry.path); } catch (e) { /* the opening says its own error */ }
      if (!Editor.state.doc) refresh();   // the opening failed: the list says what the file is now
    } finally {
      busy = false;
    }
  }

  async function reopenSession() {
    sessionUsed = true;
    render(true);   // the button leaves now: a reading of the retry with the same list draws nothing
    await refresh();
    const previous = data.previous || [];
    const paths = previous.filter((s) => s.state === "ok").map((s) => s.path);
    const gone = previous.filter((s) => s.state !== "ok").map((s) => s.name);
    if (gone.length) {
      Editor.notify("warning", (gone.length === 1 ? "Un onglet de la dernière session n'est pas rouvert, son fichier est introuvable ou injoignable\u00a0: "
        : gone.length + " onglets de la dernière session ne sont pas rouverts, leurs fichiers sont introuvables ou injoignables\u00a0: ") +
        gone.join(", ") + ".");
    }
    if (!paths.length) return;
    try {
      if (framed) for (const p of paths) await openPath(p);
      else if (Editor.tabs && typeof Editor.tabs.openPaths === "function") await Editor.tabs.openPaths(paths);
      else {
        // a browser shows one document: the first one of the session
        if (paths.length > 1) Editor.notify("info", "Hors de la fenêtre de l'application, un seul document s'ouvre à la fois\u00a0: " +
          "le premier de la session est ouvert.");
        await Editor._openPath(paths[0]);
      }
    } catch (e) { /* each opening says its own error */ }
  }

  // ---- the list -------------------------------------------------------------------------------
  // what had the focus before the list is drawn again: {path, part} or the index of its row
  function focusNow() {
    const at = document.activeElement;
    if (!at || !home.contains(at)) return null;
    const row = at.closest(".rc-row");
    if (!row) return { id: at.id };
    const rows = [...home.querySelectorAll(".rc-row")];
    return { path: row.dataset.path, part: at.dataset.part || "open", index: rows.indexOf(row) };
  }

  // `still`: a reading that follows no gesture never scrolls the list to the focus (step 73)
  function focusBack(was, still) {
    if (!was || Editor.state.doc) return;
    let target = null;
    if (was.id) target = document.getElementById(was.id);
    else {
      const rows = [...home.querySelectorAll(".rc-row")];
      let row = rows.find((r) => r.dataset.path === was.path);
      let part = was.part;
      if (!row) { row = rows[Math.min(was.index, rows.length - 1)]; part = "open"; }
      target = row ? row.querySelector('[data-part="' + part + '"]') : null;
    }
    // The button that had the focus is gone. A redraw may follow no gesture at all (the reading
    // every LEFT_MS, the focus of the window), so the focus never falls on a button that changes
    // the setting of the list (« Garder », « Ne plus garder », « Effacer la liste », B16): an Enter
    // meant for the button that left would choose it. It goes to a row, else to the sentence that
    // says the state (focusable by tabindex -1, no action), else to the empty screen itself.
    if (!target || !home.contains(target)) target = home.querySelector(".rc-open, .rc-done, .rc-off") || quietTarget();
    if (target) target.focus({ preventScroll: !!still });
  }
  function quietTarget() {
    const said = empty.querySelector(":scope > p");
    if (said) said.tabIndex = -1;
    return said;
  }

  const SAID = { missing: "introuvable", unreachable: "injoignable" };

  function rowOf(entry) {
    const gone = entry.state !== "ok";
    const wait = entry.state === "unreachable" && (checking || !!retryTimer);
    const row = el("li", "rc-row" + (gone ? " rc-gone" : "") + (wait ? " rc-wait" : ""));
    row.dataset.path = entry.path;
    row.dataset.state = entry.state;
    const when = wait ? "connexion au réseau…" : gone ? SAID[entry.state] || "injoignable" : dateText(entry.opened);

    const open = el("button", "btn rc-open");
    open.type = "button";
    open.dataset.part = "open";
    const file = el("span", "rc-file");
    file.append(el("span", "rc-name", entry.name), el("span", "rc-folder", entry.folder));
    open.append(file, el("span", "rc-date", when));
    open.title = entry.path + (gone ? " (" + when + ")" : "");
    open.setAttribute("aria-label", gone ? entry.name + ", " + when + ", dossier " + entry.folder
      : "Ouvrir " + entry.name + ", dossier " + entry.folder + ", ouvert " + when);
    open.addEventListener("click", () => openEntry(entry));

    const pin = el("button", "btn sm rc-side rc-pin", entry.pinned ? "Épinglé" : "Épingler");
    pin.type = "button";
    pin.dataset.part = "pin";
    pin.setAttribute("aria-pressed", entry.pinned ? "true" : "false");
    pin.setAttribute("aria-label", "Épingler " + entry.name);
    pin.title = entry.pinned ? "Ne plus épingler\u00a0: le fichier retourne parmi les récents, à sa date d'ouverture"
      : "Épingler\u00a0: le fichier reste en haut de la liste";
    pin.addEventListener("click", () => togglePin(entry));

    const remove = el("button", "btn sm ghost rc-side rc-remove", "Retirer");
    remove.type = "button";
    remove.dataset.part = "remove";
    remove.setAttribute("aria-label", "Retirer " + entry.name + " de la liste");
    remove.title = "Retirer de la liste (Suppr). Le fichier lui-même n'est pas touché.";
    remove.addEventListener("click", () => call("/remove", { path: entry.path }));

    row.addEventListener("keydown", (e) => {
      if (e.key !== "Delete" || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      e.stopPropagation();
      call("/remove", { path: entry.path });
    });
    row.append(open, pin, remove);
    return row;
  }

  // « Épingler » / « Épinglé »: the server never drops the file it changes; when an unpinned file
  // makes the recents one too many, the oldest of the others leaves, and the page says which.
  const MAX_PINNED = 100;   // MAX_PINNED of app/routes/recents.py
  function togglePin(entry) {
    if (!entry.pinned && data.recents.filter((e) => e.pinned).length >= MAX_PINNED) {
      Editor.notify("warning", "Cent fichiers épinglés au plus\u00a0: ne plus épingler l'un d'eux avant d'en épingler un autre.");
      return;
    }
    const before = data.recents;
    call("/pin", { path: entry.path, pinned: !entry.pinned }).then((now) => {
      const still = new Set(now.recents.map((e) => e.path));
      const gone = before.filter((e) => !still.has(e.path)).map((e) => e.name);
      if (gone.length) {
        Editor.notify("info", "Vingt fichiers récents au plus\u00a0: « " + gone.join(" », « ") +
          " » sort de la liste.");
      }
    });
  }

  function group(box, id, title, entries, action) {
    if (!entries.length) return;
    const head = el("div", "rc-head");
    const h = el("h3", "cap", title);
    h.id = id;
    head.appendChild(h);
    if (action) head.appendChild(action);
    const list = el("ul", "rc-list");
    list.setAttribute("aria-labelledby", id);
    for (const entry of entries) list.appendChild(rowOf(entry));
    if (box.firstChild) { box.append(head, list); return; }
    // step 73: « Actualiser » is shown in the head of the first group, left of « Effacer la liste »;
    // the keyboard meets it after the rows of that group, the first row stays the stop after the head
    const first = el("div", "rc-first");
    first.append(head, list, button("rc-refresh", "Actualiser", "btn sm ghost", checkAll));
    box.appendChild(first);
  }

  function clearList() {
    const pinned = data.recents.some((e) => e.pinned);
    const asked = "Effacer la liste des fichiers récents\u00a0?" +
      (pinned ? " Les fichiers épinglés restent dans la liste." : "") +
      " Les fichiers eux-mêmes ne sont pas touchés.";
    if (!window.confirm(asked)) return;
    call("/clear", {});
  }

  const STOP_ASKED = "Ne plus garder les fichiers récents\u00a0? La liste, les fichiers épinglés et la dernière session " +
    "sont effacés, et rien n'est plus noté tant que vous ne choisissez pas « Garder les fichiers récents ». " +
    "Les fichiers eux-mêmes ne sont pas touchés.";
  function stopKeeping() {
    if (!window.confirm(STOP_ASKED)) return;
    // a refusal draws the home screen again only by the reading it asks (call()): the focus waits
    // for it, the redraw itself never places the focus on « Réessayer » (B16).
    // The focus goes to « Garder les fichiers récents » only when « Ne plus garder » was accepted:
    // after a refusal, the reading it asks may find the list erased meanwhile (the other program let
    // the file go), and an Enter meant as « réessayez » would then keep the list again (B18).
    let refused = false;
    call("/keep", { keep: false }, () => { refused = true; }).then(() => (refused ? refresh() : null)).then(() => {
      if (Editor.state.doc) return;
      if (!refused) {
        const back = document.getElementById("rc-keep") || document.getElementById("rc-erase");
        if (back) back.focus();
        return;
      }
      const erase = document.getElementById("rc-erase");
      if (erase) erase.focus();
      // « Ne plus garder » is gone: the quiet fallback of focusBack, never a button of the setting
      else focusBack({ id: "rc-forget" });
    });
  }

  function button(id, text, cls, onClick) {
    const b = el("button", cls, text);
    b.type = "button";
    b.id = id;
    b.addEventListener("click", onClick);
    return b;
  }

  function said(text) {
    const p = el("p", "rc-off", text);
    p.tabIndex = -1;   // the focus may rest here after a redraw: it does nothing with Entrée
    return p;
  }

  // « Réessayer d'effacer la liste »: one call at a time, a click or an Entrée meanwhile does
  // nothing (B17): each call waits up to ERASE_WAIT of the server under the lock
  let erasing = null;
  function eraseAgain() {
    if (!erasing) erasing = call("/keep", { keep: false }).finally(() => { erasing = null; });
    return erasing;
  }

  let wasLeft = false;   // the last drawing said the list waits to be erased
  // A drawing asked while the mouse is down on the list waits for the release: drawn between the
  // two, it took the button away and the click was lost (73/B02).
  let pressed = false;
  let waiting = null;   // {still}: the drawing that waits
  home.addEventListener("pointerdown", () => { pressed = true; });
  function released() {
    if (!pressed) return;
    pressed = false;
    setTimeout(() => {   // after the click
      if (!waiting || pressed) return;
      const { still } = waiting;
      waiting = null;
      render(still);
    }, 0);
  }
  for (const type of ["pointerup", "pointercancel"]) window.addEventListener(type, released, true);
  window.addEventListener("blur", released);   // the window left, not a field that loses the focus

  function render(still) {
    if (pressed) { waiting = { still }; return; }
    waiting = null;
    const was = focusNow();
    const scrolled = document.getElementById("rc-scroll");
    const top = scrolled ? scrolled.scrollTop : 0;
    home.textContent = "";
    clearTimeout(leftTimer);
    const erasedNow = wasLeft && !data.kept && !data.left;
    wasLeft = !data.kept && !!data.left;
    if (!data.kept && data.left) {
      // never « ne sont pas gardés » while a file of the list stays on the disk (B10); each
      // reading tries the deletion again, so the home screen asks again until it is done
      const foot = el("div", "rc-foot");
      foot.append(said("Les fichiers récents ne sont plus notés, mais la liste n'est pas encore " +
        "effacée\u00a0: un autre programme tient son fichier ouvert. Elle sera effacée dès qu'il le lâchera."),
        button("rc-erase", "Réessayer d'effacer la liste", "btn sm", eraseAgain));
      home.appendChild(foot);
      leftTimer = setTimeout(() => { if (!Editor.state.doc) refresh(); }, LEFT_MS);
    } else if (!data.kept) {
      const foot = el("div", "rc-foot");
      if (erasedNow) {
        // the other program let the file go and the reading erased it: the home screen says so
        const done = el("p", "rc-done", "La liste des fichiers récents est maintenant effacée.");
        done.tabIndex = -1;
        done.setAttribute("role", "status");
        home.appendChild(done);
      }
      foot.append(said("Les fichiers récents ne sont pas gardés."),
        button("rc-keep", "Garder les fichiers récents", "btn sm", () => call("/keep", { keep: true })));
      home.appendChild(foot);
    } else {
      // step 58: « Proposer de rouvrir la dernière session au lancement » unticked, never offered
      const offered = !(Editor.reglage && Editor.reglage("rouvrir_session") === false);
      const previous = framed || sessionUsed || !offered ? [] : data.previous || [];
      if (previous.length) {
        const again = button("rc-session", "Rouvrir les onglets de la dernière session", "btn", reopenSession);
        again.title = previous.map((s) => s.name).join("\n");
        home.appendChild(again);
      }
      const pinned = data.recents.filter((e) => e.pinned);
      const others = data.recents.filter((e) => !e.pinned);
      if (pinned.length || others.length) {
        const box = el("div");
        box.id = "rc-scroll";
        group(box, "rc-title-pinned", "Épinglés", pinned, null);
        group(box, "rc-title-recents", "Récents", others, button("rc-clear", "Effacer la liste", "btn sm ghost", clearList));
        home.appendChild(box);
        box.scrollTop = top;
      }
      if (home.firstChild) {
        const foot = el("div", "rc-foot");
        foot.appendChild(button("rc-forget", "Ne plus garder les fichiers récents", "btn sm ghost", stopKeeping));
        home.appendChild(foot);
      }
    }
    if (unavailable) {
      // the list shown (if any) stays; the home screen asks again by itself (B11)
      const note = el("p", "rc-busy", UNAVAILABLE);
      note.setAttribute("role", "status");
      home.prepend(note);
      clearTimeout(leftTimer);
      leftTimer = setTimeout(() => { if (!Editor.state.doc) refresh(); }, BUSY_MS);
    }
    home.hidden = !home.firstChild;
    clearFloats();
    focusBack(was, still);
  }

  // The floating pieces laid over the page area (the zoom bar at the bottom, the pill of a tool at
  // the top) never cover a command of the home screen: #empty-state keeps their height free at its
  // edges, so its content scrolls clear of them, and a focus that arrives there scrolls it in view.
  function clearFloats() {
    const box = empty.getBoundingClientRect();
    let top = 24;
    let bottom = 24;
    if (box.height > 0) {
      for (const piece of document.querySelectorAll(".float")) {
        if (piece.hidden || !piece.getClientRects().length) continue;
        const r = piece.getBoundingClientRect();
        if (r.right <= box.left || r.left >= box.right || r.bottom <= box.top || r.top >= box.bottom) continue;
        if (r.top + r.height / 2 > box.top + box.height / 2) bottom = Math.max(bottom, Math.ceil(box.bottom - r.top) + 8);
        else top = Math.max(top, Math.ceil(r.bottom - box.top) + 8);
      }
    }
    empty.style.setProperty("--rc-clear-top", top + "px");
    empty.style.setProperty("--rc-clear-bottom", bottom + "px");
  }
  window.addEventListener("resize", clearFloats);
  if (typeof ResizeObserver === "function") {
    const watch = new ResizeObserver(() => clearFloats());
    watch.observe(empty);
    for (const piece of document.querySelectorAll(".float")) watch.observe(piece);
  }
  if (typeof MutationObserver === "function") {
    // a pill shown or hidden (attribute hidden) changes the room kept free
    const seen = new MutationObserver(() => clearFloats());
    for (const piece of document.querySelectorAll(".float")) seen.observe(piece, { attributes: true, attributeFilter: ["hidden", "class", "style"] });
  }

  // ---- what is remembered -----------------------------------------------------------------------
  // the file of the document shown, once it has a path; again after a save (« ouverts ou enregistrés »)
  let told = null;
  let wasModified = false;
  let hadDoc = !!Editor.state.doc;
  function onChange() {
    const doc = Editor.state.doc;
    const path = doc && typeof doc.path === "string" ? doc.path : "";
    const modified = !!(doc && doc.modified);
    if (doc && (retryTimer || checking)) { stopRetry(); stopChecking(); render(); }   // drawn for the way back
    else if (doc) retryDue = false;
    if (!doc) told = null;
    else if (path && (path !== told || (wasModified && !modified))) {
      told = path;
      call("/open", { path });
    }
    wasModified = modified;
    if (hadDoc && !doc) refresh();   // back on the empty screen: the list as the store has it now
    hadDoc = !!doc;
    tellSession();
  }

  // the session (host page only): the paths open in the tabs now, told at each change of them
  function sessionPaths() {
    if (Editor.tabs && typeof Editor.tabs.list === "function") {
      return Editor.tabs.list().filter((t) => t.open && t.path).map((t) => t.path);
    }
    const doc = Editor.state.doc;
    return doc && doc.path ? [doc.path] : [];
  }
  // A call refused or lost never leaves a wrong session in the store: the session is told again
  // at the next change, and at the end of the page if the store still lacks it.
  const LOST = "lost";       // never the text of a list of paths: the next change tells again
  let sessionTold = null;   // null until the session of this launch is started
  let sessionStored = null; // the session the server has confirmed
  function tellSession() {
    if (framed || sessionTold === null) return;
    const paths = sessionPaths();
    const text = JSON.stringify(paths);
    if (text === sessionTold) return;
    sessionTold = text;
    call("/session", { paths }, () => { if (sessionTold === text) sessionTold = LOST; })
      .then(() => { if (sessionTold === text) sessionStored = text; });
  }
  window.addEventListener("pagehide", () => {
    if (framed || sessionTold === null) return;
    const paths = sessionPaths();
    if (JSON.stringify(paths) === sessionStored) return;
    try {
      fetch("/api/recents/session", { method: "POST", keepalive: true, body: JSON.stringify({ paths }),
        headers: { "X-Editor-Token": token, "Content-Type": "application/json" } }).catch(() => {});
    } catch (e) { /* the page leaves; nothing more can be done */ }
  });

  Editor.on("change", onChange);
  window.addEventListener("editor-tabs-change", tellSession);
  window.addEventListener("focus", () => { if (!Editor.state.doc) refresh(); });

  // step 58: « Garder les fichiers récents » of the view « Options », with the question of
  // « Ne plus garder »; resolves to true once the server took the choice
  function keep(want) {
    if (!want && !window.confirm(STOP_ASKED)) return Promise.resolve(false);
    let refused = false;
    return call("/keep", { keep: !!want }, () => { refused = true; }).then(() => !refused);
  }
  // focusNow and focusBack serve also a dialog over the home screen (the palette): what had the
  // focus is found again after the list is drawn anew under it
  Editor.recents = { refresh, dateText, sessionPaths, focusNow, focusBack, keep,
                     redraw: () => { if (data) render(); } };
  if (framed) refresh();
  else start();
  // a launch: the tabs the window left last time become the session offered. A start refused for
  // a passing cause (B11) is asked again before any session is told, never lost
  function start() {
    let held = false;
    call("/start", {}, (e) => { held = !!(e && PASSING.has(e.code)); }).then(() => {
      if (held) { setTimeout(start, BUSY_MS); return; }
      sessionTold = sessionStored = "[]";
      onChange();
    });
  }
})();
