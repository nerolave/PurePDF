/*
 * Step 34: several PDF in the window, one tab each (onglets.js).
 *
 * The window (app/window.py) shows one page, « the host », served by its first child. Every other
 * document lives in an iframe of the host, its page served by a child of its own (open_tab of the
 * window), so that each tab keeps all it had (page, zoom, scroll, tool, selection, cases of
 * « Texte », history) while another is shown: a tab only hides, never reloads. The host is the
 * first tab as long as it holds a document; once it is closed with other tabs left, it only keeps
 * the bar (« shell »). In a browser (no native API) this script does nothing.
 *
 *   Host: the bar at the top (#e34-bar, role tablist), the frames (#e34-frames), the routing of
 *   « Ouvrir », Ctrl+O, the drop, « Nouvelle page vierge », Ctrl+N and « Images vers PDF »: in
 *   the tab of the gesture when it is empty, else in a new tab; a PDF already open activates its
 *   tab. Ctrl+Tab, Ctrl+Maj+Tab, Ctrl+1 to Ctrl+8, Ctrl+9 (the last tab), Ctrl+W, a click of the
 *   middle button or the cross close a tab, after the question of « Fermer le document ».
 *   Editor.tabs: {openPath, openPaths, openLink, askClose, list, activate, close, title} (the window and
 *   the tests). openLink (step 38): the other PDF of a link, in its tab or a new one, then its page
 *   or its named destination (Editor.showLinkPage of liens.js in that tab); a path that does not
 *   end in .pdf is refused.
 *
 *   Frame (fragment e34host=<origin of the host>): a window.pywebview.api of its own whose calls
 *   go to the host by postMessage (the dialogs of Windows, « Fermer de force » of its own child
 *   only), and its state told to the host (name, path, « modifié », theme). Editor.openLinkTab
 *   (step 38) hands the other PDF of a link to the host, the gesture « openLink ».
 *
 * The host trusts a message only from the window of one of its iframes (event.source) at the
 * origin of its child; it never relays open_tab nor close_tab, and « Fermer de force » of a frame
 * always names the token of that frame, whatever the frame says.
 */
