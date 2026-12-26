/* Printing of the current document (step 17).
 *
 * "Imprimer" (#btn-print of the top bar) and Ctrl+P (keyboard handler of core.js, which calls
 * Editor.print) fill the print view, #print-view, with one image per page of the current
 * document, rendered by the local server (Editor.imageUrl: /api/document/page/{n}.png) at the
 * revision shown, unsaved changes included, then call window.print(): the standard print
 * dialog of WebView2 (printer, pages, copies, scale). No native method, no route of its own,
 * every request to the local server.
 *
 * The print view is never shown on screen (app.css hides it outside @media print); in print
 * media it is the only thing shown, one page per sheet. It is removed after the dialog
 * (afterprint, or the return of window.print()), so the page, zoom, current page and scroll
 * shown before are left as they were: nothing of the view itself is touched.
 *
 * Step 53: Ctrl+P and the button open the window « Imprimer » first (Editor.pageScope of
 * pages.js): « Tout le document » checked and the main button focused, so Ctrl+P then Entrée
 * prints the whole document as before; « Page courante », « Pages choisies » or a range print
 * those pages only, in the order of the document (no other page image is asked). printNow()
 * alone is the direct gesture of before (ASK_SCOPE = false brings it back).
 *
 * Since 2026-12-26: when the server can talk to the printers of this PC, imprimer.js takes the place of
 * that window (Editor.imprimer: printer, layout, preview, printing without the window of Windows);
 * what follows here still prints on a Mac, without any printer installed, and by its button
 * « Fenêtre de Windows ».
 */
