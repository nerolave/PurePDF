/*
 * Step 54 (assembler.js): the two entries of the menu of Windows on PDF files.
 *
 * « Assembler avec PurePDF »: the files chosen in the Explorer become one new document, « Sans
 * titre.pdf », never saved (POST /api/assembler, app/engine/assembler.py); the files left out (not a
 * PDF, unreadable, protected by a password) are named in a message. The new document goes to a tab
 * of its own: the host page uses its own place when it holds no document and is the only tab, else it
 * asks for a new tab as « Nouvelle page vierge » does (a click of #btn-new, routed by onglets.js),
 * then hands the paths to the page of that tab (a message of the protocol "e54", from the host
 * only). In a browser (no tabs) the page itself takes the document, unless it holds changes not saved.
 *
 * « Rendre cherchable avec PurePDF »: the PDF opens as by « Ouvrir » (its tab if it is open
 * already), then the page of its tab clicks « Reconnaissance Textuelle du document (OCR) » (ocr.js), with its message of
 * progress; a PDF that has its text already is said so by ocr.js, and nothing is read again.
 *
 * The window (app/window.py) calls Editor.e54.assemble(paths) and Editor.e54.searchable(path) on
 * the host page; a first launch passes them in the fragment (e54assemble=<JSON list>,
 * e54cherchable=<path>), read once here and taken out of the address.
 */