(function () {
  "use strict";

  const PROTOCOL = "e34";
  const LOCAL = /^http:\/\/127\.0\.0\.1:\d+$/;
  const params = new URLSearchParams(location.hash.slice(1));
  const BAR_H = 34;

  const isOpenKey = (e) => (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "o";
  const isNewKey = (e) => (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "n";
  const isCloseKey = (e) => (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "w";
  const OPEN_BUTTONS = "#btn-open, #btn-open-empty";
  const NEW_BUTTONS = "#btn-new, #btn-new-empty";
  const CONVERT_BUTTON = "#tool-images-to-pdf";
  const IMAGES = ".png,.jpg,.jpeg,image/png,image/jpeg";
  const LINKED_PDF = /\.pdf$/i;   // step 38: the only files a link may open in a tab
  const MAX_LINK = 4096;          // the longest path or name of a link relayed

  // the place a link asks for in the other PDF (step 38), checked on each side of the relay
  function linkPlace(page, name) {
    return { page: Number.isInteger(page) && page >= 0 && page < 1e7 ? page : 0,
             name: typeof name === "string" && name && name.length <= MAX_LINK ? name : null };
  }
  function showLink(link) {
    if (link && typeof Editor.showLinkPage === "function") Editor.showLinkPage(link.page, link.name);
  }

  // step 56: the accent and the backgrounds of both themes told by another tab, set on `node`
  // (step 64, 56 B05: an accent or a background only among those options.js knows, never an unknown one)
  const LOOK = /^[a-z][a-z-]{0,39}$/;
  const known = (key, value) => (key === "e58" ? LOOK.test(value)
    : typeof Editor.lookKnown === "function" && Editor.lookKnown(key, value));
  function lookFrom(m, node) {
    for (const key of ["accent", "fond", "fondClair", "e58"]) {   // e58: the mark of a setting changed (options.js)
      if (typeof m[key] === "string" && known(key, m[key]) && node.dataset[key] !== m[key]) node.dataset[key] = m[key];
    }
  }

  // the switch of tab asked by a key: "next", "prev", or the index (8: the last tab)
  function switchOf(e) {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return null;
    if (e.key === "Tab") return e.shiftKey ? "prev" : "next";
    if (!e.shiftKey && /^[1-9]$/.test(e.key)) return Number(e.key) - 1;
    return null;
  }

  function dialogOpen() {
    return !!document.querySelector("dialog[open]");
  }

  // Every call of a page that names a file (`path` of its JSON body: open, save, « Enregistrer
  // sous », « Sauvegarder dans un nouveau PDF », « Protection », the conversions) or that saves the
  // document in its own file is told while it runs, from its start to its reply or its failure,
  // whatever the route (B25, B28 to B31): `start(id, path)` then `end(id)`. Core.js and the
  // scripts of the tasks all call the engine through window.fetch.
  function watchFiles(start, end) {
    const realFetch = window.fetch.bind(window);
    let seq = 0;
    window.fetch = async (input, init) => {
      const target = fileOf(input, init);
      if (!target) return realFetch(input, init);
      const id = ++seq;
      start(id, target);
      try { return await realFetch(input, init); } finally { end(id); }
    };
  }
  function fileOf(input, init) {
    if (!init || String(init.method || "GET").toUpperCase() !== "POST") return "";
    const url = typeof input === "string" ? input : (input && input.url) || "";
    if (!url.startsWith("/api/")) return "";
    let body = null;
    try { body = typeof init.body === "string" ? JSON.parse(init.body) : null; } catch (e) { body = null; }
    const named = body && typeof body === "object" && typeof body.path === "string" ? body.path : "";
    if (named) return named;
    if (url.split("?")[0] === "/api/document/save") return (Editor.state.doc && Editor.state.doc.path) || "";
    return "";
  }

  function docState() {
    const doc = Editor.state.doc;
    return {
      open: !!doc,
      name: doc ? doc.name : "",
      path: doc ? (doc.path || "") : "",
      modified: !!(doc && doc.modified),
      revision: doc && doc.revision !== undefined ? doc.revision : null,
      theme: document.documentElement.dataset.theme || "",
      accent: document.documentElement.dataset.accent || "",   // step 56: the look of both themes
      fond: document.documentElement.dataset.fond || "",
      fondClair: document.documentElement.dataset.fondClair || "",
      e58: document.documentElement.dataset.e58 || "",   // step 58: a setting of « Options » changed
    };
  }

  // ===================================================================== frame ==========
  function frameMode(hostOrigin) {
    const pending = new Map();
    let seq = 0;
    let closing = null;  // the window asks this tab whether it may close: close_window says yes

    function post(message) {
      window.parent.postMessage(Object.assign({ [PROTOCOL]: true }, message), hostOrigin);
    }

    function call(name, args) {
      const id = ++seq;
      return new Promise((resolve, reject) => {
        pending.set(id, { resolve, reject });
        post({ type: "call", id, name, args });
      });
    }

    // the native API of the frame: the same names as the window's, relayed by the host
    const api = {
      pick_files: (accept, multiple) => call("pick_files", [accept, multiple]),
      pick_save_path: (suggested) => call("pick_save_path", [suggested]),
      restart_engine: (token) => call("restart_engine", [token]),
      close_window: () => {
        if (closing) { closing.ok = true; return Promise.resolve(true); }
        return call("close_tab_ok", []);
      },
      toggle_full_screen: (reason) => call("toggle_full_screen", [reason]),
    };
    window.pywebview = { api };
    window.dispatchEvent(new Event("pywebviewready"));

    // a load of this page: the host tells a document closed here from a new page without one
    // (« Fermer de force » brings a new page of a new child into the same frame)
    const load = Date.now().toString(36) + Math.random().toString(36).slice(2);
    // the gestures made in this tab: a tab used again after its answer to the closing of the window
    // is asked again (a case of « Texte » typed there changes neither the document nor « modifié »)
    let touched = 0;
    for (const kind of ["pointerdown", "keydown", "input"]) {
      document.addEventListener(kind, () => { touched += 1; tell(false); }, true);
    }
    let told = "";
    function tell(force) {
      const state = Object.assign(docState(), { load, touched });
      const text = JSON.stringify(state);
      if (!force && text === told) return;
      told = text;
      post(Object.assign({ type: "state" }, state));
    }
    Editor.on("change", () => tell(false));
    setInterval(() => tell(false), 500);
    new MutationObserver(() => tell(false)).observe(document.documentElement,
      { attributes: true, attributeFilter: ["data-theme", "data-accent", "data-fond", "data-fond-clair", "data-e58"] });

    // the files the calls of this tab name: the host counts them as taken while the calls run
    watchFiles((id, path) => post({ type: "writing", id, path }), (id) => post({ type: "written", id }));

    function gesture(kind, extra) {
      post(Object.assign({ type: "gesture", kind }, extra || {}));
    }

    // the other PDF of a link followed in this tab goes to the host, which knows the other tabs
    Editor.openLinkTab = (path, page, name) => {
      if (typeof path !== "string" || !path || path.length > MAX_LINK) return;
      gesture("openLink", Object.assign({ path }, linkPlace(page, name)));
    };

    // fix of 2026-12-07: WebView2 heads the sheets printed by a frame with the title of the host
    // (the name of the first tab); print.js lends the title of this tab to the host while it prints
    // (a string), then gives it back (null)
    Editor.printTitle = (title) => call("print_title", [title]);

    // the gestures that open, made in this tab, go to the host (which knows the other tabs)
    document.addEventListener("click", (e) => {
      const target = e.target.closest && e.target.closest(OPEN_BUTTONS + ", " + NEW_BUTTONS + ", " + CONVERT_BUTTON);
      if (!target || target.disabled) return;
      if (target.matches(CONVERT_BUTTON) && !Editor.state.doc) return;  // an empty tab converts in place
      e.preventDefault();
      e.stopImmediatePropagation();
      gesture(target.matches(OPEN_BUTTONS) ? "open" : target.matches(NEW_BUTTONS) ? "blank" : "convert");
    }, true);

    window.addEventListener("keydown", (e) => {
      if (e.defaultPrevented) return;
      const to = switchOf(e);
      if (to !== null) {
        e.preventDefault();
        e.stopImmediatePropagation();
        gesture("switch", { to });
        return;
      }
      if (dialogOpen()) return;
      const kind = isOpenKey(e) ? "open" : isNewKey(e) ? "blank" : isCloseKey(e) ? "close" : null;
      if (!kind) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      gesture(kind);
    }, true);

    // the element that had the focus when the tab was left, and the caret in it: a hidden frame
    // loses its focus, which the host gives back when the tab is shown again (B09)
    let lastFocus = null;
    let lastRange = null;
    document.addEventListener("focusin", (e) => { lastFocus = e.target; lastRange = null; });
    document.addEventListener("selectionchange", () => {
      const sel = document.getSelection();
      if (sel && sel.rangeCount && lastFocus && lastFocus.contains(sel.anchorNode)) lastRange = sel.getRangeAt(0).cloneRange();
    });

    // a file dragged over this tab: the host covers the frames, so that the drop reaches the
    // window, which gives the full path of the file (pywebview, on the host document only)
    document.addEventListener("dragenter", (e) => {
      if (e.dataTransfer && [...(e.dataTransfer.types || [])].includes("Files")) post({ type: "drag" });
    }, true);

    window.addEventListener("message", async (event) => {
      if (event.source !== window.parent || event.origin !== hostOrigin) return;
      const m = event.data;
      if (!m || m[PROTOCOL] !== true) return;
      if (m.type === "reply") {
        const waiting = pending.get(m.id);
        if (!waiting) return;
        pending.delete(m.id);
        if (m.ok) waiting.resolve(m.value); else waiting.reject(new Error(m.error || "refused"));
      } else if (m.type === "ask-close") {
        closing = { ok: false };
        try { await Editor.askClose(true); } catch (e) { console.error(e); }
        const ok = closing.ok;
        closing = null;
        post({ type: "ask-close-done", rid: m.rid, ok });
      } else if (m.type === "close-doc") {
        let open = !!Editor.state.doc;
        try { if (open) await Editor.closeDocument(); } catch (e) { console.error(e); }
        open = !!Editor.state.doc;
        tell(true);
        post({ type: "close-doc-done", rid: m.rid, open });
      } else if (m.type === "open" && typeof m.path === "string") {
        try { await Editor._openPath(m.path); } catch (e) { console.error(e); }
        tell(true);
        post({ type: "loaded" });
      } else if (m.type === "blank") {
        Editor.newBlank();
      } else if (m.type === "show-link") {
        showLink(linkPlace(m.page, m.name));
      } else if (m.type === "convert" && Array.isArray(m.paths)) {
        convertHere(m.paths);
      } else if (m.type === "notify" && typeof m.text === "string") {
        Editor.notify("warning", m.text);
      } else if (m.type === "theme" && (m.theme === "clair" || m.theme === "sombre")) {
        if (document.documentElement.dataset.theme !== m.theme) document.documentElement.dataset.theme = m.theme;
      } else if (m.type === "look") {
        lookFrom(m, document.documentElement);
      } else if (m.type === "focus") {
        // the field or case of « Texte » left with the tab gets the focus and its caret back (B09)
        if (lastFocus && lastFocus.isConnected && lastFocus !== document.body && lastFocus.getClientRects().length) {
          lastFocus.focus({ preventScroll: true });
          if (lastRange && lastFocus.isContentEditable) {
            const sel = document.getSelection();
            sel.removeAllRanges();
            sel.addRange(lastRange);
          }
          return;
        }
        const at = document.activeElement;
        if (!at || at === document.body) {
          const viewer = document.getElementById("viewer");
          if (viewer) { viewer.tabIndex = -1; viewer.focus({ preventScroll: true }); }
        }
      } else if (m.type === "key" && m.init) {
        const target = document.activeElement || document.body;
        target.dispatchEvent(new KeyboardEvent("keydown", Object.assign({ bubbles: true, cancelable: true }, m.init)));
      }
    });

    tell(true);
    // what the host asked this new tab to do once loaded (core.js opens `open` itself)
    Editor.ready.then(() => {
      if (params.get("e34blank")) Editor.newBlank();
      const convert = params.get("e34convert");
      if (convert) {
        try { convertHere(JSON.parse(convert)); } catch (e) { console.error(e); }
      }
      tell(true);
      post({ type: "loaded" });
    });
  }

  // « Images vers PDF » asked in a tab with a document: the conversion is made in this new tab
  async function convertHere(paths) {
    if (!paths.length || !paths.every((p) => typeof p === "string")) return;
    try {
      const info = await Editor.api("/api/convert/images-to-pdf",
        { json: { paths, discard: false, passwords: paths.map(() => null) } });
      Editor.state.page = 0;
      Editor.state.selection = [0];
      await Editor.refresh();
      Editor.notify("success", "Nouveau document de " + info.page_count +
        (info.page_count > 1 ? " pages" : " page") + " créé à partir des images (non enregistré).");
    } catch (e) { /* the message of the code is already shown */ }
  }

  // ===================================================================== host ===========
  function hostMode() {
    const native = window.pywebview.api;
    const root = document.documentElement;
    const tabs = [];
    let active = null;
    let keySeq = 0;
    let shell = false;  // the host closed its own document and its child: only the bar is left

    const host = { key: "t" + ++keySeq, kind: "host", token: params.get("token") || "",
                   open: false, name: "", path: "", modified: false, wasOpen: false };
    tabs.push(host);
    active = host;

    // ---- the look: a <style> of its own (app.css stays as it is) -----------------------
    const style = document.createElement("style");
    style.id = "e34-style";
    style.textContent = `
      html.e34-on body{box-sizing:border-box;padding-top:${BAR_H}px}
      #e34-bar{position:fixed;top:0;left:0;right:0;height:${BAR_H}px;display:none;align-items:stretch;
        gap:2px;padding:4px 6px 0;box-sizing:border-box;background:var(--rail);border-bottom:1px solid var(--line);
        overflow-x:auto;overflow-y:hidden;scrollbar-width:thin;z-index:60;font:13px/1.2 var(--font)}
      html.e34-on #e34-bar{display:flex}
      .e34-tab{flex:0 1 210px;min-width:96px;max-width:240px;display:flex;align-items:center;gap:6px;
        padding:0 6px 0 10px;border:1px solid transparent;border-bottom:0;border-radius:var(--r) var(--r) 0 0;
        color:var(--muted);background:transparent;cursor:default;user-select:none;position:relative}
      .e34-tab:hover{background:var(--chrome-3);color:var(--text)}
      .e34-tab[aria-selected=true]{background:var(--chrome);color:var(--text);border-color:var(--line);
        font-weight:600;box-shadow:inset 0 2px 0 var(--accent)}
      .e34-tab:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
      .e34-name{flex:1 1 auto;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
      .e34-dot{flex:none;width:8px;height:8px;border-radius:50%;background:var(--accent-ink)}
      .e34-dot[hidden]{display:none}
      .e34-x{flex:none;width:20px;height:20px;display:grid;place-items:center;border:0;border-radius:4px;
        padding:0;min-height:0;min-width:0;box-shadow:none;background:transparent;color:inherit;
        font:16px/1 var(--font);cursor:pointer}
      .e34-x:hover{background:var(--chrome-2);color:var(--danger)}
      #e34-frames{position:fixed;left:0;right:0;bottom:0;top:0;z-index:50;visibility:hidden;
        pointer-events:none;background:var(--bg)}
      html.e34-on #e34-frames{top:${BAR_H}px}
      #e34-frames.e34-show{visibility:visible;pointer-events:auto}
      #e34-frames iframe{position:absolute;inset:0;width:100%;height:100%;border:0;visibility:hidden;background:var(--bg)}
      #e34-frames.e34-show iframe.e34-active{visibility:visible}
      #e34-drop{position:fixed;inset:0;z-index:70;display:none}
      #e34-drop.e34-show{display:block}
      html.e34-shell #app-frame,html.e34-shell #toast-slot{visibility:hidden}
    `;
    document.head.appendChild(style);

    const bar = document.createElement("div");
    bar.id = "e34-bar";
    bar.setAttribute("role", "tablist");
    bar.setAttribute("aria-label", "Documents ouverts");
    const frames = document.createElement("div");
    frames.id = "e34-frames";
    const drop = document.createElement("div");
    drop.id = "e34-drop";
    document.body.append(bar, frames, drop);

    // ---- the bar ----------------------------------------------------------------------
    function shown() {
      return tabs.filter((t) => !(t === host && shell));
    }

    function label(t) {
      if (t.open) return t.name || "Sans titre";
      if (t.loading && t.name) return t.name;  // the file asked, while its engine reads it (B08)
      return "Sans document";
    }

    function render() {
      const list = shown();
      // the bar shows from the second tab: one document alone keeps the page of the mock-up
      const on = list.length > 1;
      root.classList.toggle("e34-on", on);
      root.classList.toggle("e34-shell", shell);
      bar.replaceChildren(...list.map((t, i) => {
        const el = document.createElement("div");
        el.className = "e34-tab";
        el.id = "e34-tab-" + t.key;
        el.setAttribute("role", "tab");
        el.dataset.key = t.key;
        el.setAttribute("aria-selected", String(t === active));
        el.tabIndex = t === active ? 0 : -1;
        el.title = t.open ? (t.path || t.name) + (t.modified ? " (modifié)" : "")
          : t.loading && t.name ? "Ouverture de " + (t.want || t.name) + " en cours" : "Aucun document ouvert";
        const name = document.createElement("span");
        name.className = "e34-name";
        name.textContent = label(t);
        const dot = document.createElement("span");
        dot.className = "e34-dot";
        dot.hidden = !t.modified;
        dot.setAttribute("aria-label", "modifié");
        dot.title = "Modifications non enregistrées";
        const x = document.createElement("button");
        x.type = "button";
        x.className = "e34-x";
        x.tabIndex = -1;
        x.textContent = "×";
        x.setAttribute("aria-label", "Fermer l'onglet " + label(t));
        x.title = "Fermer l'onglet (Ctrl+W)";
        el.setAttribute("aria-label", label(t) + (t.modified ? ", modifié" : "") +
          (!t.open && t.loading && t.name ? ", ouverture en cours" : "") + ", onglet " + (i + 1) + " sur " + list.length);
        el.append(name, dot, x);
        return el;
      }));
      const current = bar.querySelector("[aria-selected=true]");
      if (current) current.scrollIntoView({ block: "nearest", inline: "nearest" });
      // step 47: recents.js keeps the session of the window from the tabs as they are now
      window.dispatchEvent(new Event("editor-tabs-change"));
    }

    bar.addEventListener("mousedown", (e) => {
      if (e.button === 1) e.preventDefault();  // no autoscroll of the middle button
    });
    bar.addEventListener("click", (e) => {
      const el = e.target.closest(".e34-tab");
      if (!el) return;
      const t = tabs.find((x) => x.key === el.dataset.key);
      if (!t) return;
      if (e.target.closest(".e34-x")) closeTab(t);
      else activate(t);
    });
    bar.addEventListener("auxclick", (e) => {
      if (e.button !== 1) return;
      const el = e.target.closest(".e34-tab");
      const t = el && tabs.find((x) => x.key === el.dataset.key);
      if (t) { e.preventDefault(); closeTab(t); }
    });
    bar.addEventListener("keydown", (e) => {
      const el = e.target.closest(".e34-tab");
      if (!el || e.ctrlKey || e.altKey || e.metaKey) return;
      const list = shown();
      const i = list.findIndex((t) => t.key === el.dataset.key);
      let to = null;
      if (e.key === "ArrowRight") to = (i + 1) % list.length;
      else if (e.key === "ArrowLeft") to = (i - 1 + list.length) % list.length;
      else if (e.key === "Home") to = 0;
      else if (e.key === "End") to = list.length - 1;
      else if (e.key === "Delete") { e.preventDefault(); closeTab(list[i]); return; }
      if (to === null) return;
      e.preventDefault();
      activate(list[to], { keepFocus: true });
      const next = document.getElementById("e34-tab-" + list[to].key);
      if (next) next.focus();
    });

    // ---- the tabs -----------------------------------------------------------------------
    const appFrame = document.getElementById("app-frame");
    function activate(t, opts = {}) {
      if (!t || !tabs.includes(t)) return;
      active = t;
      for (const x of tabs) if (x.frame) x.frame.classList.toggle("e34-active", x === t);
      frames.classList.toggle("e34-show", t.kind === "frame");
      // the page of the host, hidden under a frame, takes no focus: Tab goes from the frame to the
      // bar, never to a button nobody sees (B10)
      if (appFrame) appFrame.inert = t.kind === "frame" || shell;
      render();
      if (opts.keepFocus) return;
      if (t.kind === "frame") {
        if (!t.frame) return;  // its child is still starting: newTab shows it once it is there
        t.frame.focus();
        send(t, { type: "focus" });
      } else {
        const at = document.activeElement;
        if (at && bar.contains(at)) at.blur();
      }
    }

    function step(to) {
      const list = shown();
      if (list.length < 2 && typeof to !== "number") return;
      const i = list.indexOf(active);
      let next;
      if (to === "next") next = list[(i + 1) % list.length];
      else if (to === "prev") next = list[(i - 1 + list.length) % list.length];
      else next = to >= 8 ? list[list.length - 1] : list[to];
      if (next) activate(next);
    }

    function send(t, message) {
      if (t.kind !== "frame" || !t.frame || !t.frame.contentWindow) return;
      t.frame.contentWindow.postMessage(Object.assign({ [PROTOCOL]: true }, message), t.origin);
    }

    function parse(address) {
      const m = /^(http:\/\/127\.0\.0\.1:\d+)\/#token=([A-Za-z0-9_-]+)/.exec(String(address || ""));
      return m ? { origin: m[1], token: m[2] } : null;
    }

    function samePath(a, b) {
      const norm = (p) => String(p || "").replace(/\//g, "\\").toLowerCase();
      return !!a && !!b && norm(a) === norm(b);
    }

    // The file a path names, asked to the window at each comparison (`real_path`: the identity of
    // the file on its volume): the same file by any path (links, junctions, the case of the letters,
    // the share of the PC, a hard link) is one file (B21, B22). Never kept: a save replaces the
    // file, and its identity with it.
    function realOf(p) {
      if (!p) return Promise.resolve("");
      return Promise.resolve(native.real_path ? native.real_path(p) : null)
        .then((r) => (typeof r === "string" && r ? r : String(p).toLowerCase()), () => String(p).toLowerCase());
    }

    // The claims of a tab on files: the file it holds, the file it is opening, the file a save of
    // it is writing (B24, B25). No other tab opens or writes a file that one claims.
    function claims(x) {
      const list = [];
      const open = x === host ? !!Editor.state.doc : x.open;
      if (open && x.path) list.push(x.path);
      if (x.loading && x.want) list.push(x.want);
      if (x.writes) list.push(...x.writes.values());
      return list;
    }

    // The tab, other than `self`, that claims the file of `path`.
    async function holderOf(path, self) {
      const real = await realOf(path);
      for (const x of shown()) {
        if (x === self) continue;
        for (const claimed of claims(x)) {
          if (samePath(claimed, path) || (await realOf(claimed)) === real) return x;
        }
      }
      return null;
    }

    function baseName(p) {
      return String(p).split(/[\\/]/).pop();
    }

    // the iframe of a tab: its page may write and read the clipboard (« Copier » of « Sélectionner »,
    // step 33), which a page of another origin may not do without it
    function makeFrame() {
      const frame = document.createElement("iframe");
      frame.title = "Document";
      frame.allow = "clipboard-read; clipboard-write";
      return frame;
    }

    // A new tab is in the bar at once, with the file it opens (`want`): a second demand of the
    // same file while its child starts finds it (B02). Its frame comes with the child.
    let opening = 0;
    async function newTab(extra, name, want, link) {
      opening += 1;
      const before = active;
      const t = { key: "t" + ++keySeq, kind: "frame", token: "", origin: "", open: false,
                  name: name || "", want: want || "", path: "", modified: false, wasOpen: false,
                  loading: true, link: link || null };
      tabs.splice(tabs.indexOf(active) + 1, 0, t);
      activate(t);
      try {
        const address = await native.open_tab();
        const where = parse(address);
        if (!where) throw new Error("no address");
        if (!tabs.includes(t)) { Promise.resolve(native.close_tab(where.token)).catch(() => {}); return null; }
        Object.assign(t, { token: where.token, origin: where.origin });
        const frame = makeFrame();
        frame.src = address + "&e34host=" + encodeURIComponent(location.origin) + extra;
        t.frame = frame;
        frame.classList.toggle("e34-active", t === active);
        frames.appendChild(frame);
        if (t === active) activate(t);
        return t;
      } catch (e) {
        tabs.splice(tabs.indexOf(t), 1);
        activate(tabs.includes(before) ? before : shown()[0]);
        Editor.notify("error", "Un nouvel onglet n'a pas pu être ouvert. Fermez des onglets, ou fermez PurePDF puis relancez-le.");
        return null;
      } finally {
        opening -= 1;
      }
    }

    function isEmpty(t) {
      return !!t && tabs.includes(t) && !t.open && !t.loading && !t.closing && !(t === host && shell) &&
        (t.kind === "host" || !!t.frame);
    }

    // the tab of the gesture when it is empty, else the tab shown, else any empty tab (an opening
    // that failed leaves one, used again by the next, B07)
    function emptyTab(from) {
      return [from, active, ...shown()].find(isEmpty) || null;
    }

    // a PDF from any gesture of a tab (« Ouvrir », a drop, the Explorer): its tab if it is open
    // already, else the tab of the gesture when it has no document, else a new tab
    // One opening at a time: the real file of a path is asked to the window first, and the next
    // demand must see the tab of this one (B02, B21).
    // The choice of the tab of each opening, one at a time: the next demand sees the tab of this
    // one (B02, B21). Only the choice waits in turn, never the reading of the file by an engine,
    // which may not answer (B23): `decide` hands back what is left to wait for, in an object.
    let openings = Promise.resolve();
    function openPath(path, from = active, link = null) {
      const decided = openings.then(() => decide(path, from, link));
      openings = decided.catch(() => {});
      return decided.then((left) => left && left.wait);
    }

    // step 38: the other PDF of a link, then the place it names (`link`: {page, name}), shown by
    // the tab once its document is open; only a path that ends in .pdf (the engine already refuses
    // any other file, the host refuses it again whatever a frame sends)
    function openLink(path, page, name, from = active) {
      if (typeof path !== "string" || !path || path.length > MAX_LINK || !LINKED_PDF.test(path)) {
        return Promise.resolve(false);
      }
      return openPath(path, from, linkPlace(page, name)).then(() => true);
    }

    // the place of a link in a tab: now if its document is open, else once it is (see "state"),
    // and only if that document is the file of the link (B09: an opening that fails leaves the tab
    // empty, and the next document of that tab is another file)
    function showLinkIn(t, link) {
      if (!link) return;
      if (t.kind === "host") { if (Editor.state.doc) showLink(link); return; }
      if (t.open && !t.loading) send(t, Object.assign({ type: "show-link" }, link));
      else t.link = link;
    }

    async function decide(path, from, place) {
      if (typeof path !== "string" || !path) return null;
      const link = place ? Object.assign({ path }, place) : null;  // the place, and the file it is in
      const already = await holderOf(path, null);
      if (already) { activate(already); showLinkIn(already, link); return null; }
      const empty = emptyTab(from);
      if (empty) {
        activate(empty);
        empty.loading = true;
        empty.name = baseName(path);
        empty.want = path;
        render();
        if (empty.kind === "host") {
          const wait = Promise.resolve(Editor._openPath(path))
            .then((opened) => { if (opened) showLinkIn(empty, link); })
            .finally(() => { empty.loading = false; empty.want = ""; tellHost(); });
          return { wait };
        }
        empty.link = link || null;
        send(empty, { type: "open", path });
        return null;
      }
      // newTab puts the tab in the bar before it asks for its child
      return { wait: newTab("&open=" + encodeURIComponent(path), baseName(path), path, link) };
    }

    function openPaths(paths, from = active) {
      return Promise.all((paths || []).map((p) => openPath(p, from)));
    }

    async function pickAndOpen(from) {
      let picked;
      try { picked = await native.pick_files(".pdf,application/pdf", false); } catch (e) { picked = null; }
      if (typeof picked === "string" && picked) await openPath(picked, from);
    }

    async function blank(from) {
      const empty = emptyTab(from);
      if (empty) {
        activate(empty);
        if (empty.kind === "host") Editor.newBlank(); else send(empty, { type: "blank" });
        return;
      }
      await newTab("&e34blank=1", "Sans titre.pdf");
    }

    async function convert(from) {
      let picked;
      try { picked = await native.pick_files(IMAGES, true); } catch (e) { picked = null; }
      if (!Array.isArray(picked) || !picked.length) return;
      const empty = emptyTab(from);
      if (empty) {
        activate(empty);
        if (empty.kind === "host") convertHere(picked); else send(empty, { type: "convert", paths: picked });
        return;
      }
      await newTab("&e34convert=" + encodeURIComponent(JSON.stringify(picked)), "Images");
    }

    // close a tab: the question of « Fermer le document » first (refused, the tab stays); the
    // last tab stays, empty, on the screen of the launch; another one ends with its child
    async function closeTab(t) {
      // not while the window asks its questions (B01), nor a tab whose child is still starting
      if (!t || !tabs.includes(t) || t.closing || askingClose) return false;
      if (t.kind === "frame" && !t.frame) return false;
      const before = active;
      t.closing = true;
      try {
        // a question, if any, is asked in the tab it is about; then the tab where one worked (B06)
        activate(t);
        let open;
        if (t.kind === "host") {
          if (Editor.state.doc) await Editor.closeDocument();
          open = !!Editor.state.doc;
          tellHost();
        } else {
          open = await ask(t, { type: "close-doc" }, "close-doc-done").then((m) => m.open, () => true);
        }
        if (open) return false;
        removeTab(t, before);
        return true;
      } finally {
        t.closing = false;
      }
    }

    function removeTab(t, back) {
      const list = shown();
      if (list.length <= 1) { render(); return; }  // the last tab stays, empty
      const i = list.indexOf(t);
      const next = back && back !== t && list.includes(back) ? back : list[i + 1] || list[i - 1];
      if (t === host) {
        shell = true;
      } else {
        tabs.splice(tabs.indexOf(t), 1);
        if (t.frame) t.frame.remove();
      }
      settle(t, { open: false, ok: true });
      if (t.token) Promise.resolve(native.close_tab(t.token)).catch(() => {});
      activate(next);
    }

    // a question to a frame, answered by a message of type `reply` that names the same request:
    // two questions to one tab (the closing of the window, the cross of the tab) never mix (B01)
    const waiting = new Map();  // request id -> {t, type, resolve}
    let rid = 0;
    function ask(t, message, reply) {
      return new Promise((resolve) => {
        if (!tabs.includes(t) || !t.frame) { resolve({ open: false, ok: true }); return; }
        const id = ++rid;
        waiting.set(id, { t, type: reply, resolve });
        send(t, Object.assign({ rid: id }, message));
      });
    }

    // the questions of a tab whose page is gone (closed, or a new page after « Fermer de force »):
    // its document is no longer there to ask about
    function settle(t, answer) {
      for (const [id, w] of [...waiting]) {
        if (w.t === t) { waiting.delete(id); w.resolve(answer); }
      }
    }

    // ---- the closing of the window: each tab with a document asks its own question -------
    // The bar stays usable under a question: the tabs to ask are counted again after each answer,
    // so that a tab closed meanwhile is not waited for (B16), a tab changed after its answer is
    // asked again, and a tab opened meanwhile is asked too (B17).
    let askingClose = false;
    function stamp(t) {
      const doc = t === host ? Editor.state.doc : null;
      const revision = t === host ? (doc ? doc.revision : null) : t.revision;
      const modified = t === host ? !!(doc && doc.modified) : t.modified;
      return [t.load || "", revision, modified, t.touched || 0].join(":");
    }
    async function askClose() {
      if (askingClose) return;
      askingClose = true;
      const answered = new Map();  // tab -> its stamp when it said the window may close
      try {
        for (;;) {
          const left = shown().filter((x) => (x === host ? !!Editor.state.doc : x.open) && answered.get(x) !== stamp(x));
          const t = left.includes(active) ? active : left[0];
          if (!t) break;
          activate(t);
          let ok;
          if (t.kind === "host") {
            const real = native.close_window;
            let said = false;
            native.close_window = () => { said = true; return Promise.resolve(true); };
            try { await Editor.askClose(true); } finally { native.close_window = real; }
            ok = said;
          } else {
            ok = await ask(t, { type: "ask-close" }, "ask-close-done").then((m) => m.ok, () => false);
          }
          if (!ok) return;
          answered.set(t, stamp(t));
        }
        await native.close_window();
      } finally {
        askingClose = false;
      }
    }

    // ---- no writing onto the file of another open tab (B18): two tabs would hold one file, and
    // the older copy would overwrite the newer without a question
    const TAKEN = "Ce fichier est ouvert dans un autre onglet (ou il s'y ouvre, ou s'y enregistre)\u00a0: fermez cet " +
      "onglet, ou attendez la fin de son enregistrement, avant d'enregistrer par-dessus.";
    function takenBy(path, self) {
      return holderOf(path, self);
    }
    // the calls of the host page itself, as those of a frame
    host.writes = new Map();
    watchFiles((id, path) => host.writes.set(id, path), (id) => host.writes.delete(id));
    // The dialog of Windows stays reachable as e34_pick_save_path (the tests answer it there);
    // `saving` names the frame whose « Enregistrer sous » the host relays: the relay judges the
    // path for that tab, never for the host (B19: a frame saved onto its own file was refused).
    native.e34_pick_save_path = native.pick_save_path;
    let saving = null;
    native.pick_save_path = async (suggested) => {
      const path = await native.e34_pick_save_path(suggested);
      if (saving) return path;
      if (typeof path === "string" && (await takenBy(path, host))) { Editor.notify("warning", TAKEN); return null; }
      return path;
    };

    // ---- « Fermer de force » of the host while other tabs are open: the new child of the
    // first tab is shown in a frame, and the host keeps the bar (a reload would drop them all)
    const realRestart = native.restart_engine;
    native.restart_engine = async (token) => {
      if (shown().length < 2) return realRestart(token);
      const address = await realRestart(host.token);
      const where = parse(address);
      if (!where) return address;
      const t = { key: "t" + ++keySeq, kind: "frame", token: where.token, origin: where.origin,
                  open: false, name: "", path: "", modified: false, wasOpen: false };
      const frame = makeFrame();
      frame.src = address + "&e34host=" + encodeURIComponent(location.origin);
      t.frame = frame;
      frames.appendChild(frame);
      tabs.splice(tabs.indexOf(host), 0, t);
      shell = true;
      activate(t);
      return new Promise(() => {});  // the host page never goes to the address: the frame does
    };

    // ---- the title lent to a frame that prints (fix of 2026-12-07) ----------------------------
    // WebView2 heads the sheets printed by a frame with the title of this page: a frame lends the
    // name of its document while it prints, and gives it back (null); a title of the host that
    // changes meanwhile (its own document) is kept.
    let lent = null;
    function printTitle(title) {
      if (typeof title === "string" && title && title.length <= MAX_LINK) {
        if (!lent) lent = { before: document.title };
        lent.shown = title;
        document.title = title;
        return true;
      }
      if (title === null && lent) {
        if (document.title === lent.shown) document.title = lent.before;
        lent = null;
        return true;
      }
      return false;
    }

    // ---- the messages of the frames ------------------------------------------------------
    window.addEventListener("message", async (event) => {
      const t = tabs.find((x) => x.kind === "frame" && x.frame && x.frame.contentWindow === event.source);
      const m = event.data;
      if (!t || event.origin !== t.origin || !m || m[PROTOCOL] !== true) return;
      if (m.type === "state") {
        const fresh = m.load !== t.load;
        if (fresh && t.load) settle(t, { open: false, ok: true });
        if (fresh) t.writes = new Map();  // the calls of the page before are gone with its engine
        t.load = m.load;
        const was = t.open && !fresh;
        Object.assign(t, { open: !!m.open, name: String(m.name || ""), path: String(m.path || ""),
                           modified: !!m.modified, revision: Number.isFinite(m.revision) ? m.revision : null,
                           touched: Number.isFinite(m.touched) ? m.touched : 0 });
        if (t.open) { t.loading = false; t.want = ""; }
        if (m.theme && m.theme !== root.dataset.theme && (m.theme === "clair" || m.theme === "sombre")) {
          root.dataset.theme = m.theme;
        }
        lookFrom(m, root);
        render();
        if (was && !t.open && !t.closing) removeTab(t);  // its document closed by Ctrl+W or its button
        if (t.open && t.link) {  // step 38: the place of the link that opened this tab, in its file only
          const link = t.link;
          t.link = null;
          const path = t.path;
          if (path && (samePath(path, link.path) || (await realOf(path)) === (await realOf(link.path)))) {
            send(t, { type: "show-link", page: link.page, name: link.name });
          }
        }
      } else if (m.type === "call") {
        const reply = (ok, value, error) => send(t, { type: "reply", id: m.id, ok, value, error });
        try {
          const args = Array.isArray(m.args) ? m.args : [];
          if (m.name === "pick_files") reply(true, await native.pick_files(String(args[0] || ""), !!args[1]));
          else if (m.name === "pick_save_path") {
            let path;
            saving = t;
            try { path = await native.pick_save_path(String(args[0] || "")); } finally { saving = null; }
            if (typeof path === "string" && (await takenBy(path, t))) {
              send(t, { type: "notify", text: TAKEN });
              reply(true, null);
            } else reply(true, path);
          }
          else if (m.name === "restart_engine") {
            const before = t.origin;
            const address = await realRestart(t.token);
            const where = parse(address);
            if (where) { t.token = where.token; t.origin = where.origin; }
            // the frame goes to the new address, which keeps it a frame of this host; the reply
            // reaches the page that asked, still at the origin of the child replaced
            const value = address + "&e34host=" + encodeURIComponent(location.origin);
            t.frame.contentWindow.postMessage({ [PROTOCOL]: true, type: "reply", id: m.id, ok: true, value }, before);
          } else if (m.name === "close_tab_ok") reply(true, true);
          else if (m.name === "print_title") reply(true, printTitle(args[0]));
          else if (m.name === "toggle_full_screen" && native.toggle_full_screen) {
            reply(true, await native.toggle_full_screen(args[0] === "presentation" ? "presentation" : null));
          }
          else reply(false, null, "not allowed");
        } catch (e) {
          reply(false, null, String(e && e.message || e));
        }
      } else if (m.type === "gesture") {
        if (m.kind === "open") pickAndOpen(t);
        else if (m.kind === "blank") blank(t);
        else if (m.kind === "convert") convert(t);
        else if (m.kind === "close") closeTab(t);
        else if (m.kind === "switch") step(m.to);
        else if (m.kind === "openLink") openLink(m.path, m.page, m.name, t);
      } else if (m.type === "writing" && typeof m.path === "string" && m.path && Number.isInteger(m.id)) {
        if (!t.writes) t.writes = new Map();
        if (t.writes.size < 64) t.writes.set(m.id, m.path);
      } else if (m.type === "written" && t.writes) {
        t.writes.delete(m.id);
      } else if (m.type === "drag") {
        drop.classList.add("e34-show");
      } else if (m.type === "loaded") {
        t.loading = false;
        t.want = "";
        if (!t.open) t.link = null;  // the opening asked failed: its place is forgotten (B09)
        render();
      } else {
        const w = waiting.get(m.rid);
        if (w && w.t === t && w.type === m.type) { waiting.delete(m.rid); w.resolve(m); }
      }
    });

    // the overlay of a drop: the drop reaches the host document (the window takes its path)
    const hideDrop = () => drop.classList.remove("e34-show");
    drop.addEventListener("dragover", (e) => e.preventDefault());
    drop.addEventListener("dragleave", (e) => { if (!e.relatedTarget) hideDrop(); });
    document.addEventListener("drop", hideDrop, true);
    document.addEventListener("dragend", hideDrop, true);
    drop.addEventListener("click", hideDrop);

    // ---- the host as a tab: its state, its gestures ------------------------------------------
    function tellHost() {
      const s = docState();
      const was = host.open;
      Object.assign(host, { open: s.open, name: s.name, path: s.path, modified: s.modified });
      if (host.open) host.loading = false;
      for (const t of tabs) if (t.kind === "frame" && s.theme) send(t, { type: "theme", theme: s.theme });
      render();
      if (was && !host.open && !host.closing && !shell) removeTab(host);
    }
    Editor.on("change", tellHost);
    // the gestures made in the page of the host (not on the bar): see `touched` of a frame (B20)
    for (const kind of ["pointerdown", "keydown", "input"]) {
      document.addEventListener(kind, (e) => {
        if (appFrame && appFrame.contains(e.target)) host.touched = (host.touched || 0) + 1;
      }, true);
    }
    setInterval(() => {
      const s = docState();
      if (s.open !== host.open || s.name !== host.name || s.path !== host.path || s.modified !== host.modified) tellHost();
    }, 500);
    new MutationObserver(() => {
      const theme = root.dataset.theme;
      for (const t of tabs) if (t.kind === "frame" && theme) send(t, { type: "theme", theme });
    }).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    new MutationObserver(() => {
      const look = { type: "look", accent: root.dataset.accent || "", fond: root.dataset.fond || "",
                     fondClair: root.dataset.fondClair || "", e58: root.dataset.e58 || "" };
      for (const t of tabs) if (t.kind === "frame" && look.accent && look.fond && look.fondClair) send(t, look);
    }).observe(root, { attributes: true, attributeFilter: ["data-accent", "data-fond", "data-fond-clair", "data-e58"] });

    document.addEventListener("click", (e) => {
      const target = e.target.closest && e.target.closest(OPEN_BUTTONS + ", " + NEW_BUTTONS + ", " + CONVERT_BUTTON);
      if (!target || target.disabled || bar.contains(target)) return;
      if (target.matches(CONVERT_BUTTON) && !Editor.state.doc) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (target.matches(OPEN_BUTTONS)) pickAndOpen(host);
      else if (target.matches(NEW_BUTTONS)) blank(host);
      else convert(host);
    }, true);

    window.addEventListener("keydown", (e) => {
      if (e.defaultPrevented) return;
      const to = switchOf(e);
      if (to !== null) {
        e.preventDefault();
        e.stopImmediatePropagation();
        step(to);
        return;
      }
      // a frame is shown and the focus is on the bar: its keys go to the frame; a question of the
      // host itself (the password of a PDF it opens) keeps its keys (B26)
      if (active.kind === "frame" && !dialogOpen()) {
        if (bar.contains(e.target) && !(e.ctrlKey || e.metaKey || e.altKey)) return;  // the keys of the tablist
        e.preventDefault();
        e.stopImmediatePropagation();
        if (isOpenKey(e)) pickAndOpen(active);
        else if (isNewKey(e)) blank(active);
        else if (isCloseKey(e)) closeTab(active);
        else {
          send(active, { type: "key", init: { key: e.key, code: e.code, ctrlKey: e.ctrlKey, shiftKey: e.shiftKey,
                                              altKey: e.altKey, metaKey: e.metaKey } });
          active.frame.focus();
        }
        return;
      }
      if (dialogOpen()) return;
      const kind = isOpenKey(e) ? "open" : isNewKey(e) ? "blank" : isCloseKey(e) ? "close" : null;
      if (!kind) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (kind === "open") pickAndOpen(host);
      else if (kind === "blank") blank(host);
      else closeTab(host);
    }, true);

    Editor.tabs = {
      openPath: (path) => openPath(path, active),
      openPaths: (paths) => openPaths(paths, active),
      openLink: (path, page, name) => openLink(path, page, name, active),
      askClose,
      activate: (i) => { const t = shown()[i]; if (t) activate(t); },
      close: (i) => closeTab(shown()[i]),
      list: () => shown().map((t) => ({ kind: t.kind, name: t.name, path: t.path, open: t.open,
                                        modified: t.modified, active: t === active,
                                        port: t.origin ? Number(t.origin.split(":").pop()) : null })),
      opening: () => opening > 0,
      // step 47: the document of the tab shown, read by the window for its title (TITLE_SCRIPT
      // of app/window.py); the host tells what it holds, never a text a frame chose
      title: () => {
        if (active === host) {
          const doc = Editor.state.doc;
          return doc ? { name: String(doc.name || ""), modified: !!doc.modified } : {};
        }
        return active.open ? { name: active.name, modified: !!active.modified } : {};
      },
    };
    tellHost();
  }

  // ===================================================================== start ==========
  const hostOrigin = params.get("e34host");
  if (window.top !== window) {
    if (hostOrigin && LOCAL.test(hostOrigin)) frameMode(hostOrigin);
    return;
  }
  const start = () => {
    if (Editor.tabs || !(window.pywebview && window.pywebview.api && window.pywebview.api.open_tab)) return;
    hostMode();
  };
  if (window.pywebview && window.pywebview.api) start();
  else window.addEventListener("pywebviewready", start, { once: true });
})();