(function () {
  "use strict";

  const Editor = window.Editor;
  if (!Editor) return;

  // Zoom of a printed page: 200 dots per inch at least (2.8 > 200/72), the long side of the
  // image never over 6000 pixels, and never over the MAX_ZOOM of the engine (8).
  const PRINT_ZOOM = 2.8;
  const MAX_SIDE = 6000;
  const ENGINE_MAX_ZOOM = 8;

  const button = document.getElementById("btn-print");
  const ASK_SCOPE = true;
  let busy = false;
  let askScope = null;
  // the window « Imprimer » still awaited: Échap closes it at once, its answer comes a moment later
  let asking = null;
  let opening = false;      // that window is not shown yet: a second gesture of that moment asks for the same one

  function printZoom(page) {
    const side = Math.max(page.width, page.height) || 1;
    return Math.min(PRINT_ZOOM, MAX_SIDE / side, ENGINE_MAX_ZOOM);
  }

  function loaded(img) {
    return new Promise((resolve, reject) => {
      if (img.complete && img.naturalWidth > 0) { resolve(); return; }
      img.addEventListener("load", () => resolve(), { once: true });
      img.addEventListener("error", () => reject(new Error("page image not loaded")), { once: true });
    });
  }

  // `notes`: what annoter.js says of the comments (step 88): the image without their icons, or
  // their numbers over the page and their texts on the last sheets
  function buildView(doc, pages, notes) {
    const old = document.getElementById("print-view");
    if (old) old.remove();
    const view = document.createElement("div");
    view.id = "print-view";
    view.className = "print-view";
    view.setAttribute("aria-hidden", "true");
    const waits = [];
    (pages || doc.pages.map((_, i) => i)).forEach((i) => {
      const page = doc.pages[i];
      const sheet = document.createElement("div");
      sheet.className = "print-sheet";
      const img = document.createElement("img");
      img.className = "print-page";
      img.alt = "";
      img.decoding = "sync";
      img.dataset.page = String(i);
      waits.push(loaded(img));
      const url = Editor.imageUrl(i, printZoom(page));
      img.src = notes ? notes.url(i, url) : url;
      const marks = notes ? notes.marks(i) : [];
      if (marks.length) {
        const frame = document.createElement("div");
        frame.className = "print-frame";
        frame.style.setProperty("--ratio", String(page.width / page.height));
        frame.style.setProperty("--natural", Math.round(page.width * printZoom(page)) + "px");
        frame.append(img, ...marks);
        sheet.appendChild(frame);
      } else {
        sheet.appendChild(img);
      }
      view.appendChild(sheet);
    });
    const texts = notes && notes.sheet();
    if (texts) view.appendChild(texts);
    document.body.appendChild(view);
    return { view, ready: Promise.all(waits) };
  }

  // {all, pages} for the window of the system; null when closed, or already printed by imprimer.js
  async function ask(range) {
    opening = true;
    const direct = Editor.imprimer && await Editor.imprimer.ready();
    opening = false;
    if (direct) {
      // another window opened meanwhile (a question of the closing): this one gives way
      return document.querySelector("dialog[open]") ? null : Editor.imprimer.ask(range === true);
    }
    if (!askScope) askScope = Editor.pageScope.dialog("print-scope-dialog", "Imprimer", "Imprimer");
    return askScope();
  }

  // step 58: « Demander quelles pages imprimer » unticked in « Options », the button and Ctrl+P
  // print the whole document directly; `range` (« Imprimer une plage » of pages.js) asks anyway
  async function print(range) {
    const asks = range === true || !(Editor.reglage && Editor.reglage("demander_portee") === false);
    if (!ASK_SCOPE || !asks) return printNow();
    if (busy) {
      // step 57 (53 B03): the window is already closed but its answer not yet read; a Ctrl+P of
      // that moment opens it again once the answer is in, never dropped
      if (asking && !opening && !document.querySelector("dialog[open]")) {
        await asking.catch(() => {});
        return print(range);
      }
      return;
    }
    if (document.querySelector("dialog[open]")) return;
    if (!Editor.state.doc) {
      Editor.notify("warning", "Aucun document à imprimer\u00a0: ouvrez d'abord un PDF.");
      return;
    }
    busy = true;
    if (button) button.setAttribute("aria-busy", "true");
    let scope;
    try {
      asking = ask(range);
      scope = await asking;
    } finally {
      asking = null;
      busy = false;
      if (button) button.removeAttribute("aria-busy");
    }
    if (scope) return printNow(scope.all ? undefined : scope.pages);
  }

  // The direct gesture of step 17: the pages given (0 based, in the order of the document), or
  // every page when none is given.
  async function printNow(pages) {
    if (busy) return;
    if (document.querySelector("dialog[open]")) return;
    const doc = Editor.state.doc;
    if (!doc) {
      Editor.notify("warning", "Aucun document à imprimer\u00a0: ouvrez d'abord un PDF.");
      return;
    }
    busy = true;
    if (button) button.setAttribute("aria-busy", "true");
    Editor.notify("info", "Préparation de l'impression…");
    let notes = null;
    if (Editor.annoter) {
      try { notes = await Editor.annoter.forPrint(pages || doc.pages.map((_, i) => i)); } catch (e) { console.error(e); }
    }
    const { view, ready } = buildView(doc, pages, notes);
    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      window.removeEventListener("afterprint", finish);
      view.remove();
      busy = false;
      if (button) button.removeAttribute("aria-busy");
    };
    try {
      await ready;
    } catch (e) {
      finish();
      Editor.notify("error", "Une page n'a pas pu être préparée\u00a0: l'impression est annulée.");
      return;
    }
    const now = Editor.state.doc;
    if (!now || now.revision !== doc.revision) {
      finish();
      Editor.notify("warning", "Le document a changé pendant la préparation\u00a0: relancez l'impression.");
      return;
    }
    // a tab in a frame of the window (onglets.js): its name heads the sheets, not that of the
    // first tab (fix of 2026-12-07)
    const lend = typeof Editor.printTitle === "function";
    if (lend) {
      try { await Editor.printTitle(document.title); } catch (e) { console.error(e); }
    }
    window.addEventListener("afterprint", finish);
    try {
      window.print();
    } catch (e) {
      console.error(e);
    } finally {
      finish();
      if (lend) Editor.printTitle(null).catch((e) => console.error(e));
    }
  }

  function renderButton(state) {
    if (button) button.disabled = !(state && state.doc);
  }

  if (button) button.addEventListener("click", () => print());
  Editor.on("change", renderButton);
  renderButton(Editor.state);
  // every caller (core.js, overlay.js) calls it with no argument: only `true` asks for a range
  Editor.print = print;
  Editor.printRange = () => print(true);
})();