(function () {
  "use strict";

  const PROTOCOL = "e54";
  const LOCAL = /^http:\/\/127\.0\.0\.1:\d+$/;
  const WAIT_MS = 30000;          // a tab asked for its blank page, at most
  const OPEN_WAIT_MS = 600000;    // a PDF to make searchable: its password may be asked first
  const OCR_READY_MS = 8000;      // the button of the OCR waits for the languages it reads
  const REASONS = {
    protected: "protégé par un mot de passe",
    not_pdf: "n'est pas un PDF",
    missing: "introuvable",
    unreadable: "illisible",
  };

  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  async function until(test, ms) {
    const end = Date.now() + ms;
    for (;;) {
      let value = null;
      try { value = await test(); } catch (e) { value = null; }
      if (value) return value;
      if (Date.now() > end) return null;
      await sleep(100);
    }
  }

  function validPaths(paths) {
    return Array.isArray(paths) && paths.length > 0 && paths.every((p) => typeof p === "string" && p);
  }

  function leftOut(skipped) {
    return (skipped || []).map((s) => "« " + s.name + " » (" + (REASONS[s.reason] || REASONS.unreadable) + ")");
  }

  function pageCount(n) {
    return n + (n > 1 ? " pages" : " page");
  }

  // ---- in the page that takes the document --------------------------------------------------
  async function assembleHere(paths) {
    if (!validPaths(paths)) return false;
    const doc = Editor.state.doc;
    if (doc && doc.modified) {
      Editor.notify("warning", "Le document ouvert a des modifications non enregistrées\u00a0: enregistrez-le ou fermez-le, " +
        "puis choisissez de nouveau « Assembler avec PurePDF ».");
      return false;
    }
    let info;
    try {
      info = await Editor.api("/api/assembler", { json: { paths, revision: doc ? doc.revision : null }, quiet: true });
    } catch (e) {
      if (e.code === "assemble_nothing") {
        Editor.notify("error", "Aucun fichier n'a pu être assemblé\u00a0: " + leftOut(e.data.skipped).join(", ") + ".");
      } else {
        Editor.notify("error", Editor.messageFor(e));
      }
      return false;
    }
    Editor.state.page = 0;
    Editor.state.selection = [0];
    await Editor.refresh();
    const files = info.assembled.length;
    Editor.notify("success", "Nouveau document de " + pageCount(info.page_count) + " assemblé à partir de " + files +
      (files > 1 ? " fichiers" : " fichier") + " (non enregistré).");
    // step 57 (54/B05): a file with restrictions (owner password) enters, its restrictions not kept
    const kept = (info.restricted || []).map((name) => "« " + name + " »");
    if (kept.length) {
      Editor.notify("warning", (kept.length > 1 ? "Les restrictions de ces fichiers (impression, copie…) ne sont pas reprises" :
        "Les restrictions de ce fichier (impression, copie…) ne sont pas reprises") +
        " dans le nouveau document\u00a0: " + kept.join(", ") + ".");
    }
    const out = leftOut(info.skipped);
    if (out.length) {
      Editor.notify("warning", (out.length > 1 ? "Ces fichiers n'ont pas été assemblés\u00a0: " : "Ce fichier n'a pas été assemblé\u00a0: ") +
        out.join(", ") + ".");
    }
    return true;
  }

  async function searchableHere() {
    const button = document.getElementById("tool-ocr-recognise");
    if (!button || !Editor.state.doc) return false;
    // step 57 (54/B01): what ocr.js says of its own state, never the tooltip of the button
    const ocr = window.EditorOcr || {};
    const reading = () => !!(ocr.reading && ocr.reading());
    // the languages of the OCR are read when the page loads: the button is enabled once they are
    const ready = await until(() => !button.disabled || reading(), OCR_READY_MS);
    if (reading()) {
      Editor.notify("info", "Une reconnaissance du texte est déjà en cours sur ce document\u00a0: attendez qu'elle se termine.");
      return false;
    }
    if (!ready) {
      Editor.notify("error", (ocr.unavailable && ocr.unavailable()) || "La reconnaissance du texte n'est pas disponible.");
      return false;
    }
    button.click();
    return true;
  }

  // ---- in the page of a tab: what the host asks, from the host only ------------------------------
  const params = new URLSearchParams(location.hash.slice(1));
  const hostOrigin = params.get("e34host");
  if (window.top !== window) {
    if (!hostOrigin || !LOCAL.test(hostOrigin)) return;
    window.addEventListener("message", (event) => {
      if (event.source !== window.parent || event.origin !== hostOrigin) return;
      const m = event.data;
      if (!m || m[PROTOCOL] !== true) return;
      Promise.resolve(Editor.ready).then(() => {
        if (m.type === "assemble" && validPaths(m.paths)) assembleHere(m.paths);
        else if (m.type === "searchable") searchableHere();
      });
    });
    return;
  }

  // ---- in the host page ---------------------------------------------------------------------------
  // the origin of the engine of a tab: the scheme of this page, the local address, its port (no literal
  // address with a scheme in a static file, kept test of step 09)
  function originOf(port) {
    return location.protocol + "//127.0.0.1:" + port;
  }

  function frameOf(port) {
    const prefix = originOf(port) + "/";
    return [...document.querySelectorAll("#e34-frames iframe")].find((f) => String(f.src).startsWith(prefix)) || null;
  }

  function post(port, message) {
    const frame = frameOf(port);
    if (!frame || !frame.contentWindow) return false;
    frame.contentWindow.postMessage(Object.assign({ [PROTOCOL]: true }, message), originOf(port));
    return true;
  }

  // the tabs of the window, once onglets.js has started (it waits for the API of the window)
  async function tabsReady() {
    if (Editor.tabs) return true;
    if (!(window.pywebview && window.pywebview.api)) {
      await until(() => window.pywebview && window.pywebview.api, 1500);
    }
    if (!(window.pywebview && window.pywebview.api && window.pywebview.api.open_tab)) return false;
    return !!(await until(() => Editor.tabs, 3000));
  }

  async function assemble(paths) {
    if (!validPaths(paths)) return false;
    await Editor.ready;
    if (!(await tabsReady())) return assembleHere(paths);
    const before = Editor.tabs.list();
    if (before.length === 1 && before[0].kind === "host" && !Editor.state.doc) return assembleHere(paths);
    const ports = new Map(before.filter((t) => t.port).map((t) => [t.port, t.open]));
    const button = document.getElementById("btn-new");
    if (!button) return false;
    // step 57 (54/B02): the files are read before any blank page is asked for; when none can be
    // assembled, this page says it and nothing opens (a failed check leaves the tab to say it)
    let check = null;
    try {
      check = await Editor.api("/api/assembler/verifier", { json: { paths }, quiet: true });
    } catch (e) {
      check = null;
    }
    if (check && Array.isArray(check.assembled) && !check.assembled.length) {
      Editor.notify("error", "Aucun fichier n'a pu être assemblé\u00a0: " + leftOut(check.skipped).join(", ") + ".");
      return false;
    }
    button.click();   // onglets.js: an empty tab, else a new one, gets the blank page
    const now = Editor.tabs.list().find((t) => t.active);
    if (now && now.kind === "host") {
      // the host had no document (its own was closed): the blank page comes here
      if (!(await until(() => Editor.state.doc, WAIT_MS))) return false;
      return assembleHere(paths);
    }
    // the tab of the blank page: an empty tab of before, or the new one once its engine answers
    const reused = now && now.port && ports.has(now.port) && !ports.get(now.port) ? now.port : null;
    const port = reused || (await until(() => {
      const fresh = Editor.tabs.list().find((t) => t.port && !ports.has(t.port));
      return fresh ? fresh.port : null;
    }, WAIT_MS));
    if (!port) return false;
    const opened = await until(() => Editor.tabs.list().find((t) => t.port === port && t.open), WAIT_MS);
    if (!opened) return false;
    return post(port, { type: "assemble", paths });
  }

  function samePath(a, b) {
    const norm = (p) => String(p || "").replace(/\//g, "\\").toLowerCase();
    return !!a && !!b && norm(a) === norm(b);
  }

  async function searchable(path) {
    if (typeof path !== "string" || !path) return false;
    await Editor.ready;
    if (!(await tabsReady())) {
      const doc = Editor.state.doc;
      if (!(doc && samePath(doc.path, path)) && !(await Editor._openPath(path))) return false;
      return searchableHere();
    }
    const real = window.pywebview.api.real_path;
    const target = real ? await Promise.resolve(real(path)).catch(() => null) : null;
    const holds = async (t) => {
      if (!t.open || !t.path) return false;
      if (samePath(t.path, path)) return true;
      if (!target || !real) return false;
      return (await Promise.resolve(real(t.path)).catch(() => null)) === target;
    };
    Editor.tabs.openPath(path);
    const tab = await until(async () => {
      for (const t of Editor.tabs.list()) if (await holds(t)) return t;
      return null;
    }, OPEN_WAIT_MS);
    if (!tab) return false;
    if (tab.kind === "host") return searchableHere();
    return post(tab.port, { type: "searchable" });
  }

  Editor.e54 = { assemble, searchable };

  // a first launch: what the window put in the fragment, read once
  const asked = params.get("e54assemble");
  const scan = params.get("e54cherchable");
  if (asked !== null || scan !== null) {
    const kept = new URLSearchParams(location.hash.slice(1));
    kept.delete("e54assemble");
    kept.delete("e54cherchable");
    window.history.replaceState(null, "", "#" + kept.toString());
    if (asked !== null) {
      let paths = null;
      try { paths = JSON.parse(asked); } catch (e) { paths = null; }
      if (validPaths(paths)) assemble(paths);
    }
    if (scan) searchable(scan);
  }
})();
